"""Pay-to-Merkle-Root, BIP-360 (draft, version 0.13.0 of 2026-12-04).

A P2MR output is SegWit version 2 whose 32-byte program is the Merkle root of a
script tree. There is no key path: every spend reveals one leaf script and its
Merkle path. BIP-360 itself adds no post-quantum signature; it removes the
public key that Taproot keeps on the chain.

This module builds outputs and addresses, assembles and checks script-path
spends. It is tested against the vectors in bitcoin/bips, bip-0360/ref-impl.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional

from .. import crypto
from .encoding import segwit_encode
from .script_tree import TAPSCRIPT_LEAF_VERSION, Leaf, build
from .tx import Tx, TxOut, VALID_HASH_TYPES, signature_hash, signature_message

WITNESS_VERSION = 2
OP_CHECKSIG = 0xAC
ANNEX_TAG = 0x50
MAX_DEPTH = 128


class P2MRError(ValueError):
    """A spend or construction that BIP-360 forbids."""


@dataclass
class Output:
    merkle_root: bytes
    script_pubkey: bytes
    address: str
    leaves: list[Leaf]

    def control_block(self, leaf: Leaf) -> bytes:
        # BIP-360: c[0] = leaf version with the lowest bit set to 1, then the Merkle path.
        return bytes([leaf.leaf_version | 1]) + b"".join(leaf.path)


def output(script_tree: Any, *, internal_pubkey: Optional[str] = None, hrp: str = "bc") -> Output:
    if internal_pubkey is not None:
        raise P2MRError("P2MR does not support internal pubkeys")
    if script_tree is None:
        raise P2MRError("P2MR requires a script tree with at least one leaf")
    root, leaves = build(script_tree)
    return Output(root, bytes([0x52, 0x20]) + root, segwit_encode(hrp, WITNESS_VERSION, root), leaves)


def program_of(script_pubkey: bytes) -> bytes:
    if len(script_pubkey) != 34 or script_pubkey[0] != 0x52 or script_pubkey[1] != 0x20:
        raise P2MRError("not a P2MR output (OP_2 OP_PUSHBYTES_32 <root>)")
    return script_pubkey[2:]


def _single_key(script: bytes) -> Optional[bytes]:
    """The x-only key of a `<32-byte key> OP_CHECKSIG` leaf, else None."""
    if len(script) == 34 and script[0] == 0x20 and script[33] == OP_CHECKSIG:
        return script[1:33]
    return None


def sign_input(tx: Tx, spent: list[TxOut], index: int, out: Output, leaf_id: int, privkey: bytes, *,
               hash_type: int = 0, annex: Optional[bytes] = None, aux: bytes = bytes(32)) -> list[bytes]:
    """Witness for spending input `index` through leaf `leaf_id` (a `<key> OP_CHECKSIG` leaf)."""
    leaf = next(lf for lf in out.leaves if lf.id == leaf_id)
    if _single_key(leaf.script) is None:
        raise P2MRError("only `<key> OP_CHECKSIG` leaves can be signed here")
    msg = signature_message(tx, spent, index, hash_type, leaf_hash=leaf.leaf_hash, annex=annex)
    sig = crypto.bip340_sign(privkey, signature_hash(msg), aux)
    if hash_type != 0:
        sig += bytes([hash_type])
    witness = [sig, leaf.script, out.control_block(leaf)]
    if annex is not None:
        witness.append(annex)
    return witness


def verify_input(tx: Tx, spent: list[TxOut], index: int) -> None:
    """Checks the witness of input `index` by the rules of BIP-360's Script Validation
    section. Raises P2MRError with the reason when the spend is invalid.

    Script execution covers what the official vectors use: unknown leaf versions
    succeed (BIP-342), and version 0xC0 leaves of the form `<key> OP_CHECKSIG`.
    Any other tapscript raises NotImplementedError rather than guessing."""
    program = program_of(spent[index].script_pubkey)
    stack = list(tx.inputs[index].witness)
    if not stack:
        raise P2MRError("empty witness")
    if len(stack) < 2:
        raise P2MRError("fewer than two witness elements")
    annex = None
    if stack[-1][:1] == bytes([ANNEX_TAG]):
        if len(stack) == 2:
            raise P2MRError("annex with fewer than two remaining witness elements")
        annex = stack.pop()
    control, script, args = stack[-1], stack[-2], stack[:-2]
    if len(control) < 1 or (len(control) - 1) % 32 or (len(control) - 1) // 32 > MAX_DEPTH:
        raise P2MRError("invalid control block size")
    if not control[0] & 1:
        raise P2MRError("invalid control byte")
    if crypto.p2mr_root_from_control(script, control) != program:
        raise P2MRError("witness program mismatch")
    leaf_version = control[0] & 0xFE
    if leaf_version != TAPSCRIPT_LEAF_VERSION:
        return  # unknown leaf versions succeed unconditionally (BIP-342)
    key = _single_key(script)
    if key is None:
        raise NotImplementedError("tapscript other than `<key> OP_CHECKSIG` is not interpreted here")
    if not args:
        raise P2MRError("missing signature")
    if len(args) != 1:
        raise P2MRError("unexpected extra stack elements")
    sig = args[0]
    if len(sig) == 64:
        hash_type = 0
    elif len(sig) == 65:
        hash_type = sig[64]
        if hash_type == 0 or hash_type not in VALID_HASH_TYPES:
            raise P2MRError("invalid hash type")
    else:
        raise P2MRError("invalid signature size")
    leaf_hash = crypto.tapleaf_hash(leaf_version, script)
    msg = signature_message(tx, spent, index, hash_type, leaf_hash=leaf_hash, annex=annex)
    if not crypto.bip340_verify(key, signature_hash(msg), sig[:64]):
        raise P2MRError("invalid signature")

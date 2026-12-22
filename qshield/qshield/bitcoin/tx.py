"""Bitcoin transactions: parsing, serialisation and the BIP-341/342 signature message.

Enough of the format to sign and check script-path spends of Taproot and P2MR
outputs. No network access, no wallet.
"""

from __future__ import annotations

import io
import struct
from dataclasses import dataclass, field
from typing import Optional

from .. import crypto

SIGHASH_DEFAULT = 0x00
SIGHASH_ALL = 0x01
SIGHASH_NONE = 0x02
SIGHASH_SINGLE = 0x03
SIGHASH_ANYONECANPAY = 0x80
VALID_HASH_TYPES = {0x00, 0x01, 0x02, 0x03, 0x81, 0x82, 0x83}


def compact_size(n: int) -> bytes:
    if n < 0xFD:
        return bytes([n])
    if n <= 0xFFFF:
        return b"\xfd" + struct.pack("<H", n)
    if n <= 0xFFFFFFFF:
        return b"\xfe" + struct.pack("<I", n)
    return b"\xff" + struct.pack("<Q", n)


def _read_compact(f: io.BytesIO) -> int:
    first = f.read(1)
    if not first:
        raise ValueError("truncated transaction")
    b = first[0]
    if b < 0xFD:
        return b
    size = {0xFD: 2, 0xFE: 4, 0xFF: 8}[b]
    raw = f.read(size)
    if len(raw) != size:
        raise ValueError("truncated transaction")
    return int.from_bytes(raw, "little")


def _read(f: io.BytesIO, n: int) -> bytes:
    data = f.read(n)
    if len(data) != n:
        raise ValueError("truncated transaction")
    return data


@dataclass
class TxIn:
    txid: bytes      # 32 bytes, internal byte order
    vout: int
    script_sig: bytes
    sequence: int
    witness: list[bytes] = field(default_factory=list)


@dataclass
class TxOut:
    amount: int
    script_pubkey: bytes


@dataclass
class Tx:
    version: int
    inputs: list[TxIn]
    outputs: list[TxOut]
    locktime: int

    @classmethod
    def parse(cls, raw: bytes) -> "Tx":
        f = io.BytesIO(raw)
        version = struct.unpack("<i", _read(f, 4))[0]
        marker = f.read(1)
        has_witness = False
        if marker == b"\x00":
            if _read(f, 1) != b"\x01":
                raise ValueError("bad segwit flag")
            has_witness = True
        else:
            f.seek(4)
        inputs = []
        for _ in range(_read_compact(f)):
            txid = _read(f, 32)
            vout = struct.unpack("<I", _read(f, 4))[0]
            script_sig = _read(f, _read_compact(f))
            seq = struct.unpack("<I", _read(f, 4))[0]
            inputs.append(TxIn(txid, vout, script_sig, seq))
        outputs = []
        for _ in range(_read_compact(f)):
            amount = struct.unpack("<q", _read(f, 8))[0]
            outputs.append(TxOut(amount, _read(f, _read_compact(f))))
        if has_witness:
            for txin in inputs:
                txin.witness = [_read(f, _read_compact(f)) for _ in range(_read_compact(f))]
        locktime = struct.unpack("<I", _read(f, 4))[0]
        if f.read(1):
            raise ValueError("trailing bytes after transaction")
        return cls(version, inputs, outputs, locktime)

    def serialize(self, with_witness: bool = True) -> bytes:
        has_witness = with_witness and any(txin.witness for txin in self.inputs)
        out = bytearray(struct.pack("<i", self.version))
        if has_witness:
            out += b"\x00\x01"
        out += compact_size(len(self.inputs))
        for txin in self.inputs:
            out += txin.txid + struct.pack("<I", txin.vout) + compact_size(len(txin.script_sig)) + txin.script_sig
            out += struct.pack("<I", txin.sequence)
        out += compact_size(len(self.outputs))
        for txout in self.outputs:
            out += struct.pack("<q", txout.amount) + compact_size(len(txout.script_pubkey)) + txout.script_pubkey
        if has_witness:
            for txin in self.inputs:
                out += compact_size(len(txin.witness))
                for item in txin.witness:
                    out += compact_size(len(item)) + item
        out += struct.pack("<I", self.locktime)
        return bytes(out)


def signature_message(tx: Tx, spent: list[TxOut], index: int, hash_type: int, *,
                      leaf_hash: Optional[bytes] = None, annex: Optional[bytes] = None) -> bytes:
    """SigMsg of BIP-341 (with the BIP-342 extension when leaf_hash is given)."""
    if hash_type not in VALID_HASH_TYPES:
        raise ValueError(f"undefined hash type {hash_type:#04x}")
    if len(spent) != len(tx.inputs):
        raise ValueError("one spent output per input is needed")
    out_type = SIGHASH_ALL if hash_type == SIGHASH_DEFAULT else hash_type & 3
    anyone = bool(hash_type & SIGHASH_ANYONECANPAY)
    sha = crypto.sha256
    m = bytearray([hash_type])
    m += struct.pack("<i", tx.version) + struct.pack("<I", tx.locktime)
    if not anyone:
        m += sha(b"".join(t.txid + struct.pack("<I", t.vout) for t in tx.inputs))
        m += sha(b"".join(struct.pack("<q", s.amount) for s in spent))
        m += sha(b"".join(compact_size(len(s.script_pubkey)) + s.script_pubkey for s in spent))
        m += sha(b"".join(struct.pack("<I", t.sequence) for t in tx.inputs))
    if out_type not in (SIGHASH_NONE, SIGHASH_SINGLE):
        m += sha(b"".join(struct.pack("<q", o.amount) + compact_size(len(o.script_pubkey)) + o.script_pubkey
                          for o in tx.outputs))
    ext_flag = 1 if leaf_hash is not None else 0
    m.append(2 * ext_flag + (1 if annex is not None else 0))
    if anyone:
        t, s = tx.inputs[index], spent[index]
        m += t.txid + struct.pack("<I", t.vout) + struct.pack("<q", s.amount)
        m += compact_size(len(s.script_pubkey)) + s.script_pubkey + struct.pack("<I", t.sequence)
    else:
        m += struct.pack("<I", index)
    if annex is not None:
        m += sha(compact_size(len(annex)) + annex)
    if out_type == SIGHASH_SINGLE:
        if index >= len(tx.outputs):
            raise ValueError("SIGHASH_SINGLE without a matching output")
        o = tx.outputs[index]
        m += sha(struct.pack("<q", o.amount) + compact_size(len(o.script_pubkey)) + o.script_pubkey)
    if leaf_hash is not None:
        m += leaf_hash + b"\x00" + struct.pack("<I", 0xFFFFFFFF)  # key_version 0, no OP_CODESEPARATOR
    return bytes(m)


def signature_hash(sig_msg: bytes) -> bytes:
    """TaggedHash("TapSighash", 0x00 || SigMsg)."""
    return crypto.tagged_hash("TapSighash", b"\x00" + sig_msg)

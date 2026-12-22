"""What a Bitcoin address reveals to a future quantum computer.

The type is read from the address itself (checksum verified), never taken from
the caller. The exposure classes follow BIP-360's section "Long Exposure vs
Short Exposure Attacks": a key that sits on the chain can be attacked at
leisure; a key that only appears while a spend waits in the mempool must be
broken within minutes.
"""

from __future__ import annotations

from dataclasses import dataclass

from .encoding import base58check_decode, segwit_decode

LONG = "public key on the chain for as long as the coins stay (long exposure)"
SPEND = "public key hidden behind a hash until the coins are spent (exposed while the spend waits, and for ever if the address is reused)"
P2MR_TEXT = "no public key in the output; a spend reveals one leaf script of the tree (BIP-360 removes the Taproot key path)"


@dataclass(frozen=True)
class AddressInfo:
    address: str
    type: str
    network: str
    witness_version: int | None
    program_hex: str
    exposure: str


def classify(address: str) -> AddressInfo:
    """Raises ValueError for anything that is not a valid Bitcoin address."""
    a = address.strip()
    low = a.lower()
    for hrp, net in (("bc", "mainnet"), ("tb", "testnet"), ("bcrt", "regtest")):
        if low.startswith(hrp + "1"):
            ver, prog = segwit_decode(hrp, a)
            if ver == 0 and len(prog) == 20:
                kind, exposure = "P2WPKH", SPEND
            elif ver == 0 and len(prog) == 32:
                kind, exposure = "P2WSH", SPEND
            elif ver == 1 and len(prog) == 32:
                kind, exposure = "P2TR", LONG
            elif ver == 2 and len(prog) == 32:
                kind, exposure = "P2MR (BIP-360 draft)", P2MR_TEXT
            else:
                kind, exposure = f"SegWit v{ver} (undefined)", "not defined by any activated or proposed rule"
            return AddressInfo(a, kind, net, ver, prog.hex(), exposure)
    body = base58check_decode(a)
    if len(body) != 21:
        raise ValueError("not a Bitcoin address: wrong Base58Check payload length")
    version = body[0]
    types = {0x00: ("P2PKH", "mainnet"), 0x05: ("P2SH", "mainnet"), 0x6F: ("P2PKH", "testnet"), 0xC4: ("P2SH", "testnet")}
    if version not in types:
        raise ValueError(f"unknown Base58Check version byte {version:#04x}")
    kind, net = types[version]
    return AddressInfo(a, kind, net, None, body[1:].hex(), SPEND)

"""量盾 QShield v2.0 比特币抗量子实验室：secp256k1 / BIP-340 / BIP-360 P2QRH 混合迁移与 UTXO 量子暴露审计.

Submodules (import explicitly to avoid circular imports with ``qshield.core.native_bridge``):

- ``qshield.bitcoin.native``    — ctypes bindings for C++20 Engine 7 (``bitcoin_secp256k1_pqc_engine.cpp``)
- ``qshield.bitcoin.encoding``  — Base58Check, BIP-173 Bech32, BIP-350 Bech32m, scriptPubKey builders
- ``qshield.bitcoin.reference`` — independent pure-Python secp256k1 reference (cross-validation)
- ``qshield.bitcoin.weights``   — SegWit weight / vbyte calculator incl. P2QRH hybrid witnesses
- ``qshield.bitcoin.audit``     — UTXO quantum-exposure auditor + Poisson mempool RBF sniping model
- ``qshield.bitcoin.service``   — BitcoinQuantumService used by the FastAPI routes, CLI and examples
"""

__all__ = ["native", "encoding", "reference", "weights", "audit", "service"]

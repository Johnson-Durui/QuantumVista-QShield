"""Comprehensive tests for QShield v2.0 Engine 7: Bitcoin secp256k1, BIP-340, Bech32/m, UTXO Audit & P2QRH Hybrid PQC."""

from __future__ import annotations

import hashlib
import math

import pytest

from qshield.bitcoin import encoding as enc
from qshield.bitcoin import reference as ref
from qshield.bitcoin import weights as wt
from qshield.core.native_bridge import get_native_core
from tests.conftest import InProcessASGIClient

BLOCK9_TXID = "0437cd7f8525ceed2324359c2d0ba26006d92d856a9c20fa0241106ee5a597c9"


def test_engine7_native_kat_selftest_all_52_vectors() -> None:
    core = get_native_core()
    assert core.bitcoin is not None, "Engine 7 DLL symbols must be loaded"
    rep = core.bitcoin.kat_selftest()
    assert rep["rc"] == 0
    assert rep["total"] == 52
    assert rep["passed"] == 52
    assert len(rep["suites"]) == 10
    assert all(s["ok"] and s["passed"] == s["total"] for s in rep["suites"])


def test_sha256_sha256d_ripemd160_and_hash160_official_vectors() -> None:
    btc = get_native_core().bitcoin
    assert btc is not None

    # NIST FIPS 180-4 SHA-256 vectors
    assert btc.sha256(b"").hex() == "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
    assert btc.sha256(b"abc").hex() == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    assert (
        btc.sha256(b"abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq").hex()
        == "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"
    )

    # Bitcoin Genesis Block #0 header SHA256d
    genesis_hdr = bytes.fromhex(
        "0100000000000000000000000000000000000000000000000000000000000000000000003ba3edfd"
        "7a7b12b27ac72c3e67768f617fc81bc3888a51323a9fb8aa4b1e5e4a29ab5f49ffff001d1dac2b7c"
    )
    assert btc.sha256d(genesis_hdr)[::-1].hex() == "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f"

    # ISO/IEC 10118-3 RIPEMD-160 vectors
    assert btc.ripemd160(b"").hex() == "9c1185a5c5e9fc54612808977ee8f548b2258d31"
    assert btc.ripemd160(b"a").hex() == "0bdc9d2d256b3ee9daae347be6f4dc835a467ffe"
    assert btc.ripemd160(b"abc").hex() == "8eb208f7e05d987a9b044a8e98c6b087f15a0bfc"
    assert btc.ripemd160(b"message digest").hex() == "5d0689ef49d2fae572b881b123a85ffa21595f36"
    assert btc.ripemd160(b"abcdefghijklmnopqrstuvwxyz").hex() == "f71c27109c692c1b56bbdceb5b9d2865b3708dbc"

    # Bitcoin HASH160(G_compressed)
    g_comp = bytes.fromhex("0279be667ef9dcbbac55a06295ce870b07029bfcdb2dce28d959f2815b16f81798")
    assert btc.hash160(g_comp).hex() == "751e76e8199196d454941c45d1b3a323f1433bd6"


def test_secp256k1_pubkey_formats_boundary_scalars_and_python_reference_cross_check() -> None:
    btc = get_native_core().bitcoin
    assert btc is not None

    # Invalid scalars 0 and n MUST raise ValueError
    with pytest.raises(ValueError):
        btc.pubkey(b"\x00" * 32)
    with pytest.raises(ValueError):
        btc.pubkey(ref.N.to_bytes(32, "big"))

    # Cross-check C++20 4x64-limb Jacobian engine against independent pure-Python affine reference
    scalars = [
        (1).to_bytes(32, "big"),
        (2).to_bytes(32, "big"),
        (3).to_bytes(32, "big"),
        (ref.N - 1).to_bytes(32, "big"),
        hashlib.sha256(b"qshield-cross-check-1").digest(),
        hashlib.sha256(b"qshield-cross-check-2").digest(),
    ]
    for sk in scalars:
        c_cpp, u_cpp, x_cpp = btc.pubkey(sk)
        c_py, u_py, x_py = ref.pubkey_formats(sk)
        assert c_cpp == c_py
        assert u_cpp == u_py
        assert x_cpp == x_py


def test_rfc6979_ecdsa_vectors_low_s_der_and_1bit_tamper() -> None:
    btc = get_native_core().bitcoin
    assert btc is not None

    sk1 = (1).to_bytes(32, "big")
    msg_hash = btc.sha256(b"Satoshi Nakamoto")
    sig = btc.ecdsa_sign(sk1, msg_hash)
    assert sig.hex() == (
        "934b1ea10a4b3c1757e2b0c017d0b6143ce3c9a7e6a4a49860d7a6ab210ee3d8"
        "2442ce9d2b916064108014783e923ec36b49743e2ffa1c4496f01a512aafd9e5"
    )
    assert sig == ref.ecdsa_sign_rfc6979(sk1, msg_hash)

    # Low-S check
    s_int = int.from_bytes(sig[32:], "big")
    assert 1 <= s_int <= ref.N // 2

    c33, u65, _ = btc.pubkey(sk1)
    assert btc.ecdsa_verify(c33, msg_hash, sig) is True
    assert btc.ecdsa_verify(u65, msg_hash, sig) is True

    # DER encoding structure
    der = btc.ecdsa_der(sig)
    assert der[0] == 0x30 and der[1] == len(der) - 2 and 68 <= len(der) <= 72

    # 1-bit tamper in signature & message hash rejected
    bad_sig = bytearray(sig)
    bad_sig[15] ^= 0x01
    assert btc.ecdsa_verify(c33, msg_hash, bytes(bad_sig)) is False
    bad_hash = bytearray(msg_hash)
    bad_hash[31] ^= 0x01
    assert btc.ecdsa_verify(c33, bytes(bad_hash), sig) is False

    # High-S malleated signature rejected
    high_s = (ref.N - s_int).to_bytes(32, "big")
    assert btc.ecdsa_verify(c33, msg_hash, sig[:32] + high_s) is False


@pytest.mark.parametrize(
    ("sk_hex", "aux_hex", "msg_hex", "expected_pk_hex", "expected_sig_hex"),
    [
        (
            "0000000000000000000000000000000000000000000000000000000000000003",
            "00" * 32,
            "00" * 32,
            "f9308a019258c31049344f85f89d5229b531c845836f99b08601f113bce036f9",
            "e907831f80848d1069a5371b402410364bdf1c5f8307b0084c55f1ce2dca821525f66a4a85ea8b71e482a74f382d2ce5ebeee8fdb2172f477df4900d310536c0",
        ),
        (
            "b7e151628aed2a6abf7158809cf4f3c762e7160f38b4da56a784d9045190cfef",
            "00" * 31 + "01",
            "243f6a8885a308d313198a2e03707344a4093822299f31d0082efa98ec4e6c89",
            "dff1d77f2a671c5f36183726db2341be58feae1da2deced843240f7b502ba659",
            "6896bd60eeae296db48a229ff71dfe071bde413e6d43f917dc8dcf8c78de33418906d11ac976abccb20b091292bff4ea897efcb639ea871cfa95f6de339e4b0a",
        ),
        (
            "c90fdaa22168c234c4c6628b80dc1cd129024e088a67cc74020bbea63b14e5c9",
            "c87aa53824b4d7ae2eb035a2b5bbbccc080e76cdc6d1692c4b0b62d798e6d906",
            "7e2d58d8b3bcdf1abadec7829054f90dda9805aab56c77333024b9d0a508b75c",
            "dd308afec5777e13121fa72b9cc1b7cc0139715309b086c960e18fd969774eb8",
            "5831aaeed7b44bb74e5eab94ba9d4294c49bcf2a60728d8b4c200f50dd313c1bab745879a5ad954a72c45a91c3a51d3c7adea98d82f8481e0e1e03674a6f3fb7",
        ),
    ],
)
def test_bip340_schnorr_official_vectors_and_tamper_reject(
    sk_hex: str, aux_hex: str, msg_hex: str, expected_pk_hex: str, expected_sig_hex: str
) -> None:
    btc = get_native_core().bitcoin
    assert btc is not None
    sk = bytes.fromhex(sk_hex)
    aux = bytes.fromhex(aux_hex)
    msg = bytes.fromhex(msg_hex)
    _, _, xonly = btc.pubkey(sk)
    assert xonly.hex() == expected_pk_hex

    sig = btc.schnorr_sign(sk, msg, aux)
    assert sig.hex() == expected_sig_hex
    assert btc.schnorr_verify(xonly, msg, sig) is True

    bad_sig = bytearray(sig)
    bad_sig[0] ^= 0x01
    assert btc.schnorr_verify(xonly, msg, bytes(bad_sig)) is False
    bad_msg = bytearray(msg)
    bad_msg[10] ^= 0x04
    assert btc.schnorr_verify(xonly, bytes(bad_msg), sig) is False


def test_base58check_bech32_bech32m_and_bip341_taproot_addresses() -> None:
    btc = get_native_core().bitcoin
    assert btc is not None

    # Generator G -> known Bitcoin mainnet P2PKH & P2WPKH addresses
    c33, _, _ = btc.pubkey((1).to_bytes(32, "big"))
    h160 = btc.hash160(c33)
    p2pkh = enc.p2pkh_address(h160, btc.sha256d)
    p2wpkh = enc.p2wpkh_address(h160)
    assert p2pkh == "1BgGZ9tcN4rm9KBzDn7KprQz87SZ26SAMH"
    assert p2wpkh == "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"
    assert enc.base58check_decode(p2pkh, btc.sha256d) == b"\x00" + h160
    assert enc.segwit_decode("bc", p2wpkh) == (0, h160)

    # BIP-341 official Taproot key-path test vector #0
    internal_x = bytes.fromhex("d6889cb081036e0faefa3a35157ad71086b123b2b144b649798b494c300a961d")
    out_x, parity = btc.taproot_tweak(internal_x)
    assert out_x.hex() == "53a1f6e454df1aa2776a2814a721372d6258050de330b3c6d10ee8f4e0dda343"
    assert parity == 1
    p2tr = enc.p2tr_address(out_x)
    assert p2tr == "bc1p2wsldez5mud2yam29q22wgfh9439spgduvct83k3pm50fcxa5dps59h4z5"
    assert enc.segwit_decode("bc", p2tr) == (1, out_x)

    # BIP-350 rule: witness v0 encoded with Bech32m or witness v1 encoded with Bech32 MUST fail
    wrong_v0 = enc.bech32_encode("bc", [0] + enc.convertbits(h160, 8, 5), enc.BECH32M_CONST)
    with pytest.raises(ValueError):
        enc.segwit_decode("bc", wrong_v0)
    wrong_v1 = enc.bech32_encode("bc", [1] + enc.convertbits(out_x, 8, 5), enc.BECH32_CONST)
    with pytest.raises(ValueError):
        enc.segwit_decode("bc", wrong_v1)


@pytest.mark.parametrize("pqc_alg", ["ML-DSA-44", "ML-DSA-65", "SLH-DSA-128s"])
def test_p2qrh_hybrid_native_sign_verify_and_4way_1bit_tamper_rejection(pqc_alg: str) -> None:
    btc = get_native_core().bitcoin
    assert btc is not None
    seckey = hashlib.sha256(b"p2qrh-test|" + pqc_alg.encode()).digest()
    pqc_pk, pqc_sk = btc.pqc_keygen(pqc_alg)
    sighash = btc.sha256d(b"utxo-spend-sighash|" + pqc_alg.encode())

    res = btc.hybrid_sign(pqc_alg, seckey, pqc_sk, pqc_pk, sighash)
    ver_ok = btc.hybrid_verify(
        pqc_alg, res["xonly_pubkey"], pqc_pk, res["commitment"], sighash, res["schnorr_sig"], res["pqc_sig"]
    )
    assert ver_ok == {"valid": True, "commitment_ok": True, "classical_ok": True, "pqc_ok": True}

    # 1. Flip 1 bit in classical BIP-340 Schnorr signature
    bad_schnorr = bytearray(res["schnorr_sig"])
    bad_schnorr[9] ^= 0x01
    v_cl = btc.hybrid_verify(
        pqc_alg, res["xonly_pubkey"], pqc_pk, res["commitment"], sighash, bytes(bad_schnorr), res["pqc_sig"]
    )
    assert v_cl["valid"] is False and v_cl["classical_ok"] is False and v_cl["pqc_ok"] is True

    # 2. Flip 1 bit in PQC signature
    bad_pqc = bytearray(res["pqc_sig"])
    bad_pqc[len(bad_pqc) // 3] ^= 0x02
    v_pq = btc.hybrid_verify(
        pqc_alg, res["xonly_pubkey"], pqc_pk, res["commitment"], sighash, res["schnorr_sig"], bytes(bad_pqc)
    )
    assert v_pq["valid"] is False and v_pq["classical_ok"] is True and v_pq["pqc_ok"] is False

    # 3. Flip 1 bit in 32-byte UTXO sighash -> anchor changes -> BOTH signatures fail
    bad_sh = bytearray(sighash)
    bad_sh[0] ^= 0x80
    v_sh = btc.hybrid_verify(
        pqc_alg, res["xonly_pubkey"], pqc_pk, res["commitment"], bytes(bad_sh), res["schnorr_sig"], res["pqc_sig"]
    )
    assert v_sh["valid"] is False and v_sh["classical_ok"] is False and v_sh["pqc_ok"] is False

    # 4. Flip 1 bit in SHA3-256 P2QRH witness commitment
    bad_cm = bytearray(res["commitment"])
    bad_cm[31] ^= 0x01
    v_cm = btc.hybrid_verify(
        pqc_alg, res["xonly_pubkey"], pqc_pk, bytes(bad_cm), sighash, res["schnorr_sig"], res["pqc_sig"]
    )
    assert v_cm["valid"] is False and v_cm["commitment_ok"] is False


def test_bitcoin_fastapi_endpoints_status_keygen_audit_and_hybrid_migrate(client: InProcessASGIClient) -> None:
    # 1. GET /api/v1/bitcoin/status
    r_st = client.get("/api/v1/bitcoin/status")
    assert r_st.status_code == 200
    st = r_st.json()
    assert st["engine_loaded"] is True
    assert st["all_passed"] is True
    assert st["kats_total"] == 52 and st["kats_passed"] == 52
    assert len(st["kat_suites"]) == 10
    schemes = [row["scheme"] for row in st["scheme_comparison"]]
    for token in ("ECDSA", "Schnorr", "ML-DSA-44", "ML-DSA-65", "SLH-DSA-128s"):
        assert any(token in s for s in schemes)

    # 2. POST /api/v1/bitcoin/keygen-addresses
    for pqc_alg, expected_pk_len in (("ML-DSA-65", 1952), ("ML-DSA-44", 1312), ("SLH-DSA-128s", 32)):
        r_kg = client.post("/api/v1/bitcoin/keygen-addresses", json={"private_key_hex": None, "pqc_alg": pqc_alg})
        assert r_kg.status_code == 200
        kg = r_kg.json()
        assert kg["pqc_alg"] == pqc_alg
        assert kg["pqc_pubkey_bytes"] == expected_pk_len
        assert len(kg["pqc_commitment_sha3_256"]) == 64
        assert [f["format_id"] for f in kg["formats"]] == ["P2PK", "P2PKH", "P2WPKH", "P2TR", "P2QRH"]

    # Invalid private key -> 400
    r_bad_sk = client.post("/api/v1/bitcoin/keygen-addresses", json={"private_key_hex": "00" * 32, "pqc_alg": "ML-DSA-65"})
    assert r_bad_sk.status_code == 400

    # 3. POST /api/v1/bitcoin/audit-utxos (preset + congestion comparison)
    r_au1 = client.post(
        "/api/v1/bitcoin/audit-utxos",
        json={"utxos": None, "qpu_shor_time_sec": 420.0, "mempool_congestion_multiplier": 1.0},
    )
    assert r_au1.status_code == 200
    au1 = r_au1.json()
    assert au1["summary"]["total_btc"] == 321.7
    assert au1["summary"]["at_rest_vulnerable_btc"] == 151.7
    assert au1["summary"]["mempool_snipe_vulnerable_btc"] == 120.0
    assert au1["summary"]["quantum_safe_btc"] == 50.0
    assert math.isclose(au1["summary"]["mempool_snipe_probability"], math.exp(-420.0 / 600.0), rel_tol=1e-5)
    assert au1["mempool_race_curve"][0]["shor_runtime_sec"] == 30.0
    assert au1["mempool_race_curve"][-1]["shor_runtime_sec"] == 86400.0
    assert len(au1["findings"]) == 6

    r_au6 = client.post(
        "/api/v1/bitcoin/audit-utxos",
        json={"utxos": None, "qpu_shor_time_sec": 420.0, "mempool_congestion_multiplier": 6.0},
    )
    assert r_au6.status_code == 200
    assert r_au6.json()["summary"]["mempool_snipe_probability"] > au1["summary"]["mempool_snipe_probability"]

    # 4. POST /api/v1/bitcoin/hybrid-migrate (clean + all 3 tamper modes return HTTP 200 with interception telemetry)
    r_ok = client.post(
        "/api/v1/bitcoin/hybrid-migrate",
        json={
            "utxo_txid": BLOCK9_TXID,
            "vout": 0,
            "amount_btc": 50.0,
            "destination_type": "P2QRH-ML-DSA-65",
            "tamper_mode": "none",
        },
    )
    assert r_ok.status_code == 200
    ok_body = r_ok.json()
    assert ok_body["overall_verified"] is True
    assert ok_body["tamper_intercepted"] is False
    assert ok_body["error_code"] is None
    assert ok_body["weight_metrics"]["hybrid_vbytes"] > ok_body["weight_metrics"]["legacy_vbytes"]

    for mode, expected_err in (
        ("classical_sig", "E_CLASSICAL_SCHNORR_SIG_INVALID"),
        ("pqc_sig", "E_PQC_SIG_INVALID"),
        ("sighash", "E_SIGHASH_BINDING_MISMATCH"),
    ):
        r_tm = client.post(
            "/api/v1/bitcoin/hybrid-migrate",
            json={
                "utxo_txid": BLOCK9_TXID,
                "vout": 0,
                "amount_btc": 50.0,
                "destination_type": "P2QRH-ML-DSA-44",
                "tamper_mode": mode,
            },
        )
        assert r_tm.status_code == 200
        tm = r_tm.json()
        assert tm["overall_verified"] is False
        assert tm["tamper_intercepted"] is True
        assert tm["error_code"] == expected_err

    # Audit hash chain remains 100% intact after Bitcoin migration events
    audit_verify = client.get("/api/v1/kms/audit/verify").json()
    assert audit_verify["valid"] is True


def test_segwit_weight_calculator_monotonicity() -> None:
    w_tr = wt.spend_weight("P2TR")
    w_wpkh = wt.spend_weight("P2WPKH")
    w_mldsa44 = wt.spend_weight("P2QRH-HYBRID", "ML-DSA-44")
    w_mldsa65 = wt.spend_weight("P2QRH-HYBRID", "ML-DSA-65")
    w_slh128s = wt.spend_weight("P2QRH-HYBRID", "SLH-DSA-SHAKE-128s")
    assert w_tr.vbytes < w_mldsa44.vbytes < w_mldsa65.vbytes < w_slh128s.vbytes
    assert w_wpkh.max_tx_per_block > w_mldsa65.max_tx_per_block > w_slh128s.max_tx_per_block > 100

"""The committed selection of official test vectors (NIST ACVP, Wycheproof, bitcoin/bips)
runs through the public Python interface. Every case must give the official answer."""

from qshield.conformance.runner import read_pack, run_pack


def test_core_pack_has_every_source_and_family():
    meta, cases = read_pack("core")
    seen = {(c["src"], c["suite"]) for c in cases}
    assert {"NIST ACVP", "Wycheproof", "bitcoin/bips"} == {s for s, _ in seen}
    for family in ("ML-KEM", "ML-DSA", "SLH-DSA", "SHA-3", "AES-GCM", "X25519", "BIP-360 P2MR"):
        assert any(f == family for _, f in seen), family
    assert "ACVP-Server@" in meta["sources"]["acvp"]


def test_every_core_case_gives_the_official_answer():
    rep = run_pack("core")
    failures = [f"{r.case['id']}: {r.detail}" for r in rep.results if r.status == "fail"]
    assert not failures, failures[:10]
    assert rep.passed > 900


def test_a_corrupted_case_fails():
    """The runner must be able to fail: change one expected byte and it does."""
    from qshield.conformance.runner import run_case
    _, cases = read_pack("core")
    case = next(c for c in cases if c["op"] == "mlkem.encaps" and c["expect"] == "valid")
    k = case["out"]["k"]
    case["out"]["k"] = ("0" if k[0] != "0" else "1") + k[1:]
    assert run_case(case).status == "fail"

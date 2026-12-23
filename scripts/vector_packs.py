"""Turn the downloaded vector files into uniform cases (used by fetch_vectors.py).

A case is one JSON object:
    {"id": "acvp/ML-KEM-keyGen-FIPS203/12", "src": "NIST ACVP", "suite": "ML-KEM",
     "param": "ML-KEM-768", "fn": "keyGen", "op": "mlkem.keygen",
     "in": {...hex...}, "out": {...hex or "sha256:<hex>"...}, "expect": "valid" | "invalid" | "acceptable",
     "about": "short description of what is being checked"}
The same cases feed the Python runner (qshield conformance) and the browser.
"""

from __future__ import annotations

import csv
import gzip
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from typing import Iterator

HASH_LONG = 64  # outputs longer than this many bytes are stored as SHA-256


def _out(hexstr: str | None) -> str | None:
    if hexstr is None:
        return None
    b = bytes.fromhex(hexstr)
    return "sha256:" + hashlib.sha256(b).hexdigest() if len(b) > HASH_LONG else hexstr.lower()


def _load(cache: Path, name: str):
    return json.loads((cache / name).read_text(encoding="utf-8"))


# ------------------------------------------------------------------- ACVP ---

NOT_FIPS205 = "parameter set for at most 2^24 signatures, added by NIST after FIPS 205 (draft); not one of the twelve FIPS 205 sets"


def acvp_cases(cache: Path) -> Iterator[dict]:
    for c in _acvp_cases(cache):
        if c["suite"] == "SLH-DSA" and c["param"].endswith("-24"):
            c = {k: v for k, v in c.items() if k not in ("in", "out", "expect", "mode")}
            c.update(op="skip", skip=NOT_FIPS205)
        yield c


def _acvp_cases(cache: Path) -> Iterator[dict]:
    src = "NIST ACVP"

    d = _load(cache, "acvp/ML-KEM-keyGen-FIPS203.json")
    for g in d["testGroups"]:
        for t in g["tests"]:
            yield dict(id=f"acvp/ML-KEM-keyGen/{t['tcId']}", src=src, suite="ML-KEM", param=g["parameterSet"], fn="keyGen",
                       op="mlkem.keygen", **{"in": {"seed": t["d"] + t["z"]}}, out={"ek": _out(t["ek"]), "dk": _out(t["dk"])},
                       expect="valid", about="derive the key pair from the seeds d and z")

    for fname in ("ML-KEM-encapDecap-FIPS203", "ML-KEM-encapDecap-FIPS203-tr1"):
        d = _load(cache, f"acvp/{fname}.json")
        rev = "tr1" if fname.endswith("tr1") else "r1"
        for g in d["testGroups"]:
            fn = g["function"]
            for t in g["tests"]:
                base = dict(src=src, suite="ML-KEM", param=g["parameterSet"])
                cid = f"acvp/{fname}/{t['tcId']}"
                if fn == "encapsulation":
                    yield dict(id=cid, **base, fn="encapsulation", op="mlkem.encaps", **{"in": {"ek": t["ek"], "m": t["m"]}},
                               out={"c": _out(t["c"]), "k": t["k"]}, expect="valid", about="encapsulate with the given randomness m")
                elif fn == "decapsulation":
                    inp = {"c": t["c"]}
                    if t.get("dk"):
                        inp["dk"] = t["dk"]
                    else:
                        inp["seed"] = t["d"] + t["z"]
                    yield dict(id=cid, **base, fn="decapsulation", op="mlkem.decaps", **{"in": inp}, out={"k": t["k"]},
                               expect="valid", about=f"decapsulate ({t.get('reason', 'valid')})")
                elif fn == "encapsulationKeyCheck":
                    yield dict(id=cid, **base, fn="encapsulation key check", op="mlkem.ekcheck", **{"in": {"ek": t["ek"]}},
                               out={}, expect="valid" if t["testPassed"] else "invalid", about=t.get("reason", ""))
                elif fn == "decapsulationKeyCheck":
                    yield dict(id=cid, **base, fn="decapsulation key check", op="mlkem.dkcheck", **{"in": {"dk": t["dk"]}},
                               out={}, expect="valid" if t["testPassed"] else "invalid", about=t.get("reason", ""))

    d = _load(cache, "acvp/ML-DSA-keyGen-FIPS204.json")
    for g in d["testGroups"]:
        for t in g["tests"]:
            yield dict(id=f"acvp/ML-DSA-keyGen/{t['tcId']}", src=src, suite="ML-DSA", param=g["parameterSet"], fn="keyGen",
                       op="mldsa.keygen", **{"in": {"seed": t["seed"]}}, out={"pk": _out(t["pk"]), "sk": _out(t["sk"])},
                       expect="valid", about="derive the key pair from the seed")

    def dsa_mode(g: dict, t: dict) -> tuple[str, dict]:
        iface = g.get("signatureInterface", "external")
        inp: dict = {}
        if iface == "internal":
            if g.get("externalMu"):
                inp["mu"] = t["mu"]
                return "external_mu", inp
            inp["message"] = t["message"]
            return "internal", inp
        inp["message"] = t.get("message", "")
        inp["context"] = t.get("context", "") or ""
        if g.get("preHash", "pure") == "preHash":
            inp["hashAlg"] = t["hashAlg"]
            return "prehash", inp
        return "pure", inp

    for fname in ("ML-DSA-sigGen-FIPS204", "ML-DSA-sigGen-FIPS204-tr1"):
        d = _load(cache, f"acvp/{fname}.json")
        for g in d["testGroups"]:
            for t in g["tests"]:
                mode, inp = dsa_mode(g, t)
                if t.get("seed"):
                    inp["seed"] = t["seed"]
                else:
                    inp["sk"] = t["sk"]
                if not g["deterministic"]:
                    inp["rnd"] = t["rnd"]
                yield dict(id=f"acvp/{fname}/{t['tcId']}", src=src, suite="ML-DSA", param=g["parameterSet"],
                           fn=f"sigGen {mode}{' hedged' if not g['deterministic'] else ''}", op="mldsa.sign", mode=mode,
                           **{"in": inp}, out={"sig": _out(t["signature"])}, expect="valid",
                           about="sign; the signature must equal NIST's byte for byte")

    d = _load(cache, "acvp/ML-DSA-sigVer-FIPS204.json")
    for g in d["testGroups"]:
        for t in g["tests"]:
            mode, inp = dsa_mode(g, t)
            inp["pk"] = t.get("pk") or g.get("pk")
            inp["sig"] = t["signature"]
            yield dict(id=f"acvp/ML-DSA-sigVer/{t['tcId']}", src=src, suite="ML-DSA", param=g["parameterSet"],
                       fn=f"sigVer {mode}", op="mldsa.verify", mode=mode, **{"in": inp}, out={},
                       expect="valid" if t["testPassed"] else "invalid", about=t.get("reason", ""))

    for fname in ("SLH-DSA-keyGen-FIPS205", "SLH-DSA-keyGen-FIPS205-tr1"):
        d = _load(cache, f"acvp/{fname}.json")
        for g in d["testGroups"]:
            for t in g["tests"]:
                yield dict(id=f"acvp/{fname}/{t['tcId']}", src=src, suite="SLH-DSA", param=g["parameterSet"], fn="keyGen",
                           op="slhdsa.keygen", **{"in": {"seed": t["skSeed"] + t["skPrf"] + t["pkSeed"]}},
                           out={"pk": _out(t["pk"]), "sk": _out(t["sk"])}, expect="valid", about="derive the key pair from three seeds")

    def slh_mode(g: dict, t: dict) -> tuple[str, dict]:
        iface = g.get("signatureInterface", "external")
        inp: dict = {"message": t.get("message", "")}
        if iface == "internal":
            return "internal", inp
        inp["context"] = t.get("context", "") or ""
        if g.get("preHash", "pure") == "preHash":
            inp["hashAlg"] = t["hashAlg"]
            return "prehash", inp
        return "pure", inp

    for fname in ("SLH-DSA-sigGen-FIPS205", "SLH-DSA-sigGen-FIPS205-tr1"):
        d = _load(cache, f"acvp/{fname}.json")
        for g in d["testGroups"]:
            for t in g["tests"]:
                mode, inp = slh_mode(g, t)
                inp["sk"] = t["sk"]
                if not g["deterministic"]:
                    inp["rnd"] = t["additionalRandomness"]
                yield dict(id=f"acvp/{fname}/{t['tcId']}", src=src, suite="SLH-DSA", param=g["parameterSet"],
                           fn=f"sigGen {mode}{' hedged' if not g['deterministic'] else ''}", op="slhdsa.sign", mode=mode,
                           **{"in": inp}, out={"sig": _out(t["signature"])}, expect="valid",
                           about="sign; the signature must equal NIST's byte for byte")

    for fname in ("SLH-DSA-sigVer-FIPS205", "SLH-DSA-sigVer-FIPS205-tr1"):
        d = _load(cache, f"acvp/{fname}.json")
        for g in d["testGroups"]:
            for t in g["tests"]:
                mode, inp = slh_mode(g, t)
                inp["pk"] = t["pk"]
                inp["sig"] = t["signature"]
                yield dict(id=f"acvp/{fname}/{t['tcId']}", src=src, suite="SLH-DSA", param=g["parameterSet"],
                           fn=f"sigVer {mode}", op="slhdsa.verify", mode=mode, **{"in": inp}, out={},
                           expect="valid" if t["testPassed"] else "invalid", about=t.get("reason", ""))

    hash_files = {
        "SHA2-224-1.0": "SHA2-224", "SHA2-256-1.0": "SHA2-256", "SHA2-384-1.0": "SHA2-384", "SHA2-512-1.0": "SHA2-512",
        "SHA2-512-224-1.0": "SHA2-512/224", "SHA2-512-256-1.0": "SHA2-512/256",
        "SHA3-224-2.0": "SHA3-224", "SHA3-256-2.0": "SHA3-256", "SHA3-384-2.0": "SHA3-384", "SHA3-512-2.0": "SHA3-512",
    }
    for fname, alg in hash_files.items():
        d = _load(cache, f"acvp/{fname}.json")
        suite = "SHA-2" if alg.startswith("SHA2") else "SHA-3"
        for g in d["testGroups"]:
            tt = g["testType"]
            for t in g["tests"]:
                cid = f"acvp/{fname}/{t['tcId']}"
                base = dict(id=cid, src=src, suite=suite, param=alg)
                if tt == "AFT":
                    if t["len"] % 8:
                        yield dict(**base, fn="hash, partial last byte", op="hash",
                                   **{"in": {"alg": alg, "msg": t["msg"][: 2 * ((t["len"] + 7) // 8)], "bits": t["len"]}},
                                   out={"md": t["md"]}, expect="valid", about=f"hash a {t['len']}-bit message")
                        continue
                    yield dict(**base, fn="hash", op="hash", **{"in": {"alg": alg, "msg": t["msg"][: t["len"] // 4]}},
                               out={"md": t["md"]}, expect="valid", about=f"hash a {t['len'] // 8}-byte message")
                elif tt == "MCT":
                    if t.get("len", 0) % 8:
                        yield dict(**base, fn="Monte Carlo", op="skip", skip="seed length is not a whole number of bytes")
                        continue
                    mct = g.get("mctVersion", "standard")
                    yield dict(**base, fn="Monte Carlo", op="hash.mct", **{"in": {"alg": alg, "msg": t["msg"], "mct": mct}},
                               out={"md": [r["md"] for r in t["resultsArray"]]}, expect="valid",
                               about=f"{len(t['resultsArray'])} chained rounds ({mct})")
                else:
                    yield dict(**base, fn=tt, op="skip", skip="large-data test (gigabytes of input) not run")

    for fname, alg in (("SHAKE-128-FIPS202", "SHAKE-128"), ("SHAKE-256-FIPS202", "SHAKE-256")):
        d = _load(cache, f"acvp/{fname}.json")
        for g in d["testGroups"]:
            tt = g["testType"]
            for t in g["tests"]:
                cid = f"acvp/{fname}/{t['tcId']}"
                base = dict(id=cid, src=src, suite="SHA-3", param=alg)
                if tt in ("AFT", "VOT"):
                    if t["len"] % 8 or t["outLen"] % 8:
                        yield dict(**base, fn=f"{'XOF' if tt == 'AFT' else 'variable output'}, partial last byte", op="hash",
                                   **{"in": {"alg": alg, "msg": t["msg"][: 2 * ((t["len"] + 7) // 8)], "bits": t["len"],
                                             "outbits": t["outLen"]}},
                                   out={"md": t["md"]}, expect="valid", about=f"{t['len']} bits in, {t['outLen']} bits out")
                        continue
                    yield dict(**base, fn="XOF" if tt == "AFT" else "variable output", op="hash",
                               **{"in": {"alg": alg, "msg": t["msg"][: t["len"] // 4], "outlen": t["outLen"] // 8}},
                               out={"md": t["md"]}, expect="valid", about=f"{t['outLen'] // 8} output bytes")
                elif tt == "MCT":
                    yield dict(**base, fn="Monte Carlo", op="shake.mct",
                               **{"in": {"alg": alg, "msg": t["msg"], "minOutLen": g["minOutLen"], "maxOutLen": g["maxOutLen"]}},
                               out={"md": [r["md"] for r in t["resultsArray"]], "outLen": [r["outLen"] for r in t["resultsArray"]]},
                               expect="valid", about=f"{len(t['resultsArray'])} chained rounds")
                else:
                    yield dict(**base, fn=tt, op="skip", skip="large-data test not run")

    for fname, alg in (("HMAC-SHA2-256-2.0", "HMAC-SHA2-256"), ("HMAC-SHA3-256-2.0", "HMAC-SHA3-256")):
        d = _load(cache, f"acvp/{fname}.json")
        for g in d["testGroups"]:
            for t in g["tests"]:
                cid = f"acvp/{fname}/{t['tcId']}"
                base = dict(id=cid, src=src, suite="HMAC", param=alg)
                if t["keyLen"] % 8 or t["msgLen"] % 8 or t["macLen"] % 8:
                    yield dict(**base, fn="MAC", op="skip", skip="bit lengths not a whole number of bytes")
                    continue
                yield dict(**base, fn="MAC", op="hmac", **{"in": {"alg": alg, "key": t["key"], "msg": t["msg"], "maclen": t["macLen"] // 8}},
                           out={"mac": t["mac"]}, expect="valid", about=f"{t['macLen'] // 8}-byte tag")

    d = _load(cache, "acvp/ACVP-AES-GCM-1.0.json")
    for g in d["testGroups"]:
        for t in g["tests"]:
            cid = f"acvp/ACVP-AES-GCM-1.0/{t['tcId']}"
            base = dict(id=cid, src=src, suite="AES-GCM", param=f"AES-{g['keyLen']}")
            why = None
            if g["keyLen"] != 256:
                why = f"{g['keyLen']}-bit keys are not implemented (AES-256 only)"
            elif g["tagLen"] != 128:
                why = f"{g['tagLen']}-bit tags are not offered (128-bit tags only)"
            elif g.get("ivGen", "external") != "external":
                why = "IV generated inside the module (not offered)"
            elif g["payloadLen"] % 8 or g["aadLen"] % 8 or g["ivLen"] % 8:
                why = "bit lengths not a whole number of bytes"
            if why:
                yield dict(**base, fn=g["direction"], op="skip", skip=why)
                continue
            inp = {k: t.get(k, "") for k in ("key", "iv", "aad", "pt", "ct", "tag")}
            yield dict(**base, fn=g["direction"], op="aes_gcm", **{"in": inp}, out={},
                       expect="valid" if t.get("testPassed", True) else "invalid", about=f"{g['direction']}, {g['ivLen'] // 8}-byte IV")


# ------------------------------------------------------------- Wycheproof ---

def wycheproof_cases(cache: Path) -> Iterator[dict]:
    src = "Wycheproof"

    def res(t: dict) -> str:
        return t["result"]

    d = _load(cache, "wycheproof/aes_gcm_test.json")
    for g in d["testGroups"]:
        for t in g["tests"]:
            base = dict(id=f"wycheproof/aes_gcm/{t['tcId']}", src=src, suite="AES-GCM", param=f"AES-{g['keySize']}", fn="AEAD")
            if g["keySize"] != 256 or g["tagSize"] != 128:
                yield dict(**base, op="skip", skip=f"{g['keySize']}-bit key / {g['tagSize']}-bit tag not offered")
                continue
            yield dict(**base, op="aes_gcm", **{"in": {"key": t["key"], "iv": t["iv"], "aad": t["aad"], "pt": t["msg"],
                                                        "ct": t["ct"], "tag": t["tag"]}},
                       out={}, expect=res(t), about=t.get("comment", ""))

    d = _load(cache, "wycheproof/x25519_test.json")
    for g in d["testGroups"]:
        for t in g["tests"]:
            yield dict(id=f"wycheproof/x25519/{t['tcId']}", src=src, suite="X25519", param="X25519", fn="key agreement",
                       op="x25519", **{"in": {"sk": t["private"], "pk": t["public"]}}, out={"ss": t["shared"]},
                       expect=res(t), flags=t.get("flags", []), about=t.get("comment", ""))

    for name, alg in (("hmac_sha3_256_test", "HMAC-SHA3-256"), ("hmac_sha256_test", "HMAC-SHA2-256")):
        d = _load(cache, f"wycheproof/{name}.json")
        for g in d["testGroups"]:
            for t in g["tests"]:
                yield dict(id=f"wycheproof/{name}/{t['tcId']}", src=src, suite="HMAC", param=alg, fn="MAC",
                           op="hmac.check", **{"in": {"alg": alg, "key": t["key"], "msg": t["msg"], "tag": t["tag"]}},
                           out={}, expect=res(t), about=t.get("comment", ""))

    for name, op in (("ecdsa_secp256k1_sha256_bitcoin_test", "ecdsa.verify_der"), ("ecdsa_secp256k1_sha256_p1363_test", "ecdsa.verify")):
        d = _load(cache, f"wycheproof/{name}.json")
        for g in d["testGroups"]:
            pk = g["publicKey"]["uncompressed"]
            for t in g["tests"]:
                base = dict(id=f"wycheproof/{name}/{t['tcId']}", src=src, suite="secp256k1 ECDSA",
                            param="Bitcoin rules (DER, low-S)" if "bitcoin" in name else "raw r||s", fn="verify")
                if op == "ecdsa.verify" and t["result"] == "valid":
                    sig = bytes.fromhex(t["sig"])
                    n = 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFFEBAAEDCE6AF48A03BBFD25E8CD0364141
                    if len(sig) == 64 and int.from_bytes(sig[32:], "big") > n // 2:
                        yield dict(**base, op="skip", skip="valid in general, but high-S signatures are refused on purpose (Bitcoin rule BIP-146)")
                        continue
                yield dict(**base, op=op, **{"in": {"pk": pk, "msg": t["msg"], "sig": t["sig"]}}, out={},
                           expect=res(t), about=t.get("comment", ""))

    for v in (512, 768, 1024):
        param = f"ML-KEM-{v}"
        d = _load(cache, f"wycheproof/mlkem_{v}_test.json")
        for g in d["testGroups"]:
            for t in g["tests"]:
                out = {"k": t["K"]} if t.get("K") else {}
                if t.get("ek"):
                    out["ek"] = _out(t["ek"])
                yield dict(id=f"wycheproof/mlkem_{v}/{t['tcId']}", src=src, suite="ML-KEM", param=param, fn="decapsulation (seed key)",
                           op="mlkem.decaps", **{"in": {"seed": t["seed"], "c": t["c"]}}, out=out, expect=res(t), about=t.get("comment", ""))
        d = _load(cache, f"wycheproof/mlkem_{v}_encaps_test.json")
        for g in d["testGroups"]:
            for t in g["tests"]:
                out = {"c": _out(t["c"]), "k": t["K"]} if t.get("c") else {}
                yield dict(id=f"wycheproof/mlkem_{v}_encaps/{t['tcId']}", src=src, suite="ML-KEM", param=param, fn="encapsulation",
                           op="mlkem.encaps", **{"in": {"ek": t["ek"], "m": t["m"]}}, out=out, expect=res(t), about=t.get("comment", ""))
        d = _load(cache, f"wycheproof/mlkem_{v}_keygen_seed_test.json")
        for g in d["testGroups"]:
            for t in g["tests"]:
                out = {"ek": _out(t["ek"]), "dk": _out(t["dk"])} if t.get("ek") else {}
                yield dict(id=f"wycheproof/mlkem_{v}_keygen/{t['tcId']}", src=src, suite="ML-KEM", param=param, fn="keyGen",
                           op="mlkem.keygen", **{"in": {"seed": t["seed"]}}, out=out, expect=res(t), about=t.get("comment", ""))
        d = _load(cache, f"wycheproof/mlkem_{v}_semi_expanded_decaps_test.json")
        for g in d["testGroups"]:
            for t in g["tests"]:
                out = {"k": t["K"]} if t.get("K") else {}
                yield dict(id=f"wycheproof/mlkem_{v}_expanded/{t['tcId']}", src=src, suite="ML-KEM", param=param,
                           fn="decapsulation (expanded key)", op="mlkem.decaps", **{"in": {"dk": t["dk"], "c": t["c"]}},
                           out=out, expect=res(t), about=t.get("comment", ""))

    for v in (44, 65, 87):
        param = f"ML-DSA-{v}"
        d = _load(cache, f"wycheproof/mldsa_{v}_verify_test.json")
        for g in d["testGroups"]:
            for t in g["tests"]:
                inp = {"pk": g["publicKey"], "message": t["msg"], "context": t.get("ctx", "") or "", "sig": t["sig"]}
                yield dict(id=f"wycheproof/mldsa_{v}_verify/{t['tcId']}", src=src, suite="ML-DSA", param=param, fn="verify",
                           op="mldsa.verify", mode="pure", **{"in": inp}, out={}, expect=res(t), about=t.get("comment", ""))
        for kind in ("seed", "noseed"):
            d = _load(cache, f"wycheproof/mldsa_{v}_sign_{kind}_test.json")
            for g in d["testGroups"]:
                key = {"seed": g.get("privateSeed") or g.get("privateKeySeed")} if kind == "seed" else {"sk": g["privateKey"]}
                for t in g["tests"]:
                    inp = dict(key)
                    if t.get("mu") is not None and t.get("msg") is None:
                        inp["mu"] = t["mu"]
                        mode = "external_mu"
                    else:
                        inp["message"] = t.get("msg", "")
                        inp["context"] = t.get("ctx", "") or ""
                        mode = "pure"
                    if t.get("rnd"):
                        inp["rnd"] = t["rnd"]
                    out = {"sig": _out(t["sig"])} if t.get("sig") else {}
                    yield dict(id=f"wycheproof/mldsa_{v}_sign_{kind}/{t['tcId']}", src=src, suite="ML-DSA", param=param,
                               fn=f"sign ({'seed' if kind == 'seed' else 'expanded'} key)", op="mldsa.sign", mode=mode,
                               **{"in": inp}, out=out, expect=res(t), about=t.get("comment", ""))


# ------------------------------------------------------------------- BIPs ---

def bip_cases(cache: Path) -> Iterator[dict]:
    src = "bitcoin/bips"
    with (cache / "bips/bip340-test-vectors.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            i = row["index"]
            if row["secret key"]:
                yield dict(id=f"bip340/sign/{i}", src=src, suite="BIP-340 Schnorr", param="secp256k1", fn="sign",
                           op="bip340.sign", **{"in": {"sk": row["secret key"], "msg": row["message"], "aux": row["aux_rand"]}},
                           out={"sig": row["signature"].lower(), "pk": row["public key"].lower()}, expect="valid", about=row["comment"])
            yield dict(id=f"bip340/verify/{i}", src=src, suite="BIP-340 Schnorr", param="secp256k1", fn="verify",
                       op="bip340.verify", **{"in": {"pk": row["public key"], "msg": row["message"], "sig": row["signature"]}},
                       out={}, expect="valid" if row["verification result"] == "TRUE" else "invalid", about=row["comment"])

    d = _load(cache, "bips/bip341-wallet-test-vectors.json")
    for n, t in enumerate(d["scriptPubKey"]):
        yield dict(id=f"bip341/scriptPubKey/{n}", src=src, suite="BIP-341 Taproot", param="output", fn="scriptPubKey",
                   op="taproot.output", **{"in": {"internalPubkey": t["given"]["internalPubkey"], "scriptTree": t["given"]["scriptTree"]}},
                   out={"merkleRoot": t["intermediary"]["merkleRoot"], "tweakedPubkey": t["intermediary"]["tweakedPubkey"],
                        "scriptPubKey": t["expected"]["scriptPubKey"], "address": t["expected"]["bip350Address"],
                        "controlBlocks": t["expected"].get("scriptPathControlBlocks", [])},
                   expect="valid", about=t["given"].get("scriptTree") and "key with script tree" or "key only")

    d = _load(cache, "bips/bip360-p2mr_construction.json")
    for t in d["test_vectors"]:
        exp = t["expected"]
        if "error" in exp:
            yield dict(id=f"bip360/construction/{t['id']}", src=src, suite="BIP-360 P2MR", param="output", fn="construction",
                       op="p2mr.output", **{"in": t["given"]}, out={"error": exp["error"]}, expect="invalid",
                       about=t.get("objective", ""))
        else:
            yield dict(id=f"bip360/construction/{t['id']}", src=src, suite="BIP-360 P2MR", param="output", fn="construction",
                       op="p2mr.output", **{"in": t["given"]},
                       out={"leafHashes": t["intermediary"]["leafHashes"], "merkleRoot": t["intermediary"]["merkleRoot"],
                            "scriptPubKey": exp["scriptPubKey"], "address": exp["bip350Address"],
                            "controlBlocks": exp["scriptPathControlBlocks"]},
                       expect="valid", about=t.get("objective", ""))

    d = _load(cache, "bips/bip360-p2mr_spending.json")
    for gi, grp in enumerate(d["scriptPathSpending"]):
        for inp in grp["inputSpending"]:
            yield dict(id=f"bip360/spend/{gi}/{inp['given']['txinIndex']}", src=src, suite="BIP-360 P2MR", param="spend",
                       fn="script-path spend", op="p2mr.spend",
                       **{"in": {"rawUnsignedTx": grp["given"]["rawUnsignedTx"], "utxosSpent": grp["given"]["utxosSpent"],
                                 "input": inp["given"]}},
                       out={"leafHash": inp["intermediary"]["leafHash"], "merkleRoot": inp["intermediary"]["merkleRoot"],
                            "controlBlock": inp["intermediary"]["controlBlock"], "sigHash": inp["intermediary"]["sigHash"],
                            "witness": inp["expected"]["witness"]},
                       expect="valid", about=f"sign and assemble input {inp['given']['txinIndex']}")
    for t in d["invalidSpending"]:
        yield dict(id=f"bip360/invalid/{t['id']}", src=src, suite="BIP-360 P2MR", param="spend", fn="invalid spend",
                   op="p2mr.validate", **{"in": t["given"]}, out={"error": t["expected"]["error"]}, expect="invalid",
                   about=t.get("comment", ""))


# ------------------------------------------------------------------ packs ---

def all_cases(cache: Path) -> list[dict]:
    cases = [*acvp_cases(cache), *wycheproof_cases(cache), *bip_cases(cache)]
    seen = set()
    for c in cases:
        assert c["id"] not in seen, c["id"]
        seen.add(c["id"])
    return cases


def case_size(c: dict) -> int:
    return len(json.dumps(c.get("in", {})))


SLOW_OPS = {"slhdsa.sign"}
BIG_SIG_SETS = ("192f", "256s", "256f")


def select_core(cases: list[dict], per_group_bytes: int = 4_000) -> list[dict]:
    """A selection for the committed pack: every source, operation, parameter set and
    expected verdict at least once (SLH-DSA verification: once per set and verdict),
    then more cases while a small byte budget per group lasts."""
    budget: dict[tuple, int] = defaultdict(int)
    seen: set = set()
    out = []
    for c in cases:
        if c["op"] == "skip":
            continue
        mode = c.get("mode")
        group = (c["src"], c["suite"], c["param"], c.get("fn"), c["op"], mode)
        if c["op"] == "slhdsa.verify":
            group = (c["src"], c["suite"], c["param"], c["op"])
        verdict = group + (c.get("expect"),)
        size = case_size(c)
        first = verdict not in seen
        if c["op"] in SLOW_OPS and not first:
            continue
        if c["op"] == "slhdsa.verify" and (not first or (c["param"].endswith(BIG_SIG_SETS) and c["expect"] != "valid")):
            continue
        if first or budget[group] + size <= per_group_bytes:
            out.append(c)
            budget[group] += size
            seen.add(verdict)
    return out


# How many cases of each operation the web page checks. Only operations that take
# milliseconds in WebAssembly: SLH-DSA key generation for the "f" sets only, no
# Monte Carlo hash chains (those run in CI).
PAGE_QUOTA = {
    "x25519": 400, "ecdsa.verify_der": 400, "ecdsa.verify": 100, "hmac.check": 200, "hmac": 50, "aes_gcm": 105,
    "bip340.sign": 30, "bip340.verify": 30, "hash": 300,
    "mlkem.keygen": 150, "mlkem.encaps": 9, "mlkem.decaps": 9, "mlkem.ekcheck": 6,
    "mldsa.keygen": 75, "mldsa.sign": 160, "mldsa.verify": 9, "slhdsa.keygen": 60, "slhdsa.verify": 3,
}


def select_page(cases: list[dict], max_small_case: int = 900) -> list[dict]:
    taken: dict[str, int] = defaultdict(int)
    out = []
    for c in cases:
        op = c["op"]
        if op not in PAGE_QUOTA or taken[op] >= PAGE_QUOTA[op]:
            continue
        if "bits" in c["in"]:  # messages with a partial last byte are checked in CI only
            continue
        size = case_size(c)
        large_ok = op in ("mlkem.encaps", "mlkem.decaps", "mlkem.ekcheck", "mldsa.verify", "slhdsa.verify")
        if size > (16_000 if large_ok else max_small_case):
            continue
        if op.startswith("slhdsa") and not c["param"].endswith(("128f", "192f", "256f")):
            continue
        if op == "slhdsa.verify" and not c["param"].endswith("128f"):
            continue
        out.append(c)
        taken[op] += 1
    return out


def write_jsonl_gz(path: Path, meta: dict, cases: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with gzip.GzipFile(path, "wb", mtime=0) as gz:  # mtime=0: byte-identical output for the same input
        gz.write((json.dumps({"_meta": meta}, sort_keys=True) + "\n").encode("utf-8"))
        for c in cases:
            gz.write((json.dumps(c, sort_keys=True, separators=(",", ":")) + "\n").encode("utf-8"))


def build_packs(cache: Path, repos: dict, licences: dict, core_pack: Path, site_pack: Path, full_only: bool = False) -> None:
    cases = all_cases(cache)
    meta = {
        "sources": {k: f"{r}@{c}" for k, (r, c) in repos.items()},
        "licences": licences,
        "note": "Inputs are copied from the official files; expected outputs longer than 64 bytes are stored as SHA-256.",
    }
    full = cache / "full.jsonl.gz"
    write_jsonl_gz(full, {**meta, "pack": "full"}, cases)
    print(f"full pack: {len(cases)} cases -> {full} ({full.stat().st_size:,} bytes)")
    if full_only:
        return
    core = select_core(cases)
    write_jsonl_gz(core_pack, {**meta, "pack": "core"}, core)
    print(f"core pack: {len(core)} cases -> {core_pack} ({core_pack.stat().st_size:,} bytes)")
    page = select_page(cases)
    site_pack.parent.mkdir(parents=True, exist_ok=True)
    site_pack.write_text(json.dumps({"_meta": {**meta, "pack": "page"}, "cases": page}, separators=(",", ":")), encoding="utf-8")
    print(f"page pack: {len(page)} cases -> {site_pack} ({site_pack.stat().st_size:,} bytes)")


def committed_packs_differ(cache: Path, core_pack: Path, site_pack: Path) -> list[str]:
    """Names of the committed packs whose cases are not the ones the vector files give.
    Compares the cases, not the compressed bytes, which depend on the zlib version."""
    cases = json.loads(json.dumps(all_cases(cache)))
    with gzip.open(core_pack, "rt", encoding="utf-8") as f:
        next(f)  # the header
        core = [json.loads(line) for line in f]
    page = json.loads(site_pack.read_text(encoding="utf-8"))["cases"]
    return [p.name for p, have, want in ((core_pack, core, select_core(cases)), (site_pack, page, select_page(cases))) if have != want]

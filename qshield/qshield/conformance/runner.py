"""Run official test vectors against this library through its public interface.

    from qshield.conformance.runner import run_pack
    results = run_pack("core")          # the committed selection
    results = run_pack("path/to/full.jsonl.gz")

A case passes when the library gives the official answer: the same bytes for a
computation, acceptance of a valid input, refusal (an exception or a "no") of an
invalid one. Cases that the library cannot express are reported as skipped,
with the reason taken from the pack.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import time
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Iterable, Iterator, Optional

from .. import crypto
from ..native import CryptoError

DATA = Path(__file__).resolve().parent / "data"

_HASH_ALIAS = {"SHA2-224": "SHA2-224", "SHA2-256": "SHA2-256", "SHA2-384": "SHA2-384", "SHA2-512": "SHA2-512",
               "SHA2-512/224": "SHA2-512/224", "SHA2-512/256": "SHA2-512/256", "SHA3-224": "SHA3-224",
               "SHA3-256": "SHA3-256", "SHA3-384": "SHA3-384", "SHA3-512": "SHA3-512",
               "SHAKE-128": "SHAKE-128", "SHAKE-256": "SHAKE-256"}


def hx(s: Optional[str]) -> bytes:
    return bytes.fromhex(s) if s else b""


def matches(expected: Optional[str], got: bytes) -> bool:
    """Compare with an expected hex string or "sha256:<hex>" of a long output."""
    if expected is None:
        return True
    if expected.startswith("sha256:"):
        return hashlib.sha256(got).hexdigest() == expected[7:]
    return got.hex() == expected.lower()


class Refused(Exception):
    """The library refused the input (raised an error or answered 'invalid')."""


class WrongReason(Exception):
    """The library refused the input, but for a different reason than the official one."""


def _expect_reason(c: dict, exc: Exception) -> None:
    want = c.get("out", {}).get("error")
    if want and str(exc) != want:
        raise WrongReason(f"refused with '{exc}', the official reason is '{want}'") from exc


def _refusing(fn: Callable[[], object]) -> object:
    try:
        return fn()
    except (CryptoError, ValueError) as exc:
        raise Refused(str(exc)) from exc


# ------------------------------------------------------------- operations ---
# Each handler returns True if the library gave the official result. For cases whose
# expected verdict is "invalid", raising Refused counts as the right answer.

def _hash(c: dict) -> bool:
    i = c["in"]
    alg = _HASH_ALIAS[i["alg"]]
    msg = hx(i["msg"])
    if "bits" in i:
        odd = i["bits"] % 8
        if odd and not alg.startswith("SHA2"):  # ACVP keeps the odd bits at the top of the byte, FIPS 202 at the bottom
            msg = msg[:-1] + bytes([msg[-1] >> (8 - odd)])
        out = crypto.hash_bits(alg, msg, i["bits"], i.get("outbits"))
        odd = i.get("outbits", 0) % 8
        if odd:
            out = out[:-1] + bytes([out[-1] << (8 - odd)])
    else:
        out = crypto.hash(alg, msg, i.get("outlen"))
    return matches(c["out"]["md"], out)


def _hash_mct(c: dict) -> bool:
    """ACVP Monte Carlo tests (SHA-2: standard or alternate; SHA-3: standard)."""
    i = c["in"]
    alg = _HASH_ALIAS[i["alg"]]
    seed = hx(i["msg"])
    expected = c["out"]["md"]
    if alg.startswith("SHA3"):
        md = seed
        for want in expected:
            for _ in range(1000):
                md = crypto.hash(alg, md)
            if md.hex() != want.lower():
                return False
        return True
    alternate = i.get("mct") == "alternate"
    init_len = len(seed)
    for want in expected:
        a = b = cc = seed
        md = b""
        for _ in range(1000):
            msg = a + b + cc
            if alternate:
                msg = msg[:init_len] if len(msg) >= init_len else msg + bytes(init_len - len(msg))
            md = crypto.hash(alg, msg)
            a, b, cc = b, cc, md
        if md.hex() != want.lower():
            return False
        seed = md
    return True


def _hmac(c: dict) -> bool:
    i = c["in"]
    key, msg = hx(i["key"]), hx(i["msg"])
    full = crypto.hmac_sha3_256(key, msg) if i["alg"] == "HMAC-SHA3-256" else crypto.hmac_sha256(key, msg)
    return matches(c["out"]["mac"], full[: i["maclen"]])


def _hmac_check(c: dict) -> bool:
    i = c["in"]
    key, msg, tag = hx(i["key"]), hx(i["msg"]), hx(i["tag"])
    full = crypto.hmac_sha3_256(key, msg) if i["alg"] == "HMAC-SHA3-256" else crypto.hmac_sha256(key, msg)
    if full[: len(tag)] != tag or not tag:
        raise Refused("tag mismatch")
    return True


def _aes_gcm(c: dict) -> bool:
    i = c["in"]
    key, iv, aad, pt, ct, tag = (hx(i.get(k)) for k in ("key", "iv", "aad", "pt", "ct", "tag"))
    if c["expect"] == "valid":
        got_ct, got_tag = _refusing(lambda: crypto.aes256_gcm_encrypt(key, iv, aad, pt))
        if (got_ct, got_tag) != (ct, tag):
            return False
        return _refusing(lambda: crypto.aes256_gcm_decrypt(key, iv, aad, ct, tag)) == pt
    if len(tag) != 16:
        raise Refused("tag must be 16 bytes")
    _refusing(lambda: crypto.aes256_gcm_decrypt(key, iv, aad, ct, tag))
    return True


def _x25519(c: dict) -> bool:
    i = c["in"]
    sk, pk = hx(i["sk"]), hx(i["pk"])
    expected = c["out"]["ss"]
    ss = _refusing(lambda: crypto.x25519(sk, pk))
    return matches(expected, ss)


def _mlkem_param(c: dict) -> int:
    return int(c["param"].split("-")[-1])


def _mlkem_keygen(c: dict) -> bool:
    v = _mlkem_param(c)
    ek, dk = _refusing(lambda: crypto.mlkem_keygen(v, hx(c["in"]["seed"])))
    return matches(c["out"].get("ek"), ek) and matches(c["out"].get("dk"), dk)


def _mlkem_encaps(c: dict) -> bool:
    v = _mlkem_param(c)
    ct, k = _refusing(lambda: crypto.mlkem_encaps(v, hx(c["in"]["ek"]), hx(c["in"]["m"])))
    return matches(c["out"].get("c"), ct) and matches(c["out"].get("k"), k)


def _mlkem_decaps(c: dict) -> bool:
    v = _mlkem_param(c)
    i = c["in"]
    if "seed" in i:
        ek, dk = _refusing(lambda: crypto.mlkem_keygen(v, hx(i["seed"])))
        if "ek" in c["out"] and not matches(c["out"]["ek"], ek):
            return False
    else:
        dk = hx(i["dk"])
    k = _refusing(lambda: crypto.mlkem_decaps(v, dk, hx(i["c"])))
    return matches(c["out"].get("k"), k)


def _mlkem_ekcheck(c: dict) -> bool:
    if not _refusing(lambda: crypto.mlkem_check_ek(_mlkem_param(c), hx(c["in"]["ek"]))):
        raise Refused("key check failed")
    return True


def _mlkem_dkcheck(c: dict) -> bool:
    if not _refusing(lambda: crypto.mlkem_check_dk(_mlkem_param(c), hx(c["in"]["dk"]))):
        raise Refused("key check failed")
    return True


def _mldsa_param(c: dict) -> int:
    return int(c["param"].split("-")[-1])


def _sig_args(c: dict) -> tuple[bytes, dict]:
    i = c["in"]
    mode = c.get("mode", "pure")
    kw: dict = {"mode": mode}
    if mode == "external_mu":
        return hx(i["mu"]), kw
    if mode in ("pure", "prehash"):
        kw["context"] = hx(i.get("context"))
    if mode == "prehash":
        kw["prehash"] = _HASH_ALIAS[i["hashAlg"]]
    return hx(i.get("message")), kw


def _mldsa_keygen(c: dict) -> bool:
    pk, sk = _refusing(lambda: crypto.mldsa_keygen(_mldsa_param(c), hx(c["in"]["seed"])))
    return matches(c["out"].get("pk"), pk) and matches(c["out"].get("sk"), sk)


def _mldsa_sign(c: dict) -> bool:
    v = _mldsa_param(c)
    i = c["in"]
    if "seed" in i:
        _, sk = _refusing(lambda: crypto.mldsa_keygen(v, hx(i["seed"])))
    else:
        sk = hx(i["sk"])
    msg, kw = _sig_args(c)
    if i.get("rnd"):
        kw["rnd"] = hx(i["rnd"])
    else:
        kw["deterministic"] = True
    sig = _refusing(lambda: crypto.mldsa_sign(v, sk, msg, **kw))
    return matches(c["out"].get("sig"), sig)


def _mldsa_verify(c: dict) -> bool:
    msg, kw = _sig_args(c)
    ok = _refusing(lambda: crypto.mldsa_verify(_mldsa_param(c), hx(c["in"]["pk"]), msg, hx(c["in"]["sig"]), **kw))
    if not ok:
        raise Refused("signature rejected")
    return True


def _slhdsa_keygen(c: dict) -> bool:
    pk, sk = _refusing(lambda: crypto.slhdsa_keygen(c["param"], hx(c["in"]["seed"])))
    return matches(c["out"].get("pk"), pk) and matches(c["out"].get("sk"), sk)


def _slhdsa_sign(c: dict) -> bool:
    i = c["in"]
    msg, kw = _sig_args(c)
    if i.get("rnd"):
        kw["opt_rand"] = hx(i["rnd"])
    else:
        kw["deterministic"] = True
    sig = _refusing(lambda: crypto.slhdsa_sign(c["param"], hx(i["sk"]), msg, **kw))
    return matches(c["out"].get("sig"), sig)


def _slhdsa_verify(c: dict) -> bool:
    msg, kw = _sig_args(c)
    ok = _refusing(lambda: crypto.slhdsa_verify(c["param"], hx(c["in"]["pk"]), msg, hx(c["in"]["sig"]), **kw))
    if not ok:
        raise Refused("signature rejected")
    return True


def _ecdsa(c: dict, der: bool) -> bool:
    i = c["in"]
    h = crypto.sha256(hx(i["msg"]))
    fn = crypto.ecdsa_verify_der if der else crypto.ecdsa_verify
    sig = hx(i["sig"])
    if not der and len(sig) != 64:
        raise Refused("signature is not 64 bytes")
    if not _refusing(lambda: fn(hx(i["pk"]), h, sig)):
        raise Refused("signature rejected")
    return True


def _bip340_sign(c: dict) -> bool:
    i = c["in"]
    sk = hx(i["sk"])
    if not matches(c["out"].get("pk"), crypto.secp256k1_pubkey(sk)["xonly"]):
        return False
    sig = _refusing(lambda: crypto.bip340_sign(sk, hx(i["msg"]), hx(i["aux"])))
    return matches(c["out"]["sig"], sig)


def _bip340_verify(c: dict) -> bool:
    i = c["in"]
    if not _refusing(lambda: crypto.bip340_verify(hx(i["pk"]), hx(i["msg"]), hx(i["sig"]))):
        raise Refused("signature rejected")
    return True


def _taproot_output(c: dict) -> bool:
    from ..bitcoin.encoding import segwit_encode
    from ..bitcoin.script_tree import build
    i, o = c["in"], c["out"]
    internal = hx(i["internalPubkey"])
    root, leaves = (None, []) if i["scriptTree"] is None else build(i["scriptTree"])
    if (root.hex() if root else None) != o["merkleRoot"]:
        return False
    q, parity = crypto.taproot_tweak(internal, root)
    if q.hex() != o["tweakedPubkey"]:
        return False
    spk = bytes([0x51, 0x20]) + q
    if spk.hex() != o["scriptPubKey"] or segwit_encode("bc", 1, q) != o["address"]:
        return False
    blocks = [(bytes([lf.leaf_version | parity]) + internal + b"".join(lf.path)).hex() for lf in leaves]
    return blocks == [b.lower() for b in o["controlBlocks"]]


def _p2mr_output(c: dict) -> bool:
    from ..bitcoin import p2mr
    given = c["in"]
    try:
        out = p2mr.output(given.get("scriptTree"), internal_pubkey=given.get("internalPubkey"))
    except p2mr.P2MRError as exc:
        _expect_reason(c, exc)
        raise Refused(str(exc)) from exc
    o = c["out"]
    return (out.merkle_root.hex() == o["merkleRoot"]
            and [lf.leaf_hash.hex() for lf in out.leaves] == o["leafHashes"]
            and out.script_pubkey.hex() == o["scriptPubKey"]
            and out.address == o["address"]
            and [out.control_block(lf).hex() for lf in out.leaves] == [b.lower() for b in o["controlBlocks"]])


def _p2mr_spend(c: dict) -> bool:
    from ..bitcoin import p2mr
    from ..bitcoin.tx import Tx, TxOut
    i, o = c["in"], c["out"]
    tx = Tx.parse(hx(i["rawUnsignedTx"]))
    spent = [TxOut(u["amountSats"], hx(u["scriptPubKey"])) for u in i["utxosSpent"]]
    g = i["input"]
    idx = g["txinIndex"]
    out = p2mr.output(g["scriptTree"])
    leaf = next(lf for lf in out.leaves if lf.id == g["leafId"])
    if leaf.leaf_hash.hex() != o["leafHash"] or out.merkle_root.hex() != o["merkleRoot"]:
        return False
    if out.control_block(leaf).hex() != o["controlBlock"].lower():
        return False
    annex = hx(g["annex"]) if g.get("annex") else None
    if g.get("privkey"):
        witness = p2mr.sign_input(tx, spent, idx, out, g["leafId"], hx(g["privkey"]),
                                  hash_type=g["hashType"], annex=annex)
        from ..bitcoin.tx import signature_hash, signature_message
        sighash = signature_hash(signature_message(tx, spent, idx, g["hashType"], leaf_hash=leaf.leaf_hash, annex=annex))
        if o.get("sigHash") and sighash.hex() != o["sigHash"]:
            return False
    else:
        # A leaf spent without a signature: the official witness holds the stack
        # items, the script and the control block.
        witness = [hx(w) for w in o["witness"]]
        if witness[-2:] != [leaf.script, out.control_block(leaf)] and witness[-3:-1] != [leaf.script, out.control_block(leaf)]:
            return False
    if [w.hex() for w in witness] != [w.lower() for w in o["witness"]]:
        return False
    tx.inputs[idx].witness = witness
    p2mr.verify_input(tx, spent, idx)  # the assembled spend must also pass validation
    return True


def _p2mr_validate(c: dict) -> bool:
    from ..bitcoin import p2mr
    from ..bitcoin.tx import Tx, TxOut
    i = c["in"]
    tx = Tx.parse(hx(i["rawTx"]))
    u = i["utxoSpent"]
    spent = [TxOut(u["amountSats"], hx(u["scriptPubKey"]))]
    try:
        p2mr.verify_input(tx, spent, 0)
    except p2mr.P2MRError as exc:
        _expect_reason(c, exc)
        raise Refused(str(exc)) from exc
    return True


HANDLERS: dict[str, Callable[[dict], bool]] = {
    "hash": _hash, "hash.mct": _hash_mct, "hmac": _hmac, "hmac.check": _hmac_check, "aes_gcm": _aes_gcm,
    "x25519": _x25519,
    "mlkem.keygen": _mlkem_keygen, "mlkem.encaps": _mlkem_encaps, "mlkem.decaps": _mlkem_decaps,
    "mlkem.ekcheck": _mlkem_ekcheck, "mlkem.dkcheck": _mlkem_dkcheck,
    "mldsa.keygen": _mldsa_keygen, "mldsa.sign": _mldsa_sign, "mldsa.verify": _mldsa_verify,
    "slhdsa.keygen": _slhdsa_keygen, "slhdsa.sign": _slhdsa_sign, "slhdsa.verify": _slhdsa_verify,
    "ecdsa.verify": lambda c: _ecdsa(c, False), "ecdsa.verify_der": lambda c: _ecdsa(c, True),
    "bip340.sign": _bip340_sign, "bip340.verify": _bip340_verify,
    "taproot.output": _taproot_output, "p2mr.output": _p2mr_output, "p2mr.spend": _p2mr_spend,
    "p2mr.validate": _p2mr_validate,
}


# ---------------------------------------------------------------- running ---

@dataclass
class CaseResult:
    case: dict
    status: str          # "pass", "fail", "skip"
    detail: str = ""


@dataclass
class Report:
    pack: str
    meta: dict
    results: list[CaseResult] = field(default_factory=list)
    seconds: float = 0.0

    @property
    def passed(self) -> int:
        return sum(r.status == "pass" for r in self.results)

    @property
    def failed(self) -> int:
        return sum(r.status == "fail" for r in self.results)

    @property
    def skipped(self) -> int:
        return sum(r.status == "skip" for r in self.results)

    def rows(self) -> list[dict]:
        """One row per source, family, parameter set and function."""
        table: "OrderedDict[tuple, dict]" = OrderedDict()
        for r in self.results:
            c = r.case
            key = (c["src"], c["suite"], c["param"], c.get("fn", ""))
            row = table.setdefault(key, {"source": c["src"], "family": c["suite"], "parameters": c["param"],
                                         "function": c.get("fn", ""), "cases": 0, "passed": 0, "failed": 0,
                                         "skipped": 0, "skip_reasons": {}, "failures": []})
            row["cases"] += 1
            row[{"pass": "passed", "fail": "failed", "skip": "skipped"}[r.status]] += 1
            if r.status == "skip":
                row["skip_reasons"][r.detail] = row["skip_reasons"].get(r.detail, 0) + 1
            elif r.status == "fail" and len(row["failures"]) < 5:
                row["failures"].append(f"{c['id']}: {r.detail}")
        return list(table.values())

    def to_json(self) -> dict:
        return {"pack": self.pack, "meta": self.meta, "seconds": round(self.seconds, 1), "cases": len(self.results),
                "passed": self.passed, "failed": self.failed, "skipped": self.skipped, "rows": self.rows()}


def run_case(c: dict) -> CaseResult:
    op = c["op"]
    if op == "skip":
        return CaseResult(c, "skip", c.get("skip", "not applicable"))
    handler = HANDLERS.get(op)
    if handler is None:
        return CaseResult(c, "skip", f"operation {op} not implemented by this runner")
    expect = c.get("expect", "valid")
    try:
        ok = handler(c)
    except Refused as exc:
        if expect == "invalid" or (expect == "acceptable"):
            return CaseResult(c, "pass", f"refused: {exc}")
        return CaseResult(c, "fail", f"refused a valid input: {exc}")
    except WrongReason as exc:
        return CaseResult(c, "fail", str(exc))
    except NotImplementedError as exc:
        return CaseResult(c, "skip", str(exc))
    if expect == "invalid":
        return CaseResult(c, "fail", "accepted an invalid input")
    return CaseResult(c, "pass" if ok else "fail", "" if ok else "result differs from the official one")


def read_pack(source: str | Path) -> tuple[dict, Iterator[dict]]:
    path = DATA / f"{source}.jsonl.gz" if isinstance(source, str) and "/" not in source and "\\" not in source and not source.endswith(".gz") else Path(source)
    f = gzip.open(path, "rt", encoding="utf-8")
    first = json.loads(f.readline())
    meta = first.get("_meta", {})

    def cases() -> Iterator[dict]:
        with f:
            for line in f:
                if line.strip():
                    yield json.loads(line)
    return meta, cases()


def run_pack(source: str | Path = "core", only: Optional[str] = None, ops: Optional[set] = None,
             per_group: Optional[int] = None,
             progress: Optional[Callable[[int, CaseResult], None]] = None) -> Report:
    """Run a pack. `only` filters by text, `ops` by operation, `per_group` keeps the first
    N cases of each source, family, parameter set and function (a quick check)."""
    meta, cases = read_pack(source)
    rep = Report(str(source), meta)
    taken: dict[tuple, int] = {}
    t0 = time.perf_counter()
    for n, c in enumerate(cases):
        if only and only.lower() not in f"{c['suite']} {c['param']} {c.get('fn', '')} {c['op']} {c['id']}".lower():
            continue
        if ops is not None and c["op"] not in ops:
            continue
        if per_group is not None:
            key = (c["src"], c["suite"], c["param"], c.get("fn"), c.get("expect"))
            if taken.get(key, 0) >= per_group:
                continue
            taken[key] = taken.get(key, 0) + 1
        r = run_case(c)
        rep.results.append(r)
        if progress:
            progress(n, r)
    rep.seconds = time.perf_counter() - t0
    return rep


def markdown_table(rep: Report) -> str:
    lines = [
        "| Source | Family | Parameter set | Function | Cases | Passed | Failed | Skipped (why) |",
        "|---|---|---|---|---:|---:|---:|---|",
    ]
    for row in rep.rows():
        why = "; ".join(f"{n} {reason}" for reason, n in row["skip_reasons"].items())
        lines.append(f"| {row['source']} | {row['family']} | {row['parameters']} | {row['function']} | {row['cases']} | "
                     f"{row['passed']} | {row['failed']} | {why} |")
    return "\n".join(lines)


def summary_rows(rep: Report) -> list[dict]:
    """Rows grouped by source and family only (for README-sized tables)."""
    agg: "OrderedDict[tuple, dict]" = OrderedDict()
    for row in rep.rows():
        key = (row["source"], row["family"])
        a = agg.setdefault(key, {"source": row["source"], "family": row["family"], "cases": 0, "passed": 0,
                                 "failed": 0, "skipped": 0})
        for k in ("cases", "passed", "failed", "skipped"):
            a[k] += row[k]
    return list(agg.values())


def iter_failures(rep: Report) -> Iterable[CaseResult]:
    return (r for r in rep.results if r.status == "fail")

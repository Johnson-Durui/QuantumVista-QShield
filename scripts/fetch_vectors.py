"""Download the official test vectors at pinned commits and pack them.

    python scripts/fetch_vectors.py            # download into vectors-cache/ (SHA-256 checked)
    python scripts/fetch_vectors.py --pack     # also rebuild the committed packs
    python scripts/fetch_vectors.py --check-packs   # rebuild them in memory and compare (CI)

Sources (each file is pinned by commit and by SHA-256):
  * NIST ACVP-Server, gen-val/json-files     (public domain, U.S. government work;
    https://github.com/usnistgov/ACVP-Server, see its LICENSE)
  * C2SP Wycheproof, testvectors_v1           (Apache License 2.0)
  * bitcoin/bips: BIP-340, BIP-341, BIP-360   (BSD-2-Clause / BSD-3-Clause per BIP)

Packs (JSON lines, gzip). Every line is one case with its inputs and the
expected result; long expected outputs are stored as "sha256:<hex>".
  * vectors-cache/full.jsonl.gz                       every applicable case (not committed)
  * qshield/qshield/conformance/data/core.jsonl.gz    a committed selection that fits
    a size budget, so `qshield conformance` runs without a network connection
  * site/data/cases.json                              the cases the web page checks

Standard library only.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE = ROOT / "vectors-cache"
CORE_PACK = ROOT / "qshield" / "qshield" / "conformance" / "data" / "core.jsonl.gz"
SITE_PACK = ROOT / "site" / "data" / "cases.json"

ACVP = ("usnistgov/ACVP-Server", "3adf0837732eab0f801b387692b2db2166687208")
WYCHEPROOF = ("C2SP/wycheproof", "cb2308fa39a7451e03405ef4796d62dc9924d82d")
BIPS = ("bitcoin/bips", "0920e60638546bbb982dd5f2b7ad21a9f4617ea6")

LICENCES = {
    ACVP[0]: "NIST ACVP-Server: software and data produced by NIST, not subject to copyright in the United States",
    WYCHEPROOF[0]: "Project Wycheproof: Apache License 2.0",
    BIPS[0]: "bitcoin/bips: each BIP under its stated licence (BIP-340 BSD-2-Clause, BIP-341 BSD-3-Clause, BIP-360 BSD-3-Clause)",
}

def _acvp(name: str, file: str = "internalProjection.json") -> tuple[str, str, str]:
    return ("acvp", f"gen-val/json-files/{name}/{file}", f"acvp/{name}.json")

# (kind, path inside the repository, local file name) -> SHA-256 of the file
FILES: dict[tuple[str, str, str], str] = {
    _acvp("ML-KEM-keyGen-FIPS203"): "",
    _acvp("ML-KEM-encapDecap-FIPS203"): "",
    _acvp("ML-KEM-encapDecap-FIPS203-tr1"): "",
    _acvp("ML-DSA-keyGen-FIPS204"): "",
    _acvp("ML-DSA-sigGen-FIPS204"): "",
    _acvp("ML-DSA-sigGen-FIPS204-tr1"): "",
    _acvp("ML-DSA-sigVer-FIPS204"): "",
    _acvp("SLH-DSA-keyGen-FIPS205"): "",
    _acvp("SLH-DSA-keyGen-FIPS205-tr1", "InternalProjection.json"): "",
    _acvp("SLH-DSA-sigGen-FIPS205"): "",
    _acvp("SLH-DSA-sigGen-FIPS205-tr1"): "",
    _acvp("SLH-DSA-sigVer-FIPS205"): "",
    _acvp("SLH-DSA-sigVer-FIPS205-tr1"): "",
    _acvp("SHA2-224-1.0"): "",
    _acvp("SHA2-256-1.0"): "",
    _acvp("SHA2-384-1.0"): "",
    _acvp("SHA2-512-1.0"): "",
    _acvp("SHA2-512-224-1.0"): "",
    _acvp("SHA2-512-256-1.0"): "",
    _acvp("SHA3-224-2.0"): "",
    _acvp("SHA3-256-2.0"): "",
    _acvp("SHA3-384-2.0"): "",
    _acvp("SHA3-512-2.0"): "",
    _acvp("SHAKE-128-FIPS202"): "",
    _acvp("SHAKE-256-FIPS202"): "",
    _acvp("HMAC-SHA2-256-2.0"): "",
    _acvp("HMAC-SHA3-256-2.0"): "",
    _acvp("ACVP-AES-GCM-1.0"): "",
}
for _name in [
    "aes_gcm_test", "x25519_test", "hmac_sha3_256_test", "hmac_sha256_test",
    "ecdsa_secp256k1_sha256_bitcoin_test", "ecdsa_secp256k1_sha256_p1363_test",
    *[f"mlkem_{v}_{k}" for v in (512, 768, 1024) for k in ("test", "encaps_test", "keygen_seed_test", "semi_expanded_decaps_test")],
    *[f"mldsa_{v}_{k}" for v in (44, 65, 87) for k in ("sign_seed_test", "sign_noseed_test", "verify_test")],
]:
    FILES[("wycheproof", f"testvectors_v1/{_name}.json", f"wycheproof/{_name}.json")] = ""
FILES[("bips", "bip-0340/test-vectors.csv", "bips/bip340-test-vectors.csv")] = ""
FILES[("bips", "bip-0341/wallet-test-vectors.json", "bips/bip341-wallet-test-vectors.json")] = ""
FILES[("bips", "bip-0360/ref-impl/common/tests/data/p2mr_construction.json", "bips/bip360-p2mr_construction.json")] = ""
FILES[("bips", "bip-0360/ref-impl/common/tests/data/p2mr_spending.json", "bips/bip360-p2mr_spending.json")] = ""

PINNED = ROOT / "scripts" / "vectors.lock.json"

REPOS = {"acvp": ACVP, "wycheproof": WYCHEPROOF, "bips": BIPS}


def _url(kind: str, path: str) -> str:
    repo, commit = REPOS[kind]
    return f"https://raw.githubusercontent.com/{repo}/{commit}/{path}"


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_lock() -> dict[str, str]:
    if PINNED.is_file():
        return json.loads(PINNED.read_text(encoding="utf-8"))["sha256"]
    return {}


def fetch(update_lock: bool) -> None:
    lock = load_lock()
    new_lock: dict[str, str] = {}
    for (kind, path, local), _ in FILES.items():
        dest = CACHE / local
        dest.parent.mkdir(parents=True, exist_ok=True)
        want = lock.get(local)
        if dest.is_file() and want and _sha256(dest) == want:
            new_lock[local] = want
            continue
        url = _url(kind, path)
        for attempt in range(3):
            try:
                with urllib.request.urlopen(url, timeout=300) as resp:  # noqa: S310 (pinned GitHub URL)
                    data = resp.read()
                break
            except OSError as exc:
                if attempt == 2:
                    raise SystemExit(f"download failed: {url}: {exc}")
                time.sleep(2 + 3 * attempt)
        got = hashlib.sha256(data).hexdigest()
        if want and got != want and not update_lock:
            raise SystemExit(f"SHA-256 mismatch for {local}: expected {want}, got {got}")
        dest.write_bytes(data)
        new_lock[local] = got
        print(f"fetched {local} ({len(data):,} bytes)")
    if update_lock or not lock:
        PINNED.write_text(json.dumps({
            "comment": "SHA-256 of every vector file; written by scripts/fetch_vectors.py --update-lock",
            "commits": {k: f"{r}@{c}" for k, (r, c) in REPOS.items()},
            "sha256": dict(sorted(new_lock.items())),
        }, indent=1) + "\n", encoding="utf-8")
        print(f"wrote {PINNED.relative_to(ROOT)}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--pack", action="store_true", help="rebuild the committed packs after downloading")
    ap.add_argument("--full-only", action="store_true", help="build only vectors-cache/full.jsonl.gz")
    ap.add_argument("--check-packs", action="store_true", help="fail if the committed packs differ from the vector files")
    ap.add_argument("--update-lock", action="store_true", help="accept new files and rewrite the SHA-256 lock")
    args = ap.parse_args(argv)
    fetch(args.update_lock)
    sys.path.insert(0, str(ROOT / "scripts"))
    from vector_packs import build_packs, committed_packs_differ  # noqa: E402  (same folder)
    full = CACHE / "full.jsonl.gz"
    newest = max(p.stat().st_mtime for p in (PINNED, ROOT / "scripts/vector_packs.py", *CACHE.glob("*/**/*")) if p.is_file())
    if args.pack or args.full_only or args.check_packs or not full.is_file() or full.stat().st_mtime < newest:
        build_packs(CACHE, REPOS, LICENCES, CORE_PACK, SITE_PACK, full_only=not args.pack)
    if args.check_packs:
        differ = committed_packs_differ(CACHE, CORE_PACK, SITE_PACK)
        for name in differ:
            print(f"{name} is not what the vector files give. Run: python scripts/fetch_vectors.py --pack", file=sys.stderr)
        return 1 if differ else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

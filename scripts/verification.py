"""Run the official test vectors; write docs/VERIFICATION.md and the tables of both READMEs from the result.

    python scripts/fetch_vectors.py            # once: downloads and checks the vector files
    python scripts/verification.py             # runs every case (about ten minutes) and writes the page
    python scripts/verification.py --check     # same run, but fails if the committed page differs

The page holds counts only, no times and no dates, so the same code always gives the same page.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "qshield"))

from qshield.conformance import runner  # noqa: E402

PAGE = ROOT / "docs" / "VERIFICATION.md"
FULL = ROOT / "vectors-cache" / "full.jsonl.gz"
SIM_START, SIM_END = "<!-- simulator:start -->", "<!-- simulator:end -->"
WHAT = {
    "acvp": "NIST's Automated Cryptographic Validation Protocol: the official test vectors for the hash, encryption and signature standards of NIST",
    "wycheproof": "C2SP Wycheproof: malformed and borderline inputs, collected from mistakes found in other libraries",
    "bips": "Test vectors of BIP-340 (Schnorr), BIP-341 (Taproot) and the draft BIP-360 (P2MR)",
}


README_GROUPS = [
    (["ML-KEM"], "ML-KEM (FIPS 203)"),
    (["ML-DSA"], "ML-DSA (FIPS 204)"),
    (["SLH-DSA"], "SLH-DSA (FIPS 205)"),
    (["SHA-2", "SHA-3", "HMAC"], "SHA-2, SHA-3, HMAC"),
    (["AES-GCM"], "AES-256-GCM"),
    (["X25519"], "X25519"),
    (["secp256k1 ECDSA", "BIP-340 Schnorr", "BIP-341 Taproot", "BIP-360 P2MR"], "secp256k1, Schnorr, Taproot, P2MR"),
]
README_HEAD = {
    "README.md": ("算法", "考题出自", "考题", "通过", "不通过", "跳过", "合计"),
    "README.en.md": ("Algorithm", "Cases from", "Cases", "Passed", "Failed", "Skipped", "All"),
}
README_SIMULATOR = {
    "README.md": "模拟器不是密码，没有官方考题，所以和独立的工具比：Qiskit、Stim、PyMatching、ldpc 和 NumPy。"
                 "{1} 项比较里有 {0} 项在允许的差异之内，表在 [docs/VERIFICATION.md](docs/VERIFICATION.md) 的末尾。",
    "README.en.md": "There are no official test cases for a simulator, so it is compared with independent tools: Qiskit, Stim, "
                    "PyMatching, ldpc and NumPy. {0} of {1} comparisons are within their limits; the table is at the end of "
                    "[docs/VERIFICATION.md](docs/VERIFICATION.md).",
}
README_BLOCK = re.compile(r"(<!-- evidence:start[^\n]*-->\n).*?(<!-- evidence:end -->)", re.S)


def readme_table(rep: runner.Report, name: str, simulator: str) -> str:
    """The short table of a README: one row per group of algorithms, and one sentence about the simulator."""
    h = README_HEAD[name]
    out = [f"| {h[0]} | {h[1]} | {h[2]} | {h[3]} | {h[4]} | {h[5]} |", "|---|---|---:|---:|---:|---:|"]
    rows, seen = runner.summary_rows(rep), 0
    for families, title in README_GROUPS:
        mine = [r for r in rows if r["family"] in families]
        total = {k: sum(r[k] for r in mine) for k in ("cases", "passed", "failed", "skipped")}
        seen += total["cases"]
        sources = ", ".join(dict.fromkeys(r["source"] for r in mine))
        out.append(f"| {title} | {sources} | {total['cases']:,} | {total['passed']:,} | {total['failed']:,} | {total['skipped']:,} |")
    assert seen == len(rep.results), "a family is missing from README_GROUPS"
    out.append(f"| **{h[6]}** | | **{seen:,}** | **{rep.passed:,}** | **{rep.failed:,}** | **{rep.skipped:,}** |")
    within = re.search(r"(\d+) of (\d+) comparisons are within their limits", simulator)
    if within:
        out += ["", README_SIMULATOR[name].format(within[1], within[2])]
    return "\n".join(out) + "\n"


def source_lines(meta: dict) -> list[str]:
    out = []
    for key, pin in meta["sources"].items():
        repo, commit = pin.split("@")
        out.append(f"- [{repo}](https://github.com/{repo}/tree/{commit}) at `{commit[:12]}`. {WHAT[key]}.")
    return out


def render(rep: runner.Report, simulator: str) -> str:
    total = len(rep.results)
    why = Counter(r.detail for r in rep.results if r.status == "skip")
    summary = ["| Source | Algorithm | Cases | Passed | Failed | Skipped |", "|---|---|---:|---:|---:|---:|"]
    for row in runner.summary_rows(rep):
        summary.append(f"| {row['source']} | {row['family']} | {row['cases']:,} | {row['passed']:,} | {row['failed']:,} | {row['skipped']:,} |")
    summary.append(f"| | **all** | **{total:,}** | **{rep.passed:,}** | **{rep.failed:,}** | **{rep.skipped:,}** |")
    parts = [
        "# Verification",
        "",
        "这一页由 `python scripts/verification.py` 跑完全部官方测试向量后生成，不要手改。CI 会重跑一遍，数字对不上就不通过。",
        "",
        "Written by `python scripts/verification.py` after running every official test vector; do not edit it by hand. "
        "CI runs it again and fails when a number differs.",
        "",
        "## Where the vectors come from",
        "",
        *source_lines(rep.meta),
        "",
        "`scripts/vectors.lock.json` holds the SHA-256 of every file. `scripts/fetch_vectors.py` refuses a file that does not match it.",
        "",
        f"## QShield: {total:,} cases, {rep.passed:,} passed, {rep.failed:,} failed, {rep.skipped:,} skipped",
        "",
        *summary,
        "",
        "A case passes when the C++ library, called through its public Python interface, returns the official answer byte for byte, "
        "or refuses an input that the official file marks as invalid. Nothing falls back to another library: "
        "without the native library every call raises an error.",
        "",
        "These are test vectors, run by the authors of the code. They are not a CAVP certificate, an audit or a side-channel evaluation.",
        "",
        "### Why cases are skipped",
        "",
        "| Cases | Reason |",
        "|---:|---|",
        *(f"| {n:,} | {reason} |" for reason, n in sorted(why.items(), key=lambda kv: (-kv[1], kv[0]))),
        "",
        "### Every parameter set and function",
        "",
        runner.markdown_table(rep),
        "",
        "Repeat it: `python scripts/fetch_vectors.py`, then `qshield conformance --pack vectors-cache/full.jsonl.gz`. "
        "The installed package carries a smaller selection of the same files; `qshield conformance` runs it in a minute or two.",
        "",
        SIM_START,
        simulator.strip(),
        SIM_END,
        "",
    ]
    return "\n".join(parts)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pack", default=str(FULL), help="vector pack to run (default: vectors-cache/full.jsonl.gz)")
    ap.add_argument("--simulator", type=Path, help="Markdown section written by the simulator's reference tests")
    ap.add_argument("--check", action="store_true", help="do not write; fail if the committed page differs")
    ap.add_argument("--json", type=Path, help="also write the result as JSON")
    ap.add_argument("--out", type=Path, default=PAGE)
    a = ap.parse_args()
    if a.pack != "core" and not Path(a.pack).is_file():
        print(f"{a.pack} is missing. Run: python scripts/fetch_vectors.py", file=sys.stderr)
        return 2

    def tick(done: int, *_: object) -> None:
        if done % 1000 == 0:
            print(f"  {done:,} cases", file=sys.stderr, flush=True)

    rep = runner.run_pack(a.pack, progress=tick)
    old = PAGE.read_text(encoding="utf-8") if PAGE.is_file() else ""
    kept = re.search(re.escape(SIM_START) + r"\n(.*?)\n?" + re.escape(SIM_END), old, re.S)
    simulator = a.simulator.read_text(encoding="utf-8") if a.simulator else (kept.group(1) if kept else "")
    pages = {PAGE if a.check else a.out: render(rep, simulator)}
    if a.pack == str(FULL):
        for name in README_HEAD:
            text = (ROOT / name).read_text(encoding="utf-8")
            if not README_BLOCK.search(text):
                print(f"{name} has lost its evidence:start and evidence:end marks", file=sys.stderr)
                return 1
            pages[ROOT / name] = README_BLOCK.sub(lambda m, n=name: m[1] + readme_table(rep, n, simulator) + m[2], text)
    if a.json:
        a.json.write_text(json.dumps(rep.to_json(), indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for r in runner.iter_failures(rep):
        print(f"FAIL {r.case['id']}: {r.detail}", file=sys.stderr)
    print(f"{len(rep.results):,} cases, {rep.passed:,} passed, {rep.failed:,} failed, {rep.skipped:,} skipped, {rep.seconds:.0f} s")
    for path, text in pages.items():
        if not a.check:
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"wrote {path}")
        elif not path.is_file() or path.read_text(encoding="utf-8") != text:
            print(f"{path.relative_to(ROOT)} differs from this run. Run python scripts/verification.py and commit it.", file=sys.stderr)
            return 1
    return 1 if rep.failed else 0


if __name__ == "__main__":
    raise SystemExit(main())

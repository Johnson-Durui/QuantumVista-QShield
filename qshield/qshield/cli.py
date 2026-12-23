"""Command line: python -m qshield <command>.

    doctor          is the library there, and does it give official answers?
    conformance     run the official test vectors and print the table
    keygen / keys   create and list keys (private keys encrypted with your passphrase)
    sign / verify   ML-DSA and SLH-DSA signatures of a file
    encrypt / decrypt   QSENV1 envelopes (this project's own format)
    scan            look for quantum-vulnerable and weak cryptography in code
    address         what a Bitcoin address reveals
    p2mr            build a BIP-360 P2MR output from a script tree (JSON)
    serve           the same functions as a local HTTP API (127.0.0.1 only unless --allow-remote)

Exit code: 0 done; 1 the answer is no (invalid signature, changed envelope, findings); 2 it could not be done.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import json
import os
import sys
from pathlib import Path

from . import __version__
from .keystore import KeyStoreError
from .native import CryptoError, NativeCoreUnavailable


def _out(obj) -> None:
    print(json.dumps(obj, indent=2, ensure_ascii=False))


def _passphrase(args, confirm: bool = False) -> str:
    if args.passphrase_env:
        value = os.environ.get(args.passphrase_env)
        if not value:
            raise KeyStoreError(f"environment variable {args.passphrase_env} is empty")
        return value
    first = getpass.getpass("Passphrase: ")
    if confirm and getpass.getpass("Repeat it: ") != first:
        raise KeyStoreError("the two passphrases differ")
    return first


def _key_id(store, name: str) -> str:
    """A key may be named by its id or, when only one key carries it, by its label."""
    records = store.list()
    if any(r.id == name for r in records):
        return name
    found = [r.id for r in records if r.label == name]
    if len(found) == 1:
        return found[0]
    raise KeyStoreError(f"{len(found)} keys are labelled {name!r}; use the id" if found else f"no key {name!r}; `qshield keys` lists them")


def _json_file(name: str):
    try:
        return json.loads(Path(name).read_text(encoding="utf-8"))
    except ValueError as exc:
        raise ValueError(f"{name} is not JSON: {exc}") from exc


def _key_line(rec) -> str:
    return f"{rec.id}  {rec.label:<16}  {rec.algorithm:<18}  {rec.public_json()['fingerprint']}{'  revoked' if rec.revoked else ''}"


def _library_or_exit():
    from .native import info
    return info()  # raises NativeCoreUnavailable, which main() turns into its message and exit code 2


# ------------------------------------------------------------------ commands ---

def cmd_doctor(args) -> int:
    lib = _library_or_exit()
    from .conformance.runner import run_pack
    quick = {"hash", "hmac", "aes_gcm", "x25519", "mlkem.keygen", "mlkem.encaps", "mlkem.decaps", "mldsa.keygen",
             "mldsa.verify", "slhdsa.keygen", "ecdsa.verify_der", "bip340.verify", "p2mr.output"}
    rep = run_pack("core", ops=quick, per_group=1)
    ok = rep.failed == 0 and rep.passed > 0
    if args.json:
        _out({"qshield": __version__, "library": lib, "official_vectors_quick_check": {
            "cases": len(rep.results), "passed": rep.passed, "failed": rep.failed, "skipped": rep.skipped},
            "status": "ok" if ok else "FAILED"})
        return 0 if ok else 1
    extras = ", ".join(name for name in ("avx2", "openmp") if lib.get(name)) or "portable"
    print(f"QShield {__version__}, Python {sys.version.split()[0]}")
    print(f"native library {lib['version']} ({lib['compiler']}, {extras}): {lib['path']}")
    print(f"{'ok' if ok else 'FAILED'}: {rep.passed} of {len(rep.results)} official test vectors, one or more of every kind. "
          "`qshield conformance` runs them all.")
    return 0 if ok else 1


def cmd_conformance(args) -> int:
    _library_or_exit()
    from .conformance.runner import markdown_table, run_pack, summary_rows
    pack = args.pack
    last = [0]

    def progress(n, r):
        if not args.quiet and n - last[0] >= 200:
            last[0] = n
            print(f"  ... {n} cases", file=sys.stderr)

    rep = run_pack(pack, only=args.only, progress=progress)
    print(f"Official test vectors ({rep.meta.get('pack', pack)} pack): {len(rep.results)} cases, "
          f"{rep.passed} passed, {rep.failed} failed, {rep.skipped} skipped, {rep.seconds:.0f} s")
    for row in summary_rows(rep):
        print(f"  {row['source']:<13} {row['family']:<18} {row['passed']:>6} / {row['cases'] - row['skipped']:<6}"
              f"{'  skipped ' + str(row['skipped']) if row['skipped'] else ''}")
    for row in rep.rows():
        for f in row["failures"]:
            print("  FAILED", f, file=sys.stderr)
    if args.json:
        Path(args.json).write_text(json.dumps(rep.to_json(), indent=1), encoding="utf-8")
    if args.markdown:
        Path(args.markdown).write_text(markdown_table(rep) + "\n", encoding="utf-8")
    return 0 if rep.failed == 0 else 1


def cmd_keygen(args) -> int:
    _library_or_exit()
    from .keystore import KeyStore
    rec = KeyStore().create(args.label or args.algorithm, args.algorithm, _passphrase(args, confirm=True))
    if args.json:
        _out(rec.public_json())
    else:
        print(f'{rec.algorithm} key "{rec.label}", id {rec.id}')
        print(f"public key {len(rec.public_key)} bytes, fingerprint {rec.public_json()['fingerprint']}")
    return 0


def cmd_keys(args) -> int:
    from .keystore import KeyStore
    records = KeyStore().list()
    if args.json:
        _out([r.public_json() for r in records])
    else:
        head = f"{'id':<16}  {'label':<16}  {'algorithm':<18}  fingerprint of the public key"
        print("\n".join([head, *map(_key_line, records)]) if records else "no keys yet; make one with `qshield keygen`")
    return 0


def cmd_sign(args) -> int:
    _library_or_exit()
    from .keystore import KeyStore
    ks = KeyStore()
    key, message = _key_id(ks, args.key), Path(args.file).read_bytes()  # before asking for the passphrase
    sig = ks.sign(key, _passphrase(args), message, args.context.encode("utf-8"))
    out = Path(args.out or (args.file + ".sig"))
    out.write_bytes(sig)
    print(f"wrote {out} ({len(sig)} bytes)")
    return 0


def cmd_verify(args) -> int:
    _library_or_exit()
    from .keystore import KeyStore
    ks = KeyStore()
    rec = ks.get(_key_id(ks, args.key))
    ok = ks.verify(rec.algorithm, rec.public_key, Path(args.file).read_bytes(), Path(args.signature).read_bytes(),
                   args.context.encode("utf-8"))
    note = f" (key revoked on {rec.revoked['at']}: {rec.revoked['reason']})" if rec.revoked and ok else ""
    print(("valid" if ok else "INVALID") + note)
    return 0 if ok else 1


def cmd_encrypt(args) -> int:
    _library_or_exit()
    from .keystore import KeyStore
    aad = args.aad.encode("utf-8")
    ks = KeyStore()
    key = _key_id(ks, args.key)
    env = ks.encrypt(key, Path(args.file).read_bytes(), aad)
    doc = {"format": "QSENV1", "key": key, "aad": base64.b64encode(aad).decode(),
           **{k: base64.b64encode(getattr(env, k)).decode() for k in
              ("ephemeral_public_key", "mlkem_ciphertext", "nonce", "tag", "ciphertext")}}
    out = Path(args.out or (args.file + ".qsenv"))
    out.write_text(json.dumps(doc, indent=1), encoding="utf-8")
    print(f"wrote {out}")
    return 0


def cmd_decrypt(args) -> int:
    _library_or_exit()
    from . import crypto
    from .keystore import KeyStore
    try:
        doc = _json_file(args.file)
        env = crypto.Envelope(*(base64.b64decode(doc[k]) for k in
                                ("ephemeral_public_key", "mlkem_ciphertext", "nonce", "tag", "ciphertext")))
        aad = base64.b64decode(doc.get("aad", ""))
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        raise ValueError(f"{args.file} is not a QSENV1 file") from exc
    ks = KeyStore()
    key = _key_id(ks, args.key)
    try:
        pt = ks.decrypt(key, _passphrase(args), env, aad)
    except crypto.AuthenticationFailed:
        print("refused: the envelope was changed, or it was made for another key", file=sys.stderr)
        return 1
    out = Path(args.out or args.file.removesuffix(".qsenv") + ".decrypted")
    out.write_bytes(pt)
    print(f"wrote {out} ({len(pt)} bytes)")
    return 0


def cmd_scan(args) -> int:
    from .scanner import scan_path
    rep = scan_path(args.path)
    data = rep.to_json()
    if args.json:
        Path(args.json).write_text(json.dumps(data, indent=1), encoding="utf-8")
    for f in rep.findings:
        print(f"{f.file}:{f.line}: {f.algorithm} ({f.severity}) -> {f.advice}\n    {f.text}")
    skipped = sum(rep.files_skipped.values())
    print(f"\n{rep.files_scanned} files scanned, {skipped} skipped "
          f"({', '.join(f'{n} {r}' for r, n in rep.files_skipped.items()) or 'none'}); "
          f"{len(rep.findings)} findings, {rep.quantum_vulnerable} quantum-vulnerable")
    if rep.files_scanned == 0:
        return 2
    return 1 if rep.findings else 0


def cmd_address(args) -> int:
    from .bitcoin.addresses import classify
    try:
        _out(classify(args.address).__dict__)
    except ValueError as exc:
        print(f"not a valid Bitcoin address: {exc}", file=sys.stderr)
        return 1
    return 0


def cmd_p2mr(args) -> int:
    _library_or_exit()
    from .bitcoin import p2mr
    out = p2mr.output(_json_file(args.tree), hrp=args.hrp)
    _out({"merkle_root": out.merkle_root.hex(), "script_pubkey": out.script_pubkey.hex(), "address": out.address,
          "leaves": [{"id": lf.id, "leaf_version": lf.leaf_version, "leaf_hash": lf.leaf_hash.hex(),
                      "control_block": out.control_block(lf).hex()} for lf in out.leaves]})
    return 0


def cmd_serve(args) -> int:
    _library_or_exit()
    loopback = {"127.0.0.1", "localhost", "::1"}
    if args.host not in loopback and not args.allow_remote:
        print(f"error: refusing to listen on {args.host}: other computers could reach your keys. "
              "Use --allow-remote if you really mean it.", file=sys.stderr)
        return 2
    try:
        import uvicorn
    except ImportError:
        print("The local API needs two more packages: pip install \"./qshield[server]\"", file=sys.stderr)
        return 2
    from .server.app import create_app
    app, token = create_app(host=args.host, port=args.port)
    if args.host not in loopback:
        print("Warning: this is plain HTTP. Anyone who can listen on the network can read the token and your passphrases.",
              file=sys.stderr)
    shown = "127.0.0.1" if args.host in ("0.0.0.0", "::") else args.host
    print(f"QShield {__version__}: listening on http://{shown}:{args.port}\n"
          f"Send this header with every request, it changes at each start:  X-QShield-Token: {token}\n"
          f"Without it only http://{shown}:{args.port}/api/health answers. Stop with Ctrl+C.",
          flush=True)  # the output may be a file or a pipe, and the server never returns
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="qshield", description=__doc__.splitlines()[0])
    ap.add_argument("--version", action="version", version=f"qshield {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    p = sub.add_parser("doctor", help="check the native library with a quick set of official vectors")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_doctor)

    p = sub.add_parser("conformance", help="run the official test vectors")
    p.add_argument("--pack", default="core", help="'core' (included), or the path of a full pack (scripts/fetch_vectors.py)")
    p.add_argument("--only", help="only cases whose family, parameter set or operation contains this text")
    p.add_argument("--json", help="write the full result as JSON")
    p.add_argument("--markdown", help="write the table as Markdown")
    p.add_argument("--quiet", action="store_true")
    p.set_defaults(fn=cmd_conformance)

    def with_pass(p):
        p.add_argument("--passphrase-env", help="read the passphrase from this environment variable instead of asking")
        return p

    p = with_pass(sub.add_parser("keygen", help="create a key"))
    p.add_argument("--algorithm", default="ML-DSA-65")
    p.add_argument("--label", default="")
    p.add_argument("--json", action="store_true", help="print the whole public key as JSON")
    p.set_defaults(fn=cmd_keygen)
    p = sub.add_parser("keys", help="list keys")
    p.add_argument("--json", action="store_true", help="print the whole public keys as JSON")
    p.set_defaults(fn=cmd_keys)

    p = with_pass(sub.add_parser("sign", help="sign a file"))
    p.add_argument("--key", required=True, help="id or label of the key")
    p.add_argument("--context", default="")
    p.add_argument("--out")
    p.add_argument("file")
    p.set_defaults(fn=cmd_sign)

    p = sub.add_parser("verify", help="verify a signature")
    p.add_argument("--key", required=True, help="id or label of the key")
    p.add_argument("--context", default="")
    p.add_argument("--signature", required=True)
    p.add_argument("file")
    p.set_defaults(fn=cmd_verify)

    p = sub.add_parser("encrypt", help="encrypt a file to a QSENV1 key")
    p.add_argument("--key", required=True, help="id or label of the key")
    p.add_argument("--aad", default="")
    p.add_argument("--out")
    p.add_argument("file")
    p.set_defaults(fn=cmd_encrypt)

    p = with_pass(sub.add_parser("decrypt", help="decrypt a .qsenv file"))
    p.add_argument("--key", required=True, help="id or label of the key")
    p.add_argument("--out")
    p.add_argument("file")
    p.set_defaults(fn=cmd_decrypt)

    p = sub.add_parser("scan", help="find quantum-vulnerable and weak cryptography")
    p.add_argument("path")
    p.add_argument("--json")
    p.set_defaults(fn=cmd_scan)

    p = sub.add_parser("address", help="what a Bitcoin address reveals")
    p.add_argument("address")
    p.set_defaults(fn=cmd_address)

    p = sub.add_parser("p2mr", help="build a BIP-360 P2MR output from a script tree in JSON")
    p.add_argument("tree")
    p.add_argument("--hrp", default="bc")
    p.set_defaults(fn=cmd_p2mr)

    p = sub.add_parser("serve", help="offer the same functions as an HTTP API on this computer")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8788)
    p.add_argument("--allow-remote", action="store_true", help="allow listening on a non-loopback address")
    p.set_defaults(fn=cmd_serve)
    return ap


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    args = build_parser().parse_args(argv)
    try:
        return int(args.fn(args) or 0)
    except OSError as exc:  # a missing file, a folder instead of a file, no permission
        print(f"error: {exc.filename}: {exc.strerror}" if exc.filename and exc.strerror else f"error: {exc}", file=sys.stderr)
    except (ValueError, CryptoError, NativeCoreUnavailable) as exc:  # KeyStoreError and P2MRError are ValueErrors
        print(f"error: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        return 130
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

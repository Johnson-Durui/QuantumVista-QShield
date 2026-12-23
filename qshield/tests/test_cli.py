"""The commands of the README, run one after the other in an empty folder."""
import json

import pytest

from qshield.cli import main


@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("QSHIELD_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SECRET_FOR_TEST", "only for this test")
    monkeypatch.chdir(tmp_path)
    (tmp_path / "note.txt").write_text("hello", encoding="utf-8")
    return tmp_path


def run(line):
    return main(line.split())


def test_sign_a_file_and_notice_a_change(folder, capsys):
    assert run("keygen --label me --passphrase-env SECRET_FOR_TEST") == 0
    assert run("keys") == 0
    assert "ML-DSA-65" in capsys.readouterr().out
    assert run("sign note.txt --key me --passphrase-env SECRET_FOR_TEST") == 0
    assert (folder / "note.txt.sig").stat().st_size == 3309
    assert run("verify note.txt --key me --signature note.txt.sig") == 0
    (folder / "note.txt").write_text("hellp", encoding="utf-8")
    assert run("verify note.txt --key me --signature note.txt.sig") == 1
    assert capsys.readouterr().out.splitlines()[-1] == "INVALID"


def test_encrypt_and_decrypt_a_file(folder, capsys):
    assert run("keygen --algorithm QSENV1 --label box --passphrase-env SECRET_FOR_TEST") == 0
    assert run("encrypt note.txt --key box") == 0
    assert run("decrypt note.txt.qsenv --key box --passphrase-env SECRET_FOR_TEST") == 0
    assert (folder / "note.txt.decrypted").read_text(encoding="utf-8") == "hello"
    doc = json.loads((folder / "note.txt.qsenv").read_text(encoding="utf-8"))
    doc["ciphertext"] = ("A" if doc["ciphertext"][0] != "A" else "B") + doc["ciphertext"][1:]
    (folder / "note.txt.qsenv").write_text(json.dumps(doc), encoding="utf-8")
    assert run("decrypt note.txt.qsenv --key box --passphrase-env SECRET_FOR_TEST --out again.txt") == 1
    assert not (folder / "again.txt").exists()


def refused(line, capsys, words):
    """One sentence on the error output and exit code 2: not done. (1 means done, and the answer is no.)"""
    capsys.readouterr()
    assert run(line) == 2, line
    got = capsys.readouterr()
    assert got.err.startswith("error: ") and words in got.err and got.err.count("\n") == 1 and not got.out, (line, got)


def test_a_key_is_found_by_label_only_when_that_is_unambiguous(folder, capsys):
    for _ in range(2):
        assert run("keygen --label twin --passphrase-env SECRET_FOR_TEST") == 0
    refused("sign note.txt --key twin --passphrase-env SECRET_FOR_TEST", capsys, "2 keys are labelled 'twin'")
    refused("sign note.txt --key nobody --passphrase-env SECRET_FOR_TEST", capsys, "no key 'nobody'")


def test_mistakes_get_one_sentence_and_no_traceback(folder, capsys, monkeypatch):
    monkeypatch.setenv("WRONG", "not the passphrase")
    monkeypatch.delenv("UNSET", raising=False)
    assert run("keygen --label me --passphrase-env SECRET_FOR_TEST") == 0
    assert run("keygen --label box --algorithm QSENV1 --passphrase-env SECRET_FOR_TEST") == 0
    assert run("sign note.txt --key me --passphrase-env SECRET_FOR_TEST") == 0
    assert run("encrypt note.txt --key box") == 0
    (folder / "half.qsenv").write_text('{"format": "QSENV1"}', encoding="utf-8")
    (folder / "leaf.json").write_text('{"leafVersion": 192}', encoding="utf-8")
    secret = "--passphrase-env SECRET_FOR_TEST"
    for line, words in {
        "sign note.txt --key me --passphrase-env WRONG": "wrong passphrase",
        "decrypt note.txt.qsenv --key box --passphrase-env WRONG": "wrong passphrase",
        "sign note.txt --key me --passphrase-env UNSET": "UNSET is empty",
        f"sign missing.txt --key me {secret}": "missing.txt",
        f"sign home --key me {secret}": "home",
        f"sign note.txt --key box {secret}": "QSENV1 is not a signature algorithm",
        "verify missing.txt --key me --signature note.txt.sig": "missing.txt",
        "verify note.txt --key me --signature missing.sig": "missing.sig",
        "verify note.txt --key box --signature note.txt.sig": "QSENV1 is not a signature algorithm",
        "encrypt missing.txt --key box": "missing.txt",
        "encrypt note.txt --key me": "needs a QSENV1 key",
        f"decrypt missing.qsenv --key box {secret}": "missing.qsenv",
        f"decrypt note.txt --key box {secret}": "note.txt is not a QSENV1 file",
        f"decrypt note.txt.sig --key box {secret}": "note.txt.sig is not a QSENV1 file",
        f"decrypt half.qsenv --key box {secret}": "half.qsenv is not a QSENV1 file",
        f"decrypt note.txt.qsenv --key me {secret}": "needs a QSENV1 key",
        f"keygen --algorithm RSA {secret}": "algorithm must be one of",
        f"sign note.txt --key me --context {'x' * 256} {secret}": "255 bytes",
        "p2mr missing.json": "missing.json",
        "p2mr note.txt": "note.txt is not JSON",
        "p2mr leaf.json": 'needs "script"',
        "scan missing": "missing",
        "conformance --pack missing.jsonl.gz": "missing.jsonl.gz",
        "conformance --pack note.txt": "note.txt",
        "address nonsense": "not a valid Bitcoin address",
    }.items():
        if line.startswith("address"):  # a check with the answer no
            assert run(line) == 1 and words in capsys.readouterr().err
        else:
            refused(line, capsys, words)

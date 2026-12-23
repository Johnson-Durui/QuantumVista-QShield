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


def test_a_key_is_found_by_label_only_when_that_is_unambiguous(folder):
    for _ in range(2):
        assert run("keygen --label twin --passphrase-env SECRET_FOR_TEST") == 0
    with pytest.raises(SystemExit, match="2 keys are labelled"):
        run("sign note.txt --key twin --passphrase-env SECRET_FOR_TEST")
    with pytest.raises(SystemExit, match="no key 'nobody'"):
        run("sign note.txt --key nobody --passphrase-env SECRET_FOR_TEST")

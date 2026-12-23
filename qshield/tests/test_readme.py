"""Hold the READMEs to the program: run their Python examples, replay their terminal session."""
import re
from pathlib import Path

import pytest

from qshield.cli import main
from qshield.keystore import _patiently
from test_scanner import VULNERABLE

ROOT = Path(__file__).resolve().parents[1]
HEX = re.compile(r"[0-9a-f]{16,}")


@pytest.mark.parametrize("name", ["README.md", "README.en.md"])
def test_python_examples_run(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)```", text, re.S)
    assert blocks, "no example found"
    for code in blocks:
        exec(compile(code, name, "exec"), {})
    assert f"{len(VULNERABLE)} " in text and len(VULNERABLE) == 30


def replay(commands, folder, monkeypatch, capsys):
    """Run the commands of a session in an empty folder and return the terminal's text."""
    monkeypatch.setenv("QSHIELD_HOME", str(folder / "home"))
    monkeypatch.chdir(folder)
    monkeypatch.setattr("getpass.getpass", lambda prompt="": print(prompt.rstrip()) or "only for this test")
    note = folder / "note.txt"
    note.write_text("I will bring the car back at eight tomorrow morning.\n", encoding="utf-8")
    shown = []
    for line in commands:
        shown.append(line)
        if line == "# now change one word in note.txt":
            changed = note.read_text(encoding="utf-8").replace("eight", "nine")
            _patiently(lambda: note.write_text(changed, encoding="utf-8"))
        else:
            program, *args = line.removeprefix("$ ").split()
            assert program == "qshield"
            main(args)
        shown += capsys.readouterr().out.splitlines()
    return "\n".join(shown) + "\n"


@pytest.mark.parametrize("path", [ROOT / "README.md", ROOT / "README.en.md", ROOT.parent / "README.md", ROOT.parent / "README.en.md"],
                         ids=lambda p: f"{p.parent.name}/{p.name}")
def test_the_terminal_session_is_real(path, tmp_path, monkeypatch, capsys):
    session = re.search(r"```console\n(\$ qshield keygen.*?)```", path.read_text(encoding="utf-8"), re.S)
    assert session, "the README has lost its session"
    commands = [line for line in session[1].splitlines() if line.startswith(("$ ", "# "))]
    real = replay(commands, tmp_path, monkeypatch, capsys)
    assert HEX.sub("#", session[1]) == HEX.sub("#", real)  # ids and fingerprints differ every time


@pytest.mark.parametrize("name,total", [("README.md", "合计"), ("README.en.md", "All")])
def test_the_headline_numbers_are_those_of_the_table(name, total):
    """The table is written by scripts/verification.py; the sentence that quotes it is written by hand."""
    text = (ROOT.parent / name).read_text(encoding="utf-8")
    row = re.search(rf"^\| \*\*{total}\*\* \|(.*)$", text, re.M).group(1)
    numbers = re.findall(r"[\d,]+", row)
    assert len(numbers) == 4
    sentence = next(line for line in text.splitlines() if line.startswith("- ") and "Wycheproof" in line)
    assert re.findall(r"\d[\d,]*\d|\d", sentence.split("](")[0]) == numbers

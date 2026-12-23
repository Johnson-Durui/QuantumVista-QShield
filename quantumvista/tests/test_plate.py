"""`quantumvista shor`: the plate in the terminal, and the README's copy of it."""

import re
from pathlib import Path

import pytest

from quantumvista.cli import main
from quantumvista.verticals.plate import bright_spots, report
from quantumvista.verticals.shor_ecdlp import multiply_point, run_shor_ecdlp

ROOT = Path(__file__).resolve().parents[2]


def test_every_secret_key_is_read_off_the_plate():
    for d in range(1, 31):
        text, found = report(multiply_point(43, 0, 7, (2, 12), d))
        assert found == d, text


def test_the_bright_spots_are_the_thirty_one_steps_on_the_line():
    q = multiply_point(43, 0, 7, (2, 12), 12)
    run = run_shor_ecdlp(43, 0, 7, (2, 12), secret_d=None, register_bits=7, runs=0, public_key=q)
    spots = bright_spots(run["probability_map"], 31)
    assert len(spots) == 31 and all((y - 12 * x) % 31 == 0 for x, y in spots)


def test_a_public_key_is_enough(capsys):
    assert main(["shor", "--public-key", "37,36"]) == 0
    from_public = capsys.readouterr().out
    assert main(["shor"]) == 0
    assert capsys.readouterr().out == from_public and "the secret key is 12" in from_public


@pytest.mark.parametrize("wrong", [["--secret", "0"], ["--secret", "31"], ["--public-key", "1"], ["--public-key", "1,1"]])
def test_wrong_input_is_refused(wrong, capsys):
    assert main(["shor", *wrong]) == 2
    assert capsys.readouterr().err.startswith("error: ")


@pytest.mark.parametrize("name", ["README.md", "README.en.md"])
def test_the_readme_shows_the_real_output(name, capsys):
    shown = re.search(r"```console\n\$ quantumvista shor\n(.*?)```", (ROOT / name).read_text(encoding="utf-8"), re.S)
    assert shown, "the README has lost its example"
    main(["shor"])
    assert capsys.readouterr().out == shown[1]

"""Run the Python examples of both READMEs, and hold their claims about the scanner to the tests."""
import re
from pathlib import Path

import pytest

from test_scanner import VULNERABLE

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("name", ["README.md", "README.en.md"])
def test_python_examples_run(name):
    text = (ROOT / name).read_text(encoding="utf-8")
    blocks = re.findall(r"```python\n(.*?)```", text, re.S)
    assert blocks, "no example found"
    for code in blocks:
        exec(compile(code, name, "exec"), {})
    assert f"{len(VULNERABLE)} " in text and len(VULNERABLE) == 30

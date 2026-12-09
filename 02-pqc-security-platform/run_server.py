"""Convenience launcher for 量盾 QShield PQC Enterprise v1.0 (default port 8788)."""

from __future__ import annotations

import os
import sys

from qshield.cli import main

if __name__ == "__main__":
    host = os.environ.get("QSHIELD_HOST", "127.0.0.1")
    port = os.environ.get("QSHIELD_PORT", "8788")
    raise SystemExit(main(["serve", "--host", host, "--port", port, *sys.argv[1:]]))

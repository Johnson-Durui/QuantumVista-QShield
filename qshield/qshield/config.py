"""Runtime configuration for 量盾 QShield PQC Enterprise v2.0."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

PACKAGE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = PACKAGE_DIR.parent


@dataclass(frozen=True)
class QShieldSettings:
    """Immutable application settings loaded from environment or overrides."""

    host: str = "127.0.0.1"
    port: int = 8788
    db_url: str = ""
    workspace_root: Path = PROJECT_ROOT
    web_dist_dir: Path = PROJECT_ROOT / "web_dist"
    dll_path: Path = PROJECT_ROOT / "cpp_core" / "qshield_pqc_core.dll"
    auto_seed: bool = True

    @classmethod
    def from_env(cls) -> "QShieldSettings":
        """Build settings from ``QSHIELD_*`` environment variables."""
        default_db = f"sqlite:///{(PROJECT_ROOT / 'data' / 'qshield.db').as_posix()}"
        raw_port = os.environ.get("QSHIELD_PORT", "8788").strip()
        try:
            port = int(raw_port)
        except ValueError:
            port = 8788

        workspace_env = os.environ.get("QSHIELD_WORKSPACE_ROOT", "").strip()
        workspace_root = Path(workspace_env).resolve() if workspace_env else PROJECT_ROOT

        web_dist_env = os.environ.get("QSHIELD_WEB_DIST", "").strip()
        web_dist_dir = Path(web_dist_env).resolve() if web_dist_env else (PROJECT_ROOT / "web_dist")

        dll_env = os.environ.get("QSHIELD_DLL_PATH", "").strip()
        if dll_env:
            dll_path = Path(dll_env).resolve()
        else:
            ext = ".dll" if os.name == "nt" else ".so"
            dll_path = PROJECT_ROOT / "cpp_core" / f"qshield_pqc_core{ext}"

        return cls(
            host=os.environ.get("QSHIELD_HOST", "127.0.0.1").strip() or "127.0.0.1",
            port=port,
            db_url=os.environ.get("QSHIELD_DB_URL", "").strip() or default_db,
            workspace_root=workspace_root,
            web_dist_dir=web_dist_dir,
            dll_path=dll_path,
            auto_seed=os.environ.get("QSHIELD_AUTO_SEED", "1").strip() != "0",
        )

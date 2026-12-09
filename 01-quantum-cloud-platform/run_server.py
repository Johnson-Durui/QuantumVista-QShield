from pathlib import Path
import os
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    db_url = os.getenv("QV_DATABASE_URL", f"sqlite:///{(ROOT / 'data' / 'quantumvista_cloud.db').as_posix()}")
    redis_url = os.getenv("QV_REDIS_URL")
    try:
        from quantumvista.cloud_api import run_cloud_server

        run_cloud_server(host="127.0.0.1", port=8765, database_url=db_url, redis_url=redis_url)
    except ImportError:
        from quantumvista.server import run_production_server

        run_production_server(host="127.0.0.1", port=8765, db_path=str(ROOT / "data" / "quantumvista.db"))

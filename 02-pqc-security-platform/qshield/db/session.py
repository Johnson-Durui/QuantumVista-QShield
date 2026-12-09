"""Database engine and session lifecycle management."""

from __future__ import annotations

from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from sqlalchemy import Engine, create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from qshield.db.models import Base


class DatabaseManager:
    """Manages SQLAlchemy 2.0 engine creation, schema migration, and sessions."""

    def __init__(self, db_url: str) -> None:
        self.db_url = db_url
        self.dialect = db_url.split(":", 1)[0] if ":" in db_url else "sqlite"
        self.engine: Engine = self._build_engine(db_url)
        self._session_factory = sessionmaker(
            bind=self.engine,
            autoflush=False,
            autocommit=False,
            expire_on_commit=False,
        )

    @staticmethod
    def _build_engine(db_url: str) -> Engine:
        connect_args: dict[str, object] = {}
        kwargs: dict[str, object] = {"future": True}

        if db_url.startswith("sqlite"):
            connect_args["check_same_thread"] = False
            if ":memory:" in db_url:
                kwargs["poolclass"] = StaticPool
            else:
                path_part = db_url.replace("sqlite:///", "", 1)
                if path_part:
                    db_path = Path(path_part)
                    db_path.parent.mkdir(parents=True, exist_ok=True)

        engine = create_engine(db_url, connect_args=connect_args, **kwargs)

        if db_url.startswith("sqlite"):
            @event.listens_for(engine, "connect")
            def _set_sqlite_pragmas(dbapi_connection: object, _connection_record: object) -> None:
                cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
                cursor.execute("PRAGMA foreign_keys=ON")
                if ":memory:" not in db_url:
                    cursor.execute("PRAGMA journal_mode=WAL")
                cursor.close()

        return engine

    def init_schema(self) -> None:
        """Create all tables idempotently."""
        Base.metadata.create_all(bind=self.engine)

    @contextmanager
    def session(self) -> Iterator[Session]:
        """Yield a transactional SQLAlchemy session."""
        sess = self._session_factory()
        try:
            yield sess
            sess.commit()
        except Exception:
            sess.rollback()
            raise
        finally:
            sess.close()

    def close(self) -> None:
        """Dispose underlying database pool cleanly."""
        self.engine.dispose()

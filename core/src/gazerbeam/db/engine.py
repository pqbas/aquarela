import os
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import Engine, create_engine, event

MIGRATIONS = Path(__file__).parent / "migrations"


def database_url() -> str:
    """`GAZERBEAM_DATABASE_URL`, or a SQLite file in `~/.gazerbeam`."""
    url = os.environ.get("GAZERBEAM_DATABASE_URL")
    if url:
        return url
    home = Path.home() / ".gazerbeam"
    home.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{home / 'gazerbeam.db'}"


def make_engine(url: str) -> Engine:
    engine = create_engine(url)

    @event.listens_for(engine, "connect")
    def _foreign_keys(dbapi_connection, _):
        if engine.dialect.name == "sqlite":
            dbapi_connection.execute("PRAGMA foreign_keys = ON")

    return engine


def migrate(url: str | None = None) -> None:
    """Bring the database up to the latest schema."""
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS))
    config.set_main_option("sqlalchemy.url", (url or database_url()).replace("%", "%%"))
    command.upgrade(config, "head")

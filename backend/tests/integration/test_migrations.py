from alembic import command
from sqlalchemy import create_engine, text

from tests.conftest import TEST_DATABASE_URL, alembic_config


def _extensions() -> set[str]:
    engine = create_engine(TEST_DATABASE_URL)
    try:
        with engine.connect() as conn:
            return set(conn.execute(text("SELECT extname FROM pg_extension")).scalars())
    finally:
        engine.dispose()


def test_migrations_upgrade_and_downgrade_cleanly(database_available: None) -> None:
    cfg = alembic_config()

    command.upgrade(cfg, "head")
    assert {"vector", "citext"} <= _extensions()

    command.downgrade(cfg, "base")
    assert not {"vector", "citext"} & _extensions()

    command.upgrade(cfg, "head")
    assert {"vector", "citext"} <= _extensions()

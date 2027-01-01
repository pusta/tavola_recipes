from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext

import tavola.models  # noqa: F401
from tavola.config import Settings
from tavola.db import Base, create_db_engine, migrate


def test_migrations_produce_the_schema_the_models_expect(settings: Settings):
    engine = create_db_engine(settings.data_dir)
    migrate(engine)
    with engine.connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), Base.metadata)
    assert differences == []


def test_migrating_twice_is_harmless(settings: Settings):
    engine = create_db_engine(settings.data_dir)
    migrate(engine)
    migrate(engine)


def test_foreign_keys_are_enforced(settings: Settings):
    engine = create_db_engine(settings.data_dir)
    with engine.connect() as connection:
        assert connection.exec_driver_sql("PRAGMA foreign_keys").scalar() == 1
        assert connection.exec_driver_sql("PRAGMA journal_mode").scalar() == "wal"

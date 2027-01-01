from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.config import Config
from alembic.migration import MigrationContext

import tavola.models  # noqa: F401
from tavola.config import Settings
from tavola.db import MIGRATIONS_DIR, Base, create_db_engine, migrate
from tavola.sources import source_key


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


def test_existing_recipes_get_a_source_key_when_upgrading(settings: Settings):
    engine = create_db_engine(settings.data_dir)
    config = Config()
    config.set_main_option("script_location", str(MIGRATIONS_DIR))
    with engine.begin() as connection:
        config.attributes["connection"] = connection
        command.upgrade(config, "0002")
        connection.exec_driver_sql(
            "INSERT INTO recipes (id, title, source_url, created_at, updated_at) VALUES "
            "('a', 'Linked', 'https://www.Example.com/ragu/?utm_source=x', :now, :now),"
            "('b', 'Written', NULL, :now, :now),"
            "('c', 'Odd', 'http://[broken', :now, :now)",
            {"now": "2027-01-01 00:00:00"},
        )
    migrate(engine)
    with engine.connect() as connection:
        rows = connection.exec_driver_sql("SELECT id, source_key FROM recipes ORDER BY id").all()
    assert [tuple(row) for row in rows] == [("a", "example.com/ragu"), ("b", None), ("c", None)]
    assert source_key("https://www.Example.com/ragu/?utm_source=x") == "example.com/ragu"

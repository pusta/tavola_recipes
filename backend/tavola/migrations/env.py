from alembic import context
from sqlalchemy import Connection

import tavola.models  # noqa: F401  (registers the tables on Base.metadata)
from tavola.db import Base


def run(connection: Connection) -> None:
    # Batch mode lets SQLite, which can't alter most things in place, rebuild tables instead.
    context.configure(connection=connection, target_metadata=Base.metadata, render_as_batch=True)
    with context.begin_transaction():
        context.run_migrations()


connection = context.config.attributes.get("connection")
if connection is not None:
    # Started by the app, which supplies its own connection.
    run(connection)
else:
    # Started from the alembic command line, which uses the configured data directory.
    from tavola.config import get_settings
    from tavola.db import create_db_engine

    with create_db_engine(get_settings().data_dir).begin() as connection:
        run(connection)

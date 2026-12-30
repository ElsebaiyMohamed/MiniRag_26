
from logging.config import fileConfig

from alembic import context
from schemas import SQLAlchemyBase
from sqlalchemy import engine_from_config, pool
from sqlalchemy.engine import URL

from minirag.helpers import get_database_settings

config = context.config

if config.config_file_name is not None:
    fileConfig(
        config.config_file_name,
        disable_existing_loggers=False,
    )

target_metadata = SQLAlchemyBase.metadata


def get_database_url() -> URL | str:
    configured_url = config.get_main_option("sqlalchemy.url")
    if configured_url and not configured_url.startswith("driver://"):
        return configured_url

    settings = get_database_settings()

    password = (
        settings.POSTGRES_PASSWORD.get_secret_value()
        if hasattr(settings.POSTGRES_PASSWORD, "get_secret_value")
        else settings.POSTGRES_PASSWORD
    )
    return URL.create(
        drivername="postgresql+psycopg2",
        username=settings.POSTGRES_USERNAME,
        password=password,
        host=settings.POSTGRES_HOST,
        port=settings.POSTGRES_PORT,
        database=settings.POSTGRES_MAIN_DATABASE,
    )


def run_migrations_offline() -> None:
    context.configure(
        url=get_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )

    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    configuration = {
        **config.get_section(config.config_ini_section, {}),
    }

    configuration["sqlalchemy.url"] = get_database_url()

    connectable = engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
        )

        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

from app.config import Settings


def test_managed_postgres_url_uses_installed_psycopg_driver() -> None:
    settings = Settings(database_url="postgresql://user:secret@postgres.internal:5432/app")

    assert str(settings.database_url).startswith("postgresql+psycopg://")


def test_explicit_psycopg_url_is_preserved() -> None:
    url = "postgresql+psycopg://user:secret@localhost:5432/app"

    assert str(Settings(database_url=url).database_url) == url

import pytest

from app.config import Settings


def test_app_database_url_overrides_integration_pooled_url():
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://owner:pooled@host.invalid/db",
        app_database_url="postgresql+psycopg://mineassure_app:secret@host.invalid/db",
    )
    assert settings.database_url.startswith("postgresql+psycopg://mineassure_app:")


def test_app_database_url_default_credentials_rejected_in_production():
    with pytest.raises(ValueError):
        Settings(
            _env_file=None,
            environment="production",
            secret_key="a-real-secret-value",
            signing_key_secret="another-real-secret-value",
            app_database_url=(
                "postgresql+psycopg://mineassure:mineassure@host.invalid/db"
            ),
        )

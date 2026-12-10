import pytest
from pydantic import ValidationError

from app.core.config import Settings

URL = "postgresql+psycopg://u:p@localhost/db"


def test_secret_key_too_short_is_rejected():
    with pytest.raises(ValidationError):
        Settings(database_url=URL, secret_key="corta")


def test_placeholder_secret_rejected_in_production():
    with pytest.raises(ValidationError):
        Settings(database_url=URL, secret_key="change_me_" + "x" * 30, environment="production")


def test_placeholder_secret_allowed_in_development():
    assert Settings(database_url=URL, secret_key="change_me_" + "x" * 30, environment="development")

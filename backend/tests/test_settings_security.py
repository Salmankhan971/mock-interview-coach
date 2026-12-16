"""Security validation tests for application settings."""

import pytest
from app.config.settings import Settings


def test_production_rejects_default_secret():
    with pytest.raises(ValueError):
        Settings(
            environment="production",
            debug=False,
            jwt_secret="dev-local-change-me-123456789012345678901234",
        )


def test_production_rejects_short_secret():
    with pytest.raises(ValueError):
        Settings(environment="production", debug=False, jwt_secret="short")


def test_production_rejects_wildcard_cors():
    with pytest.raises(ValueError):
        Settings(
            environment="production",
            debug=False,
            jwt_secret="x" * 48,
            cors_origins="*",
        )


def test_development_allows_default():
    s = Settings(environment="development")
    assert s.environment == "development"


def test_production_ok_with_strong_config():
    s = Settings(
        environment="production",
        debug=False,
        jwt_secret="x" * 48,
        cors_origins="https://app.example.com",
    )
    assert s.cors_origin_list == ["https://app.example.com"]

# -*- coding: utf-8 -*-
"""Production must refuse to boot with the insecure development defaults."""
from __future__ import annotations

from app.core.config import Settings, production_config_errors

STRONG_KEY = "k" * 32


def _settings(**overrides) -> Settings:
    base = dict(
        environment="production",
        debug=False,
        admin_api_key=STRONG_KEY,
        postgres_password="a-real-db-password",
        cors_origins="https://example.kz",
    )
    base.update(overrides)
    return Settings(_env_file=None, **base)


def test_development_is_never_blocked_even_with_defaults():
    dev = Settings(_env_file=None, environment="development")
    assert production_config_errors(dev) == []


def test_well_configured_production_passes():
    assert production_config_errors(_settings()) == []


def test_production_rejects_default_admin_key():
    errors = production_config_errors(_settings(admin_api_key="change-me-in-prod"))
    assert any("ADMIN_API_KEY" in e for e in errors)


def test_production_rejects_short_admin_key():
    errors = production_config_errors(_settings(admin_api_key="short"))
    assert any("ADMIN_API_KEY" in e for e in errors)


def test_production_rejects_default_db_password():
    errors = production_config_errors(_settings(postgres_password="msp_password"))
    assert any("POSTGRES_PASSWORD" in e for e in errors)


def test_production_rejects_debug_mode():
    errors = production_config_errors(_settings(debug=True))
    assert any("DEBUG" in e for e in errors)


def test_production_rejects_wildcard_cors():
    errors = production_config_errors(_settings(cors_origins="*"))
    assert any("CORS_ORIGINS" in e for e in errors)


def test_all_problems_are_reported_together():
    errors = production_config_errors(
        _settings(admin_api_key="change-me-in-prod", postgres_password="msp_password", debug=True)
    )
    assert len(errors) == 3

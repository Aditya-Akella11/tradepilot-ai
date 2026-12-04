from datetime import datetime
from zoneinfo import ZoneInfo

from app.config import Settings


def test_reference_today_defaults_to_current_new_york_date(monkeypatch):
    monkeypatch.delenv("REFERENCE_TODAY", raising=False)

    settings = Settings(_env_file=None)

    expected = datetime.now(ZoneInfo("America/New_York")).date()
    assert settings.reference_today == expected


def test_reference_today_environment_override_is_respected(monkeypatch):
    monkeypatch.setenv("REFERENCE_TODAY", "2026-12-01")

    settings = Settings(_env_file=None)

    assert settings.reference_today.isoformat() == "2026-12-01"

from datetime import date, datetime, timedelta, timezone
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, select, text

from app.models import SignalSnapshot, User


def _signup(client, email="lastopened@beta.example"):
    response = client.post(
        "/api/auth/signup",
        json={"email": email, "password": "Password123!"},
    )
    assert response.status_code == 201


def _parse_datetime(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def test_me_updates_last_opened_at_only_after_sixty_minutes(
    client, db_session_factory, monkeypatch
):
    _signup(client)
    first_open = datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc)
    monkeypatch.setattr("app.routers.auth._utcnow", lambda: first_open)

    first = client.get("/api/auth/me")
    assert first.status_code == 200
    assert _parse_datetime(first.json()["last_opened_at"]) == first_open
    assert first.json()["previous_last_opened_at"] is None

    monkeypatch.setattr(
        "app.routers.auth._utcnow",
        lambda: first_open + timedelta(minutes=30),
    )
    second = client.get("/api/auth/me")
    assert _parse_datetime(second.json()["last_opened_at"]) == first_open
    assert _parse_datetime(second.json()["previous_last_opened_at"]) == first_open

    updated_time = first_open + timedelta(minutes=61)
    monkeypatch.setattr("app.routers.auth._utcnow", lambda: updated_time)
    third = client.get("/api/auth/me")
    assert _parse_datetime(third.json()["last_opened_at"]) == updated_time
    assert _parse_datetime(third.json()["previous_last_opened_at"]) == first_open

    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "lastopened@beta.example"))
        assert user.last_opened_at == updated_time.replace(tzinfo=None)


def test_me_counts_rating_snapshots_after_previous_open(
    client, db_session_factory, monkeypatch
):
    _signup(client)
    previous_open = datetime(2026, 12, 1, 15, 0, tzinfo=timezone.utc)
    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "lastopened@beta.example"))
        user.last_opened_at = previous_open
        db.add_all([
            SignalSnapshot(
                ticker="TST",
                bar_date=date(2026, 12, 1),
                total_score=1,
                signal="WATCH",
                trend_bias="Bullish",
            ),
            SignalSnapshot(
                ticker="TST",
                bar_date=date(2026, 12, 2),
                total_score=3,
                signal="BUY",
                trend_bias="Bullish",
            ),
            SignalSnapshot(
                ticker="ABC",
                bar_date=date(2026, 12, 2),
                total_score=1,
                signal="WATCH",
                trend_bias="Bullish",
            ),
            SignalSnapshot(
                ticker="ABC",
                bar_date=date(2026, 12, 3),
                total_score=-3,
                signal="SELL",
                trend_bias="Bearish",
            ),
        ])
        db.commit()
    monkeypatch.setattr(
        "app.routers.auth._utcnow",
        lambda: datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc),
    )

    response = client.get("/api/auth/me")

    assert response.status_code == 200
    assert response.json()["rating_changes_since_last_visit"] == 2


def test_admin_users_endpoint_is_admin_only_and_returns_last_opened(
    client, db_session_factory, monkeypatch
):
    _signup(client, "adminlist@beta.example")

    assert client.get("/api/admin/users").status_code == 403

    last_opened = datetime(2026, 12, 6, 11, 0, tzinfo=timezone.utc)
    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "adminlist@beta.example"))
        user.is_admin = True
        user.last_opened_at = last_opened
        db.commit()
    monkeypatch.setattr(
        "app.routers.auth._utcnow",
        lambda: datetime(2026, 12, 6, 12, 0, tzinfo=timezone.utc),
    )

    response = client.get("/api/admin/users")

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["email"] == "adminlist@beta.example"
    assert response.json()[0]["is_admin"] is True
    assert _parse_datetime(response.json()[0]["last_opened_at"]) == last_opened


def test_last_opened_migration_leaves_existing_users_null():
    migration_path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "20261206_0006_last_opened_at.py"
    )
    assert migration_path.exists()
    spec = spec_from_file_location("last_opened_migration", migration_path)
    assert spec and spec.loader
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE users (id INTEGER PRIMARY KEY, email VARCHAR(320) NOT NULL)"
            ))
            connection.execute(text(
                "INSERT INTO users (id, email) VALUES (1, 'existing@example.com')"
            ))
            migration.op = Operations(MigrationContext.configure(connection))
            migration.upgrade()
            last_opened = connection.execute(
                text("SELECT last_opened_at FROM users WHERE id = 1")
            ).scalar_one()
            assert last_opened is None
            migration.downgrade()
            assert "last_opened_at" not in {
                column["name"] for column in inspect(connection).get_columns("users")
            }
    finally:
        engine.dispose()

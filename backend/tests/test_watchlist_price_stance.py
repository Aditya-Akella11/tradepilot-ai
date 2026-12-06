from datetime import date
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import create_engine, inspect, text


def _signup(client):
    response = client.post(
        "/api/auth/signup",
        json={"email": "pricewatch@beta.example", "password": "Password123!"},
    )
    assert response.status_code == 201


def test_watchlist_buy_price_add_patch_clear_and_stance(client):
    _signup(client)

    added = client.post(
        "/api/watchlist", json={"ticker": "AAPL", "buy_price": 200}
    )
    assert added.status_code == 201
    item = client.get("/api/watchlist").json()[0]
    assert item["buy_price"] == 200
    assert item["pnl_percent"] == pytest.approx((item["price"] - 200) / 200 * 100)
    assert item["position_band"] in {"ahead", "even", "behind"}
    assert item["your_call"]["position_band"] == item["position_band"]
    assert item["your_call"]["pnl_percent"] == item["pnl_percent"]

    changed = client.patch(
        "/api/watchlist/AAPL", json={"buy_price": 210}
    )
    assert changed.status_code == 200
    assert changed.json()["buy_price"] == 210
    assert changed.json()["pnl_percent"] == pytest.approx(
        (changed.json()["price"] - 210) / 210 * 100
    )

    cleared = client.patch(
        "/api/watchlist/AAPL", json={"buy_price": None}
    )
    assert cleared.status_code == 200
    assert cleared.json()["buy_price"] is None
    assert cleared.json()["pnl_percent"] is None
    assert cleared.json()["position_band"] is None
    assert cleared.json()["your_call"] is None


@pytest.mark.parametrize("buy_price", [0, -0.01])
def test_watchlist_rejects_non_positive_buy_prices(client, buy_price):
    _signup(client)

    assert client.post(
        "/api/watchlist", json={"ticker": "AAPL", "buy_price": buy_price}
    ).status_code == 422
    client.post("/api/watchlist", json={"ticker": "AAPL"})
    assert client.patch(
        "/api/watchlist/AAPL", json={"buy_price": buy_price}
    ).status_code == 422


def test_watchlist_patch_returns_404_for_untracked_ticker(client):
    _signup(client)

    response = client.patch("/api/watchlist/AAPL", json={"buy_price": 100})

    assert response.status_code == 404


def test_price_stance_endpoint_validates_ticker_and_price(client):
    _signup(client)

    response = client.get(
        "/api/market/price-stance", params={"ticker": "AAPL", "price": 200}
    )
    assert response.status_code == 200
    assert set(response.json()) == {
        "position_band", "pnl_percent", "stance_headline",
        "stance_explanation", "reasons", "position_line", "trend_note",
    }
    assert response.json()["position_line"]
    assert response.json()["trend_note"]

    considering = client.get(
        "/api/market/price-stance",
        params={"ticker": "AAPL", "price": 200, "mode": "considering"},
    )
    assert considering.status_code == 200
    assert considering.json()["position_line"].startswith("That price is ")

    assert client.get(
        "/api/market/price-stance", params={"ticker": "NOPE", "price": 200}
    ).status_code == 404
    assert client.get(
        "/api/market/price-stance", params={"ticker": "AAPL", "price": 0}
    ).status_code == 422
    assert client.get(
        "/api/market/price-stance", params={"ticker": "AAPL", "price": "nan"}
    ).status_code == 422
    assert client.get(
        "/api/market/price-stance",
        params={"ticker": "AAPL", "price": 200, "mode": "personal-advice"},
    ).status_code == 422


def test_buy_price_migration_leaves_existing_watchlist_rows_null():
    migration_path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "20261201_0005_watchlist_buy_price.py"
    )
    assert migration_path.exists()
    spec = spec_from_file_location("watchlist_buy_price_migration", migration_path)
    assert spec and spec.loader
    migration = module_from_spec(spec)
    spec.loader.exec_module(migration)

    engine = create_engine("sqlite://")
    try:
        with engine.begin() as connection:
            connection.execute(text(
                "CREATE TABLE watchlist_items ("
                "id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, "
                "ticker VARCHAR(16) NOT NULL, created_at DATETIME NOT NULL)"
            ))
            connection.execute(text(
                "INSERT INTO watchlist_items (id, user_id, ticker, created_at) "
                "VALUES (1, 1, 'AAPL', :created_at)"
            ), {"created_at": date(2026, 12, 1).isoformat()})
            operations = Operations(MigrationContext.configure(connection))
            migration.op = operations
            migration.upgrade()
            buy_price = connection.execute(
                text("SELECT buy_price FROM watchlist_items WHERE id = 1")
            ).scalar_one()
            assert buy_price is None
            migration.downgrade()
            assert "buy_price" not in {
                column["name"]
                for column in inspect(connection).get_columns("watchlist_items")
            }
    finally:
        engine.dispose()

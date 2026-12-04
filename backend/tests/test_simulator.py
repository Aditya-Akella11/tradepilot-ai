"""Item 11: Admin Historical Signal Simulator (point-in-time backtest).

Access is restricted to ONE admin email domain, configured only via the
ADMIN_DOMAIN setting (tests override it with a fake .example domain -
no real domain appears here). The simulator must compute ratings from
bars sliced at the requested date (no lookahead), resolve weekends to
the prior trading day, report real forward outcomes, and never write
to the signal_snapshots audit trail.
"""
from datetime import date, timedelta

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.models import PriceBarDaily, SignalSnapshot, StockProfile

ADMIN_DOMAIN = "admin.example"
SIM_DATE = date(2026, 2, 27)  # a Friday in the HIST fixture below
SIM_SUNDAY = date(2026, 3, 1)  # the Sunday right after it


def _seed_hist(db, ticker="HIST", base=100.0, step=0.25):
    """Deterministic stored history: weekdays 2025-01-02 .. 2026-11-30,
    close = base + step * bar_index (a gentle, steady uptrend)."""
    if db.scalar(select(StockProfile).where(StockProfile.ticker == ticker)) is None:
        db.add(StockProfile(
            ticker=ticker, name=f"{ticker} Test Corp", sector="Technology",
            market_cap="$1.0B", pe_ratio="20.0x", dividend_yield="0.50%",
            exchange="NASDAQ", currency="USD", web_url="",
        ))
    rows = []
    day = date(2025, 1, 2)
    i = 0
    while day <= date(2026, 11, 30):
        if day.weekday() < 5:
            close = base + step * i
            rows.append(PriceBarDaily(
                ticker=ticker, date=day, open=close, high=close,
                low=close, close=close, volume=1_000_000,
            ))
            i += 1
        day += timedelta(days=1)
    db.add_all(rows)
    db.commit()
    return rows


@pytest.fixture()
def sim_env(client_factory, db_session_factory, monkeypatch):
    """An admin-domain user, a normal user, and stored HIST/SPY history."""
    monkeypatch.setattr(get_settings(), "admin_domain", ADMIN_DOMAIN)
    with db_session_factory() as db:
        _seed_hist(db, "HIST", base=100.0, step=0.25)
        _seed_hist(db, "SPY", base=500.0, step=0.5)

    admin_client = client_factory()
    res = admin_client.post(
        "/api/auth/signup",
        json={"email": "sim@admin.example", "password": "Password123!"},
    )
    assert res.status_code == 201

    user_client = client_factory()
    res = user_client.post(
        "/api/auth/signup",
        json={"email": "plain@beta.example", "password": "Password123!"},
    )
    assert res.status_code == 201
    return admin_client, user_client


def test_simulator_access_admin_domain_gets_200(sim_env):
    admin_client, _ = sim_env
    me = admin_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["can_use_simulator"] is True

    res = admin_client.get(
        "/api/simulator/stock", params={"ticker": "HIST", "date": "2026-02-27"}
    )
    assert res.status_code == 200
    body = res.json()
    assert body["ticker"] == "HIST"
    assert body["as_of_date"] == "2026-02-27"


def test_simulator_access_other_domain_gets_403(sim_env):
    _, user_client = sim_env
    me = user_client.get("/api/auth/me")
    assert me.json()["can_use_simulator"] is False
    res = user_client.get(
        "/api/simulator/stock", params={"ticker": "HIST", "date": "2026-02-27"}
    )
    assert res.status_code == 403
    assert "restricted" in res.json()["detail"]


def test_simulator_disabled_when_admin_domain_unset(client_factory, db_session_factory, monkeypatch):
    monkeypatch.setattr(get_settings(), "admin_domain", "")
    with db_session_factory() as db:
        _seed_hist(db, "HIST")
    c = client_factory()
    res = c.post(
        "/api/auth/signup",
        json={"email": "sim@admin.example", "password": "Password123!"},
    )
    assert res.status_code == 201
    assert c.get("/api/auth/me").json()["can_use_simulator"] is False
    denied = c.get(
        "/api/simulator/stock", params={"ticker": "HIST", "date": "2026-02-27"}
    )
    assert denied.status_code == 403
    assert "disabled" in denied.json()["detail"]


def test_simulator_requires_login(client):
    res = client.get(
        "/api/simulator/stock", params={"ticker": "HIST", "date": "2026-02-27"}
    )
    assert res.status_code == 401


def test_simulator_weekend_resolves_to_prior_trading_day(sim_env):
    admin_client, _ = sim_env
    res = admin_client.get(
        "/api/simulator/stock", params={"ticker": "HIST", "date": SIM_SUNDAY.isoformat()}
    )
    assert res.status_code == 200
    body = res.json()
    assert body["requested_date"] == "2026-03-01"  # the Sunday asked for
    assert body["as_of_date"] == "2026-02-27"  # the Friday bar actually used
    # HIST close on bar index 301 = 100 + 0.25 * 301
    assert body["close_price"] == 175.25
    # Day change vs the previous close (175.00)
    assert body["day_change_percent"] == round((175.25 / 175.0 - 1) * 100, 2)
    assert body["signal_breakdown"]["stability_label"] == (
        "Simulated point-in-time rating - not recorded"
    )
    assert body["signal_breakdown"]["previous_date"] == "2026-02-26"
    assert body["signal_breakdown"]["previous_score"] is not None


def test_simulator_forward_outcomes_match_hand_computed_math(sim_env):
    admin_client, _ = sim_env
    res = admin_client.get(
        "/api/simulator/stock", params={"ticker": "HIST", "date": "2026-02-27"}
    )
    assert res.status_code == 200
    body = res.json()

    outcomes = {o["trading_days"]: o for o in body["forward_outcomes"]}
    # +252 runs past the stored history (498 bars) and must be omitted
    assert sorted(outcomes) == [21, 63, 126]
    o21 = outcomes[21]
    assert o21["horizon_label"] == "1 month"
    # close at idx 301 = 175.25; close at idx 322 = 100 + 0.25*322 = 180.50
    assert o21["future_price"] == 180.50
    assert o21["return_percent"] == round((180.50 / 175.25 - 1) * 100, 2)

    spy = {o["trading_days"]: o for o in body["spy_forward"]}
    assert sorted(spy) == [21, 63, 126]
    # SPY close at idx 301 = 500 + 0.5*301 = 650.50; idx 322 = 661.00
    assert spy[21]["future_price"] == 661.00
    assert spy[21]["return_percent"] == round((661.00 / 650.50 - 1) * 100, 2)


def test_simulator_no_lookahead_and_not_recorded(sim_env, db_session_factory):
    admin_client, _ = sim_env
    first = admin_client.get(
        "/api/simulator/stock", params={"ticker": "HIST", "date": "2026-02-27"}
    )
    assert first.status_code == 200
    b1 = first.json()

    # Destroy the future: every bar after the simulated date crashes.
    with db_session_factory() as db:
        rows = list(db.scalars(
            select(PriceBarDaily).where(
                PriceBarDaily.ticker == "HIST", PriceBarDaily.date > SIM_DATE
            )
        ).all())
        assert rows
        for r in rows:
            r.open = r.high = r.low = r.close = 5.0
        db.commit()

    second = admin_client.get(
        "/api/simulator/stock", params={"ticker": "HIST", "date": "2026-02-27"}
    )
    assert second.status_code == 200
    b2 = second.json()
    # The point-in-time result is identical - later bars cannot leak in.
    assert b2["close_price"] == b1["close_price"]
    assert b2["signal_breakdown"]["total_score"] == b1["signal_breakdown"]["total_score"]
    assert b2["signal_breakdown"]["signal"] == b1["signal_breakdown"]["signal"]
    assert b2["signal_breakdown"]["factors"] == b1["signal_breakdown"]["factors"]
    assert b2["indicators"]["latest_sma50"] == b1["indicators"]["latest_sma50"]
    assert b2["indicators"]["latest_rsi14"] == b1["indicators"]["latest_rsi14"]

    # Simulations are NOT recorded in the signal history audit trail.
    with db_session_factory() as db:
        count = db.scalar(
            select(func.count(SignalSnapshot.id)).where(SignalSnapshot.ticker == "HIST")
        )
        assert count == 0


def test_simulator_insufficient_history_is_a_friendly_error(sim_env):
    admin_client, _ = sim_env
    # AAPL's seeded history starts 2026-01-05: by 2026-03-02 far fewer
    # than 200 bars exist, and the error must say so.
    res = admin_client.get(
        "/api/simulator/stock", params={"ticker": "AAPL", "date": "2026-03-02"}
    )
    assert res.status_code == 400
    detail = res.json()["detail"]
    assert "200" in detail
    assert "200-day" in detail


def test_simulator_unknown_ticker_and_pre_history_date(sim_env):
    admin_client, _ = sim_env
    res = admin_client.get(
        "/api/simulator/stock", params={"ticker": "ZZZZ", "date": "2026-02-27"}
    )
    assert res.status_code == 404

    early = admin_client.get(
        "/api/simulator/stock", params={"ticker": "HIST", "date": "2024-06-03"}
    )
    assert early.status_code == 404
    assert "earliest stored bar" in early.json()["detail"]

def test_user_portfolio_and_watchlist_isolation(client_factory):
    alice = client_factory()
    bob = client_factory()

    assert alice.post(
        "/api/auth/signup",
        json={"email": "alice@beta.example", "password": "Password123!"},
    ).status_code == 201
    assert bob.post(
        "/api/auth/signup",
        json={"email": "bob@beta.example", "password": "Password123!"},
    ).status_code == 201

    # Alice adds AAPL to her watchlist and portfolio
    assert alice.post("/api/watchlist", json={"ticker": "AAPL"}).status_code == 201
    p_res = alice.post(
        "/api/portfolio",
        json={"ticker": "AAPL", "shares": 10, "purchase_price": 200.0},
    )
    assert p_res.status_code == 201
    assert "holdings" in p_res.json()
    assert p_res.json()["holdings"][0]["has_market_quote"] is True
    alice_holding_id = p_res.json()["holdings"][0]["id"]

    # Bob's watchlist and portfolio must be empty
    assert bob.get("/api/watchlist").json() == []
    assert bob.get("/api/portfolio").json()["holdings"] == []

    # Bob cannot update or delete Alice's holding
    assert bob.patch(
        f"/api/portfolio/{alice_holding_id}",
        json={"shares": 99, "purchase_price": 1.0},
    ).status_code == 404
    assert bob.delete(f"/api/portfolio/{alice_holding_id}").status_code == 404

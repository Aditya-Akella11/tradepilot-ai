from sqlalchemy import select, text
from app.config import get_settings
from app.models import User
from app.security import hash_password

ENV_ONLY_MESSAGE = "ALLOWED_DOMAINS"
SENSITIVE_FIELDS = ("max_accounts", "used_accounts", "remaining_spots")
CONFIGURED_TEST_DOMAINS = ("alpha.example", "beta.example", "admin.example")


def _table_names(db) -> set[str]:
    return {
        row[0]
        for row in db.execute(
            text("SELECT name FROM sqlite_master WHERE type='table'")
        ).all()
    }


def _assert_no_domain_leak(text_body: str, extra_domains: tuple[str, ...] = ()) -> None:
    for domain in (*CONFIGURED_TEST_DOMAINS, *extra_domains):
        assert domain not in text_body
    for field in SENSITIVE_FIELDS:
        assert field not in text_body


def test_disallowed_domain_rejected_without_leaking_allowlist(client):
    res = client.post(
        "/api/auth/signup",
        json={"email": "hacker@unknown.example", "password": "Password123!"},
    )
    assert res.status_code == 403
    assert res.json()["detail"] == "This email domain is not allowed."
    _assert_no_domain_leak(res.text)


def test_public_auth_domains_endpoint_removed_for_anonymous_and_regular_users(
    client_factory,
):
    anon = client_factory()
    anon_res = anon.get("/api/auth/domains")
    assert anon_res.status_code == 404
    _assert_no_domain_leak(anon_res.text)

    user_client = client_factory()
    signup_res = user_client.post(
        "/api/auth/signup",
        json={"email": "member@beta.example", "password": "Password123!"},
    )
    assert signup_res.status_code == 201

    user_res = user_client.get("/api/auth/domains")
    assert user_res.status_code == 404
    _assert_no_domain_leak(user_res.text)


def test_openapi_schema_does_not_expose_auth_domains(client):
    schema = client.get("/openapi.json")
    assert schema.status_code == 200
    paths = schema.json()["paths"]
    assert "/api/auth/domains" not in paths
    assert "/api/admin/domains" in paths


def test_domain_spot_limit_and_remaining_spots(client_factory, db_session_factory):
    # alpha.example is configured via ALLOWED_DOMAINS in the test fixtures
    # with max 2 accounts and no users at all. No domain rows exist in the DB.
    for idx in (1, 2):
        c = client_factory()
        r = c.post(
            "/api/auth/signup",
            json={"email": f"user{idx}@alpha.example", "password": "Password123!"},
        )
        assert r.status_code == 201
        set_cookie = r.headers.get("set-cookie", "")
        assert "httponly" in set_cookie.lower()
        assert "tradepilot_access_token=" in set_cookie

    # 3rd account on alpha.example must be rejected as full without leaking counts
    c3 = client_factory()
    res_full = c3.post(
        "/api/auth/signup",
        json={"email": "third@alpha.example", "password": "Password123!"},
    )
    assert res_full.status_code == 409
    assert res_full.json()["detail"] == "This domain is full."
    _assert_no_domain_leak(res_full.text)

    # Admin can still inspect live domain usage via /api/admin/domains
    _create_admin(db_session_factory)
    admin_client = client_factory()
    login_res = admin_client.post(
        "/api/auth/login",
        json={"email": "boss@admin.example", "password": "AdminPass123!"},
    )
    assert login_res.status_code == 200

    domains = admin_client.get("/api/admin/domains").json()
    alpha = next(d for d in domains if d["domain"] == "alpha.example")
    assert alpha["max_accounts"] == 2
    assert alpha["used_accounts"] == 2
    assert alpha["remaining_spots"] == 0
    assert len(domains) == 3  # exactly the test domains from ALLOWED_DOMAINS


def test_argon2_hashing_and_cookie_auth(client, db_session_factory):
    res = client.post(
        "/api/auth/signup",
        json={"email": "newlearner@beta.example", "password": "MySecretPassword99"},
    )
    assert res.status_code == 201

    with db_session_factory() as db:
        user = db.scalar(select(User).where(User.email == "newlearner@beta.example"))
        assert user is not None
        assert user.password_hash != "MySecretPassword99"
        assert user.password_hash.startswith("$argon2id$")
        assert user.is_admin is False

    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "newlearner@beta.example"

    client.post("/api/auth/logout")
    me_after = client.get("/api/auth/me")
    assert me_after.status_code == 401

    # Login must verify correctly against the stored Argon2 hash, a wrong
    # password must fail, and no response may ever contain the hash.
    login_client_res = client.post(
        "/api/auth/login",
        json={"email": "newlearner@beta.example", "password": "MySecretPassword99"},
    )
    assert login_client_res.status_code == 200
    assert "password" not in login_client_res.text
    assert "$argon2" not in login_client_res.text
    bad = client.post(
        "/api/auth/login",
        json={"email": "newlearner@beta.example", "password": "WrongPassword123"},
    )
    assert bad.status_code == 401


def _create_admin(db_session_factory, email="boss@admin.example"):
    """No admin is seeded; tests create one directly in the DB, exactly the
    way the owner is documented to promote an account in production."""
    with db_session_factory() as db:
        db.add(User(
            email=email, domain=email.split("@")[1],
            password_hash=hash_password("AdminPass123!"), is_admin=True,
        ))
        db.commit()


def test_domains_are_not_stored_in_the_database(client, db_session_factory):
    # Signup succeeds purely from the ALLOWED_DOMAINS env configuration,
    # with no allowed-domains table existing in the database at all.
    res = client.post(
        "/api/auth/signup",
        json={"email": "envonly@beta.example", "password": "Password123!"},
    )
    assert res.status_code == 201

    with db_session_factory() as db:
        assert "allowed_email_domains" not in _table_names(db)


def test_seed_does_not_store_domains(db_session_factory):
    from scripts.seed import seed_database

    with db_session_factory() as db:
        summary = seed_database(db)
        assert "allowed_email_domains" not in _table_names(db)
    assert "domains_created" not in summary


def test_signup_closed_when_allowed_domains_not_configured(client, monkeypatch):
    monkeypatch.setattr(get_settings(), "allowed_domains", "")

    res = client.post(
        "/api/auth/signup",
        json={"email": "anyone@beta.example", "password": "Password123!"},
    )
    assert res.status_code == 403
    assert "Signup is closed" in res.json()["detail"]
    assert ENV_ONLY_MESSAGE in res.json()["detail"]
    _assert_no_domain_leak(res.text)

    # The removed public endpoint still returns 404.
    domains_res = client.get("/api/auth/domains")
    assert domains_res.status_code == 404
    _assert_no_domain_leak(domains_res.text)


def test_domain_cap_of_one_enforced_by_user_count(
    client_factory, db_session_factory, monkeypatch
):
    monkeypatch.setattr(get_settings(), "allowed_domains", "solo.example:1,admin.example:5")

    first = client_factory()
    r1 = first.post(
        "/api/auth/signup",
        json={"email": "first@solo.example", "password": "Password123!"},
    )
    assert r1.status_code == 201

    second = client_factory()
    r2 = second.post(
        "/api/auth/signup",
        json={"email": "second@solo.example", "password": "Password123!"},
    )
    assert r2.status_code == 409
    assert r2.json()["detail"] == "This domain is full."
    _assert_no_domain_leak(r2.text, extra_domains=("solo.example",))

    public_res = second.get("/api/auth/domains")
    assert public_res.status_code == 404
    _assert_no_domain_leak(public_res.text, extra_domains=("solo.example",))

    _create_admin(db_session_factory)
    admin_client = client_factory()
    assert (
        admin_client.post(
            "/api/auth/login",
            json={"email": "boss@admin.example", "password": "AdminPass123!"},
        ).status_code
        == 200
    )

    domains = admin_client.get("/api/admin/domains").json()
    solo = next(d for d in domains if d["domain"] == "solo.example")
    assert solo["max_accounts"] == 1
    assert solo["used_accounts"] == 1
    assert solo["remaining_spots"] == 0


def test_admin_domains_access_control_and_read_only_env_config(
    client_factory, db_session_factory
):
    # Anonymous user cannot access GET /api/admin/domains
    anon_client = client_factory()
    anon_admin_res = anon_client.get("/api/admin/domains")
    assert anon_admin_res.status_code == 401
    _assert_no_domain_leak(anon_admin_res.text)

    # Regular logged-in non-admin user cannot access GET or POST /api/admin/domains
    user_client = client_factory()
    user_client.post(
        "/api/auth/signup",
        json={"email": "regular@beta.example", "password": "Password123!"},
    )
    user_admin_get = user_client.get("/api/admin/domains")
    assert user_admin_get.status_code == 403
    _assert_no_domain_leak(user_admin_get.text)

    denied = user_client.post(
        "/api/admin/domains",
        json={"domain": "newdomain.example", "max_accounts": 3, "is_active": True},
    )
    assert denied.status_code == 403

    _create_admin(db_session_factory)
    admin_client = client_factory()
    login_res = admin_client.post(
        "/api/auth/login",
        json={"email": "boss@admin.example", "password": "AdminPass123!"},
    )
    assert login_res.status_code == 200
    assert login_res.json()["is_admin"] is True

    # The admin list is the env configuration, read-only, with live usage
    # counted from the users table (the boss account uses 1 admin.example spot).
    listed = admin_client.get("/api/admin/domains")
    assert listed.status_code == 200
    by_domain = {d["domain"]: d for d in listed.json()}
    assert set(by_domain) == {"alpha.example", "beta.example", "admin.example"}
    assert by_domain["admin.example"]["max_accounts"] == 5
    assert by_domain["admin.example"]["used_accounts"] == 1
    assert by_domain["admin.example"]["remaining_spots"] == 4

    # Create / update / delete are refused with the env-only explanation.
    for res in (
        admin_client.post(
            "/api/admin/domains",
            json={"domain": "newdomain.example", "max_accounts": 3, "is_active": True},
        ),
        admin_client.patch(
            "/api/admin/domains/1",
            json={"max_accounts": 9, "is_active": True},
        ),
        admin_client.delete("/api/admin/domains/1"),
    ):
        assert res.status_code == 400
        assert ENV_ONLY_MESSAGE in res.json()["detail"]
        assert "not in the database" in res.json()["detail"]

    # And the refused create really changed nothing: the domain is still
    # not signup-able, because only ALLOWED_DOMAINS decides that.
    wayne_client = client_factory()
    signup_wayne = wayne_client.post(
        "/api/auth/signup",
        json={"email": "lucius@newdomain.example", "password": "Password123!"},
    )
    assert signup_wayne.status_code == 403
    assert signup_wayne.json()["detail"] == "This email domain is not allowed."

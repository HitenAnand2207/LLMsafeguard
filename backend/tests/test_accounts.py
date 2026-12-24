import config
from conftest import PASSWORD, WEB


def test_everything_private_needs_a_login(anon):
    for method, path in [
        ("GET", "/api/requests"),
        ("GET", "/api/stats"),
        ("GET", "/api/keys"),
        ("GET", "/api/auth/me"),
    ]:
        assert anon.request(method, path).status_code == 401
    assert anon.delete("/api/requests", headers=WEB).status_code == 401
    assert anon.post("/guard/inspect", json={"prompt": "hi"}).status_code == 401
    chat = anon.post("/v1/chat/completions", json={"messages": [{"role": "user", "content": "hi"}]})
    assert chat.status_code == 401


def test_signup_login_logout(web, anon):
    assert web.get("/api/auth/me").json()["user"]["email"] == "ada@example.com"
    web.post("/api/auth/logout")
    assert web.get("/api/auth/me").status_code == 401
    good = {"email": " ADA@example.com", "password": PASSWORD}
    assert anon.post("/api/auth/login", json={**good, "password": "wrong"}, headers=WEB).status_code == 401
    response = anon.post("/api/auth/login", json=good, headers=WEB)
    assert response.status_code == 200
    cookie = response.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie


def test_logout_kills_the_session_on_the_server(web, anon):
    token = web.cookies["sg_session"]
    web.post("/api/auth/logout")
    anon.cookies.set("sg_session", token)
    assert anon.get("/api/auth/me").status_code == 401


def test_cross_site_requests_are_refused(web):
    del web.headers["X-Safeguard-Client"]
    assert web.delete("/api/requests").status_code == 403
    assert web.post("/guard/inspect", json={"prompt": "hi"}).status_code == 403


def test_duplicate_and_weak_signups(web, anon):
    def sign_up(email, password):
        return anon.post("/api/auth/signup", json={"email": email, "password": password}, headers=WEB)

    assert sign_up("Ada@Example.com", PASSWORD).status_code == 409
    weak = sign_up("new@example.com", "short")
    assert weak.status_code == 422
    assert weak.json()["detail"] == "Use at least 10 characters for the password."


def test_signup_code(anon, monkeypatch):
    monkeypatch.setattr(config, "SIGNUP_CODE", "friends")
    body = {"email": "x@example.com", "password": PASSWORD}
    assert anon.post("/api/auth/signup", json=body, headers=WEB).status_code == 403
    body["signup_code"] = "friends"
    assert anon.post("/api/auth/signup", json=body, headers=WEB).status_code == 201


def test_recovery_code_works_once_and_ends_other_sessions(web, anon):
    body = {
        "email": "ada@example.com",
        "recovery_code": web.recovery_code.lower().replace("-", " "),
        "new_password": "another good one 7",
    }
    assert anon.post("/api/auth/recover", json=body, headers=WEB).status_code == 200
    assert web.get("/api/auth/me").status_code == 401
    assert anon.post("/api/auth/recover", json=body, headers=WEB).status_code == 401


def test_password_guessing_is_limited(web, anon):
    body = {"email": "ada@example.com", "password": "nope"}
    codes = [anon.post("/api/auth/login", json=body, headers=WEB).status_code for _ in range(12)]
    assert codes[0] == 401 and codes[-1] == 429


def test_change_password_and_delete_account(web):
    wrong = {"current_password": "nope", "new_password": "another good one 7"}
    assert web.post("/api/account/password", json=wrong).status_code == 403
    assert web.post("/api/account/password", json={**wrong, "current_password": PASSWORD}).status_code == 200
    web.post("/guard/inspect", json={"prompt": "hi"})
    web.post("/api/keys", json={"name": "k"})
    assert web.post("/api/account/delete", json={"password": "another good one 7"}).status_code == 200
    assert web.get("/api/auth/me").status_code == 401


def test_api_keys_are_per_account_and_revocable(make_user, anon):
    ada, bob = make_user("ada@example.com"), make_user("bob@example.com")
    created = ada.post("/api/keys", json={"name": "app"}).json()
    listed = ada.get("/api/keys").json()["keys"]
    assert created["secret"] not in str(listed)
    assert bob.get("/api/keys").json()["keys"] == []
    assert bob.delete(f"/api/keys/{created['key']['id']}").status_code == 404

    auth = {"Authorization": f"Bearer {created['secret']}"}
    assert anon.post("/guard/inspect", json={"prompt": "hi"}, headers=auth).status_code == 200
    assert anon.get("/api/requests", headers=auth).status_code == 401  # keys can't read the dashboard
    assert ada.delete(f"/api/keys/{created['key']['id']}").status_code == 200
    assert anon.post("/guard/inspect", json={"prompt": "hi"}, headers=auth).status_code == 401

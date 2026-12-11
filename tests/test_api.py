"""The chat API, history isolation and the admin usage view."""


def signup(client, email, password="good-password-1"):
    return client.post("/api/auth/signup", json={"email": email, "password": password})


def test_chat_requires_a_session(client, fresh_db):
    assert client.post("/api/chat", json={"message": "staff nurse"}).status_code == 401


def test_guest_can_chat_and_history_is_recorded(client, fresh_db):
    client.post("/api/guest")
    res = client.post("/api/chat", json={"message": "staff nurse eligibility"})
    assert res.status_code == 200
    body = res.json()
    assert body["refused"] is False
    assert body["citations"][0]["id"] == "L4"
    history = client.get("/api/history").json()["messages"]
    assert [m["role"] for m in history] == ["user", "assistant"]
    assert history[0]["content"] == "staff nurse eligibility"


def test_history_is_per_account(client, fresh_db):
    signup(client, "one@example.test")
    client.post("/api/chat", json={"message": "patwari"})
    client.post("/api/auth/logout")
    signup(client, "two@example.test")
    assert client.get("/api/history").json()["messages"] == []


def test_admin_usage_is_admin_only(client, fresh_db):
    signup(client, "plain@example.test")
    assert client.get("/api/admin/usage").status_code == 403
    client.post("/api/auth/logout")
    login = client.post("/api/auth/login", json={"email": "admin@example.test", "password": "admin-password-1"})
    assert login.status_code == 200
    usage = client.get("/api/admin/usage")
    assert usage.status_code == 200
    assert "questions" in usage.json()


def test_corpus_endpoint_lists_the_sample_data(client):
    data = client.get("/api/corpus").json()
    assert len(data["listings"]) >= 10
    assert any(rule["id"] == "R1" for rule in data["rules"])
    assert "Sample dataset" in data["note"]


def test_pages_serve_and_guard(client, fresh_db):
    assert client.get("/").status_code == 200
    # follow_redirects=False, otherwise the client follows /app -> / and reports 200.
    assert client.get("/app", follow_redirects=False).status_code in (302, 307)
    assert client.get("/admin", follow_redirects=False).status_code in (302, 307)
    client.post("/api/guest")
    assert client.get("/app").status_code == 200
    assert client.get("/admin", follow_redirects=False).status_code in (302, 307)

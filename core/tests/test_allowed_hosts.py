import pytest

ALLOWED = [
    "localhost",
    "localhost:8080",
    "127.0.0.1",
    "127.0.0.1:8000",
    "[::1]",
    "[::1]:8080",
]
REJECTED = [
    "example.com",
    "evil.com:8080",
    "localhost.evil.com",
    "evil-localhost",
    "127.0.0.2",
    "0.0.0.0",
    "testserver",
    "192.168.1.5:8080",
    "[::2]",
]


@pytest.mark.parametrize("host", ALLOWED)
def test_allowed_host_reaches_the_api(client, host):
    r = client.get("/api/health", headers={"Host": host})
    assert r.status_code == 200 and r.text == "ok"


@pytest.mark.parametrize("host", REJECTED)
def test_other_host_gets_400_invalid_host(client, host):
    r = client.get("/api/health", headers={"Host": host})
    assert r.status_code == 400
    body = r.json()
    assert body["error"]["code"] == "invalid_host"
    assert isinstance(body["error"]["message"], str) and body["error"]["message"]


@pytest.mark.parametrize(
    "method, path",
    [
        ("GET", "/api/health"),
        ("GET", "/api/projects"),
        ("GET", "/api/projects/nope"),
        ("GET", "/api/nothing-here"),
        ("GET", "/"),
        ("GET", "/some/web/route"),
        ("POST", "/api/projects"),
        ("PATCH", "/api/projects/nope"),
        ("DELETE", "/api/projects/nope"),
    ],
)
def test_bad_host_is_rejected_on_every_route(client, method, path):
    r = client.request(method, path, headers={"Host": "evil.com"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_host"


def test_bad_host_beats_validation_errors(client):
    r = client.post("/api/projects", json={}, headers={"Host": "evil.com"})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_host"


def test_bad_host_does_not_write(client, projects_dir):
    r = client.post(
        "/api/projects",
        json={"name": "Cats", "type": "detection"},
        headers={"Host": "evil.com"},
    )
    assert r.status_code == 400
    assert client.get("/api/projects").json() == []
    assert not projects_dir.exists() or list(projects_dir.iterdir()) == []


def test_allowed_host_keeps_normal_errors(client):
    r = client.get("/api/projects/nope", headers={"Host": "127.0.0.1:8080"})
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"


def test_web_app_answers_allowed_host_not_400(client):
    r = client.get("/", headers={"Host": "localhost:8080"})
    assert r.status_code != 400


def test_default_test_client_host_is_localhost(client):
    assert client.get("/api/health").status_code == 200

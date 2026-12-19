import pytest

CHANGING = ["POST", "PUT", "PATCH", "DELETE"]
PASSING = [
    ({}, "localhost"),
    ({"Origin": "http://localhost"}, "localhost"),
    ({"Origin": "HTTP://LocalHost"}, "localhost"),
    ({"Origin": "http://localhost:5173"}, "localhost:5173"),
    ({"Origin": "http://127.0.0.1:8080"}, "127.0.0.1:8080"),
    ({"Origin": "http://[::1]:8080"}, "[::1]:8080"),
]
REJECTED = [
    ("https://localhost", "localhost"),
    ("http://localhost:8080", "localhost"),
    ("http://localhost", "localhost:8080"),
    ("http://evil.com", "localhost"),
    ("null", "localhost"),
    ("", "localhost"),
]


def assert_invalid_origin(r):
    assert r.status_code == 403
    error = r.json()["error"]
    assert error["code"] == "invalid_origin"
    assert isinstance(error["message"], str) and error["message"]


@pytest.mark.parametrize("headers, host", PASSING)
def test_missing_or_matching_origin_passes(client, headers, host):
    r = client.post(
        "/api/projects",
        json={"name": "Cats", "type": "detection"},
        headers={**headers, "Host": host},
    )
    assert r.status_code == 201


@pytest.mark.parametrize("origin, host", REJECTED)
def test_other_origin_gets_403_invalid_origin(client, origin, host):
    r = client.post(
        "/api/projects",
        json={"name": "Cats", "type": "detection"},
        headers={"Origin": origin, "Host": host},
    )
    assert_invalid_origin(r)
    assert client.get("/api/projects").json() == []


@pytest.fixture
def image_id(client, project, add_images):
    add_images(project, [(10, 8)])
    return client.get(f"/api/projects/{project['id']}/images").json()["items"][0]["id"]


@pytest.mark.parametrize("method", CHANGING)
def test_every_changing_method_checks_the_origin(client, project, image_id, method):
    pid = project["id"]
    requests = {
        "POST": (
            f"/api/projects/{pid}/classes",
            {"name": "cat", "color": "#e86a92", "key": "1"},
        ),
        "PUT": (f"/api/images/{image_id}/annotations", {"version": 0, "shapes": []}),
        "PATCH": (f"/api/projects/{pid}", {"name": "Dogs"}),
        "DELETE": (f"/api/projects/{pid}", None),
    }
    path, body = requests[method]
    r = client.request(method, path, json=body, headers={"Origin": "http://evil.com"})
    assert_invalid_origin(r)
    assert client.get(f"/api/projects/{pid}").json()["name"] == "Cats"
    assert client.get(f"/api/projects/{pid}/classes").json() == []
    assert client.get(f"/api/images/{image_id}/annotations").json()["version"] == 0


def test_a_cross_site_upload_form_adds_nothing(client, project):
    r = client.post(
        f"/api/projects/{project['id']}/images",
        files=[("files", ("a.png", b"x", "image/png"))],
        headers={"Origin": "http://evil.com"},
    )
    assert_invalid_origin(r)
    assert client.get(f"/api/projects/{project['id']}/images").json()["items"] == []


def test_bad_host_is_checked_before_the_origin(client):
    r = client.post(
        "/api/projects",
        json={"name": "Cats", "type": "detection"},
        headers={"Host": "evil.com", "Origin": "http://evil.com"},
    )
    assert r.status_code == 400 and r.json()["error"]["code"] == "invalid_host"


@pytest.mark.parametrize(
    "method, path, body",
    [
        ("POST", "/api/projects", {}),
        ("PATCH", "/api/projects/nope", {"name": "x"}),
        ("DELETE", "/api/projects/nope", None),
        ("POST", "/api/projects/nope/images", None),
    ],
)
def test_origin_is_checked_before_not_found_and_validation(client, method, path, body):
    r = client.request(method, path, json=body, headers={"Origin": "http://evil.com"})
    assert_invalid_origin(r)

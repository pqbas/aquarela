import asyncio

import pytest

from gazerbeam.main import app


def call_without_host_header(path: str) -> tuple[int, bytes]:
    """Send a request whose headers carry no Host at all, straight to the app."""
    sent: list[dict] = []

    async def receive() -> dict:
        return {"type": "http.request", "body": b"", "more_body": False}

    async def send(message: dict) -> None:
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "query_string": b"",
        "headers": [],
        "client": ("127.0.0.1", 50000),
        "server": ("127.0.0.1", 8080),
    }
    asyncio.run(app(scope, receive, send))
    status = next(m["status"] for m in sent if m["type"] == "http.response.start")
    body = b"".join(
        m.get("body", b"") for m in sent if m["type"] == "http.response.body"
    )
    return status, body


@pytest.mark.parametrize("host", ["LOCALHOST", "LocalHost:8080", "LOCALHOST:1"])
def test_host_is_matched_in_any_letter_case(client, host):
    r = client.get("/api/health", headers={"Host": host})
    assert r.status_code == 200


def test_empty_host_is_rejected(client):
    r = client.get("/api/health", headers={"Host": ""})
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "invalid_host"


@pytest.mark.parametrize("path", ["/api/health", "/api/projects", "/"])
def test_request_without_host_header_is_rejected(client, path):
    status, body = call_without_host_header(path)
    assert status == 400
    assert b"invalid_host" in body

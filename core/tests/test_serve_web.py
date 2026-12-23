"""Acceptance tests for serving the web app with telescope (issue #9)."""

import json
import re
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from telescope.main import app

CORE_DIR = Path(__file__).resolve().parent.parent
HOST = "127.0.0.1"
STARTUP_TIMEOUT = 60


@pytest.fixture
def database(tmp_path, monkeypatch):
    url = f"sqlite:///{tmp_path / 'serve.db'}"
    monkeypatch.setenv("TELESCOPE_DATABASE_URL", url)
    return url


@pytest.fixture
def run_command(database):
    def run():
        return TestClient(app, base_url="http://localhost")

    return run


@pytest.fixture
def served(run_command):
    with run_command() as client:
        yield client


def projects(client):
    return json_of(client, "/api/projects")


def json_of(client, path):
    response = client.get(path)
    assert response.status_code == 200, f"{path} answered {response.status_code}"
    return response.json()


def test_root_serves_the_web_app_html(served):
    response = served.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].split(";")[0] == "text/html"
    assert b"<html" in response.content.lower()
    assert b'id="root"' in response.content


def test_assets_referenced_by_index_html_are_served(served):
    html = served.get("/").text

    refs = re.findall(r'(?:src|href)="([^"]+\.(?:js|css))"', html)

    assert any(ref.endswith(".js") for ref in refs)
    for ref in refs:
        assert not ref.startswith("http"), ref
        path = "/" + ref.lstrip("./")
        response = served.get(path)
        assert response.status_code == 200, path
        assert len(response.content) > 0, path
        assert response.headers["content-type"].split(";")[0] != "text/html", path


def test_api_still_works_next_to_the_web_app(served):
    response = served.get("/api/health")

    assert (response.status_code, response.content) == (200, b"ok")
    assert isinstance(projects(served), list)


def test_api_errors_are_json_not_the_web_app(served):
    response = served.get("/api/projects/does-not-exist")

    assert response.status_code == 404
    assert response.headers["content-type"].split(";")[0] == "application/json"


def test_command_still_serves_the_api(run_command):
    with run_command() as client:
        response = client.get("/api/health")

        assert (response.status_code, response.content) == (200, b"ok")
        assert projects(client) == []


def test_command_still_serves_the_web_app(run_command):
    with run_command() as client:
        response = client.get("/")

    assert response.status_code == 200
    assert response.headers["content-type"].split(";")[0] == "text/html"
    assert b"<html" in response.content.lower()


def test_unknown_non_api_path_falls_back_to_the_web_app(served):
    response = served.get("/some/client/route")

    assert response.status_code == 200
    assert response.headers["content-type"].split(";")[0] == "text/html"
    assert response.content == served.get("/").content


def test_unknown_api_path_still_answers_a_json_error(served):
    response = served.get("/api/no-such-endpoint")

    assert response.status_code == 404
    assert response.headers["content-type"].split(";")[0] == "application/json"


def pick_free_port():
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return sock.getsockname()[1]


def command(args, port):
    return ["uv", "run", "telescope", *args, "--port", f"{port}", "--no-browser"]


def test_command_line_serves_the_app_on_the_given_port(database):
    port = pick_free_port()
    process = subprocess.Popen(
        command([], port),
        cwd=CORE_DIR,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    try:
        url = f"http://{HOST}:{port}"
        for _ in range(STARTUP_TIMEOUT * 4):
            assert process.poll() is None
            try:
                with urllib.request.urlopen(f"{url}/api/projects", timeout=5) as r:
                    listed = json.loads(r.read())
                break
            except OSError:
                time.sleep(0.25)
        with urllib.request.urlopen(f"{url}/", timeout=5) as page:
            assert b'id="root"' in page.read()
        assert listed == []
    finally:
        process.terminate()
        process.wait(timeout=10)

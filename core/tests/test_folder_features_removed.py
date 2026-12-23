import socket
import subprocess
from pathlib import Path

CORE_DIR = Path(__file__).resolve().parent.parent


def test_folder_browsing_endpoint_is_gone(client, tmp_path):
    r = client.get("/api/folders", params={"path": str(tmp_path)})
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "not_found"


def test_command_rejects_a_folder_argument_without_serving(tmp_path, monkeypatch):
    monkeypatch.setenv("GAZERBEAM_DATABASE_URL", f"sqlite:///{tmp_path / 'cli.db'}")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    result = subprocess.run(
        ["uv", "run", "gazerbeam", str(tmp_path), "--port", f"{port}", "--no-browser"],
        cwd=CORE_DIR,
        check=False,
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 2
    with socket.socket() as sock:
        assert sock.connect_ex(("127.0.0.1", port)) != 0

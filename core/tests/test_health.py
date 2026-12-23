from fastapi.testclient import TestClient

from telescope.main import app

client = TestClient(app, base_url="http://localhost")


def test_health_responde_ok():
    response = client.get("/api/health")

    assert response.status_code == 200
    assert response.text == "ok"

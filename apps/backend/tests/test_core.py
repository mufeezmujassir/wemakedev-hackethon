from pydantic import ValidationError
from sqlalchemy.exc import OperationalError

from app.core.config import Settings


def test_missing_secret_rejected():
    try:
        Settings(jwt_secret="", internal_api_token="valid-worker-token-32-characters-long", _env_file=None)
    except ValidationError:
        pass
    else:
        raise AssertionError("Startup must reject missing secrets")


def test_readiness_database_failure_is_sanitized(client, monkeypatch):
    from app.api.routes import health

    def unavailable(_session):
        raise OperationalError("SELECT 1", {}, Exception("database unavailable"))

    monkeypatch.setattr(health, "check_ready", unavailable)
    response = client.get("/api/v1/ready")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DATABASE_UNAVAILABLE"
    assert "SELECT 1" not in response.text

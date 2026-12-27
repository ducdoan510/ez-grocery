from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.config import Settings, normalize_database_url
from app.main import configure_spa_static


def test_normalize_database_url():
    assert (
        normalize_database_url("postgres://u:p@host.neon.tech/db?sslmode=require")
        == "postgresql+psycopg://u:p@host.neon.tech/db?sslmode=require"
    )
    assert (
        normalize_database_url("postgresql://u:p@host.neon.tech/db")
        == "postgresql+psycopg://u:p@host.neon.tech/db"
    )
    assert (
        normalize_database_url("postgresql+psycopg://u:p@host/db")
        == "postgresql+psycopg://u:p@host/db"
    )
    assert normalize_database_url("sqlite:///./ez_grocery.db") == "sqlite:///./ez_grocery.db"


def test_public_url_derives_oauth_and_frontend():
    s = Settings(public_url="https://ez-grocery-abc.a.run.app/")
    assert s.effective_frontend_url == "https://ez-grocery-abc.a.run.app"
    assert s.effective_backend_url == "https://ez-grocery-abc.a.run.app"
    assert s.effective_google_redirect_uri == (
        "https://ez-grocery-abc.a.run.app/api/auth/google/callback"
    )

    # Explicit redirect URI overrides PUBLIC_URL derivation
    s2 = Settings(
        public_url="https://ez-grocery-abc.a.run.app",
        google_redirect_uri="https://custom.example.com/api/auth/google/callback",
    )
    assert s2.effective_google_redirect_uri == "https://custom.example.com/api/auth/google/callback"


def test_spa_static_serving_and_api_404_isolation(tmp_path: Path):
    assets = tmp_path / "assets"
    assets.mkdir()
    (tmp_path / "index.html").write_text("<html><body>ez-grocery-spa</body></html>")
    (assets / "app.js").write_text("console.log('ok');")

    test_app = FastAPI()

    @test_app.get("/api/ping")
    def ping():
        return {"pong": True}

    assert configure_spa_static(test_app, static_dir=tmp_path) is True

    with TestClient(test_app) as c:
        assert c.get("/api/ping").json() == {"pong": True}
        # Unknown API route must still return JSON 404, not index.html
        missing_api = c.get("/api/nonexistent")
        assert missing_api.status_code == 404
        assert missing_api.json()["detail"] == "API endpoint not found"

        # Root and /invite/<token> deep links return the React SPA
        assert "ez-grocery-spa" in c.get("/").text
        assert "ez-grocery-spa" in c.get("/invite/abc123token").text
        assert "console.log('ok');" in c.get("/assets/app.js").text

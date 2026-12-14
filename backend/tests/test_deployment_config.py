import json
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


def test_public_url_and_vercel_url_derivation():
    # Vercel system production URL auto-derives HTTPS origin & Google callback
    s_vercel = Settings(
        vercel="1",
        vercel_project_production_url="ez-grocery.vercel.app",
        vercel_url="ez-grocery-git-main.vercel.app",
    )
    assert s_vercel.is_vercel is True
    assert s_vercel.effective_frontend_url == "https://ez-grocery.vercel.app"
    assert s_vercel.effective_backend_url == "https://ez-grocery.vercel.app"
    assert (
        s_vercel.effective_google_redirect_uri
        == "https://ez-grocery.vercel.app/api/auth/google/callback"
    )

    # Preview fallback uses VERCEL_URL when production URL is unset
    s_preview = Settings(vercel="1", vercel_url="ez-grocery-pr-12.vercel.app")
    assert s_preview.effective_frontend_url == "https://ez-grocery-pr-12.vercel.app"

    # Explicit PUBLIC_URL takes priority over Vercel URLs
    s_custom = Settings(
        vercel="1",
        vercel_project_production_url="ez-grocery.vercel.app",
        public_url="https://grocery.example.com/",
    )
    assert s_custom.effective_frontend_url == "https://grocery.example.com"
    assert (
        s_custom.effective_google_redirect_uri
        == "https://grocery.example.com/api/auth/google/callback"
    )

    # Explicit GOOGLE_REDIRECT_URI overrides all derived URLs
    s_override = Settings(
        public_url="https://grocery.example.com",
        google_redirect_uri="https://custom.example.com/api/auth/google/callback",
    )
    assert (
        s_override.effective_google_redirect_uri
        == "https://custom.example.com/api/auth/google/callback"
    )


def test_vercel_json_services_config():
    repo_root = Path(__file__).resolve().parents[2]
    cfg_path = repo_root / "vercel.json"
    assert cfg_path.is_file()
    cfg = json.loads(cfg_path.read_text())

    assert "frontend" in cfg["services"]
    assert "backend" in cfg["services"]
    assert cfg["services"]["frontend"]["framework"] == "vite"
    assert cfg["services"]["backend"]["framework"] == "fastapi"
    assert cfg["services"]["backend"]["entrypoint"] == "app.main:app"
    assert cfg["rewrites"][0]["source"] == "/api/(.*)"
    assert cfg["rewrites"][0]["destination"] == {"service": "backend"}
    assert cfg["rewrites"][1]["destination"] == {"service": "frontend"}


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

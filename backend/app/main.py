from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import init_db
from app.routers import auth, brainstorm, inventory, kitchens, recipes, shopping


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


def _resolve_static_dir() -> Path | None:
    candidates: list[Path] = []
    if settings.static_dir.strip():
        candidates.append(Path(settings.static_dir.strip()))
    # Default locations: Docker (/app/static) or repo checkout (../frontend/dist)
    repo_dist = Path(__file__).resolve().parents[2] / "frontend" / "dist"
    candidates.append(repo_dist)
    for path in candidates:
        if path.is_dir() and (path / "index.html").is_file():
            return path
    return None


def configure_spa_static(target_app: FastAPI, static_dir: Path | None = None) -> bool:
    """Mount built React SPA assets & catch-all fallback when a production dist directory exists."""
    resolved = static_dir or _resolve_static_dir()
    if resolved is None or not (resolved / "index.html").is_file():
        return False

    assets_dir = resolved / "assets"
    if assets_dir.is_dir():
        target_app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="spa-assets")

    index_file = resolved / "index.html"
    resolved_root = resolved.resolve()

    @target_app.get("/{full_path:path}", include_in_schema=False)
    def serve_spa(full_path: str):
        if full_path == "api" or full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API endpoint not found")
        if full_path:
            candidate = (resolved_root / full_path).resolve()
            if candidate.is_relative_to(resolved_root) and candidate.is_file():
                return FileResponse(candidate)
        return FileResponse(index_file)

    return True


app = FastAPI(
    title="ez-grocery API",
    description="Family pantry inventory, saved recipes, hybrid dish brainstorming, and inventory-aware shopping lists.",
    version="0.1.0",
    lifespan=lifespan,
)

origins = {
    settings.effective_frontend_url,
    "http://localhost:5173",
    "http://127.0.0.1:5173",
}
if settings.vercel_url.strip():
    v_url = settings.vercel_url.strip().rstrip("/")
    origins.add(v_url if v_url.startswith("http") else f"https://{v_url}")

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(origins),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(kitchens.router)
app.include_router(inventory.router)
app.include_router(recipes.router)
app.include_router(brainstorm.router)
app.include_router(shopping.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


if not settings.is_vercel:
    configure_spa_static(app)

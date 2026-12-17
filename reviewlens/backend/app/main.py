"""
FastAPI entrypoint for AspectIQ.

Exposes REST API endpoints under `/api/*`, interactive Swagger UI at `/docs`,
and a `/api/health` endpoint reporting active provider and database status.
"""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.config import get_settings
from app.database import init_db
from app.routers import analysis, evaluation, image_analysis, insights, products, reviews


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize database tables cleanly on application startup."""
    init_db()
    yield


settings = get_settings()

app = FastAPI(
    title="AspectIQ API",
    description="AI-Based Product Review Intelligence System with Aspect-Based Sentiment Extraction",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list or ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(products.router)
app.include_router(reviews.router)
app.include_router(analysis.router)
app.include_router(image_analysis.router)
app.include_router(insights.router)
app.include_router(evaluation.router)


@app.get("/api/health", tags=["Health"])
def health_check() -> dict[str, str]:
    """Return service health, active LLM provider, and model name (never secrets)."""
    current = get_settings()
    return {
        "status": "ok",
        "provider": current.llm_provider,
        "model": current.active_model_name,
    }


# ── Serve built React frontend (SPA) when frontend/dist exists ───────────────
# This allows AspectIQ to run permanently as a single self-contained server
# without needing a separate Node/Vite dev server running.
FRONTEND_DIST_DIR = (
    Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
).resolve()

if (FRONTEND_DIST_DIR / "assets").is_dir():
    app.mount(
        "/assets",
        StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")),
        name="frontend-assets",
    )


@app.get("/{full_path:path}", include_in_schema=False)
def serve_frontend_spa(full_path: str):
    """Serve built React static files and fall back to index.html for client routes."""
    if full_path == "api" or full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API endpoint not found.")

    if not FRONTEND_DIST_DIR.is_dir():
        raise HTTPException(
            status_code=404,
            detail="Frontend build not found. Run 'npm run build' in frontend/.",
        )

    if full_path:
        candidate = (FRONTEND_DIST_DIR / full_path).resolve()
        if candidate.is_relative_to(FRONTEND_DIST_DIR) and candidate.is_file():
            return FileResponse(str(candidate))

    index_file = FRONTEND_DIST_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(
            str(index_file),
            headers={"Cache-Control": "no-store, no-cache, must-revalidate"},
        )
    raise HTTPException(status_code=404, detail="index.html not found.")

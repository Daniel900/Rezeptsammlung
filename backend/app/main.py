import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import select, text

from app.config import get_settings
from app.db import SessionLocal
from app.importer.pipeline import Worker
from app.middleware import (
    BodySizeLimitMiddleware,
    CSRFMiddleware,
    RateLimitMiddleware,
    SecurityHeadersMiddleware,
)
from app.models import User
from app.routers import admin, auth, imports, public, recipes, shares
from app.security.passwords import PasswordPolicyError, check_policy, hash_password

log = logging.getLogger("app")


def bootstrap_admin() -> None:
    """Create the first admin from ADMIN_EMAIL / ADMIN_PASSWORD if no user exists yet."""
    settings = get_settings()
    if not settings.admin_email or not settings.admin_password:
        return
    with SessionLocal() as db:
        if db.scalar(select(User.id).limit(1)) is not None:
            return
        password = settings.admin_password.get_secret_value()
        try:
            check_policy(password, email=settings.admin_email)
        except PasswordPolicyError as e:
            log.error("ADMIN_PASSWORD rejected by password policy (%s); admin not created", e)
            return
        db.add(
            User(
                email=settings.admin_email.lower(),
                display_name=settings.admin_name,
                password_hash=hash_password(password),
                role="admin",
            )
        )
        db.commit()
        log.info("Initial admin account created for %s", settings.admin_email)


def create_app(start_worker: bool | None = None) -> FastAPI:
    settings = get_settings()
    logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    if start_worker is None:
        start_worker = not settings.is_test

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        settings.upload_dir.mkdir(parents=True, exist_ok=True)
        settings.photo_dir.mkdir(parents=True, exist_ok=True)
        bootstrap_admin()
        worker = Worker(settings.import_worker_threads) if start_worker else None
        if worker:
            worker.start()
        yield
        if worker:
            worker.stop()

    app = FastAPI(
        title=settings.app_name,
        lifespan=lifespan,
        docs_url="/api/docs" if settings.environment == "development" else None,
        redoc_url=None,
        openapi_url="/api/openapi.json" if settings.environment == "development" else None,
    )

    # Order: the last added middleware is the outermost one.
    app.add_middleware(CSRFMiddleware, settings=settings)
    app.add_middleware(RateLimitMiddleware, settings=settings)
    app.add_middleware(SecurityHeadersMiddleware, settings=settings)
    app.add_middleware(BodySizeLimitMiddleware, settings=settings)

    for r in (auth.router, admin.router, recipes.router, shares.router, public.router, imports.router):
        app.include_router(r)

    @app.get("/api/health", include_in_schema=False)
    def health():
        with SessionLocal() as db:
            db.execute(text("SELECT 1"))
        return {"status": "ok"}

    @app.get("/api/config", include_in_schema=False)
    def public_config():
        return {
            "app_name": settings.app_name,
            "ai_enabled": settings.ai_provider == "mock" or bool(settings.ai_base_url),
        }

    @app.api_route("/api/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"], include_in_schema=False)
    def api_not_found(path: str):
        return JSONResponse({"detail": "not_found"}, status_code=404)

    static_dir = Path(settings.static_dir).resolve()
    # Allowlist of the built frontend files, collected once at startup. Request paths are only used
    # as dictionary keys and are never joined into filesystem paths (no path traversal possible).
    static_files: dict[str, Path] = (
        {p.relative_to(static_dir).as_posix(): p for p in static_dir.rglob("*") if p.is_file()}
        if static_dir.is_dir()
        else {}
    )
    index = static_files.get("index.html")

    @app.api_route("/{path:path}", methods=["GET", "HEAD"], include_in_schema=False)
    def spa(path: str):
        candidate = static_files.get(path)
        if candidate is not None:
            headers = {}
            if path.startswith("assets/"):
                headers["Cache-Control"] = "public, max-age=31536000, immutable"
            return FileResponse(candidate, headers=headers)
        if index is None:
            raise HTTPException(404, "frontend_not_built")
        resp = FileResponse(index, headers={"Cache-Control": "no-cache"})
        if path.startswith("s/"):
            resp.headers["X-Robots-Tag"] = "noindex, nofollow"
        return resp

    return app


app = create_app()

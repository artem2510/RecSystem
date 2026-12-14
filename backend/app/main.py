"""Точка входу FastAPI: життєвий цикл (міграції БД, побудова рушія), захисні заголовки, маршрути REST API."""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import admin, auth, billing, catalog, insights, interactions, recommendations, together
from app.core.config import settings
from app.core.database import SessionLocal
from app.core.migrate import upgrade_schema
from app.core.middleware import ConcurrencyLimitMiddleware, SecurityHeadersMiddleware
from app.core.security import hash_password
from app.services.billing import BillingError
from app.services.engine import engine

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


@asynccontextmanager
async def lifespan(_: FastAPI):
    upgrade_schema()
    with SessionLocal() as db:
        if settings.ADMIN_EMAIL and settings.ADMIN_PASSWORD:
            admin.ensure_admin(db, settings.ADMIN_EMAIL, hash_password(settings.ADMIN_PASSWORD))
        engine.startup(db)
    yield


app = FastAPI(title=settings.PROJECT_NAME, version="2.1.0", lifespan=lifespan,
              openapi_url=f"{settings.API_PREFIX}/openapi.json", docs_url="/docs")
app.add_middleware(CORSMiddleware, allow_origins=settings.CORS_ORIGINS, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
                   allow_headers=["Authorization", "Content-Type"])
app.add_middleware(ConcurrencyLimitMiddleware, limit=settings.DB_POOL_SIZE)
app.add_middleware(SecurityHeadersMiddleware)


@app.exception_handler(BillingError)
async def billing_error(_: Request, exc: BillingError):
    return JSONResponse({"detail": str(exc)}, status_code=400)


for module in (auth, catalog, recommendations, interactions, insights, billing, together, admin):
    app.include_router(module.router, prefix=settings.API_PREFIX)


@app.get("/health", tags=["Службові"])
def health():
    return {"status": "ok" if engine.ready else "starting", "sbert": engine.encoder is not None}

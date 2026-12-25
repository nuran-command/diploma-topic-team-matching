from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.entra import router as entra_router
from app.api.admin import router as admin_router
from app.api.admin_audit import router as admin_audit_router
from app.api.catalogs import router as catalogs_router
from app.api.profiles import router as profiles_router
from app.api.topics import router as topics_router
from app.api.quotas import router as quotas_router
from app.api.recommendations import router as recommendations_router
from app.api.teams import router as teams_router
from app.api.applications import router as applications_router
from app.api.programs import router as programs_router
from app.api.supervisors import router as supervisors_router
from app.api.imports import router as imports_router
from app.core.config import settings
from app.core.database import engine, session_factory
from app.core.security import signing_key
from app.services.catalogs import seed_catalogs


@asynccontextmanager
async def lifespan(app: FastAPI):
    signing_key()
    try:
        async with session_factory() as session:
            await seed_catalogs(session)
        yield
    finally:
        await engine.dispose()


app = FastAPI(
    title="Diploma Topic & Team Matching API",
    version="1.0.0",
    description="Backend API for diploma project topic selection and student team formation at Astana IT University",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth_router, prefix=settings.API_V1_STR)
app.include_router(entra_router, prefix=settings.API_V1_STR)
app.include_router(admin_router, prefix=settings.API_V1_STR)
app.include_router(admin_audit_router, prefix=settings.API_V1_STR)
app.include_router(catalogs_router, prefix=settings.API_V1_STR)
app.include_router(profiles_router, prefix=settings.API_V1_STR)
app.include_router(topics_router, prefix=settings.API_V1_STR)
app.include_router(quotas_router, prefix=settings.API_V1_STR)
app.include_router(recommendations_router, prefix=settings.API_V1_STR)
app.include_router(teams_router, prefix=settings.API_V1_STR)
app.include_router(applications_router, prefix=settings.API_V1_STR)
app.include_router(programs_router, prefix=settings.API_V1_STR)
app.include_router(supervisors_router, prefix=settings.API_V1_STR)
app.include_router(imports_router, prefix=settings.API_V1_STR)


@app.get("/")
def root():
    return {
        "message": "Welcome to Diploma Topic & Team Matching API",
        "docs": "/docs",
        "health": "/health",
    }


@app.get("/health")
def health_check():
    return {"status": "ok", "service": "diploma-matching-api"}

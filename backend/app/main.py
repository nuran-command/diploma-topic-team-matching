from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.auth import router as auth_router
from app.api.admin import router as admin_router
from app.core.config import settings
from app.core.database import engine
from app.core.security import signing_key


@asynccontextmanager
async def lifespan(app: FastAPI):
    signing_key()
    try:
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
app.include_router(admin_router, prefix=settings.API_V1_STR)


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

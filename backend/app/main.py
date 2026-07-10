from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse

from app.api.v1.endpoints.health import bump_request_count
from app.api.v1.router import api_router
from app.core.config import settings
from app.core.errors import AppError, app_error_handler, http_exception_handler
from app.core.idempotency import IdempotencyMiddleware
from app.core.rate_limit import RateLimitMiddleware
from app.services.redis_client import close_redis
from fastapi import HTTPException


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if not settings.database_url:
        raise RuntimeError("DATABASE_URL is required")
    yield
    await close_redis()


app = FastAPI(
    title="Meet API",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_exception_handler(AppError, app_error_handler)
app.add_exception_handler(HTTPException, http_exception_handler)

origins = [
    settings.web_url,
    "http://localhost:5173",
    "http://localhost:8081",
    "http://localhost:19006",
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=origins if settings.is_production else ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(IdempotencyMiddleware)
app.add_middleware(RateLimitMiddleware)


@app.middleware("http")
async def count_requests(request: Request, call_next):
    bump_request_count()
    return await call_next(request)


@app.get("/")
async def root():
    return RedirectResponse("/api/v1/health")


app.include_router(api_router, prefix="/api/v1")

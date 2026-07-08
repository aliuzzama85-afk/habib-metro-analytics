import asyncio
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from contextlib import asynccontextmanager
import logging
import redis.asyncio as aioredis

from app.core.config import settings
from app.core.database import init_db, AsyncSessionLocal
from app.api import auth, branches, dashboard, forecasts, users, admin, websocket, analytics, chat, predict
from app.services.forecast_service import generate_all_forecasts
from app.services.branch_analytics_service import seed_branch_analytics_if_empty
from app.services.lgb_service import load_lgb_models

logging.basicConfig(
    level=getattr(logging, settings.LOG_LEVEL, logging.INFO),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Habib Metro Analytics API...")
    await init_db()
    app.state.redis = aioredis.from_url(settings.REDIS_URL, decode_responses=True)

    # Load LightGBM models synchronously (fast, ~1 second)
    load_lgb_models()
    logger.info("Application startup complete")

    # Kick off ML forecast generation in the background — non-blocking
    asyncio.create_task(generate_all_forecasts())
    # Seed branch analytics sample data if table is empty
    asyncio.create_task(_seed_analytics_task())

    yield
    await app.state.redis.close()
    logger.info("Application shutdown complete")


async def _seed_analytics_task():
    async with AsyncSessionLocal() as db:
        try:
            count = await seed_branch_analytics_if_empty(db)
            if count:
                logger.info(f"Analytics seed complete: {count} rows inserted")
        except Exception as exc:
            logger.warning(f"Analytics seed failed: {exc}")


app = FastAPI(
    title="Habib Metro Analytics API",
    description="Branch Performance Analytics Dashboard with Predictive Footfall Forecasting — IBA Karachi FYP",
    version="1.0.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url="/redoc",
    redirect_slashes=False,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.BACKEND_CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Health"])
async def health():
    return {"status": "ok"}


app.include_router(auth.router, prefix="/api/auth", tags=["Authentication"])
app.include_router(branches.router, prefix="/api/branches", tags=["Branches"])
app.include_router(dashboard.router, prefix="/api/dashboard", tags=["Dashboard"])
app.include_router(forecasts.router, prefix="/api/forecasts", tags=["Forecasts"])
app.include_router(users.router, prefix="/api/users", tags=["Users"])
app.include_router(admin.router, prefix="/api/admin", tags=["Admin"])
app.include_router(websocket.router, tags=["WebSocket"])
app.include_router(analytics.router, prefix="/api/analytics", tags=["Analytics"])
app.include_router(chat.router, prefix="/api/chat", tags=["Chat"])
app.include_router(predict.router, prefix="/api/predict", tags=["Predict"])


@app.exception_handler(Exception)
async def global_exception_handler(request: Request, exc: Exception):
    logger.error(f"Unhandled exception on {request.url}: {exc}", exc_info=True)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error"},
    )

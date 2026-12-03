"""FastAPI application entry point for the local research simulator."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes.ai import router as ai_router
from app.api.routes.comparison import router as comparison_router
from app.api.routes.health import router as health_router
from app.api.routes.ml import router as ml_router
from app.api.routes.fees import router as fees_router
from app.api.routes.experiments import router as experiments_router
from app.api.routes.scenarios import router as scenarios_router
from app.api.routes.strategies import router as strategies_router
from app.api.routes.routing import router as routing_router
from app.api.routes.testnet import router as testnet_router
from app.api.routes.utxo import router as utxo_router
from app.config import get_settings
from app.database.session import initialize_database

settings = get_settings()
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    """Initialize durable local resources before requests are accepted."""
    initialize_database()
    yield


app = FastAPI(
    title=settings.app_name,
    description=(
        "A local-first, synthetic-data research simulator with an optional live mode that "
        "signs and broadcasts on Bitcoin test networks only. It never touches mainnet."
    ),
    version="0.1.0",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(health_router, prefix="/api")
app.include_router(comparison_router, prefix="/api")
app.include_router(ai_router, prefix="/api")
app.include_router(ml_router, prefix="/api")
app.include_router(fees_router, prefix="/api")
app.include_router(experiments_router, prefix="/api")
app.include_router(scenarios_router, prefix="/api")
app.include_router(strategies_router, prefix="/api")
app.include_router(routing_router, prefix="/api")
app.include_router(utxo_router, prefix="/api")
app.include_router(testnet_router, prefix="/api")

"""Health endpoint for local setup verification."""

from fastapi import APIRouter
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.schemas import HealthResponse
from app.database.session import get_db

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    """Verify API and database connectivity without touching any Bitcoin network."""
    database: Session = next(get_db())
    try:
        database.execute(text("SELECT 1"))
        database_status = "connected"
    finally:
        database.close()
    return HealthResponse(
        status="ok",
        app_name="Intelligent Bitcoin Payment Optimization",
        database=database_status,
        mode=(
            "synthetic simulation + live testnet"
            if get_settings().testnet_wallet_wif
            else "synthetic/replayed simulation only"
        ),
        safety_notice=(
            "Simulation uses synthetic data only. The optional live mode signs with a "
            "test-network key only; mainnet keys and addresses are refused."
        ),
    )

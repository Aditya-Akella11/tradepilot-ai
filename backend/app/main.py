from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.adapters.market_data import (
    MarketDataConfigurationError,
    MarketDataRequestError,
)
from app.config import get_settings
from app.routers import admin, auth, market, portfolio, simulator, watchlist

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="TradePilot AI - Personal Trading Assistant Backend (Database-First, Live Providers Only)",
)


@app.exception_handler(MarketDataConfigurationError)
def market_data_config_error_handler(_: Request, exc: MarketDataConfigurationError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(MarketDataRequestError)
def market_data_request_error_handler(_: Request, exc: MarketDataRequestError):
    return JSONResponse(status_code=502, content={"detail": str(exc)})


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(market.router)
app.include_router(watchlist.router)
app.include_router(portfolio.router)
app.include_router(admin.router)
app.include_router(simulator.router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": settings.app_name,
        "market_data_sources": {
            "bulk": bool(
                settings.market_data_bulk_api_key
                and settings.market_data_bulk_api_secret
                and settings.market_data_bulk_base_url
            ),
            "primary": bool(
                settings.market_data_primary_api_key
                and settings.market_data_primary_base_url
                and settings.market_data_primary_auth_header
                and settings.market_data_primary_sector_field
            ),
            "history": bool(
                settings.market_data_history_api_key
                and settings.market_data_history_base_url
            ),
            "history_fallback": bool(
                settings.market_data_history_fallback_api_key
                and settings.market_data_history_fallback_base_url
            ),
            "verification": bool(
                settings.market_data_verification_api_key
                and settings.market_data_verification_base_url
            ),
        },
        "reference_today": settings.reference_today.isoformat(),
        "historical_cutoff": settings.historical_cutoff_date.isoformat(),
    }

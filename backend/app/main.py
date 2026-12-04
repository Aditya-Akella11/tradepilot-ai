from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.adapters.market_data import ProviderConfigurationError, ProviderRequestError
from app.config import get_settings
from app.routers import admin, auth, market, portfolio, simulator, watchlist

settings = get_settings()

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="TradePilot AI - Personal Trading Assistant Backend (Database-First, Live Providers Only)",
)


@app.exception_handler(ProviderConfigurationError)
def provider_config_error_handler(_: Request, exc: ProviderConfigurationError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})


@app.exception_handler(ProviderRequestError)
def provider_request_error_handler(_: Request, exc: ProviderRequestError):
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
        "providers": ["finnhub", "tiingo", "massive", "alphavantage"],
        "finnhub_configured": bool(settings.finnhub_api_key),
        "tiingo_configured": bool(settings.tiingo_api_key),
        "massive_configured": bool(settings.massive_api_key),
        "alphavantage_configured": bool(settings.alphavantage_api_key),
        "reference_today": settings.reference_today.isoformat(),
        "historical_cutoff": settings.historical_cutoff_date.isoformat(),
    }

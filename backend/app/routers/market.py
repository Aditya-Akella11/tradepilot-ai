import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import SignalSnapshot, StockProfile, User
from app.schemas import (
    AssistantAskIn,
    AssistantAskOut,
    MarketNewsBundleOut,
    IntradayOut,
    MarketOverviewOut,
    PriceStanceOut,
    ScreenerResponseOut,
    StockCatalogEntryOut,
    StockDetailOut,
    StockSummaryOut,
    FundamentalsListResponseOut,
    FundamentalsDetailOut,
)
from app.security import get_current_user
from app.services.indicators import generate_assistant_answer
from app.services.market_service import (
    _apply_shock_hold,
    _load_bars,
    _load_bars_for_tickers,
    _summary_from_bars,
    get_intraday,
    get_market_news_bundle,
    get_market_overview,
    get_stock_detail,
)
from app.services.indicators import compute_indicators_from_bars, derive_signal_breakdown
from app.services.price_stance import compute_price_stance
from app.services.screener_service import get_stock_screener
from app.services.fundamentals_service import (
    compute_fundamentals,
    load_fundamentals_context,
)
from app.services.read_cache import market_read_cache
from app.services.market_service import market_read_version

router = APIRouter(prefix="/api/market", tags=["market"])
logger = logging.getLogger(__name__)


def _parse_filter_values(
    raw: str | None,
    *,
    allowed: set[str],
    label: str,
    uppercase: bool = False,
) -> set[str]:
    if not raw:
        return set()
    values = {part.strip() for part in raw.split(",") if part.strip()}
    if uppercase:
        values = {value.upper() for value in values}
    invalid = values - allowed
    if invalid:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid {label}: {', '.join(sorted(invalid))}",
        )
    return values


@router.get("/overview", response_model=MarketOverviewOut)
def market_overview(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    return get_market_overview(db)


@router.get("/price-stance", response_model=PriceStanceOut)
def stock_price_stance(
    ticker: str = Query(min_length=1, max_length=16),
    price: float = Query(gt=0, allow_inf_nan=False),
    mode: Literal["bought", "considering"] = Query(default="bought"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    norm = ticker.strip().upper()
    profile = db.scalar(select(StockProfile).where(StockProfile.ticker == norm))
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticker not found - check the symbol and try again.",
        )

    bars = _load_bars(db, norm)
    if not bars:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No stored price history is available for this ticker.",
        )
    indicators = compute_indicators_from_bars(bars, include_series=False)
    breakdown = derive_signal_breakdown(
        float(bars[-1].close),
        indicators,
        bars,
        bars[-1].date,
        with_shock_hold=True,
    )
    previous_snapshot = db.scalar(
        select(SignalSnapshot)
        .where(
            SignalSnapshot.ticker == norm,
            SignalSnapshot.bar_date < bars[-1].date,
        )
        .order_by(SignalSnapshot.bar_date.desc())
        .limit(1)
    )
    breakdown, rating_held_by_shock = _apply_shock_hold(
        breakdown, previous_snapshot
    )
    summary = _summary_from_bars(
        profile,
        bars,
        "from_database",
        indicators=indicators,
        breakdown=breakdown,
    )
    if summary is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No stored price history is available for this ticker.",
        )
    stance = compute_price_stance(
        signal=breakdown.signal,
        outlook=breakdown.trend_bias,
        latest_close=summary.price,
        buy_price=price,
        risk_level=summary.risk_level,
        five_day_change_percent=summary.five_day_change_percent,
        rating_held_by_shock=rating_held_by_shock,
        avg_daily_move_percent=breakdown.avg_daily_move_percent,
        mode=mode,
        sma200=(
            indicators.latest_sma200
            if len(bars) >= 200
            else None
        ),
    )
    if stance is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Price must be greater than zero.",
        )
    return stance


@router.get("/screener", response_model=ScreenerResponseOut)
def stock_screener(
    signal: list[str] | None = Query(default=None),
    trend_bias: str | None = Query(default=None, max_length=32),
    risk_levels: str | None = Query(default=None, max_length=64),
    sector: str | None = Query(default=None, max_length=120),
    min_market_cap: float | None = Query(default=None),
    max_market_cap: float | None = Query(default=None),
    rsi_min: float | None = Query(default=None, ge=0, le=100),
    rsi_max: float | None = Query(default=None, ge=0, le=100),
    trend_position: str | None = Query(default=None),
    q: str = Query(default="", max_length=60),
    sort: str = Query(default="score"),
    direction: str = Query(default="desc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    allowed_sorts = {
        "score", "change_percent", "market_cap", "price", "ticker",
        "rsi", "price_vs_sma200_percent",
    }
    allowed_directions = {"asc", "desc"}
    allowed_positions = {"above_sma200", "below_sma200"}
    if sort not in allowed_sorts:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid sort: {sort}",
        )
    if direction not in allowed_directions:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid direction: {direction}",
        )
    if trend_position is not None and trend_position not in allowed_positions:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Invalid trend_position: {trend_position}",
        )

    selected_signal = None
    if signal:
        if len(signal) > 1 or "," in signal[0]:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Choose at most one screener signal.",
            )
        value = signal[0].strip().upper()
        if value:
            if value not in {"BUY", "WATCH", "HOLD", "SELL"}:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                    detail=f"Invalid signal: {value}",
                )
            selected_signal = value

    return get_stock_screener(
        db,
        signal=selected_signal,
        trend_bias=_parse_filter_values(
            trend_bias, allowed={"Bullish", "Neutral", "Bearish"}, label="trend_bias"
        ),
        risk_levels=_parse_filter_values(
            risk_levels, allowed={"Low", "Moderate", "Elevated", "High"},
            label="risk_levels",
        ),
        sector=sector,
        min_market_cap=min_market_cap,
        max_market_cap=max_market_cap,
        rsi_min=rsi_min,
        rsi_max=rsi_max,
        trend_position=trend_position,
        q=q,
        sort=sort,
        direction=direction,
        page=page,
        page_size=page_size,
    )


@router.get("/fundamentals", response_model=FundamentalsListResponseOut)
def fundamentals_list(
    q: str = Query(default="", max_length=60),
    industry: str | None = Query(default=None, max_length=120),
    quality: str | None = Query(default=None),
    valuation: str | None = Query(default=None),
    technical_signal: str | None = Query(default=None),
    sort: str = Query(default="ticker"),
    direction: str = Query(default="asc"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    allowed_sorts = {"quality_score", "valuation_score", "revenue_growth", "roe", "pe_ratio", "market_cap", "ticker"}
    allowed_directions = {"asc", "desc"}
    allowed_quality = {"Strong", "Fair", "Weak", "Insufficient data"}
    allowed_valuation = {"Attractive vs peers", "Fair vs peers", "Expensive vs peers", "Insufficient data"}
    allowed_signals = {"BUY", "WATCH", "HOLD", "SELL"}
    if sort not in allowed_sorts:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid sort: {sort}")
    if direction not in allowed_directions:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid direction: {direction}")
    if quality and quality not in allowed_quality:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid quality: {quality}")
    if valuation and valuation not in allowed_valuation:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid valuation: {valuation}")
    if technical_signal and technical_signal.upper() not in allowed_signals:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"Invalid technical_signal: {technical_signal}")

    cache_key = (
        "fundamentals-list",
        market_read_version(db),
        q.strip().casefold(),
        industry,
        quality,
        valuation,
        (technical_signal or "").upper(),
        sort,
        direction,
        page,
        page_size,
    )
    cached = market_read_cache.get(cache_key)
    if cached is not None:
        logger.info("Fundamentals list cache hit loaded 0 profiles and 0 metrics rows")
        return cached

    context = load_fundamentals_context(db)
    profiles = context.profiles
    industries = sorted({p.sector for p in profiles if p.sector})
    items = [
        compute_fundamentals(db, profile.ticker, context=context)
        for profile in profiles
    ]
    needle = q.strip().lower()
    if needle:
        items = [i for i in items if needle in i["ticker"].lower() or needle in i["company"].lower()]
    if industry:
        items = [i for i in items if i["industry"].lower() == industry.lower()]
    if quality:
        items = [i for i in items if i["quality_label"] == quality]
    if valuation:
        items = [i for i in items if i["valuation_label"] == valuation]
    if technical_signal:
        signal = technical_signal.upper()
        items = [i for i in items if i["technical_signal"] == signal]

    def sort_value(item: dict):
        if sort == "ticker":
            return item["ticker"]
        if sort == "market_cap":
            return item["market_cap_billions"]
        if sort == "revenue_growth":
            return item["key_metrics"].get("revenue_growth_ttm_yoy")
        if sort == "roe":
            return item["key_metrics"].get("roe_ttm")
        if sort == "pe_ratio":
            return item["key_metrics"].get("pe_ttm")
        return item.get(f"{sort}")

    def sort_key(item: dict):
        value = sort_value(item)
        if value is None:
            return (1, 0)
        return (0, value if isinstance(value, (int, float, str)) else str(value))

    non_null = [item for item in items if sort_key(item)[0] == 0]
    null_items = [item for item in items if sort_key(item)[0] == 1]
    non_null.sort(
        key=lambda item: sort_key(item)[1],
        reverse=(direction == "desc"),
    )
    items = non_null + null_items
    for item in items:
        item.pop("row", None)
    total = len(items)
    paged = items[(page - 1) * page_size: page * page_size]
    fetched = [i["fetched_at"] for i in items if i["fetched_at"] is not None]
    coverage = sum(i["source"] is not None for i in items)
    result = {
        "total": total,
        "page": page,
        "page_size": page_size,
        "industries": industries,
        "coverage_counts": {
            "profiles": len(profiles),
            "fundamentals_present": coverage,
            "missing": len(profiles) - coverage,
        },
        "latest_fetched_at": max(fetched) if fetched else None,
        "items": paged,
    }
    market_read_cache.set(cache_key, result)
    return result


@router.get("/fundamentals/{ticker}", response_model=FundamentalsDetailOut)
def fundamentals_detail(
    ticker: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    norm = ticker.strip().upper()
    cache_key = ("fundamentals-detail", market_read_version(db), norm)
    cached = market_read_cache.get(cache_key)
    if cached is not None:
        logger.info("Fundamentals detail cache hit loaded 0 context rows")
        return cached
    context = load_fundamentals_context(db)
    if norm not in context.profiles_by_ticker:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ticker not found.")
    summary = compute_fundamentals(db, norm, context=context)
    row = summary.get("row")
    grouped: dict[str, list] = {
        "Growth": [], "Profitability": [], "Cash Generation": [],
        "Balance Sheet": [], "Valuation": [], "Shareholder Returns": [],
        "Per-Share": [], "Context": [], "Red Flags": [],
    }
    if row is not None:
        metric_groups = {
            "Growth": ["revenue_growth_ttm_yoy","revenue_growth_3y","revenue_growth_5y","eps_growth_ttm_yoy","net_income_growth","fcf_growth"],
            "Profitability": ["gross_margin_ttm","operating_margin_ttm","net_margin_ttm","ebitda_margin_ttm","roe_ttm","roa_ttm","roi_ttm"],
            "Cash Generation": ["operating_cash_flow","free_cash_flow","free_cash_flow_per_share","free_cash_flow_margin","cash_conversion","capex_percent_revenue"],
            "Balance Sheet": ["cash","total_debt","net_debt","debt_to_equity","net_debt_to_ebitda","interest_coverage","current_ratio","quick_ratio"],
            "Valuation": ["pe_ttm","forward_pe","peg_ttm","price_to_sales_ttm","ev_sales","price_to_book","ev_ebitda_ttm","earnings_yield","free_cash_flow_yield"],
            "Shareholder Returns": ["dividend_yield","dividend_payout_ratio","dividend_growth","share_count_change"],
            "Per-Share": ["eps_ttm","net_income_per_share","revenue_per_share","book_value_per_share","cash_per_share","enterprise_value","shares_outstanding"],
            "Context": ["beta"],
        }
        for group, fields in metric_groups.items():
            for field in fields:
                value = getattr(row, field, None)
                grouped[group].append({
                    "name": field.replace("_", " ").title(),
                    "value": value,
                    "peer_median": None,
                    "percentile": None,
                    "comparison_basis": "industry" if context.industry_counts.get(summary["industry"], 0) >= 10 else "all stored stocks",
                    "meaning": "Stored metric; compare with peers rather than using an intrinsic valuation estimate.",
                })
        grouped["Red Flags"] = [{
            "name": "Warning",
            "value": None,
            "peer_median": None,
            "percentile": None,
            "comparison_basis": "stored data",
            "meaning": warning,
        } for warning in summary["warnings"]]
    summary.pop("row", None)
    result = {
        "summary": summary,
        "category_breakdown": summary["category_scores"],
        "grouped_metrics": grouped,
        "peer_median": {},
        "warnings": summary["warnings"],
        "disclaimer": "Educational use only. This is not financial advice or a personal recommendation.",
        "combined_interpretation": summary["combined_title"],
    }
    market_read_cache.set(cache_key, result)
    return result


@router.get("/stocks", response_model=list[StockSummaryOut])
def search_stocks(
    q: str = Query(default="", max_length=60),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    needle = q.strip().casefold()
    if not needle:
        return get_market_overview(db).stocks

    profiles = list(
        db.scalars(
            select(StockProfile)
            .where(
                StockProfile.is_active.is_(True),
                or_(
                    func.lower(StockProfile.ticker).contains(needle),
                    func.lower(StockProfile.name).contains(needle),
                    func.lower(StockProfile.sector).contains(needle),
                )
            )
            .order_by(StockProfile.ticker.asc())
        ).all()
    )

    bars_by_ticker = _load_bars_for_tickers(db, (profile.ticker for profile in profiles))
    results: list[StockSummaryOut] = []
    for p in profiles:
        summary = _summary_from_bars(
            p, bars_by_ticker.get(p.ticker, []), "from_database",
        )
        if summary is not None:
            results.append(summary)
    return results


@router.get("/tickers", response_model=list[StockCatalogEntryOut])
def stock_ticker_catalog(
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    cache_key = ("ticker-catalog", market_read_version(db))
    cached = market_read_cache.get(cache_key)
    if cached is not None:
        logger.info("Ticker catalog cache hit loaded 0 profiles and 0 bar rows")
        return cached
    rows = db.execute(
        select(StockProfile.ticker, StockProfile.name, StockProfile.sector)
        .where(StockProfile.is_active.is_(True))
        .order_by(StockProfile.ticker.asc())
    ).all()
    result = [
        {"ticker": ticker, "name": name, "sector": sector}
        for ticker, name, sector in rows
    ]
    logger.info(
        "Ticker catalog loaded 0 bar rows across %d profiles",
        len(result),
    )
    market_read_cache.set(cache_key, result)
    return result


@router.get("/stocks/{ticker}", response_model=StockDetailOut)
def stock_detail(
    ticker: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    detail = get_stock_detail(db, ticker)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticker not found - check the symbol and try again.",
        )
    return detail


@router.get("/stocks/{ticker}/intraday", response_model=IntradayOut)
def stock_intraday(
    ticker: str,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    result = get_intraday(db, ticker)
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Ticker not found - check the symbol and try again.",
        )
    return result


@router.post("/stocks/{ticker}/assistant-ask", response_model=AssistantAskOut)
def ask_assistant(
    ticker: str,
    payload: AssistantAskIn,
    db: Session = Depends(get_db),
    _: User = Depends(get_current_user),
):
    detail = get_stock_detail(db, ticker)
    profile = db.scalar(
        select(StockProfile).where(StockProfile.ticker == ticker.strip().upper())
    )
    if detail is None or profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Ticker '{ticker.upper()}' was not found.",
        )

    answer = generate_assistant_answer(
        risk_warnings=detail.risk_warnings,
        profile=profile,
        price=detail.price,
        change_percent=detail.change_percent,
        signal=detail.signal,
        trend_bias=detail.trend_bias,
        risk_level=detail.risk_level,
        indicators=detail.indicators,
        question=payload.question,
    )
    return AssistantAskOut(
        ticker=detail.ticker,
        question=payload.question,
        answer=answer,
    )


@router.get("/news", response_model=MarketNewsBundleOut)
def market_news(_: User = Depends(get_current_user)):
    return get_market_news_bundle()

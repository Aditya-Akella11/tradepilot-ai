from datetime import date
from dataclasses import dataclass
import logging
from typing import Iterable

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    PriceBarDaily,
    SignalSnapshot,
    StockFundamentals,
    StockProfile,
)

logger = logging.getLogger(__name__)

QUALITY_LABELS = ((70, "Strong"), (45, "Fair"), (0, "Weak"))
VALUATION_LABELS = ((70, "Attractive vs peers"), (45, "Fair vs peers"), (0, "Expensive vs peers"))


def label_for(score: float | None, labels: tuple) -> str | None:
    if score is None:
        return None
    for threshold, label in labels:
        if score >= threshold:
            return label
    return "Insufficient data"


def percentile_rank(value: float, peers: Iterable[float], invert: bool = False) -> float | None:
    values = [v for v in peers if v is not None]
    if not values:
        return None
    below = sum(1 for v in values if v < value)
    equal = sum(1 for v in values if v == value)
    rank = (below + 0.5 * equal) / len(values) * 100.0
    return 100.0 - rank if invert else rank


def _financial_company(industry: str) -> bool:
    text = industry.lower()
    return any(term in text for term in (
        "bank", "financial", "insurance", "insurer", "reit", "real estate investment",
    ))


def _latest_signals(db: Session) -> dict[str, tuple[str, date]]:
    latest_dates = (
        select(
            SignalSnapshot.ticker.label("ticker"),
            func.max(SignalSnapshot.bar_date).label("bar_date"),
        )
        .group_by(SignalSnapshot.ticker)
        .subquery()
    )
    rows = db.execute(
        select(
            SignalSnapshot.ticker,
            SignalSnapshot.signal,
            SignalSnapshot.bar_date,
        ).join(
            latest_dates,
            (SignalSnapshot.ticker == latest_dates.c.ticker)
            & (SignalSnapshot.bar_date == latest_dates.c.bar_date),
        )
    ).all()
    return {
        ticker: (signal, bar_date)
        for ticker, signal, bar_date in rows
    }


@dataclass
class FundamentalsContext:
    profiles: list[StockProfile]
    profiles_by_ticker: dict[str, StockProfile]
    fundamentals_by_ticker: dict[str, StockFundamentals]
    latest_closes: dict[str, tuple[float | None, date | None]]
    latest_signals: dict[str, tuple[str, date]]
    industry_counts: dict[str, int]
    all_peer_values: dict[str, list[float]]
    industry_peer_values: dict[tuple[str, str], list[float]]


def load_fundamentals_context(db: Session) -> FundamentalsContext:
    profiles = list(
        db.scalars(
            select(StockProfile)
            .where(StockProfile.is_active.is_(True))
            .order_by(StockProfile.ticker.asc())
        ).all()
    )
    profiles_by_ticker = {profile.ticker: profile for profile in profiles}
    fundamentals_by_ticker = {
        row.ticker: row
        for row in db.scalars(select(StockFundamentals)).all()
    }
    latest_dates = (
        select(
            PriceBarDaily.ticker.label("ticker"),
            func.max(PriceBarDaily.date).label("date"),
        )
        .group_by(PriceBarDaily.ticker)
        .subquery()
    )
    latest_closes = {
        ticker: (float(close), bar_date)
        for ticker, close, bar_date in db.execute(
            select(PriceBarDaily.ticker, PriceBarDaily.close, PriceBarDaily.date).join(
                latest_dates,
                (PriceBarDaily.ticker == latest_dates.c.ticker)
                & (PriceBarDaily.date == latest_dates.c.date),
            )
        ).all()
    }
    latest_signals = _latest_signals(db)
    industry_counts: dict[str, int] = {}
    for profile in profiles:
        if profile.sector:
            industry_counts[profile.sector] = industry_counts.get(profile.sector, 0) + 1

    all_peer_values: dict[str, list[float]] = {}
    industry_peer_values: dict[tuple[str, str], list[float]] = {}
    metric_fields = [
        column.name
        for column in StockFundamentals.__table__.columns
        if column.name not in {"id", "ticker", "source", "fetched_at"}
    ]
    for ticker, row in fundamentals_by_ticker.items():
        profile = profiles_by_ticker.get(ticker)
        close = latest_closes.get(ticker, (None, None))[0]
        industry = (profile.sector or "").strip().lower() if profile else ""
        for field_name in metric_fields:
            value = (
                _safe_div(row.free_cash_flow_per_share, close)
                if field_name == "free_cash_flow_per_share"
                else getattr(row, field_name, None)
            )
            if value is None:
                continue
            all_peer_values.setdefault(field_name, []).append(value)
            if industry:
                industry_peer_values.setdefault(
                    (industry, field_name), []
                ).append(value)

    logger.info(
        "Fundamentals context loaded %d profiles, %d metrics rows, %d latest closes, and %d latest signals",
        len(profiles),
        len(fundamentals_by_ticker),
        len(latest_closes),
        len(latest_signals),
    )
    return FundamentalsContext(
        profiles=profiles,
        profiles_by_ticker=profiles_by_ticker,
        fundamentals_by_ticker=fundamentals_by_ticker,
        latest_closes=latest_closes,
        latest_signals=latest_signals,
        industry_counts=industry_counts,
        all_peer_values=all_peer_values,
        industry_peer_values=industry_peer_values,
    )


def _comparison_values(
    context: FundamentalsContext,
    industry: str,
    field_name: str,
) -> tuple[list[float], str]:
    industry_values = context.industry_peer_values.get(
        (industry.strip().lower(), field_name), []
    )
    if len(industry_values) >= 10:
        return industry_values, "industry"
    return context.all_peer_values.get(field_name, []), "all stored stocks"


def _safe_div(value: float | None, close: float | None) -> float | None:
    if value is None or close is None or close <= 0:
        return None
    return value / close * 100.0


def compute_fundamentals(
    db: Session,
    ticker: str,
    *,
    context: FundamentalsContext | None = None,
) -> dict:
    context = context or load_fundamentals_context(db)
    profile = context.profiles_by_ticker.get(ticker)
    if profile is None:
        return {}
    row = context.fundamentals_by_ticker.get(ticker)
    close, close_date = context.latest_closes.get(ticker, (None, None))
    technical = context.latest_signals.get(ticker)

    if row is None:
        return {
            "ticker": ticker,
            "company": profile.name,
            "industry": profile.sector,
            "market_cap": profile.market_cap,
            "market_cap_billions": profile.market_cap_billions,
            "latest_close": close,
            "latest_close_date": close_date,
            "technical_signal": technical[0] if technical else None,
            "technical_signal_date": technical[1] if technical else None,
            "quality_score": None,
            "quality_label": "Insufficient data",
            "valuation_score": None,
            "valuation_label": "Insufficient data",
            "category_scores": {},
            "key_metrics": {},
            "fcf_yield": None,
            "data_coverage": {"available": 0, "total": 47, "percent": 0.0},
            "fetched_at": None,
            "combined_title": "Not enough fundamental data",
            "warnings": ["Fundamentals have not been loaded yet."],
            "source": None,
        }

    fcf_yield = _safe_div(row.free_cash_flow_per_share, close)
    if fcf_yield is not None:
        row.free_cash_flow_yield = fcf_yield
    cash_conversion = row.cash_conversion

    def metric_percentile(field_name: str, value: float | None, invert: bool = False):
        if value is None:
            return None, None
        peers, basis = _comparison_values(
            context, profile.sector or "Unknown", field_name
        )
        return percentile_rank(value, peers, invert=invert), basis

    category_scores: dict[str, float | None] = {}
    quality_components: list[tuple[str, list[tuple[float, float]]]] = []

    growth_scores = []
    if row.revenue_growth_ttm_yoy is not None:
        score, _ = metric_percentile("revenue_growth_ttm_yoy", row.revenue_growth_ttm_yoy)
        if score is not None:
            growth_scores.append((score, 0.60))
    if row.eps_growth_ttm_yoy is not None and row.eps_ttm is not None and row.eps_ttm > 0:
        score, _ = metric_percentile("eps_growth_ttm_yoy", row.eps_growth_ttm_yoy)
        if score is not None:
            growth_scores.append((score, 0.40))
    growth = (
        sum(score * weight for score, weight in growth_scores)
        / sum(weight for _score, weight in growth_scores)
        if growth_scores else None
    )
    category_scores["Growth"] = round(growth, 1) if growth is not None else None

    profitability_scores = []
    for field_name, weight in (
        ("operating_margin_ttm", 0.30),
        ("net_margin_ttm", 0.25),
        ("roe_ttm", 0.25),
        ("roa_ttm", 0.20),
    ):
        value = getattr(row, field_name)
        if value is not None:
            if field_name == "roe_ttm" and value == 0:
                continue
            score, _ = metric_percentile(field_name, value)
            if score is not None:
                profitability_scores.append((score, weight))
    profitability = (
        sum(score * weight for score, weight in profitability_scores)
        / sum(weight for _score, weight in profitability_scores)
        if profitability_scores else None
    )
    category_scores["Profitability"] = round(profitability, 1) if profitability is not None else None

    cash_scores = []
    if fcf_yield is not None:
        score, _ = metric_percentile("free_cash_flow_per_share", fcf_yield)
        if score is not None:
            cash_scores.append((score, 0.70))
    if cash_conversion is not None:
        score, _ = metric_percentile("cash_conversion", cash_conversion)
        if score is not None:
            cash_scores.append((score, 0.30))
    if row.free_cash_flow_margin is not None:
        score, _ = metric_percentile(
            "free_cash_flow_margin", row.free_cash_flow_margin
        )
        if score is not None:
            cash_scores.append((score, 0.30))
    cash = (
        sum(score * weight for score, weight in cash_scores)
        / sum(weight for _score, weight in cash_scores)
        if cash_scores else None
    )
    category_scores["Cash Generation"] = round(cash, 1) if cash is not None else None

    health_scores = []
    if not _financial_company(profile.sector or ""):
        if row.debt_to_equity is not None and row.debt_to_equity >= 0:
            score, _ = metric_percentile("debt_to_equity", row.debt_to_equity, invert=True)
            if score is not None:
                health_scores.append((score, 0.60))
        if row.current_ratio is not None:
            capped = min(row.current_ratio, 3.0)
            score, _ = metric_percentile("current_ratio", capped)
            if score is not None:
                health_scores.append((score, 0.40))
    health = (
        sum(score * weight for score, weight in health_scores)
        / sum(weight for _score, weight in health_scores)
        if health_scores else None
    )
    category_scores["Financial Health"] = round(health, 1) if health is not None else None

    quality_weights = (
        ("Growth", 0.25),
        ("Profitability", 0.35),
        ("Cash Generation", 0.20),
        ("Financial Health", 0.20),
    )
    available_quality = [(category_scores[n], w) for n, w in quality_weights if category_scores.get(n) is not None]
    quality_score = (
        round(sum(score * w for score, w in available_quality) / sum(w for _score, w in available_quality), 1)
        if len(available_quality) >= 4 or len(available_quality) >= 1
        else None
    )
    category_count = sum(category_scores.get(n) is not None for n, _w in quality_weights)
    # Score quality when at least three of four categories are available;
    # missing categories are excluded and weights renormalized.
    insufficient_quality = category_count < 3
    quality_score_out = None if insufficient_quality else quality_score
    quality_label = "Insufficient data" if insufficient_quality else label_for(quality_score_out, QUALITY_LABELS)

    valuation_scores = []
    valuation_specs = (
        ("pe_ttm", "pe_ttm", 0.25),
        ("ev_ebitda_ttm", "ev_ebitda_ttm", 0.20),
        ("price_to_sales_ttm", "price_to_sales_ttm", 0.20),
        ("price_to_book", "price_to_book", 0.15),
        ("peg_ttm", "peg_ttm", 0.10),
        ("free_cash_flow_per_share", "fcf_yield", 0.10),
    )
    for field_name, pct_name, weight in valuation_specs:
        value = fcf_yield if pct_name == "fcf_yield" else getattr(row, field_name)
        if value is None:
            continue
        if field_name in {"pe_ttm", "price_to_book", "ev_ebitda_ttm"} and value <= 0:
            continue
        if field_name == "peg_ttm" and not (row.peg_ttm is not None and row.pe_ttm is not None
                                           and row.eps_ttm is not None
                                           and row.pe_ttm > 0 and row.peg_ttm > 0 and row.eps_ttm > 0):
            continue
        score, _ = metric_percentile(
            "free_cash_flow_per_share" if pct_name == "fcf_yield" else field_name,
            value,
            invert=pct_name != "fcf_yield",
        )
        if pct_name == "fcf_yield":
            score, _ = metric_percentile("free_cash_flow_per_share", value)
        if score is not None:
            valuation_scores.append((score, weight))
    valuation = (
        sum(score * weight for score, weight in valuation_scores)
        / sum(weight for _score, weight in valuation_scores)
        if valuation_scores else None
    )
    valuation_insufficient = len(valuation_scores) < 2
    valuation_score_out = None if valuation_insufficient else round(valuation, 1)
    valuation_label = "Insufficient data" if valuation_insufficient else label_for(valuation_score_out, VALUATION_LABELS)

    available_fields = [
        getattr(row, name) for name in [
            "revenue_growth_ttm_yoy","eps_growth_ttm_yoy","gross_margin_ttm","operating_margin_ttm",
            "net_margin_ttm","ebitda_margin_ttm","roe_ttm","roa_ttm","free_cash_flow","free_cash_flow_per_share",
            "free_cash_flow_margin","cash_conversion","debt_to_equity","current_ratio","quick_ratio","pe_ttm",
            "forward_pe","peg_ttm","price_to_sales_ttm","ev_sales","price_to_book","ev_ebitda_ttm",
            "dividend_yield","eps_ttm","book_value_per_share","enterprise_value","shares_outstanding","beta",
        ] if getattr(row, name) is not None
    ]
    data_coverage = {
        "available": len(available_fields),
        "total": 27,
        "percent": round(len(available_fields) / 27 * 100.0, 1),
    }

    warnings = []
    if row.eps_ttm is not None and row.eps_ttm < 0:
        warnings.append(f"EPS TTM is negative ({row.eps_ttm:.2f}).")
    if row.free_cash_flow is not None and row.free_cash_flow < 0:
        warnings.append(f"Free cash flow is negative ({row.free_cash_flow:.2f}).")
    if row.debt_to_equity is not None and row.debt_to_equity < 0:
        warnings.append("Negative debt-to-equity is not meaningful and was excluded.")
    if row.roe_ttm is not None and profile.sector and "bank" in profile.sector.lower():
        pass
    if row.revenue_growth_ttm_yoy is not None and row.revenue_growth_ttm_yoy < 0:
        warnings.append(f"Revenue growth is declining ({row.revenue_growth_ttm_yoy:.2f}%).")
    if row.operating_margin_ttm is not None and row.operating_margin_ttm < 0:
        warnings.append(f"Operating margin is negative ({row.operating_margin_ttm:.2f}%).")
    if row.net_debt_to_ebitda is not None and row.net_debt_to_ebitda > 4:
        warnings.append(f"Net debt/EBITDA is high ({row.net_debt_to_ebitda:.2f}x).")
    if row.interest_coverage is not None and row.interest_coverage < 2:
        warnings.append(f"Interest coverage is weak ({row.interest_coverage:.2f}x).")
    if row.current_ratio is not None and row.current_ratio < 1:
        warnings.append(f"Current ratio is below 1.0 ({row.current_ratio:.2f}).")
    if row.dividend_payout_ratio is not None and row.free_cash_flow is not None:
        payout_coverage = (row.dividend_payout_ratio / 100.0) * abs(row.free_cash_flow)
        if payout_coverage > abs(row.free_cash_flow):
            warnings.append("Dividend payout exceeds available free cash flow.")
    if row.share_count_change is not None and row.share_count_change < -2:
        warnings.append(f"Share count change indicates material dilution ({row.share_count_change:.2f}%).")

    technical_signal = technical[0] if technical else None
    if not technical_signal:
        combined_title = "Missing fundamentals" if row is None else "Mixed picture"
    elif quality_score_out is None or valuation_score_out is None:
        combined_title = "Quality data incomplete"
    elif quality_label == "Strong" and valuation_label.startswith("Attractive") and technical_signal == "BUY":
        combined_title = "Quality and trend are aligned"
    elif quality_label == "Strong" and technical_signal == "SELL":
        combined_title = "Strong business, weak price trend"
    elif quality_label == "Strong" and valuation_label.startswith("Expensive"):
        combined_title = "Strong business, demanding price"
    elif quality_label == "Weak" and technical_signal == "BUY":
        combined_title = "Price momentum is ahead of the fundamentals"
    elif quality_label == "Weak" and technical_signal == "SELL":
        combined_title = "Weak business and weak price trend"
    else:
        combined_title = "Mixed picture"

    return {
        "ticker": ticker,
        "company": profile.name,
        "industry": profile.sector,
        "market_cap": profile.market_cap,
        "market_cap_billions": profile.market_cap_billions,
        "latest_close": close,
        "latest_close_date": close_date,
        "technical_signal": technical_signal,
        "technical_signal_date": technical[1] if technical else None,
        "quality_score": quality_score_out,
        "quality_label": quality_label,
        "valuation_score": valuation_score_out,
        "valuation_label": valuation_label,
        "category_scores": category_scores,
        "key_metrics": {
            "revenue_growth_ttm_yoy": row.revenue_growth_ttm_yoy,
            "roe_ttm": row.roe_ttm,
            "debt_to_equity": row.debt_to_equity,
            "pe_ttm": row.pe_ttm,
            "free_cash_flow_yield": fcf_yield,
        },
        "fcf_yield": fcf_yield,
        "data_coverage": data_coverage,
        "fetched_at": row.fetched_at,
        "combined_title": combined_title,
        "warnings": warnings,
        "source": row.source,
        "row": row,
    }

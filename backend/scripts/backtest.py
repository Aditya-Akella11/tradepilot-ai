"""Walk-forward backtest of the TradePilot signal model (Item 9).

Runs ONLY on daily bars already stored in the database - it makes zero
API calls. For each ticker it walks forward over the stored history:
at each sampled date T (once at least 200 bars exist before T) it
computes the indicators and factor score using ONLY bars up to and
including T (no lookahead), records the rating, and then measures the
ticker's ACTUAL forward return at +21 / +63 / +126 / +252 trading days
(~1 / 3 / 6 / 12 months) from the stored bars. SPY's forward returns
over the same dates are the benchmark.

The PRIMARY horizons for judging this system are +63 and +126 trading
days (3 and 6 months) - they match the stated rating horizon
("medium-to-long-term view, 3-6 months, up to 12 months"). +21 is shown
for information only; +252 shows the long tail.

Usage:
    python -m scripts.backtest [--tickers AAPL,MSFT] [--step-days 5]
                               [--csv backtest_report.csv]

Backtested indicator performance on stored history does not guarantee
future results, excludes fees and taxes, and exists to evaluate the
model - it is not a promise to users.
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import defaultdict
from datetime import date

sys.path.insert(0, ".")  # allow `python scripts/backtest.py` too

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models import PriceBarDaily
from app.services.indicators import compute_indicators_from_bars, derive_signal_breakdown

HORIZONS = (21, 63, 126, 252)
MIN_HISTORY = 200  # bars required before the first sampled rating


def forward_return(closes: list[float], index: int, horizon: int) -> float | None:
    """Percent return from closes[index] to closes[index + horizon]."""
    if index + horizon >= len(closes) or not closes[index]:
        return None
    return (closes[index + horizon] - closes[index]) / closes[index] * 100


def rating_at(bars: list[PriceBarDaily]) -> tuple[str, str, int]:
    """Rating for a bar slice, using ONLY the bars given (no lookahead)."""
    indicators = compute_indicators_from_bars(bars)
    breakdown = derive_signal_breakdown(
        float(bars[-1].close), indicators, bars, with_shock_hold=False
    )
    return breakdown.signal, breakdown.trend_bias, breakdown.total_score


def load_bars(db: Session, ticker: str) -> list[PriceBarDaily]:
    return list(db.scalars(
        select(PriceBarDaily)
        .where(PriceBarDaily.ticker == ticker)
        .order_by(PriceBarDaily.date.asc())
    ).all())


def walk_forward(bars: list[PriceBarDaily], step_days: int) -> list[dict]:
    """Sample ratings over one ticker's history and their forward returns."""
    closes = [float(b.close) for b in bars]
    samples: list[dict] = []
    for i in range(MIN_HISTORY - 1, len(bars), step_days):
        signal, bias, _score = rating_at(bars[: i + 1])
        samples.append({
            "date": bars[i].date,
            "index": i,
            "signal": signal,
            "trend_bias": bias,
            "forwards": {h: forward_return(closes, i, h) for h in HORIZONS},
        })
    return samples


def spy_forwards(spy_bars: list[PriceBarDaily], on_date: date) -> dict[int, float | None]:
    """SPY forward returns starting from the SPY bar on/just before on_date."""
    closes = [float(b.close) for b in spy_bars]
    idx = None
    for i, b in enumerate(spy_bars):
        if b.date <= on_date:
            idx = i
        else:
            break
    if idx is None:
        return {h: None for h in HORIZONS}
    return {h: forward_return(closes, idx, h) for h in HORIZONS}


def is_correct(sample: dict, horizon: int) -> bool | None:
    """Was the rating 'right' at this horizon? None if no forward data.

    BUY and bullish WATCH: correct when the forward return is positive.
    SELL and bearish WATCH: correct when it is negative. HOLD is judged
    on the positive share too (reported for information).
    """
    ret = sample["forwards"].get(horizon)
    if ret is None:
        return None
    bearish = sample["signal"] == "SELL" or (
        sample["signal"] == "WATCH" and sample["trend_bias"] == "Bearish"
    )
    return ret < 0 if bearish else ret > 0


def aggregate(samples: list[dict]) -> dict[str, dict]:
    """Per-rating stats: count + per-horizon avg return and win rate."""
    by_signal: dict[str, list[dict]] = defaultdict(list)
    for s in samples:
        by_signal[s["signal"]].append(s)
    out: dict[str, dict] = {}
    for signal, group in by_signal.items():
        stats: dict = {"count": len(group), "horizons": {}}
        for h in HORIZONS:
            rets = [s["forwards"][h] for s in group if s["forwards"].get(h) is not None]
            wins = [is_correct(s, h) for s in group]
            wins = [w for w in wins if w is not None]
            stats["horizons"][h] = {
                "n": len(rets),
                "avg_return": (sum(rets) / len(rets)) if rets else None,
                "win_rate": (sum(1 for w in wins if w) / len(wins) * 100) if wins else None,
            }
        out[signal] = stats
    return out


def stability_stats(samples_by_ticker: dict[str, list[dict]], step_days: int) -> dict:
    """Rating stability: changes per ticker-year + flip-flop rate.

    A flip-flop is a rating change that is followed by ANOTHER change at
    the very next sampled point (~step_days trading days later). Items
    7/8 (buffers, two-close confirmation, shock hold) exist to keep this
    rate low.
    """
    total_changes = 0
    flip_flops = 0
    total_samples = 0
    for samples in samples_by_ticker.values():
        total_samples += len(samples)
        changed_at: list[int] = []
        for k in range(1, len(samples)):
            if samples[k]["signal"] != samples[k - 1]["signal"]:
                changed_at.append(k)
        total_changes += len(changed_at)
        flip_flops += sum(1 for k in changed_at if k + 1 < len(samples))
    ticker_years = (total_samples * step_days) / 252 if total_samples else 0.0
    return {
        "total_changes": total_changes,
        "flip_flops": flip_flops,
        "changes_per_ticker_year": (total_changes / ticker_years) if ticker_years else 0.0,
        "flip_flop_rate": (flip_flops / total_changes * 100) if total_changes else 0.0,
    }


def _fmt(value: float | None, suffix: str = "%") -> str:
    return f"{value:+.2f}{suffix}" if value is not None else "  n/a "


def main() -> None:
    parser = argparse.ArgumentParser(description="Walk-forward backtest of the signal model (DB bars only).")
    parser.add_argument("--tickers", default=None, help="Comma-separated tickers (default: all stored tickers except SPY)")
    parser.add_argument("--step-days", type=int, default=5, help="Trading days between sampled ratings (default 5)")
    parser.add_argument("--csv", default=None, help="Also write the per-rating report to this CSV path")
    args = parser.parse_args()

    db = SessionLocal()
    try:
        if args.tickers:
            tickers = [t.strip().upper() for t in args.tickers.split(",") if t.strip()]
        else:
            tickers = [t for t in db.scalars(select(PriceBarDaily.ticker).distinct()).all() if t != "SPY"]
        spy_bars = load_bars(db, "SPY")
        has_spy = len(spy_bars) >= MIN_HISTORY

        all_samples: list[dict] = []
        samples_by_ticker: dict[str, list[dict]] = {}
        spy_by_horizon: dict[int, list[float]] = defaultdict(list)
        for ticker in sorted(tickers):
            bars = load_bars(db, ticker)
            if len(bars) <= MIN_HISTORY:
                print(f"skip {ticker}: only {len(bars)} stored bars (need > {MIN_HISTORY})")
                continue
            samples = walk_forward(bars, args.step_days)
            samples_by_ticker[ticker] = samples
            for s in samples:
                if has_spy:
                    for h, r in spy_forwards(spy_bars, s["date"]).items():
                        if r is not None:
                            spy_by_horizon[h].append(r)
            all_samples.extend(samples)
            print(f"{ticker}: {len(samples)} sampled ratings from {len(bars)} stored bars")

        if not all_samples:
            print("\nNo samples - store more history first (seed/backfill), then re-run.")
            return

        stats = aggregate(all_samples)
        print("\n=== Forward returns by rating (walk-forward, no lookahead) ===")
        print(f"{'Rating':<8} {'Count':>6} | " + " | ".join(
            f"+{h}d avg / win%" for h in HORIZONS))
        for signal in ("BUY", "WATCH", "HOLD", "SELL"):
            if signal not in stats:
                continue
            row = stats[signal]
            cells = []
            for h in HORIZONS:
                hs = row["horizons"][h]
                win = f"{hs['win_rate']:.0f}%" if hs["win_rate"] is not None else "n/a"
                cells.append(f"{_fmt(hs['avg_return'])} / {win}")
            print(f"{signal:<8} {row['count']:>6} | " + " | ".join(cells))
        if has_spy:
            bench = " | ".join(
                _fmt(sum(spy_by_horizon[h]) / len(spy_by_horizon[h])) if spy_by_horizon[h] else "n/a"
                for h in HORIZONS
            )
            print(f"{'SPY avg':<8} {'':>6} | {bench}")
        else:
            print("\nSPY benchmark unavailable: no SPY bars stored in the database.")

        stab = stability_stats(samples_by_ticker, args.step_days)
        print("\n=== Rating stability ===")
        print(f"Rating changes per ticker-year: {stab['changes_per_ticker_year']:.1f}")
        print(f"Flip-flops (changed again at the next sample): {stab['flip_flops']} of "
              f"{stab['total_changes']} changes ({stab['flip_flop_rate']:.1f}%)")

        print(
            "\nHow to read this: the PRIMARY horizons for judging this system are "
            "+63 and +126 trading days (3 and 6 months) - they match the stated "
            "rating horizon. +21 is information only; +252 shows the long tail. "
            "Backtested indicator performance on stored history does not guarantee "
            "future results and excludes fees and taxes."
        )

        if args.csv:
            with open(args.csv, "w", newline="") as fh:
                writer = csv.writer(fh)
                writer.writerow(["rating", "count"] + [
                    f"+{h}d_avg_return_pct" for h in HORIZONS
                ] + [f"+{h}d_win_rate_pct" for h in HORIZONS] + [
                    f"+{h}d_spy_avg_return_pct" for h in HORIZONS
                ])
                for signal in ("BUY", "WATCH", "HOLD", "SELL"):
                    if signal not in stats:
                        continue
                    row = stats[signal]
                    writer.writerow(
                        [signal, row["count"]]
                        + [row["horizons"][h]["avg_return"] for h in HORIZONS]
                        + [row["horizons"][h]["win_rate"] for h in HORIZONS]
                        + [
                            (sum(spy_by_horizon[h]) / len(spy_by_horizon[h])) if spy_by_horizon[h] else None
                            for h in HORIZONS
                        ]
                    )
            print(f"\nCSV written to {args.csv}")
    finally:
        db.close()


if __name__ == "__main__":
    main()

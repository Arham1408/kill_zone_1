# historical.py — Backfill kill zones + suppression over a historical window

import pandas as pd
from datetime import datetime, timedelta, time
import pytz
import yfinance as yf
import sys
import os

# Allow imports from this directory regardless of where app.py is launched from
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from config import (
    MARKETS, TIMEZONE,
    ATR_PERIOD, ATR_LOOKBACK_DAYS,
    get_thresholds, get_zone_color,
)

# Zone colors are now centralised in config.ZONE_COLORS / get_zone_color()
# Kept here for backward-compatibility imports
from config import ZONE_COLORS


# ─────────────────────────────────────────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────────────────────────────────────────

def get_market_for_symbol(symbol: str) -> str:
    """Detect which market a symbol belongs to. Defaults to US for unknowns."""
    for key, cfg in MARKETS.items():
        if symbol in cfg["symbols"] or symbol.upper() in cfg["symbols"]:
            return key
    return "US"


def fetch_ohlcv(symbol: str, days: int = 30, interval: str = "1h") -> pd.DataFrame:
    """Fetch historical OHLCV via yfinance, index in ET."""
    ticker = yf.Ticker(symbol)
    df = ticker.history(period=f"{days}d", interval=interval, prepost=True)
    if df.empty:
        return df
    df.index = pd.to_datetime(df.index)
    if df.index.tz is None:
        df.index = df.index.tz_localize("UTC")
    df.index = df.index.tz_convert(TIMEZONE)
    df.columns = [c.lower() for c in df.columns]
    df = df[["open", "high", "low", "close", "volume"]].dropna()
    return df


def calculate_atr_series(df: pd.DataFrame) -> pd.Series:
    """Rolling ATR across the full OHLCV dataframe."""
    high, low, close = df["high"], df["low"], df["close"]
    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low  - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.rolling(window=ATR_PERIOD, min_periods=ATR_PERIOD).mean()


def get_kill_zone_windows(df: pd.DataFrame, kill_zones: list) -> list[dict]:
    """
    Expand each kill zone time definition into actual datetime windows
    for every calendar day covered by the dataframe.
    """
    tz = pytz.timezone(TIMEZONE)
    if df.empty:
        return []

    start_date   = df.index.min().date()
    end_date     = df.index.max().date()
    current_date = start_date
    windows      = []

    while current_date <= end_date:
        for name, sh, sm, eh, em in kill_zones:
            start_dt = tz.localize(datetime.combine(current_date, time(sh, sm)))

            if (sh * 60 + sm) < (eh * 60 + em):
                # Same-day window
                end_dt = tz.localize(datetime.combine(current_date, time(eh, em)))
            else:
                # Overnight window (e.g. Asian 20:00 → 00:00)
                next_day = current_date + timedelta(days=1)
                end_dt   = tz.localize(datetime.combine(next_day, time(eh, em)))

            if end_dt >= df.index.min() and start_dt <= df.index.max():
                windows.append({
                    "name":     name,
                    "start_dt": start_dt,
                    "end_dt":   end_dt,
                    "color":    get_zone_color(name),
                })

        current_date += timedelta(days=1)

    return windows


def get_suppression_context(symbol: str) -> dict:
    """
    Fetch current suppression context (institutional ownership, short interest,
    earnings dates) via yfinance.

    Note: inst. ownership and short interest are current snapshots — they are
    used as a proxy for the historical period. Earnings dates are point-in-time.
    """
    try:
        ticker = yf.Ticker(symbol)
        info   = ticker.info or {}
    except Exception:
        info = {}

    inst_pct    = info.get("heldPercentInstitutions")
    short_float = info.get("shortPercentOfFloat")

    earnings_dates = []
    try:
        cal = ticker.calendar
        if cal and "Earnings Date" in cal:
            raw = cal["Earnings Date"]
            if isinstance(raw, (list, pd.DatetimeIndex)):
                earnings_dates = [pd.Timestamp(d).date() for d in raw if pd.notna(d)]
            else:
                earnings_dates = [pd.Timestamp(raw).date()]
    except Exception:
        pass

    return {
        "inst_pct":       inst_pct,
        "short_float":    short_float,
        "earnings_dates": earnings_dates,
    }


# ─────────────────────────────────────────────────────────────────────────────
# Signal assessment
# ─────────────────────────────────────────────────────────────────────────────

def assess_window(window: dict, df: pd.DataFrame, atr_series: pd.Series,
                  supp_ctx: dict, market_key: str = "US") -> dict | None:
    """
    For a single kill zone window, run all suppression checks and return a
    verdict. Returns None if the market was closed during this window.
    """
    start_dt = window["start_dt"]
    end_dt   = window["end_dt"]

    # Candles that fall inside the window
    mask           = (df.index >= start_dt) & (df.index < end_dt)
    window_candles = df[mask]

    if window_candles.empty:
        return None   # Weekend / holiday / market closed

    suppressed_by = []
    reasons       = []

    t = get_thresholds(market_key)
    atr_mult    = t["atr_suppress_multiplier"]
    earn_days   = t["earnings_suppress_days"]
    inst_min    = t["inst_ownership_min"]
    si_max      = t["short_interest_max"]

    # ── 1. ATR / volatility gate ──────────────────────────────────────────────
    pre_atr = atr_series[atr_series.index < start_dt].dropna()
    if not pre_atr.empty:
        current_atr = float(pre_atr.iloc[-1])
        lookback_n  = min(ATR_LOOKBACK_DAYS, len(pre_atr))
        avg_atr     = float(pre_atr.iloc[-lookback_n:].mean())
        ratio       = current_atr / avg_atr if avg_atr > 0 else 1.0

        if ratio < atr_mult:
            suppressed_by.append("volatility")
            reasons.append(f"ATR only {ratio:.0%} of {ATR_LOOKBACK_DAYS}-candle avg (threshold: {atr_mult:.0%})")
        atr_info = {"current": round(current_atr, 4), "ratio": round(ratio, 3)}
    else:
        atr_info = {"current": None, "ratio": None}

    # ── 2. Earnings proximity ─────────────────────────────────────────────────
    window_date = start_dt.date()
    for edate in supp_ctx["earnings_dates"]:
        days_away = abs((edate - window_date).days)
        if days_away <= earn_days:
            suppressed_by.append("earnings")
            reasons.append(f"Earnings {days_away}d away ({edate}) — window: {earn_days}d")
            break

    # ── 3. Institutional ownership ────────────────────────────────────────────
    inst_pct = supp_ctx.get("inst_pct")
    if inst_pct is not None and inst_pct < inst_min:
        suppressed_by.append("institutional")
        reasons.append(f"Inst. ownership {inst_pct:.1%} < threshold {inst_min:.0%}")

    # ── 4. Short interest ─────────────────────────────────────────────────────
    short_float = supp_ctx.get("short_float")
    if short_float is not None and short_float > si_max:
        suppressed_by.append("short_interest")
        reasons.append(f"Short float {short_float:.1%} > threshold {si_max:.0%}")

    # ── Price action inside the window ────────────────────────────────────────
    open_p  = float(window_candles["open"].iloc[0])
    close_p = float(window_candles["close"].iloc[-1])
    move_pct = (close_p - open_p) / open_p * 100 if open_p else 0

    return {
        "zone":          window["name"],
        "start_dt":      start_dt,
        "end_dt":        end_dt,
        "color":         window["color"],
        "suppress":      len(suppressed_by) > 0,
        "suppressed_by": suppressed_by,
        "reasons":       reasons,
        "atr":           atr_info,
        "open":          round(open_p, 4),
        "close":         round(close_p, 4),
        "high":          round(float(window_candles["high"].max()), 4),
        "low":           round(float(window_candles["low"].min()), 4),
        "move_pct":      round(move_pct, 2),
    }


# ─────────────────────────────────────────────────────────────────────────────
# Public API
# ─────────────────────────────────────────────────────────────────────────────

def run_historical_analysis(symbol: str, market_key: str | None = None,
                            days: int = 30, interval: str = "1h") -> tuple:
    """
    Full historical kill zone analysis for a symbol.

    Returns:
        (df, windows, signals, supp_ctx, market_key)
        - df         : OHLCV DataFrame
        - windows    : all kill zone time bands (for chart shading)
        - signals    : assessed windows with verdicts
        - supp_ctx   : raw suppression context (inst%, short%, earnings)
        - market_key : "US" or "ASIAN"
    """
    if market_key is None:
        market_key = get_market_for_symbol(symbol)

    kill_zones = MARKETS.get(market_key, {}).get("kill_zones", [])

    df         = fetch_ohlcv(symbol, days=days, interval=interval)
    atr_series = calculate_atr_series(df) if not df.empty else pd.Series(dtype=float)
    supp_ctx   = get_suppression_context(symbol)
    windows    = get_kill_zone_windows(df, kill_zones)

    signals = []
    for w in windows:
        result = assess_window(w, df, atr_series, supp_ctx, market_key=market_key)
        if result is not None:
            signals.append(result)

    # Compute rolling ATR average for chart display
    atr_avg = atr_series.rolling(window=ATR_LOOKBACK_DAYS, min_periods=1).mean()

    return df, windows, signals, supp_ctx, market_key, atr_series, atr_avg

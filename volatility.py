# volatility.py — ATR-based volatility calculation from OHLCV

import pandas as pd
from config import ATR_PERIOD, ATR_SUPPRESS_MULTIPLIER, ATR_LOOKBACK_DAYS


def calculate_atr(df: pd.DataFrame, period: int = ATR_PERIOD) -> pd.Series:
    """
    Compute Average True Range (ATR) for the given OHLCV DataFrame.
    True Range = max(H-L, |H-Cprev|, |L-Cprev|)
    ATR = rolling mean of True Range over `period` candles.
    """
    high  = df["high"]
    low   = df["low"]
    close = df["close"]

    prev_close = close.shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low  - prev_close).abs(),
    ], axis=1).max(axis=1)

    atr = tr.rolling(window=period, min_periods=period).mean()
    return atr


def volatility_check(df: pd.DataFrame) -> dict:
    """
    Assess whether current volatility is sufficient to trade.

    Returns a dict:
        {
            "current_atr":   float,   # ATR of the latest candle
            "average_atr":  float,   # mean ATR over ATR_LOOKBACK_DAYS candles
            "ratio":         float,   # current / average
            "suppress":      bool,   # True → market too quiet, suppress signal
            "reason":        str,
        }
    """
    if df.empty or len(df) < ATR_PERIOD + 1:
        return {
            "current_atr":  None,
            "average_atr":  None,
            "ratio":         None,
            "suppress":      True,
            "reason":        "Insufficient price data for ATR calculation",
        }

    atr = calculate_atr(df)
    atr_clean = atr.dropna()

    if atr_clean.empty:
        return {
            "current_atr":  None,
            "average_atr":  None,
            "ratio":         None,
            "suppress":      True,
            "reason":        "ATR could not be computed",
        }

    current_atr = float(atr_clean.iloc[-1])

    # Use daily candles for the lookback average if available; else use what we have
    lookback_n   = min(ATR_LOOKBACK_DAYS, len(atr_clean))
    average_atr  = float(atr_clean.iloc[-lookback_n:].mean())

    ratio = current_atr / average_atr if average_atr > 0 else 0.0
    suppress = ratio < ATR_SUPPRESS_MULTIPLIER

    return {
        "current_atr":  round(current_atr, 4),
        "average_atr":  round(average_atr, 4),
        "ratio":         round(ratio, 3),
        "suppress":      suppress,
        "reason": (
            f"ATR {current_atr:.4f} is only {ratio:.1%} of {ATR_LOOKBACK_DAYS}-candle avg — "
            f"market too quiet (threshold: {ATR_SUPPRESS_MULTIPLIER:.0%})"
            if suppress else
            f"ATR {current_atr:.4f} is {ratio:.1%} of avg — volatility OK"
        ),
    }

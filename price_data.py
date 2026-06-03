# price_data.py — OHLCV fetcher: moomoo (live) with yfinance fallback

import pandas as pd
import yfinance as yf
from config import (
    MOOMOO_HOST, MOOMOO_PORT,
    OHLCV_INTERVAL, OHLCV_PERIOD,
)

# ── moomoo import (optional — graceful fallback if OpenD not running) ──────────
try:
    import moomoo as ft
    _MOOMOO_AVAILABLE = True
except ImportError:
    _MOOMOO_AVAILABLE = False


def _moomoo_ticker(symbol: str) -> str:
    """Convert Yahoo-style ticker to moomoo US format (e.g. AAPL → US.AAPL)."""
    return f"US.{symbol}"


def _fetch_moomoo(symbol: str, interval: str = OHLCV_INTERVAL) -> pd.DataFrame | None:
    """
    Fetch recent OHLCV candles from moomoo via OpenD.
    Returns a DataFrame with columns [open, high, low, close, volume]
    or None if OpenD is unreachable.
    """
    if not _MOOMOO_AVAILABLE:
        return None

    # Map yfinance interval strings to moomoo KLType
    interval_map = {
        "1m":  ft.KLType.K_1M,
        "5m":  ft.KLType.K_5M,
        "15m": ft.KLType.K_15M,
        "30m": ft.KLType.K_30M,
        "1h":  ft.KLType.K_60M,
        "1d":  ft.KLType.K_DAY,
    }
    kl_type = interval_map.get(interval, ft.KLType.K_5M)

    try:
        ctx = ft.OpenQuoteContext(host=MOOMOO_HOST, port=MOOMOO_PORT)
        ret, data, _ = ctx.get_cur_kline(
            code=_moomoo_ticker(symbol),
            num=200,
            ktype=kl_type,
            autype=ft.AuType.QFQ,
        )
        ctx.close()

        if ret != ft.RET_OK or data is None or data.empty:
            return None

        df = data[["time_key", "open", "high", "low", "close", "volume"]].copy()
        df.rename(columns={"time_key": "datetime"}, inplace=True)
        df["datetime"] = pd.to_datetime(df["datetime"])
        df.set_index("datetime", inplace=True)
        df = df.astype(float)
        return df

    except Exception:
        # OpenD not running or connection refused — fall through to yfinance
        return None


def _fetch_yfinance(symbol: str, interval: str = OHLCV_INTERVAL,
                    period: str = OHLCV_PERIOD) -> pd.DataFrame:
    """
    Fetch OHLCV via yfinance (free, no gateway required).
    Always works as a fallback.
    """
    ticker = yf.Ticker(symbol)
    df = ticker.history(period=period, interval=interval)
    df.index = pd.to_datetime(df.index)
    df.columns = [c.lower() for c in df.columns]
    df = df[["open", "high", "low", "close", "volume"]]
    df.dropna(inplace=True)
    return df


def get_ohlcv(symbol: str,
              interval: str = OHLCV_INTERVAL,
              period: str = OHLCV_PERIOD) -> tuple[pd.DataFrame, str]:
    """
    Public interface: fetch OHLCV for `symbol`.
    Tries moomoo first; falls back to yfinance.

    Returns:
        (df, source)  where source is "moomoo" or "yfinance"
    """
    df = _fetch_moomoo(symbol, interval)
    if df is not None and not df.empty:
        return df, "moomoo"

    df = _fetch_yfinance(symbol, interval, period)
    return df, "yfinance"


def get_latest_price(symbol: str) -> float | None:
    """Convenience: return the most recent close price."""
    df, _ = get_ohlcv(symbol)
    if df.empty:
        return None
    return float(df["close"].iloc[-1])

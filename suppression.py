# suppression.py — Capital IQ suppression layer
#
# Data source priority:
#   1. S&P Capital IQ Marketplace API  (if CAPIQ_USERNAME + CAPIQ_PASSWORD set in .env)
#   2. yfinance                         (free fallback, used automatically if CapIQ unavailable)
#
# To enable CapIQ: create kill_zone_agent/.env with:
#   CAPIQ_USERNAME=your@email.com
#   CAPIQ_PASSWORD=yourpassword
#
# CapIQ API docs: https://www.support.marketplace.spglobal.com/.../spglobalapidevelopersguide.pdf

import os
import json
import time
import threading
from datetime import datetime, timedelta, date

import requests
import yfinance as yf
import pandas as pd
import pytz
from dotenv import load_dotenv

from config import TIMEZONE, get_thresholds, DEFAULT_THRESHOLDS

load_dotenv()

# ─────────────────────────────────────────────────────────────────────────────
# CAPITAL IQ API CLIENT
# ─────────────────────────────────────────────────────────────────────────────

_CAPIQ_TOKEN_URL    = "https://api-ciq.marketintelligence.spglobal.com/gdsapi/rest/authenticate/api/v1/token"
_CAPIQ_REFRESH_URL  = "https://api-ciq.marketintelligence.spglobal.com/gdsapi/rest/authenticate/api/v1/tokenRefresh"
_CAPIQ_API_URL      = "https://api-ciq.marketintelligence.spglobal.com/gdsapi/rest/v3/clientservice.json"

class _CapIQClient:
    """
    Thread-safe Capital IQ API client with automatic token refresh.
    Token is valid for 3600s; refreshed transparently before expiry.
    """
    def __init__(self):
        self._lock         = threading.Lock()
        self._access_token = None
        self._refresh_token = None
        self._expires_at   = 0          # unix timestamp

    def _is_configured(self) -> bool:
        return bool(os.getenv("CAPIQ_USERNAME") and os.getenv("CAPIQ_PASSWORD"))

    def _authenticate(self):
        """Fetch a fresh token using username + password."""
        resp = requests.post(
            _CAPIQ_TOKEN_URL,
            headers={"Accept": "application/json",
                     "Content-Type": "application/x-www-form-urlencoded"},
            data={"username": os.getenv("CAPIQ_USERNAME"),
                  "password": os.getenv("CAPIQ_PASSWORD")},
            timeout=15,
        )
        resp.raise_for_status()
        data = resp.json()
        self._access_token  = data["access_token"]
        self._refresh_token = data.get("refresh_token")
        self._expires_at    = time.time() + data.get("expires_in_seconds", 3600) - 60

    def _refresh(self):
        """Use the refresh token to get a new access token (avoids re-auth)."""
        try:
            resp = requests.post(
                _CAPIQ_REFRESH_URL,
                headers={"Accept": "application/json",
                         "Content-Type": "application/x-www-form-urlencoded"},
                data={"refresh_token": self._refresh_token},
                timeout=15,
            )
            resp.raise_for_status()
            data = resp.json()
            self._access_token  = data["access_token"]
            self._refresh_token = data.get("refresh_token", self._refresh_token)
            self._expires_at    = time.time() + data.get("expires_in_seconds", 3600) - 60
        except Exception:
            # Refresh failed — fall back to full re-auth
            self._authenticate()

    def _ensure_token(self):
        """Guarantee a valid token exists before making an API call."""
        with self._lock:
            if not self._access_token:
                self._authenticate()
            elif time.time() >= self._expires_at:
                if self._refresh_token:
                    self._refresh()
                else:
                    self._authenticate()

    def query(self, requests_list: list) -> list | None:
        """
        Call the CapIQ clientservice endpoint.

        requests_list: list of dicts, each with keys:
            function   — "GDSP" (single), "GDSHE" (historical), "GDST" (time series)
            identifier — e.g. "AAPL:NASDAQ" or "0700.HK:HKSE"
            mnemonic   — CapIQ data mnemonic (see reference sheet from S&P)
            properties — optional dict of filters (PeriodType, startDate, etc.)

        Returns list of response dicts, or None if CapIQ unavailable.
        """
        if not self._is_configured():
            return None
        try:
            self._ensure_token()
            resp = requests.post(
                _CAPIQ_API_URL,
                headers={"Content-Type": "application/json",
                         "Authorization": f"Bearer {self._access_token}"},
                data=json.dumps({"inputRequests": requests_list}),
                timeout=20,
            )
            resp.raise_for_status()
            return resp.json().get("GDSSDKResponse", [])
        except Exception as e:
            print(f"[CapIQ] API error: {e}")
            return None

    @property
    def available(self) -> bool:
        return self._is_configured()


# Singleton client — shared across all suppression checks
_ciq = _CapIQClient()


def _capiq_identifier(symbol: str) -> str:
    """
    Convert Yahoo-style ticker to CapIQ format: SYMBOL:EXCHANGE
    Examples:
        AAPL        → AAPL:NASDAQ
        0700.HK     → 0700:HKSE
        005930.KS   → 005930:XKRX
        2330.TW     → 2330:XTAI
        D05.SI      → D05:XSES
    """
    exchange_map = {
        ".HK":  "HKSE",   ".T":   "XTKS",   ".SS":  "XSHG",
        ".SZ":  "XSHE",   ".KS":  "XKRX",   ".KQ":  "XKOS",
        ".SI":  "XSES",   ".AX":  "XASX",   ".TW":  "XTAI",
        ".NS":  "XNSE",   ".BO":  "XBOM",   ".KL":  "XKLS",
        ".BK":  "XBKK",   ".JK":  "XIDX",
    }
    for suffix, exchange in exchange_map.items():
        if symbol.upper().endswith(suffix.upper()):
            code = symbol[:-(len(suffix))].upper()
            return f"{code}:{exchange}"

    # US stocks — try to determine exchange; default to NASDAQ
    # CapIQ also accepts just the ticker for well-known US stocks
    return f"{symbol.upper()}:NASDAQ"


# ─────────────────────────────────────────────────────────────────────────────
# 1. EARNINGS DATE CHECK
# ─────────────────────────────────────────────────────────────────────────────

def check_earnings(symbol: str, thresholds: dict = DEFAULT_THRESHOLDS) -> dict:
    """
    Suppress if an earnings release is within EARNINGS_SUPPRESS_DAYS calendar days.
    Uses CapIQ earnings calendar if credentials set, otherwise yfinance.

    CapIQ mnemonic: IQ_NEXT_EPS_DATE (next expected earnings announcement date)
    """
    earn_days = thresholds.get("earnings_suppress_days", DEFAULT_THRESHOLDS["earnings_suppress_days"])
    today = datetime.now(pytz.timezone(TIMEZONE)).date()

    # ── Try Capital IQ first ──────────────────────────────────────────────────
    if _ciq.available:
        results = _ciq.query([{
            "function":   "GDSP",
            "identifier": _capiq_identifier(symbol),
            "mnemonic":   "IQ_NEXT_EPS_DATE",
            "properties": {},
        }])
        if results and results[0].get("rows"):
            try:
                raw_date = results[0]["rows"][0]["row"][0]
                next_earnings = datetime.strptime(raw_date, "%m/%d/%Y").date()
                days_away = (next_earnings - today).days
                suppress  = 0 <= days_away <= earn_days
                return {
                    "suppress":           suppress,
                    "next_earnings_date": str(next_earnings),
                    "source":             "capiq",
                    "reason": (
                        f"[CapIQ] Earnings in {days_away} day(s) ({next_earnings}) — suppressed"
                        if suppress else
                        f"[CapIQ] Next earnings: {next_earnings} ({days_away} days away) — OK"
                    ),
                }
            except Exception:
                pass  # fall through to yfinance

    # ── Fallback: yfinance ────────────────────────────────────────────────────
    suppress           = False
    reason             = "No earnings within suppression window"
    next_earnings_date = None
    try:
        cal = yf.Ticker(symbol).calendar
        if cal is not None and "Earnings Date" in cal:
            raw = cal["Earnings Date"]
            dates = ([pd.Timestamp(d).date() for d in raw if pd.notna(d)]
                     if isinstance(raw, (list, pd.DatetimeIndex))
                     else [pd.Timestamp(raw).date()])
            upcoming = [d for d in dates if d >= today]
            if upcoming:
                next_earnings_date = min(upcoming)
                days_away = (next_earnings_date - today).days
                if days_away <= earn_days:
                    suppress = True
                    reason = f"[yfinance] Earnings in {days_away} day(s) ({next_earnings_date}) — suppressed"
                else:
                    reason = f"[yfinance] Next earnings: {next_earnings_date} ({days_away} days) — OK"
    except Exception as e:
        reason = f"Earnings check failed: {e}"

    return {
        "suppress":           suppress,
        "next_earnings_date": str(next_earnings_date) if next_earnings_date else None,
        "source":             "yfinance",
        "reason":             reason,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 2. MACRO EVENTS CHECK
# ─────────────────────────────────────────────────────────────────────────────

# Manually maintained list — replace with CapIQ live macro calendar when ready.
# Format: (YYYY, M, D, "event name")
# Find upcoming dates at: https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm
KNOWN_MACRO_EVENTS: list[tuple] = [
    # (2026, 7, 30, "FOMC Meeting"),
    # (2026, 7, 10, "CPI Release"),
    # (2026, 8,  1, "NFP / Jobs Report"),
]

def check_macro(suppress_days: int = 1) -> dict:
    """
    Suppress on days with known high-impact macro events.

    CapIQ macro calendar mnemonic: IQ_ECON_EVENT_DATE
    (Available under S&P Global Economics dataset — requires that subscription add-on)
    When you have access, replace KNOWN_MACRO_EVENTS lookup with:

        results = _ciq.query([{
            "function":   "GDST",
            "identifier": "USGDP",          # or relevant macro indicator
            "mnemonic":   "IQ_ECON_EVENT_DATE",
            "properties": {"startDate": str(today), "endDate": str(today + timedelta(suppress_days))}
        }])
    """
    today  = datetime.now(pytz.timezone(TIMEZONE)).date()
    window = [today + timedelta(days=i) for i in range(suppress_days + 1)]

    triggered = []
    for yr, mo, dy, name in KNOWN_MACRO_EVENTS:
        if date(yr, mo, dy) in window:
            triggered.append((date(yr, mo, dy), name))

    suppress = len(triggered) > 0
    return {
        "suppress":         suppress,
        "triggered_events": triggered,
        "source":           "manual",
        "reason": ("; ".join(f"{name} on {d}" for d, name in triggered)
                   if suppress else "No macro events in window"),
    }


# ─────────────────────────────────────────────────────────────────────────────
# 3. INSTITUTIONAL OWNERSHIP CHECK
# ─────────────────────────────────────────────────────────────────────────────

def check_institutional(symbol: str, thresholds: dict = DEFAULT_THRESHOLDS) -> dict:
    """
    Suppress if institutional ownership < INST_OWNERSHIP_MIN (default 50%).
    Uses CapIQ ownership if credentials set, otherwise yfinance.

    CapIQ mnemonic: IQ_INST_SHARE_PCT
    (Percentage of shares outstanding held by institutions — 55,000+ companies)
    """
    # ── Try Capital IQ first ──────────────────────────────────────────────────
    inst_min = thresholds.get("inst_ownership_min", DEFAULT_THRESHOLDS["inst_ownership_min"])

    if _ciq.available:
        results = _ciq.query([{
            "function":   "GDSP",
            "identifier": _capiq_identifier(symbol),
            "mnemonic":   "IQ_INST_SHARE_PCT",
            "properties": {},
        }])
        if results and results[0].get("rows"):
            try:
                raw      = results[0]["rows"][0]["row"][0]
                inst_pct = float(raw) / 100.0
                suppress = inst_pct < inst_min
                return {
                    "suppress":       suppress,
                    "inst_ownership": round(inst_pct, 4),
                    "source":         "capiq",
                    "reason": (
                        f"[CapIQ] Institutional ownership {inst_pct:.1%} < {inst_min:.0%} — suppressed"
                        if suppress else
                        f"[CapIQ] Institutional ownership {inst_pct:.1%} — OK"
                    ),
                }
            except Exception:
                pass

    # ── Fallback: yfinance ────────────────────────────────────────────────────
    suppress = False
    inst_pct = None
    reason   = "Institutional ownership data unavailable"
    try:
        raw = yf.Ticker(symbol).info.get("heldPercentInstitutions")
        if raw is not None:
            inst_pct = float(raw)
            suppress = inst_pct < inst_min
            reason   = (f"[yfinance] Institutional ownership {inst_pct:.1%} < {inst_min:.0%} — suppressed"
                        if suppress else
                        f"[yfinance] Institutional ownership {inst_pct:.1%} — OK")
    except Exception as e:
        reason = f"Institutional check failed: {e}"

    return {
        "suppress":       suppress,
        "inst_ownership": round(inst_pct, 4) if inst_pct is not None else None,
        "source":         "yfinance",
        "reason":         reason,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 4. SHORT INTEREST CHECK
# ─────────────────────────────────────────────────────────────────────────────

def check_short_interest(symbol: str, thresholds: dict = DEFAULT_THRESHOLDS) -> dict:
    """
    Suppress if short float > SHORT_INTEREST_THRESHOLD (default 20%).
    Uses CapIQ / Markit short interest if credentials set, otherwise yfinance.

    CapIQ mnemonic: IQ_SHORT_INTEREST_PCT_FLOAT
    (Short interest as % of float — sourced from Markit/S&P Global via CapIQ)
    """
    # ── Try Capital IQ first ──────────────────────────────────────────────────
    si_max = thresholds.get("short_interest_max", DEFAULT_THRESHOLDS["short_interest_max"])

    if _ciq.available:
        results = _ciq.query([{
            "function":   "GDSP",
            "identifier": _capiq_identifier(symbol),
            "mnemonic":   "IQ_SHORT_INTEREST_PCT_FLOAT",
            "properties": {},
        }])
        if results and results[0].get("rows"):
            try:
                raw         = results[0]["rows"][0]["row"][0]
                short_float = float(raw) / 100.0
                suppress    = short_float > si_max
                return {
                    "suppress":    suppress,
                    "short_float": round(short_float, 4),
                    "source":      "capiq",
                    "reason": (
                        f"[CapIQ] Short float {short_float:.1%} > {si_max:.0%} — squeeze risk, suppressed"
                        if suppress else
                        f"[CapIQ] Short float {short_float:.1%} — OK"
                    ),
                }
            except Exception:
                pass

    # ── Fallback: yfinance ────────────────────────────────────────────────────
    suppress    = False
    short_float = None
    reason      = "Short interest data unavailable"
    try:
        raw = yf.Ticker(symbol).info.get("shortPercentOfFloat")
        if raw is not None:
            short_float = float(raw)
            suppress    = short_float > si_max
            reason      = (f"[yfinance] Short float {short_float:.1%} > {si_max:.0%} — squeeze risk, suppressed"
                           if suppress else
                           f"[yfinance] Short float {short_float:.1%} — OK")
    except Exception as e:
        reason = f"Short interest check failed: {e}"

    return {
        "suppress":    suppress,
        "short_float": round(short_float, 4) if short_float is not None else None,
        "source":      "yfinance",
        "reason":      reason,
    }


# ─────────────────────────────────────────────────────────────────────────────
# 5. COMBINED SUPPRESSION GATE
# ─────────────────────────────────────────────────────────────────────────────

def run_suppression(symbol: str, market_key: str = "US") -> dict:
    """
    Run all four suppression checks using thresholds calibrated for the given market.
    Returns combined result — suppress=True if ANY layer fires.
    """
    from config import get_thresholds
    thresholds = get_thresholds(market_key)

    checks = {
        "earnings":       check_earnings(symbol, thresholds),
        "macro":          check_macro(),
        "institutional":  check_institutional(symbol, thresholds),
        "short_interest": check_short_interest(symbol, thresholds),
    }

    suppressed_by    = [k for k, v in checks.items() if v["suppress"]]
    overall_suppress = len(suppressed_by) > 0

    # Data source summary for transparency
    sources = {k: v.get("source", "unknown") for k, v in checks.items()}

    return {
        "symbol":        symbol,
        "suppress":      overall_suppress,
        "suppressed_by": suppressed_by,
        "checks":        checks,
        "sources":       sources,
        "capiq_active":  _ciq.available,
    }

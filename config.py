# config.py — Kill Zone Agent settings

from pathlib import Path

# ── Timezone ──────────────────────────────────────────────────────────────────
TIMEZONE = "America/New_York"   # Kill zone detection always runs in ET

# ── Per-country market definitions ────────────────────────────────────────────
#
# Each market entry contains:
#   symbols       — default watchlist
#   kill_zones    — (name, start_h, start_m, end_h, end_m) in ET
#   ticker_suffix — auto-appended to user input (empty = user provides full ticker)
#   ticker_hint   — shown in the UI input placeholder
#   thresholds    — suppression gate values calibrated per market structure
#
# Threshold rationale per country is documented inline.
#
MARKETS = {

    "US": {
        "symbols": ["AAPL", "NVDA", "SPY", "QQQ"],
        "kill_zones": [
            ("London Open",  2,  0,  5,  0),   # 2:00 – 5:00 AM ET
            ("NY Open",      7,  0,  9, 30),   # 7:00 – 9:30 AM ET  ← highest priority
            ("NY Close",    14,  0, 15,  0),   # 2:00 – 3:00 PM ET
        ],
        "ticker_suffix": "",
        "ticker_hint":   "AAPL  ·  NVDA  ·  SPY",
        "thresholds": {
            # US large caps: deep institutional participation, active short market
            "inst_ownership_min":      0.50,   # suppress if institutions own < 50%
            "short_interest_max":      0.20,   # suppress if short float > 20%
            "atr_suppress_multiplier": 0.30,   # suppress if ATR < 30% of rolling avg
            "earnings_suppress_days":  3,      # suppress within 3 days of earnings
        },
    },

    # ── JAPAN ──────────────────────────────────────────────────────────────────
    # TSE hours: 9:00 AM–11:30 AM JST, 12:30 PM–3:30 PM JST
    # ET conversions (EDT = UTC−4, JST = UTC+9, diff = +13h):
    #   9:00 AM JST  = 20:00 ET   │  12:30 PM JST = 23:30 ET
    #   3:30 PM JST  = 02:30 ET
    "Japan": {
        "symbols": ["7203.T", "9984.T", "6758.T", "8035.T"],
        "kill_zones": [
            ("Japan Open",    20,  0, 20, 30),  # 9:00–9:30 AM JST  = 8:00–8:30 PM ET
            ("Japan PM Open", 23, 30,  0,  0),  # 12:30–1:00 PM JST = 11:30 PM–midnight ET
            ("Japan Close",    2,  0,  2, 30),  # 3:00–3:30 PM JST  = 2:00–2:30 AM ET
        ],
        "ticker_suffix": ".T",
        "ticker_hint":   "7203  ·  9984  ·  6758   (.T added automatically)",
        "thresholds": {
            "inst_ownership_min":      0.25,
            "short_interest_max":      0.08,
            "atr_suppress_multiplier": 0.30,
            "earnings_suppress_days":  3,
        },
    },

    # ── KOREA ───────────────────────────────────────────────────────────────────
    # KRX hours: 9:00 AM–3:30 PM KST (no lunch break)
    # ET conversions (KST = UTC+9, same offset as JST):
    #   9:00 AM KST  = 20:00 ET   │  3:30 PM KST = 02:30 ET
    "Korea": {
        "symbols": ["005930.KS", "000660.KS", "035420.KS", "051910.KS"],
        "kill_zones": [
            ("Korea Open",  20,  0, 20, 30),   # 9:00–9:30 AM KST  = 8:00–8:30 PM ET
            ("Korea Close",  2,  0,  2, 30),   # 3:00–3:30 PM KST  = 2:00–2:30 AM ET
        ],
        "ticker_suffix": ".KS",
        "ticker_hint":   "005930  ·  000660  ·  035420   (.KS added automatically)",
        "thresholds": {
            "inst_ownership_min":      0.30,
            "short_interest_max":      0.10,
            "atr_suppress_multiplier": 0.30,
            "earnings_suppress_days":  3,
        },
    },

    # ── CHINA ───────────────────────────────────────────────────────────────────
    # SSE/SZSE hours: 9:30–11:30 AM CST, 1:00–3:00 PM CST
    # ET conversions (CST = UTC+8, diff = +12h):
    #   9:30 AM CST  = 21:30 ET   │  1:00 PM CST = 01:00 ET
    #   3:00 PM CST  = 03:00 ET
    "China": {
        "symbols": ["600519.SS", "601398.SS", "000858.SZ", "300750.SZ"],
        "kill_zones": [
            ("China Open",    21, 30, 22,  0),  # 9:30–10:00 AM CST = 9:30–10:00 PM ET
            ("China PM Open",  1,  0,  1, 30),  # 1:00–1:30 PM CST  = 1:00–1:30 AM ET
            ("China Close",    2, 30,  3,  0),  # 2:30–3:00 PM CST  = 2:30–3:00 AM ET
        ],
        "ticker_suffix": "",   # user must specify .SS or .SZ
        "ticker_hint":   "600519.SS (Shanghai)  ·  000858.SZ (Shenzhen)",
        "thresholds": {
            "inst_ownership_min":      0.15,
            "short_interest_max":      0.03,
            "atr_suppress_multiplier": 0.30,
            "earnings_suppress_days":  3,
        },
    },

    # ── HONG KONG ───────────────────────────────────────────────────────────────
    # HKEX hours: 9:30 AM–12:00 PM HKT, 1:00–4:00 PM HKT
    # ET conversions (HKT = UTC+8, same as CST):
    #   9:30 AM HKT  = 21:30 ET   │  1:00 PM HKT = 01:00 ET
    #   4:00 PM HKT  = 04:00 ET
    "Hong Kong": {
        "symbols": ["0700.HK", "9988.HK", "1299.HK", "0941.HK"],
        "kill_zones": [
            ("HK Open",    21, 30, 22,  0),  # 9:30–10:00 AM HKT = 9:30–10:00 PM ET
            ("HK PM Open",  1,  0,  1, 30),  # 1:00–1:30 PM HKT  = 1:00–1:30 AM ET
            ("HK Close",    3, 30,  4,  0),  # 3:30–4:00 PM HKT  = 3:30–4:00 AM ET
        ],
        "ticker_suffix": ".HK",
        "ticker_hint":   "0700  ·  9988  ·  1299   (.HK added automatically)",
        "thresholds": {
            "inst_ownership_min":      0.40,
            "short_interest_max":      0.15,
            "atr_suppress_multiplier": 0.30,
            "earnings_suppress_days":  3,
        },
    },

    # ── INDIA ────────────────────────────────────────────────────────────────────
    # NSE hours: 9:15 AM–3:30 PM IST
    # ET conversions (IST = UTC+5:30, diff = +9.5h):
    #   9:15 AM IST  = 23:45 ET (prev day)  │  3:30 PM IST = 06:00 ET
    "India": {
        "symbols": ["RELIANCE.NS", "TCS.NS", "INFY.NS", "HDFCBANK.NS"],
        "kill_zones": [
            ("India Open",  23, 45,  0, 15),  # 9:15–9:45 AM IST  = 11:45 PM–12:15 AM ET
            ("India Close",  5, 30,  6,  0),  # 3:00–3:30 PM IST  = 5:30–6:00 AM ET
        ],
        "ticker_suffix": ".NS",
        "ticker_hint":   "RELIANCE  ·  TCS  ·  INFY   (.NS added automatically)",
        "thresholds": {
            "inst_ownership_min":      0.20,
            "short_interest_max":      0.12,
            "atr_suppress_multiplier": 0.30,
            "earnings_suppress_days":  3,
        },
    },

    # ── SINGAPORE ───────────────────────────────────────────────────────────────
    # SGX hours: 9:00 AM–5:00 PM SGT (no lunch break for main board)
    # ET conversions (SGT = UTC+8, same as CST/HKT):
    #   9:00 AM SGT  = 21:00 ET   │  5:00 PM SGT = 05:00 ET
    "Singapore": {
        "symbols": ["D05.SI", "O39.SI", "U11.SI", "Z74.SI"],
        "kill_zones": [
            ("SGX Open",  21,  0, 21, 30),  # 9:00–9:30 AM SGT  = 9:00–9:30 PM ET
            ("SGX Close",  4, 30,  5,  0),  # 4:30–5:00 PM SGT  = 4:30–5:00 AM ET
        ],
        "ticker_suffix": ".SI",
        "ticker_hint":   "D05  ·  O39  ·  U11   (.SI added automatically)",
        "thresholds": {
            "inst_ownership_min":      0.40,
            "short_interest_max":      0.10,
            "atr_suppress_multiplier": 0.30,
            "earnings_suppress_days":  3,
        },
    },

    # ── AUSTRALIA ───────────────────────────────────────────────────────────────
    # ASX hours: 10:00 AM–4:00 PM AEST (UTC+10, Australian winter = June)
    # ET conversions (AEST = UTC+10, diff = +14h):
    #   10:00 AM AEST = 20:00 ET  │  4:00 PM AEST = 02:00 ET
    "Australia": {
        "symbols": ["BHP.AX", "CBA.AX", "CSL.AX", "ANZ.AX"],
        "kill_zones": [
            ("ASX Open",  20,  0, 20, 30),  # 10:00–10:30 AM AEST = 8:00–8:30 PM ET
            ("ASX Close",  1, 30,  2,  0),  # 3:30–4:00 PM AEST  = 1:30–2:00 AM ET
        ],
        "ticker_suffix": ".AX",
        "ticker_hint":   "BHP  ·  CBA  ·  CSL   (.AX added automatically)",
        "thresholds": {
            "inst_ownership_min":      0.50,
            "short_interest_max":      0.15,
            "atr_suppress_multiplier": 0.30,
            "earnings_suppress_days":  3,
        },
    },

    # ── TAIWAN ──────────────────────────────────────────────────────────────────
    # TWSE hours: 9:00 AM–1:30 PM CST (short session, no lunch break)
    # ET conversions (CST = UTC+8, diff = +12h):
    #   9:00 AM CST  = 21:00 ET   │  1:30 PM CST = 01:30 ET
    "Taiwan": {
        "symbols": ["2330.TW", "2317.TW", "2454.TW", "2382.TW"],
        "kill_zones": [
            ("Taiwan Open",  21,  0, 21, 30),  # 9:00–9:30 AM CST  = 9:00–9:30 PM ET
            ("Taiwan Close",  1,  0,  1, 30),  # 1:00–1:30 PM CST  = 1:00–1:30 AM ET
        ],
        "ticker_suffix": ".TW",
        "ticker_hint":   "2330  ·  2317  ·  2454   (.TW added automatically)",
        "thresholds": {
            "inst_ownership_min":      0.35,
            "short_interest_max":      0.12,
            "atr_suppress_multiplier": 0.30,
            "earnings_suppress_days":  3,
        },
    },
}

# ── Zone color map (zone name → hex color) ───────────────────────────────────
# Used by chart to color kill zone bands consistently across all markets.
ZONE_COLORS: dict[str, str] = {
    # US
    "London Open":    "#6366F1",   # indigo
    "NY Open":        "#059669",   # emerald
    "NY Close":       "#D97706",   # amber
    # Japan
    "Japan Open":     "#E11D48",   # rose
    "Japan PM Open":  "#FB7185",   # light rose
    "Japan Close":    "#BE123C",   # dark rose
    # Korea
    "Korea Open":     "#7C3AED",   # violet
    "Korea Close":    "#6D28D9",   # dark violet
    # China
    "China Open":     "#F59E0B",   # yellow-amber
    "China PM Open":  "#FBBF24",   # light amber
    "China Close":    "#B45309",   # dark amber
    # Hong Kong
    "HK Open":        "#2563EB",   # blue
    "HK PM Open":     "#60A5FA",   # light blue
    "HK Close":       "#1D4ED8",   # dark blue
    # India
    "India Open":     "#10B981",   # teal
    "India Close":    "#047857",   # dark teal
    # Singapore
    "SGX Open":       "#06B6D4",   # cyan
    "SGX Close":      "#0E7490",   # dark cyan
    # Australia
    "ASX Open":       "#F97316",   # orange
    "ASX Close":      "#C2410C",   # dark orange
    # Taiwan
    "Taiwan Open":    "#A855F7",   # purple
    "Taiwan Close":   "#7E22CE",   # dark purple
}

# ── Currency per market ───────────────────────────────────────────────────────
MARKET_CURRENCY: dict[str, str] = {
    "US":         "$",
    "Japan":      "¥",
    "Korea":      "₩",
    "China":      "¥",
    "Hong Kong":  "HK$",
    "India":      "₹",
    "Singapore":  "S$",
    "Australia":  "A$",
    "Taiwan":     "NT$",
}

def get_currency(market_key: str) -> str:
    return MARKET_CURRENCY.get(market_key, "$")

def get_zone_color(zone_name: str) -> str:
    """Return chart color for a zone name, defaulting to grey."""
    return ZONE_COLORS.get(zone_name, "#94A3B8")

# ── Currency symbols per market ───────────────────────────────────────────────
MARKET_CURRENCY: dict[str, str] = {
    "US":        "$",
    "Japan":     "¥",
    "Korea":     "₩",
    "China":     "¥",
    "Hong Kong": "HK$",
    "India":     "₹",
    "Singapore": "S$",
    "Australia": "A$",
    "Taiwan":    "NT$",
}

def get_currency(market_key: str) -> str:
    """Return the currency symbol for a given market."""
    return MARKET_CURRENCY.get(market_key, "$")

# ── Flat symbol list (used by suppression layer and CLI) ──────────────────────
SYMBOLS = [s for m in MARKETS.values() for s in m["symbols"]]

# ── Global fallback thresholds (used if market not found) ─────────────────────
DEFAULT_THRESHOLDS = MARKETS["US"]["thresholds"]

def get_thresholds(market_key: str) -> dict:
    """Return suppression thresholds for a given market, falling back to US defaults."""
    return MARKETS.get(market_key, {}).get("thresholds", DEFAULT_THRESHOLDS)

def get_ticker_suffix(market_key: str) -> str:
    """Return the auto-append suffix for a market (empty string = no auto-append)."""
    return MARKETS.get(market_key, {}).get("ticker_suffix", "")

def apply_ticker_suffix(symbol: str, market_key: str) -> str:
    """Append exchange suffix if not already present."""
    suffix = get_ticker_suffix(market_key)
    if not suffix:
        return symbol
    if symbol.upper().endswith(suffix.upper()):
        return symbol
    return f"{symbol}{suffix}"

# ── Data fetch settings ───────────────────────────────────────────────────────
OHLCV_INTERVAL = "30m"
OHLCV_PERIOD   = "5d"

MOOMOO_HOST = "127.0.0.1"
MOOMOO_PORT = 11111

# ── Output / logging ──────────────────────────────────────────────────────────
BASE_DIR   = Path(__file__).parent
LOG_DIR    = BASE_DIR / "logs"
SIGNAL_CSV = LOG_DIR / "signals.csv"
LOG_DIR.mkdir(exist_ok=True)

# ── Agent loop ────────────────────────────────────────────────────────────────
POLL_INTERVAL_SECONDS = 60

# ── Legacy flat constants (kept for backward compatibility) ───────────────────
ATR_PERIOD             = 14
ATR_SUPPRESS_MULTIPLIER = DEFAULT_THRESHOLDS["atr_suppress_multiplier"]
ATR_LOOKBACK_DAYS      = 20
EARNINGS_SUPPRESS_DAYS = DEFAULT_THRESHOLDS["earnings_suppress_days"]
SHORT_INTEREST_THRESHOLD = DEFAULT_THRESHOLDS["short_interest_max"]
INST_OWNERSHIP_MIN     = DEFAULT_THRESHOLDS["inst_ownership_min"]

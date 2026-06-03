# logger.py — Console alerts + CSV signal log

import csv
import logging
from datetime import datetime
from pathlib import Path
import pytz
from config import SIGNAL_CSV, TIMEZONE

# ── Console logger setup ──────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s  %(levelname)-8s  %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
log = logging.getLogger("kill_zone_agent")

# ── CSV column headers ────────────────────────────────────────────────────────
CSV_HEADERS = [
    "timestamp_et",
    "symbol",
    "kill_zone",
    "price",
    "data_source",
    "current_atr",
    "atr_ratio",
    "vol_suppress",
    "earnings_suppress",
    "macro_suppress",
    "inst_suppress",
    "si_suppress",
    "overall_suppress",
    "suppressed_by",
    "signal",          # "TRADE" or "SUPPRESSED"
]


def _ensure_csv():
    """Create CSV with headers if it doesn't exist yet."""
    if not Path(SIGNAL_CSV).exists():
        with open(SIGNAL_CSV, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
            writer.writeheader()


def _et_timestamp() -> str:
    tz = pytz.timezone(TIMEZONE)
    return datetime.now(tz).strftime("%Y-%m-%d %H:%M:%S")


def log_signal(
    symbol: str,
    kill_zone: str,
    price: float | None,
    data_source: str,
    vol_result: dict,
    suppression_result: dict,
):
    """
    Print a formatted alert to the console and append a row to signals.csv.
    """
    _ensure_csv()

    ts            = _et_timestamp()
    checks        = suppression_result.get("checks", {})
    overall_supp  = suppression_result.get("suppress", False)
    vol_supp      = vol_result.get("suppress", False)
    any_suppress  = overall_supp or vol_supp
    signal        = "SUPPRESSED" if any_suppress else "TRADE"

    suppressed_by = list(suppression_result.get("suppressed_by", []))
    if vol_supp:
        suppressed_by.append("volatility")

    # ── Console output ────────────────────────────────────────────────────────
    sep = "─" * 60
    if signal == "TRADE":
        log.info(sep)
        log.info(f"  ✅  KILL ZONE SIGNAL: {symbol}  |  Zone: {kill_zone}")
        log.info(f"      Price: {price}  |  Source: {data_source}")
        log.info(f"      ATR: {vol_result.get('current_atr')}  "
                 f"({vol_result.get('ratio', 0):.0%} of avg)")
        log.info(sep)
    else:
        log.warning(sep)
        log.warning(f"  ⛔  SUPPRESSED: {symbol}  |  Zone: {kill_zone}")
        log.warning(f"      Reason(s): {', '.join(suppressed_by)}")
        if vol_supp:
            log.warning(f"      Volatility: {vol_result.get('reason')}")
        for layer, result in checks.items():
            if result.get("suppress"):
                log.warning(f"      {layer.title()}: {result.get('reason')}")
        log.warning(sep)

    # ── CSV row ───────────────────────────────────────────────────────────────
    row = {
        "timestamp_et":      ts,
        "symbol":            symbol,
        "kill_zone":         kill_zone,
        "price":             price,
        "data_source":       data_source,
        "current_atr":       vol_result.get("current_atr"),
        "atr_ratio":         vol_result.get("ratio"),
        "vol_suppress":      vol_supp,
        "earnings_suppress": checks.get("earnings", {}).get("suppress", False),
        "macro_suppress":    checks.get("macro", {}).get("suppress", False),
        "inst_suppress":     checks.get("institutional", {}).get("suppress", False),
        "si_suppress":       checks.get("short_interest", {}).get("suppress", False),
        "overall_suppress":  overall_supp,
        "suppressed_by":     "|".join(suppressed_by),
        "signal":            signal,
    }

    with open(SIGNAL_CSV, "a", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_HEADERS)
        writer.writerow(row)


def log_status(message: str):
    """General status message (non-signal) — printed to console only."""
    log.info(message)


def log_error(message: str):
    log.error(message)

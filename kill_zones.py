# kill_zones.py — ICT Kill Zone session timing logic (market-aware)

from datetime import datetime, time, timedelta
import pytz
from config import MARKETS, TIMEZONE


def _et_now() -> datetime:
    tz = pytz.timezone(TIMEZONE)
    return datetime.now(tz)


def _time_in_window(now: datetime, start_h: int, start_m: int, end_h: int, end_m: int) -> bool:
    """
    Check whether `now` falls within [start, end).
    Handles overnight windows (e.g. Asian: 20:00 – 00:00 wraps midnight).
    """
    current = time(now.hour, now.minute)
    start   = time(start_h, start_m)
    end     = time(end_h, end_m)

    if start < end:
        return start <= current < end
    else:
        # Overnight: active from start until midnight, or from midnight until end
        return current >= start or current < end


def active_kill_zones_for_market(market_key: str, at: datetime | None = None) -> list[dict]:
    """
    Return kill zones currently active for a specific market (e.g. "US" or "ASIAN").
    Only zones defined for that market are checked — US stocks never get Asian zone, etc.
    """
    if at is None:
        now = _et_now()
    else:
        tz = pytz.timezone(TIMEZONE)
        now = at.astimezone(tz)

    market = MARKETS.get(market_key, {})
    zones  = market.get("kill_zones", [])

    active = []
    for name, sh, sm, eh, em in zones:
        if _time_in_window(now, sh, sm, eh, em):
            active.append({
                "name":  name,
                "start": f"{sh:02d}:{sm:02d} ET",
                "end":   f"{eh:02d}:{em:02d} ET",
            })
    return active


def next_kill_zone_for_market(market_key: str, at: datetime | None = None) -> dict | None:
    """Next upcoming kill zone for a given market, with minutes until open."""
    if at is None:
        now = _et_now()
    else:
        tz = pytz.timezone(TIMEZONE)
        now = at.astimezone(tz)

    market = MARKETS.get(market_key, {})
    zones  = market.get("kill_zones", [])

    candidates = []
    for name, sh, sm, eh, em in zones:
        start_dt = now.replace(hour=sh, minute=sm, second=0, microsecond=0)
        if start_dt <= now:
            start_dt += timedelta(days=1)
        minutes_away = (start_dt - now).total_seconds() / 60
        candidates.append((minutes_away, name, sh, sm, eh, em))

    if not candidates:
        return None
    candidates.sort(key=lambda x: x[0])
    minutes_away, name, sh, sm, eh, em = candidates[0]
    return {
        "name":         name,
        "start":        f"{sh:02d}:{sm:02d} ET",
        "end":          f"{eh:02d}:{em:02d} ET",
        "minutes_away": round(minutes_away),
    }


def market_status_summary() -> str:
    """One-liner showing kill zone status for every market."""
    lines = []
    for market_key in MARKETS:
        active = active_kill_zones_for_market(market_key)
        if active:
            names = ", ".join(z["name"] for z in active)
            lines.append(f"[{market_key}] ACTIVE: {names}")
        else:
            nxt = next_kill_zone_for_market(market_key)
            if nxt:
                lines.append(f"[{market_key}] No active zone. "
                             f"Next: {nxt['name']} at {nxt['start']} "
                             f"({nxt['minutes_away']} min away)")
    return " | ".join(lines)

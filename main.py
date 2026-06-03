# main.py — Kill Zone Agent orchestration loop (market-aware)
#
# Usage:
#   python3 main.py              → live loop, polls every POLL_INTERVAL_SECONDS
#   python3 main.py --once       → one real scan (respects actual time), then exit
#   python3 main.py --test US    → force US kill zones active, scan US symbols
#   python3 main.py --test ASIAN → force Asian kill zone active, scan Asian indexes

import argparse
import time
import sys

from config import MARKETS, POLL_INTERVAL_SECONDS
from kill_zones  import active_kill_zones_for_market, market_status_summary
from price_data  import get_ohlcv
from volatility  import volatility_check
from suppression import run_suppression
from logger      import log_signal, log_status, log_error


def scan_market(market_key: str, symbols: list[str], zones: list[dict]):
    """
    Run a full scan for one market's symbols against its active kill zones.
    For each symbol: fetch OHLCV → check volatility → check suppression → emit verdict.
    """
    zone_names = ", ".join(z["name"] for z in zones)
    log_status(f"[{market_key}] Zone(s) active: {zone_names} — scanning {len(symbols)} symbol(s)")

    for symbol in symbols:
        try:
            # ── Step 1: Price data ────────────────────────────────────────────
            df, source = get_ohlcv(symbol)

            if df.empty:
                log_error(f"{symbol}: no price data — skipping")
                continue

            price = float(df["close"].iloc[-1])

            # ── Step 2: Volatility gate ───────────────────────────────────────
            # ATR tells us whether the market is moving enough to produce clean
            # PA setups. If ATR < 30% of its recent average, the market is dead
            # and no setup is worth taking regardless of the kill zone.
            vol = volatility_check(df)

            # ── Step 3: Capital IQ suppression layer ──────────────────────────
            # Even with healthy volatility, certain fundamental conditions make
            # a kill zone setup unreliable:
            #   - Earnings within 3 days  → price behavior becomes erratic
            #   - Known macro event today → institutional flow overridden
            #   - Institutional ownership < 50% → no smart money delivering price
            #   - Short float > 20%       → squeeze risk, direction unpredictable
            supp = run_suppression(symbol)

            # ── Step 4: Final verdict ─────────────────────────────────────────
            # Signal = TRADE only if BOTH volatility AND suppression pass.
            # Any single failed check = SUPPRESSED.
            for zone in zones:
                log_signal(
                    symbol=symbol,
                    kill_zone=zone["name"],
                    price=price,
                    data_source=source,
                    vol_result=vol,
                    suppression_result=supp,
                )

        except Exception as e:
            log_error(f"{symbol}: unexpected error — {e}")


def scan_all(force_market: str | None = None):
    """
    Scan all markets. For each market, check whether its kill zones are active.
    If force_market is set, treat that market's zones as active (test mode).
    """
    any_active = False

    for market_key, market_cfg in MARKETS.items():
        symbols = market_cfg["symbols"]

        if force_market:
            # Test mode: only activate the forced market
            if market_key != force_market:
                continue
            zones = [{"name": z[0], "start": f"{z[1]:02d}:{z[2]:02d} ET",
                      "end": f"{z[3]:02d}:{z[4]:02d} ET"}
                     for z in market_cfg["kill_zones"]]
        else:
            zones = active_kill_zones_for_market(market_key)

        if not zones:
            continue

        any_active = True
        scan_market(market_key, symbols, zones)

    if not any_active:
        log_status(market_status_summary())


def run_loop():
    log_status("=" * 60)
    log_status("  Kill Zone Agent — market-aware mode")
    log_status(f"  Markets: {', '.join(MARKETS.keys())}")
    log_status(f"  Poll interval: {POLL_INTERVAL_SECONDS}s")
    log_status("=" * 60)

    while True:
        try:
            scan_all()
        except KeyboardInterrupt:
            log_status("Agent stopped.")
            sys.exit(0)
        except Exception as e:
            log_error(f"Loop error: {e}")
        time.sleep(POLL_INTERVAL_SECONDS)


def main():
    parser = argparse.ArgumentParser(description="Kill Zone Identifier Agent")
    parser.add_argument("--once",  action="store_true",
                        help="One real scan (respects actual time), then exit")
    parser.add_argument("--test",  metavar="MARKET",
                        help="Force a market active for testing: US or ASIAN")
    args = parser.parse_args()

    if args.test:
        market = args.test.upper()
        if market not in MARKETS:
            print(f"Unknown market '{market}'. Choose from: {', '.join(MARKETS.keys())}")
            sys.exit(1)
        log_status(f"[TEST MODE] Forcing {market} kill zones active")
        scan_all(force_market=market)
    elif args.once:
        scan_all()
    else:
        run_loop()


if __name__ == "__main__":
    main()

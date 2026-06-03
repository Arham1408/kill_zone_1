# Kill Zone Agent — Setup & Run Guide

## Folder structure

```
kill_zone_agent/
├── config.py        ← Edit this: symbols, thresholds, moomoo port
├── kill_zones.py    ← ICT session timing logic
├── price_data.py    ← moomoo + yfinance OHLCV fetcher
├── volatility.py    ← ATR calculation
├── suppression.py   ← Capital IQ layer (yfinance-based for now)
├── logger.py        ← Console alerts + CSV log
├── main.py          ← Entry point
├── requirements.txt
└── logs/
    └── signals.csv  ← Created automatically on first run
```

---

## Step 1 — Open Terminal

Press `Cmd + Space`, type **Terminal**, hit Enter.

---

## Step 2 — Install dependencies

Paste this into Terminal (one command):

```bash
cd ~/Documents/Claude/Projects/random/kill_zone_agent && pip3 install -r requirements.txt
```

---

## Step 3 — Start moomoo OpenD

Before running the agent, make sure **moomoo OpenD** is running:
1. Open the moomoo desktop app
2. Go to **Settings → OpenAPI → Start OpenD**
3. Default port is `11111` — matches what's in `config.py`

If OpenD isn't running, the agent automatically falls back to yfinance. No crash.

---

## Step 4 — Run the agent

**Test mode** (runs one scan, forces NY Open zone active — good first run):
```bash
cd ~/Documents/Claude/Projects/random/kill_zone_agent
python3 main.py --test
```

**Single scan** (checks if a real kill zone is active right now):
```bash
python3 main.py --once
```

**Live loop** (polls every 60 seconds — leave this running in the background):
```bash
python3 main.py
```

Stop at any time with `Ctrl + C`.

---

## Step 5 — Check the log

Signals are saved to `logs/signals.csv`. Open it in Excel or Numbers, or view in Terminal:
```bash
cat ~/Documents/Claude/Projects/random/kill_zone_agent/logs/signals.csv
```

---

## Customising

| What | Where | Setting |
|------|-------|---------|
| Symbols to watch | `config.py` | `SYMBOLS` |
| Poll frequency | `config.py` | `POLL_INTERVAL_SECONDS` |
| Earnings suppression window | `config.py` | `EARNINGS_SUPPRESS_DAYS` |
| Short interest threshold | `config.py` | `SHORT_INTEREST_THRESHOLD` |
| ATR quiet-market threshold | `config.py` | `ATR_SUPPRESS_MULTIPLIER` |
| Add macro dates | `suppression.py` | `KNOWN_MACRO_EVENTS` list |

---

## Upgrading to Capital IQ API

When you get CapIQ Python API access (`pip install SPGMICIQ`):
- Open `suppression.py`
- Each function has a `── CAPITAL IQ STUB ──` comment with the exact replacement code

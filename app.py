# app.py — Kill Zone Identifier  |  Light professional theme
#
# Run locally:  streamlit run app.py

import streamlit as st
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import pandas as pd
import pytz
import datetime as dt_mod
import time

from historical import run_historical_analysis, get_market_for_symbol
from config import MARKETS, ZONE_COLORS, get_thresholds, apply_ticker_suffix, get_zone_color, get_currency
from kill_zones import active_kill_zones_for_market, next_kill_zone_for_market

# ── Timezone config ───────────────────────────────────────────────────────────
# Kill zone detection always runs in ET (ICT methodology is ET-based).
# All displayed times are converted to SGT for the user.
ET  = pytz.timezone("America/New_York")
SGT = pytz.timezone("Asia/Singapore")

def to_sgt(dt) -> str:
    """Convert any tz-aware datetime to a Singapore time string."""
    return dt.astimezone(SGT).strftime("%H:%M SGT")

def to_sgt_full(dt) -> str:
    return dt.astimezone(SGT).strftime("%b %d, %H:%M SGT")

st.set_page_config(page_title="Kill Zone Identifier", layout="wide",
                   initial_sidebar_state="collapsed")

# ── Light theme tokens ────────────────────────────────────────────────────────
BG      = "#F8FAFC"
SURFACE = "#FFFFFF"
BORDER  = "#E2E8F0"
TEXT    = "#0F172A"
MUTED   = "#64748B"
GREEN   = "#059669"
RED     = "#DC2626"
ACCENT  = "#2563EB"
AMBER   = "#D97706"
GREEN_BG = "rgba(5,150,105,0.08)"
RED_BG   = "rgba(220,38,38,0.08)"

# Zone colors pulled from config — covers all markets
ZONE_LIGHT = ZONE_COLORS

st.markdown(f"""
<style>
    @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

    html, body, [data-testid="stAppViewContainer"], [data-testid="stMain"] {{
        background:{BG}; color:{TEXT};
        font-family:'Inter',-apple-system,BlinkMacSystemFont,sans-serif;
    }}
    [data-testid="stSidebar"] {{ display:none; }}
    .block-container {{ padding:0 !important; max-width:100% !important; }}
    [data-testid="stAppViewBlockContainer"] {{ padding:0 !important; max-width:100% !important; }}

    /* Top toolbar */
    .kz-toolbar {{
        display:flex; align-items:center; gap:0; height:44px;
        background:{SURFACE}; border-bottom:1px solid {BORDER};
        padding:0 16px; position:sticky; top:0; z-index:100;
        box-shadow:0 1px 3px rgba(0,0,0,0.06);
    }}
    .kz-logo {{
        font-size:0.75rem; font-weight:700; letter-spacing:0.06em;
        text-transform:uppercase; color:{MUTED}; margin-right:16px;
    }}
    .kz-div {{ width:1px; height:20px; background:{BORDER}; margin:0 10px; }}
    .kz-sym {{ font-size:0.95rem; font-weight:700; color:{TEXT}; }}
    .kz-price {{ font-size:0.92rem; font-weight:600; color:{TEXT}; margin:0 6px; }}

    /* Live bar */
    .kz-livebar {{
        display:flex; align-items:center; gap:0; height:36px;
        background:{SURFACE}; border-bottom:1px solid {BORDER};
        padding:0 16px; font-size:0.76rem;
    }}
    @keyframes pulse {{ 0%,100%{{opacity:1}} 50%{{opacity:0.35}} }}

    /* Stats */
    .kz-stats {{
        display:grid; grid-template-columns:repeat(4,1fr);
        gap:0; background:{BORDER};
        border-bottom:1px solid {BORDER};
    }}
    .kz-stat {{ background:{SURFACE}; padding:10px 18px; border-right:1px solid {BORDER}; }}
    .kz-stat:last-child {{ border-right:none; }}
    .kz-slabel {{ font-size:0.63rem; font-weight:600; text-transform:uppercase;
                  letter-spacing:0.09em; color:{MUTED}; margin-bottom:3px; }}
    .kz-sval {{ font-size:1.5rem; font-weight:700; color:{TEXT}; line-height:1.1; }}
    .c-green {{ color:{GREEN}; }} .c-red {{ color:{RED}; }}

    /* Pills */
    .kz-pills {{ display:flex; gap:5px; flex-wrap:wrap;
                 padding:8px 16px; border-bottom:1px solid {BORDER}; }}
    .kz-pill  {{ font-size:0.68rem; font-weight:500; padding:2px 8px;
                 border-radius:3px; color:{RED};
                 background:rgba(220,38,38,0.08); border:1px solid rgba(220,38,38,0.2); }}

    /* Note */
    .kz-note {{
        font-size:0.68rem; color:{MUTED};
        padding:5px 16px; background:{BG};
        border-bottom:1px solid {BORDER};
        border-left:3px solid {AMBER};
    }}

    /* Day nav */
    .kz-daynav {{
        display:flex; align-items:center; padding:6px 16px; gap:8px;
        background:{SURFACE}; border-bottom:1px solid {BORDER};
    }}
    .kz-daydate {{ font-size:0.84rem; font-weight:600; color:{TEXT}; }}
    .kz-daysub  {{ font-size:0.68rem; color:{MUTED}; margin-left:5px; }}
    .kz-badge {{
        font-size:0.65rem; font-weight:600; padding:1px 7px;
        border-radius:3px; margin-left:4px;
    }}

    /* OHLC bar */
    .kz-ohlc {{
        font-size:0.72rem; color:{MUTED};
        display:flex; gap:12px; align-items:center;
        padding:5px 16px; border-bottom:1px solid {BORDER};
        background:{SURFACE};
    }}
    .kz-oval {{ font-weight:600; margin-left:2px; }}

    /* Detail panel */
    .kz-detail {{ padding:14px 14px; background:{SURFACE};
                  border-left:1px solid {BORDER}; height:100%; }}
    .kz-dzone {{ font-size:0.88rem; font-weight:700; color:{TEXT}; margin-bottom:2px; }}
    .kz-dtime {{ font-size:0.7rem; color:{MUTED}; margin-bottom:8px; }}
    .kz-verdict {{ display:inline-block; font-size:0.65rem; font-weight:700;
                   letter-spacing:0.07em; text-transform:uppercase;
                   padding:2px 8px; border-radius:3px; margin-bottom:10px; }}
    .v-trade {{ background:rgba(5,150,105,0.10); color:{GREEN}; border:1px solid rgba(5,150,105,0.3); }}
    .v-supp  {{ background:rgba(220,38,38,0.10); color:{RED};   border:1px solid rgba(220,38,38,0.3); }}

    .kz-move {{ display:flex; gap:14px; margin-bottom:12px; }}
    .kz-mitem span {{ display:block; font-size:0.62rem; text-transform:uppercase;
                      letter-spacing:0.08em; color:{MUTED}; margin-bottom:2px; }}
    .kz-mitem strong {{ font-size:0.86rem; font-weight:600; color:{TEXT}; }}

    .kz-checks {{ border-top:1px solid {BORDER}; padding-top:8px; }}
    .kz-ctitle {{ font-size:0.63rem; font-weight:700; text-transform:uppercase;
                  letter-spacing:0.09em; color:{MUTED}; margin-bottom:6px; }}
    .kz-check {{ display:flex; align-items:flex-start; gap:7px;
                 padding:5px 0; border-bottom:1px solid {BORDER}; font-size:0.77rem; }}
    .kz-check:last-child {{ border-bottom:none; }}
    .kz-clabel {{ font-weight:600; }}
    .kz-cdet   {{ font-size:0.67rem; color:{MUTED}; margin-top:1px; }}

    /* Inputs */
    [data-testid="stTextInput"] input {{
        background:{SURFACE} !important; color:{TEXT} !important;
        border:1px solid {BORDER} !important; border-radius:4px !important;
        font-size:0.82rem !important; box-shadow:none !important;
    }}
    [data-testid="stSelectbox"] > div > div {{
        background:{SURFACE} !important; color:{TEXT} !important;
        border:1px solid {BORDER} !important; border-radius:4px !important;
        box-shadow:none !important;
    }}
    div[data-baseweb="select"] span {{ color:{TEXT} !important; }}
    .stButton>button {{
        background:{SURFACE}; color:{TEXT}; border:1px solid {BORDER};
        border-radius:4px; font-size:0.75rem; font-weight:600; padding:5px 14px;
        box-shadow:0 1px 2px rgba(0,0,0,0.05);
    }}
    .stButton>button:hover {{ background:{BG}; border-color:{MUTED}; }}
    [data-testid="stToggle"] label {{ font-size:0.75rem !important; color:{MUTED} !important; }}
    [data-testid="stExpander"] {{
        background:{SURFACE} !important; border:1px solid {BORDER} !important;
        border-radius:4px !important; box-shadow:none !important;
    }}
    [data-testid="stDataFrame"] {{
        border:1px solid {BORDER} !important; border-radius:4px !important;
    }}

    /* Hide chrome */
    #MainMenu,footer,header,[data-testid="stDecoration"] {{ display:none !important; }}
</style>
""", unsafe_allow_html=True)

# ── Config form ───────────────────────────────────────────────────────────────
with st.form("cfg"):
    c1, c2, c3, c4, c5 = st.columns([2, 1.5, 0.8, 1.2, 0.8])
    with c2:
        mkt_opts   = list(MARKETS.keys())
        market_key = st.selectbox("Market", mkt_opts, index=0, label_visibility="collapsed")
    with c1:
        hint = MARKETS[market_key].get("ticker_hint", "e.g. AAPL")
        raw_symbol = st.text_input("Symbol", value="", label_visibility="collapsed",
                                   placeholder=hint).strip()
    with c3:
        days = st.selectbox("Days", [7, 14, 21, 30], index=3, label_visibility="collapsed")
    with c4:
        int_label = st.selectbox("Candle", ["30 min", "1 hour"], label_visibility="collapsed")
        interval  = "30m" if int_label == "30 min" else "1h"
    with c5:
        submitted = st.form_submit_button("Load", use_container_width=True)

# Auto-apply ticker suffix on submit
if submitted and raw_symbol:
    symbol = apply_ticker_suffix(raw_symbol.upper(), market_key)
elif "kz_symbol" in st.session_state:
    symbol = st.session_state["kz_symbol"]
else:
    symbol = ""

# ── Gate ──────────────────────────────────────────────────────────────────────
if (not submitted or not symbol) and "kz_data" not in st.session_state:
    # Show per-market threshold reference while waiting
    t = get_thresholds(market_key)
    st.markdown(f"""
    <div style="display:flex;flex-direction:column;align-items:center;justify-content:center;
                height:55vh;color:{MUTED};font-size:0.85rem;gap:0.5rem;">
        <div style="font-size:1.1rem;font-weight:700;color:{TEXT};">Kill Zone Identifier</div>
        <div>Select a country, enter a ticker, and click Load.</div>
        <div style="margin-top:1.5rem;background:{SURFACE};border:1px solid {BORDER};
                    border-radius:6px;padding:1rem 1.5rem;font-size:0.75rem;min-width:320px;">
            <div style="font-size:0.65rem;font-weight:700;text-transform:uppercase;
                        letter-spacing:0.09em;color:{MUTED};margin-bottom:0.75rem;">
                {market_key} — Active Thresholds
            </div>
            <div style="display:flex;flex-direction:column;gap:0.4rem;color:{TEXT};">
                <div style="display:flex;justify-content:space-between;">
                    <span>Institutional ownership min</span>
                    <strong>{t['inst_ownership_min']:.0%}</strong>
                </div>
                <div style="display:flex;justify-content:space-between;">
                    <span>Short interest max</span>
                    <strong>{t['short_interest_max']:.0%}</strong>
                </div>
                <div style="display:flex;justify-content:space-between;">
                    <span>ATR suppress threshold</span>
                    <strong>{t['atr_suppress_multiplier']:.0%} of avg</strong>
                </div>
                <div style="display:flex;justify-content:space-between;">
                    <span>Earnings window</span>
                    <strong>±{t['earnings_suppress_days']} days</strong>
                </div>
            </div>
        </div>
    </div>""", unsafe_allow_html=True)
    st.stop()

# ── Fetch & cache ─────────────────────────────────────────────────────────────
if submitted:
    with st.spinner(""):
        try:
            result = run_historical_analysis(symbol, market_key=market_key,
                                             days=days, interval=interval)
            st.session_state.update({
                "kz_data": result, "kz_symbol": symbol,
                "kz_days": days, "kz_mkt": market_key,
            })
            for k in list(st.session_state.keys()):
                if k.startswith("day_idx_"):
                    del st.session_state[k]
        except Exception as e:
            st.error(f"Failed to load {symbol}: {e}")
            st.stop()

df, windows, signals, supp_ctx, market_key, atr_series, atr_avg = st.session_state["kz_data"]
symbol      = st.session_state["kz_symbol"]
days        = st.session_state["kz_days"]
market_key  = st.session_state["kz_mkt"]
MKT_T       = get_thresholds(market_key)
ATR_SUPPRESS_MULTIPLIER = MKT_T["atr_suppress_multiplier"]
CUR         = get_currency(market_key)            # currency symbol for this market
# Kill zone names relevant to this market only (for legend filtering)
mkt_zone_names = [z[0] for z in MARKETS[market_key]["kill_zones"]]

if df.empty:
    st.error(f"No price data for {symbol}.")
    st.stop()

# ── Stats ─────────────────────────────────────────────────────────────────────
total      = len(signals)
suppressed = sum(1 for s in signals if s["suppress"])
clean      = total - suppressed
supp_rate  = suppressed / total * 100 if total > 0 else 0
latest     = float(df["close"].iloc[-1])
prev_close = float(df["close"].iloc[-2]) if len(df) > 1 else latest
change     = latest - prev_close
change_pct = change / prev_close * 100 if prev_close else 0
chg_color  = GREEN if change >= 0 else RED
chg_sign   = "+" if change >= 0 else ""

trigger_counts: dict[str, int] = {}
for s in signals:
    for t in s["suppressed_by"]:
        trigger_counts[t] = trigger_counts.get(t, 0) + 1

# ── Day navigator state (defined early so live bar can use it) ────────────────
trading_dates = sorted(set(df.index.date))
state_key     = f"day_idx_{symbol}_{days}"
if state_key not in st.session_state:
    st.session_state[state_key] = len(trading_dates) - 1

day_idx  = st.session_state[state_key]
sel_date = trading_dates[day_idx]

# ── Live status bar ───────────────────────────────────────────────────────────
now_et       = dt_mod.datetime.now(ET)
now_sgt      = dt_mod.datetime.now(SGT)
now_str      = now_sgt.strftime("%H:%M:%S SGT")
today_date   = now_et.date()          # kill zone gate still uses ET date
active_zones = active_kill_zones_for_market(market_key)
next_zone    = next_kill_zone_for_market(market_key)

def _zone_sgt_window(z: dict) -> str:
    """Given a kill zone dict with 'start' like '07:00 ET', return SGT equivalent."""
    try:
        h, m = int(z["start"][:2]), int(z["start"][3:5])
        start_et = now_et.replace(hour=h, minute=m, second=0, microsecond=0)
        return start_et.astimezone(SGT).strftime("%H:%M")
    except Exception:
        return z["start"]

if active_zones:
    zone_names  = " · ".join(
        f"{z['name']} (from {_zone_sgt_window(z)} SGT)" for z in active_zones
    )
    dot_color   = GREEN
    dot_anim    = "animation:pulse 1.5s infinite;"
    live_label  = f'<span style="color:{GREEN};font-weight:700;">KILL ZONE OPEN</span> &nbsp;·&nbsp; {zone_names}'
    bar_border  = f"border-bottom:2px solid {GREEN};"
else:
    dot_color  = MUTED
    dot_anim   = ""
    if next_zone:
        nxt_et_h = int(next_zone["start"][:2])
        nxt_et_m = int(next_zone["start"][3:5])
        nxt_et_dt = now_et.replace(hour=nxt_et_h, minute=nxt_et_m, second=0)
        if nxt_et_dt <= now_et:
            import datetime as _dt
            nxt_et_dt += _dt.timedelta(days=1)
        nxt_sgt = nxt_et_dt.astimezone(SGT).strftime("%H:%M SGT")
        nxt_txt = (f'&nbsp;·&nbsp; Next: <strong>{next_zone["name"]}</strong> '
                   f'at {nxt_sgt} ({next_zone["minutes_away"]} min)')
    else:
        nxt_txt = ""
    live_label = f'<span style="color:{MUTED};">No active kill zone{nxt_txt}</span>'
    bar_border = f"border-bottom:1px solid {BORDER};"

lb1, lb2, lb3 = st.columns([5, 1.5, 1.5])
with lb1:
    st.markdown(f"""
    <div class="kz-livebar" style="{bar_border}">
        <span style="display:inline-block;width:8px;height:8px;border-radius:50%;
                     background:{dot_color};margin-right:8px;{dot_anim}"></span>
        {live_label}
        <span style="margin-left:auto;font-size:0.7rem;color:{MUTED};">{now_str}</span>
    </div>
    <style>@keyframes pulse{{0%,100%{{opacity:1}}50%{{opacity:0.3}}}}</style>
    """, unsafe_allow_html=True)
with lb2:
    if st.button("Jump to Today", use_container_width=True):
        idx = trading_dates.index(today_date) if today_date in trading_dates else len(trading_dates) - 1
        st.session_state[state_key] = idx
        st.rerun()
with lb3:
    auto_refresh = st.toggle("Auto-refresh (60s)", value=False)

# ── Top bar ───────────────────────────────────────────────────────────────────
st.markdown(f"""
<div class="kz-toolbar">
    <div class="kz-logo">Kill Zone ID</div>
    <div class="kz-div"></div>
    <div class="kz-sym">{symbol}</div>
    <div class="kz-div"></div>
    <div class="kz-price">{CUR}{latest:,.2f}</div>
    <div style="font-size:0.76rem;font-weight:500;color:{chg_color};">
        {chg_sign}{CUR}{abs(change):.2f} ({chg_sign}{change_pct:.2f}%)
    </div>
    <div class="kz-div"></div>
    <div style="font-size:0.7rem;color:{MUTED};">{market_key} · {days}d · {interval}</div>
    <div style="flex:1"></div>
    <div style="font-size:0.65rem;color:{MUTED};">yfinance</div>
</div>
""", unsafe_allow_html=True)

# ── Stats row ─────────────────────────────────────────────────────────────────
st.markdown(f"""
<div class="kz-stats">
    <div class="kz-stat"><div class="kz-slabel">Kill Zones ({days}d)</div>
        <div class="kz-sval">{total}</div></div>
    <div class="kz-stat"><div class="kz-slabel">Clean Signals</div>
        <div class="kz-sval c-green">{clean}</div></div>
    <div class="kz-stat"><div class="kz-slabel">Suppressed</div>
        <div class="kz-sval c-red">{suppressed}</div></div>
    <div class="kz-stat"><div class="kz-slabel">Suppression Rate</div>
        <div class="kz-sval">{supp_rate:.0f}%</div></div>
</div>
""", unsafe_allow_html=True)

if trigger_counts:
    pills = "".join(f'<div class="kz-pill">{t.replace("_"," ").title()} &times; {c}</div>'
                    for t, c in trigger_counts.items())
    st.markdown(f'<div class="kz-pills">{pills}</div>', unsafe_allow_html=True)

st.markdown(f"""
<div class="kz-note">
    Short interest (bi-monthly FINRA) and institutional ownership (quarterly 13F)
    are current snapshots — not point-in-time. Connect Capital IQ API in suppression.py for accuracy.
</div>
""", unsafe_allow_html=True)

# ── Day navigator ─────────────────────────────────────────────────────────────
day_signals = [s for s in signals if s["start_dt"].date() == sel_date]
n_clean_day = sum(1 for s in day_signals if not s["suppress"])
n_supp_day  = sum(1 for s in day_signals if s["suppress"])
dow         = pd.Timestamp(sel_date).strftime("%A")

nav_l, nav_c, nav_r = st.columns([1, 10, 1])
with nav_l:
    if st.button("◀", disabled=(day_idx == 0), use_container_width=True):
        st.session_state[state_key] -= 1; st.rerun()
with nav_r:
    if st.button("▶", disabled=(day_idx == len(trading_dates)-1), use_container_width=True):
        st.session_state[state_key] += 1; st.rerun()
with nav_c:
    badges = ""
    if n_clean_day:
        badges += f'<span class="kz-badge" style="background:rgba(5,150,105,0.10);color:{GREEN};border:1px solid rgba(5,150,105,0.25);">{n_clean_day} clean</span>'
    if n_supp_day:
        badges += f'<span class="kz-badge" style="background:rgba(220,38,38,0.10);color:{RED};border:1px solid rgba(220,38,38,0.25);">{n_supp_day} suppressed</span>'
    st.markdown(f"""
    <div class="kz-daynav">
        <span class="kz-daydate">{dow}, {pd.Timestamp(sel_date).strftime('%B %d, %Y')}</span>
        <span class="kz-daysub">Day {day_idx+1} / {len(trading_dates)}</span>
        {badges}
    </div>""", unsafe_allow_html=True)

# ── Signal selector (before chart so it feeds annotation) ─────────────────────
sel = None
if day_signals:
    def _lbl(s):
        t = f"{s['start_dt'].astimezone(SGT).strftime('%H:%M')}–{s['end_dt'].astimezone(SGT).strftime('%H:%M')} SGT"
        v = "SUPPRESSED" if s["suppress"] else "TRADE"
        return f"{s['zone']}  ·  {t}  ·  {v}"
    sig_map = {_lbl(s): i for i, s in enumerate(signals) if s in day_signals}
    sc, _   = st.columns([5, 5])
    with sc:
        chosen = st.selectbox("Inspect kill zone", list(sig_map.keys()),
                              label_visibility="collapsed")
    sel = signals[sig_map[chosen]]

# ── Main chart + detail panel ─────────────────────────────────────────────────
day_df  = df[df.index.date == sel_date]
day_atr = atr_series[atr_series.index.date == sel_date]
day_avg = atr_avg[atr_avg.index.date == sel_date]

chart_col, detail_col = st.columns([3, 1], gap="small")

with chart_col:
    if day_df.empty:
        st.markdown(f"<div style='color:{MUTED};font-size:0.84rem;padding:2rem;text-align:center;'>No data for this date.</div>",
                    unsafe_allow_html=True)
    else:
        # Convert chart index to SGT for display
        sgt_day_df  = day_df.copy()
        sgt_day_df.index = sgt_day_df.index.tz_convert(SGT)
        sgt_day_atr = day_atr.copy()
        sgt_day_atr.index = sgt_day_atr.index.tz_convert(SGT)
        sgt_day_avg = day_avg.copy()
        sgt_day_avg.index = sgt_day_avg.index.tz_convert(SGT)

        # OHLC legend — only shows zones for the current market
        lr = sgt_day_df.iloc[-1]
        bar_c = GREEN if lr["close"] >= lr["open"] else RED
        # Build compact zone legend filtered to this market
        zone_swatches = "".join(
            f'<span style="display:inline-block;width:8px;height:8px;border-radius:2px;'
            f'background:{get_zone_color(n)};opacity:0.9;margin:0 4px 0 10px;'
            f'vertical-align:middle;"></span><span style="font-size:0.68rem;color:{MUTED};">{n}</span>'
            for n in mkt_zone_names
        )
        st.markdown(f"""
        <div class="kz-ohlc">
            <span>O<span class="kz-oval" style="color:{bar_c};">{CUR}{lr['open']:,.2f}</span></span>
            <span>H<span class="kz-oval" style="color:{bar_c};">{CUR}{lr['high']:,.2f}</span></span>
            <span>L<span class="kz-oval" style="color:{bar_c};">{CUR}{lr['low']:,.2f}</span></span>
            <span>C<span class="kz-oval" style="color:{bar_c};">{CUR}{lr['close']:,.2f}</span></span>
            <span style="margin-left:12px;">{zone_swatches}</span>
            <span style="margin-left:12px;font-size:0.68rem;">
                <span style="display:inline-block;width:8px;height:8px;border-radius:2px;
                             background:{GREEN};margin-right:4px;vertical-align:middle;"></span>Clean
                <span style="display:inline-block;width:8px;height:8px;border-radius:2px;
                             background:{RED};margin:0 4px 0 10px;vertical-align:middle;"></span>Suppressed
            </span>
            <span style="margin-left:auto;font-size:0.68rem;color:{MUTED};">SGT (UTC+8)</span>
        </div>
        """, unsafe_allow_html=True)

        # ATR ratio (computed from original ET-indexed series)
        atr_ratio_series = (day_atr / day_avg).dropna()
        sgt_atr_ratio    = atr_ratio_series.copy()
        sgt_atr_ratio.index = sgt_atr_ratio.index.tz_convert(SGT)

        fig = make_subplots(
            rows=3, cols=1, shared_xaxes=True,
            row_heights=[0.58, 0.13, 0.29],
            vertical_spacing=0.0,
        )

        # Row 1: Candlestick — SGT index
        fig.add_trace(go.Candlestick(
            x=sgt_day_df.index,
            open=sgt_day_df["open"], high=sgt_day_df["high"],
            low=sgt_day_df["low"],   close=sgt_day_df["close"],
            name=symbol,
            increasing_line_color=GREEN, decreasing_line_color=RED,
            increasing_fillcolor=GREEN,  decreasing_fillcolor=RED,
            line=dict(width=1), whiskerwidth=0.4, showlegend=False,
        ), row=1, col=1)

        # Row 2: Volume — SGT index
        vcols = ["rgba(5,150,105,0.5)" if sgt_day_df["close"].iloc[i] >= sgt_day_df["open"].iloc[i]
                 else "rgba(220,38,38,0.5)" for i in range(len(sgt_day_df))]
        fig.add_trace(go.Bar(
            x=sgt_day_df.index, y=sgt_day_df["volume"],
            marker_color=vcols, showlegend=False,
        ), row=2, col=1)

        # Row 3: ATR ratio — green above threshold, red below — SGT index
        if not sgt_atr_ratio.empty:
            # Soft red wash in the suppression zone
            fig.add_hrect(y0=0, y1=ATR_SUPPRESS_MULTIPLIER,
                          fillcolor="rgba(220,38,38,0.06)", line_width=0, row=3, col=1)
            xs  = sgt_atr_ratio.index.tolist()
            ys  = sgt_atr_ratio.values.tolist()
            ax, ay, bx, by = [], [], [], []
            for x, y in zip(xs, ys):
                if y >= ATR_SUPPRESS_MULTIPLIER:
                    ax.append(x); ay.append(y); bx.append(x); by.append(None)
                else:
                    bx.append(x); by.append(y); ax.append(x); ay.append(None)
            fig.add_trace(go.Scatter(x=ax, y=ay, mode="lines", connectgaps=False,
                                     name="ATR (healthy)", showlegend=False,
                                     line=dict(color=GREEN, width=2.5),
                                     fill="tozeroy", fillcolor="rgba(5,150,105,0.10)"),
                          row=3, col=1)
            fig.add_trace(go.Scatter(x=bx, y=by, mode="lines", connectgaps=False,
                                     name="ATR (suppressed)", showlegend=False,
                                     line=dict(color=RED, width=2.5),
                                     fill="tozeroy", fillcolor="rgba(220,38,38,0.12)"),
                          row=3, col=1)
            # Threshold line — use paper-ref annotation so it never clips
            fig.add_hline(
                y=ATR_SUPPRESS_MULTIPLIER,
                line=dict(color="#B91C1C", width=2.0, dash="dash"),
                row=3, col=1,
            )
            # ATR label as a fixed annotation using paper coordinates (never clips)
            fig.add_annotation(
                xref="paper", yref="y3",
                x=0.01, y=ATR_SUPPRESS_MULTIPLIER,
                text=f" Suppress ({ATR_SUPPRESS_MULTIPLIER:.0%})",
                showarrow=False,
                font=dict(size=9, color="#B91C1C", family="Inter, sans-serif"),
                bgcolor="rgba(255,255,255,0.9)",
                bordercolor="#B91C1C",
                borderwidth=1,
                borderpad=3,
                xanchor="left",
                yanchor="bottom",
            )
            # ATR avg reference line
            fig.add_hline(
                y=1.0,
                line=dict(color="#94A3B8", width=1.0, dash="dot"),
                row=3, col=1,
            )
            fig.add_annotation(
                xref="paper", yref="y3",
                x=0.01, y=1.0,
                text=" avg (1.0)",
                showarrow=False,
                font=dict(size=8, color="#64748B"),
                bgcolor="rgba(255,255,255,0.85)",
                borderpad=2,
                xanchor="left",
                yanchor="bottom",
            )

        # Kill zone bands — convert start/end to SGT for vrect placement
        for sig in day_signals:
            is_s  = sig["suppress"]
            zc    = get_zone_color(sig["zone"])
            fp    = "rgba(220,38,38,0.09)"  if is_s else "rgba(5,150,105,0.07)"
            fv    = "rgba(220,38,38,0.16)"  if is_s else "rgba(5,150,105,0.13)"
            fa    = "rgba(220,38,38,0.20)"  if is_s else "rgba(5,150,105,0.17)"
            lc    = "rgba(220,38,38,0.65)"  if is_s else "rgba(5,150,105,0.65)"
            x0s   = sig["start_dt"].astimezone(SGT)
            x1s   = sig["end_dt"].astimezone(SGT)
            # Plain text label — no HTML, Plotly vrect doesn't render tags
            zone_lbl = f"{sig['zone']}  {x0s.strftime('%H:%M')}-{x1s.strftime('%H:%M')}"

            fig.add_vrect(x0=x0s, x1=x1s,
                          fillcolor=fp, line=dict(color=lc, width=1.5),
                          annotation_text=zone_lbl,
                          annotation_position="top left",
                          annotation_font=dict(size=9, color=zc, family="Inter, sans-serif"),
                          annotation_bgcolor="rgba(255,255,255,0.85)",
                          layer="below", row=1, col=1)
            fig.add_vrect(x0=x0s, x1=x1s, fillcolor=fv,
                          line=dict(color=lc, width=1.5), layer="below", row=2, col=1)
            fig.add_vrect(x0=x0s, x1=x1s, fillcolor=fa,
                          line=dict(color=lc, width=1.2), layer="below", row=3, col=1)

        # Selected signal: bright border + callout arrow
        if sel:
            is_s_sel  = sel["suppress"]
            sf        = "rgba(220,38,38,0.18)"  if is_s_sel else "rgba(5,150,105,0.16)"
            sl        = RED if is_s_sel else GREEN
            ann_c     = RED if is_s_sel else GREEN
            atr_r     = sel["atr"]["ratio"]
            sel_x0    = sel["start_dt"].astimezone(SGT)
            sel_x1    = sel["end_dt"].astimezone(SGT)
            ann_txt   = (f"<b>{sel['zone']}</b>  {'SUPPRESSED' if is_s_sel else 'TRADE'}"
                         + (f"<br>ATR {atr_r:.0%} of avg" if atr_r else "")
                         + (f"<br>{'  ·  '.join(sel['suppressed_by'])}" if sel["suppressed_by"] else ""))
            for r in [1, 2, 3]:
                fig.add_vrect(x0=sel_x0, x1=sel_x1,
                              fillcolor=sf, line=dict(color=sl, width=2.5),
                              layer="above", row=r, col=1)
            mid_t = sel_x0 + (sel_x1 - sel_x0) / 2
            fig.add_annotation(
                x=mid_t, y=float(sgt_day_df["high"].max()),
                text=ann_txt, showarrow=True,
                arrowhead=2, arrowwidth=1.5, arrowcolor=ann_c,
                ax=0, ay=-40,
                font=dict(size=9, color=TEXT),
                bgcolor=SURFACE, bordercolor=ann_c,
                borderwidth=1.5, borderpad=5,
            )

        # ── Verdict badge — top-left corner of price pane (paper coordinates) ──
        # Always visible regardless of selected zone. Shows overall day verdict
        # for the inspected signal, or a summary if no signal selected.
        if sel:
            v_is_supp   = sel["suppress"]
            v_text      = "NOT WORTH TRADING" if v_is_supp else "WORTH TRADING"
            v_bg        = "rgba(220,38,38,0.92)"  if v_is_supp else "rgba(5,150,105,0.92)"
            v_reasons   = " · ".join(sel["suppressed_by"]) if v_is_supp and sel["suppressed_by"] else ""
            badge_text  = f"<b>{v_text}</b>" + (f"<br><span style='font-size:8px;'>{v_reasons}</span>" if v_reasons else "")
        elif day_signals:
            n_ok    = sum(1 for s in day_signals if not s["suppress"])
            n_bad   = sum(1 for s in day_signals if s["suppress"])
            v_bg    = "rgba(5,150,105,0.88)" if n_ok > n_bad else "rgba(220,38,38,0.88)"
            badge_text = f"<b>{n_ok} CLEAN · {n_bad} SUPPRESSED</b>"
        else:
            v_bg       = "rgba(100,116,139,0.88)"
            badge_text = "<b>NO KILL ZONES</b>"

        fig.add_annotation(
            xref="paper", yref="paper",
            x=0.01, y=0.99,
            text=badge_text,
            showarrow=False,
            font=dict(size=10, color="white"),
            bgcolor=v_bg,
            bordercolor="rgba(255,255,255,0.3)",
            borderwidth=1,
            borderpad=6,
            align="left",
            xanchor="left", yanchor="top",
        )

        # Layout
        fig.update_layout(
            xaxis_rangeslider_visible=False, height=580,
            plot_bgcolor=SURFACE, paper_bgcolor=BG,
            font=dict(color=TEXT, family="Inter, sans-serif", size=11),
            legend=dict(bgcolor=SURFACE, font=dict(size=10, color=MUTED),
                        orientation="h", y=-0.06, x=0,
                        bordercolor=BORDER, borderwidth=1),
            margin=dict(l=0, r=80, t=0, b=0),
            hovermode="x unified",
            hoverlabel=dict(bgcolor=SURFACE, bordercolor=BORDER,
                            font=dict(color=TEXT, size=11)),
        )
        x_sty = dict(gridcolor="#F1F5F9", gridwidth=1, zeroline=False,
                     tickfont=dict(color=MUTED, size=10), tickformat="%H:%M",
                     showgrid=True, linecolor=BORDER, linewidth=1)
        y_sty = dict(gridcolor="#F1F5F9", gridwidth=1, zeroline=False,
                     tickfont=dict(color=MUTED, size=10), side="right",
                     linecolor=BORDER)
        fig.update_xaxes(**x_sty)
        fig.update_yaxes(**y_sty)
        fig.update_yaxes(title_text="Price",     title_font=dict(size=9, color=MUTED), row=1, col=1)
        fig.update_yaxes(title_text="Volume",    title_font=dict(size=9, color=MUTED), row=2, col=1)
        fig.update_yaxes(title_text="ATR Ratio", title_font=dict(size=9, color=MUTED),
                         rangemode="tozero", row=3, col=1)
        fig.update_layout(shapes=[
            dict(type="line", xref="paper", yref="paper", x0=0, x1=1, y0=0.42, y1=0.42,
                 line=dict(color=BORDER, width=1.5)),
            dict(type="line", xref="paper", yref="paper", x0=0, x1=1, y0=0.28, y1=0.28,
                 line=dict(color=BORDER, width=1.5)),
        ])
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

# ── Detail panel ──────────────────────────────────────────────────────────────
with detail_col:
    if sel:
        is_s       = sel["suppress"]
        move_color = GREEN if sel["move_pct"] >= 0 else RED
        atr_ratio  = sel["atr"]["ratio"]
        atr_cur    = sel["atr"]["current"]
        atr_pass   = atr_ratio is None or atr_ratio >= ATR_SUPPRESS_MULTIPLIER
        atr_det    = f"{atr_cur:.4f} · {atr_ratio:.0%} of avg" if atr_ratio else "Insufficient data"
        earn_pass  = "earnings" not in sel["suppressed_by"]
        earn_det   = next((r for r in sel["reasons"] if "Earnings" in r), "None within 3 days")
        inst       = supp_ctx.get("inst_pct")
        inst_pass  = "institutional" not in sel["suppressed_by"]
        inst_det   = (f"{inst:.1%} owned (threshold ≥{MKT_T['inst_ownership_min']:.0%})"
                      if inst else "Unavailable")
        si         = supp_ctx.get("short_float")
        si_pass    = "short_interest" not in sel["suppressed_by"]
        si_det     = (f"{si:.1%} short (threshold ≤{MKT_T['short_interest_max']:.0%})"
                      if si else "Unavailable")

        checks = [
            ("Volatility",     atr_pass,  atr_det),
            ("Earnings",       earn_pass, earn_det),
            ("Institutions",   inst_pass, inst_det),
            ("Short Interest", si_pass,   si_det),
        ]

        # Render each check as a Streamlit metric-style block for reliable display
        v_label = "Suppressed" if is_s else "Trade Signal"
        v_color = RED if is_s else GREEN
        v_bg    = f"rgba(220,38,38,0.08)" if is_s else "rgba(5,150,105,0.08)"
        v_bdr   = f"rgba(220,38,38,0.3)"  if is_s else "rgba(5,150,105,0.3)"

        st.markdown(f"""
        <div style="padding:10px 12px 0 12px;">
            <div style="font-size:0.92rem;font-weight:700;color:{TEXT};margin-bottom:2px;">{sel['zone']}</div>
            <div style="font-size:0.7rem;color:{MUTED};margin-bottom:8px;">
                {sel['start_dt'].astimezone(SGT).strftime('%H:%M')} – {sel['end_dt'].astimezone(SGT).strftime('%H:%M')} SGT
                &nbsp;·&nbsp; {sel['start_dt'].astimezone(SGT).strftime('%b %d')}
            </div>
            <div style="display:inline-block;font-size:0.68rem;font-weight:700;letter-spacing:0.06em;
                        text-transform:uppercase;padding:3px 10px;border-radius:3px;
                        color:{v_color};background:{v_bg};border:1px solid {v_bdr};
                        margin-bottom:10px;">{v_label}</div>
            <div style="display:flex;gap:12px;margin-bottom:12px;">
                <div><div style="font-size:0.6rem;text-transform:uppercase;letter-spacing:0.07em;color:{MUTED};">Open</div>
                     <div style="font-weight:600;font-size:0.82rem;">{CUR}{sel['open']:,.2f}</div></div>
                <div><div style="font-size:0.6rem;text-transform:uppercase;letter-spacing:0.07em;color:{MUTED};">Close</div>
                     <div style="font-weight:600;font-size:0.82rem;">{CUR}{sel['close']:,.2f}</div></div>
                <div><div style="font-size:0.6rem;text-transform:uppercase;letter-spacing:0.07em;color:{MUTED};">Move</div>
                     <div style="font-weight:600;font-size:0.82rem;color:{move_color};">{sel['move_pct']:+.2f}%</div></div>
            </div>
            <div style="font-size:0.63rem;font-weight:700;text-transform:uppercase;letter-spacing:0.09em;
                        color:{MUTED};border-top:1px solid {BORDER};padding-top:8px;margin-bottom:6px;">
                Suppression Checks
            </div>
        </div>""", unsafe_allow_html=True)

        for lbl, passed, det in checks:
            icon_color = GREEN if passed else RED
            icon       = "✓" if passed else "✗"
            lbl_color  = TEXT if passed else RED
            st.markdown(f"""
            <div style="display:flex;align-items:flex-start;gap:8px;
                        padding:5px 12px;border-bottom:1px solid {BORDER};">
                <span style="color:{icon_color};font-weight:700;font-size:0.95rem;
                             line-height:1.3;flex-shrink:0;">{icon}</span>
                <div>
                    <div style="font-size:0.78rem;font-weight:600;color:{lbl_color};
                                line-height:1.3;">{lbl}</div>
                    <div style="font-size:0.68rem;color:{MUTED};margin-top:1px;
                                line-height:1.4;">{det}</div>
                </div>
            </div>""", unsafe_allow_html=True)
    elif day_signals:
        st.markdown(f"<div style='color:{MUTED};font-size:0.77rem;padding:1rem 0.5rem;'>Select a kill zone above.</div>",
                    unsafe_allow_html=True)
    else:
        st.markdown(f"<div style='color:{MUTED};font-size:0.77rem;padding:1rem 0.5rem;'>No kill zones on this date.</div>",
                    unsafe_allow_html=True)

# ── Full log ──────────────────────────────────────────────────────────────────
with st.expander("Full signal log"):
    if signals:
        rows = [{"Date": s["start_dt"].strftime("%Y-%m-%d"),
                 "Time (ET)": f"{s['start_dt'].strftime('%H:%M')}–{s['end_dt'].strftime('%H:%M')}",
                 "Zone": s["zone"], "Verdict": "SUPPRESSED" if s["suppress"] else "TRADE",
                 "Open": s["open"], "Close": s["close"], "Move %": s["move_pct"],
                 "ATR": s["atr"].get("current"), "ATR Ratio": s["atr"]["ratio"],
                 "Suppressed By": ", ".join(s["suppressed_by"]) if s["suppress"] else "",
                 "Detail": "; ".join(s["reasons"]) if s["reasons"] else ""}
                for s in signals]
        tdf = pd.DataFrame(rows)
        st.dataframe(tdf, use_container_width=True, hide_index=True,
                     column_config={
                         "Move %":    st.column_config.NumberColumn(format="%.2f%%"),
                         "ATR":       st.column_config.NumberColumn(format="%.4f"),
                         "ATR Ratio": st.column_config.NumberColumn(format="%.0%"),
                     })
        st.download_button("Download CSV", data=tdf.to_csv(index=False),
                           file_name=f"{symbol}_kill_zones_{days}d.csv", mime="text/csv")

# ── Auto-refresh ──────────────────────────────────────────────────────────────
if auto_refresh:
    ph = st.empty()
    for remaining in range(60, 0, -1):
        ph.markdown(
            f"<div style='text-align:right;font-size:0.67rem;color:{MUTED};padding:3px 0;'>"
            f"Refreshing in {remaining}s</div>",
            unsafe_allow_html=True)
        time.sleep(1)
    if "kz_data" in st.session_state:
        del st.session_state["kz_data"]
    st.rerun()

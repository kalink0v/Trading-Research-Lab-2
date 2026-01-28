"""
Streamlit UI for Trading Strategy Backtesting
Allows visualization and parameter adjustment for trading strategy analysis
"""
import streamlit as st
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from pathlib import Path
import sys
from datetime import datetime

# Add parent directories to path
BASE_DIR = Path(__file__).parent.parent
sys.path.insert(0, str(BASE_DIR))

# Import functions (lazy-load IB imports to avoid event loop issues)
# Force reload to pick up changes during development
import importlib
import ib.trades_report
importlib.reload(ib.trades_report)
from ib.trades_report import compute_exit_flags
from analysis.stats import compute_trade_flags, compute_daily_stats

# =========================
# CONFIG
# =========================
DATA_DIR = BASE_DIR / "data" / "processed"
RAW_DIR = BASE_DIR / "data" / "raw"
INPUTS_DIR = BASE_DIR / "inputs"
ALERTS_FILE = INPUTS_DIR / "alerts.csv"

# Default file paths
DEFAULT_METRICS_FILE = DATA_DIR / "metrics_20260122_152126.csv"
DEFAULT_TRADES_FILE = DATA_DIR / "trades_detailed.csv"

# =========================
# HELPER FUNCTIONS
# =========================

def get_latest_metrics_file():
    """Get the most recent metrics file"""
    metrics_files = list(DATA_DIR.glob("metrics_*.csv"))
    if not metrics_files:
        return None
    return max(metrics_files, key=lambda x: x.stat().st_mtime)


def load_alerts() -> pd.DataFrame:
    """
    Load alerts from inputs/alerts.csv.
    Columns: date, ticker, alert_price
    """
    if not ALERTS_FILE.exists():
        return pd.DataFrame(columns=["date", "ticker", "alert_price"])
    df = pd.read_csv(ALERTS_FILE)
    return df


def save_alerts(df: pd.DataFrame) -> None:
    """
    Persist alerts back to CSV, sorted by date desc then ticker.
    """
    if not {"date", "ticker", "alert_price"}.issubset(df.columns):
        raise ValueError("alerts DataFrame must contain date, ticker, alert_price columns")
    df_sorted = df.copy()
    # Ensure date is string YYYY-MM-DD for consistency
    df_sorted["date"] = pd.to_datetime(df_sorted["date"]).dt.strftime("%Y-%m-%d")
    df_sorted = df_sorted.sort_values(["date", "ticker"], ascending=[False, True])
    ALERTS_FILE.parent.mkdir(parents=True, exist_ok=True)
    df_sorted.to_csv(ALERTS_FILE, index=False)


def run_ib_pipeline(alerts_path: Path) -> tuple[pd.DataFrame, Path] | tuple[None, None]:
    """
    Run the IB data + metrics pipeline for all alerts in alerts.csv.
    Uses fetch_or_load_bars, so only alerts without existing raw files will hit IB.
    
    Lazy-loads IB imports to avoid event loop issues with Streamlit.

    Returns (metrics_df, output_path) or (None, None) if no alerts.
    """
    # Lazy import IB modules to avoid event loop issues on module load
    import asyncio
    import threading
    
    # Ensure we have an event loop in this thread (needed for ib_insync)
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            raise RuntimeError("Loop is closed")
    except RuntimeError:
        # Create new event loop for this thread
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    # Now import IB modules (they will use the event loop we just set up)
    from ib.ib_data_fetcher import fetch_alerts, fetch_or_load_bars, disconnect_ib
    from ib.metrics_calculator import process_alerts
    
    try:
        alerts = fetch_alerts(str(alerts_path))
        if not alerts:
            return None, None

        metrics_df = process_alerts(alerts, fetch_or_load_bars)

        # Save timestamped metrics file (same pattern as ib/main.py)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        out_path = DATA_DIR / f"metrics_{timestamp}.csv"
        metrics_df.to_csv(out_path, index=False)

        return metrics_df, out_path
    finally:
        # Always disconnect IB to clean up
        try:
            disconnect_ib()
        except:
            pass  # Ignore errors if not connected

@st.cache_data(show_spinner=False)
def list_raw_files() -> pd.DataFrame:
    """
    Returns DataFrame with columns: ticker, date, path
    Based on filenames like: TICKER_YYYY-MM-DD.csv
    """
    rows = []
    if not RAW_DIR.exists():
        return pd.DataFrame(columns=["ticker", "date", "path"])

    for p in RAW_DIR.glob("*.csv"):
        name = p.stem  # e.g., IVF_2026-01-20
        if "_" not in name:
            continue
        ticker, date_str = name.split("_", 1)
        # basic validation
        if not ticker or not date_str:
            continue
        rows.append({"ticker": ticker.upper(), "date": date_str, "path": str(p)})

    df = pd.DataFrame(rows)
    if df.empty:
        return df
    return df.sort_values(["ticker", "date"], ascending=[True, False]).reset_index(drop=True)

@st.cache_data(show_spinner=False)
def load_raw_bars(raw_path: str) -> pd.DataFrame:
    """
    Load raw OHLCV bars saved by the IB fetcher.
    Expected columns: date, open, high, low, close, volume, average, barCount
    """
    df = pd.read_csv(raw_path)
    if "date" in df.columns:
        df["date"] = pd.to_datetime(df["date"], errors="coerce")
    for c in ["open", "high", "low", "close", "volume"]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    return df.dropna(subset=["date"])

def recalculate_trades(metrics_df, stop_loss_pct, position_value, profit_target_pct=None, min_liquidity_ratio=10.0):
    """Recalculate trades with new parameters"""
    import math
    
    # Recalculate shares based on position value
    metrics_df = metrics_df.copy()
    
    # Calculate shares (round up to ensure we use at least the position value)
    metrics_df['shares'] = (position_value / metrics_df['alert_price']).apply(
        lambda x: math.ceil(x) if pd.notna(x) and x > 0 else 0
    )
    
    # Recalculate P/L columns with new shares (for short positions: entry - exit)
    pl_mappings = {
        'premarket_high_pl': 'premarket_high',
        'premarket_low_pl': 'premarket_low',
        'open_pl': 'open',
        'high_pl': 'high',
        'low_pl': 'low',
        'close_pl': 'close'
    }
    
    for pl_col, price_col in pl_mappings.items():
        if price_col in metrics_df.columns:
            # For short trades: P/L = (alert_price - exit_price) * shares
            metrics_df[pl_col] = (metrics_df['alert_price'] - metrics_df[price_col]) * metrics_df['shares']
    
    # Compute exit flags with new stop loss and liquidity ratio
    trades_df = compute_exit_flags(metrics_df, stop_loss_pct, profit_target_pct, min_liquidity_ratio)
    
    return trades_df

def create_visualizations(trades_df, daily_stats_df):
    """Create all visualizations"""
    charts = {}
    
    # 1. Cumulative PnL
    trades_sorted = trades_df.sort_values("date").copy()
    trades_sorted["cumulative_pl"] = trades_sorted["exit_pl"].cumsum()
    
    fig_cumulative = px.line(
        trades_sorted,
        x="date",
        y="cumulative_pl",
        title="Cumulative PnL / Equity Curve",
        labels={"cumulative_pl": "Cumulative PnL ($)", "date": "Date"}
    )
    fig_cumulative.update_traces(line_color='purple', marker=dict(size=4))
    charts['cumulative'] = fig_cumulative
    
    # 2. Daily Net PnL
    fig_daily_net = px.bar(
        daily_stats_df,
        x="date",
        y="net_pl",
        title="Daily Net PnL",
        labels={"net_pl": "Net PnL ($)", "date": "Date"},
        color="net_pl",
        color_continuous_scale=["red", "white", "green"]
    )
    charts['daily_net'] = fig_daily_net
    
    # 3. Win vs Loss Count
    daily_melted = daily_stats_df.melt(
        id_vars="date",
        value_vars=["num_wins", "num_losses"],
        var_name="type",
        value_name="count"
    )
    daily_melted['type'] = daily_melted['type'].str.replace('num_', '').str.title()
    
    fig_wins_losses = px.bar(
        daily_melted,
        x="date",
        y="count",
        color="type",
        title="Daily Wins vs Losses",
        labels={"count": "Number of Trades", "date": "Date"},
        color_discrete_map={"Wins": "green", "Losses": "red"}
    )
    charts['wins_losses'] = fig_wins_losses
    
    # 4. Average Winner vs Average Loser
    fig_avg = go.Figure()
    fig_avg.add_trace(go.Scatter(
        x=daily_stats_df["date"],
        y=daily_stats_df["avg_win"],
        mode='lines+markers',
        name='Avg Winner ($)',
        line=dict(color='green', width=2)
    ))
    fig_avg.add_trace(go.Scatter(
        x=daily_stats_df["date"],
        y=daily_stats_df["avg_loss"],
        mode='lines+markers',
        name='Avg Loser ($)',
        line=dict(color='red', width=2)
    ))
    fig_avg.update_layout(
        title="Average Winner vs Average Loser per Day",
        xaxis_title="Date",
        yaxis_title="$ Amount",
        hovermode='x unified'
    )
    charts['avg_win_loss'] = fig_avg
    
    # 5. Individual Trade PnL Scatter
    trades_df['is_win'] = trades_df['exit_pl'] > 0
    fig_scatter = px.scatter(
        trades_df,
        x="date",
        y="exit_pl",
        color="is_win",
        hover_data=["ticker", "alert_price", "exit_price", "exit_reason", "shares"],
        title="Individual Trade PnL",
        labels={"exit_pl": "Trade PnL ($)", "date": "Date", "is_win": "Win"},
        color_discrete_map={True: "green", False: "red"}
    )
    charts['scatter'] = fig_scatter
    
    # 6. Exit Reason Distribution
    exit_counts = trades_df['exit_reason'].value_counts()
    fig_exit = px.pie(
        values=exit_counts.values,
        names=exit_counts.index,
        title="Exit Reason Distribution"
    )
    charts['exit_reason'] = fig_exit
    
    # 7. Stop Loss vs Profit Target vs Close Percentage
    if 'stop_loss_hits' in daily_stats_df.columns:
        daily_stats_df['stop_loss_pct'] = (daily_stats_df['stop_loss_hits'] / daily_stats_df['num_trades'] * 100).fillna(0)
        daily_stats_df['close_pct'] = (daily_stats_df['day_close_hits'] / daily_stats_df['num_trades'] * 100).fillna(0)
        
        # Calculate profit target hits percentage
        if 'profit_target_hits' in daily_stats_df.columns:
            daily_stats_df['profit_target_pct'] = (daily_stats_df['profit_target_hits'] / daily_stats_df['num_trades'] * 100).fillna(0)
        else:
            # Calculate from trades_df if not in daily_stats
            if 'hit_profit_target' in trades_df.columns:
                profit_target_by_date = trades_df.groupby(trades_df['date'].dt.date)['hit_profit_target'].sum()
                daily_stats_df['profit_target_hits'] = daily_stats_df['date'].dt.date.map(profit_target_by_date).fillna(0)
                daily_stats_df['profit_target_pct'] = (daily_stats_df['profit_target_hits'] / daily_stats_df['num_trades'] * 100).fillna(0)
            else:
                daily_stats_df['profit_target_pct'] = 0
        
        fig_stop = go.Figure()
        fig_stop.add_trace(go.Bar(
            x=daily_stats_df["date"],
            y=daily_stats_df["stop_loss_pct"],
            name='Stop-loss %',
            marker_color='red'
        ))
        fig_stop.add_trace(go.Bar(
            x=daily_stats_df["date"],
            y=daily_stats_df["profit_target_pct"],
            name='Profit Target Hit %',
            marker_color='green',
            opacity=0.8
        ))
        fig_stop.add_trace(go.Bar(
            x=daily_stats_df["date"],
            y=daily_stats_df["close_pct"],
            name='Closed at day-end %',
            marker_color='blue',
            opacity=0.7
        ))
        fig_stop.update_layout(
            title="Percent of Trades: Stop-loss vs Profit Target vs Closing at Day-end",
            xaxis_title="Date",
            yaxis_title="Percent (%)",
            barmode='group'
        )
        charts['stop_close'] = fig_stop
    
    return charts

# =========================
# STREAMLIT APP
# =========================

st.set_page_config(
    page_title="Trading Strategy Backtesting",
    page_icon="📈",
    layout="wide"
)

st.title("📈 Trading Strategy Backtesting Dashboard")

# =========================
# Alerts Management
# =========================

st.header("📝 Alerts (inputs/alerts.csv)")

alerts_df = load_alerts()

if alerts_df.empty:
    st.info("No alerts found yet. Use the form below to add new alerts.")
else:
    st.dataframe(
        alerts_df.sort_values(["date", "ticker"], ascending=[False, True]),
        use_container_width=True,
        hide_index=True,
    )

with st.expander("Add new alert"):
    with st.form("add_alert_form", clear_on_submit=True):
        col_a1, col_a2, col_a3 = st.columns(3)
        with col_a1:
            new_date = st.date_input("Date", datetime.today())
        with col_a2:
            new_ticker = st.text_input("Ticker", placeholder="e.g. IVF").upper().strip()
        with col_a3:
            new_price = st.number_input("Alert Price ($)", min_value=0.0, step=0.01)

        submitted = st.form_submit_button("Add Alert")

        if submitted:
            errors = []
            if not new_ticker:
                errors.append("Ticker is required.")
            if new_price <= 0:
                errors.append("Alert price must be > 0.")

            if errors:
                for e in errors:
                    st.error(e)
            else:
                date_str = new_date.strftime("%Y-%m-%d")
                df = alerts_df.copy()
                # Avoid exact duplicates
                duplicate = df[
                    (df["date"] == date_str)
                    & (df["ticker"].str.upper() == new_ticker)
                    & (df["alert_price"] == new_price)
                ]
                if not duplicate.empty:
                    st.warning(f"Alert for {new_ticker} on {date_str} at ${new_price:.2f} already exists.")
                else:
                    new_row = pd.DataFrame(
                        {"date": [date_str], "ticker": [new_ticker], "alert_price": [new_price]}
                    )
                    df = pd.concat([df, new_row], ignore_index=True)
                    save_alerts(df)
                    st.success(f"Added alert: {date_str} | {new_ticker} @ ${new_price:.2f}")
                    # Refresh alerts_df for this session
                    alerts_df = df

# Sidebar for settings
st.sidebar.header("⚙️ Settings")

# Load metrics file (session, upload, or latest on disk)
metrics_df = None

if "metrics_df" in st.session_state:
    metrics_df = st.session_state["metrics_df"]
else:
    metrics_file = st.sidebar.file_uploader(
        "Upload Metrics CSV",
        type=['csv'],
        help="Upload a metrics CSV file or use the latest from data/processed"
    )

    if metrics_file:
        metrics_df = pd.read_csv(metrics_file)
        metrics_df["date"] = pd.to_datetime(metrics_df["date"])
    else:
        # Try to load latest metrics file
        latest_file = get_latest_metrics_file()
        if latest_file and latest_file.exists():
            metrics_df = pd.read_csv(latest_file)
            metrics_df["date"] = pd.to_datetime(metrics_df["date"])
            st.sidebar.success(f"Loaded: {latest_file.name}")
        else:
            st.error("No metrics file found. Please upload one or run the data pipeline first.")
            st.stop()

# IB pipeline controls
st.sidebar.subheader("⚡ IB Data Pipeline")

if st.sidebar.button("Run IB pipeline for all alerts (new data only)"):
    with st.spinner("Running IB pipeline via IB Gateway (only new alerts will hit IB)..."):
        try:
            new_metrics_df, out_path = run_ib_pipeline(ALERTS_FILE)
        except Exception as e:
            st.sidebar.error(f"Pipeline failed: {e}")
        else:
            if new_metrics_df is None:
                st.sidebar.warning("No alerts found in alerts.csv.")
            else:
                new_metrics_df["date"] = pd.to_datetime(new_metrics_df["date"])
                st.session_state["metrics_df"] = new_metrics_df
                metrics_df = new_metrics_df
                st.sidebar.success(f"Pipeline complete. Saved: {out_path.name}")

# Settings controls
st.sidebar.subheader("Trading Parameters")

stop_loss_pct = st.sidebar.number_input(
    "Stop Loss Percentage (%)",
    min_value=0.0,
    max_value=1000.0,
    value=200.0,
    step=1.0,
    help="Percentage move against short position to trigger stop loss"
)

position_value = st.sidebar.number_input(
    "Position Value ($)",
    min_value=1.0,
    max_value=100000.0,
    value=500.0,
    step=50.0,
    help="Dollar value per position"
)

use_profit_target = st.sidebar.checkbox("Use Profit Target", value=False)
profit_target_pct = None
if use_profit_target:
    profit_target_pct = st.sidebar.number_input(
        "Profit Target Percentage (%)",
        min_value=0.0,
        max_value=100.0,
        value=35.0,
        step=1.0,
        help="Percentage profit target for taking profits"
    )

# Liquidity settings
st.sidebar.subheader("Liquidity Filter")
min_liquidity_ratio = st.sidebar.number_input(
    "Min Liquidity Ratio",
    min_value=1.0,
    max_value=100.0,
    value=10.0,
    step=1.0,
    help="Entry candle volume must be at least this multiple of position shares for a valid trade"
)

filter_by_liquidity = st.sidebar.checkbox(
    "Only show trades with sufficient liquidity",
    value=False,
    help="Filter out trades where entry candle volume < min liquidity ratio × shares"
)

# Recalculate button
recalculate = st.sidebar.button("🔄 Recalculate Trades", type="primary")

# Main content
if recalculate or 'trades_df' not in st.session_state:
    with st.spinner("Recalculating trades with new parameters..."):
        trades_df = recalculate_trades(metrics_df, stop_loss_pct, position_value, profit_target_pct, min_liquidity_ratio)
        st.session_state['trades_df'] = trades_df
        st.session_state['stop_loss_pct'] = stop_loss_pct
        st.session_state['position_value'] = position_value
        st.session_state['profit_target_pct'] = profit_target_pct
        st.session_state['min_liquidity_ratio'] = min_liquidity_ratio

trades_df = st.session_state.get('trades_df', recalculate_trades(metrics_df, stop_loss_pct, position_value, profit_target_pct, min_liquidity_ratio))

# Apply liquidity filter if enabled
if filter_by_liquidity:
    trades_df_filtered = trades_df[trades_df['sufficient_liquidity'] == True].copy()
else:
    trades_df_filtered = trades_df.copy()

# Use filtered dataframe for display
trades_df = trades_df_filtered

# Compute daily stats
trades_df_with_flags = compute_trade_flags(trades_df)
daily_stats_df = compute_daily_stats(trades_df_with_flags)

# Add stop loss hits to daily stats
if len(daily_stats_df) > 0:
    # Ensure date column is datetime
    if 'date' in daily_stats_df.columns:
        daily_stats_df['date'] = pd.to_datetime(daily_stats_df['date'])
    
    # Group by date and count exit reasons
    exit_reason_counts = trades_df_with_flags.groupby(trades_df_with_flags['date'].dt.date)['exit_reason'].value_counts().unstack(fill_value=0)
    
    if 'stop_loss' in exit_reason_counts.columns:
        daily_stats_df['stop_loss_hits'] = exit_reason_counts['stop_loss'].values
    else:
        daily_stats_df['stop_loss_hits'] = 0
    
    if 'profit_target' in exit_reason_counts.columns:
        daily_stats_df['profit_target_hits'] = exit_reason_counts['profit_target'].values
    else:
        daily_stats_df['profit_target_hits'] = 0
    
    if 'close' in exit_reason_counts.columns:
        daily_stats_df['day_close_hits'] = exit_reason_counts['close'].values
    else:
        daily_stats_df['day_close_hits'] = 0
else:
    daily_stats_df['stop_loss_hits'] = 0
    daily_stats_df['profit_target_hits'] = 0
    daily_stats_df['day_close_hits'] = 0

# Summary statistics
st.header("📊 Summary Statistics")

col1, col2, col3, col4, col5 = st.columns(5)

total_trades = len(trades_df)
total_wins = (trades_df['exit_pl'] > 0).sum()
total_losses = (trades_df['exit_pl'] < 0).sum()
win_rate = (total_wins / total_trades * 100) if total_trades > 0 else 0
total_pl = trades_df['exit_pl'].sum()

col1.metric("Total Trades", f"{total_trades:,}")
col2.metric("Wins", f"{total_wins:,}", f"{win_rate:.1f}%")
col3.metric("Losses", f"{total_losses:,}")
col4.metric("Total P&L", f"${total_pl:,.2f}", f"{total_pl/total_trades:.2f}" if total_trades > 0 else "0")
col5.metric("Stop Loss Hits", f"{(trades_df['exit_reason'] == 'stop_loss').sum():,}")

# Detailed metrics
if total_wins > 0 and total_losses > 0:
    avg_win = trades_df[trades_df['exit_pl'] > 0]['exit_pl'].mean()
    avg_loss = trades_df[trades_df['exit_pl'] < 0]['exit_pl'].mean()
    # BATS = Batting Average = Win Rate (percentage of trades that are winners)
    bats = (total_wins / total_trades * 100) if total_trades > 0 else 0
    # Win to Loss Ratio = Average Winner / Average Loser
    win_loss_ratio = abs(avg_win / avg_loss) if avg_loss != 0 else 0
    
    st.subheader("Performance Metrics")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Average Winner", f"${avg_win:,.2f}")
    col2.metric("Average Loser", f"${avg_loss:,.2f}")
    col3.metric("BATS (Win Rate)", f"{bats:.1f}%")
    col4.metric("Win to Loss Ratio", f"{win_loss_ratio:.2f}")

# Liquidity metrics
if 'sufficient_liquidity' in trades_df.columns:
    st.subheader("📊 Liquidity Metrics")
    
    # Count trades with/without sufficient liquidity
    trades_with_liquidity_data = trades_df[trades_df['liquidity_ratio'].notna()]
    total_with_data = len(trades_with_liquidity_data)
    
    if total_with_data > 0:
        sufficient_liq_count = (trades_with_liquidity_data['sufficient_liquidity'] == True).sum()
        insufficient_liq_count = (trades_with_liquidity_data['sufficient_liquidity'] == False).sum()
        avg_liquidity_ratio = trades_with_liquidity_data['liquidity_ratio'].mean()
        median_liquidity_ratio = trades_with_liquidity_data['liquidity_ratio'].median()
        
        # Calculate P&L for liquid vs illiquid trades
        liquid_trades = trades_with_liquidity_data[trades_with_liquidity_data['sufficient_liquidity'] == True]
        illiquid_trades = trades_with_liquidity_data[trades_with_liquidity_data['sufficient_liquidity'] == False]
        
        liquid_pl = liquid_trades['exit_pl'].sum() if len(liquid_trades) > 0 else 0
        illiquid_pl = illiquid_trades['exit_pl'].sum() if len(illiquid_trades) > 0 else 0
        
        liquid_win_rate = (liquid_trades['exit_pl'] > 0).mean() * 100 if len(liquid_trades) > 0 else 0
        illiquid_win_rate = (illiquid_trades['exit_pl'] > 0).mean() * 100 if len(illiquid_trades) > 0 else 0
        
        col1, col2, col3, col4, col5 = st.columns(5)
        col1.metric(
            "Sufficient Liquidity", 
            f"{sufficient_liq_count:,}", 
            f"{sufficient_liq_count/total_with_data*100:.1f}%" if total_with_data > 0 else "0%"
        )
        col2.metric(
            "Insufficient Liquidity", 
            f"{insufficient_liq_count:,}",
            f"{insufficient_liq_count/total_with_data*100:.1f}%" if total_with_data > 0 else "0%"
        )
        col3.metric("Avg Liquidity Ratio", f"{avg_liquidity_ratio:.1f}x")
        col4.metric("Median Liquidity Ratio", f"{median_liquidity_ratio:.1f}x")
        col5.metric("Min Required", f"{min_liquidity_ratio:.0f}x")
        
        # Show P&L comparison
        st.markdown("**P&L Comparison by Liquidity:**")
        col1, col2, col3, col4 = st.columns(4)
        col1.metric("Liquid Trades P&L", f"${liquid_pl:,.2f}", f"{len(liquid_trades)} trades")
        col2.metric("Liquid Win Rate", f"{liquid_win_rate:.1f}%")
        col3.metric("Illiquid Trades P&L", f"${illiquid_pl:,.2f}", f"{len(illiquid_trades)} trades")
        col4.metric("Illiquid Win Rate", f"{illiquid_win_rate:.1f}%")
        
        if filter_by_liquidity:
            st.info(f"🔍 Currently filtering: showing only {sufficient_liq_count} trades with sufficient liquidity (≥{min_liquidity_ratio:.0f}x volume)")
    else:
        st.warning("No liquidity data available. Run the IB pipeline to fetch raw bar data with volume.")

# Visualizations
st.header("📈 Visualizations")

charts = create_visualizations(trades_df, daily_stats_df)

# Display charts in tabs
tab1, tab2, tab3, tab4, tab5, tab6, tab7 = st.tabs([
    "Cumulative P&L", "Daily Net P&L", "Wins vs Losses", 
    "Avg Win/Loss", "Trade Scatter", "Exit Reasons", "Stop Loss Analysis"
])

with tab1:
    st.plotly_chart(charts['cumulative'], use_container_width=True)

with tab2:
    st.plotly_chart(charts['daily_net'], use_container_width=True)

with tab3:
    st.plotly_chart(charts['wins_losses'], use_container_width=True)

with tab4:
    st.plotly_chart(charts['avg_win_loss'], use_container_width=True)

with tab5:
    st.plotly_chart(charts['scatter'], use_container_width=True)

with tab6:
    st.plotly_chart(charts['exit_reason'], use_container_width=True)

with tab7:
    if 'stop_close' in charts:
        st.plotly_chart(charts['stop_close'], use_container_width=True)
    else:
        st.info("Stop loss analysis data not available")

# =========================
# PER-TICKER SECTION (RAW BARS + STATS)
# =========================

st.header("📌 Per-Ticker Charts + Stats")

raw_index = list_raw_files()

# Get all unique dates from trades_df
all_dates = sorted(trades_df["date"].dropna().unique(), reverse=True)
all_dates_str = [pd.to_datetime(d).strftime("%Y-%m-%d") for d in all_dates]

if not all_dates_str:
    st.info("No dates available in the current dataset.")
else:
    col_left, col_right = st.columns([1, 2])

    with col_left:
        # Check if a date was selected from the table
        if 'selected_date_from_table' in st.session_state and st.session_state['selected_date_from_table']:
            default_date = st.session_state['selected_date_from_table']
            if default_date in all_dates_str:
                default_date_idx = all_dates_str.index(default_date)
            else:
                default_date_idx = 0
        else:
            default_date_idx = 0
        
        # Date selector comes first
        selected_date = st.selectbox("Date", all_dates_str, index=default_date_idx) if all_dates_str else None
        
        # Filter tickers based on selected date
        if selected_date:
            # Convert selected_date to datetime for comparison
            selected_date_dt = pd.to_datetime(selected_date).date()
            trades_df_date_dt = pd.to_datetime(trades_df["date"]).dt.date
            
            # Get tickers that have trades on the selected date
            tickers_for_date = sorted(
                trades_df.loc[trades_df_date_dt == selected_date_dt, "ticker"]
                .dropna()
                .unique()
                .tolist()
            )
            
            # Also check raw files for additional tickers on this date
            if not raw_index.empty:
                raw_tickers_for_date = raw_index.loc[raw_index["date"] == selected_date, "ticker"].unique().tolist()
                # Combine and deduplicate
                all_tickers_for_date = sorted(list(set(tickers_for_date + raw_tickers_for_date)))
            else:
                all_tickers_for_date = tickers_for_date
            
            if not all_tickers_for_date:
                st.warning(f"No tickers found for date {selected_date}")
                selected_ticker = None
            else:
                # Check if a ticker was selected from the table
                if 'selected_ticker_from_table' in st.session_state and st.session_state['selected_ticker_from_table']:
                    default_ticker = st.session_state['selected_ticker_from_table']
                    if default_ticker in all_tickers_for_date:
                        default_ticker_idx = all_tickers_for_date.index(default_ticker)
                    else:
                        default_ticker_idx = 0
                else:
                    default_ticker_idx = 0
                
                selected_ticker = st.selectbox("Ticker", all_tickers_for_date, index=default_ticker_idx)
        else:
            selected_ticker = None
        
        # Clear the selection state after using it
        if 'selected_ticker_from_table' in st.session_state:
            del st.session_state['selected_ticker_from_table']
        if 'selected_date_from_table' in st.session_state:
            del st.session_state['selected_date_from_table']

        st.caption("Uses `data/raw/TICKER_YYYY-MM-DD.csv` when available.")
        
        # Display alert price and trade details for selected ticker and date
        if selected_date and selected_ticker:
            # Convert dates to comparable format
            trades_df_date_str = pd.to_datetime(trades_df["date"]).dt.strftime("%Y-%m-%d")
            alert_match = trades_df[
                (trades_df["ticker"] == selected_ticker) & 
                (trades_df_date_str == selected_date)
            ]
            if not alert_match.empty:
                trade_row = alert_match.iloc[0]
                
                # Alert Price
                if "alert_price" in trade_row and pd.notna(trade_row["alert_price"]):
                    st.markdown(f"**Alert Price:** ${trade_row['alert_price']:.2f}")
                
                # Exit Price
                if "exit_price" in trade_row and pd.notna(trade_row["exit_price"]):
                    st.markdown(f"**Exit Price:** ${trade_row['exit_price']:.2f}")
                
                # Exit Reason
                if "exit_reason" in trade_row and pd.notna(trade_row["exit_reason"]):
                    exit_reason = trade_row['exit_reason']
                    reason_color = "🔴" if exit_reason == "stop_loss" else ("🟢" if exit_reason == "profit_target" else "🔵")
                    st.markdown(f"**Exit Reason:** {reason_color} {exit_reason}")
                
                # Entry Volume (5min candle)
                if "entry_volume" in trade_row and pd.notna(trade_row["entry_volume"]):
                    entry_vol = int(trade_row['entry_volume'])
                    st.markdown(f"**Entry Candle Volume:** {entry_vol:,}")
                
                # Dollar loss from position to high of day (high_pl is negative for short when price goes up)
                if "high_pl" in trade_row and pd.notna(trade_row["high_pl"]):
                    high_pl = trade_row['high_pl']
                    # For shorts: high_pl is the P/L if exited at high (negative = loss)
                    st.markdown(f"**P/L at High of Day:** ${high_pl:,.2f}")
                
                # Dollar profit from position to low of day (low_pl is positive for short when price goes down)
                if "low_pl" in trade_row and pd.notna(trade_row["low_pl"]):
                    low_pl = trade_row['low_pl']
                    # For shorts: low_pl is the P/L if exited at low (positive = profit)
                    st.markdown(f"**P/L at Low of Day:** ${low_pl:,.2f}")
                
                # Exit P/L (realized profit/loss)
                if "exit_pl" in trade_row and pd.notna(trade_row["exit_pl"]):
                    exit_pl = trade_row['exit_pl']
                    pl_color = "🟢" if exit_pl > 0 else ("🔴" if exit_pl < 0 else "⚪")
                    st.markdown(f"**Exit P/L:** {pl_color} ${exit_pl:,.2f}")

    # Per-ticker stats (from trades_df)
    if selected_ticker:
        ticker_trades = trades_df.loc[trades_df["ticker"] == selected_ticker].copy()
        ticker_trades["exit_pl"] = pd.to_numeric(ticker_trades["exit_pl"], errors="coerce")
    else:
        ticker_trades = pd.DataFrame()

    total_t = len(ticker_trades)
    wins_t = int((ticker_trades["exit_pl"] > 0).sum())
    losses_t = int((ticker_trades["exit_pl"] < 0).sum())
    win_rate_t = (wins_t / total_t * 100) if total_t else 0.0
    total_pl_t = float(ticker_trades["exit_pl"].sum()) if total_t else 0.0
    avg_win_t = float(ticker_trades.loc[ticker_trades["exit_pl"] > 0, "exit_pl"].mean()) if wins_t else 0.0
    avg_loss_t = float(ticker_trades.loc[ticker_trades["exit_pl"] < 0, "exit_pl"].mean()) if losses_t else 0.0
    stop_hits_t = int((ticker_trades.get("exit_reason") == "stop_loss").sum()) if "exit_reason" in ticker_trades.columns else 0

    with col_right:
        # Use custom CSS to reduce metric font size
        st.markdown("""
        <style>
        .stMetric {
            font-size: 0.85rem;
        }
        .stMetric label {
            font-size: 0.75rem;
        }
        .stMetric [data-testid="stMetricValue"] {
            font-size: 1.1rem;
        }
        </style>
        """, unsafe_allow_html=True)
        
        s1, s2, s3, s4, s5 = st.columns(5)
        s1.metric("Trades", f"{total_t:,}")
        s2.metric("Win Rate", f"{win_rate_t:.1f}%")
        s3.metric("Total P&L", f"${total_pl_t:,.2f}")
        s4.metric("Avg Win / Avg Loss", f"${avg_win_t:,.2f} / ${avg_loss_t:,.2f}")
        s5.metric("Stop Hits", f"{stop_hits_t:,}")

        # Bar chart of trade PnL per day for this ticker
        if selected_ticker and total_t:
            pnl_by_day = ticker_trades.copy()
            pnl_by_day["date"] = pd.to_datetime(pnl_by_day["date"], errors="coerce")
            pnl_by_day = pnl_by_day.dropna(subset=["date"])
            pnl_by_day = pnl_by_day.groupby(pnl_by_day["date"].dt.date)["exit_pl"].sum().reset_index()
            pnl_by_day.rename(columns={"exit_pl": "net_pl"}, inplace=True)

            fig_ticker_bar = px.bar(
                pnl_by_day,
                x="date",
                y="net_pl",
                title=f"{selected_ticker}: Daily Net P&L",
                labels={"net_pl": "Net P&L ($)", "date": "Date"},
                color="net_pl",
                color_continuous_scale=["red", "white", "green"],
            )
            st.plotly_chart(fig_ticker_bar, use_container_width=True)
        elif selected_ticker:
            st.info("No trades found for this ticker in the current trades dataset.")
        else:
            st.info("Please select a date and ticker to view charts.")

        # Raw bars chart (candlesticks)
        if selected_date and selected_ticker and not raw_index.empty:
            match = raw_index[(raw_index["ticker"] == selected_ticker) & (raw_index["date"] == selected_date)]
            if not match.empty:
                raw_path = match.iloc[0]["path"]
                raw_df = load_raw_bars(raw_path)
                if {"open", "high", "low", "close"}.issubset(raw_df.columns):
                    # Get alert_price, stop_price, and target_price for this ticker/date
                    trades_df_date_str = pd.to_datetime(trades_df["date"]).dt.strftime("%Y-%m-%d")
                    price_match = trades_df[
                        (trades_df["ticker"] == selected_ticker) & 
                        (trades_df_date_str == selected_date)
                    ]
                    
                    alert_price_val = None
                    stop_price_val = None
                    target_price_val = None
                    
                    if not price_match.empty:
                        if "alert_price" in price_match.columns:
                            alert_price_val = price_match.iloc[0]["alert_price"]
                        if "stop_price" in price_match.columns:
                            stop_price_val = price_match.iloc[0]["stop_price"]
                        if "target_price" in price_match.columns:
                            target_price_val = price_match.iloc[0]["target_price"]
                    
                    fig_candle = go.Figure(
                        data=[
                            go.Candlestick(
                                x=raw_df["date"],
                                open=raw_df["open"],
                                high=raw_df["high"],
                                low=raw_df["low"],
                                close=raw_df["close"],
                                name="OHLC",
                            )
                        ]
                    )
                    
                    # Add horizontal lines for key price levels
                    if alert_price_val and pd.notna(alert_price_val):
                        fig_candle.add_hline(
                            y=alert_price_val,
                            line_dash="solid",
                            line_color="white",
                            line_width=2,
                            annotation_text=f"Alert: ${alert_price_val:.2f}",
                            annotation_position="right"
                        )
                    
                    if stop_price_val and pd.notna(stop_price_val):
                        fig_candle.add_hline(
                            y=stop_price_val,
                            line_dash="dash",
                            line_color="red",
                            line_width=2,
                            annotation_text=f"Stop: ${stop_price_val:.2f}",
                            annotation_position="right"
                        )
                    
                    if target_price_val and pd.notna(target_price_val):
                        fig_candle.add_hline(
                            y=target_price_val,
                            line_dash="dot",
                            line_color="green",
                            line_width=2,
                            annotation_text=f"Target: ${target_price_val:.2f}",
                            annotation_position="right"
                        )
                    
                    fig_candle.update_layout(
                        title=f"{selected_ticker} {selected_date} (Premarket + RTH) - 5m Candles",
                        xaxis_title="Time",
                        yaxis_title="Price",
                        xaxis_rangeslider_visible=False,
                        height=500,
                    )
                    st.plotly_chart(fig_candle, use_container_width=True)
                else:
                    st.warning(f"Raw file is missing OHLC columns: `{Path(raw_path).name}`")
            else:
                st.info("No raw file found for the selected ticker/date.")
        else:
            st.info("No raw files found under `data/raw/`.")

# Data tables
st.header("📋 Data Tables")

tab_data1, tab_data2 = st.tabs(["Trades Detail", "Daily Statistics"])

with tab_data1:
    # Reorder columns for better readability
    preferred_order = [
        "date", "ticker", "alert_price", "stop_price", "target_price",
        "premarket_low", "premarket_high", "open", "high", "low", "close",
        "exit_reason", "exit_pl",
        "entry_volume", "liquidity_ratio", "sufficient_liquidity"
    ]
    
    # Get all columns from trades_df
    all_columns = trades_df.columns.tolist()
    
    # Build ordered column list: preferred columns first, then remaining columns
    ordered_columns = []
    for col in preferred_order:
        if col in all_columns:
            ordered_columns.append(col)
    
    # Add remaining columns that weren't in preferred_order
    for col in all_columns:
        if col not in ordered_columns:
            ordered_columns.append(col)
    
    # Create reordered dataframe
    trades_df_ordered = trades_df[ordered_columns].copy()
    
    # Add a selection column with checkboxes for each row
    trades_df_ordered['_select'] = False
    
    st.caption("💡 Check a row in the 'Select' column to view it in the Per-Ticker Charts + Stats section above")
    
    # Get list of data columns (exclude the selection column)
    data_columns = [col for col in trades_df_ordered.columns if col != '_select']
    
    # Display with data_editor for selection capability
    edited_df = st.data_editor(
        trades_df_ordered,
        use_container_width=True,
        height=400,
        hide_index=True,
        disabled=data_columns,  # Make only data columns read-only, not the selection column
        column_config={
            "_select": st.column_config.CheckboxColumn(
                "Select",
                help="Check this row to view in Per-Ticker section above",
                default=False,
            )
        }
    )
    
    # Check if any row was selected
    if "_select" in edited_df.columns:
        selected_rows = edited_df[edited_df["_select"] == True]
        if not selected_rows.empty:
            # Get the first selected row
            selected_row = selected_rows.iloc[0]
            # Store in session state to update Per-Ticker section
            st.session_state['selected_ticker_from_table'] = selected_row.get('ticker', None)
            st.session_state['selected_date_from_table'] = pd.to_datetime(selected_row.get('date', None)).strftime('%Y-%m-%d') if pd.notna(selected_row.get('date', None)) else None
            
            # Show confirmation
            if st.session_state.get('selected_ticker_from_table') and st.session_state.get('selected_date_from_table'):
                st.success(f"Selected: {st.session_state['selected_ticker_from_table']} on {st.session_state['selected_date_from_table']} - Scroll up to see Per-Ticker section")
    
    # Remove the selection column for display
    display_df = trades_df_ordered.drop(columns=['_select'], errors='ignore')
    
    # Download button (use original dataframe without selection column)
    csv = display_df.to_csv(index=False)
    st.download_button(
        label="📥 Download Trades CSV",
        data=csv,
        file_name=f"trades_detailed_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        mime="text/csv"
    )

with tab_data2:
    st.dataframe(daily_stats_df, use_container_width=True, height=400)
    
    # Download button
    csv = daily_stats_df.to_csv(index=False)
    st.download_button(
        label="📥 Download Daily Stats CSV",
        data=csv,
        file_name=f"daily_stats_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
        mime="text/csv"
    )

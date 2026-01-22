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

# Import functions
from ib.trades_report import compute_exit_flags
from analysis.stats import compute_trade_flags, compute_daily_stats

# =========================
# CONFIG
# =========================
DATA_DIR = BASE_DIR / "data" / "processed"
INPUTS_DIR = BASE_DIR / "inputs"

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

def recalculate_trades(metrics_df, stop_loss_pct, position_value, profit_target_pct=None):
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
    
    # Compute exit flags with new stop loss
    trades_df = compute_exit_flags(metrics_df, stop_loss_pct, profit_target_pct)
    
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
    
    # 7. Stop Loss vs Close Percentage
    if 'stop_loss_hits' in daily_stats_df.columns:
        daily_stats_df['stop_loss_pct'] = (daily_stats_df['stop_loss_hits'] / daily_stats_df['num_trades'] * 100).fillna(0)
        daily_stats_df['close_pct'] = (daily_stats_df['day_close_hits'] / daily_stats_df['num_trades'] * 100).fillna(0)
        
        fig_stop = go.Figure()
        fig_stop.add_trace(go.Bar(
            x=daily_stats_df["date"],
            y=daily_stats_df["stop_loss_pct"],
            name='Stop-loss %',
            marker_color='red'
        ))
        fig_stop.add_trace(go.Bar(
            x=daily_stats_df["date"],
            y=daily_stats_df["close_pct"],
            name='Closed at day-end %',
            marker_color='green',
            opacity=0.7
        ))
        fig_stop.update_layout(
            title="Percent of Trades Hitting Stop-loss vs Closing at Day-end",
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

# Sidebar for settings
st.sidebar.header("⚙️ Settings")

# Load metrics file
metrics_file = st.sidebar.file_uploader(
    "Upload Metrics CSV",
    type=['csv'],
    help="Upload a metrics CSV file or use the latest from data/processed"
)

if metrics_file:
    metrics_df = pd.read_csv(metrics_file)
    metrics_df['date'] = pd.to_datetime(metrics_df['date'])
else:
    # Try to load latest metrics file
    latest_file = get_latest_metrics_file()
    if latest_file and latest_file.exists():
        metrics_df = pd.read_csv(latest_file)
        metrics_df['date'] = pd.to_datetime(metrics_df['date'])
        st.sidebar.success(f"Loaded: {latest_file.name}")
    else:
        st.error("No metrics file found. Please upload one or run the data pipeline first.")
        st.stop()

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

# Recalculate button
recalculate = st.sidebar.button("🔄 Recalculate Trades", type="primary")

# Main content
if recalculate or 'trades_df' not in st.session_state:
    with st.spinner("Recalculating trades with new parameters..."):
        trades_df = recalculate_trades(metrics_df, stop_loss_pct, position_value, profit_target_pct)
        st.session_state['trades_df'] = trades_df
        st.session_state['stop_loss_pct'] = stop_loss_pct
        st.session_state['position_value'] = position_value
        st.session_state['profit_target_pct'] = profit_target_pct

trades_df = st.session_state.get('trades_df', recalculate_trades(metrics_df, stop_loss_pct, position_value, profit_target_pct))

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
    
    if 'close' in exit_reason_counts.columns:
        daily_stats_df['day_close_hits'] = exit_reason_counts['close'].values
    else:
        daily_stats_df['day_close_hits'] = 0
else:
    daily_stats_df['stop_loss_hits'] = 0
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
    bats_ratio = abs(avg_win / avg_loss) if avg_loss != 0 else 0
    
    st.subheader("Performance Metrics")
    col1, col2, col3 = st.columns(3)
    col1.metric("Average Winner", f"${avg_win:,.2f}")
    col2.metric("Average Loser", f"${avg_loss:,.2f}")
    col3.metric("BATS Ratio", f"{bats_ratio:.2f}")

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

# Data tables
st.header("📋 Data Tables")

tab_data1, tab_data2 = st.tabs(["Trades Detail", "Daily Statistics"])

with tab_data1:
    st.dataframe(trades_df, use_container_width=True, height=400)
    
    # Download button
    csv = trades_df.to_csv(index=False)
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

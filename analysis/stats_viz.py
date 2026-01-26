import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
from pathlib import Path
import plotly.express as px

# =========================
# CONFIG
# =========================

TRADES_FILE = Path(
    r"C:\Users\kalin\Trading-Research-Lab-2\data\processed\trades_detailed.csv"
)
OUTPUT_DIR = TRADES_FILE.parent / "stats_viz"
OUTPUT_DIR.mkdir(exist_ok=True)

# =========================
# LOAD DATA
# =========================

df = pd.read_csv(TRADES_FILE)
df["date"] = pd.to_datetime(df["date"])
df["exit_pl"] = pd.to_numeric(df["exit_pl"], errors="coerce")
df["is_win"] = df["exit_pl"] > 0
df["is_loss"] = df["exit_pl"] < 0

# =========================
# DAILY STATS
# =========================

daily_stats = df.groupby(df["date"].dt.date).agg(
    num_trades=("ticker", "count"),
    num_wins=("is_win", "sum"),
    num_losses=("is_loss", "sum"),
    avg_win=("exit_pl", lambda x: x[x > 0].mean() if any(x > 0) else 0),
    avg_loss=("exit_pl", lambda x: x[x < 0].mean() if any(x < 0) else 0),
    net_pl=("exit_pl", "sum"),
    stop_loss_hits=("exit_reason", lambda x: (x == "stop_loss").sum()),
    day_close_hits=("exit_reason", lambda x: (x == "close").sum())
).reset_index()

# BATS = Batting Average = Win Rate (percentage of trades that are winners)
daily_stats["bats"] = (daily_stats["num_wins"] / daily_stats["num_trades"] * 100).fillna(0)
# Win to Loss Ratio = Average Winner / Average Loser
daily_stats["win_loss_ratio"] = (daily_stats["avg_win"] / daily_stats["avg_loss"].abs()).fillna(0)
daily_stats["stop_loss_pct"] = daily_stats["stop_loss_hits"] / daily_stats["num_trades"] * 100
daily_stats["close_pct"] = daily_stats["day_close_hits"] / daily_stats["num_trades"] * 100

# =========================
# CUMULATIVE PnL
# =========================

df_sorted = df.sort_values("date").copy()
df_sorted["cumulative_pl"] = df_sorted["exit_pl"].cumsum()

# =========================
# PLOTTING (MATPLOTLIB / SEABORN)
# =========================

sns.set(style="whitegrid", palette="muted")

# 1. Daily Net PnL
plt.figure(figsize=(12,6))
sns.barplot(x="date", y="net_pl", data=daily_stats, color="skyblue")
plt.xticks(rotation=45)
plt.title("Daily Net PnL")
plt.ylabel("Net PnL ($)")
plt.xlabel("Date")
plt.tight_layout()
plt.savefig(OUTPUT_DIR / "daily_net_pl.png")
plt.close()

# 2. Win vs Loss count per day
plt.figure(figsize=(12,6))
daily_stats_melted = daily_stats.melt(
    id_vars="date",
    value_vars=["num_wins", "num_losses"],
    var_name="type",
    value_name="count"
)
sns.barplot(x="date", y="count", hue="type", data=daily_stats_melted)
plt.xticks(rotation=45)
plt.title("Daily Wins vs Losses")
plt.ylabel("Number of Trades")
plt.xlabel("Date")
plt.legend(title="")
plt.tight_layout()
plt.savefig(OUTPUT_DIR / "daily_wins_losses.png")
plt.close()

# 3. Avg Winner vs Avg Loser per day
plt.figure(figsize=(12,6))
plt.plot(daily_stats["date"], daily_stats["avg_win"], marker="o", label="Avg Winner ($)")
plt.plot(daily_stats["date"], daily_stats["avg_loss"].abs(), marker="o", label="Avg Loser ($)")
plt.xticks(rotation=45)
plt.title("Average Winner vs Average Loser per Day")
plt.ylabel("$ Amount")
plt.xlabel("Date")
plt.legend()
plt.tight_layout()
plt.savefig(OUTPUT_DIR / "avg_win_vs_avg_loss.png")
plt.close()

# 4. Scatter of individual trade PnL
plt.figure(figsize=(12,6))
sns.scatterplot(x="date", y="exit_pl", hue="is_win", data=df, palette={True:"green", False:"red"})
plt.xticks(rotation=45)
plt.title("Individual Trade PnL")
plt.ylabel("Trade PnL ($)")
plt.xlabel("Date")
plt.legend(title="Win")
plt.tight_layout()
plt.savefig(OUTPUT_DIR / "trade_pnl_scatter.png")
plt.close()

# 5. Cumulative PnL
plt.figure(figsize=(12,6))
plt.plot(df_sorted["date"], df_sorted["cumulative_pl"], marker="o", color="purple")
plt.xticks(rotation=45)
plt.title("Cumulative PnL / Equity Curve")
plt.ylabel("Cumulative PnL ($)")
plt.xlabel("Date")
plt.tight_layout()
plt.savefig(OUTPUT_DIR / "cumulative_pl.png")
plt.close()

# 6. Stop-loss vs close % per day
plt.figure(figsize=(12,6))
sns.barplot(x="date", y="stop_loss_pct", data=daily_stats, color="red", label="Stop-loss %")
sns.barplot(x="date", y="close_pct", data=daily_stats, color="green", alpha=0.7, label="Closed at day-end %")
plt.xticks(rotation=45)
plt.title("Percent of Trades Hitting Stop-loss vs Closing at Day-end")
plt.ylabel("Percent (%)")
plt.xlabel("Date")
plt.legend()
plt.tight_layout()
plt.savefig(OUTPUT_DIR / "stoploss_vs_close_pct.png")
plt.close()

# =========================
# INTERACTIVE PLOT WITH PLOTLY
# =========================

fig = px.scatter(
    df,
    x="date",
    y="exit_pl",
    color="is_win",
    hover_data=["ticker", "alert_price", "exit_price", "exit_reason", "shares"],
    labels={"is_win": "Win"},
    title="Individual Trades Interactive PnL"
)
fig.write_html(OUTPUT_DIR / "interactive_trades.html")

print(f"All visualizations saved to: {OUTPUT_DIR}")

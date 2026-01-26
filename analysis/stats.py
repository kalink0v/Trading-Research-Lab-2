import pandas as pd
from pathlib import Path

# =========================
# CONFIG
# =========================

# Use the trades_detailed.csv created by trades_report.py
TRADES_FILE = Path(
    r"C:\Users\kalin\Trading-Research-Lab-2\data\processed\trades_detailed.csv"
)

OUTPUT_FILE = TRADES_FILE.parent / "stats_summary.csv"


# =========================
# LOAD TRADES
# =========================

def load_trades(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["date"] = pd.to_datetime(df["date"])
    df["exit_pl"] = pd.to_numeric(df["exit_pl"], errors="coerce")
    return df


# =========================
# COMPUTE TRADE FLAGS
# =========================

def compute_trade_flags(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["is_win"] = df["exit_pl"] > 0
    df["is_loss"] = df["exit_pl"] < 0
    return df


# =========================
# PER-DAY STATS
# =========================

def compute_daily_stats(df: pd.DataFrame) -> pd.DataFrame:
    daily_stats = []

    for date, g in df.groupby(df["date"].dt.date):
        wins = g[g["is_win"]]
        losses = g[g["is_loss"]]

        num_trades = len(g)
        num_wins = len(wins)
        num_losses = len(losses)
        avg_win = wins["exit_pl"].mean() if num_wins > 0 else 0
        avg_loss = losses["exit_pl"].mean() if num_losses > 0 else 0
        # BATS = Batting Average = Win Rate (percentage of trades that are winners)
        bats = (num_wins / num_trades * 100) if num_trades > 0 else 0
        # Win to Loss Ratio = Average Winner / Average Loser
        win_loss_ratio = abs(avg_win / avg_loss) if avg_loss != 0 else None
        net_pl = g["exit_pl"].sum()

        daily_stats.append({
            "date": date,
            "num_trades": num_trades,
            "num_wins": num_wins,
            "num_losses": num_losses,
            "avg_win": avg_win,
            "avg_loss": avg_loss,
            "bats": bats,
            "win_loss_ratio": win_loss_ratio,
            "net_pl": net_pl
        })

    df_stats = pd.DataFrame(daily_stats)
    return df_stats


# =========================
# MAIN
# =========================

def main():
    print("Loading trades...")
    df = load_trades(TRADES_FILE)

    print("Computing trade flags...")
    df = compute_trade_flags(df)

    print("Computing daily statistics...")
    df_stats = compute_daily_stats(df)

    # Save
    df_stats.to_csv(OUTPUT_FILE, index=False)
    print(f"Saved stats summary: {OUTPUT_FILE}")

    # Optional: print top/bottom days
    print("\nTop 5 best days by net PnL:")
    print(df_stats.sort_values("net_pl", ascending=False).head())

    print("\nTop 5 worst days by net PnL:")
    print(df_stats.sort_values("net_pl").head())


if __name__ == "__main__":
    main()

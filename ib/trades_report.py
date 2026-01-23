import pandas as pd
from pathlib import Path

# =========================
# CONFIG
# =========================

METRICS_FILE = Path(
    r"C:\Users\kalin\Trading-Research-Lab-2\data\processed\metrics_20260122_152126.csv"
)

OUTPUT_FILE = METRICS_FILE.parent / "trades_detailed.csv"

PL_COLUMNS = [
    "premarket_high_pl",
    "premarket_low_pl",
    "open_pl",
    "high_pl",
    "low_pl",
    "close_pl",
]

# Short strategy parameters
STOP_LOSS_PCT = 200.0        # % move against short to trigger stop
PROFIT_TARGET_PCT = None     # Optional, e.g., 35.0 for 35% profit


# =========================
# LOAD METRICS
# =========================

def load_metrics(path: Path) -> pd.DataFrame:
    df = pd.read_csv(path)
    df["date"] = pd.to_datetime(df["date"])
    for col in PL_COLUMNS:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


# =========================
# COMPUTE EXIT FLAGS AND PRICES
# =========================

def compute_exit_flags(df: pd.DataFrame, stop_loss_pct=STOP_LOSS_PCT, profit_target_pct=PROFIT_TARGET_PCT) -> pd.DataFrame:
    """
    Adds per-trade info:
    - hit_stop_loss: True if intraday high exceeds alert price + stop_loss_pct
    - hit_profit_target: True if intraday low meets profit target (optional)
    - exit_reason: 'stop_loss', 'profit_target', or 'close'
    - exit_price: actual exit price for the trade
    - exit_pl: realized PnL for the trade
    """
    df = df.copy()

    # Use premarket extremes if available (so stops can trigger in premarket too)
    high_cols = [c for c in ["high", "premarket_high"] if c in df.columns]
    low_cols = [c for c in ["low", "premarket_low"] if c in df.columns]

    if not high_cols:
        raise KeyError("compute_exit_flags requires at least a 'high' column (and optionally 'premarket_high').")
    if not low_cols:
        raise KeyError("compute_exit_flags requires at least a 'low' column (and optionally 'premarket_low').")

    df["effective_high"] = df[high_cols].max(axis=1, skipna=True)
    df["effective_low"] = df[low_cols].min(axis=1, skipna=True)

    # STOP LOSS: short trades (trigger if price moves against us)
    df["hit_stop_loss"] = (df["effective_high"] - df["alert_price"]) / df["alert_price"] * 100 >= stop_loss_pct

    # STOP PRICE
    df["stop_price"] = df["alert_price"] * (1 + stop_loss_pct/100)

    # PROFIT TARGET: optional
    if profit_target_pct is not None:
        df["hit_profit_target"] = (df["alert_price"] - df["effective_low"]) / df["alert_price"] * 100 >= profit_target_pct
        df["target_price"] = df["alert_price"] * (1 - profit_target_pct/100)
    else:
        df["hit_profit_target"] = False
        df["target_price"] = None

    # Determine exit reason
    df["exit_reason"] = df.apply(
        lambda x: "stop_loss" if x["hit_stop_loss"]
        else ("profit_target" if x["hit_profit_target"] else "close"),
        axis=1
    )

    # Compute exit price
    def compute_exit_price(row):
        if row["exit_reason"] == "stop_loss":
            return row["stop_price"]
        elif row["exit_reason"] == "profit_target":
            return row["target_price"]
        else:
            return row["close"]

    df["exit_price"] = df.apply(compute_exit_price, axis=1)

    # Compute realized PnL for short trades
    df["exit_pl"] = (df["alert_price"] - df["exit_price"]) * df["shares"]

    return df


# =========================
# MAIN
# =========================

def main():
    print("Loading metrics...")
    df = load_metrics(METRICS_FILE)

    print("Computing exit flags and PnL...")
    df = compute_exit_flags(df)

    # Columns to include in the trade-level report
    cols = [
        "ticker", "date", "alert_price", "shares",
        "premarket_high", "premarket_low", "premarket_high_pl", "premarket_low_pl",
        "open", "high", "low", "close",
        "open_pl", "high_pl", "low_pl", "close_pl",
        "hit_stop_loss", "hit_profit_target", "exit_reason",
        "exit_price", "exit_pl"
    ]

    df_out = df[cols]

    # Overwrite existing file safely
    if OUTPUT_FILE.exists():
        OUTPUT_FILE.unlink()

    df_out.to_csv(OUTPUT_FILE, index=False)
    print(f"Saved trade-level report: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()

import pandas as pd
from pathlib import Path

# =========================
# CONFIG
# =========================

METRICS_FILE = Path(
    r"C:\Users\kalin\Trading-Research-Lab-2\data\processed\metrics_20260122_152126.csv"
)

OUTPUT_FILE = METRICS_FILE.parent / "trades_detailed.csv"

BASE_DIR = Path(__file__).parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"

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

# Liquidity requirement: entry candle volume must be at least this multiple of position size
MIN_LIQUIDITY_RATIO = 10.0   # Volume in entry candle mus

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

def find_entry_bar(raw_bars_df: pd.DataFrame, alert_price: float) -> int:
    """
    Find the first bar where entry is possible (price hits or crosses alert_price).
    For short trades: entry happens when price first reaches or goes above alert_price.
    
    Returns the index of the entry bar, or None if alert_price is never hit.
    """
    if raw_bars_df.empty:
        return None
    
    # For short trades: we can enter when price first reaches or goes above alert_price
    # Check if high >= alert_price (price touched or exceeded alert_price in this bar)
    entry_mask = raw_bars_df["high"] >= alert_price
    
    if entry_mask.any():
        entry_idx = raw_bars_df[entry_mask].index[0]
        return entry_idx
    
    return None


def compute_exit_flags(df: pd.DataFrame, stop_loss_pct=STOP_LOSS_PCT, profit_target_pct=PROFIT_TARGET_PCT, min_liquidity_ratio=MIN_LIQUIDITY_RATIO) -> pd.DataFrame:
    """
    Adds per-trade info:
    - hit_stop_loss: True if price hits stop AFTER entry
    - hit_profit_target: True if price hits profit target AFTER entry
    - exit_reason: 'stop_loss', 'profit_target', or 'close'
    - exit_price: actual exit price for the trade
    - exit_pl: realized PnL for the trade
    - entry_volume: volume in the entry candle
    - liquidity_ratio: entry_volume / shares (how many times the position could be filled)
    - sufficient_liquidity: True if liquidity_ratio >= min_liquidity_ratio
    
    Now uses raw bar data to find entry bar first, then checks exits only after entry.
    """
    df = df.copy()

    # Calculate stop and target prices
    df["stop_price"] = df["alert_price"] * (1 + stop_loss_pct/100)
    
    if profit_target_pct is not None:
        df["target_price"] = df["alert_price"] * (1 - profit_target_pct/100)
    else:
        df["target_price"] = None

    # Initialize exit flags
    df["hit_stop_loss"] = False
    df["hit_profit_target"] = False
    df["entry_bar_time"] = None
   
    # Initialize liquidity metrics
    df["entry_volume"] = None
    df["liquidity_ratio"] = None
    df["sufficient_liquidity"] = None

    # Process each row to find entry and check exits
    for idx, row in df.iterrows():
        ticker = row["ticker"]
        date_str = pd.to_datetime(row["date"]).strftime("%Y-%m-%d")
        alert_price = row["alert_price"]
        stop_price = row["stop_price"]
        target_price = row.get("target_price")
        shares = row.get("shares", 1)

        # Try to load raw bars for this ticker/date
        raw_path = RAW_DIR / f"{ticker.upper()}_{date_str}.csv"
        
        if raw_path.exists():
            try:
                raw_bars = pd.read_csv(raw_path)
                raw_bars["date"] = pd.to_datetime(raw_bars["date"], errors="coerce")
                raw_bars = raw_bars.dropna(subset=["date"]).sort_values("date").reset_index(drop=True)
                
                # Find entry bar (first bar where price hits alert_price)
                entry_idx = find_entry_bar(raw_bars, alert_price)
                
                if entry_idx is not None:
                    # Entry found - check exits only AFTER entry
                    entry_bar = raw_bars.iloc[entry_idx]
                    df.at[idx, "entry_bar_time"] = entry_bar["date"]
                    
                    # Capture entry volume and compute liquidity metrics
                    if "volume" in raw_bars.columns:
                        entry_volume = entry_bar["volume"]
                        df.at[idx, "entry_volume"] = entry_volume
                        
                        # Compute liquidity ratio (entry volume / shares)
                        if shares and shares > 0:
                            liquidity_ratio = entry_volume / shares
                            df.at[idx, "liquidity_ratio"] = liquidity_ratio
                            df.at[idx, "sufficient_liquidity"] = liquidity_ratio >= min_liquidity_ratio
                        else:
                            df.at[idx, "liquidity_ratio"] = None
                            df.at[idx, "sufficient_liquidity"] = None
                    # Get bars after entry
                    bars_after_entry = raw_bars.iloc[entry_idx + 1:] if entry_idx + 1 < len(raw_bars) else pd.DataFrame()
                    
                    if not bars_after_entry.empty:
                        # Check stop loss: price goes above stop_price AFTER entry
                        hit_stop = (bars_after_entry["high"] > stop_price).any()
                        df.at[idx, "hit_stop_loss"] = hit_stop
                        
                        # Check profit target: price goes below target_price AFTER entry (if target exists)
                        if target_price and pd.notna(target_price):
                            hit_target = (bars_after_entry["low"] < target_price).any()
                            df.at[idx, "hit_profit_target"] = hit_target
                else:
                    # Alert price never hit - no entry, so no exits possible
                    df.at[idx, "hit_stop_loss"] = False
                    df.at[idx, "hit_profit_target"] = False
                    df.at[idx, "entry_volume"] = None
                    df.at[idx, "liquidity_ratio"] = None
                    df.at[idx, "sufficient_liquidity"] = None

            except Exception as e:
                print(f"Warning: Could not process raw bars for {ticker} on {date_str}: {e}")
                # Fall back to old logic
                pass
        
        # Fallback: if no raw bars or error, use aggregated metrics (old logic)
        if pd.isna(df.at[idx, "entry_bar_time"]):
            high_cols = [c for c in ["high", "premarket_high"] if c in df.columns]
            low_cols = [c for c in ["low", "premarket_low"] if c in df.columns]
            
            if high_cols and low_cols:
                effective_high = df.loc[idx, high_cols].max(skipna=True)
                effective_low = df.loc[idx, low_cols].min(skipna=True)
                
                # Old logic: check if price hit levels (assumes entry at alert_price)
                df.at[idx, "hit_stop_loss"] = effective_high >= stop_price
                
                if target_price and pd.notna(target_price):
                    df.at[idx, "hit_profit_target"] = effective_low <= target_price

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
            return row.get("target_price", row["close"])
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
        "exit_price", "exit_pl",
        "entry_volume", "liquidity_ratio", "sufficient_liquidity"
    ]

    df_out = df[cols]

    # Overwrite existing file safely
    if OUTPUT_FILE.exists():
        OUTPUT_FILE.unlink()

    df_out.to_csv(OUTPUT_FILE, index=False)
    print(f"Saved trade-level report: {OUTPUT_FILE}")


if __name__ == "__main__":
    main()

from ib_insync import *
import pandas as pd
from datetime import datetime
from pathlib import Path
import os
import asyncio

IB_HOST = '127.0.0.1'
IB_PORT = 4001
CLIENT_ID = 3
BAR_SIZE = '5 mins'

BASE_DIR = Path(__file__).parent.parent
RAW_DIR = BASE_DIR / "data" / "raw"

# Manual split overrides for cases where IB doesn't provide adjusted data
# Format: (ticker, date_str): split_ratio
# Example: ("AKAN", "2025-12-12"): 2.0 means a 2-for-1 split (divide prices by 2)
MANUAL_SPLIT_OVERRIDES = {
    # Add known splits here when IB doesn't have adjusted data
    # ("AKAN", "2025-12-12"): 2.0,  # Uncomment and adjust as needed
}

# IB connection - will be initialized on first use
ib = None


def ensure_ib_connected():
    """
    Ensure IB connection is established. Handles event loop for Streamlit compatibility.
    """
    global ib
    if ib is not None and ib.isConnected():
        return ib
    
    # Ensure we have an event loop (needed for ib_insync)
    try:
        loop = asyncio.get_event_loop()
        if loop.is_closed():
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
    except RuntimeError:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
    
    # Create new IB instance and connect
    ib = IB()
    ib.connect(IB_HOST, IB_PORT, clientId=CLIENT_ID, readonly=True)
    return ib


def get_splits_for_ticker(ticker, date_str):
    """
    Fetch split information for a ticker up to the given date.
    Returns cumulative split ratio (product of all splits up to that date).
    Example: If there was a 2-for-1 split, ratio=2.0 (prices need to be divided by 2)
    
    First checks manual overrides, then tries to detect from IB data.
    """
    # Check manual overrides first
    key = (ticker.upper(), date_str)
    if key in MANUAL_SPLIT_OVERRIDES:
        ratio = MANUAL_SPLIT_OVERRIDES[key]
        print(f"Using manual split override for {ticker} on {date_str}: {ratio:.4f}")
        return ratio
    
    global ib
    ib = ensure_ib_connected()
    
    contract = Stock(ticker, 'SMART', 'USD')
    ib.qualifyContracts(contract)
    
    try:
        # Request corporate actions to get splits
        # IB API: reqHistoricalData with whatToShow='ADJUSTED_LAST' gives us adjusted prices
        # But we can't use that for historical bars. Instead, we'll use a workaround:
        # Fetch a single day of adjusted data to infer the split ratio
        
        day_dt = datetime.strptime(date_str, "%Y-%m-%d")
        end_dt = day_dt.replace(hour=16, minute=0)
        end_str = end_dt.strftime('%Y%m%d %H:%M:%S')
        
        # Try to get adjusted close price for comparison
        # Fetch 1 day of daily bars with ADJUSTED_LAST (this works for daily bars, but not all dates)
        try:
            # First try to get raw daily bar
            raw_bars = ib.reqHistoricalData(
                contract,
                endDateTime=end_str,
                durationStr='1 D',
                barSizeSetting='1 day',
                whatToShow='TRADES',
                useRTH=True,
                formatDate=1
            )
            
            if not raw_bars:
                return 1.0
            
            raw_df = util.df(raw_bars)
            if raw_df.empty:
                return 1.0
            
            raw_close = raw_df['close'].iloc[-1]
            if raw_close <= 0:
                return 1.0
            
            # Now try to get adjusted daily bar
            try:
                adjusted_bars = ib.reqHistoricalData(
                    contract,
                    endDateTime=end_str,
                    durationStr='1 D',
                    barSizeSetting='1 day',
                    whatToShow='ADJUSTED_LAST',
                    useRTH=True,
                    formatDate=1
                )
                
                if adjusted_bars:
                    adj_df = util.df(adjusted_bars)
                    if not adj_df.empty:
                        adj_close = adj_df['close'].iloc[-1]
                        if adj_close > 0:
                            split_ratio = raw_close / adj_close
                            if split_ratio > 1.001:  # Only apply if there was a significant split (>0.1% difference)
                                print(f"Detected split ratio for {ticker} on {date_str}: {split_ratio:.4f}")
                                return split_ratio
            except Exception as adj_e:
                # ADJUSTED_LAST not available for this date (common for recent dates or split dates)
                # This is expected - IB doesn't always have adjusted data immediately
                pass
            
        except Exception as e:
            print(f"Could not determine split ratio for {ticker} on {date_str}: {e}")
        
        # If we can't determine, return 1.0 (no adjustment)
        return 1.0
        
    except Exception as e:
        print(f"Warning: Could not fetch splits for {ticker}: {e}")
        return 1.0


def apply_split_adjustment(df, split_ratio):
    """
    Apply split adjustment to OHLC prices.
    split_ratio: e.g., 2.0 for a 2-for-1 split (prices should be divided by 2)
    If split_ratio is 1.0, no adjustment is applied.
    """
    if split_ratio == 1.0:
        return df
    
    df = df.copy()
    
    # Adjust OHLC prices (divide by split ratio)
    for col in ['open', 'high', 'low', 'close', 'average']:
        if col in df.columns:
            df[col] = df[col] / split_ratio
    
    # Volume should be multiplied by split ratio
    if 'volume' in df.columns:
        df['volume'] = df['volume'] * split_ratio
    
    return df


def fetch_full_day_bars(ticker, date_str, use_adjusted=True):
    """
    Fetch full-day bars including premarket and RTH from IB.
    This function always calls the IB API.
    
    Args:
        ticker: Stock ticker symbol
        date_str: Date in YYYY-MM-DD format
        use_adjusted: If True, apply split adjustments manually (default: True)
    """
    global ib
    ib = ensure_ib_connected()
    
    day_dt = datetime.strptime(date_str, "%Y-%m-%d")
    end_dt = day_dt.replace(hour=16, minute=0)
    end_str = end_dt.strftime('%Y%m%d %H:%M:%S')

    contract = Stock(ticker, 'SMART', 'USD')
    ib.qualifyContracts(contract)

    # Always fetch raw TRADES data (IB doesn't support ADJUSTED_LAST for intraday bars)
    bars = ib.reqHistoricalData(
        contract,
        endDateTime=end_str,
        durationStr='2 D',
        barSizeSetting=BAR_SIZE,
        whatToShow='TRADES',
        useRTH=False,  # Include premarket
        formatDate=1
    )

    df = util.df(bars)
    df['date'] = pd.to_datetime(df['date']).dt.tz_localize(None)
    # Keep only target date
    df = df[df['date'].dt.date == day_dt.date()]

    # Apply split adjustment if requested
    if use_adjusted:
        split_ratio = get_splits_for_ticker(ticker, date_str)
        if split_ratio != 1.0:
            df = apply_split_adjustment(df, split_ratio)
            print(f"Applied split adjustment (ratio={split_ratio:.4f}) to {ticker} on {date_str}")

    return df


def get_raw_path(ticker: str, date_str: str) -> Path:
    """
    Standard location for cached raw bars, e.g. IVF_2026-01-20.csv
    """
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    return RAW_DIR / f"{ticker.upper()}_{date_str}.csv"


def fetch_or_load_bars(ticker: str, date_str: str, force_refetch=False):
    """
    Fetch full-day bars, but reuse existing raw data from disk when available.

    - If data/raw/{ticker}_{date}.csv exists and force_refetch=False: load and return it
    - Otherwise: call IB with split-adjusted prices, save to that file, and return the DataFrame
    
    Args:
        ticker: Stock ticker symbol
        date_str: Date in YYYY-MM-DD format
        force_refetch: If True, re-fetch from IB even if file exists (useful for fixing split issues)
    """
    raw_path = get_raw_path(ticker, date_str)
    if raw_path.exists() and not force_refetch:
        df = pd.read_csv(raw_path)
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
        return df

    # No cached file or force_refetch=True → hit IB with adjusted prices, then cache
    df = fetch_full_day_bars(ticker, date_str, use_adjusted=True)
    df.to_csv(raw_path, index=False)
    return df


def fetch_alerts(alerts_csv_path):
    """
    Fetch all alerts from CSV and return as a list of dicts
    """
    df = pd.read_csv(alerts_csv_path)
    return df.to_dict('records')


def disconnect_ib():
    """Disconnect from IB if connected"""
    global ib
    if ib is not None and ib.isConnected():
        ib.disconnect()
        ib = None
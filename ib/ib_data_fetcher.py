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


def fetch_full_day_bars(ticker, date_str):
    """
    Fetch full-day bars including premarket and RTH from IB.
    This function always calls the IB API.
    """
    global ib
    ib = ensure_ib_connected()
    
    day_dt = datetime.strptime(date_str, "%Y-%m-%d")
    end_dt = day_dt.replace(hour=16, minute=0)
    end_str = end_dt.strftime('%Y%m%d %H:%M:%S')

    contract = Stock(ticker, 'SMART', 'USD')
    ib.qualifyContracts(contract)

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

    return df


def get_raw_path(ticker: str, date_str: str) -> Path:
    """
    Standard location for cached raw bars, e.g. IVF_2026-01-20.csv
    """
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    return RAW_DIR / f"{ticker.upper()}_{date_str}.csv"


def fetch_or_load_bars(ticker: str, date_str: str):
    """
    Fetch full-day bars, but reuse existing raw data from disk when available.

    - If data/raw/{ticker}_{date}.csv exists: load and return it
    - Otherwise: call IB, save to that file, and return the DataFrame
    """
    raw_path = get_raw_path(ticker, date_str)
    if raw_path.exists():
        df = pd.read_csv(raw_path)
        if "date" in df.columns:
            df["date"] = pd.to_datetime(df["date"]).dt.tz_localize(None)
        return df

    # No cached file → hit IB once, then cache
    df = fetch_full_day_bars(ticker, date_str)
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
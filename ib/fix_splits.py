"""
Utility script to re-fetch and fix split-adjusted prices for specific tickers/dates.
Use this to fix existing raw data files that have unadjusted prices.
"""
from ib_data_fetcher import fetch_or_load_bars, get_raw_path
from pathlib import Path
import pandas as pd

def fix_ticker_date(ticker: str, date_str: str):
    """
    Re-fetch and save split-adjusted prices for a specific ticker/date.
    This will overwrite the existing raw file with adjusted prices.
    """
    print(f"Re-fetching split-adjusted data for {ticker} on {date_str}...")
    df = fetch_or_load_bars(ticker, date_str, force_refetch=True)
    print(f"✓ Fixed {ticker} on {date_str} - saved {len(df)} bars")
    return df


def fix_multiple_tickers(ticker_dates: list[tuple[str, str]]):
    """
    Fix multiple ticker/date combinations.
    
    Args:
        ticker_dates: List of (ticker, date_str) tuples
    """
    for ticker, date_str in ticker_dates:
        try:
            fix_ticker_date(ticker, date_str)
        except Exception as e:
            print(f"✗ Error fixing {ticker} on {date_str}: {e}")


if __name__ == "__main__":
    # Example: Fix AKAN on 2025-12-12
    fix_ticker_date("AKAN", "2025-12-12")
    
    # Or fix multiple:
    # fix_multiple_tickers([
    #     ("AKAN", "2025-12-12"),
    #     ("OTHER", "2025-01-01"),
    # ])

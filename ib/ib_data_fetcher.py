from ib_insync import *
import pandas as pd
from datetime import datetime
import os

IB_HOST = '127.0.0.1'
IB_PORT = 4001
CLIENT_ID = 3
BAR_SIZE = '5 mins'

# Connect once per session
ib = IB()
ib.connect(IB_HOST, IB_PORT, clientId=CLIENT_ID, readonly=True)


def fetch_full_day_bars(ticker, date_str):
    """
    Fetch full-day bars including premarket and RTH
    """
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


def fetch_alerts(alerts_csv_path):
    """
    Fetch all alerts from CSV and return as a list of dicts
    """
    df = pd.read_csv(alerts_csv_path)
    return df.to_dict('records')


def disconnect_ib():
    ib.disconnect()
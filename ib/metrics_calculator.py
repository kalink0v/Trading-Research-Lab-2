import math
from datetime import time
import pandas as pd

POSITION_VALUE = 500  # default $ per trade


def compute_metrics(df, alert_price, position_value=POSITION_VALUE):
    """
    Compute premarket and RTH metrics including $ profit/loss
    """
    df['date'] = pd.to_datetime(df['date']).dt.tz_localize(None)
    shares = math.ceil(position_value / alert_price)

    premarket = df[df['date'].dt.time < time(9,30)]
    rth = df[df['date'].dt.time >= time(9,30)]

    metrics = {}

    # Premarket
    if not premarket.empty:
        metrics['premarket_high'] = premarket['high'].max()
        metrics['premarket_low'] = premarket['low'].min()
        metrics['alert_to_premarket_high_pct'] = (metrics['premarket_high'] - alert_price)/alert_price*100
        metrics['alert_to_premarket_low_pct'] = (metrics['premarket_low'] - alert_price)/alert_price*100
        metrics['premarket_high_pl'] = (alert_price - metrics['premarket_high'])*shares
        metrics['premarket_low_pl'] = (alert_price - metrics['premarket_low'])*shares
    else:
        metrics.update({k: None for k in [
            'premarket_high', 'premarket_low',
            'alert_to_premarket_high_pct', 'alert_to_premarket_low_pct',
            'premarket_high_pl', 'premarket_low_pl'
        ]})

    # RTH
    if not rth.empty:
        metrics['open'] = rth['open'].iloc[0]
        metrics['high'] = rth['high'].max()
        metrics['low'] = rth['low'].min()
        metrics['close'] = rth['close'].iloc[-1]

        metrics['alert_to_open_pct'] = (metrics['open'] - alert_price)/alert_price*100
        metrics['alert_to_high_pct'] = (metrics['high'] - alert_price)/alert_price*100
        metrics['alert_to_low_pct'] = (metrics['low'] - alert_price)/alert_price*100
        metrics['alert_to_close_pct'] = (metrics['close'] - alert_price)/alert_price*100

        metrics['open_pl'] = (alert_price - metrics['open'])*shares
        metrics['high_pl'] = (alert_price - metrics['high'])*shares
        metrics['low_pl'] = (alert_price - metrics['low'])*shares
        metrics['close_pl'] = (alert_price - metrics['close'])*shares
    else:
        metrics.update({k: None for k in [
            'open', 'high', 'low', 'close',
            'alert_to_open_pct', 'alert_to_high_pct', 'alert_to_low_pct', 'alert_to_close_pct',
            'open_pl', 'high_pl', 'low_pl', 'close_pl'
        ]})

    metrics['shares'] = shares
    return metrics


def process_alerts(alerts, fetcher):
    """
    Main orchestration: fetch data for each alert, calculate metrics
    """
    results = []
    for alert in alerts:
        ticker = alert['ticker']
        date_str = alert['date']
        alert_price = alert['alert_price']

        print(f"Processing {ticker} on {date_str}")
        try:
            df = fetcher(ticker, date_str)
            metrics = compute_metrics(df, alert_price)
            metrics.update({
                'ticker': ticker,
                'date': date_str,
                'alert_price': alert_price
            })
            results.append(metrics)
        except Exception as e:
            print(f"Error processing {ticker} {date_str}: {e}")

    return pd.DataFrame(results)

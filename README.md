# Trading Research Lab

A Python research tool for backtesting intraday short strategies on US small-cap stocks. It takes a list of trade alerts, pulls minute-level premarket and regular-hours data from the Interactive Brokers API, simulates each trade with stop-loss and profit-target rules, and reports the results in an interactive Streamlit dashboard.

Built by [Kalin Kovachki](https://www.linkedin.com/in/kalin-kovachki/) to test trading ideas against real market data before risking capital.

## What it does

1. **Input:** a CSV of alerts with date, ticker and alert price (`inputs/alerts.csv`, 335 alerts from Dec 2025 – Jan 2026).
2. **Data:** connects to Interactive Brokers (TWS or IB Gateway) via `ib_insync` and fetches premarket and regular-hours bars for each ticker and date, with split adjustment.
3. **Metrics:** computes per-trade price moves and dollar and percentage P&L.
4. **Trade simulation:** models short entries with exact stop-loss fills, realised P&L at exit and optional profit targets.
5. **Statistics:** day-by-day results, win/loss counts, average winner against average loser, and fat-tail loss analysis.
6. **Dashboard:** a Streamlit app with an equity curve, daily P&L, trade scatter, exit-reason breakdown and stop-loss analysis. Stop-loss %, position size and profit target can be changed and the whole backtest recalculated instantly, with CSV export.

## Stack

Python · pandas · NumPy · ib_insync (Interactive Brokers API) · Streamlit · Plotly · Matplotlib · seaborn

## Project structure

```
ib/          IB connection and data fetching, metrics, trade simulation, split fixes
analysis/    statistics and charts
ui/          Streamlit dashboard (app.py) and launch scripts
inputs/      alert list
data/        raw bars and processed results
```

## Running it

```bash
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# Optional: refresh data (needs TWS or IB Gateway running on 127.0.0.1:4001)
cd ib && python main.py && cd ..
cd analysis && python stats.py && cd ..

# Dashboard
streamlit run ui/app.py
```

The IB host and port are set in `ib/ib_data_fetcher.py`.

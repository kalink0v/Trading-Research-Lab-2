# Trading Research Lab

A Python-based trading strategy backtesting system that integrates with Interactive Brokers (IB) API to fetch historical data, calculate trading metrics, and generate comprehensive performance statistics.

## Project Structure

```
Trading-Research-Lab-2/
├── inputs/
│   └── alerts.csv          # Manual input: date, ticker, alert_price
├── ib/
│   ├── ib_data_fetcher.py  # IB API connections and data fetching
│   ├── metrics_calculator.py  # Computes premarket and RTH metrics
│   ├── main.py             # Orchestrates the data pipeline
│   └── trades_report.py    # Generates detailed trades report with stop-loss handling
├── analysis/
│   ├── stats.py            # Day-by-day statistics and win/loss analysis
│   ├── stats_viz.py        # Visualization utilities
│   └── visualizer.py      # Additional visualization tools
├── data/
│   ├── raw/                # Raw CSV data files
│   └── processed/          # Generated metrics and reports
└── test_*.py               # Test scripts for IB connection and historical data

```

## Workflow

1. **Input**: Manually add entries to `inputs/alerts.csv` with:
   - `date`: Trading date (YYYY-MM-DD)
   - `ticker`: Stock symbol
   - `alert_price`: Entry price

2. **Data Fetching**: Run `ib/main.py`
   - Connects to Interactive Brokers API
   - Fetches premarket and regular trading hours (RTH) data
   - Returns cleaned DataFrame per ticker/date

3. **Metrics Calculation**: `metrics_calculator.py`
   - Computes premarket and RTH metrics
   - Calculates $ P/L and percentages
   - Outputs metrics CSV

4. **Trades Report**: `trades_report.py`
   - Handles stopped-out trades correctly
   - Computes exact stop-loss price for short trades
   - Calculates realized PnL at exit
   - Includes optional profit targets

5. **Statistics**: `analysis/stats.py`
   - Uses explicitly defined metrics file path
   - Implements high-win-rate / fat-tail-loser logic
   - Produces day-by-day stats
   - Computes win vs loss count + avg winner vs avg loser per day

6. **Visualization**: `analysis/stats_viz.py` and `visualizer.py`
   - Generate charts and interactive visualizations
   - Export to PNG and HTML formats

## Requirements

- Python 3.x
- ib_insync (Interactive Brokers API wrapper)
- pandas
- matplotlib / plotly (for visualizations)

## Setup

1. Install dependencies:
```bash
pip install ib_insync pandas matplotlib plotly
```

2. Configure IB connection in `ib/ib_data_fetcher.py`:
   - `IB_HOST`: Default '127.0.0.1'
   - `IB_PORT`: Default 4001
   - Ensure IB TWS or IB Gateway is running

3. Add your trading alerts to `inputs/alerts.csv`

4. Run the pipeline:
```bash
cd ib
python main.py
```

5. Generate statistics:
```bash
cd analysis
python stats.py
```

## Notes

- The system is designed for short trading strategies
- Stop-loss calculations are handled automatically
- All metrics include both premarket and regular trading hours data
- Output files are timestamped for easy tracking

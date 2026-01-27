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
├── ui/
│   ├── app.py              # Streamlit web UI dashboard
│   ├── run_ui.bat          # Windows launcher script
│   └── run_ui.sh           # Linux/Mac launcher script
├── data/
│   ├── raw/                # Raw CSV data files
│   └── processed/          # Generated metrics and reports
├── requirements.txt         # Python dependencies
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

- Python 3.8 or higher
- Virtual environment (recommended)
- ib_insync (Interactive Brokers API wrapper)
- pandas
- matplotlib / plotly (for visualizations)
- streamlit (for web UI)

## Initial Setup (First Time)

When cloning this repository to a new PC, follow these steps:

### 1. Create a Virtual Environment

**Windows (PowerShell):**
```powershell
python -m venv .venv
```

**Linux/Mac:**
```bash
python3 -m venv .venv
```

### 2. Activate the Virtual Environment

**Windows (PowerShell):**
```powershell
.\.venv\Scripts\Activate.ps1
```

**Windows (Command Prompt):**
```cmd
.venv\Scripts\activate.bat
```

**Linux/Mac:**
```bash
source .venv/bin/activate
```

### 3. Install Dependencies

Once the virtual environment is activated, install all required packages:

```bash
pip install -r requirements.txt
```

**Note:** The virtual environment (`.venv` folder) is not included in Git (by design). Each user must create their own virtual environment and install dependencies. This ensures a clean, isolated environment for the project.

## Setup

2. Configure IB connection in `ib/ib_data_fetcher.py`:
   - `IB_HOST`: Default '127.0.0.1'
   - `IB_PORT`: Default 4001
   - Ensure IB TWS or IB Gateway is running

3. Add your trading alerts to `inputs/alerts.csv`

4. Run the pipeline:
```bash
# Make sure virtual environment is activated
cd ib
python main.py
```

5. Generate statistics:
```bash
cd analysis
python stats.py
```

**Note:** Always ensure your virtual environment is activated when running Python scripts. If you see import errors, activate the virtual environment first.

## Web UI Dashboard

The project includes an interactive Streamlit dashboard for visualizing results and adjusting trading parameters.

### Launch the UI:

**Important:** Make sure your virtual environment is activated before running the UI.

**Windows (PowerShell) - Recommended:**
```powershell
# Activate virtual environment first
.\.venv\Scripts\Activate.ps1

# Then run Streamlit
streamlit run ui/app.py
```

**Windows (Alternative - Direct):**
```powershell
# Use virtual environment's Python directly
.\.venv\Scripts\python.exe -m streamlit run ui/app.py
```

**Windows (Batch Script):**
```bash
ui\run_ui.bat
```
*Note: The batch script may need to be updated to use the virtual environment's Python.*

**Linux/Mac:**
```bash
# Activate virtual environment first
source .venv/bin/activate

# Then run Streamlit
streamlit run ui/app.py
```

**Or using the shell script:**
```bash
chmod +x ui/run_ui.sh
./ui/run_ui.sh
```

### Troubleshooting

**Issue:** `streamlit: command not found` or `ModuleNotFoundError: No module named 'streamlit'`

**Solution:** 
1. Make sure you've created and activated the virtual environment (see Initial Setup above)
2. Verify Streamlit is installed: `pip list | grep streamlit`
3. If not installed, run: `pip install -r requirements.txt`
4. Always activate the virtual environment before running commands, or use the virtual environment's Python directly: `.\.venv\Scripts\python.exe -m streamlit run ui/app.py`

### UI Features:

- **Interactive Visualizations**: View all trading metrics in interactive charts
  - Cumulative P&L / Equity Curve
  - Daily Net P&L
  - Wins vs Losses per day
  - Average Winner vs Average Loser
  - Individual Trade P&L Scatter
  - Exit Reason Distribution
  - Stop Loss Analysis

- **Adjustable Parameters**:
  - **Stop Loss Percentage**: Adjust the stop loss threshold (default: 200%)
  - **Position Value**: Set dollar value per position (default: $500)
  - **Profit Target**: Optional profit target percentage

- **Real-time Recalculation**: Click "Recalculate Trades" to see how parameter changes affect your strategy performance

- **Data Export**: Download updated trades and statistics as CSV files

- **Summary Statistics**: View key metrics including:
  - Total trades, wins, losses
  - Win rate
  - Total P&L
  - Average winner/loser
  - BATS ratio

## Notes

- The system is designed for short trading strategies
- Stop-loss calculations are handled automatically
- All metrics include both premarket and regular trading hours data
- Output files are timestamped for easy tracking

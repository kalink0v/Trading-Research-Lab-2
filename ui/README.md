# Trading Strategy Backtesting UI

Interactive web dashboard for visualizing trading strategy performance and adjusting parameters.

## Quick Start

1. **Install dependencies** (if not already installed):
```bash
pip install -r ../requirements.txt
```

2. **Launch the UI**:

   **Windows:**
   ```bash
   run_ui.bat
   ```

   **Linux/Mac:**
   ```bash
   chmod +x run_ui.sh
   ./run_ui.sh
   ```

   **Or directly:**
   ```bash
   streamlit run app.py
   ```

3. **Open your browser** - Streamlit will automatically open at `http://localhost:8501`

## Features

### Interactive Controls
- **Stop Loss Percentage**: Adjust stop loss threshold (default: 200%)
- **Position Value**: Set dollar amount per trade (default: $500)
- **Profit Target**: Optional profit target percentage

### Visualizations
- Cumulative P&L / Equity Curve
- Daily Net P&L
- Wins vs Losses per day
- Average Winner vs Average Loser
- Individual Trade P&L Scatter Plot
- Exit Reason Distribution
- Stop Loss Analysis

### Data Management
- Upload custom metrics CSV files
- Auto-load latest metrics file from `data/processed/`
- Download recalculated trades and statistics as CSV

## Usage

1. **Load Data**: 
   - The UI automatically loads the latest metrics file from `data/processed/`
   - Or upload a custom CSV file using the file uploader in the sidebar

2. **Adjust Parameters**:
   - Modify stop loss percentage, position value, or profit target in the sidebar
   - Click "🔄 Recalculate Trades" to see updated results

3. **View Results**:
   - Check summary statistics at the top
   - Explore visualizations in the tabs
   - Review detailed data tables at the bottom

4. **Export Data**:
   - Download updated trades or daily statistics as CSV files

## Notes

- Make sure you've run the data pipeline (`ib/main.py`) first to generate metrics files
- Changes to parameters are applied immediately when you click "Recalculate Trades"
- All calculations are done in real-time based on your input parameters

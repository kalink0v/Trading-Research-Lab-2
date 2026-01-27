# Trading Strategy Backtesting UI

Interactive web dashboard for visualizing trading strategy performance and adjusting parameters.

## Quick Start

### First Time Setup

1. **Create and activate virtual environment** (if not already done):
   
   **Windows (PowerShell):**
   ```powershell
   # From project root
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   
   **Linux/Mac:**
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

2. **Install dependencies**:
   ```bash
   pip install -r ../requirements.txt
   ```

### Launch the UI

**Important:** Always activate your virtual environment before running the UI.

**Windows (PowerShell) - Recommended:**
```powershell
# From project root, activate virtual environment
.\.venv\Scripts\Activate.ps1

# Navigate to ui directory
cd ui

# Run Streamlit
streamlit run app.py
```

**Windows (Alternative - Direct):**
```powershell
# Use virtual environment's Python directly (from project root)
.\.venv\Scripts\python.exe -m streamlit run ui/app.py
```

**Windows (Batch Script):**
```bash
ui\run_ui.bat
```
*Note: May need to be updated to use virtual environment's Python.*

**Linux/Mac:**
```bash
# Activate virtual environment
source .venv/bin/activate

# Run Streamlit
cd ui
streamlit run app.py
```

**Or using the shell script:**
```bash
chmod +x ui/run_ui.sh
./ui/run_ui.sh
```

3. **Open your browser** - Streamlit will automatically open at `http://localhost:8501`

### Troubleshooting

**"streamlit: command not found" or "ModuleNotFoundError: No module named 'streamlit'"**

This means Streamlit is not installed or the virtual environment is not activated.

**Solution:**
1. Activate your virtual environment: `.\.venv\Scripts\Activate.ps1` (Windows) or `source .venv/bin/activate` (Linux/Mac)
2. Install dependencies: `pip install -r requirements.txt`
3. Verify installation: `pip list | grep streamlit`
4. Run using virtual environment's Python: `.\.venv\Scripts\python.exe -m streamlit run ui/app.py`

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

from ib_data_fetcher import fetch_alerts, fetch_or_load_bars, disconnect_ib
from metrics_calculator import process_alerts
import os
from datetime import datetime

ALERTS_FILE = '../inputs/alerts.csv'
OUTPUT_DIR = '../data/processed'
os.makedirs(OUTPUT_DIR, exist_ok=True)

alerts = fetch_alerts(ALERTS_FILE)

# Use cached raw data when available; only hit IB for new alerts
metrics_df = process_alerts(alerts, fetch_or_load_bars)

# Save
timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
metrics_df.to_csv(os.path.join(OUTPUT_DIR, f'metrics_{timestamp}.csv'), index=False)
print(f"Metrics saved: metrics_{timestamp}.csv")

disconnect_ib()

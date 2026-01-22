from ib_insync import *
import pandas as pd

ib = IB()
ib.connect('127.0.0.1', 4001, clientId=2)  # Live, Read-Only

# Example stock
contract = Stock('AAPL', 'SMART', 'USD')
ib.qualifyContracts(contract)

# Pull 1 day of 5-min bars
bars = ib.reqHistoricalData(
    contract,
    endDateTime='20260121 16:00:00',  # Change date if needed
    durationStr='1 D',
    barSizeSetting='5 mins',
    whatToShow='TRADES',
    useRTH=False,    # include premarket
    formatDate=1
)

# Convert to DataFrame
df = util.df(bars)
print(df.head(10))  # first 10 rows
print(df.tail(10))  # last 10 rows

ib.disconnect()

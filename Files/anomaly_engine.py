import pandas as pd
import numpy as np
from sqlalchemy import create_engine
import urllib.parse

# --- 1. Database Connection ---
DB_USER = "root"
DB_PASSWORD = urllib.parse.quote_plus("False@right#12") 
DB_HOST = "localhost"
DB_PORT = "3306"
DB_NAME = "retail" 

connection_string = f"mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(connection_string)

# --- 2. SQL Extraction (Transactions & Campaigns) ---
print("Extracting metrics and business context...")
# We keep the 7-day rolling average in SQL for speed, but remove the standard deviation 
# since we are moving to a Median/MAD approach in Python.
sql_query = """
WITH DailyStoreMetrics AS (
    SELECT DATE(timestamp) AS sales_date, store_id, SUM(quantity_sold) AS daily_volume, SUM(total_revenue) AS daily_revenue, AVG(discount_applied) AS avg_discount
    FROM transactions GROUP BY sales_date, store_id
),
RollingStats AS (
    SELECT sales_date, store_id, daily_revenue, avg_discount,
        AVG(daily_revenue) OVER(PARTITION BY store_id ORDER BY sales_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS rolling_7d_avg
    FROM DailyStoreMetrics
)
SELECT * FROM RollingStats ORDER BY store_id, sales_date;
"""
df = pd.read_sql(sql_query, engine)
campaigns_df = pd.read_sql("SELECT * FROM active_campaigns", engine)

# Convert dates for accurate comparison
df['sales_date'] = pd.to_datetime(df['sales_date'])
campaigns_df['start_date'] = pd.to_datetime(campaigns_df['start_date'])
campaigns_df['end_date'] = pd.to_datetime(campaigns_df['end_date'])

# --- 3. Mathematical Thresholds (Custom Statistical Engine) ---
print("Applying non-normal statistical sensors...")

# REVENUE: 30-Day Rolling MAD & Robust Z-Score
df['rev_deviation'] = df['daily_revenue'] - df['rolling_7d_avg']

# Calculate 30-day rolling median of the deviation per store
df['rolling_median'] = df.groupby('store_id')['rev_deviation'].transform(lambda x: x.rolling(30, min_periods=1).median())

# Calculate 30-day rolling Median Absolute Deviation (MAD)
def calc_mad(x):
    return np.median(np.abs(x - np.median(x)))

df['rolling_mad'] = df.groupby('store_id')['rev_deviation'].transform(lambda x: x.rolling(30, min_periods=1).apply(calc_mad, raw=True))

epsilon = 1e-6
df['robust_z_score'] = 0.6745 * (df['rev_deviation'] - df['rolling_median']) / (df['rolling_mad'] + epsilon)
df['revenue_anomaly'] = df['robust_z_score'].abs() > 3.5

# DISCOUNT: Zero-Filtered, Log-Transformed Rolling IQR
df['discount_anomaly'] = False
active_mask = df['avg_discount'] > 0

if active_mask.sum() > 0:
    # Apply log1p transformation to fix right-skew on active discounts
    df.loc[active_mask, 'log_discount'] = np.log1p(df.loc[active_mask, 'avg_discount'])
    
    # Calculate Rolling 30-day Q1 and Q3 on the normalized data per store
    df.loc[active_mask, 'rolling_q1'] = df[active_mask].groupby('store_id')['log_discount'].transform(lambda x: x.rolling(30, min_periods=1).quantile(0.25))
    df.loc[active_mask, 'rolling_q3'] = df[active_mask].groupby('store_id')['log_discount'].transform(lambda x: x.rolling(30, min_periods=1).quantile(0.75))
    
    df.loc[active_mask, 'iqr'] = df.loc[active_mask, 'rolling_q3'] - df.loc[active_mask, 'rolling_q1']
    df.loc[active_mask, 'upper_fence'] = df.loc[active_mask, 'rolling_q3'] + 1.5 * df.loc[active_mask, 'iqr']
    
    # Flag breaches
    df.loc[active_mask, 'discount_anomaly'] = df.loc[active_mask, 'log_discount'] > df.loc[active_mask, 'upper_fence']

# --- 4. Contextual Business Logic & Telemetry Logging ---
print("Cross-referencing anomalies with active marketing campaigns...")
logs = []
for index, row in df[df['revenue_anomaly'] | df['discount_anomaly']].iterrows():
    sales_date = row['sales_date']
    
    # Check if this date falls inside any active campaign
    active_promo = campaigns_df[(campaigns_df['start_date'] <= sales_date) & (campaigns_df['end_date'] >= sales_date)]
    is_planned_event = not active_promo.empty
    
    if row['revenue_anomaly']:
        if is_planned_event:
            logs.append({'timestamp': sales_date, 'event_type': 'PLANNED_SPIKE', 'error_code': 'INFO_01', 'description': f"Expected volume spike at {row['store_id']} due to {active_promo['campaign_name'].iloc[0]}."})
        else:
            logs.append({'timestamp': sales_date, 'event_type': 'REVENUE_SPIKE', 'error_code': 'ERR_VOL_01', 'description': f"Unexpected volume anomaly at {row['store_id']}. RCA required."})
            
    if row['discount_anomaly']:
        if is_planned_event:
            logs.append({'timestamp': sales_date, 'event_type': 'PLANNED_DISCOUNT', 'error_code': 'INFO_02', 'description': f"Expected 100% discount at {row['store_id']} for {active_promo['campaign_name'].iloc[0]}."})
        else:
            logs.append({'timestamp': sales_date, 'event_type': 'DISCOUNT_GLITCH', 'error_code': 'ERR_PRC_02', 'description': f"Pricing logic anomaly at {row['store_id']}. Avg Discount: {row['avg_discount']:.0%}"})

# --- 5. Push Alerts ---
if logs:
    pd.DataFrame(logs).to_sql('system_logs', con=engine, if_exists='append', index=False)
    print(f"Logged {len(logs)} contextual RCA alerts.")
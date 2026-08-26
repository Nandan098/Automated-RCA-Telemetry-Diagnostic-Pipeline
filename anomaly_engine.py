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
# (Using the same heavy SQL query from the previous step)
sql_query = """
WITH DailyStoreMetrics AS (
    SELECT DATE(timestamp) AS sales_date, store_id, SUM(quantity_sold) AS daily_volume, SUM(total_revenue) AS daily_revenue, AVG(discount_applied) AS avg_discount
    FROM transactions GROUP BY sales_date, store_id
),
RollingStats AS (
    SELECT sales_date, store_id, daily_revenue, avg_discount,
        AVG(daily_revenue) OVER(PARTITION BY store_id ORDER BY sales_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW) AS rolling_7d_avg,
        COALESCE(STDDEV_SAMP(daily_revenue) OVER(PARTITION BY store_id ORDER BY sales_date ROWS BETWEEN 6 PRECEDING AND CURRENT ROW), 1) AS rolling_7d_stddev
    FROM DailyStoreMetrics
)
SELECT sales_date, store_id, daily_revenue, avg_discount, rolling_7d_avg,
    ABS(daily_revenue - rolling_7d_avg) / rolling_7d_stddev AS sql_calculated_z_score
FROM RollingStats ORDER BY store_id, sales_date;
"""
df = pd.read_sql(sql_query, engine)
campaigns_df = pd.read_sql("SELECT * FROM active_campaigns", engine)

# Convert dates for accurate comparison
df['sales_date'] = pd.to_datetime(df['sales_date'])
campaigns_df['start_date'] = pd.to_datetime(campaigns_df['start_date'])
campaigns_df['end_date'] = pd.to_datetime(campaigns_df['end_date'])

# --- 3. Mathematical Thresholds ---
df['revenue_anomaly'] = df['sql_calculated_z_score'] > 3

def detect_anomalies_iqr(data, column):
    Q1 = np.percentile(data[column], 25)
    Q3 = np.percentile(data[column], 75)
    IQR = Q3 - Q1
    return (data[column] < (Q1 - 1.5 * IQR)) | (data[column] > (Q3 + 1.5 * IQR))

df['discount_anomaly'] = detect_anomalies_iqr(df, 'avg_discount')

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
import uuid
from datetime import datetime, timedelta
import numpy as np
import pandas as pd
from sqlalchemy import create_engine
import urllib.parse # Import the URL parser

# --- 1. Hardcoded MySQL Connection Configuration ---
DB_USER = "root"
# URL-encode the password to safely handle the @ and # symbols
DB_PASSWORD = urllib.parse.quote_plus("False@right#12") 
DB_HOST = "localhost"
DB_PORT = "3306"
DB_NAME = "retail" # Updated to match your database name

print(f"Connecting to database: {DB_NAME} on port {DB_PORT}...")
connection_string = f"mysql+mysqlconnector://{DB_USER}:{DB_PASSWORD}@{DB_HOST}:{DB_PORT}/{DB_NAME}"
engine = create_engine(connection_string)

# (The rest of the script remains exactly the same)
# --- 2. Generate Baseline Synthetic Retail Data ---
print("Generating baseline retail data...")
np.random.seed(42)
num_records = 5000

dates = [datetime.now() - timedelta(days=x) for x in range(num_records)]

data = {
    "transaction_id": [str(uuid.uuid4()) for _ in range(num_records)],
    "timestamp": dates,
    "store_id": np.random.choice(["ST-01", "ST-02", "ST-03"], num_records),
    "sku_id": np.random.choice(["SKU-A", "SKU-B", "SKU-C"], num_records),
    "quantity_sold": np.random.normal(loc=5, scale=2, size=num_records).astype(int),
    "discount_applied": np.random.choice([0.0, 0.1, 0.2], num_records),
}

df = pd.DataFrame(data)
df["quantity_sold"] = df["quantity_sold"].apply(lambda x: max(1, x))
df["total_revenue"] = (df["quantity_sold"] * 150.0) * (1 - df["discount_applied"])

# --- 3. Inject Anomalies for Troubleshooting ---
print("Injecting mathematical anomalies for the custom detection model...")
anomaly_indices = df.sample(frac=0.02).index

# Glitch 1: Large volume anomalies (Simulating pipeline or sensor spikes)
df.loc[anomaly_indices[: len(anomaly_indices) // 2], "quantity_sold"] *= 50
df.loc[anomaly_indices[: len(anomaly_indices) // 2], "total_revenue"] *= 50

# Glitch 2: 100% discount anomalies (Simulating pricing engine bugs)
df.loc[anomaly_indices[len(anomaly_indices) // 2 :], "discount_applied"] = 1.0
df.loc[anomaly_indices[len(anomaly_indices) // 2 :], "total_revenue"] = 0.0

# --- 4. Batch Load into MySQL ---
print(f"Connecting to MySQL database '{DB_NAME}' at {DB_HOST}...")
try:
    df.to_sql("transactions", con=engine, if_exists="append", index=False, chunksize=1000)
    print(f"Success! {num_records} records have been loaded into the database.")
except Exception as e:
    print(f"Database error: {e}")

df.to_csv("transactions.csv",index=False)
df1=pd.read_csv("Dataset\Retail_Transaction_Dataset.csv")
df1.to_csv("Retail_dataset.csv",index=False)
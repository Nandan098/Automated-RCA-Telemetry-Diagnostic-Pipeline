# Automated RCA & Telemetry Diagnostic Pipeline

An enterprise-grade, end-to-end telemetry and Root Cause Analysis (RCA) pipeline built for B2B SaaS retail supply chain environments. This project simulates real-time transaction monitoring, uses advanced SQL for data aggregation, applies custom statistical thresholds to catch system anomalies, and provides an interactive diagnostic UI.

---

## Architecture & Tech Stack
* **Database & Storage:** MySQL (Relational schema for raw transactions, system logs, and marketing campaigns).
* **Data Engineering & SQL:** SQLAlchemy, MySQL Connector, Common Table Expressions (CTEs), and Window Functions (`OVER (PARTITION BY)`).
* **Statistical Modeling:** Python, NumPy, Pandas (Rolling 7-day Z-Scores and Interquartile Range calculations).
* **Frontend Visualization:** Streamlit & Plotly (Interactive telemetry dashboard).

---

## System Workflow

1. **Synthetic Data Generation (`generate_data.py`):** 
   * Generates a baseline stream of e-commerce retail transactions across multiple stores and SKUs.
   * Intentionally injects 2% anomalies (massive volume spikes and 100% discount pricing bugs) to simulate real-world pipeline failures.
2. **Heavy SQL Processing & Telemetry Engine (`anomaly_engine.py`):**
   * Executes a multi-stage SQL query utilizing **CTEs** and **Window Functions** to compute native rolling 7-day metrics directly within MySQL.
   * Applies a **Z-Score** ($Z = \frac{X - \mu}{\sigma}$) for revenue spikes and an **Interquartile Range (IQR)** model for discount anomalies.
   * **Business Context Suppression:** Cross-references anomalies against an `active_campaigns` table to automatically suppress false positives caused by scheduled marketing events.
   * Logs verified errors into a structured `system_logs` table.
3. **Diagnostic Dashboard (`dashboard.py`):**
   * Pulls real-time metrics and system alerts into a Streamlit web application.
   * Provides on-call analysts with interactive filtering to isolate errors and drive cross-functional issue resolution.

---

## Key Mathematical Logic

* **Rolling Averages:** To account for natural retail seasonality (e.g., weekend spikes), the engine compares daily performance strictly against a moving 7-day average rather than an all-time historical mean.
* **Z-Score Thresholding ($Z > 3$):** Flags volume anomalies that fall outside 99.7% of normal store volatility.
* **IQR for Pricing Bugs:** Ignores extreme skews by establishing strict boundaries based on the middle 50% of discount distributions ($Q3 + 1.5 \times IQR$).

---

##  Project Structure
```text
RCA-Pipeline/
│
├── generate_data.py      # Seeds baseline retail data and injects synthetic anomalies
├── anomaly_engine.py     # Executes SQL CTEs, rolling window math, and contextual filtering
├── dashboard.py          # Streamlit diagnostic UI for real-time telemetry monitoring
└── README.md             # Project documentation and architectural overview
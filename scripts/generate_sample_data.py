"""Create synthetic data with the Kaggle dataset's columns, size and date range."""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.config import RAW_DIR

ROWS = 32_065  # hourly, 2021-01-01 to 2024-08-29
OUTPUT = RAW_DIR / "sample_synthetic_logistics.csv"


def generate(rows: int = ROWS, seed: int = 42) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    unit = lambda: rng.uniform(0, 1, rows)
    delay = rng.beta(2, 1.2, rows)
    disruption = np.clip(delay * 0.6 + unit() * 0.4, 0, 1)
    risk = np.select([disruption > 0.65, disruption > 0.4], ["High Risk", "Moderate Risk"], "Low Risk")
    df = pd.DataFrame({
        "timestamp": pd.date_range("2021-01-01", periods=rows, freq="h"),
        "vehicle_gps_latitude": rng.uniform(32.5, 35.5, rows),
        "vehicle_gps_longitude": rng.uniform(-119.5, -116.0, rows),
        "fuel_consumption_rate": rng.uniform(5, 20, rows),
        "eta_variation_hours": rng.normal(1, 1.5, rows),
        "traffic_congestion_level": rng.uniform(0, 10, rows),
        "warehouse_inventory_level": rng.uniform(0, 1000, rows),
        "loading_unloading_time": rng.uniform(0.5, 5, rows),
        "handling_equipment_availability": unit(),
        "order_fulfillment_status": unit(),
        "weather_condition_severity": unit(),
        "port_congestion_level": rng.uniform(0, 10, rows),
        "shipping_costs": rng.uniform(100, 1000, rows),
        "supplier_reliability_score": unit(),
        "lead_time_days": rng.uniform(1, 15, rows),
        "historical_demand": rng.uniform(100, 10000, rows),
        "iot_temperature": rng.normal(2, 4, rows),
        "cargo_condition_status": unit(),
        "route_risk_level": rng.uniform(0, 10, rows),
        "customs_clearance_time": rng.uniform(0.5, 5, rows),
        "driver_behavior_score": unit(),
        "fatigue_monitoring_score": unit(),
        "disruption_likelihood_score": disruption,
        "delay_probability": delay,
        "risk_classification": risk,
        "delivery_time_deviation": rng.normal(2, 3, rows),
    })
    numeric = df.select_dtypes("number").columns
    df[numeric] = df[numeric].round(4)
    return df


if __name__ == "__main__":
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    generate().to_csv(OUTPUT, index=False)
    print(f"Wrote {ROWS:,} synthetic rows to {OUTPUT}")

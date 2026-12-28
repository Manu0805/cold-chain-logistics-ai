"""Reproduce the data findings in docs/case_study.md. Run: python scripts/profile_data.py"""

import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ["APP_MODE"] = "easy"
from src.easy import data_source, fleet_engine


def hop_distance_km(df: pd.DataFrame) -> pd.Series:
    """Great-circle distance between each record and the one before it."""
    lat, lon = np.radians(df.latitude), np.radians(df.longitude)
    a = (np.sin(lat.diff() / 2) ** 2
         + np.cos(lat) * np.cos(lat.shift()) * np.sin(lon.diff() / 2) ** 2)
    return (2 * 6371 * np.arcsin(np.sqrt(a))).dropna()


def main() -> None:
    df = pd.read_sql("SELECT * FROM fleet ORDER BY recorded_at_utc", fleet_engine())
    time = pd.to_datetime(df.recorded_at_utc)
    temp = df.cargo_temperature_c
    share = lambda mask: f"{mask.sum():,} ({mask.mean():.1%})"
    correlation = df.select_dtypes("number").corr().abs().to_numpy(copy=True)
    np.fill_diagonal(correlation, 0)

    print(f"Source: {data_source()}, {len(df):,} records, {time.min()} to {time.max()}")
    print(f"Missing values: {df.isna().sum().sum()}, repeated hours: {time.duplicated().sum()}, "
          f"gaps: {(time.diff().dropna() != pd.Timedelta('1h')).sum()}")
    print(f"Latitude {df.latitude.min():.1f} to {df.latitude.max():.1f}, "
          f"longitude {df.longitude.min():.1f} to {df.longitude.max():.1f}")
    print(f"Median distance between consecutive hours: {hop_distance_km(df).median():,.0f} km")
    print(f"Below 0°C: {share(temp < 0)}")
    print(f"0 to 4°C:  {share(temp.between(0, 4))}")
    print(f"Above 4°C: {share(temp > 4)}")
    print(f"Port congestion above 7: {share(df.port_congestion_index > 7)}")
    print(f"High Risk and delay probability above 0.75: "
          f"{share((df.risk_classification == 'High Risk') & (df.delay_probability > 0.75))}")
    print(f"Strongest correlation between any two measurements: {correlation.max():.3f}")
    print("Disruption score range per risk class:")
    print(df.groupby("risk_classification").disruption_likelihood.agg(["min", "max", "count"]).round(3).to_string())


if __name__ == "__main__":
    main()

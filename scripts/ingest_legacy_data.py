"""Load the logistics CSV into SQL Server, standing in for the client's legacy system."""

import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import text

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from src.config import RAW_DIR, database_name, require, sql_engine

TABLE = "TBL_SC_FLEET_HISTO"

# Deliberately cryptic names, as found in real legacy schemas.
COLUMN_MAP = {
    "timestamp": "TS_UTC",
    "vehicle_gps_latitude": "V_LAT",
    "vehicle_gps_longitude": "V_LON",
    "fuel_consumption_rate": "FUEL_RT",
    "eta_variation_hours": "ETA_VAR_HR",
    "traffic_congestion_level": "TRF_CNG_LVL",
    "warehouse_inventory_level": "WH_INV_LVL",
    "loading_unloading_time": "LD_UNLD_TM",
    "handling_equipment_availability": "HNDL_EQ_AVL",
    "order_fulfillment_status": "ORD_FUL_STS",
    "weather_condition_severity": "WX_SEV_IDX",
    "port_congestion_level": "PRT_CNG_IDX",
    "shipping_costs": "SHP_CST_USD",
    "supplier_reliability_score": "SUP_REL_SCR",
    "lead_time_days": "LD_TM_DAYS",
    "historical_demand": "HIST_DMND",
    "iot_temperature": "I_TMP_VAL_C",
    "cargo_condition_status": "CRG_CND_STS",
    "route_risk_level": "RTE_RSK_LVL",
    "customs_clearance_time": "CSTM_CLR_TM",
    "driver_behavior_score": "DRV_BHV_SCR",
    "fatigue_monitoring_score": "FTG_MON_SCR",
    "disruption_likelihood_score": "DSRPT_SCR",
    "delay_probability": "DLY_PROB",
    "risk_classification": "RSK_CLS",
    "delivery_time_deviation": "DLV_TM_DEV",
}


def find_csv() -> Path:
    files = sorted(RAW_DIR.glob("*.csv"))
    real = [f for f in files if not f.name.startswith("sample_")]
    if not files:
        sys.exit(f"No CSV in {RAW_DIR}. See data/source/data.txt, or run scripts/generate_sample_data.py")
    if len(real) > 1:
        sys.exit(f"More than one CSV in {RAW_DIR}; keep only the one to load.")
    return (real or files)[0]


def main() -> None:
    csv_path = find_csv()
    df = pd.read_csv(csv_path)
    missing = set(COLUMN_MAP) - set(df.columns)
    if missing:
        sys.exit(f"{csv_path.name} is missing columns: {sorted(missing)}")
    df = df[list(COLUMN_MAP)].rename(columns=COLUMN_MAP)
    df["TS_UTC"] = pd.to_datetime(df["TS_UTC"])
    df["SYS_INGEST_FLG"] = 1

    user, password = require("SQL_ADMIN_USER"), require("SQL_ADMIN_PASSWORD")
    db = database_name()
    if not db.replace("_", "").isalnum():
        sys.exit("SQL_DATABASE may contain only letters, digits and underscores.")
    master = sql_engine(user, password, "master", isolation_level="AUTOCOMMIT")
    with master.connect() as conn:
        conn.execute(text(f"IF DB_ID('{db}') IS NULL CREATE DATABASE [{db}]"))

    engine = sql_engine(user, password, fast_executemany=True)
    df.to_sql(TABLE, engine, schema="dbo", if_exists="replace", index=False, chunksize=5000)
    print(f"Loaded {len(df):,} rows from {csv_path.name} into {db}.dbo.{TABLE}")


if __name__ == "__main__":
    main()

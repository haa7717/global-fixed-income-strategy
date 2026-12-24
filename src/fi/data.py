"""원자료 읽기. data/raw는 저장소에 올리지 않는다 (scripts/download_data.py로 받음)."""
import json
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

from .bonds import Bond

ROOT = Path(__file__).resolve().parents[2]
RAW, PUB, RES = ROOT / "data/raw", ROOT / "data/public", ROOT / "results"
CFG = json.loads((ROOT / "config/assumptions.json").read_text(encoding="utf-8"))
D = lambda s: date.fromisoformat(s)
TRADE, SETTLE, HORIZON = (D(CFG[k]) for k in ("trade_date", "settle_date", "horizon_date"))


def par_history():
    return pd.read_csv(PUB / "treasury_par_yields.csv", index_col=0)


def par_on(d):
    return par_history().loc[str(d), CFG["fred_ids"]].astype(float).tolist()


def treasury_prices():
    return pd.read_csv(PUB / "fedinvest_prices_2026-12-22.csv", dtype={"call_date": str})


def is_eom(d):
    return (d + timedelta(1)).day == 1


def treasury(row, id=None):
    m = datetime.strptime(row["maturity"], "%Y-%m-%d").date()
    return Bond(id or row["cusip"], float(row["coupon"]), m, eom=is_eom(m), extra={"cusip": row["cusip"], "clean": float(row["end_of_day"])})

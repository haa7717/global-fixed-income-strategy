"""data/raw의 원자료에서 재배포할 수 있는 미국 정부 자료만 골라 data/public에 저장한다.

ICE BofA OAS, Moody's Baa, Yahoo Finance 가격은 저장하지 않는다.
"""
import sys
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW, PUB = ROOT / "data/raw", ROOT / "data/public"
PUB.mkdir(parents=True, exist_ok=True)
ids = ["DGS3MO", "DGS6MO", "DGS1", "DGS2", "DGS3", "DGS5", "DGS7", "DGS10", "DGS20", "DGS30"]
f = pd.read_csv(RAW / "fred_daily.csv", index_col=0)
cols = {i: (f[i] if i in f else pd.read_csv(RAW / f"{i}.csv", index_col=0)[i]) for i in ids}
par = pd.DataFrame(cols).dropna().loc["2026-09-15":]
par.index.name = "date"
par.to_csv(PUB / "treasury_par_yields.csv")
f[["DGS2", "DGS5", "DGS10", "DGS30", "DTB3"]].dropna(how="all").to_csv(PUB / "h15_rates_history.csv")
p = pd.read_csv(RAW / "fedinvest_20261222.psv", sep="|")
o = pd.DataFrame({"cusip": p["CUSIP"], "type": p["SECURITY TYPE"].str.replace("MARKET BASED ", ""), "coupon": p["RATE"].str.rstrip("%").astype(float),
                  "maturity": [datetime.strptime(x, "%m/%d/%Y").date() for x in p["MATURITY DATE"]], "call_date": p["CALL DATE"],
                  "buy": p["BUY"], "sell": p["SELL"], "end_of_day": p["END OF DAY"]})
o.to_csv(PUB / "fedinvest_prices_2026-12-22.csv", index=False)
g = pd.read_csv(RAW / "gsw_recent.csv", index_col=0)
g.to_csv(PUB / "gsw_yield_curve_recent.csv")
h = pd.concat([pd.read_csv(RAW / f"{i}.csv", index_col=0) for i in ("HQMCB5YR", "HQMCB10YR")], axis=1)
h.to_csv(PUB / "treasury_hqm_corporate_spot.csv")
macro = pd.concat([pd.read_csv(RAW / f"{i}.csv", index_col=0) for i in ("CPIAUCSL", "CPILFESL", "PCEPI", "PCEPILFE", "UNRATE", "PAYEMS")], axis=1).sort_index()
macro.to_csv(PUB / "macro_monthly.csv")
pd.concat([pd.read_csv(RAW / f"{i}.csv", index_col=0) for i in ("DFEDTARL", "DFEDTARU", "DFF", "T10YIE", "DFII10")], axis=1).sort_index().loc["2026-09-15":].to_csv(PUB / "policy_and_real_rates.csv")
print("저장:", *sorted(x.name for x in PUB.glob("*.csv")), file=sys.stdout)

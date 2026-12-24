"""원자료를 data/raw에 내려받는다. Colab과 로컬에서 실행된다.

    python scripts/download_data.py

FRED와 연준은 공식 CSV, 국채 종목 가격은 TreasuryDirect FedInvest에서 받는다. ETF 수정종가는 Yahoo Finance이며 저장소에 올리지 않는다.
FedInvest 자동 요청이 막히면 https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate 에서 2026-12-22를 조회해 표를
data/raw/fedinvest_20261222.psv(구분자 |)로 저장한다. data/public에 이미 추린 파일이 있으므로 국채 분석만 재현할 때는 이 스크립트가 필요 없다.
"""
import io
from pathlib import Path

import pandas as pd
import requests

RAW = Path(__file__).resolve().parents[1] / "data/raw"
RAW.mkdir(parents=True, exist_ok=True)
UA = {"User-Agent": "Mozilla/5.0"}
END = "2026-12-23"


def fred(ids, start):
    r = requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv", params={"id": ",".join(ids), "cosd": start, "coed": END}, headers=UA, timeout=60)
    r.raise_for_status()
    d = pd.read_csv(io.StringIO(r.text), index_col=0)
    d.index.name = "DATE"
    return d[(d.index >= start) & (d.index <= END)]


def main():
    fred(["DGS2", "DGS5", "DGS10", "DGS30", "BAA10Y", "DTB3"], "2007-12-01").to_csv(RAW / "fred_daily.csv")
    for i in ("CPIAUCSL", "CPILFESL", "PCEPI", "PCEPILFE", "UNRATE", "PAYEMS", "HQMCB5YR", "HQMCB10YR"):
        fred([i], "2025-09-01").dropna().to_csv(RAW / f"{i}.csv")
    for i in ("DFEDTARL", "DFEDTARU", "DFF", "SOFR", "T10YIE", "DFII10", "DGS3MO", "DGS6MO", "DGS1", "DGS3", "DGS7", "DGS20"):
        fred([i], "2026-09-15").dropna().to_csv(RAW / f"{i}.csv")
    t = requests.get("https://www.federalreserve.gov/data/yield-curve-tables/feds200628.csv", headers=UA, timeout=120).text
    g = pd.read_csv(io.StringIO(t[t.index("Date,"):]), index_col=0).loc["2026-09-01":]
    g[[c for c in g if c.startswith(("BETA", "TAU")) or (c.startswith("SVENY") and c[5:].isdigit()) or c in [f"SVENPY{n:02d}" for n in (1, 2, 3, 5, 7, 10, 20, 30)]]].to_csv(RAW / "gsw_recent.csv")
    try:
        s = requests.Session()
        u = "https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate"
        import re
        tok = re.search(r'name="_csrf"[^>]*value="([^"]+)"', s.get(u, headers=UA, timeout=60).text)
        r = s.post(u, data={"priceDate": "2026-12-22", "submit": "Show Prices", **({"_csrf": tok.group(1)} if tok else {})}, headers=UA, timeout=60)
        d = pd.read_html(io.StringIO(r.text), flavor="lxml")[0]
        d.columns = ["CUSIP", "SECURITY TYPE", "RATE", "MATURITY DATE", "CALL DATE", "BUY", "SELL", "END OF DAY"]
        d[d["SECURITY TYPE"].isin(["MARKET BASED NOTE", "MARKET BASED BOND"])].to_csv(RAW / "fedinvest_20261222.psv", sep="|", index=False)
    except Exception as e:  # noqa: BLE001
        print("FedInvest 자동 다운로드 실패. 문서 상단의 수동 절차를 이용:", e)
    import yfinance as yf
    p = yf.download(["SHY", "IEF", "TLT", "LQD", "HYG"], start="2008-01-01", end="2026-12-24", auto_adjust=False, progress=False)["Adj Close"]
    p = p[["SHY", "IEF", "TLT", "LQD", "HYG"]].dropna()
    p.index.name = "Date"
    p.to_csv(RAW / "etf_adjclose.csv")
    print("저장 완료:", len(list(RAW.iterdir())), "개 파일. 이어서 prepare_public_data.py, run_analysis.py 순으로 실행")


if __name__ == "__main__":
    main()

"""results, Excel, PDF, README의 핵심 숫자가 같은지 확인한다."""
import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
from openpyxl import load_workbook

R = Path(__file__).resolve().parents[1]
rd = lambda n: pd.read_csv(R / f"results/{n}.csv", encoding="utf-8-sig", index_col=0)
S = json.loads((R / "results/summary.json").read_text(encoding="utf-8"))
txt = {n: subprocess.run(["pdftotext", "-layout", str(R / f"reports/{n}.pdf"), "-"], capture_output=True, text=True).stdout for n in ("Fixed_Income_Research_Note", "Rates_Credit_Market_View")}
txt["README"] = (R / "README.md").read_text(encoding="utf-8")
ps, sc, cr, pf = rd("portfolio_summary"), rd("scenario_pnl_pct"), rd("carry_rolldown"), rd("etf_performance")
N, V, M = "Fixed_Income_Research_Note", "Rates_Credit_Market_View", "README"
items = [("듀레이션", f"{ps.loc['mod_dur', '포트폴리오']:.2f}", (N, M)), ("벤치마크 듀레이션", f"{ps.loc['mod_dur', '벤치마크']:.2f}", (N, M)), ("침체 손익", f"{sc.p_joint['경기침체']:.2f}", (N, V, M)), ("침체 상대", f"{sc.rel_joint['경기침체']:.2f}", (N, M)),
         ("-100bp 상대", f"{abs(sc.rel_joint['평행 -100bp']):.2f}", (N, V, M)), ("2년 손익분기", f"{cr.breakeven_bp['UST2']:.1f}", (N, V, M)), ("10년 손익분기", f"{cr.breakeven_bp['UST10']:.1f}", (N, V, M)), ("30년 손익분기", f"{cr.breakeven_bp['UST30']:.1f}", (N, V, M)),
         ("스티프너 손익분기", f"{S['rv']['breakeven_exact_bp']:.1f}bp", (N, V, M)), ("총수익", f"{S['port_carry']['포트폴리오']['gross']:.2f}%", (N, V, M)), ("초과수익", f"{S['port_carry']['포트폴리오']['total']:.2f}%", (N, V, M)), ("국면 Sharpe", f"{pf.sharpe['국면 전략']:.2f}", (N, M)), ("동일가중 Sharpe", f"{pf.sharpe['동일가중']:.2f}", (N, M)), ("비용", f"{pf.avg_cost['국면 전략'] * 100:.2f}%", (N,))]
bad = 0
for n, v, where in items:
    miss = [w for w in where if v not in txt[w]]
    bad += bool(miss)
    print(f"{'일치' if not miss else '누락 ' + ', '.join(miss)}  {n} {v}")
w = load_workbook(R / "reports/Fixed_Income_Risk_Workbook.xlsx", data_only=True)
k = {r[0].value: r[1].value for r in w["Summary"].iter_rows(min_row=5, max_row=17) if r[0].value}
for n, a, b in (("Excel 듀레이션", k["수정 듀레이션, 년"], ps.loc["mod_dur", "포트폴리오"]), ("Excel 침체", k["경기침체, %"], sc.p_joint["경기침체"]), ("Excel 검산 불일치", k["검산 불일치 개수"], 0)):
    ok = a is not None and abs(a - b) < 1e-4
    bad += not ok
    print("일치" if ok else "불일치", n, a)
for n, t in txt.items():
    if "·" in t:
        bad += 1
        print("가운뎃점 발견", n)
sys.exit(bool(bad))

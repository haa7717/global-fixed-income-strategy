"""Fixed_Income_Risk_Workbook.xlsx. 곡선, 가격, 위험, 시나리오, 캐리를 Excel 수식으로 다시 계산하고 Python 결과와 대조한다."""
import json
import shutil
import subprocess
import sys
import tempfile
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.chart import LineChart, Reference, BarChart
from openpyxl.chart.shapes import GraphicalProperties
from openpyxl.drawing.line import LineProperties
from openpyxl.formatting.rule import CellIsRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter as L

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fi import data as dt, portfolio as pf  # noqa: E402
from fi.curve import ParCurve  # noqa: E402

C, RES = dt.CFG, dt.RES
S = json.loads((RES / "summary.json").read_text(encoding="utf-8"))
rd = lambda n, **k: pd.read_csv(RES / f"{n}.csv", encoding="utf-8-sig", index_col=0, **k)
TEN = C["key_tenors"]
TN = ["3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "20Y", "30Y"]
cv = ParCurve(dt.SETTLE, TEN, dt.par_on("2026-12-22"))
U = pf.build_universe(cv)
IDS = list(U)
NB = len(IDS)

FN = "맑은 고딕"
# 장식색은 무채색만 쓴다. 입력, 가정, 외부 자료, 연결을 구분하는 기능색은 f_in, f_ext, f_link, fill_in, fill_hyp에 따로 둔다
TEXT, MUTED, HEAD, PORT, BENCH = "242424", "686868", "E4E2DF", "3A3A3A", "BDBAB6"
f_in, f_ext, f_calc, f_link = (Font(name=FN, size=9, color=c) for c in ("0000FF", "7A3E00", "000000", "008000"))
f_b, f_h, f_t, f_n = Font(name=FN, size=9, bold=True), Font(name=FN, size=9, bold=True, color=TEXT), Font(name=FN, size=13, bold=True, color=TEXT), Font(name=FN, size=8, color=MUTED)
fill_h, fill_in, fill_hyp = PatternFill("solid", fgColor=HEAD), PatternFill("solid", fgColor="FFF9DB"), PatternFill("solid", fgColor="FBE9DD")
line = Border(bottom=Side(style="hair", color="BDBAB6"))
line_h = Border(top=Side(style="thin", color=TEXT), bottom=Side(style="thin", color="8F8C88"))
wb = Workbook()
wb.remove(wb.active)


def sheet(n, title, note, widths):
    ws = wb.create_sheet(n)
    ws.sheet_view.showGridLines = False
    ws["A1"], ws["A2"] = title, note
    ws["A1"].font, ws["A2"].font = f_t, f_n
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[L(i)].width = w
    return ws


def put(ws, a, v, kind="calc", fmt=None, bold=False):
    c = ws[a]
    c.value = v
    c.font = {"in": f_in, "hyp": f_in, "ext": f_ext, "calc": f_calc, "link": f_link, "lab": f_calc, "note": f_n}[kind]
    if bold:
        c.font = f_b
    if kind == "in":
        c.fill = fill_in
    if kind == "hyp":
        c.fill = fill_hyp
    if fmt:
        c.number_format = fmt
    if kind not in ("note",):
        c.border = line
    return c


def head(ws, row, labels, col=1):
    for i, x in enumerate(labels):
        c = ws.cell(row, col + i, x)
        c.font, c.fill, c.border, c.alignment = f_h, fill_h, line_h, Alignment(horizontal="center", vertical="center", wrap_text=True)


# ---------------------------------------------------------------- Inputs
I = sheet("Inputs", "입력값", "노란 칸 파란 글씨: 바꿀 수 있는 입력. 주황 칸: 작성자 가상 가정. 갈색 글씨: 외부 자료 원값. 검정: 수식. 단위는 %와 bp로 표시", [30, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13, 13])
for r, (a, v, k, fm, n) in enumerate([("가격 기준일", dt.TRADE, "ext", "yyyy-mm-dd", "FedInvest 평가가격, Treasury par yield"), ("결제일", dt.SETTLE, "ext", "yyyy-mm-dd", "T+1 가정. 바꾸면 Cashflows의 일정도 다시 만들어야 함"),
                                      ("보유기간 종료일", dt.HORIZON, "in", "yyyy-mm-dd", "3개월. 다음 이자지급일 이전으로만 변경"), ("SOFR, %", C["funding"]["sofr_pct"], "in", "0.00", "뉴욕 연은, FRED SOFR, 2026-12-22"),
                                      ("매수 조달 가산, bp (RV만)", C["funding"]["long_spread_bp"], "hyp", "0", "가정. 실제 레포 조건 미확인"), ("매도 담보금리 차감, bp (RV만)", C["funding"]["short_rebate_spread_bp"], "hyp", "0", "가정. 스페셜이면 더 낮아짐"),
                                      ("운용자산, USD", C["aum"], "in", "#,##0", "가상 포트폴리오"), ("RV 목표 DV01, USD/bp", C["rv"]["dv01_usd"], "in", "#,##0", ""), ("다리별 왕복비용, 수익률 bp", .5, "hyp", "0.00", "가정")], 4):
    put(I, f"A{r}", a, "lab"); put(I, f"B{r}", v, k, fm); put(I, f"C{r}", n, "note")
SET, HOR, SOFR, FL, FS_, AUM, RVD, RVC = ("Inputs!$B$" + str(i) for i in range(5, 13))
head(I, 14, ["Treasury par yield"] + TN)
put(I, "A15", "2026-12-22, %", "lab"); put(I, "A16", "사용자 시나리오 충격, bp", "lab"); put(I, "A17", "만기, 년", "lab")
for i, y in enumerate(dt.par_on("2026-12-22")):
    put(I, f"{L(i + 2)}15", y, "in", "0.00"); put(I, f"{L(i + 2)}16", 50, "in", "0"); put(I, f"{L(i + 2)}17", TEN[i], "lab", "0.00")
put(I, "A18", "출처 Federal Reserve H.15 / U.S. Treasury Daily Par Yield Curve Rates. 반기 복리 par yield이며 zero rate가 아님", "note")
head(I, 20, ["크레딧 스프레드 가정", "수준 bp", "사용자 충격 bp"])
for r, (k, sh) in enumerate((("IG5", 50), ("IG10", 50), ("HY5", 150)), 21):
    put(I, f"A{r}", U[k].label, "lab"); put(I, f"B{r}", C["hypothetical"][k]["spread_bp"], "hyp", "0"); put(I, f"C{r}", sh, "in", "0")
put(I, "A24", "가상 채권에 얹은 상수 스프레드(제로곡선 대비, 연속복리). 실제 채권의 OAS나 부도확률이 아님", "note")
head(I, 26, ["시나리오, bp"] + ["3M", "2Y", "5Y", "10Y", "30Y", "IG", "HY"])
SC = list(C["scenarios"])
for r, n in enumerate(SC, 27):
    sp = C["scenarios"][n]
    put(I, f"A{r}", n, "lab")
    for j, v in enumerate(list(sp["curve"].values()) + [sp["IG"], sp["HY"]]):
        put(I, f"{L(j + 2)}{r}", v, "hyp", "0")
put(I, "A36", "표에 없는 만기는 선형 보간. 과거 3개월 최대 변동과 비교해 작성자가 정한 값", "note")
head(I, 38, ["위험 한도", "한도"])
for r, (k, v) in enumerate(C["limits"].items(), 39):
    put(I, f"A{r}", {"active_duration": "액티브 듀레이션, 년", "active_krdv01_usd_per_100m": "키레이트별 액티브 DV01, USD/bp", "ig_weight_active": "IG 액티브 비중, %p", "hy_weight": "HY 비중, %", "scenario_relative_loss_pct": "시나리오 상대손실, %"}[k], "lab")
    put(I, f"B{r}", v, "hyp", "#,##0.00")
I.freeze_panes = "B4"

# ---------------------------------------------------------------- Curve cases
cases = [("base", None)] + [("s:" + n, n) for n in SC] + [("user", "user")] + [(f"k{i}{s}", (i, s)) for i in range(10) for s in "+-"] + [("p+", 1), ("p-", -1)] + [(f"rv{x:+d}", x) for x in (-50, -25, -10, 0, 10, 25, 50)] + [("rvBE", -10), ("rvP01", "p01")]
CC = {n: L(6 + i) for i, (n, _) in enumerate(cases)}
Q = sheet("Curve", "할인곡선 부트스트랩", "D(n) = (1 - c/2 x sum D) / (1 + c/2). 반기 만기의 par yield는 10개 고시 만기 사이를 선형 보간, 노드 사이는 ln D 선형 보간. 5행부터 10개 만기별 충격(bp), F열은 기준 곡선", [10, 12, 9, 9, 9] + [11] * len(cases))
head(Q, 4, ["만기", "", "t, 년", "보간 구간", "보간 가중"] + ["기준"] + [n.replace("s:", "") if not isinstance(v, tuple) else f"{TN[v[0]]} {v[1]}1bp" for n, v in cases[1:]])
knots = {"3M": .25, "2Y": 2, "5Y": 5, "10Y": 10, "30Y": 30}
KX = list(knots.values())
for i, t in enumerate(TEN):
    r = 5 + i
    put(Q, f"A{r}", TN[i], "lab"); put(Q, f"C{r}", t, "lab", "0.00")
    for n, v in cases:
        a = f"{CC[n]}{r}"
        if v is None:
            f = 0
        elif isinstance(v, str) and v in SC:
            j = max(0, min(3, sum(t > x for x in KX) - 1))
            w = (t - KX[j]) / (KX[j + 1] - KX[j])
            rr = 27 + SC.index(v)
            f = f"=Inputs!{L(2 + j)}{rr}+(Inputs!{L(3 + j)}{rr}-Inputs!{L(2 + j)}{rr})*{w:.10g}"
        elif v == "user":
            f = f"=Inputs!{L(i + 2)}16"
        elif isinstance(v, tuple):
            f = (1 if v[1] == "+" else -1) if v[0] == i else 0
        elif n in ("p+", "p-"):
            f = v
        elif n in ("rvBE", "rvP01"):  # 채택 기준 판정용. 평행 이동 없이 2s10s만 변화
            w = min(max((t - 2) / 8, 0), 1)
            f = f"=RV!$B$23*({w - .5:.10g})" if v == "p01" else v * (w - .5)
        else:  # 2s10s 변화 x, 평행 이동은 RV 시트 입력
            w = min(max((t - 2) / 8, 0), 1)
            f = f"=RV!$B$36+({-v / 2 + v * w:.10g})"
        put(Q, a, f, "calc", "0.0")
head(Q, 16, ["개월", "날짜", "t, 년", "구간 k", "가중 w"] + ["할인계수"] * len(cases))
N0 = 17
put(Q, f"A{N0}", 0, "lab"); put(Q, f"C{N0}", 0, "calc", "0.0000")
for n, _ in cases:
    put(Q, f"{CC[n]}{N0}", 1, "calc", "0.00000000")
put(Q, f"A{N0 + 1}", 3, "lab"); put(Q, f"B{N0 + 1}", f"=EDATE({SET},3)", "calc", "yyyy-mm-dd"); put(Q, f"C{N0 + 1}", f"=(B{N0 + 1}-{SET})/365", "calc", "0.0000")
for n, _ in cases:
    c = CC[n]
    put(Q, f"{c}{N0 + 1}", f"=1/(1+(Inputs!$B$15/100+{c}$5/10000)*$C{N0 + 1})", "calc", "0.00000000")
for m in range(1, 61):
    r = N0 + 1 + m
    put(Q, f"A{r}", 6 * m, "lab"); put(Q, f"B{r}", f"=EDATE({SET},A{r})", "calc", "yyyy-mm-dd"); put(Q, f"C{r}", f"=(B{r}-{SET})/365", "calc", "0.0000")
    put(Q, f"D{r}", f"=MIN(9,MATCH(A{r}/12,$C$5:$C$14,1))", "calc", "0")
    put(Q, f"E{r}", f"=(A{r}/12-INDEX($C$5:$C$14,D{r}))/(INDEX($C$5:$C$14,D{r}+1)-INDEX($C$5:$C$14,D{r}))", "calc", "0.000")
    for n, _ in cases:
        c = CC[n]
        cp = f"((1-$E{r})*(INDEX(Inputs!$B$15:$K$15,$D{r})+INDEX({c}$5:{c}$14,$D{r})/100)+$E{r}*(INDEX(Inputs!$B$15:$K$15,$D{r}+1)+INDEX({c}$5:{c}$14,$D{r}+1)/100))/200"
        s = "0" if m == 1 else f"SUM({c}${N0 + 2}:{c}{r - 1})"
        put(Q, f"{c}{r}", f"=(1-{cp}*{s})/(1+{cp})", "calc", "0.00000000")
NE = N0 + 61
Q.freeze_panes = "F5"
NT = f"Curve!$C${N0}:$C${NE}"

# ---------------------------------------------------------------- Cashflows
flows = []
for k, b in U.items():
    ds, cf = b.flows(dt.SETTLE)
    flows += [(k, d, j) for j, d in enumerate(ds)]
pvcols = ["base"] + [f"{t}:{n}" for n in SC + ["user"] for t in ("r", "s", "j")] + [n for n, v in cases if isinstance(v, tuple)] + ["p+", "p-", "z+", "z-"]
H = ["종목", "지급일", "t, 년", "현금흐름", "구간 k", "가중 w", "스프레드 z", "구분", "t(종료일)", "k(종료일)", "w(종료일)"]
fcols = ["F0", "F+", "F-", "Fz+", "Fz-"] + [n for n, _ in cases if n.startswith("rv")]
PV = {n: L(len(H) + 1 + i) for i, n in enumerate(pvcols)}
FV = {n: L(len(H) + len(pvcols) + 1 + i) for i, n in enumerate(fcols)}
K = sheet("Cashflows", "종목별 현금흐름과 현재가치", "액면 100 기준. 현재가치 = 현금흐름 x 할인계수 x exp(-z t). r은 금리만, s는 스프레드만, j는 동시. 종료일 열은 보유기간 뒤 같은 만기별 곡선으로 재평가", [8, 11, 8, 10, 7, 7, 9, 7, 8, 7, 7] + [11] * (len(pvcols) + len(fcols)))
lab = lambda n: {"base": "기준", "p+": "평행 +1bp", "p-": "평행 -1bp", "z+": "스프레드 +1bp", "z-": "스프레드 -1bp"}.get(n) or (f"{TN[int(n[1])]} {n[2]}1bp" if n[0] == "k" else n.replace("user", "사용자"))
head(K, 4, H + [lab(n) for n in pvcols] + ["종료일 기준", "종료일 +1bp", "종료일 -1bp", "종료일 스프레드 +1bp", "종료일 스프레드 -1bp"] + [{"rvBE": "종료일 2s10s -10bp", "rvP01": "종료일 2s10s 하위 1%"}.get(n, f"종료일 {n[2:]}bp") for n in fcols[5:]])
R0, R1 = 5, 4 + len(flows)
brow = {k: 5 + i for i, k in enumerate(IDS)}
for r, (k, d, j) in enumerate(flows, R0):
    b = brow[k]
    put(K, f"A{r}", k, "lab"); put(K, f"B{r}", d, "ext" if k[0] == "U" else "hyp", "yyyy-mm-dd"); put(K, f"C{r}", f"=(B{r}-{SET})/365", "calc", "0.0000")
    put(K, f"D{r}", f"=Bonds!$D${b}/2+IF(B{r}=Bonds!$E${b},100,0)", "calc", "0.0000")
    put(K, f"E{r}", f"=MIN({NE - N0},MATCH(C{r},{NT},1))"); put(K, f"F{r}", f"=(C{r}-INDEX({NT},E{r}))/(INDEX({NT},E{r}+1)-INDEX({NT},E{r}))", "calc", "0.000")
    put(K, f"G{r}", f"=Bonds!$L${b}/10000", "calc", "0.000000"); put(K, f"H{r}", U[k].sector, "lab")
    put(K, f"I{r}", f"=MAX(0,(B{r}-{HOR})/365)", "calc", "0.0000"); put(K, f"J{r}", f"=MIN({NE - N0},MATCH(I{r},{NT},1))"); put(K, f"K{r}", f"=(I{r}-INDEX({NT},J{r}))/(INDEX({NT},J{r}+1)-INDEX({NT},J{r}))", "calc", "0.000")

    def df(case, kk="E", ww="F"):
        g = f"Curve!{CC[case]}${N0}:{CC[case]}${NE}"
        return f"INDEX({g},${kk}{r})^(1-${ww}{r})*INDEX({g},${kk}{r}+1)^${ww}{r}"

    def shock(n):
        if U[k].sector == "UST":
            return "0"
        if n == "user":
            return f"Inputs!$C${ {'IG5': 21, 'IG10': 22, 'HY5': 23}[k]}/10000"
        return f"Inputs!${'G' if U[k].sector == 'IG' else 'H'}${27 + SC.index(n)}/10000"

    for n in pvcols:
        if n[1:2] == ":":
            t, s = n[0], n[2:]
            cs, dz = ("base" if t == "s" else ("user" if s == "user" else "s:" + s)), (shock(s) if t != "r" else "0")
        else:
            cs, dz = (n, "0") if n[0] != "z" else ("base", ("0.0001" if n == "z+" else "-0.0001") if U[k].sector != "UST" else "0")
        put(K, f"{PV[n]}{r}", f"=$D{r}*{df(cs)}*EXP(-($G{r}+{dz})*$C{r})", "calc", "0.000000")
    for n in fcols:
        cs = {"F0": "base", "F+": "p+", "F-": "p-", "Fz+": "base", "Fz-": "base"}.get(n, n)
        dz = {"Fz+": "+0.0001", "Fz-": "-0.0001"}.get(n, "") if U[k].sector != "UST" else ""
        put(K, f"{FV[n]}{r}", f"=IF($B{r}>{HOR},$D{r}*{df(cs, 'J', 'K')}*EXP(-($G{r}{dz})*$I{r}),0)", "calc", "0.000000")
K.freeze_panes = "D5"
rng = lambda c: f"Cashflows!${c}${R0}:${c}${R1}"
sm = lambda c, a: f"SUMIF({rng('A')},{a},{rng(c)})"

# ---------------------------------------------------------------- Bonds
bt = rd("bonds")
B = sheet("Bonds", "종목별 가격평가", "국채 7종은 실제 지표물이며 가격은 재무부 FedInvest End of Day 평가 참고가격(2026-12-22, 체결가 아님). IG와 HY 3종은 가상 채권의 모형가격. QuantLib 열은 Python에서 계산해 붙인 대조용 값",
          [8, 22, 13, 9, 11, 11, 9, 11, 10, 10, 10, 10, 10, 10, 10, 10, 10, 10, 11, 11, 10, 11, 11, 11])
head(B, 4, ["종목", "이름", "CUSIP", "쿠폰 %", "만기", "직전 이자일", "다음 이자일", "일수 기준", "평가가격 Clean", "경과이자", "모형 Dirty", "곡선 대비 스프레드 bp", "모형 Clean", "YTM %", "수정 듀레이션", "볼록성", "DV01 (YTM), USD/bp", "DV01 (곡선), USD/bp", "키레이트 DV01 합, USD/bp", "스프레드 DV01, USD/bp", "QuantLib Clean", "가격 차이", "QuantLib 듀레이션", "듀레이션 차이"])
B.row_dimensions[4].height = 42
for k, b in U.items():
    r = brow[k]
    prev, ds = b.coupon_dates(dt.SETTLE)
    hy = k[0] != "U"
    act = b.basis == "ACT"
    for c, v, kd, fm in (("A", k, "lab", None), ("B", b.label, "lab", None), ("C", b.extra.get("cusip", "가상"), "ext", None), ("D", b.coupon, "hyp" if hy else "ext", "0.000"), ("E", b.maturity, "hyp" if hy else "ext", "yyyy-mm-dd"),
                         ("F", prev, "ext", "yyyy-mm-dd"), ("G", ds[0], "ext", "yyyy-mm-dd"), ("H", 1 if act else 0, "lab", "0"), ("I", b.extra.get("clean"), "ext", "0.000000"),
                         ("J", f"=D{r}/2*" + (f"({SET}-F{r})/(G{r}-F{r})" if act else f"DAYS360(F{r},{SET})/180"), "calc", "0.000000"), ("K", "=" + sm(PV["base"], f"A{r}"), "calc", "0.000000"),
                         ("L", (f"=Inputs!B{ {'IG5': 21, 'IG10': 22, 'HY5': 23}[k]}" if hy else b.z * 1e4), "link" if hy else "ext", "0.0000"), ("M", f"=K{r}-J{r}", "calc", "0.000000"),
                         ("N", f"=YIELD({SET},E{r},D{r}/100,M{r},100,2,H{r})*100", "calc", "0.0000"),                          ("Q", f"=O{r}*K{r}/10000", "calc", "0.000000"), ("R", f"=({sm(PV['p-'], f'A{r}')}-{sm(PV['p+'], f'A{r}')})/2", "calc", "0.000000"), ("S", f"=SUM('Key Rate DV01'!B{r}:K{r})", "link", "0.000000"),
                         ("T", f"=({sm(PV['z-'], f'A{r}')}-{sm(PV['z+'], f'A{r}')})/2", "calc", "0.000000"), ("U", float(bt.clean_quantlib[k]), "ext", "0.000000"), ("V", f"=M{r}-U{r}", "calc", "0.0E+00"),
                         ("W", float(bt.dur_quantlib[k]), "ext", "0.0000"), ("X", f"=O{r}-W{r}", "calc", "0.0E+00")):
        put(B, f"{c}{r}", v, kd, fm)
    a0 = R0 + [f[0] for f in flows].index(k)
    a1 = a0 + sum(f[0] == k for f in flows) - 1
    n_ = f"((1-J{r}/(D{r}/2))+(ROW(Cashflows!$D${a0}:$D${a1})-{a0}))"
    put(B, f"O{r}", f"=SUMPRODUCT(Cashflows!$D${a0}:$D${a1}/(1+N{r}/200)^{n_},{n_})/2/K{r}/(1+N{r}/200)", "calc", "0.0000")
    put(B, f"P{r}", f"=SUMPRODUCT(Cashflows!$D${a0}:$D${a1}/(1+N{r}/200)^{n_},{n_}*({n_}+1))/4/K{r}/(1+N{r}/200)^2", "calc", "0.0000")
put(B, f"A{6 + NB}", "국채의 곡선 대비 스프레드는 평가가격과 모형가격이 같아지도록 Python에서 푼 값. 곡선 입력을 바꾸면 이 스프레드를 유지한 채 가격이 변함. 일수 기준 1은 Act/Act ICMA, 0은 30/360", "note")
B.freeze_panes = "C5"

# ---------------------------------------------------------------- Key Rate DV01
KR = sheet("Key Rate DV01", "키레이트 DV01, USD/bp", "각 고시 만기 par yield만 1bp 움직였을 때의 손익, 위아래 1bp 평균. 선형 보간이라 합계가 평행 이동 DV01과 같음", [22] + [11] * 12)
head(KR, 4, ["액면 100당, USD/bp"] + TN + ["합계", "평행 이동"])
for k in IDS:
    r = brow[k]
    put(KR, f"A{r}", k, "lab")
    for i in range(10):
        put(KR, f"{L(i + 2)}{r}", f"=({sm(PV[f'k{i}-'], f'$A{r}')}-{sm(PV[f'k{i}+'], f'$A{r}')})/2", "calc", "0.000000")
    put(KR, f"L{r}", f"=SUM(B{r}:K{r})", "calc", "0.000000"); put(KR, f"M{r}", f"=Bonds!R{r}", "link", "0.000000")
BR = (5, 4 + NB)
r = 7 + NB
head(KR, r, ["포트폴리오, USD/bp"] + TN + ["합계", "평행 이동"])
for j, (n, wc) in enumerate((("포트폴리오", "C"), ("벤치마크", "D"))):
    q = r + 1 + j
    put(KR, f"A{q}", n, "lab")
    for i in range(12):
        c = L(i + 2)
        put(KR, f"{c}{q}", f"=SUMPRODUCT(Portfolio!${wc}${BR[0]}:${wc}${BR[1]}/100,{c}${BR[0]}:{c}${BR[1]}/Bonds!$K${BR[0]}:$K${BR[1]})*{AUM}", "calc", "#,##0")
KP = r + 1
put(KR, f"A{r + 3}", "차이", "lab", bold=True)
for i in range(12):
    c = L(i + 2)
    put(KR, f"{c}{r + 3}", f"={c}{r + 1}-{c}{r + 2}", "calc", "#,##0;[Red]-#,##0")
ch = BarChart()
ch.type, ch.title, ch.height, ch.width, ch.roundedCorners = "col", "키레이트별 DV01, USD/bp", 7.5, 20, False
ch.add_data(Reference(KR, min_col=1, max_col=11, min_row=r + 1, max_row=r + 2), titles_from_data=True, from_rows=True)
ch.set_categories(Reference(KR, min_col=2, max_col=11, min_row=r))
for s_, c_ in zip(ch.series, (PORT, BENCH)):
    s_.graphicalProperties.solidFill = c_
ch.x_axis.delete = ch.y_axis.delete = ch.title.overlay = ch.legend.overlay = False
ch.y_axis.majorGridlines.spPr = GraphicalProperties(ln=LineProperties(solidFill="E4E2DF", w=6350))
ch.legend.position = "b"
KR.add_chart(ch, f"A{r + 6}")

# ---------------------------------------------------------------- Portfolio
Pp = sheet("Portfolio", "가상 포트폴리오와 위험 한도", "운용자산 1억 달러의 가상 구성. 벤치마크는 작성자가 정한 고정 비중 합성이며 시장지수가 아님. C열과 D열 비중은 바꿀 수 있음", [26, 24, 12, 12, 12, 13, 13, 13, 13, 13])
head(Pp, 4, ["종목", "이름", "포트폴리오 %", "벤치마크 %", "차이 %p", "수정 듀레이션", "듀레이션 기여 P", "듀레이션 기여 B", "YTM %", "액면, USD"])
for k in IDS:
    r = brow[k]
    put(Pp, f"A{r}", k, "lab"); put(Pp, f"B{r}", U[k].label, "lab"); put(Pp, f"C{r}", C["portfolio"][k], "in", "0.0"); put(Pp, f"D{r}", C["benchmark"][k], "hyp", "0.0"); put(Pp, f"E{r}", f"=C{r}-D{r}", "calc", "+0.0;-0.0;0.0")
    put(Pp, f"F{r}", f"=Bonds!O{r}", "link", "0.00"); put(Pp, f"G{r}", f"=C{r}*F{r}/100", "calc", "0.000"); put(Pp, f"H{r}", f"=D{r}*F{r}/100", "calc", "0.000"); put(Pp, f"I{r}", f"=Bonds!N{r}", "link", "0.00")
    put(Pp, f"J{r}", f"=C{r}/100*{AUM}/Bonds!K{r}*100", "calc", "#,##0")
r = 5 + NB
put(Pp, f"A{r}", "합계", "lab", bold=True)
for c in "CDEGH":
    put(Pp, f"{c}{r}", f"=SUM({c}5:{c}{r - 1})", "calc", "0.00", True)
head(Pp, r + 2, ["지표", "", "포트폴리오", "벤치마크", "차이"])
spd = lambda w, a, b: f"=SUMPRODUCT({w}{a}:{w}{b}/100,Bonds!$T${a}:$T${b}/Bonds!$K${a}:$K${b})*{AUM}"
M0 = r + 3
for j, (n, fp, fm) in enumerate((("가중 평균 YTM, %", lambda w: f"=SUMPRODUCT({w}5:{w}14,$I5:$I14)/100", "0.00"), ("수정 듀레이션, 년", lambda w: f"=SUMPRODUCT({w}5:{w}14,$F5:$F14)/100", "0.00"),
                                 ("볼록성", lambda w: f"=SUMPRODUCT({w}5:{w}14,Bonds!$P$5:$P$14)/100", "0.0"), ("DV01, USD/bp", lambda w: f"=SUMPRODUCT({w}5:{w}14/100,Bonds!$R$5:$R$14/Bonds!$K$5:$K$14)*{AUM}", "#,##0"),
                                 ("IG 스프레드 DV01, USD/bp", lambda w: spd(w, 12, 13), "#,##0"), ("HY 스프레드 DV01, USD/bp", lambda w: spd(w, 14, 14), "#,##0"),
                                 ("국채 비중, %", lambda w: f"=SUM({w}5:{w}11)", "0.0"), ("IG 비중, %", lambda w: f"=SUM({w}12:{w}13)", "0.0"), ("HY 비중, %", lambda w: f"={w}14", "0.0"),
                                 ("NAV 대비 스프레드 캐리, bp", lambda w: f"=SUMPRODUCT({w}12:{w}14,Bonds!$L$12:$L$14)/100", "0.0"))):
    q = M0 + j
    put(Pp, f"A{q}", n, "lab"); put(Pp, f"C{q}", fp("C"), "calc", fm); put(Pp, f"D{q}", fp("D"), "calc", fm); put(Pp, f"E{q}", f"=C{q}-D{q}", "calc", fm + ";-" + fm)
r = M0 + 12
head(Pp, r, ["위험 한도", "", "현재", "한도", "판정"])
LM = r + 1
for j, (n, f) in enumerate((("액티브 듀레이션, 년", f"=ABS(E{M0 + 1})"), ("키레이트별 액티브 DV01 최대, USD/bp", f"=MAX(MAX('Key Rate DV01'!B{KP + 2}:K{KP + 2}),-MIN('Key Rate DV01'!B{KP + 2}:K{KP + 2}))"), ("IG 액티브 비중, %p", f"=ABS(E{M0 + 7})"), ("HY 비중, %", f"=C{M0 + 8}"), ("시나리오 상대손실 최대, %", "=-MIN(Scenarios!J5:J13)"))):
    q = LM + j
    put(Pp, f"A{q}", n, "lab"); put(Pp, f"C{q}", f, "calc", "#,##0.00"); put(Pp, f"D{q}", f"=Inputs!B{39 + j}", "link", "#,##0.00"); put(Pp, f"E{q}", f'=IF(C{q}<=D{q}+0.0000001,"준수","초과")')
Pp.freeze_panes = "C5"

# ---------------------------------------------------------------- Scenarios
Z = sheet("Scenarios", "시나리오 손익", "NAV 대비 %. 현금흐름을 다시 할인한 정확한 재평가이며 즉시 충격. 교차항 = 동시 - 금리만 - 스프레드만. 충격 크기는 Inputs에서 변경", [24] + [12] * 12)
head(Z, 4, ["시나리오", "P 금리", "P 스프레드", "P 동시", "P 교차", "B 금리", "B 스프레드", "B 동시", "B 교차", "상대 동시", "상대 금리", "상대 스프레드", "P 손익, 만 달러"])
for r, n in enumerate(SC + ["user"], 5):
    put(Z, f"A{r}", "사용자 시나리오" if n == "user" else n, "lab")
    q = 20 + (r - 5) * 3
    for c0, w in (("B", "C"), ("F", "D")):
        o = ord(c0)
        for j in range(3):
            put(Z, f"{chr(o + j)}{r}", "=" + "+".join(f"Portfolio!${w}${brow[k]}*{L(i + 2)}{q + j}/Bonds!$K${brow[k]}" for i, k in enumerate(IDS)), "calc", "0.000;[Red]-0.000")
        put(Z, f"{chr(o + 3)}{r}", f"={chr(o + 2)}{r}-{c0}{r}-{chr(o + 1)}{r}", "calc", "0.000;[Red]-0.000")
    for c, a, b in (("J", "D", "H"), ("K", "B", "F"), ("L", "C", "G")):
        put(Z, f"{c}{r}", f"={a}{r}-{b}{r}", "calc", "0.000;[Red]-0.000")
    put(Z, f"M{r}", f"=D{r}/100*{AUM}/10000", "calc", "#,##0;[Red]-#,##0")
put(Z, "A17", "신용스프레드는 가상 채권 가격에 상수 스프레드를 더한 단순 모형. 부도, 등급 변경, 유동성, 콜옵션은 반영하지 않음", "note")
head(Z, 19, ["종목별 손익, 액면 100당"] + IDS)
for a, n in enumerate(SC + ["user"]):
    for j, (t, tn) in enumerate((("r", "금리"), ("s", "스프레드"), ("j", "동시"))):
        r = 20 + a * 3 + j
        put(Z, f"A{r}", f"{'사용자' if n == 'user' else n} {tn}", "lab")
        for i, k in enumerate(IDS):
            put(Z, f"{L(i + 2)}{r}", f"={sm(PV[f'{t}:{n}'], f'{L(i + 2)}$19')}-Bonds!$K${brow[k]}", "calc", "0.0000;[Red]-0.0000")
Z.freeze_panes = "B5"

# ---------------------------------------------------------------- Approximation
ap = pd.read_csv(RES / "approximation.csv", encoding="utf-8-sig")
X = sheet("Approximation", "듀레이션, 볼록성 근사와 정확한 재평가", "종목 YTM을 평행 이동한 가격 변화율(%). 정확값은 PRICE 함수, 마지막 열은 QuantLib 대조", [10, 12] + [16] * 7)
head(X, 4, ["종목", "이동 bp", "정확한 재평가 %", "듀레이션 %", "듀레이션+볼록성 %", "듀레이션 오차 %p", "볼록성 포함 오차 %p", "QuantLib %", "Excel - QuantLib"])
for r, a in enumerate(ap.itertuples(), 5):
    b = brow[a.id]
    put(X, f"A{r}", a.id, "lab"); put(X, f"B{r}", a.shift_bp, "in", "+0;-0")
    put(X, f"C{r}", f"=((PRICE({SET},Bonds!E{b},Bonds!D{b}/100,Bonds!N{b}/100+B{r}/10000,100,2,Bonds!H{b})+Bonds!J{b})/Bonds!K{b}-1)*100", "calc", "0.0000")
    put(X, f"D{r}", f"=-Bonds!O{b}*B{r}/100", "calc", "0.0000"); put(X, f"E{r}", f"=D{r}+Bonds!P{b}*(B{r}/10000)^2/2*100", "calc", "0.0000")
    put(X, f"F{r}", f"=D{r}-C{r}", "calc", "0.0000"); put(X, f"G{r}", f"=E{r}-C{r}", "calc", "0.0000"); put(X, f"H{r}", a.exact_quantlib, "ext", "0.0000"); put(X, f"I{r}", f"=C{r}-H{r}", "calc", "0.0E+00")
XE = 4 + len(ap)

# ---------------------------------------------------------------- Carry
Y = sheet("Carry Rolldown", "캐리와 롤다운", "만기별 par yield가 종료일까지 그대로라고 볼 때의 3개월 손익, 액면 100 기준. 전망이 아니라 기준점. SOFR 차감 전 총수익 = 이자소득 + 만기수렴 + 롤다운. SOFR 차감은 차입이 아니라 현금 운용과의 비교. 손익분기는 종료일 DV01로 나눈 근삿값", [8, 22] + [11.5] * 19)
head(Y, 4, ["종목", "이름", "시작 Dirty", "시작 Clean", "시작 경과이자", "종료 Dirty", "종료 경과이자", "종료 Clean", "YTM 고정 Clean", "이자소득", "만기수렴", "롤다운", "SOFR 차감", "캐리 (SOFR 차감 후)", "초과수익 (SOFR 차감 후)", "현금 대사 차이", "초과수익 %", "종료일 DV01, USD/bp", "손익분기 금리상승 bp, 근사", "최근 3년 3개월 표준편차 bp", "총수익 % (SOFR 차감 전)"])
Y.row_dimensions[4].height = 42
std = S["history"]["rate_3m_std_3y"]
for k, b in U.items():
    r = brow[k]
    act = b.basis == "ACT"
    s1 = {"UST2": "DGS2", "UST5": "DGS5", "UST10": "DGS10", "UST30": "DGS30"}.get(k)
    acc = f"=Bonds!D{r}/2*" + (f"({HOR}-Bonds!F{r})/(Bonds!G{r}-Bonds!F{r})" if act else f"DAYS360(Bonds!F{r},{HOR})/180")
    for c, v, kd, fm in (("A", k, "lab", None), ("B", b.label, "lab", None), ("C", f"=Bonds!K{r}", "link", "0.0000"), ("D", f"=Bonds!M{r}", "link", "0.0000"), ("E", f"=Bonds!J{r}", "link", "0.0000"), ("F", "=" + sm(FV["F0"], f"A{r}"), "calc", "0.0000"),
                         ("G", acc, "calc", "0.0000"), ("H", f"=F{r}-G{r}", "calc", "0.0000"), ("I", f"=PRICE({HOR},Bonds!E{r},Bonds!D{r}/100,Bonds!N{r}/100,100,2,Bonds!H{r})", "calc", "0.0000"), ("J", f"=G{r}-E{r}", "calc", "0.0000"),
                         ("K", f"=I{r}-D{r}", "calc", "0.0000"), ("L", f"=H{r}-I{r}", "calc", "0.0000"), ("M", f"=-C{r}*{SOFR}/100*({HOR}-{SET})/360", "calc", "0.0000"), ("N", f"=J{r}+K{r}+M{r}", "calc", "0.0000"), ("O", f"=N{r}+L{r}", "calc", "0.0000"),
                         ("P", f"=F{r}-C{r}+M{r}-O{r}", "calc", "0.0E+00"), ("Q", f"=O{r}/C{r}*100", "calc", "0.000"), ("R", f"=({sm(FV['F-'], f'A{r}')}-{sm(FV['F+'], f'A{r}')})/2", "calc", "0.000000"), ("S", f"=O{r}/R{r}", "calc", "0.0"),
                         ("T", std[s1] if s1 else None, "ext", "0.0"), ("U", f"=(J{r}+K{r}+L{r})/C{r}*100", "calc", "0.000")):
        put(Y, f"{c}{r}", v, kd, fm)
r = 6 + NB
for j, (n, w) in enumerate((("포트폴리오 %", "C"), ("벤치마크 %", "D"))):
    put(Y, f"A{r + j}", n, "lab"); put(Y, f"Q{r + j}", f"=SUMPRODUCT(Portfolio!{w}5:{w}14,Q5:Q14)/100", "calc", "0.000"); put(Y, f"U{r + j}", f"=SUMPRODUCT(Portfolio!{w}5:{w}14,U5:U14)/100", "calc", "0.000")
head(Y, r + 3, ["스프레드", "손익분기 확대 bp, 종료일 DV01 근사"])
for j, (k, g_) in enumerate((("IG5", "UST5"), ("IG10", "UST10"), ("HY5", "UST5"))):
    put(Y, f"A{r + 4 + j}", k, "lab"); put(Y, f"B{r + 4 + j}", f"=(Q{brow[k]}-Q{brow[g_]})/100*C{brow[k]}/(({sm(FV['Fz-'], f'A{r + 4 + j}')}-{sm(FV['Fz+'], f'A{r + 4 + j}')})/2)", "calc", "0.0")
SB = r + 4
put(Y, f"A{r + 8}", "보유기간 안에 이자지급일이 없는 종목 구성이라 받은 이자는 없고 이자소득은 모두 경과이자 증가분. 종료일을 6월 이후로 바꾸면 이 시트의 이자소득 식은 맞지 않음 (Python 코드는 지급된 이자와 재투자를 처리)", "note")
Y.freeze_panes = "C5"

# ---------------------------------------------------------------- RV
V = sheet("RV", "2s10s DV01 중립 스티프너 검토", "2년 매수, 10년 매도. 실제 지표물의 평가가격과 DV01로 액면을 정한 가상 전략. 자기자본, 헤어컷, 증거금은 가정하지 않음", [44, 16, 16, 16, 16, 16, 16, 16])
head(V, 4, ["다리", "매수 2년", "매도 10년", "합계"])
b2, b10 = brow["UST2"], brow["UST10"]
T_ = "'Carry Rolldown'!"
rows = [("곡선 DV01, 액면 100당 USD/bp", f"=Bonds!R{b2}", f"=Bonds!R{b10}", None, "0.000000"), ("액면, USD", f"={RVD}/B5*100", f"={RVD}/C5*100", None, "#,##0"), ("시장가치, USD", f"=B6*Bonds!K{b2}/100", f"=-C6*Bonds!K{b10}/100", "s", "#,##0"),
        ("DV01, USD/bp", "=B5*B6/100", "=-C5*C6/100", "s", "#,##0"), ("조달금리, %", f"={SOFR}+{FL}/100", f"={SOFR}+{FS_}/100", None, "0.00"), ("이자소득", f"={T_}J{b2}*B6/100", f"=-{T_}J{b10}*C6/100", "s", "#,##0"),
        ("만기수렴", f"={T_}K{b2}*B6/100", f"=-{T_}K{b10}*C6/100", "s", "#,##0"), ("조달비용, 담보이자", f"=-B7*B9/100*({HOR}-{SET})/360", f"=-C7*C9/100*({HOR}-{SET})/360", "s", "#,##0"), ("캐리", "=SUM(B10:B12)", "=SUM(C10:C12)", "s", "#,##0"),
        ("롤다운", f"={T_}L{b2}*B6/100", f"=-{T_}L{b10}*C6/100", "s", "#,##0"), ("거래비용", f"=-{RVD}*{RVC}", f"=-{RVD}*{RVC}", "s", "#,##0"), ("3개월 순손익, 곡선 불변", "=B13+B14+B15", "=C13+C14+C15", "s", "#,##0"),
        ("종료일 DV01, USD/bp", f"={T_}R{b2}*B6/100", f"=-{T_}R{b10}*C6/100", "s", "#,##0")]
for r, (n, a, b, s_, fm) in enumerate(rows, 5):
    put(V, f"A{r}", n, "lab"); put(V, f"B{r}", a, "calc", fm); put(V, f"C{r}", b, "calc", fm)
    if s_:
        put(V, f"D{r}", f"=B{r}+C{r}", "calc", fm)
rvp = lambda n: f"({sm(FV[n], '"UST2"')}-{sm(FV['F0'], '"UST2"')})*$B$6/100-({sm(FV[n], '"UST10"')}-{sm(FV['F0'], '"UST10"')})*$C$6/100+$D$16"
head(V, 20, ["손익분기와 과거 분포", "값", "기준", "충족"])
rv = S["rv"]
put(V, "A21", "손익분기 평탄화 bp, 전체 재평가", "lab"); put(V, "B21", f"=10*D16/(D16-({rvp('rvBE')}))", "calc", "0.00"); put(V, "C21", "0bp와 -10bp 재평가 사이를 보간", "note")
put(V, "A22", "2s10s 3개월 변화 표준편차, 최근 3년", "lab"); put(V, "B22", rv["std_3m_3y"], "ext", "0.0")
put(V, "A23", "2s10s 3개월 변화 하위 1%, 2008.06 이후", "lab"); put(V, "B23", rv["p01_flattening"], "ext", "0.0")
put(V, "A24", "하위 1% 평탄화 때 손익, 전체 재평가, USD", "lab"); put(V, "B24", f"={rvp('rvP01')}", "calc", "#,##0")
put(V, "A25", "기준 1. 비용 차감 후 순손익 > 0", "lab"); put(V, "B25", "=D16", "calc", "#,##0"); put(V, "C25", 0, "hyp", "0"); put(V, "D25", '=IF(B25>C25,"예","아니오")')
put(V, "A26", "기준 2. 손익분기 / 표준편차", "lab"); put(V, "B26", "=B21/B22", "calc", "0.00"); put(V, "C26", .5, "hyp", "0.00"); put(V, "D26", '=IF(B26>=C26,"예","아니오")')
put(V, "A27", "기준 3. 하위 1% 손실, 운용자산 대비 %", "lab"); put(V, "B27", f"=B24/{AUM}*100", "calc", "0.00"); put(V, "C27", -.25, "hyp", "0.00"); put(V, "D27", '=IF(B27>=C27,"예","아니오")')
put(V, "A28", "채택 판단", "lab", bold=True); put(V, "D28", '=IF(COUNTIF(D25:D27,"예")=3,"채택","미채택")', "calc", None, True)
put(V, "A30", "같은 액면으로 맞출 때 순 DV01, USD/bp", "lab"); put(V, "B30", "=(B5-C5)*C6/100", "calc", "#,##0")
put(V, "A31", "금액을 같게 맞추면 10년 매도 방향의 금리 베팅이 됨", "note")
put(V, "A32", "설명용 DV01 근사: 손익분기 평탄화, bp", "lab"); put(V, "B32", "=D16/((B17-C17)/2)", "calc", "0.00"); put(V, "C32", "채택 판정에 쓰지 않음", "note")
put(V, "A33", "설명용 DV01 근사: 하위 1% 손익, USD", "lab"); put(V, "B33", "=B23*(B17-C17)/2+D16", "calc", "#,##0"); put(V, "C33", "=B33-B24", "calc", "#,##0"); put(V, "D33", "근사 - 재평가. 볼록성 차이", "note")
head(V, 34, ["3개월 뒤 손익, USD", "", "2s10s 변화"])
put(V, "A35", "2s10s 변화, bp", "lab"); put(V, "A36", "평행 이동, bp", "lab"); put(V, "B36", 0, "in", "0"); put(V, "A37", "순손익, 재평가 + 캐리 - 비용", "lab")
for i, x in enumerate((-50, -25, -10, 0, 10, 25, 50)):
    c = L(2 + i)
    put(V, f"{c}35", x, "lab", "+0;-0;0")
    n = f"rv{x:+d}"
    put(V, f"{c}37", f"=({sm(FV[n], '\"UST2\"')}-{sm(FV['F0'], '\"UST2\"')})*$B$6/100-({sm(FV[n], '\"UST10\"')}-{sm(FV['F0'], '\"UST10\"')})*$C$6/100+$D$16", "calc", "#,##0;[Red]-#,##0")
put(V, "A39", "DV01 중립은 작은 평행 이동에만 중립. 커브 기울기, 볼록성, 레포 금리, 스페셜니스, 개별 종목 가격 괴리는 남음. 실제 공매도와 레포, 선물 거래에는 증거금, 헤어컷, 최저가 인도채권 옵션이 추가됨", "note")

# ---------------------------------------------------------------- Market
G = sheet("Market Data", "시장 데이터", "금리는 H.15와 Treasury 고시 par yield. 물가와 고용은 BLS, BEA 지수를 FRED에서 받아 증가율을 수식으로 계산. ICE OAS와 Moody's Baa는 재배포 제한 때문에 싣지 않음", [30] + [12] * 11)
ph = dt.par_history()
head(G, 4, ["par yield, %"] + TN + ["2s10s bp"])
for r, d in enumerate(("2026-12-22", "2026-11-20", "2026-09-22"), 5):
    put(G, f"A{r}", d, "lab")
    for i, x in enumerate(C["fred_ids"]):
        put(G, f"{L(i + 2)}{r}", f"=Inputs!{L(i + 2)}15" if r == 5 else float(ph.loc[d, x]), "link" if r == 5 else "ext", "0.00")
    put(G, f"L{r}", f"=(I{r}-E{r})*100", "calc", "0")
for r, (n, a) in enumerate((("1개월 변화, bp", 6), ("3개월 변화, bp", 7)), 8):
    put(G, f"A{r}", n, "lab")
    for i in range(10):
        c = L(i + 2)
        put(G, f"{c}{r}", f"=({c}5-{c}{a})*100", "calc", "+0;-0;0")
    put(G, f"L{r}", f"=L5-L{a}", "calc", "+0;-0;0")
m = pd.read_csv(dt.PUB / "macro_monthly.csv", index_col=0)
head(G, 12, ["월", "CPI", "근원 CPI", "PCE", "근원 PCE", "실업률 %", "비농업 고용, 천 명"])
for r, (d, row) in enumerate(m.iterrows(), 13):
    put(G, f"A{r}", d[:7], "lab")
    for i, c in enumerate(m.columns):
        put(G, f"{L(i + 2)}{r}", None if pd.isna(row[c]) else float(row[c]), "ext", "#,##0" if c == "PAYEMS" else "0.0" if c == "UNRATE" else "0.000")
e = 12 + len(m)
s0 = 13 + list(m.index).index("2025-11-01")
put(G, f"A{e + 1}", "2026-11 전년 대비, %", "lab", bold=True)
for c in "BCDE":
    put(G, f"{c}{e + 1}", f"=({c}{e}/{c}{s0}-1)*100", "calc", "0.0", True)
put(G, f"A{e + 2}", "근원 PCE 3개월 연율, %", "lab"); put(G, f"E{e + 2}", f"=((E{e}/E{e - 3})^4-1)*100", "calc", "0.0")
put(G, f"A{e + 3}", "고용 3개월 평균 증감, 천 명", "lab"); put(G, f"G{e + 3}", f"=(G{e}-G{e - 3})/3", "calc", "0")
put(G, f"A{e + 4}", "2025년 10월 CPI와 실업률은 FRED에 관측치가 없음", "note")

# ---------------------------------------------------------------- Curve fit
fit = rd("treasury_fit")
J = sheet("Curve Fit", "모형과 FedInvest 평가가격 비교", f"FedInvest 2026-12-22 End of Day 가격이 있는 국채 {len(fit)}종(잔존 0.55년 초과, 수의상환 제외). YTM은 YIELD 수식. 잔차가 양수면 평가가격의 YTM이 곡선보다 높음. 보간 방법과 가격 산출 시점 차이가 섞여 있어 저평가로 해석하지 않음", [13, 9, 12, 9, 12, 12, 11, 11, 11])
head(J, 4, ["CUSIP", "쿠폰 %", "만기", "잔존, 년", "평가 Clean", "모형 Clean", "평가 YTM %", "잔차 bp", "Python 차이 bp"])
for r, (k, a) in enumerate(fit.iterrows(), 5):
    md = date.fromisoformat(a.maturity)
    put(J, f"A{r}", k, "ext"); put(J, f"B{r}", a.coupon, "ext", "0.000"); put(J, f"C{r}", md, "ext", "yyyy-mm-dd"); put(J, f"D{r}", f"=(C{r}-{SET})/365", "calc", "0.00"); put(J, f"E{r}", a.clean_market, "ext", "0.000000")
    put(J, f"F{r}", a.clean_model, "ext", "0.000000"); put(J, f"G{r}", f"=YIELD({SET},C{r},B{r}/100,E{r},100,2,1)*100", "calc", "0.0000"); put(J, f"H{r}", f"=(G{r}-YIELD({SET},C{r},B{r}/100,F{r},100,2,1)*100)*100", "calc", "0.0"); put(J, f"I{r}", f"=(G{r}-{a.ytm:.10f})*100", "calc", "0.0E+00")
JE = 4 + len(fit)
gs = rd("curve_vs_gsw")
head(J, 4, ["만기", "부트스트랩 제로 %", "연준 GSW 제로 %", "차이 bp"], 11)
for r, (t, a) in enumerate(gs.iterrows(), 5):
    put(J, f"K{r}", int(t), "lab"); put(J, f"L{r}", a.bootstrap_zero_cc, "ext", "0.000"); put(J, f"M{r}", a.gsw_zero_cc, "ext", "0.000"); put(J, f"N{r}", f"=(L{r}-M{r})*100", "calc", "0.0")
for c, w in zip("KLMN", (8, 16, 16, 10)):
    J.column_dimensions[c].width = w
put(J, "K14", "2026-12-18 기준, 연속복리. GSW는 지표물과 직전 발행물을 뺀 국채로 추정한 평활 곡선이라 20년 이상에서 차이가 큼", "note")
J.freeze_panes = "B5"

# ---------------------------------------------------------------- ETF
mr = rd("etf_monthly_returns")
O = sheet("ETF Strategy", "기존 ETF 국면별 배분 전략 재검증", "월수익률은 전략 단위 계산값이며 원자료 가격은 재배포 제한 때문에 싣지 않음. 성과 지표는 아래 월수익률에서 수식으로 계산. 최대낙폭은 일별 NAV 기준 Python 값", [30] + [14] * 7)
nm = list(mr.columns)
head(O, 4, ["지표"] + nm[:-1])
MR0, MR1 = 34, 33 + len(mr)
pfm = rd("etf_performance")
for j, n in enumerate(nm[:-1]):
    c, q = L(j + 2), f"{L(j + 2)}${MR0}:{L(j + 2)}${MR1}"
    for r, (lb, f, kd, fm) in enumerate((("누적수익률, %", f"=(EXP(SUMPRODUCT(LN(1+{q})))-1)*100", "calc", "0.0"), ("연 변동성, %", f"=STDEV({q})*SQRT(12)*100", "calc", "0.00"),
                                         ("Sharpe, 무위험 차감", f"=(AVERAGE({q})-AVERAGE($G${MR0}:$G${MR1}))*12/(SQRT(VAR({q})+VAR($G${MR0}:$G${MR1})-2*COVAR({q},$G${MR0}:$G${MR1})*{len(mr)}/{len(mr) - 1})*SQRT(12))", "calc", "0.00"),
                                         ("연 수익률, %", float(pfm.cagr[n] * 100), "ext", "0.00"), ("최대낙폭 일별, %", float(pfm.mdd_daily[n] * 100), "ext", "0.0"), ("연 매매금액, 매수+매도 %", float(pfm.turnover_two_way[n] * 100), "ext", "0")), 5):
        put(O, f"A{r}", lb, "lab"); put(O, f"{c}{r}", f, kd, fm)
br = pd.read_csv(RES / "etf_bridge.csv", encoding="utf-8-sig")
head(O, 13, ["수정 단계, 누적", "국면 연수익 %", "국면 Sharpe", "국면 최대낙폭 %", "동일가중 연수익 %", "동일가중 Sharpe", "동일가중 최대낙폭 %"])
for r, st in enumerate(br.step.unique(), 14):
    put(O, f"A{r}", st, "lab")
    for j, n in enumerate(("국면 전략", "동일가중")):
        a = br[(br.step == st) & (br.strategy == n)].iloc[0]
        for i, (v, fm) in enumerate(((a.cagr * 100, "0.00"), (a.sharpe, "0.00"), (a.mdd * 100, "0.0"))):
            put(O, f"{L(2 + 3 * j + i)}{r}", float(v), "ext", fm)
bo = rd("etf_bootstrap")
head(O, 21, ["Sharpe 차이, 6개월 블록 부트스트랩", "차이", "95% 하한", "95% 상한"])
for r, (n, a) in enumerate(bo.iterrows(), 22):
    put(O, f"A{r}", n, "lab")
    for i, v in enumerate(a):
        put(O, f"{L(2 + i)}{r}", float(v), "ext", "0.00")
at = S["etf"]["attribution"]
head(O, 26, ["금리 기여, 연 %, 참조 듀레이션 근사", "값"])
for r, (n, v) in enumerate((("국면 전략 자체", at["strategy_rate"]), ("동일가중", at["ew_rate"])), 27):
    put(O, f"A{r}", n, "lab"); put(O, f"B{r}", v, "ext", "0.00")
put(O, "A29", "듀레이션 조정이 더한 금리 효과", "lab", bold=True); put(O, "B29", "=B27-B28", "calc", "0.00", True)
head(O, 33, ["월"] + nm)
for r, (d, a) in enumerate(mr.iterrows(), MR0):
    put(O, f"A{r}", d[:7], "lab")
    for j, v in enumerate(a):
        put(O, f"{L(2 + j)}{r}", float(v), "ext", "0.00%")
O.column_dimensions["A"].width = 40

# ---------------------------------------------------------------- Sources
Sx = sheet("Sources", "자료 출처와 이용 조건", "기준일이 다른 자료는 따로 표시", [34, 26, 24, 16, 60, 34, 42, 26])
LINK = {"https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve": "재무부, Daily Treasury Rates",
        "https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate": "TreasuryDirect, FedInvest Historical Prices", "https://www.federalreserve.gov/data/nominal-yield-curve.htm": "연준, Nominal Yield Curve",
        "https://home.treasury.gov/data/treasury-coupon-issues-and-corporate-bond-yield-curve/corporate-bond-yield-curve": "재무부, HQM Corporate Bond Yield Curve", "https://www.newyorkfed.org/markets/reference-rates/sofr": "뉴욕 연은, SOFR",
        "https://www.bls.gov/cpi/": "BLS, Consumer Price Index", "https://www.bea.gov/data/personal-consumption-expenditures-price-index-excluding-food-and-energy": "BEA, Core PCE Price Index",
        "https://finance.yahoo.com/quote/TLT/history/": "Yahoo Finance, TLT", "https://www.federalreserve.gov/releases/h15/": "연준, H.15 Selected Interest Rates"}
head(Sx, 4, ["자료", "제공처", "기간 또는 기준일", "이 파일 포함", "이용 조건과 정의", "시계열 ID 또는 파일", "원자료 링크", "FRED 링크 (대표 시계열)"])
for r, row in enumerate((
    ("Treasury Daily Par Yield Curve", "U.S. Treasury, FRED DGS 계열(H.15)", "2026-12-22", "포함", "미국 정부 자료. 오후 3시 30분경 참고 매수호가(체결가 아님)로 만든 par yield, 반기 복리. 재무부는 단조볼록 방식으로 보간",
     "DGS3MO, DGS6MO, DGS1, DGS2, DGS3, DGS5, DGS7, DGS10, DGS20, DGS30", "https://home.treasury.gov/resource-center/data-chart-center/interest-rates/TextView?type=daily_treasury_yield_curve", "DGS10"),
    ("국채 종목별 가격", "TreasuryDirect FedInvest", "2026-12-22", "포함", "재무부가 뉴욕 연은 호가 자료로 산출해 정부계정 거래와 평가에 쓰는 참고가격. 체결가가 아님. End of Day를 Clean Price로 사용(지표물 YTM이 H.15와 맞는지로 확인). 산출 시각과 호가 기준은 공식 문서에서 확인하지 못함",
     "CUSIP은 Bonds 시트 C열", "https://www.treasurydirect.gov/GA-FI/FedInvest/selectSecurityPriceDate", None),
    ("연준 GSW 수익률곡선", "Federal Reserve Board", "2026-12-18", "일부 포함", "연구자료이며 공식 통계가 아니고 수정될 수 있음. 제로는 연속복리, par는 반기",
     "feds200628.csv의 SVENY, SVENPY", "https://www.federalreserve.gov/data/nominal-yield-curve.htm", None),
    ("HQM 회사채 스팟금리", "U.S. Treasury, FRED HQMCB", "2026-11 월평균", "저장소에 포함", "AAA에서 A등급. IG 스프레드 가정의 근거로만 사용",
     "HQMCB5YR, HQMCB10YR", "https://home.treasury.gov/data/treasury-coupon-issues-and-corporate-bond-yield-curve/corporate-bond-yield-curve", "HQMCB10YR"),
    ("SOFR, 정책금리", "뉴욕 연은, FRED", "2026-12-22", "값 1개", "현금 수익률 비교와 RV 조달금리 가정의 기준. 12월 22일분은 다음 영업일 공개",
     "SOFR, DFEDTARL, DFEDTARU, DFF", "https://www.newyorkfed.org/markets/reference-rates/sofr", "SOFR"),
    ("CPI, 실업률, 고용", "BLS, FRED", "2026-11", "포함", "계절조정. 이후 수정될 수 있음", "CPIAUCSL, CPILFESL, UNRATE, PAYEMS", "https://www.bls.gov/cpi/", "CPILFESL"),
    ("PCE 물가", "BEA, FRED", "2026-11", "포함", "계절조정. 이후 수정될 수 있음", "PCEPI, PCEPILFE", "https://www.bea.gov/data/personal-consumption-expenditures-price-index-excluding-food-and-energy", "PCEPILFE"),
    ("ICE BofA IG, HY OAS", "ICE Data Indices, FRED", "2023-12 이후만 제공", "제외", "2026년 4월부터 FRED는 3년치만 제공. 사전 서면 승인 없이 재배포 금지라 값을 싣지 않음",
     "BAMLC0A0CM, BAMLH0A0HYM2", None, "BAMLH0A0HYM2"),
    ("Moody's Baa 10년 스프레드", "Moody's, FRED BAA10Y", "2008-01 ~ 2026-12-22", "제외", "ETF 신호 계산과 보고서의 스프레드 수준 비교에 사용. 원자료는 직접 내려받아야 함", "BAA10Y", None, "BAA10Y"),
    ("ETF 수정종가", "Yahoo Finance", "2008-01 ~ 2026-12-23", "제외", "개인 이용 조건이라 원자료를 싣지 않음. 전략 단위 결과만 기재", "SHY, IEF, TLT, LQD, HYG", "https://finance.yahoo.com/quote/TLT/history/", None),
    ("3개월 국채 수익률", "Federal Reserve Board, FRED", "2008-01 ~ 2026-12-22", "저장소에 포함", "Sharpe의 무위험수익률. 할인 기준 수익률", "DTB3", "https://www.federalreserve.gov/releases/h15/", "DTB3"),
    ("10년 실질금리, 기대인플레이션", "Federal Reserve Board, 세인트루이스 연은", "2026-12-22", "저장소에 포함", "보고서의 금리 요인 분해에 사용", "DFII10, T10YIE", "https://www.federalreserve.gov/releases/h15/", "DFII10")), 5):
    for j, v in enumerate(row):
        u = f"https://fred.stlouisfed.org/series/{v}" if j == 7 and v else v
        c = put(Sx, f"{L(j + 1)}{r}", f"FRED {v}" if j == 7 and v else LINK.get(v, v) if j == 6 else v, "lab")
        c.alignment = Alignment(wrap_text=True, vertical="top")
        if j > 5 and u:
            c.hyperlink, c.font = u, Font(name=FN, size=9, color="1D4ED8", underline="single")

# ---------------------------------------------------------------- Checks
Ck = sheet("Checks", "검산", "Excel 수식과 Python, QuantLib 결과 대조. Inputs를 바꾸면 Python 대조 항목은 불일치로 바뀌는 것이 정상", [58, 16, 16, 14, 10])
head(Ck, 4, ["항목", "Excel", "기준값", "허용 오차", "결과"])
ps, sp_, crr = rd("portfolio_summary"), rd("scenario_pnl_pct"), rd("carry_rolldown")
nodes = rd("curve_nodes")
items = [("비중 합계, 포트폴리오", f"=Portfolio!C{5 + NB}", 100, 1e-9), ("비중 합계, 벤치마크", f"=Portfolio!D{5 + NB}", 100, 1e-9),
         ("10년 할인계수, QuantLib", f"=Curve!F{N0 + 21}", float(nodes.df_quantlib.iloc[21]), 1e-10), ("30년 할인계수, QuantLib", f"=Curve!F{NE}", float(nodes.df_quantlib.iloc[61]), 1e-10),
         ("국채 7종 모형가격과 평가가격 차이 합", "=SUMPRODUCT(ABS(Bonds!M5:M11-Bonds!I5:I11))", 0, 1e-6), ("종목 10개 가격, QuantLib 차이 최대", "=MAX(MAX(Bonds!V5:V14),-MIN(Bonds!V5:V14))", 0, 1e-6),
         ("종목 10개 듀레이션, QuantLib 차이 최대", "=MAX(MAX(Bonds!X5:X14),-MIN(Bonds!X5:X14))", 0, 1e-5), ("10년물 볼록성, QuantLib", f"=Bonds!P{b10}", float(bt.cx_quantlib["UST10"]), 1e-4),
         ("키레이트 합 - 평행 DV01, 포트폴리오 USD/bp", f"='Key Rate DV01'!L{KP}-'Key Rate DV01'!M{KP}", 0, .5), ("재평가, QuantLib 차이 최대 %p", f"=MAX(MAX(Approximation!I5:I{XE}),-MIN(Approximation!I5:I{XE}))", 0, 1e-5),
         ("국채 325종 YTM, Python 차이 최대 bp", f"=MAX(MAX('Curve Fit'!I5:I{JE}),-MIN('Curve Fit'!I5:I{JE}))", 0, 1e-3), ("포트폴리오 듀레이션", f"=Portfolio!C{M0 + 1}", ps.loc["mod_dur", "포트폴리오"], 1e-5),
         ("포트폴리오 DV01, USD/bp", f"=Portfolio!C{M0 + 3}", ps.loc["dv01_usd", "포트폴리오"], .05), ("경기침체 동시 손익, %", f"=Scenarios!D{5 + SC.index('경기침체')}", sp_.loc["경기침체", "p_joint"], 1e-6),
         ("인플레이션 재상승 상대 손익, %", f"=Scenarios!J{5 + SC.index('인플레이션 재상승')}", sp_.loc["인플레이션 재상승", "rel_joint"], 1e-6), ("금리 +100bp에서 가격 하락", "=IF(Scenarios!D5<0,1,0)", 1, 0), ("스프레드 확대에서 가격 하락", f"=IF(Scenarios!D{5 + SC.index('스프레드 확대만')}<0,1,0)", 1, 0),
         ("캐리와 롤다운 현금 대사 차이 최대", "=MAX(MAX('Carry Rolldown'!P5:P14),-MIN('Carry Rolldown'!P5:P14))", 0, 1e-9), ("2년물 캐리+롤다운", f"='Carry Rolldown'!O{b2}", crr.total["UST2"], 1e-6),
         ("RV 순 DV01, USD/bp", "=RV!D8", 0, 1e-6), ("RV 3개월 순손익, USD", "=RV!D16", rv["net_3m"], .5), ("RV 손익분기 평탄화, 전체 재평가 bp", "=RV!B21", rv["breakeven_exact_bp"], .01), ("RV 하위 1% 손익, 전체 재평가 USD", "=RV!B24", rv["loss_p01"], 1), ("HY 스프레드 손익분기, bp", f"='Carry Rolldown'!B{SB + 2}", S["spread_breakeven_bp"]["HY5"], 1e-4), ("포트폴리오 3개월 총수익, %", f"='Carry Rolldown'!U{6 + NB}", S["port_carry"]["포트폴리오"]["gross"], 1e-6), ("RV 2s10s -25bp 손익, USD", "=RV!C37", float(rd("rv_grid_3m").loc[0, "-25"]) if 0 in rd("rv_grid_3m").index else 0, 1),
         ("국면 전략 Sharpe", "='ETF Strategy'!B7", pfm.sharpe["국면 전략"], 1e-6), ("동일가중 Sharpe", "='ETF Strategy'!C7", pfm.sharpe["동일가중"], 1e-6)]
for r, (n, f, v, tol) in enumerate(items, 5):
    put(Ck, f"A{r}", n, "lab"); put(Ck, f"B{r}", f, "calc", "0.000000"); put(Ck, f"C{r}", float(v), "ext", "0.000000"); put(Ck, f"D{r}", tol, "lab", "0E+00"); put(Ck, f"E{r}", f'=IF(ABS(B{r}-C{r})<=D{r},"일치","확인")')
CE = 4 + len(items)
put(Ck, f"A{CE + 2}", "불일치 개수", "lab", bold=True); put(Ck, f"B{CE + 2}", f'=COUNTIF(E5:E{CE},"확인")', "calc", "0", True)
for ws, a in ((Ck, f"E5:E{CE}"), (Pp, f"E{LM}:E{LM + 4}"), (V, "D25:D28")):
    for t in ("확인", "초과", "아니오", "미채택"):
        ws.conditional_formatting.add(a, CellIsRule(operator="equal", formula=[f'"{t}"'], font=Font(name=FN, size=9, color="B42318", bold=True)))

# ---------------------------------------------------------------- Summary
A_ = sheet("Summary", "미국 채권 운용전략과 포트폴리오 위험, 계산 파일", "임민하, 2026-12-24. 공개자료로 만든 개인 연구이며 가상 포트폴리오입니다. 실제 운용 실적이 아닙니다", [40, 16, 16, 16, 60])
head(A_, 4, ["핵심 결과", "포트폴리오", "벤치마크", "차이"])
for r, (n, p, b, fm) in enumerate((("수정 듀레이션, 년", f"=Portfolio!C{M0 + 1}", f"=Portfolio!D{M0 + 1}", "0.00"), ("DV01, USD/bp", f"=Portfolio!C{M0 + 3}", f"=Portfolio!D{M0 + 3}", "#,##0"), ("YTM, %", f"=Portfolio!C{M0}", f"=Portfolio!D{M0}", "0.00"),
                                   *((f"{n}, %", f"=Scenarios!D{5 + SC.index(n)}", f"=Scenarios!H{5 + SC.index(n)}", "0.00") for n in ("평행 +100bp", "경기침체", "인플레이션 재상승")), ("3개월 총수익, SOFR 차감 전, %", f"='Carry Rolldown'!U{6 + NB}", f"='Carry Rolldown'!U{7 + NB}", "0.00"), ("3개월 초과수익, SOFR 차감 후, %", f"='Carry Rolldown'!Q{6 + NB}", f"='Carry Rolldown'!Q{7 + NB}", "0.00")), 5):
    put(A_, f"A{r}", n, "lab"); put(A_, f"B{r}", p, "link", fm); put(A_, f"C{r}", b, "link", fm); put(A_, f"D{r}", f"=B{r}-C{r}", "calc", fm + ";-" + fm)
for r, (n, f) in enumerate((("2s10s 스티프너 판단", "=RV!D28"), ("기존 ETF 전략 판단", "미채택"), ("전환 기준을 적용한 ETF 전략 판단", "미채택"), ("검산 불일치 개수", f"=Checks!B{CE + 2}")), 14):
    put(A_, f"A{r}", n, "lab"); put(A_, f"B{r}", f, "link")
head(A_, 19, ["셀 구분", "예시", "의미"])
for r, (n, k, t) in enumerate((("입력", "in", "바꿀 수 있는 시장 입력"), ("가상 가정", "hyp", "작성자가 정한 값. 근거는 Inputs 주석"), ("외부 자료", "ext", "공식 자료 또는 Python 결과를 옮긴 값"), ("계산", "calc", "같은 시트의 수식"), ("연결", "link", "다른 시트의 값을 가져온 수식")), 20):
    put(A_, f"A{r}", n, "lab"); put(A_, f"B{r}", 1.23, k, "0.00"); put(A_, f"C{r}", t, "note")
head(A_, 27, ["사용 방법"])
for r, t in enumerate(("Inputs 15행의 금리, 16행의 사용자 충격, 21~23행의 스프레드를 바꾸면 곡선, 가격, 키레이트, 시나리오, 캐리, RV가 다시 계산됨", "국채 가격은 FedInvest 평가가격에서 출발하고, 금리를 바꾸면 곡선 대비 스프레드를 유지한 채 재평가됨", "Portfolio의 비중을 바꾸면 위험 한도 판정이 바뀜. 합계는 100이어야 함",
                      "ETF Strategy와 Curve Fit의 갈색 값은 Python 결과. 재현은 github.com/haa7717/global-fixed-income-strategy"), 28):
    put(A_, f"A{r}", t, "note")
order = ["Summary", "Inputs", "Market Data", "Curve", "Curve Fit", "Bonds", "Cashflows", "Approximation", "Key Rate DV01", "Portfolio", "Scenarios", "Carry Rolldown", "RV", "ETF Strategy", "Sources", "Checks"]
wb._sheets = [wb[n] for n in order]
for ws in wb:
    ws.page_setup.orientation, ws.page_setup.fitToWidth, ws.page_setup.fitToHeight = "landscape", 1, 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
wb.active = 0
out = ROOT / "reports/Fixed_Income_Risk_Workbook.xlsx"
wb.save(out)
so = shutil.which("soffice")
if so:  # 수식 값을 미리 계산해 저장. 없으면 Excel에서 처음 열 때 계산됨
    with tempfile.TemporaryDirectory() as td:
        subprocess.run([so, "--headless", "--convert-to", "xlsx:Calc MS Excel 2007 XML", "--outdir", td, str(out)], check=True, capture_output=True)
        shutil.copy(Path(td) / out.name, out)
print(out)

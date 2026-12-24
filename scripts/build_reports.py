"""results/의 값만 읽어 Research Note와 Market View PDF를 만든다. 보고서 숫자는 직접 입력하지 않는다."""
import io
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fi import data as dt  # noqa: E402

RES, OUT, C = ROOT / "results", ROOT / "reports", dt.CFG
# 색은 역할로만 쓴다. ACCENT는 결론 문장과 그 근거가 되는 자료 한 점에만 쓴다
TEXT, MUTED = "#242424", "#686868"          # 제목과 본문, 보조 텍스트
PORT, BENCH = "#242424", "#D8D6D3"          # 포트폴리오, 벤치마크
SERIES, RULE = "#8F8C88", "#CFCDCA"         # 비교 시계열과 보조 자료, 구분선
ACCENT = "#7D3545"
plt.rcParams.update({"font.family": "Noto Sans CJK KR", "font.size": 7.6, "svg.fonttype": "none", "axes.edgecolor": SERIES, "axes.linewidth": .6, "axes.spines.top": False, "axes.spines.right": False,
                     "text.color": TEXT, "axes.labelcolor": TEXT, "xtick.color": TEXT, "ytick.color": TEXT, "xtick.labelcolor": TEXT, "xtick.major.size": 2, "ytick.major.size": 0, "axes.unicode_minus": False})
rd = lambda n, **k: pd.read_csv(RES / f"{n}.csv", encoding="utf-8-sig", index_col=0, **k)
S = json.loads((RES / "summary.json").read_text(encoding="utf-8"))
MK, BT, PS, KD, SC, CR = rd("market_rates"), rd("bonds"), rd("portfolio_summary"), rd("portfolio_krdv01"), rd("scenario_pnl_pct"), rd("carry_rolldown")
RVC, RVG, FIT, BK, GS = rd("rv_carry"), rd("rv_grid_3m"), rd("treasury_fit"), rd("treasury_fit_bucket"), rd("curve_vs_gsw")
AP = pd.read_csv(RES / "approximation.csv", encoding="utf-8-sig").set_index(["id", "shift_bp"])
SBP = rd("scenario_bond_pnl_per100")
PF, BR, YR = rd("etf_performance"), pd.read_csv(RES / "etf_bridge.csv", encoding="utf-8-sig").set_index(["step", "strategy"]), rd("etf_calendar_year")
PAR = dt.par_history()
POL = pd.read_csv(dt.PUB / "policy_and_real_rates.csv", index_col=0)
M, RV, H, E, LIM = S["macro"], S["rv"], S["history"], S["etf"], S["limits"]
P_, B_, X_ = "포트폴리오", "벤치마크", "차이"
n0 = lambda x: f"{x:,.0f}"
n1 = lambda x: f"{x:.1f}"
n2 = lambda x: f"{x:.2f}"
s1 = lambda x: "0.0" if abs(x) < .05 else f"{x:+.1f}"
s2 = lambda x: "0.00" if abs(x) < .005 else f"{x:+.2f}"
s0 = lambda x: "0" if abs(x) < .5 else f"{x:+,.0f}"
pc = lambda x, d=1: f"{x * 100:.{d}f}%"
CUSH = {k: CR.breakeven_bp[k] / H["rate_3m_std_3y"][f"DGS{k[3:]}"] for k in ("UST2", "UST5", "UST10", "UST30")}


def svg(fig, name=None):
    if name:
        (OUT / "figures").mkdir(exist_ok=True)
        fig.savefig(OUT / "figures" / f"{name}.png", dpi=220, facecolor="white")
    b = io.StringIO()
    fig.savefig(b, format="svg", transparent=True)
    plt.close(fig)
    t = b.getvalue()
    return t[t.index("<svg"):]


def table(head, rows, bold=(), cls="", widths=None):
    col = "".join(f'<col style="width:{w}%">' for w in widths) if widths else ""
    return (f'<table class="{cls}"><colgroup>{col}</colgroup><thead><tr>' + "".join(f"<th>{x}</th>" for x in head) + "</tr></thead><tbody>"
            + "".join(f'<tr class="{"b" if i in bold else ""}">' + "".join(f"<td>{x}</td>" for x in r) + "</tr>" for i, r in enumerate(rows)) + "</tbody></table>")


def brief(items):
    """첫 화면 요약. (항목, 판단, 근거)를 두 단으로 나눈 얇은 괘선 표."""
    return '<div class="brief">' + "".join(f"<div><span>{k}</span><b>{v}</b><span>{w}</span></div>" for k, v, w in items) + "</div>"


def fig_curve(w=3.45, h=1.62, name=None):
    fig, ax = plt.subplots(figsize=(w, h))
    x = np.arange(10)
    lab = ["3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "20Y", "30Y"]
    for d, c, lw, ls, t in (("2026-09-22", SERIES, 1.3, ":", "9월 22일"), ("2026-11-20", SERIES, 1.1, "--", "11월 20일"), ("2026-12-22", PORT, 1.9, "-", "12월 22일")):
        y = PAR.loc[d, C["fred_ids"]].astype(float).values
        ax.plot(x, y, color=c, lw=lw, ls=ls, label=t)
    for i in (0, 3, 7, 9):
        ax.text(i - (.25 if i == 7 else 0), y[i] + .06, n2(y[i]), ha="right" if i == 7 else "center", va="bottom", fontsize=7.6, fontweight="bold")
    ax.axhspan(4.0, 4.25, color=BENCH, alpha=.5, lw=0)
    ax.text(9.2, 4.125, "정책금리 4.00~4.25", ha="right", va="center", fontsize=7)
    ax.set_xticks(x, lab)
    ax.set_xlim(-.55, 9.35)
    ax.set_ylim(3.95, 5.75)
    ax.set_yticks([4, 4.5, 5, 5.5], ["4.0", "4.5", "5.0", "5.5"])
    ax.legend(frameon=False, fontsize=7, loc="upper left", handlelength=2.2, borderpad=0, labelspacing=.25)
    fig.tight_layout(pad=.3)
    return svg(fig, name)


def fig_slope(name=None):
    h = pd.read_csv(dt.PUB / "h15_rates_history.csv", index_col=0, parse_dates=True)["2008":]
    y = ((h.DGS10 - h.DGS2) * 100).dropna()
    fig, ax = plt.subplots(figsize=(7.05, 1.28))
    ax.fill_between(y.index, y.where(y < 0), 0, color=BENCH, lw=0)
    ax.plot(y.index, y, color=PORT, lw=.9)
    ax.axhline(0, color=TEXT, lw=.6)
    ax.scatter([y.index[-1]], [y.iloc[-1]], s=16, color=ACCENT, zorder=3)
    ax.text(y.index[-1], y.iloc[-1] + 75, f"{y.iloc[-1]:.0f}bp", ha="right", fontsize=8, fontweight="bold", color=ACCENT)
    ax.set_yticks([-100, 0, 100, 200, 300])
    ax.set_xlim(y.index[0], y.index[-1] + pd.Timedelta(days=90))
    fig.tight_layout(pad=.3)
    return svg(fig, name)


def fig_cushion(w=3.45, h=1.62, name=None):
    fig, ax = plt.subplots(figsize=(w, h))
    k = ["UST2", "UST5", "UST10", "UST30"]
    v = [CR.breakeven_bp[i] for i in k]
    ax.bar(range(4), v, color=[ACCENT, BENCH, BENCH, BENCH], width=.5)
    for i, (a, q) in enumerate(zip(v, k)):
        ax.text(i, a + .25, f"{a:.1f}bp", ha="center", va="bottom", fontsize=8, fontweight="bold")
    ax.set_xticks(range(4), [f"{q[3:]}년\n{CUSH[q]:.2f}배" for q in k], linespacing=1.35)
    ax.set_yticks([])
    ax.set_ylim(0, 13.5)
    ax.spines["left"].set_visible(False)
    fig.tight_layout(pad=.3)
    return svg(fig, name)


def fig_krd(name=None):
    fig, ax = plt.subplots(figsize=(7.05, 1.55))
    lab = ["3M", "6M", "1Y", "2Y", "3Y", "5Y", "7Y", "10Y", "20Y", "30Y"][2:]
    k = KD.iloc[2:]
    x = np.arange(len(k))
    ax.bar(x - .2, k[P_] / 1e3, .38, color=PORT, label=P_)
    ax.bar(x + .2, k[B_] / 1e3, .38, color=BENCH, label=B_)
    for i, d in enumerate(k[X_]):
        ax.text(i, max(k[P_].iloc[i], k[B_].iloc[i]) / 1e3 + .4, s1(d / 1e3), ha="center", fontsize=7.6)
    ax.set_xticks(x, lab)
    ax.set_yticks([0, 5, 10, 15])
    ax.set_ylim(0, 18.5)
    ax.legend(frameon=False, fontsize=7.2, loc="upper right", ncol=2, borderpad=0)
    fig.tight_layout(pad=.3)
    return svg(fig, name)


def fig_scen(name=None, h=1.75):
    ks = ["평행 +100bp", "평행 -100bp", "Bear Steepener", "Bear Flattener", "경기침체", "인플레이션 재상승"]
    fig, ax = plt.subplots(figsize=(7.05, h))
    x = np.arange(len(ks))
    for off, col, c, t in ((-.2, "p", PORT, P_), (.2, "b", BENCH, B_)):
        v = [SC.loc[k, f"{col}_joint"] for k in ks]
        ax.bar(x + off, v, .38, color=c, label=t)
        for i, a in enumerate(v):
            ax.text(i + off, a + (.15 if a > 0 else -.15), n1(a), ha="center", va="bottom" if a > 0 else "top", fontsize=7.3)
    ax.axhline(0, color=TEXT, lw=.6)
    ax.set_xticks(x, ks)
    ax.tick_params(axis="x", length=0, pad=2)
    ax.set_yticks([])
    ax.set_ylim(-8.2, 8.6)
    ax.spines["left"].set_visible(False)
    ax.legend(frameon=False, fontsize=7.2, loc="upper right", ncol=2, borderpad=0)
    fig.tight_layout(pad=.3)
    return svg(fig, name)


def fig_resid(name=None):
    fig, ax = plt.subplots(figsize=(3.3, 1.75))
    f = FIT[FIT.years > 1]
    ax.scatter(f.years, f.resid_bp, s=5, color=SERIES, lw=0)
    o = BT[BT.sector == "UST"]
    yrs = [FIT.years[c] for c in o.cusip]
    ax.scatter(yrs, o.resid_bp, s=20, color=PORT, zorder=3, label="분석 대상 지표물 7종")
    ax.axhline(0, color=TEXT, lw=.6)
    ax.set_ylim(-18, 14)
    ax.set_xticks([1, 5, 10, 20, 30], ["1년", "5년", "10년", "20년", "30년"])
    ax.set_yticks([-15, -10, -5, 0, 5, 10])
    ax.legend(frameon=False, fontsize=7.2, loc="lower right", borderpad=0, handletextpad=.2)
    fig.tight_layout(pad=.3)
    return svg(fig, name)


def fig_etf(name=None):
    nv = rd("etf_nav_weekly", parse_dates=True)
    fig, ax = plt.subplots(figsize=(7.05, 1.65))
    for n, c, lw, ls in (("60/40", SERIES, 1, ":"), ("동일가중", SERIES, 1.3, "-"), ("전환 기준 적용", PORT, .8, "--"), ("국면 전략", PORT, 1.6, "-")):
        ax.plot(nv.index, nv[n], color=c, lw=lw, ls=ls, label=f"{n} {nv[n].iloc[-1]:.2f}")
    ax.set_yticks([1, 1.4, 1.8])
    ax.legend(frameon=False, fontsize=7.2, loc="upper left", borderpad=0, labelspacing=.2, ncol=2, handlelength=2.4)
    fig.tight_layout(pad=.3)
    return svg(fig, name)


CSS = """
@page{size:A4;margin:0} *{box-sizing:border-box} html,body{margin:0;background:#fff}
body{font-family:'Noto Sans CJK KR';color:%(TEXT)s;font-size:9.4pt;line-height:1.55;word-break:keep-all;-webkit-print-color-adjust:exact}
.page{width:210mm;height:297mm;padding:11.5mm 15.5mm 12mm;position:relative;page-break-after:always;overflow:hidden} .page:last-child{page-break-after:auto}
.top,.foot{display:flex;justify-content:space-between;font-size:7.4pt;color:%(MUTED)s} .top{margin-bottom:5mm}
.foot{position:absolute;left:15.5mm;right:15.5mm;bottom:7mm;border-top:.4pt solid %(RULE)s;padding-top:1.1mm}
h1{font-size:19pt;line-height:1.25;margin:0;font-weight:700;letter-spacing:-.3pt} .call{font-size:12.5pt;line-height:1.4;font-weight:500;color:%(ACCENT)s;margin:.8mm 0 2.4mm}
h2{font-size:14pt;margin:0 0 1.4mm;font-weight:500;line-height:1.35;letter-spacing:-.2pt} h2.next{margin-top:4mm} h3{font-size:9.6pt;margin:2.8mm 0 .5mm;font-weight:700;line-height:1.4}
p{margin:0 0 1.7mm} .cap{font-size:8.8pt;line-height:1.4;font-weight:700;margin:3mm 0 0;border-top:.9pt solid %(TEXT)s;padding:.9mm 0 .8mm} .cap span{font-weight:400;color:%(MUTED)s;margin-left:1mm}
.src{font-size:7.4pt;color:%(MUTED)s;line-height:1.42;margin:1mm 0 2mm}
table{border-collapse:collapse;width:100%%;font-size:8.4pt;line-height:1.35;border-top:.4pt solid %(RULE)s;border-bottom:.6pt solid %(SERIES)s;font-variant-numeric:tabular-nums}
th{white-space:nowrap;font-weight:400;color:%(MUTED)s;text-align:right;padding:.8mm 1.1mm;border-bottom:.6pt solid %(SERIES)s;vertical-align:bottom} td{text-align:right;padding:.65mm 1.1mm;border-bottom:.3pt solid %(RULE)s}
th:first-child,td:first-child{text-align:left;padding-left:0} th:last-child,td:last-child{padding-right:0} tr:last-child td{border-bottom:0} tr.b td{font-weight:700} tr.b:last-child td{border-top:.6pt solid %(SERIES)s}
table.t td,table.t th{text-align:left;vertical-align:top} .kv{border-top:.9pt solid %(TEXT)s} .kv td:first-child{color:%(MUTED)s}
.brief{display:grid;grid-template-columns:1fr 1.24fr;column-gap:7mm;border-bottom:.4pt solid %(RULE)s;margin:2.6mm 0 3.6mm}
.brief div{display:grid;grid-template-columns:31mm 18mm 1fr;align-items:baseline;border-top:.4pt solid %(RULE)s;padding:.75mm 0;font-size:8.6pt;line-height:1.4} .brief span{color:%(MUTED)s} .brief b{font-size:9.6pt}
.brief div:nth-child(odd){grid-template-columns:23mm 17mm 1fr} .brief.v{grid-template-columns:1fr 1fr} .brief.v div,.brief.v div:nth-child(odd){grid-template-columns:15mm 25mm 1fr}
.roomy td{padding-top:.8mm;padding-bottom:.8mm}
.cols{display:flex;gap:7mm} .cols>div{flex:1;min-width:0} .cols>div>h3:first-child{margin-top:0} .cols>div>h3.side:first-child{margin-top:3.6mm} .dense .cols>div>h3.side:first-child{margin-top:2.9mm} .cap+.cols{margin-top:0} .rule{border-top:.9pt solid %(TEXT)s}
.dense td{padding-top:.42mm;padding-bottom:.42mm} .dense .cap{margin-top:2.3mm} .dense .src{margin-bottom:1.4mm} .dense h3{margin-top:2.2mm} .dense h2.next{margin-top:3mm} svg{display:block;width:100%%;height:auto}
""" % globals()
FOOT = "공개자료로 수행한 개인 연구이며 가상 포트폴리오임. 실제 운용 실적이나 투자 권유가 아님"
page = lambda body, n, total, left, cls="": f'<section class="page {cls}"><div class="top"><span>{left}</span><span>2026년 12월 24일, 임민하</span></div>{body}<div class="foot"><span>{FOOT}</span><span>{n} / {total}</span></div></section>'
a, b_, c_ = "2026-12-22", "2026-11-20", "2026-09-22"
dbp = lambda k, d: (MK.loc[a, k] - MK.loc[d, k]) * (1 if "s" in k else 100)
be10, rl10 = POL.T10YIE, POL.DFII10
W, WB = C["portfolio"], C["benchmark"]
AB = E["after_backtest"]
_r = FIT[(FIT.maturity >= "2036-02-01") & (FIT.maturity <= "2039-02-28") & (FIT.resid_bp < 0) & FIT.index.str.startswith("912810")].resid_bp
RICH = (-_r.max(), -_r.min())


def rate_rows():
    r = [[k, n2(MK.loc[a, k]), s0(dbp(k, b_)), s0(dbp(k, c_))] for k in ("3M", "2Y", "5Y", "10Y", "30Y")]
    r += [[f"{k}, bp", n0(MK.loc[a, k]), s0(dbp(k, b_)), s0(dbp(k, c_))] for k in ("2s10s", "5s30s")]
    r.append(["10년 실질금리", n2(rl10[a]), s0((rl10[a] - rl10[b_]) * 100), s0((rl10[a] - rl10[c_]) * 100)])
    r.append(["10년 기대인플레이션", n2(be10[a]), s0((be10[a] - be10[b_]) * 100), s0((be10[a] - be10[c_]) * 100)])
    return r


def note():
    L = "채권 리서치, 미국 금리와 크레딧"
    T = 6
    rec, inf, dn, up = (SC.loc[k] for k in ("경기침체", "인플레이션 재상승", "평행 -100bp", "평행 +100bp"))
    hy_rec = SBP[SBP.scenario == "경기침체"].joint["HY5"]
    side = table(["항목", "값"], [["가격 기준일", "2026.12.22"], ["결제일(가정)", "2026.12.23"], ["운용자산", "1억 달러 (가상)"], ["국채 비중", f"{PS.loc['ust', P_]:.0f}% ({s0(PS.loc['ust', X_])}%p)"], ["IG 비중", f"{PS.loc['ig', P_]:.0f}% ({s0(PS.loc['ig', X_])}%p)"],
                                  ["HY 비중", f"{PS.loc['hy', P_]:.0f}% ({s0(PS.loc['hy', X_])}%p)"], ["YTM", f"{n2(PS.loc['ytm', P_])}%"], ["DV01", f"{n0(PS.loc['dv01_usd', P_])} USD/bp"], ["IG 스프레드 DV01", f"{n0(PS.loc['spread_dv01_ig', P_])} USD/bp"], ["HY 스프레드 DV01", f"{n0(PS.loc['spread_dv01_hy', P_])} USD/bp"], ["3개월 총수익", f"{n2(S['port_carry'][P_]['gross'])}%"], ["3개월 SOFR 초과", f"{n2(S['port_carry'][P_]['total'])}%"]], cls="kv")
    p1 = f"""<h1>미국 채권 운용전략과 포트폴리오 위험</h1><div class="call">2년물을 늘리고 초장기물과 하이일드를 줄인다</div>
<p class="lead">금리 방향을 맞히려 하지 않고 금리가 틀리게 움직여도 버틸 여유가 큰 만기에 위험을 배분했다. 대가로 YTM은 벤치마크보다 {n2(-PS.loc['ytm', X_])}%p 낮고, 곡선이 그대로일 때 3개월 수익은 SOFR 차감 전 {n2(S['port_carry'][P_]['gross'])}%, 차감 후 {n2(S['port_carry'][P_]['total'])}%로 벤치마크({n2(S['port_carry'][B_]['gross'])}%, {n2(S['port_carry'][B_]['total'])}%)에 못 미친다.</p>
{brief([("듀레이션 판단", "소폭 축소", f"{n2(PS.loc['mod_dur', P_])}년, 벤치마크 {n2(PS.loc['mod_dur', B_])}년"), ("경기침체 상대 손익", f"{s2(rec.rel_joint)}%p", "금리 하락과 스프레드 확대 동시"), ("2s10s 스티프너", "미채택", f"손익분기 평탄화 {n1(RV['breakeven_exact_bp'])}bp"), ("평행 -100bp 상대 손익", f"{s2(dn.rel_joint)}%p", "이 구성의 가장 큰 약점")])}
<div class="cols"><div style="flex:1.62"><h3>1. 3개월 완충력은 2년물이 가장 크다</h3><p>곡선이 그대로라면 2년물은 금리가 3개월 동안 {n1(CR.breakeven_bp['UST2'])}bp 올라야 SOFR를 뺀 초과수익이 사라진다. 10년물은 {n1(CR.breakeven_bp['UST10'])}bp, 30년물은 {n1(CR.breakeven_bp['UST30'])}bp다. 만기별 금리 변동성으로 나눠도 2년물이 가장 크다.</p>
<h3>2. 2년물은 연준 전망 경로보다 높지만 이유는 나눌 수 없다</h3><p>2년물 {n2(MK.loc[a, '2Y'])}%는 12월 위원 전망 중간값을 직선으로 이은 2년 평균 {n2(S['sep_path_avg_2y'])}%보다 {n0((MK.loc[a, '2Y'] - S['sep_path_avg_2y']) * 100)}bp 높다. 인상 기대, 기간 프리미엄, 위원 전망과 시장 전망의 차이가 섞인 값이다. 근원 PCE도 {n1(M['core_pce_yoy'])}%여서 장기물까지 늘릴 근거로는 부족하다.</p>
<h3>3. 가정한 하이일드 보상으로는 침체 손실을 메우지 못한다</h3><p>스프레드를 350bp로 가정한 가상 HY 5년물은 {n0(S['spread_breakeven_bp']['HY5'])}bp만 벌어져도 같은 만기 국채보다 나은 3개월 수익이 사라지고, 침체 시나리오에서는 금리 하락분을 더해도 {n1(-hy_rec)}% 하락한다. 비중을 5%에서 2%로 줄였다.</p></div><div>{side}<div class="src">괄호는 벤치마크와의 차이. 국채는 실제 지표물, IG와 HY는 가상 채권. 자료: 자체 계산</div></div></div>
<div class="cols"><div><div class="cap">국채 par yield 곡선 <span>%</span></div>{fig_curve(name='yield_curve')}</div><div><div class="cap">손익분기 금리 상승폭 <span>3개월 보유. 배수는 3개월 표준편차 대비</span></div>{fig_cushion(name='carry_cushion')}</div></div>
<div class="src">자료: 연준 H.15, 미국 재무부, FedInvest, 뉴욕 연은 SOFR, 자체 계산. 표준편차는 최근 3년간 63영업일 금리 변화 기준. 손익분기는 종료일 DV01로 나눈 근삿값. 곡선 불변은 비교 기준이며 전망이 아님</div>
<div class="cap">시나리오 손익 <span>NAV 대비 %, 즉시 충격</span></div>{fig_scen(h=1.02)}
<div class="cap">포지션과 판단 변경 조건</div>{table(['포지션', '벤치마크 대비', '판단을 바꿀 조건'], [['2년 국채', '+4%p', f"2년물이 전망 경로 단순 평균 {n2(S['sep_path_avg_2y'])}% 아래로 내려올 때 축소"], ['20~30년 국채', '-3%p', '근원 PCE 3개월 연율이 2.5% 아래로 내리고 고용이 감소로 돌아서면 중립으로 복귀'], ['HY', '-3%p', '스프레드가 가정보다 150bp 이상 벌어지면 다시 검토']], cls='t', widths=[18, 17, 65])}"""

    mac = table(["지표", "최근 값", "의미"], [["근원 PCE", f"전년 대비 {n1(M['core_pce_yoy'])}%, 3개월 연율 {n1(M['core_pce_3m_ann'])}%", "목표 2%를 크게 웃돌고 최근 속도가 더 빠름"], ["CPI, 근원 CPI", f"전년 대비 {n1(M['cpi_yoy'])}%, {n1(M['core_cpi_yoy'])}%", "헤드라인이 근원보다 높음"],
                                          ["실업률", f"{n1(M['unrate'])}%", "고용 증가 둔화에도 낮은 수준"], ["비농업 고용", f"11월 {M['payroll_1m'] / 10:+.1f}만 명, 3개월 평균 {M['payroll_3m_avg'] / 10:+.1f}만 명", "노동 수요가 약해진 신호"], ["정책금리", "4.00~4.25%, 12월 9일 25bp 인상", "9월에 이어 두 번째 인상, 만장일치"],
                                          ["연준 위원 전망 중간값", "연말 기준 2026년 4.1%, 2027년 4.6%, 2028년 4.1%", "2027년 추가 인상 뒤 인하"]], cls="t", widths=[21, 43, 36])
    p2 = f"""<h2>시장과 커브</h2><p>최근 3개월 동안 10년물은 {n0(dbp('10Y', c_))}bp, 2년물은 {n0(dbp('2Y', c_))}bp 올랐다. 10년물 상승은 실질금리가 {n0((rl10[a] - rl10[c_]) * 100)}bp 오르고 기대인플레이션이 {n0((be10[c_] - be10[a]) * 100)}bp 내린 결과다. 물가 불안보다 긴축적인 통화정책과 견조한 성장이 금리를 올린 것으로 해석한다.</p>
<div class="cols"><div style="flex:1.05"><div class="cap">금리와 변화 <span>2026.12.22</span></div>{table(['', '수준, %', '1개월, bp', '3개월, bp'], rate_rows())}<div class="src">비교일은 11월 20일과 9월 22일. 기대인플레이션은 10년 BEI. 자료: 연준 H.15, FRED</div></div>
<div><h3 class="side">2s10s는 {n0(MK.loc[a, '2s10s'])}bp로 평탄하다</h3><p>1개월 동안 {n0(-dbp('2s10s', b_))}bp 줄었다. 2008년 이후 분포의 하위 {n0(RV['slope_pct_rank_2008'])}%에 해당한다. 낮은 수준만으로 확대를 예상하지는 않는다. 3개월 국채 금리가 25bp 넘게 오른 구간에서 2s10s는 평균 {n0(-RV['hiking_mean'])}bp 더 줄었다.</p>
<h3>30년물 할증은 크지만 변동성도 함께 부담한다</h3><p>5s30s는 {n0(MK.loc[a, '5s30s'])}bp로 3개월 전보다 {n0(dbp('5s30s', c_))}bp 벌어졌다. 30년물은 YTM이 2년물보다 {n0((BT.ytm['UST30'] - BT.ytm['UST2']) * 100)}bp 높지만 듀레이션은 8배다.</p></div></div>
<div class="cap">2s10s <span>bp, 2008년 이후 일별</span></div>{fig_slope('slope_2s10s')}<div class="src">10년물에서 2년물을 뺀 값. 음영은 역전 구간. 자료: 연준 H.15</div>
<div class="cap">경기, 물가, 정책 <span>2026년 11월 지표와 12월 FOMC</span></div>{mac}<div class="src">자료: BLS, BEA, FRED, 연준 12월 9일 성명과 경제전망. 물가와 고용은 12월 24일까지 공개된 값이며 이후 수정될 수 있음. 증가율은 지수로 직접 계산</div>
<h3>투자등급 스프레드는 벌어졌지만 장기 분포에서는 낮다</h3><p>재무부 HQM 곡선으로 본 A등급 이상 회사채 10년 스프레드는 9월 평균 {n0(S['hqm_spread_sep_bp']['10'])}bp에서 11월 평균 {n0(S['hqm_spread_nov_bp']['10'])}bp로 올랐다. 투자등급 최하단인 Moody's Baa와 10년 국채의 차이는 3개월 새 {n0(H['baa_3m_chg'])}bp 올라 {n0(H['baa_now'])}bp지만 2008년 이후 하위 {n0(H['baa_rank'])}%다. 하이일드 지표는 아니다. ICE BofA HY 지수의 OAS도 확대됐으나 공개 자료가 3년치뿐이라 장기 수준은 판단하지 않았다.</p>
<div class="cap">사실, 가정, 판단의 구분</div>{table(['구분', '내용', '포트폴리오 반영'], [['공개된 사실', '두 차례 인상, 근원 PCE 3%대, 고용 둔화, 2s10s 축소', '금리 방향을 한쪽으로 가정하지 않음'], ['작성자 가정', 'IG 5년 80bp, IG 10년 100bp, HY 5년 350bp. 상대가치 조달은 SOFR+5bp', '가상 채권 평가와 캐리 계산'], ['작성자 판단', '완충력은 단기물이 크고, 가정한 HY 스프레드로는 침체 손실을 못 메움', '2년 비중 +4%p, 20~30년 -3%p, HY -3%p'], ['판단이 틀릴 조건', '금리가 전 구간에서 급락하는 경우', f"평행 -100bp에서 벤치마크 대비 {s2(dn.rel_joint)}%p"]], cls='t', widths=[16, 48, 36])}
<div class="src">ICE 지수 값은 재배포 제한 때문에 싣지 않음. HQM 스프레드는 스팟금리 월평균에서 연준 GSW 제로금리 월평균을 뺀 값으로, BBB등급이 빠져 있어 IG 가정은 이보다 높게 둠</div>"""

    U7 = [k for k in BT.index if k.startswith("UST")]
    p3 = f"""<h2>가격평가와 모델 검증</h2><p>고시된 par yield를 할인율로 바로 쓰지 않고 부트스트랩했다. 10개 만기 사이를 선형 보간해 반기 간격 par yield를 만들고, 액면가 채권의 가격이 100이 되도록 할인계수를 짧은 만기부터 풀었다. 노드 사이는 할인계수의 로그를 선형 보간했다. 보고서 수치는 직접 작성한 Python 엔진으로 계산하고 QuantLib으로 다시 계산해 대조했다.</p>
<div class="cap">종목별 가격과 위험 <span>액면 100달러, 결제일 2026.12.23 가정</span></div>{table(['', '쿠폰, %', 'Clean', '경과이자', 'YTM, %', '수정<br>듀레이션', '볼록성', 'DV01<br>USD/bp', '스프레드 DV01<br>USD/bp', '곡선 대비<br>잔차, bp'], [[BT.label[k], f"{BT.coupon[k]:.3f}", f"{BT.clean[k]:.3f}", f"{BT.accrued[k]:.3f}", n2(BT.ytm[k]), n2(BT.mod_dur[k]), n1(BT.convexity[k]), f"{BT.dv01_curve[k]:.4f}", f"{BT.spread_dv01[k]:.4f}" if k not in U7 else '-', s1(BT.resid_bp[k]) if k in U7 else '-'] for k in BT.index], widths=[26, 8, 9, 8.5, 7.5, 8.5, 7.5, 8, 8.5, 8.5])}
<div class="src">국채 가격은 FedInvest의 End of Day 값으로, 재무부가 뉴욕 연은 호가 자료로 산출해 정부계정 평가에 쓰는 참고가격이며 체결가가 아님. 가상 IG와 HY는 액면가에 가깝게 쿠폰을 정한 모형가격이며 실제 채권의 호가가 아님. DV01은 곡선을 위아래로 1bp 옮겨 다시 평가한 값</div>
<div class="cols"><div><div class="cap">모형과 평가가격 YTM의 차이 <span>bp, 국채 {S['validation']['n_treasuries']}종</span></div>{fig_resid('model_vs_market')}<div class="src">1년 초과만 표시. 양수는 평가가격의 YTM이 곡선보다 높음. 중간값의 크기는 2~5년 {n1(BK.abs_median['2~5년'])}bp, 5~10년 {n1(BK.abs_median['5~10년'])}bp, 10~20년 {n1(BK.abs_median['10~20년'])}bp, 20년 초과 {n1(BK.abs_median['20년 초과'])}bp</div></div>
<div><h3 class="side">지표물은 1bp 안팎, 오래된 장기물은 더 벌어진다</h3><p>곡선 입력이 지표물이므로 7종의 잔차가 작은 것은 당연하다. 의미 있는 검증은 나머지 종목이다. 10~20년 구간은 평가가격의 YTM이 곡선보다 {n1(BK['median']['10~20년'])}bp 높고, 2036~2039년에 만기가 오는 옛 30년물은 {RICH[0]:.0f}~{RICH[1]:.0f}bp 낮다. 재무부는 단조볼록 방식으로, 이 보고서는 선형 보간으로 만기 사이를 채우므로 방법 차이도 섞여 있다. 거래할 수 있는 저평가나 유동성 프리미엄으로 해석하지 않는다.</p><p>연준 GSW 제로금리와는 2~10년에서 {n1(GS.diff_bp.loc[2:10].abs().max())}bp 이내, 30년에서 {n0(abs(GS.diff_bp[30]))}bp 차이가 난다. GSW는 지표물을 뺀 평활 곡선이어서 장기에서 값이 다르다. 초장기 할인율에는 이만큼의 모형 불확실성이 있다.</p></div></div>
<div class="cols"><div style="flex:1.15"><div class="cap">듀레이션 근사와 정확한 재평가 <span>가격 변화, %</span></div>{table(['', 'YTM 이동', '재평가', '듀레이션', '볼록성<br>포함'], [[f"{k[3:]}년물", f"{s:+d}bp", n2(AP.exact[(k, s)]), n2(AP.duration[(k, s)]), n2(AP.dur_cx[(k, s)])] for k in ('UST2', 'UST10', 'UST30') for s in (-100, 100)] + [["30년물", "+200bp", n2(AP.exact[('UST30', 200)]), n2(AP.duration[('UST30', 200)]), n2(AP.dur_cx[('UST30', 200)])]])}</div>
<div><div class="cap">계산 대조 <span>QuantLib 기준 최대 차이</span></div>{table(['대상', '자체 Python', 'Excel 수식'], [['할인계수', '10⁻¹⁴ 미만', '10⁻¹⁰ 미만'], ['Dirty Price', '10⁻¹² 미만', '10⁻⁶ 미만'], ['수정 듀레이션', '10⁻¹² 미만', '10⁻⁵ 미만'], ['시나리오 가격', '10⁻¹² 미만', '-'], ['키레이트 DV01', '10⁻¹² 미만', '-'], ['YTM 이동 재평가', '10⁻⁹ 미만', '10⁻⁵ 미만']])}<div class="src">가격과 듀레이션은 국채 {S['validation']['n_treasuries']}종, 나머지는 분석 종목 10개. 캐리와 롤다운은 QuantLib이 아니라 Excel과 현금 손익으로 대조. 같은 가정에서 계산이 맞는다는 뜻이며 시장가격의 검증은 아님</div></div></div>
<p style="margin-top:2.5mm">30년물은 금리가 200bp 오르면 듀레이션만으로는 손실을 {n1(AP.exact[('UST30', 200)] - AP.duration[('UST30', 200)])}%p 크게 잡는다. 그래서 시나리오 손익은 모두 재평가로 계산했다.</p>"""

    names = list(C["scenarios"])
    p4 = f"""<h2>포트폴리오와 스트레스</h2><p>투자 목적은 국채와 투자등급 중심의 이자수익 확보이며 단기 가격 변동을 벤치마크 가까이에 둔다. 벤치마크는 국채 65%, IG 30%, HY 5%의 고정 비중으로 작성자가 정했으며 시장지수가 아니다.</p>
<div class="cols"><div style="flex:1.2"><div class="cap">비중 <span>시장가치 기준, %</span></div>{table(['', '포트폴리오', '벤치마크', '차이, %p', '듀레이션 기여<br>차이, 년'], [[BT.label[k].split(' ')[0] + ' ' + ' '.join(BT.label[k].split(' ')[1:3 if k[0] != 'U' else 2]), f"{W[k]}", f"{WB[k]}", s0(W[k] - WB[k]), s2((W[k] - WB[k]) * BT.mod_dur[k] / 100)] for k in BT.index] + [['합계', '100', '100', '0', s2(PS.loc['mod_dur', X_])]], bold=(10,))}</div>
<div><div class="cap">위험 한도 <span>작성자가 정한 값</span></div>{table(['항목', '현재', '한도'], [['액티브 듀레이션, 년', n2(abs(LIM['액티브 듀레이션'][0])), n2(LIM['액티브 듀레이션'][1])], ['키레이트별 액티브 DV01, USD/bp', n0(LIM['액티브 키레이트 DV01 최대'][0]), n0(LIM['액티브 키레이트 DV01 최대'][1])], ['IG 비중 차이, %p', n1(abs(LIM['IG 초과 비중'][0])), n1(LIM['IG 초과 비중'][1])], ['HY 비중, %', n1(LIM['HY 비중'][0]), n1(LIM['HY 비중'][1])], ['시나리오 상대손실, %p', n2(LIM['시나리오 상대손실 최대'][0]), n2(LIM['시나리오 상대손실 최대'][1])]])}
<div class="src">첫 초안은 액티브 듀레이션이 -0.51년으로 한도를 넘었다. 10년물을 9%에서 10%로 늘려 한도 안으로 맞췄고, 이후 초과 비중을 3년물에서 완충력이 더 큰 2년물로 옮겼다</div><p style="margin-top:2mm">DV01은 {n0(PS.loc['dv01_usd', P_])}&nbsp;USD/bp로 벤치마크보다 {n0(-PS.loc['dv01_usd', X_])}&nbsp;USD/bp 작다. 줄어든 위험은 10년과 20~30년 구간에 모여 있다.</p></div></div>
<div class="cap">키레이트 DV01 <span>천 USD/bp, 숫자는 벤치마크와의 차이</span></div>{fig_krd('key_rate_dv01')}
<div class="cap">시나리오 손익 <span>NAV 대비 %, 즉시 충격, 재평가</span></div>{table(['', '2년 / 10년 / 30년<br>IG / HY, bp', '금리', '스프레드', '교차', '포트폴리오', '벤치마크', '차이, %p'], [[n, ' / '.join(f"{C['scenarios'][n]['curve'][x]:+d}" if C['scenarios'][n]['curve'][x] else '0' for x in ('2', '10', '30')) + (f"<br>{C['scenarios'][n]['IG']:+d} / {C['scenarios'][n]['HY']:+d}" if C['scenarios'][n]['IG'] else ''), s2(SC.p_rate[n]), s2(SC.p_spread[n]), s2(SC.p_cross[n]), s2(SC.p_joint[n]), s2(SC.b_joint[n]), s2(SC.rel_joint[n])] for n in names], bold=(7, 8), widths=[20, 22, 9, 10, 8, 11, 10, 10])}
<div class="src">충격은 작성자 가정. 2008년 6월 이후 63영업일 최대 변화는 2년물 {s0(H['rate_3m_max_up']['DGS2'])}/{s0(H['rate_3m_max_down']['DGS2'])}bp, 10년물 {s0(H['rate_3m_max_up']['DGS10'])}/{s0(H['rate_3m_max_down']['DGS10'])}bp, Baa 스프레드 {s0(H['baa_3m_max'])}bp. 부도와 등급 변경은 반영하지 않음</div>
<p>침체에서는 금리 하락 이익 {s2(rec.p_rate)}%가 스프레드 손실 {s2(rec.p_spread)}%보다 크다. 이 결과는 국채 금리가 함께 내린다는 가정에 의존한다. 물가가 다시 오르면 두 위험이 같은 방향으로 겹쳐 {n2(-inf.p_joint)}%를 잃는다. 스프레드만 벌어지면 상쇄 없이 {n2(-SC.p_joint['스프레드 확대만'])}% 손실이다.</p>"""

    leg = [["이자소득", "coupon_income"], ["만기수렴", "pull_to_par"], ["조달비용, 담보이자", "funding"], ["롤다운", "rolldown"], ["거래비용", "trading_cost"], ["순손익", "net"]]
    g = RVG.copy()
    g.columns = [int(float(x)) for x in g.columns]
    p5 = f"""<h2>캐리, 롤다운, 상대가치</h2><p>총수익은 이자소득, YTM이 그대로일 때의 만기수렴, 만기가 짧아지며 곡선의 다른 지점으로 평가되는 롤다운의 합이다. 여기서 SOFR를 뺀 값이 초과수익이다. 포트폴리오는 차입하지 않으므로 SOFR 차감은 현금 운용과의 비교이며 실제 조달비용이 아니다.</p>
<div class="cap">3개월 캐리와 롤다운 <span>액면 100달러, 2027.03.23까지, SOFR {n2(S['sofr'])}%</span></div>{table(['', '이자소득', '만기수렴', '롤다운', '총수익', 'SOFR<br>차감', '초과수익', '손익분기<br>금리 상승, bp', '3개월<br>표준편차, bp'], [[BT.label[k].split(' ')[0] + ' ' + ' '.join(BT.label[k].split(' ')[1:3 if k[0] != 'U' else 2]), s2(CR.coupon_income[k]), s2(CR.pull_to_par[k]), s2(CR.rolldown[k]), s2(CR.total[k] - CR.funding[k]), s2(CR.funding[k]), s2(CR.total[k]), n1(CR.breakeven_bp[k]), n0(H['rate_3m_std_3y'][f'DGS{k[3:]}']) if k in CUSH else '-'] for k in CR.index])}
<div class="src">곡선이 만기별로 그대로라는 기준 계산. 손익분기는 초과수익을 종료일 DV01로 나눈 근삿값이며, 전체 재평가로 구해도 차이는 {max(abs(CR.breakeven_exact_bp - CR.breakeven_bp)):.1f}bp 이내. 회사채는 전체 수익률 상승폭 기준이고, 같은 만기 국채 대비 스프레드 손익분기는 IG 5년 {n1(S['spread_breakeven_bp']['IG5'])}bp, IG 10년 {n1(S['spread_breakeven_bp']['IG10'])}bp, HY 5년 {n1(S['spread_breakeven_bp']['HY5'])}bp</div>
<h2 class="next">2s10s 스티프너는 캐리가 플러스여도 채택하지 않는다</h2><p>2년물을 사고 10년물을 파는 가상 전략을 DV01 10,000 USD/bp로 맞췄다. 2년물 {n1(RV['face_long'] / 1e6)}백만 달러와 10년물 {n1(RV['face_short'] / 1e6)}백만 달러가 필요하다. 액면을 같게 하면 순 DV01이 {n0(RV['equal_notional_dv01'])} USD/bp가 되어 금리 상승에 거는 거래로 바뀐다. 여기서는 실제 차입과 공매도를 가정해 다리마다 조달금리를 적용했다.</p>
<div class="cols"><div><div class="cap">3개월 손익 분해 <span>천 달러, 곡선 불변</span></div>{table(['', '매수 2년', '매도 10년', '합계'], [[n] + [s1(RVC.loc[k, c] / 1e3) for c in ('매수 2년', '매도 10년', '합계')] for n, k in leg], bold=(5,))}</div>
<div><div class="cap">3개월 뒤 순손익 <span>천 달러</span></div>{table(['평행 이동'] + [f'2s10s<br>{x:+d}bp' if x else '2s10s<br>불변' for x in (-50, -25, 0, 25, 50)], [[f'{y:+d}bp' if y else '없음'] + [s0(g.loc[y, x] / 1e3) for x in (-50, -25, 0, 25, 50)] for y in (-100, -50, 0, 50, 100)])}</div></div>
<div class="src">매수 조달 SOFR+5bp, 매도 담보이자 SOFR-15bp, 다리별 왕복비용 0.5bp는 작성자 가정. 2s10s 변화는 두 만기에 절반씩 배분. 두 다리의 시장가치 합계는 {n1(RV['gross_exposure'] / 1e6)}백만 달러</div>
<div class="cap">채택 판단</div>{table(['채택 기준', '결과', '충족'], [[C['rv']['criteria']['1'], f"{n0(RV['net_3m'])}달러", '예'], [C['rv']['criteria']['2'], f"{n1(RV['breakeven_exact_bp'])}bp / {n1(RV['std_3m_3y'])}bp = {n2(RV['be_ratio'])}배", '아니오'], [C['rv']['criteria']['3'], f"{n0(-RV['p01_flattening'])}bp 축소 때 {n2(RV['loss_p01_pct_aum'])}%", '아니오']], cls='t', widths=[58, 30, 12])}
<div class="src">판정은 전체 재평가 값. 하위 1% 손실은 {n0(-RV['loss_p01'])}달러이고 DV01로 어림한 손실은 {n0(-RV['loss_p01_dv01'])}달러, 손익분기의 DV01 근사는 {n1(RV['breakeven_flattening_bp'])}bp. 손실 차이는 주로 10년물의 볼록성</div><p>2s10s가 {n1(RV['breakeven_exact_bp'])}bp만 더 줄어도 3개월 이익이 없어진다. 3개월 국채 금리가 25bp 넘게 오른 과거 구간에서 축소폭이 이보다 작았던 비율은 {n0(RV['hiking_win_rate'])}%에 그쳤다. 관측치가 겹쳐 있어 확률로 읽지는 않는다. 인상 종료가 확인되고 손익분기가 표준편차의 0.5배를 넘으면 다시 검토한다. DV01 중립은 작은 평행 이동에만 중립이며 기울기, 볼록성, 레포 금리 위험은 남는다. 헤어컷, 증거금, 스페셜 금리, 선물 인도 옵션은 반영하지 않아 투입자본 대비 수익률은 계산하지 않았다.</p>"""

    st = list(dict.fromkeys(i for i, _ in BR.index))
    at, bs = E["attribution"], E["bootstrap"]
    q = lambda s, k: float(PF.loc[s, k])
    p6 = f"""<h2>기존 ETF 국면별 배분 전략 재검증</h2><p>10년물 금리와 Baa 스프레드의 3개월 변화로 SHY, IEF, TLT, LQD, HYG 비중을 바꾸는 기존 연구를 다시 계산했다. 원래 결과는 같은 방식으로 재현됐고, 계산 기준을 바로잡으면 동일가중보다 더 뒤처진다. 미채택 판단을 유지한다.</p>
<div class="cap">수정 전후의 차이 <span>2008.05~2026.07, 위에서부터 누적 적용</span></div>{table(['', '국면 전략<br>연 수익률', 'Sharpe', '최대낙폭', '동일가중<br>연 수익률', 'Sharpe', '최대낙폭'], [[s] + [x for n in ('국면 전략', '동일가중') for x in (pc(BR.loc[(s, n), 'cagr'], 2), n2(BR.loc[(s, n), 'sharpe']), pc(BR.loc[(s, n), 'mdd']))] for s in st], bold=(4,), widths=[40, 11, 9, 10, 11, 9, 10])}
<div class="src">1행의 낙폭은 월말 기준. 금리와 Baa 스프레드의 월말 값은 다음 영업일 장 마감 뒤 공개된다고 보고 2거래일 뒤 종가에 체결. 비용은 매수와 매도 금액에 각각 10bp</div>
{fig_etf('etf_nav')}
<div class="cols"><div style="flex:1.25"><div class="cap">동일 조건 비교 <span>비용과 체결 지연 반영</span></div>{table(['', '연 수익률', '변동성', 'Sharpe', '비용 전<br>Sharpe', '최대낙폭', '연 매매<br>금액'], [[s, pc(q(s, 'cagr')), pc(q(s, 'vol')), n2(q(s, 'sharpe')), n2(q(s, 'gross_sharpe')), pc(q(s, 'mdd_daily')), pc(q(s, 'turnover_two_way'), 0)] for s in ('국면 전략', '전환 기준 적용', '평균 비중 고정', '동일가중', '60/40')])}<div class="src">Sharpe는 3개월 국채 수익률 차감. 평균 비중 고정은 사후 평균을 쓴 진단용. 매매금액은 매수와 매도 합계</div></div>
<div><h3 class="side">듀레이션 조정이 손실 원인이라는 해석은 고친다</h3><p>기존 보고서의 금리 기여 {n2(at['strategy_rate'])}%는 전략이 가진 금리 위험 전체의 결과다. 동일가중도 {n2(at['ew_rate'])}%였으므로 조정이 더한 효과는 {s2(at['active_vs_ew'])}%p로 0에 가깝다. 부진은 연 {pc(q('국면 전략', 'avg_cost'), 2)}의 비용과 신호 지연에서 주로 나왔다.</p></div></div>
<h3>전환 기준을 넣은 개선안도 기준에 미달했다</h3><p>12월 20일 보고서에 적었던 금리 20bp, 스프레드 10bp 기준을 바꾸지 않고 한 번만 평가했다. 전환 빈도는 월 {pc(E['switch_rate'], 0)}에서 {pc(E['switch_rate_thr'], 0)}로 줄었지만 목표 20%를 넘었고, 비용 전 Sharpe {n2(q('전환 기준 적용', 'gross_sharpe'))}도 동일가중 {n2(q('동일가중', 'gross_sharpe'))}에 못 미쳤다. 국면 전략과 동일가중의 Sharpe 차이는 {s2(bs['국면 전략 - 동일가중']['diff'])}이고 95% 구간은 {s2(bs['국면 전략 - 동일가중']['lo'])} ~ {s2(bs['국면 전략 - 동일가중']['hi'])}로 0을 포함한다.</p>
<h2 class="next">한계</h2>{table(['항목', '내용'], [['가격과 곡선', 'par yield는 오후 3시 30분경의 참고 매수호가로, FedInvest 가격은 별도 평가 절차로 만들어져 시점과 호가 기준이 다를 수 있음. 초장기 제로금리는 보간 방법에 따라 달라짐'], ['크레딧', '상수 스프레드를 더한 가상 채권. OAS, 부도확률, 유동성, 콜옵션을 측정하지 않음. LQD와 HYG에 같은 Baa 스프레드를 쓴 점도 남은 한계'], ['캐리', '곡선 불변은 기준점이며 기대수익이 아님. 레포 조건은 가정'], ['ETF 검증', '2026년 7월까지는 규칙을 만들 때 이미 본 자료. 비중은 성과와 같은 커밋(8월 31일)에서 처음 확인되므로 사전 고정을 이력으로 증명하지 못함. 금리 기여는 현재 듀레이션을 쓴 근사'], ['범위', '원화 투자자의 환헤지 비용, 세금, 시장충격은 다루지 않음']], cls='t', widths=[13, 87])}
<div class="src">출처: 미국 재무부(par yield, FedInvest, HQM), 연준(H.15, GSW, 12월 9일 FOMC), 뉴욕 연은 SOFR, BLS, BEA, FRED, Yahoo Finance(ETF 수정종가, 12월 24일 수집). 백테스트 종료 뒤 수익률은 국면 전략과 동일가중 순으로 비중 공개 전인 8월 {pc(AB['국면 전략']['before_commit'])}와 {pc(AB['동일가중']['before_commit'])}, 공개 후인 8월 31일 종가부터 12월 22일까지 {pc(AB['국면 전략']['after_commit'])}와 {pc(AB['동일가중']['after_commit'])}. 체결과 비용 가정은 12월에 고쳤고 기간도 짧아 판단에 쓰지 않음. 코드와 결과: github.com/haa7717/global-fixed-income-strategy. 분석 설계 보조, 코드 작성과 문장 초안에 AI 도구를 사용함</div>"""
    return "".join(page(x, i, T, L, "dense" if i in (2, 6) else "roomy" if i > 2 else "") for i, x in enumerate((p1, p2, p3, p4, p5, p6), 1))


def view():
    dn, up, rec, inf = (SC.loc[k] for k in ("평행 -100bp", "평행 +100bp", "경기침체", "인플레이션 재상승"))
    body = f"""<h1 style="font-size:18pt">미국 금리와 크레딧 시장 전망</h1><div class="call">방향보다 완충력, 2년물 비중을 높이고 초장기물과 HY를 낮춘다</div>
{brief([("듀레이션", "소폭 축소", f"벤치마크 대비 {s2(PS.loc['mod_dur', X_])}년"), ("커브", "중립", "2s10s 거래 없음"), ("IG", "5년 이하 선호", "10년 IG 축소"), ("HY", "비중 축소", "5%에서 2%")]).replace('class="brief"', 'class="brief v"')}
<div class="cols"><div style="flex:1.28"><h3>연준은 올렸고, 2년물은 전망 경로보다 높다</h3><p>12월 9일 정책금리는 4.00~4.25%로 올랐고 위원 전망 중간값은 2027년 말 4.6%다. 2년물 {n2(MK.loc[a, '2Y'])}%는 이 중간값을 직선으로 이은 2년 평균 {n2(S['sep_path_avg_2y'])}%보다 {n0((MK.loc[a, '2Y'] - S['sep_path_avg_2y']) * 100)}bp 높다. 기간 프리미엄 등이 섞여 있어 추가 인상 기대로 단정하지 않는다.</p>
<h3>그래도 장기물을 살 근거는 약하다</h3><p>근원 PCE는 전년 대비 {n1(M['core_pce_yoy'])}%, 3개월 연율 {n1(M['core_pce_3m_ann'])}%다. 고용은 3개월 평균 {M['payroll_3m_avg'] / 10:.1f}만 명 증가로 약해졌지만 실업률은 {n1(M['unrate'])}%다. 물가와 고용의 신호가 엇갈려 금리 방향을 한쪽으로 두지 않는다.</p>
<h3>완충력은 단기물, 약점은 금리 급락</h3><p>SOFR 초과수익이 0이 되는 3개월 금리 상승폭은 2년물 {n1(CR.breakeven_bp['UST2'])}bp, 10년물 {n1(CR.breakeven_bp['UST10'])}bp, 30년물 {n1(CR.breakeven_bp['UST30'])}bp다. 대신 금리가 전 구간에서 100bp 내리면 벤치마크보다 {n2(-dn.rel_joint)}%p 뒤진다. 곡선이 그대로일 때 3개월 총수익은 {n2(S['port_carry'][P_]['gross'])}%, SOFR 차감 후 {n2(S['port_carry'][P_]['total'])}%로 벤치마크({n2(S['port_carry'][B_]['gross'])}%, {n2(S['port_carry'][B_]['total'])}%)보다 작다.</p></div>
<div>{table(['12월 22일', '수준', '1개월', '3개월'], rate_rows()[:7], cls='rule')}<div class="src">금리 %, 변화와 기울기 bp. 자료: 연준 H.15</div></div></div>
<div class="cap">시나리오별 손익 <span>NAV 대비 %, 1억 달러 가상 포트폴리오</span></div>{fig_scen('scenario_pnl', h=1.3)}
<div class="cap">운용 아이디어</div>{table(['위치', '실행', '근거', '줄이거나 되돌릴 조건'], [['2년 국채 +4%p', '2년 +4%p, 3년과 5년 각 +1%p', f"금리 1bp당 보상이 가장 큼. 3개월 완충력 2년 {n1(CR.breakeven_bp['UST2'])}bp, 3년 {n1(CR.breakeven_bp['UST3'])}bp", f"2년물이 {n2(S['sep_path_avg_2y'])}% 아래로 내려 전망 경로 단순 평균보다 낮아질 때"], ['20~30년 국채 -3%p', '20년, 30년 축소', f"30년 완충력 {n1(CR.breakeven_bp['UST30'])}bp. Bear Steepener에서 상대 {s2(SC.rel_joint['Bear Steepener'])}%p", '근원 PCE 3개월 연율이 2.5% 아래로 내리고 고용이 감소로 돌아설 때'], ['IG 10년에서 5년으로', 'IG 5년 +3%p, 10년 -5%p', f"스프레드 손익분기 5년 {n1(S['spread_breakeven_bp']['IG5'])}bp, 10년 {n1(S['spread_breakeven_bp']['IG10'])}bp", 'IG 10년 스프레드가 가정보다 50bp 이상 벌어질 때'], ['HY -3%p', 'HY 5년 2% 보유', f"가정 스프레드 350bp 기준 손익분기 {n0(S['spread_breakeven_bp']['HY5'])}bp. 침체 시나리오에서 가격 {s1(SBP[SBP.scenario == '경기침체'].joint['HY5'])}%", 'HY 스프레드가 가정보다 150bp 이상 벌어져 보상이 커질 때'], ['2s10s 스티프너', '보류', f"비용 후 초과수익은 플러스지만 손익분기 평탄화 {n1(RV['breakeven_exact_bp'])}bp로 얇음", '인상 종료 확인, 손익분기가 3개월 표준편차의 0.5배 이상']], cls='t', widths=[17, 18, 36, 29])}
<h3>주요 위험</h3><p>금리 하락 위험은 듀레이션 축소의 직접 비용이다. 물가가 다시 오르면 금리와 스프레드 손실이 겹쳐 {n2(-inf.p_joint)}%를 잃지만 벤치마크보다는 {n2(inf.rel_joint)}%p 덜 잃는다. 침체 시나리오의 이익 {n2(rec.p_joint)}%는 국채 금리가 함께 내린다는 가정이 있어야 성립한다.</p>
<div class="src">금리와 가격은 2026년 12월 22일, 거시지표는 11월분으로 12월 24일까지 공개된 값. 국채 가격은 FedInvest 평가 참고가격으로 체결가가 아님. 손익분기는 DV01 근삿값, 스티프너는 전체 재평가. IG 80~100bp와 HY 350bp는 작성자 가정이며 지수 값이 아님. 벤치마크는 작성자가 정한 국채 65%, IG 30%, HY 5% 고정 비중. 자료: 미국 재무부, 연준, 뉴욕 연은, BLS, BEA, FRED, 자체 계산. 문장 초안과 코드 작성에 AI 도구를 사용함</div>"""
    return page(body, 1, 1, "시장 전망, 미국 금리와 크레딧")


def render(html, name, title):
    from playwright.sync_api import sync_playwright
    doc = f'<!doctype html><html lang="ko"><head><meta charset="utf-8"><title>{title}</title><style>{CSS}</style></head><body>{html}</body></html>'
    assert "·" not in doc and "nan" not in doc.lower().replace("finance", "")
    with sync_playwright() as p:
        g = p.chromium.launch(executable_path="/usr/bin/google-chrome") if Path("/usr/bin/google-chrome").exists() else p.chromium.launch()
        w = g.new_page()
        w.set_content(doc, wait_until="load")
        for k, v in enumerate(w.evaluate("""()=>[...document.querySelectorAll('.page')].map(p=>{const f=p.querySelector('.foot').getBoundingClientRect().top;
            const m=Math.max(...[...p.children].filter(e=>!e.classList.contains('foot')).map(e=>e.getBoundingClientRect().bottom));return Math.round((f-m)/96*25.4*10)/10})""")):
            print(f"{name} {k + 1}쪽 하단 여유 {v}mm")
        w.pdf(path=str(OUT / name), prefer_css_page_size=True, print_background=True)
        g.close()


if __name__ == "__main__":
    render(note(), "Fixed_Income_Research_Note.pdf", "미국 채권 운용전략과 포트폴리오 위험")
    render(view(), "Rates_Credit_Market_View.pdf", "미국 금리와 크레딧 시장 전망")

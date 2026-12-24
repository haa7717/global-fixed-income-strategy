"""전체 분석을 실행해 results/에 저장한다. data/raw가 없으면 ETF 검증과 Baa 비교를 건너뛴다."""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.optimize import brentq

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from fi import data as dt, etf, portfolio as pf, ql_pricing as qp  # noqa: E402
from fi.bonds import carry_roll, curve_dv01  # noqa: E402
from fi.curve import ParCurve, shock_vector  # noqa: E402

C, RES, S = dt.CFG, dt.RES, {}
RES.mkdir(exist_ok=True)
save = lambda df, n: df.to_csv(RES / f"{n}.csv", encoding="utf-8-sig")
RATE_LABELS = {"DGS3MO": "3M", "DGS2": "2Y", "DGS5": "5Y", "DGS10": "10Y", "DGS30": "30Y"}

# 1. 시장
par = dt.par_history()
d0, d1, d3 = "2026-12-22", "2026-11-20", "2026-09-22"
mk = pd.DataFrame({k: par.loc[k, list(RATE_LABELS)] for k in (d0, d1, d3)}).T.rename(columns=RATE_LABELS)
mk["2s10s"], mk["5s30s"] = (mk["10Y"] - mk["2Y"]) * 100, (mk["30Y"] - mk["5Y"]) * 100
save(mk.round(4), "market_rates")
m = pd.read_csv(dt.PUB / "macro_monthly.csv", index_col=0)
yoy = lambda c: (m[c]["2026-11-01"] / m[c]["2025-11-01"] - 1) * 100
S["macro"] = {"cpi_yoy": yoy("CPIAUCSL"), "core_cpi_yoy": yoy("CPILFESL"), "pce_yoy": yoy("PCEPI"), "core_pce_yoy": yoy("PCEPILFE"),
              "core_pce_3m_ann": ((m["PCEPILFE"]["2026-11-01"] / m["PCEPILFE"]["2026-08-01"]) ** 4 - 1) * 100,
              "unrate": float(m["UNRATE"]["2026-11-01"]), "payroll_1m": float(m["PAYEMS"]["2026-11-01"] - m["PAYEMS"]["2026-10-01"]),
              "payroll_3m_avg": float(m["PAYEMS"]["2026-11-01"] - m["PAYEMS"]["2026-08-01"]) / 3}

# 2. 곡선과 검증
ten = C["key_tenors"]
cv = ParCurve(dt.SETTLE, ten, dt.par_on(d0))
qc = qp.build_curve(dt.SETTLE, ten, dt.par_on(d0))
nodes = pd.DataFrame({"t": cv.node_t, "df": cv.node_df, "df_quantlib": [qc.discount(float(t)) for t in cv.node_t]})
save(nodes, "curve_nodes")
g = pd.read_csv(dt.PUB / "gsw_yield_curve_recent.csv", index_col=0)
c18 = ParCurve(dt.D("2026-12-21"), ten, dt.par_on("2026-12-18"))
gs = pd.DataFrame([{"tenor": n, "bootstrap_zero_cc": float(c18.zero_cc(n)) * 100, "gsw_zero_cc": g.loc["2026-12-18", f"SVENY{n:02d}"], "par_cmt": float(np.interp(n, ten, dt.par_on("2026-12-18")))} for n in (1, 2, 3, 5, 7, 10, 20, 30)])
gs["diff_bp"] = (gs.bootstrap_zero_cc - gs.gsw_zero_cc) * 100
save(gs.set_index("tenor"), "curve_vs_gsw")
rows = []
for _, r in dt.treasury_prices().iterrows():
    b = dt.treasury(r)
    T = (b.maturity - dt.SETTLE).days / 365
    if T < .55 or isinstance(r["call_date"], str):
        continue
    dty = b.extra["clean"] + b.accrued(dt.SETTLE)
    a, q = b.risk(dty, dt.SETTLE), qp.analytics(b, dt.SETTLE, b.extra["clean"])
    md = b.dirty(cv)
    rows.append({"cusip": b.id, "coupon": b.coupon, "maturity": b.maturity, "years": T, "clean_market": b.extra["clean"], "clean_model": md - b.accrued(dt.SETTLE),
                 "ytm": a["ytm"] * 100, "resid_bp": (a["ytm"] - b.ytm(md, dt.SETTLE)) * 1e4, "d_price_ql": md - qp.price(b, dt.SETTLE, qc)[0], "d_ytm_bp_ql": (a["ytm"] - q["ytm"]) * 1e4,
                 "d_dur_ql": a["mod_dur"] - q["mod_dur"], "d_cx_ql": a["convexity"] - q["convexity"], "d_accrued_ql": b.accrued(dt.SETTLE) - q["accrued"]})
fit = pd.DataFrame(rows).set_index("cusip")
save(fit, "treasury_fit")
fit["bucket"] = pd.cut(fit.years, [0, 2, 5, 10, 20, 31], labels=["2년 이하", "2~5년", "5~10년", "10~20년", "20년 초과"])
bk = fit.groupby("bucket", observed=True).resid_bp.agg(["count", "median", lambda x: x.abs().median(), lambda x: x.abs().quantile(.9)])
bk.columns = ["count", "median", "abs_median", "abs_p90"]
save(bk, "treasury_fit_bucket")
S["validation"] = {"n_treasuries": len(fit), **{k: float(fit[k].abs().max()) for k in fit if k.startswith("d_")}, "df_max": float((nodes.df - nodes.df_quantlib).abs().max())}

# 3. 종목
U = pf.build_universe(cv)
bt, kr = pf.bond_table(U, cv)
bt["clean_quantlib"] = [qp.price(b, dt.SETTLE, qc)[1] for b in U.values()]
bt["dur_quantlib"] = [qp.analytics(b, dt.SETTLE, bt.clean[k])["mod_dur"] for k, b in U.items()]
bt["cx_quantlib"] = [qp.analytics(b, dt.SETTLE, bt.clean[k])["convexity"] for k, b in U.items()]
bt["resid_bp"] = [fit.resid_bp.get(b.extra.get("cusip"), np.nan) for b in U.values()]
bt["cusip"] = [b.extra.get("cusip", "") for b in U.values()]
save(bt, "bonds")
save(kr, "key_rate_dv01_per100")
# 듀레이션, 볼록성 근사와 재평가: 종목 YTM을 평행 이동
rows = []
for k in ("UST2", "UST10", "UST30"):
    b, r = U[k], bt.loc[k]
    for s in (-200, -100, -50, 50, 100, 200):
        ex = b.dirty_from_ytm(r.ytm / 100 + s / 1e4, dt.SETTLE) / r.dirty - 1
        qb, dc = qp.make_bond(b, dt.SETTLE)
        qx = (qb.cleanPrice(r.ytm / 100 + s / 1e4, dc, qp.ql.Compounded, qp.ql.Semiannual, qp.qd(dt.SETTLE)) + r.accrued) / r.dirty - 1
        rows.append({"id": k, "shift_bp": s, "exact": ex * 100, "duration": -r.mod_dur * s / 100, "dur_cx": -r.mod_dur * s / 100 + .5 * r.convexity * (s / 1e4) ** 2 * 100, "exact_quantlib": qx * 100})
ap = pd.DataFrame(rows)
save(ap.set_index(["id", "shift_bp"]), "approximation")

# 4. 포트폴리오
A, wp, wb = C["aum"], pd.Series(C["portfolio"], dtype=float), pd.Series(C["benchmark"], dtype=float)
assert wp.sum() == wb.sum() == 100
agg = lambda w, x: pf.aggregate(w, bt, x)
port = {}
for n, w in (("포트폴리오", wp), ("벤치마크", wb)):
    port[n] = {"ytm": (w * bt.ytm).sum() / 100, "mod_dur": (w * bt.mod_dur).sum() / 100, "convexity": (w * bt.convexity).sum() / 100,
               "dv01_usd": agg(w, bt.dv01_curve) / 100 * A, "spread_dv01_ig": agg(w, bt.spread_dv01.where(bt.sector == "IG", 0)) / 100 * A,
               "spread_dv01_hy": agg(w, bt.spread_dv01.where(bt.sector == "HY", 0)) / 100 * A, "ust": w[[k for k in w.index if k.startswith("UST")]].sum(),
               "ig": w["IG5"] + w["IG10"], "hy": w["HY5"], "spread_carry_bp": (w * [b.z * 1e4 if b.sector != "UST" else 0 for b in U.values()]).sum() / 100}
P = pd.DataFrame(port)
P["차이"] = P["포트폴리오"] - P["벤치마크"]
save(P, "portfolio_summary")
K = pd.DataFrame({n: [agg(w, kr[t]) / 100 * A for t in ten] for n, w in (("포트폴리오", wp), ("벤치마크", wb))}, index=ten)
K["차이"] = K["포트폴리오"] - K["벤치마크"]
save(K, "portfolio_krdv01")
rows, det = [], []
for n, sp in C["scenarios"].items():
    R = pf.reprice(U, cv, sp)
    det.append(R.assign(scenario=n))
    row = {"scenario": n}
    for tag, w in (("p", wp), ("b", wb)):
        row |= {f"{tag}_{c}": agg(w, R[c]) for c in R}
    rows.append(row)
sc = pd.DataFrame(rows).set_index("scenario")
sc["rel_joint"], sc["rel_rate"], sc["rel_spread"] = sc.p_joint - sc.b_joint, sc.p_rate - sc.b_rate, sc.p_spread - sc.b_spread
save(sc, "scenario_pnl_pct")
save(pd.concat(det), "scenario_bond_pnl_per100")
# QuantLib으로 시나리오 곡선을 다시 만들어 전액 재평가와 키레이트 DV01을 대조
p0 = np.array(dt.par_on(d0))
dv = []
for sp in C["scenarios"].values():
    sv = shock_vector(np.array(ten), sp["curve"])
    qs, sh_ = qp.build_curve(dt.SETTLE, ten, list(p0 + sv / 100)), cv.shifted(sv)
    dv += [abs(qp.price(b, dt.SETTLE, qs, z)[0] - b.dirty(sh_, z)) for b in U.values() for z in [b.z + {"UST": 0, "IG": sp["IG"], "HY": sp["HY"]}[b.sector] / 1e4]]
dk = []
for i, t in enumerate(ten):
    e = np.eye(len(ten))[i] / 100
    qu, qd = qp.build_curve(dt.SETTLE, ten, list(p0 + e)), qp.build_curve(dt.SETTLE, ten, list(p0 - e))
    dk += [abs((qp.price(b, dt.SETTLE, qd)[0] - qp.price(b, dt.SETTLE, qu)[0]) / 2 - kr.loc[k, t]) for k, b in U.items()]
S["validation"] |= {"scenario_price_ql": float(max(dv)), "krdv01_ql": float(max(dk))}
L = C["limits"]
S["limits"] = {"액티브 듀레이션": [P.loc["mod_dur", "차이"], L["active_duration"]], "액티브 키레이트 DV01 최대": [float(K["차이"].abs().max()), L["active_krdv01_usd_per_100m"]],
               "IG 초과 비중": [P.loc["ig", "차이"], L["ig_weight_active"]], "HY 비중": [P.loc["hy", "포트폴리오"], L["hy_weight"]],
               "시나리오 상대손실 최대": [float(-sc.rel_joint.min()), L["scenario_relative_loss_pct"]]}

# 5. 캐리와 롤다운
sofr = C["funding"]["sofr_pct"]
S["sofr"] = sofr
rows = []
for k, b in U.items():
    r = carry_roll(b, cv, dt.HORIZON, sofr / 100)
    rows.append({"id": k, **r, "carry_pct": r["carry"] / r["dirty0"] * 100, "roll_pct": r["rolldown"] / r["dirty0"] * 100, "total_pct": r["total"] / r["dirty0"] * 100, "gross_pct": (r["total"] - r["funding"]) / r["dirty0"] * 100,
                 "breakeven_exact_bp": brentq(lambda x: b.dirty(cv.shifted(np.full(len(ten), x)), at=dt.HORIZON) - r["dirty1"] + r["total"], 0, 80),
                 "fwd_spread_dv01": (b.dirty(cv, b.z - 1e-4, at=dt.HORIZON) - b.dirty(cv, b.z + 1e-4, at=dt.HORIZON)) / 2,
                 "per_dur_bp": r["total"] / r["dirty0"] * 1e4 / bt.mod_dur[k]})
cr = pd.DataFrame(rows).set_index("id")
save(cr, "carry_rolldown")
S["port_carry"] = {n: {c: float((w * cr[c + "_pct"]).sum() / 100) for c in ("carry", "roll", "total", "gross")} for n, w in (("포트폴리오", wp), ("벤치마크", wb))}
# 같은 만기 국채보다 더 번 금액을 종료일 스프레드 DV01로 나눈 근사와, 종료일 가격을 다시 구한 값
pairs = (("IG5", "UST5"), ("IG10", "UST10"), ("HY5", "UST5"))
xs = {k: float(cr.total_pct[k] - cr.total_pct[u]) / 100 * bt.dirty[k] for k, u in pairs}
S["spread_breakeven_bp"] = {k: x / float(cr.fwd_spread_dv01[k]) for k, x in xs.items()}
S["spread_breakeven_exact_bp"] = {k: float(brentq(lambda s: U[k].dirty(cv, U[k].z + s / 1e4, at=dt.HORIZON) - cr.dirty1[k] + x, 0, 200)) for k, x in xs.items()}
# HQM: 월평균 스팟(반기 복리)과 GSW 제로(연속복리를 반기로 변환) 월평균 비교
h = pd.read_csv(dt.PUB / "treasury_hqm_corporate_spot.csv", index_col=0)
S["hqm_spread_nov_bp"] = {n: float(h.loc["2026-11-01", f"HQMCB{n}YR"] - (200 * (np.exp(g.loc["2026-11-01":"2026-11-30", f"SVENY{n:02d}"] / 200) - 1)).mean()) * 100 for n in (5, 10)}
S["hqm_spread_sep_bp"] = {n: float(h.loc["2026-09-01", f"HQMCB{n}YR"] - (200 * (np.exp(g.loc["2026-09-01":"2026-09-30", f"SVENY{n:02d}"] / 200) - 1)).mean()) * 100 for n in (5, 10)}

sep = {2026: 4.1, 2027: 4.6, 2028: 4.1}  # 2026-12-09 SEP 연말 중간값
S["sep_path_avg_2y"] = (sep[2026] + 2 * sep[2027] + sep[2028]) / 4

# 6. 2s10s DV01 중립
rv, F = C["rv"], C["funding"]
lo, sh, D = U[rv["long"]], U[rv["short"]], rv["dv01_usd"]
qL, qS = D / curve_dv01(lo, cv) * 100, D / curve_dv01(sh, cv) * 100  # 액면 USD
cl, cs = carry_roll(lo, cv, dt.HORIZON, (sofr + F["long_spread_bp"] / 100) / 100), carry_roll(sh, cv, dt.HORIZON, (sofr + F["short_rebate_spread_bp"] / 100) / 100)
cost = D * (rv["roundtrip_cost_bp_yield"]["UST2"] + rv["roundtrip_cost_bp_yield"]["UST10"])
leg = pd.DataFrame({"매수 2년": {c: cl[c] * qL / 100 for c in ("coupon_income", "pull_to_par", "funding", "carry", "rolldown", "total")},
                    "매도 10년": {c: -cs[c] * qS / 100 for c in ("coupon_income", "pull_to_par", "funding", "carry", "rolldown", "total")}})
leg["합계"] = leg.sum(axis=1)
leg.loc["trading_cost"] = [-cost / 2, -cost / 2, -cost]
leg.loc["net"] = leg.loc["total"] + leg.loc["trading_cost"]
save(leg, "rv_carry")
fL, fS = cl["fwd_dv01"] * qL / 100, cs["fwd_dv01"] * qS / 100
net = leg.loc["net", "합계"]
be = net / ((fL + fS) / 2)


def rv_pnl(two, ten_, at=None):
    v = cv.shifted(shock_vector(ten, {"0.25": two, "2": two, "10": ten_, "30": ten_}))
    a = at or dt.SETTLE
    return (lo.dirty(v, at=a) - lo.dirty(cv, at=a)) * qL / 100 - (sh.dirty(v, at=a) - sh.dirty(cv, at=a)) * qS / 100


grid = pd.DataFrame({f"{x:+d}": {f"{y:+d}": rv_pnl(y - x / 2, y + x / 2, dt.HORIZON) + net for y in (-100, -50, 0, 50, 100)} for x in (-50, -25, -10, 0, 10, 25, 50)})
grid.index.name = "평행 이동 bp, 열은 2s10s 변화 bp"
save(grid, "rv_grid_3m")
inst = {"평행 +50bp": rv_pnl(50, 50), "평행 -50bp": rv_pnl(-50, -50), "확대 25bp": rv_pnl(-12.5, 12.5), "축소 25bp": rv_pnl(12.5, -12.5)}
be_x = -brentq(lambda x: rv_pnl(-x / 2, x / 2, dt.HORIZON) + net, -100, 0)  # 전체 재평가 손익분기
S["rv"] = {"breakeven_exact_bp": be_x, "gross_exposure": qL * lo.dirty(cv) / 100 + qS * sh.dirty(cv) / 100, "avg_fwd_dv01": (fL + fS) / 2, "face_long": qL, "face_short": qS, "mv_long": qL * lo.dirty(cv) / 100, "mv_short": qS * sh.dirty(cv) / 100, "net_3m": net, "breakeven_flattening_bp": be, "cost": cost, "instant": inst,
           "krdv01": {str(t): float(kr.loc[rv["long"], t] * qL / 100 - kr.loc[rv["short"], t] * qS / 100) for t in ten}, "equal_notional_dv01": float(curve_dv01(lo, cv) - curve_dv01(sh, cv)) * qS / 100}

hist = pd.read_csv(dt.PUB / "h15_rates_history.csv", index_col=0, parse_dates=True)
have_raw = (dt.RAW / "fred_daily.csv").exists() and (dt.RAW / "etf_adjclose.csv").exists()
if True:
    fr = hist
    y = fr[["DGS2", "DGS5", "DGS10", "DGS30"]].dropna()
    sl = (y.DGS10 - y.DGS2) * 100
    ch = sl.diff(63).dropna()
    full, l3 = ch["2008-06-01":], ch["2023-12-22":]
    hk = ch[(fr.DTB3.dropna().diff(63).reindex(ch.index) > .25)]
    q1 = float(full.quantile(.01))
    loss1 = rv_pnl(-q1 / 2, q1 / 2, dt.HORIZON) + net
    ratio = be_x / float(l3.std())
    S["rv"] |= {"slope_now": float(sl.iloc[-1]), "slope_pct_rank_2008": float((sl["2008":] < sl.iloc[-1]).mean() * 100), "std_3m_3y": float(l3.std()), "std_3m_all": float(full.std()), "be_ratio": ratio,
                "p01_flattening": q1, "loss_p01": loss1, "loss_p01_dv01": net + q1 * (fL + fS) / 2, "loss_p01_pct_aum": loss1 / A * 100, "hist_win_rate": float((full > -be_x).mean() * 100),
                "hiking_n": int(len(hk["2008-06-01":])), "hiking_win_rate": float((hk["2008-06-01":] > -be_x).mean() * 100), "hiking_mean": float(hk["2008-06-01":].mean()),
                "criteria": {"1": bool(net > 0), "2": bool(ratio >= .5), "3": bool(loss1 > -.0025 * A)}}
    chg = {k: (y[k].diff(63) * 100)["2008-06-01":].dropna() for k in y}
    S["history"] = {"rate_3m_max_up": {k: float(v.max()) for k, v in chg.items()}, "rate_3m_max_down": {k: float(v.min()) for k, v in chg.items()}, "rate_3m_std_3y": {k: float(v["2023-12-22":].std()) for k, v in chg.items()}}
if have_raw:
    fr = pd.read_csv(dt.RAW / "fred_daily.csv", index_col=0, parse_dates=True)
    baa = fr.BAA10Y.dropna() * 100
    bw = baa.diff(63)["2008-06-01":].dropna()
    S["history"] |= {"baa_now": float(baa.iloc[-1]), "baa_3m_chg": float(baa.iloc[-1] - baa[:"2026-09-22"].iloc[-1]), "baa_rank": float((baa["2008":] < baa.iloc[-1]).mean() * 100), "baa_3m_max": float(bw.max()),
                    "baa_3m_max_2020": float(bw["2020"].max()), "baa_3m_p99": float(bw.quantile(.99)), "corr_dy10_dbaa_3m": float(np.corrcoef(chg["DGS10"].reindex(bw.index).ffill(), bw)[0, 1])}

# 7. ETF 전략
if have_raw:
    E, end = C["etf"], C["etf"]["freeze_end"]
    px = pd.read_csv(dt.RAW / "etf_adjclose.csv", index_col=0, parse_dates=True)
    sg = etf.month_end_signals(fr["2008-01-01":end])
    w0, st = etf.regime_weights(sg)
    core = [0, 60, 0, 40, 0]
    WS = {"국면 전략": w0, "동일가중": etf.constant_weights(w0.index, etf.EQ), "60/40": etf.constant_weights(w0.index, core)}
    stored = {"국면 전략": [.730540, .030507, .065777, .489933, -.179519, 1.956141], "동일가중": [.816810, .033258, .064132, .542521, -.205525, .074072], "60/40": [.787177, .032327, .067020, .508541, -.222470, .033947]}
    rep = []
    P0 = {}
    for n, w in WS.items():
        P0[n] = etf.phase0_backtest(px[:end], w)
        for (k, v), s0 in zip(etf.phase0_stats(P0[n]).items(), stored[n]):
            rep.append({"strategy": n, "metric": k, "stored": s0, "reproduced": v, "diff": v - s0})
    save(pd.DataFrame(rep).set_index(["strategy", "metric"]), "etf_phase0_reproduction")
    br, navs, trd, csts = [], {}, {}, {}
    steps = [("기존 결과 재현", None), ("일별 NAV로 낙폭 측정", dict(lag=0, sides=1, charge_initial=False)), ("매수와 매도 금액에 각각 비용, 최초 매수 포함", dict(lag=0)),
             ("공개 이후인 2거래일 뒤 종가 체결", dict(lag=2)), ("Sharpe에서 3개월 국채 수익률 차감", dict(lag=2))]
    for i, (lab, kw) in enumerate(steps):
        for n, w in WS.items():
            if kw is None:
                q = etf.phase0_stats(P0[n])
                br.append({"step": lab, "strategy": n, "cagr": q["cagr"], "vol": q["vol"], "sharpe": q["sharpe0"], "mdd": q["mdd"]})
                continue
            nav, tr, cs_ = etf.run(px, w, end=end, cost_bp=E["cost_bp_per_side"], **kw)
            rf = etf.rf_index(fr.DTB3, nav.index)
            q = etf.stats(nav, tr, rf if i == 4 else None)
            br.append({"step": lab, "strategy": n, "cagr": q["cagr"], "vol": q["vol"], "sharpe": q["sharpe"], "mdd": q["mdd_daily"]})
            if i == 4:
                navs[n], trd[n], csts[n] = nav, tr, cs_
    bridge = pd.DataFrame(br).set_index(["step", "strategy"])
    save(bridge, "etf_bridge")
    # 제안했던 전환 기준을 한 번만 평가
    w1, st1 = etf.regime_weights(sg, 20, 10, hold=True)
    WS["전환 기준 적용"] = w1
    # 진단: 국면 전략의 평균 비중을 고정 (사후 평균이라 당시 실행 불가)
    WS["평균 비중 고정"] = etf.constant_weights(w0.index, (w0.mean() * 100).tolist())
    rows, full = [], {}
    for n, w in WS.items():
        nav, tr, cs_ = etf.run(px, w, end=end)
        g0, _, _ = etf.run(px, w, end=end, cost_bp=0)
        rf = etf.rf_index(fr.DTB3, nav.index)
        q = etf.stats(nav, tr, rf)
        full[n] = nav
        rows.append({"strategy": n, **q, "gross_sharpe": etf.stats(g0, None, rf)["sharpe"], "gross_cagr": etf.stats(g0)["cagr"], "avg_cost": cs_.sum() / ((nav.index[-1] - nav.index[0]).days / 365.25)})
    perf = pd.DataFrame(rows).set_index("strategy")
    save(perf, "etf_performance")
    sw = lambda s: float((s != s.shift()).iloc[1:-1].mean())
    M = pd.DataFrame({n: etf.monthly(v) for n, v in full.items()})
    M["무위험"] = etf.monthly(etf.rf_index(fr.DTB3, full["국면 전략"].index))
    save(M, "etf_monthly_returns")
    ex = M.sub(M["무위험"], axis=0)
    bs = {f"{a} - {b}": etf.boot_sharpe_diff(ex[a].values, ex[b].values) for a, b in (("국면 전략", "동일가중"), ("국면 전략", "평균 비중 고정"), ("전환 기준 적용", "동일가중"))}
    save(pd.DataFrame(bs).T, "etf_bootstrap")
    # 금리 기여: 전략 자체와 벤치마크 대비 조정 효과를 분리. 참조 듀레이션은 현재값이라 크기는 근사
    dy = fr[["DGS2", "DGS5", "DGS10", "DGS30"]].resample("ME").last().diff()[w0.index[1]:end]
    ap_ = w0.shift(1).dropna()
    rate = lambda w: -(sum(w[t] * etf.DUR[t] * dy[etf.REF[t]] for t in etf.T)) / 100
    eqw = WS["동일가중"].shift(1).dropna()
    avgw = WS["평균 비중 고정"].shift(1).dropna()
    att = {"strategy_rate": rate(ap_).mean() * 1200, "ew_rate": rate(eqw).mean() * 1200, "avg_mix_rate": rate(avgw).mean() * 1200,
           "avg_dur": float((ap_ * etf.DUR).sum(axis=1).mean()), "ew_dur": float((eqw * etf.DUR).sum(axis=1).mean())}
    att["active_vs_ew"] = att["strategy_rate"] - att["ew_rate"]
    att["static_dur_diff"], att["timing"] = att["avg_mix_rate"] - att["ew_rate"], att["strategy_rate"] - att["avg_mix_rate"]
    S["etf"] = {"months": len(M), "start": str(full["국면 전략"].index[0].date()), "end": end, "switch_rate": sw(st), "switch_rate_thr": sw(st1), "bootstrap": bs, "attribution": att}
    pv = lambda n, k: float(perf.loc[n, k])
    S["etf"]["improved_pass"] = {"전환 빈도": S["etf"]["switch_rate_thr"] <= .20, "비용 제외 Sharpe": pv("전환 기준 적용", "gross_sharpe") >= pv("동일가중", "gross_sharpe")}
    # 백테스트 종료(2026-07-31) 이후. 저장소에 비중과 성과가 처음 올라온 시각은 2026-08-31 12:22 KST이므로 8월과 그 이후를 나눈다
    sg2 = etf.month_end_signals(fr["2008-01-01":"2026-11-30"])
    post = {}
    for n, w in (("국면 전략", etf.regime_weights(sg2)[0]), ("동일가중", etf.constant_weights(sg2.index, etf.EQ)), ("60/40", etf.constant_weights(sg2.index, core))):
        nav, _, _ = etf.run(px, w)
        at_ = lambda d: float(nav[:d].iloc[-1])
        post[n] = {"before_commit": at_("2026-08-31") / at_("2026-07-31") - 1, "after_commit": at_("2026-12-22") / at_("2026-08-31") - 1}
    S["etf"]["after_backtest"] = post
    lat = {}
    for lg in (1, 2, 5):
        a_, b_ = (etf.run(px, WS[n], lag=lg, end=end)[0] for n in ("국면 전략", "동일가중"))
        lat[lg] = etf.stats(a_, None, etf.rf_index(fr.DTB3, a_.index))["sharpe"] - etf.stats(b_, None, etf.rf_index(fr.DTB3, b_.index))["sharpe"]
    S["etf"]["lag_sharpe_diff"] = lat
    yr = (1 + M.drop(columns="무위험")).groupby(M.index.year).prod() - 1
    save(yr, "etf_calendar_year")
    save(pd.DataFrame({n: v for n, v in full.items()}).resample("W-FRI").last(), "etf_nav_weekly")

if not have_raw and (RES / "summary.json").exists():
    # 원자료가 없으면 저장소에 있는 ETF 검증과 Baa 비교 결과를 그대로 둔다
    old = json.loads((RES / "summary.json").read_text(encoding="utf-8"))
    S["etf"] = old["etf"]
    S["history"] |= {k: v for k, v in old["history"].items() if "baa" in k}
    print("data/raw 없음: ETF 검증과 Baa 비교는 다시 계산하지 않고 저장된 결과를 사용", file=sys.stderr)

(RES / "summary.json").write_text(json.dumps(S, ensure_ascii=False, indent=1, default=float), encoding="utf-8")
print(json.dumps(S, ensure_ascii=False, indent=1, default=float))

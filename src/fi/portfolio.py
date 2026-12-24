"""보유 종목 구성, 포트폴리오 위험, 시나리오 재평가."""
import numpy as np
import pandas as pd

from . import data as dt
from .bonds import Bond, curve_dv01, key_rate_dv01, spread_dv01
from .curve import ParCurve, add_months, shock_vector


def build_universe(curve):
    px = dt.treasury_prices().set_index("cusip")
    out = {}
    for k, cusip in dt.CFG["treasuries"].items():
        b = dt.treasury({**px.loc[cusip].to_dict(), "cusip": cusip}, k)
        b.z = b.solve_z(curve, b.extra["clean"] + b.accrued(curve.settle))  # 곡선 대비 잔차를 고정해 FedInvest 평가가격에서 출발
        b.label = f"국채 {k[3:]}년 {b.coupon}% {b.maturity:%Y.%m}"
        out[k] = b
    for k, h in dt.CFG["hypothetical"].items():
        b = Bond(k, 5.0, add_months(curve.settle, 12 * h["years"]), "30/360", z=h["spread_bp"] / 1e4, sector=h["sector"], label=f"가상 {h['sector']} {h['years']}년")
        ds, cf = b.flows(curve.settle)
        t = np.array([(d - curve.settle).days / 365 for d in ds])
        v = curve.df(t) * np.exp(-b.z * t)
        b.coupon = round(200 * (1 - v[-1]) / v.sum() * 8) / 8  # 액면가 쿠폰을 1/8% 단위로 반올림
        out[k] = b
    return out


def bond_table(uni, curve):
    rows, kr = [], {}
    for k, b in uni.items():
        p, a = b.dirty(curve), b.accrued(curve.settle)
        r = b.risk(p, curve.settle)
        kr[k] = key_rate_dv01(b, curve)
        rows.append({"id": k, "label": b.label, "sector": b.sector, "coupon": b.coupon, "maturity": b.maturity, "clean": p - a, "accrued": a, "dirty": p,
                     "ytm": r["ytm"] * 100, "mod_dur": r["mod_dur"], "convexity": r["convexity"], "dv01_yield": r["dv01_100"],
                     "dv01_curve": curve_dv01(b, curve), "krdv01_sum": kr[k].sum(), "spread_dv01": spread_dv01(b, curve) if b.sector != "UST" else 0.0, "z_bp": b.z * 1e4})
    return pd.DataFrame(rows).set_index("id"), pd.DataFrame(kr, index=curve.tenors).T


def reprice(uni, curve, spec):
    """시나리오별 재평가 손익(액면 100). 금리만, 스프레드만, 동시."""
    sh = curve.shifted(shock_vector(curve.tenors, spec["curve"]))
    rows = {}
    for k, b in uni.items():
        p0 = b.dirty(curve)
        dz = {"UST": 0, "IG": spec["IG"], "HY": spec["HY"]}[b.sector] / 1e4
        r, s, j = b.dirty(sh) - p0, b.dirty(curve, b.z + dz) - p0, b.dirty(sh, b.z + dz) - p0
        rows[k] = {"rate": r, "spread": s, "joint": j, "cross": j - r - s}
    return pd.DataFrame(rows).T


def aggregate(w, bt, per100):
    """비중(%) x 액면 100당 값 / dirty 가격 = NAV 대비 %."""
    w = pd.Series(w, dtype=float)
    return (w * per100.reindex(w.index) / bt.loc[w.index, "dirty"]).sum()

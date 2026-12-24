"""현금흐름 할인으로 채권을 평가한다. 보고서의 가격, 위험, 시나리오, 캐리 수치를 계산하는 엔진이며 QuantLib을 쓰지 않는다."""
from dataclasses import dataclass, field
from datetime import date

import numpy as np
from scipy.optimize import brentq

from .curve import add_months


@dataclass
class Bond:
    id: str
    coupon: float  # 연 %, 반기 지급
    maturity: date
    basis: str = "ACT"  # 국채 Act/Act ICMA, 회사채 30/360
    eom: bool = False
    issue: date = None
    z: float = 0.0  # 연속복리 스프레드
    label: str = ""
    sector: str = "UST"
    extra: dict = field(default_factory=dict)

    def coupon_dates(self, settle):
        """직전 이자지급일과 결제일 이후 현금흐름일."""
        out, k = [], 0
        while True:
            d = add_months(self.maturity, -6 * k)
            if self.eom:
                d = date(d.year, d.month, [31, 29 if d.year % 4 == 0 and (d.year % 100 or d.year % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][d.month - 1])
            if d <= settle:
                return d, out[::-1]
            out.append(d)
            k += 1

    def flows(self, settle):
        _, ds = self.coupon_dates(settle)
        return ds, np.array([self.coupon / 2 + (100 if d == self.maturity else 0) for d in ds])

    def frac(self, settle):
        """직전 이자지급일부터 지난 기간의 비율."""
        prev, ds = self.coupon_dates(settle)
        if self.basis == "ACT":
            return (settle - prev).days / (ds[0] - prev).days
        d1, d2 = min(prev.day, 30), min(settle.day, 30)
        return ((settle.year - prev.year) * 360 + (settle.month - prev.month) * 30 + d2 - d1) / 180

    def accrued(self, settle):
        return self.coupon / 2 * self.frac(settle)

    def dirty(self, curve, z=None, at=None):
        """at을 주면 만기별 곡선이 그대로인 상태에서 그 날짜의 가격을 구한다."""
        at = at or curve.settle
        ds, cf = self.flows(at)
        t = np.array([(d - at).days / 365 for d in ds])
        return float(np.sum(cf * curve.df(t) * np.exp(-(self.z if z is None else z) * t)))

    def dirty_from_ytm(self, y, settle):
        ds, cf = self.flows(settle)
        n = 1 - self.frac(settle) + np.arange(len(ds))
        return float(np.sum(cf / (1 + y / 2) ** n))

    def ytm(self, dirty, settle):
        return brentq(lambda y: self.dirty_from_ytm(y, settle) - dirty, -.02, .6, xtol=1e-14)

    def solve_z(self, curve, dirty):
        return brentq(lambda z: self.dirty(curve, z) - dirty, -.05, .3, xtol=1e-14)

    def risk(self, dirty, settle):
        y = self.ytm(dirty, settle)
        ds, cf = self.flows(settle)
        n = 1 - self.frac(settle) + np.arange(len(ds))
        pv = cf / (1 + y / 2) ** n
        dur = float((pv * n / 2).sum() / dirty / (1 + y / 2))
        cx = float((pv * n * (n + 1)).sum() / 4 / dirty / (1 + y / 2) ** 2)
        return {"ytm": y, "mod_dur": dur, "convexity": cx, "dv01_100": dur * dirty / 1e4}


def curve_dv01(b, curve, z=None):
    u, d = (b.dirty(curve.shifted(np.full(len(curve.tenors), s)), z) for s in (1, -1))
    return (d - u) / 2


def key_rate_dv01(b, curve, z=None):
    out = []
    for i in range(len(curve.tenors)):
        e = np.zeros(len(curve.tenors))
        e[i] = 1
        out.append((b.dirty(curve.shifted(-e), z) - b.dirty(curve.shifted(e), z)) / 2)
    return np.array(out)


def spread_dv01(b, curve):
    return (b.dirty(curve, b.z - 1e-4) - b.dirty(curve, b.z + 1e-4)) / 2


def carry_roll(b, curve, horizon, repo):
    """곡선이 만기별로 그대로일 때 보유손익. 액면 100 기준, 이자소득과 가격변화를 겹치지 않게 나눈다."""
    s = curve.settle
    p0, a0 = b.dirty(curve), b.accrued(s)
    y = b.ytm(p0, s)
    ds, cf = b.flows(s)
    got = [(d, c) for d, c in zip(ds, cf) if d <= horizon]
    recv = sum(c for _, c in got)
    reinv = sum(c * repo * (horizon - d).days / 360 for d, c in got)
    p1, a1 = b.dirty(curve, at=horizon), b.accrued(horizon)
    c0, c1, cy = p0 - a0, p1 - a1, b.dirty_from_ytm(y, horizon) - a1
    r = {"dirty0": p0, "clean0": c0, "accrued0": a0, "dirty1": p1, "clean1": c1, "accrued1": a1,
         "coupon_income": recv + a1 - a0 + reinv, "pull_to_par": cy - c0, "rolldown": c1 - cy,
         "funding": -p0 * repo * (horizon - s).days / 360}
    r["carry"] = r["coupon_income"] + r["pull_to_par"] + r["funding"]
    r["total"] = r["carry"] + r["rolldown"]
    r["cash_check"] = p1 + recv + reinv - p0 + r["funding"] - r["total"]
    r["fwd_dv01"] = _fwd_dv01(b, curve, horizon)
    r["breakeven_bp"] = r["total"] / r["fwd_dv01"]
    return r


def _fwd_dv01(b, curve, horizon):
    u, d = (b.dirty(curve.shifted(np.full(len(curve.tenors), s)), at=horizon) for s in (1, -1))
    return (d - u) / 2

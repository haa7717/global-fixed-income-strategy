"""QuantLib 가격평가. 보고서 수치는 curve.py와 bonds.py가 계산하고, 이 모듈은 같은 입력으로 다시 계산해 대조하는 데 쓴다."""
import numpy as np
import QuantLib as ql

from .curve import add_months

qd = lambda d: ql.Date(d.day, d.month, d.year)
CAL, SEMI, UNADJ = ql.NullCalendar(), ql.Period(ql.Semiannual), ql.Unadjusted
ICMA, D365, T360 = ql.ActualActual(ql.ActualActual.ISMA), ql.Actual365Fixed(), ql.Thirty360(ql.Thirty360.BondBasis)


def build_curve(settle, tenors, par_pct):
    """3개월 단기금리와 반기 par bond 60개를 PiecewiseLogLinearDiscount로 부트스트랩한다."""
    ql.Settings.instance().evaluationDate = qd(settle)
    q = lambda x: ql.QuoteHandle(ql.SimpleQuote(float(x)))
    h = [ql.DepositRateHelper(q(par_pct[0] / 100), ql.Period(3, ql.Months), 0, CAL, UNADJ, False, D365)]
    for n in range(1, 61):
        c = float(np.interp(n / 2, tenors, par_pct)) / 100
        sch = ql.Schedule(qd(settle), qd(add_months(settle, 6 * n)), SEMI, CAL, UNADJ, UNADJ, ql.DateGeneration.Forward, False)
        h.append(ql.FixedRateBondHelper(q(100), 0, 100.0, sch, [c], ql.ActualActual(ql.ActualActual.ISMA, sch), UNADJ, 100.0, qd(settle)))
    crv = ql.PiecewiseLogLinearDiscount(qd(settle), h, D365, ql.IterativeBootstrap(1e-14))
    crv.enableExtrapolation()
    return crv


def make_bond(b, settle):
    prev, ds = b.coupon_dates(settle)
    sch = ql.Schedule([qd(prev)] + [qd(d) for d in ds], CAL, UNADJ, UNADJ, SEMI, ql.DateGeneration.Backward, b.eom, [True] * len(ds))
    dc = ql.ActualActual(ql.ActualActual.ISMA, sch) if b.basis == "ACT" else T360
    return ql.FixedRateBond(0, 100.0, sch, [b.coupon / 100], dc, UNADJ), dc


def price(b, settle, crv, z=None):
    bond, dc = make_bond(b, settle)
    h = ql.ZeroSpreadedTermStructure(ql.YieldTermStructureHandle(crv), ql.QuoteHandle(ql.SimpleQuote(b.z if z is None else z)), ql.Continuous, ql.NoFrequency)
    h.enableExtrapolation()
    bond.setPricingEngine(ql.DiscountingBondEngine(ql.YieldTermStructureHandle(h)))
    return bond.dirtyPrice(), bond.cleanPrice(), bond.accruedAmount()


def solve_z(b, settle, crv, clean):
    bond, _ = make_bond(b, settle)
    lo, hi = -.05, .3
    for _ in range(200):
        m = (lo + hi) / 2
        lo, hi = (m, hi) if price(b, settle, crv, m)[1] > clean else (lo, m)
    return (lo + hi) / 2


def analytics(b, settle, clean):
    bond, dc = make_bond(b, settle)
    y = bond.bondYield(ql.BondPrice(clean, ql.BondPrice.Clean), dc, ql.Compounded, ql.Semiannual, qd(settle), 1e-13, 500)
    r = ql.InterestRate(y, dc, ql.Compounded, ql.Semiannual)
    return {"ytm": y, "mod_dur": ql.BondFunctions.duration(bond, r, ql.Duration.Modified, qd(settle)),
            "convexity": ql.BondFunctions.convexity(bond, r, qd(settle)), "accrued": bond.accruedAmount(qd(settle))}

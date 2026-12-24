"""합성 입력과 공개 국채 자료로 확인하는 테스트. data/raw 없이 실행된다."""
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from fi import data as dt, etf, portfolio as pf, ql_pricing as qp  # noqa: E402
from fi.bonds import Bond, carry_roll, curve_dv01, key_rate_dv01  # noqa: E402
from fi.curve import ParCurve, add_months, shock_vector  # noqa: E402

TEN = dt.CFG["key_tenors"]


@pytest.fixture(scope="module")
def cv():
    return ParCurve(dt.SETTLE, TEN, dt.par_on("2026-12-22"))


@pytest.fixture(scope="module")
def uni(cv):
    return pf.build_universe(cv)


def test_flat_curve_closed_form():
    c = ParCurve(date(2026, 1, 15), TEN, [5.0] * 10)
    assert np.allclose(c.node_df[2:], 1.025 ** -np.arange(1, 61.0), atol=1e-13)


def test_par_bond_reprices_to_100(cv):
    for n in (2, 10, 30):
        c = np.interp(n, TEN, cv.par)
        b = Bond("x", c, add_months(dt.SETTLE, 12 * n))
        assert b.dirty(cv) == pytest.approx(100, abs=1e-9)


def test_par_yield_is_not_zero_rate(cv):
    z = 200 * (np.exp(cv.zero_cc(30) / 2) - 1)
    assert abs(z - cv.par[-1]) > .02


def test_quantlib_matches_independent(cv, uni):
    q = qp.build_curve(dt.SETTLE, TEN, dt.par_on("2026-12-22"))
    for b in uni.values():
        d, c, a = qp.price(b, dt.SETTLE, q)
        assert d == pytest.approx(b.dirty(cv), abs=1e-9) and a == pytest.approx(b.accrued(dt.SETTLE), abs=1e-10)
        r, k = b.risk(b.dirty(cv), dt.SETTLE), qp.analytics(b, dt.SETTLE, c)
        assert r["mod_dur"] == pytest.approx(k["mod_dur"], abs=1e-8) and r["convexity"] == pytest.approx(k["convexity"], abs=1e-6) and r["ytm"] == pytest.approx(k["ytm"], abs=1e-10)


def test_quantlib_matches_scenarios(cv, uni):
    """시나리오 곡선을 QuantLib으로 다시 만들어도 재평가 가격이 같다."""
    for sp in dt.CFG["scenarios"].values():
        s = shock_vector(np.array(TEN), sp["curve"])
        q = qp.build_curve(dt.SETTLE, TEN, list(np.array(dt.par_on("2026-12-22")) + s / 100))
        for b in uni.values():
            z = b.z + {"UST": 0, "IG": sp["IG"], "HY": sp["HY"]}[b.sector] / 1e4
            assert qp.price(b, dt.SETTLE, q, z)[0] == pytest.approx(b.dirty(cv.shifted(s), z), abs=1e-9)


def test_model_starts_from_market_price(cv, uni):
    for b in uni.values():
        if b.sector == "UST":
            assert b.dirty(cv) - b.accrued(dt.SETTLE) == pytest.approx(b.extra["clean"], abs=1e-9)


def test_key_rates_sum_to_parallel(cv, uni):
    for b in uni.values():
        assert key_rate_dv01(b, cv).sum() == pytest.approx(curve_dv01(b, cv), rel=1e-5)


def test_pnl_direction(cv, uni):
    up = {"curve": {"0.25": 100, "30": 100}, "IG": 0, "HY": 0}
    wide = {"curve": {"0.25": 0, "30": 0}, "IG": 100, "HY": 300}
    assert (pf.reprice(uni, cv, up).joint < 0).all()
    w = pf.reprice(uni, cv, wide).joint
    assert (w[["IG5", "IG10", "HY5"]] < 0).all() and np.allclose(w[[k for k in w.index if k.startswith("UST")]], 0)


@pytest.mark.parametrize("h", [date(2027, 3, 23), date(2027, 6, 30), date(2027, 12, 23)])
def test_carry_reconciles_with_cash(cv, uni, h):
    """이자지급일이 끼어도 현금 기준 손익과 분해 합계가 같다."""
    for b in uni.values():
        assert abs(carry_roll(b, cv, h, .0417)["cash_check"]) < 1e-10


def test_flat_curve_has_no_rolldown():
    """평탄한 곡선이면 롤다운은 0이어야 한다. 남는 값은 Act/365와 Act/Act 일수 차이로 3개월에 액면 100당 0.015 미만."""
    c = ParCurve(date(2026, 5, 15), TEN, [5.0] * 10)
    r = carry_roll(Bond("x", 4.0, date(2036, 5, 15)), c, date(2026, 8, 15), .05)
    assert abs(r["rolldown"]) < 1.5e-2


def _px(n=900, seed=0):
    i = pd.bdate_range("2015-01-01", periods=n)
    return pd.DataFrame(100 * np.exp(np.cumsum(np.random.default_rng(seed).normal(0, .004, (n, 5)), 0)), i, etf.T)


def test_etf_no_lookahead():
    """신호일 이후 가격과 금리를 바꿔도 그 이전 NAV는 변하지 않는다."""
    px = _px()
    f = pd.DataFrame({"DGS10": 3 + np.cumsum(np.random.default_rng(1).normal(0, .03, len(px))), "BAA10Y": 2 + np.cumsum(np.random.default_rng(2).normal(0, .02, len(px)))}, px.index)
    a, _, _ = etf.run(px, etf.regime_weights(etf.month_end_signals(f))[0])
    cut = px.index[500]
    f2, p2 = f.copy(), px.copy()
    f2.loc[cut:] += 5
    p2.loc[px.index[501]:] *= 1.3
    b, _, _ = etf.run(p2, etf.regime_weights(etf.month_end_signals(f2))[0])
    assert np.allclose(a[:cut], b[:cut])


def test_etf_engine_matches_phase0_without_cost():
    px = _px()
    f = pd.DataFrame({"DGS10": np.linspace(3, 4, len(px)) + np.sin(np.arange(len(px)) / 40), "BAA10Y": 2 + np.cos(np.arange(len(px)) / 55)}, px.index)
    w, _ = etf.regime_weights(etf.month_end_signals(f))
    nav, _, _ = etf.run(px, w, lag=0, cost_bp=0)
    p0 = etf.phase0_backtest(px, w, 0)
    m = etf.monthly(nav).iloc[1:]
    assert np.allclose(m.values, p0["net"].values[:len(m)], atol=1e-12)


def test_two_sided_cost_is_double():
    px = _px()
    w = etf.constant_weights(pd.date_range("2015-01-31", periods=30, freq="ME"), etf.EQ)
    a, b = etf.run(px, w, sides=2)[2], etf.run(px, w, sides=1)[2]
    assert np.allclose(a.iloc[1:3], 2 * b.iloc[1:3], rtol=1e-2)

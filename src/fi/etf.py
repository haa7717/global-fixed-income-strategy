"""기존 ETF 국면별 배분 전략의 재현과 재검증.

일별 보유수량 기준 엔진은 멀티에셋 프로젝트(haa7717/multi-asset-systematic-allocation)의 구조를 참고해 새로 작성했다.
달라진 점: 현금 비중이 없고, 신호가 금리와 스프레드이며, 체결 지연을 관측일이 아니라 공개일 기준으로 둔다.
"""
import numpy as np
import pandas as pd

T = ["SHY", "IEF", "TLT", "LQD", "HYG"]
W = {("F", "T"): [10, 15, 25, 30, 20], ("F", "W"): [10, 30, 40, 20, 0], ("R", "T"): [35, 15, 0, 30, 20], ("R", "W"): [55, 25, 0, 20, 0]}
EQ = [20] * 5
DUR = pd.Series({"SHY": 1.78, "IEF": 6.82, "TLT": 14.95, "LQD": 7.74, "HYG": 2.95})  # 2026-08-27 펀드 공시, 과거 전체에 적용할 수 없음
REF = {"SHY": "DGS2", "IEF": "DGS10", "TLT": "DGS30", "LQD": "DGS10", "HYG": "DGS5"}


def month_end_signals(fred):
    m = fred[["DGS10", "BAA10Y"]].resample("ME").last()
    return (m - m.shift(3)).dropna() * 100


def regime_weights(sig, rate_thr=0.0, spr_thr=0.0, hold=False):
    out, st, prev = {}, [], [None, None]
    for d, (r, s) in sig[["DGS10", "BAA10Y"]].iterrows():
        a = ("R" if r > 0 else "F") if abs(r) > max(rate_thr, 1e-9) else (prev[0] if hold else None)
        b = ("W" if s > 0 else "T") if abs(s) > max(spr_thr, 1e-9) else (prev[1] if hold else None)
        prev = [a, b]
        out[d] = [x / 100 for x in (W[(a, b)] if a and b else EQ)]
        st.append(f"{a or '-'}{b or '-'}")
    return pd.DataFrame(out, index=T).T, pd.Series(st, index=sig.index)


def constant_weights(index, w):
    return pd.DataFrame([[x / 100 for x in w]] * len(index), index=index, columns=T)


def run(px, weights, lag=2, cost_bp=10.0, sides=2, charge_initial=True, end=None):
    """weights의 색인은 신호 월말. 그 달 마지막 거래일에서 lag 거래일 뒤 종가에 체결.
    sides=2면 매수와 매도 금액 모두에 비용을 부과하고, 1이면 기존 방식(편도 회전율)."""
    px = px[T].loc[:end]
    pos = {}
    for d in weights.index:
        i = px.index.searchsorted(d, side="right") - 1 + lag
        if i < len(px) and px.index[i - lag].to_period("M") == d.to_period("M"):
            pos[i] = weights.loc[d].values
    first = min(pos)
    nav, h, navs, traded, costs = 1.0, None, [], {}, {}
    for i in range(first, len(px)):
        p = px.values[i]
        if h is not None:
            nav = float(h @ p)
        if i in pos:
            cur = np.zeros(5) if h is None else h * p / nav
            gross = np.abs(pos[i] - cur).sum()
            fee = 0.0 if (h is None and not charge_initial) else gross * (1 if sides == 2 else .5) * cost_bp / 1e4
            traded[px.index[i]], costs[px.index[i]] = gross, fee
            nav *= 1 - fee
            h = pos[i] * nav / p
        navs.append(nav)
    s = pd.Series(navs, px.index[first:])
    return s, pd.Series(traded), pd.Series(costs)


def rf_index(dtb3, idx):
    """3개월 국채 할인율을 가격으로 바꾼 뒤 달력일수만큼 복리. 직전 영업일 관측치를 쓴다."""
    d = dtb3.dropna() / 100
    g = (1 / (1 - d * 91 / 360)) ** (1 / 91)
    g = g.shift(1).reindex(g.index.union(idx)).ffill().reindex(idx)
    days = np.r_[0, np.diff(idx.values).astype("timedelta64[D]").astype(int)]
    return pd.Series(np.cumprod(g.shift(1).bfill().values ** days), idx)


def monthly(nav, start_value=1.0):
    m = nav.resample("ME").last()
    return m / m.shift(1).fillna(start_value) - 1


def stats(nav, traded=None, rf=None, initial=1.0):
    r = monthly(nav, initial)
    yrs = (nav.index[-1] - nav.index[0]).days / 365.25
    out = {"cagr": (nav.iloc[-1] / initial) ** (1 / yrs) - 1, "vol": r.std() * 12 ** .5}
    x = r if rf is None else r - monthly(rf)
    out["sharpe"] = x.mean() * 12 / (x.std() * 12 ** .5)
    peak = np.maximum.accumulate(np.r_[initial, nav.values])[1:]
    out["mdd_daily"] = float((nav.values / peak - 1).min())
    wm = np.r_[initial, nav.resample("ME").last().values]
    out["mdd_monthly"] = float((wm / np.maximum.accumulate(wm) - 1).min())
    if traded is not None:
        t = traded.iloc[1:]
        out["turnover_two_way"], out["turnover_one_way"] = t.sum() / yrs, t.sum() / 2 / yrs
    return out


def boot_sharpe_diff(a, b, n=10000, block=6, seed=7):
    rng, x = np.random.default_rng(seed), np.c_[a, b]
    N = len(x)
    k = int(np.ceil(N / block))
    st = rng.integers(0, N, (n, k))
    ix = ((st[:, :, None] + np.arange(block)) % N).reshape(n, -1)[:, :N]
    y = x[ix]
    s = y.mean(1) / y.std(1, ddof=1) * 12 ** .5
    d = s[:, 0] - s[:, 1]
    p = x.mean(0) / x.std(0, ddof=1) * 12 ** .5
    return {"diff": float(p[0] - p[1]), "lo": float(np.quantile(d, .025)), "hi": float(np.quantile(d, .975))}


def phase0_backtest(px, weights, cost_bp=10.0):
    """기존 04_backtest.ipynb의 월별 계산을 그대로 옮긴 재현용 함수."""
    m = px[T].resample("ME").last().pct_change()
    prev, rows = None, []
    for d, w in weights.shift(1).dropna().iterrows():
        r = m.loc[d].values
        to = 0.0 if prev is None else .5 * np.abs(w.values - prev).sum()
        g = float(w.values @ r)
        rows.append((d, g, to, to * cost_bp / 1e4, g - to * cost_bp / 1e4))
        v = w.values * (1 + r)
        prev = v / v.sum()
    return pd.DataFrame(rows, columns=["date", "gross", "turnover", "cost", "net"]).set_index("date")


def phase0_stats(b):
    r, n = b["net"], len(b)
    w = (1 + r).cumprod()
    return {"total": w.iloc[-1] - 1, "cagr": w.iloc[-1] ** (12 / n) - 1, "vol": r.std() * 12 ** .5, "sharpe0": r.mean() / r.std() * 12 ** .5,
            "mdd": (w / w.cummax() - 1).min(), "turnover": b["turnover"].mean() * 12}

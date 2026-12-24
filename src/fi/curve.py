"""Treasury par yield에서 할인곡선을 만든다. QuantLib을 쓰지 않으며 보고서 수치에 쓰는 곡선이다.

par yield는 반기 복리 채권수익률이다. 10개 만기 사이를 선형 보간해 반기 만기 60개의 par yield를 만들고
D(n) = (1 - c/2 * sum D(1..n-1)) / (1 + c/2)로 순서대로 푼다. 노드 사이는 ln D를 선형 보간한다.
시간은 결제일부터 Actual/365.
"""
from datetime import date

import numpy as np


def add_months(d, m):
    y, mo = divmod(d.year * 12 + d.month - 1 + m, 12)
    last = [31, 29 if y % 4 == 0 and (y % 100 or y % 400 == 0) else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][mo]
    return date(y, mo + 1, min(d.day, last))


def shock_vector(tenors, spec):
    k = sorted(float(x) for x in spec)
    return np.interp(tenors, k, [spec[next(s for s in spec if float(s) == x)] for x in k])


class ParCurve:
    def __init__(self, settle, tenors, par_pct):
        self.settle, self.tenors, self.par = settle, np.asarray(tenors, float), np.asarray(par_pct, float)
        n = np.arange(1, 61)
        self.grid = np.interp(n / 2, self.tenors, self.par) / 100
        self.dates = [add_months(settle, 6 * int(i)) for i in n]
        d3 = add_months(settle, 3)
        self.t3 = (d3 - settle).days / 365
        df, s = [], 0.0
        for c in self.grid:
            x = (1 - c / 2 * s) / (1 + c / 2)
            df.append(x)
            s += x
        self.node_t = np.array([0, self.t3] + [(d - settle).days / 365 for d in self.dates])
        self.node_df = np.array([1, 1 / (1 + self.par[0] / 100 * self.t3)] + df)

    def df(self, t):
        t = np.asarray(t, float)
        ln = np.log(self.node_df)
        out = np.interp(t, self.node_t, ln)
        slope = (ln[-1] - ln[-2]) / (self.node_t[-1] - self.node_t[-2])
        return np.exp(np.where(t > self.node_t[-1], ln[-1] + slope * (t - self.node_t[-1]), out))

    def zero_cc(self, t):
        return -np.log(self.df(t)) / np.asarray(t, float)

    def shifted(self, bp):
        return ParCurve(self.settle, self.tenors, self.par + np.asarray(bp, float) / 100)

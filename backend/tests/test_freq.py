import math

import control as ct
import numpy as np
import pytest

from app.core import freq as Q
from app.core import poly as P
from app.core.system import System


@pytest.mark.parametrize("e", ["10/(s(s+1)(0.1s+1))", "100(0.5s+1)/(s^2(0.02s+1))", "5/((s+1)(s^2+0.4s+4))", "60/((s+1)(s+2)(s+3))"])
def test_margins_vs_control(e):
    s = System.of(e)
    n, d = s.loop
    m = Q.margins(n, d)
    gm, pm, wg, wc = ct.margin(ct.tf(P.fl(n), P.fl(d)))
    assert m["pm"] == pytest.approx(pm, abs=1e-3) and m["wc"] == pytest.approx(wc, rel=1e-5)
    if m["gm"]:
        assert m["gm"] == pytest.approx(gm, rel=1e-4) and m["wg"] == pytest.approx(wg, rel=1e-4)


def test_exact_values():
    m = Q.margins(*System.of("K/((s+1)(s+2)(s+3))", K=6).loop)
    assert m["gm"] == pytest.approx(10) and m["wg"] == pytest.approx(math.sqrt(11))
    m = Q.margins(*System.of("100/(s(s+10))").loop)
    wc = math.sqrt((math.sqrt(10**4 + 4 * 10**4) - 100) / 2)
    assert m["wc"] == pytest.approx(wc) and m["pm"] == pytest.approx(90 - math.degrees(math.atan(wc / 10)))


@pytest.mark.parametrize("e", ["10(s+1)/(s(0.1s-1))", "5(1-0.2s)/((s+1)(s^2+s+9))", "-3/(s-2)", "20s/((s+1)(s+10)^2)"])
def test_factor_sum_equals_direct(e):
    n, d = System.of(e).loop
    fs = Q.factors(n, d)
    w = np.geomspace(1e-3, 1e4, 300)
    g = P.val(n, 1j * w) / P.val(d, 1j * w)
    assert np.allclose(Q.total_mag(fs, w), 20 * np.log10(np.abs(g)), atol=1e-8)
    assert np.allclose(np.exp(1j * np.radians(Q.total_phase(fs, w))), g / np.abs(g), atol=1e-8)


def test_asymptote_slopes():
    fs = Q.factors(*System.of("100(0.5s+1)/(s(10s+1)(0.05s+1))").loop)
    assert [s["slope"] for s in Q.segments(fs, 0.01, 1000)] == [-20, -40, -20, -40]
    assert [f.name for f in fs] == ["比例环节", "积分环节", "惯性环节", "一阶微分环节", "惯性环节"]


def test_resonance():
    z, wn = 0.3, 5
    r = Q.resonance(P.poly([wn**2]), P.poly([1, 2 * z * wn, wn**2]))
    assert r["Mr"] == pytest.approx(1 / (2 * z * math.sqrt(1 - z * z)), rel=1e-5)
    assert r["wr"] == pytest.approx(wn * math.sqrt(1 - 2 * z * z), rel=1e-3)
    assert r["wb"] == pytest.approx(wn * math.sqrt(1 - 2 * z * z + math.sqrt(2 - 4 * z * z + 4 * z**4)), rel=1e-6)


NY = [("10/(s(s+1)(s+2))", 0), ("4/(s(s+1)(s+2))", 0), ("10(s+3)/(s(s-1))", 1), ("K/(s^2(s+1))", 0), ("5(s+1)/(s^2(0.1s+1))", 0),
      ("3/(s-1)", 1), ("0.5/(s-1)", 1), ("10/(s(s^2+4))", 0), ("2/((s+1)(s^2+4))", 0), ("(s+1)/(s^2+9)", 0),
      ("100/((s+1)(s+2)(s+3))", 0), ("-0.5/(s+1)", 0), ("-2/(s+1)", 0)]


@pytest.mark.parametrize("e,p", NY)
def test_nyquist_criterion(e, p):
    """围线辐角累计得到的 R 与直接求闭环特征根得到的 Z 必须满足 Z=P-R。"""
    r = Q.nyquist(System.of(e))
    assert r["P"] == p and r["R"] is not None and r["Z_nyq"] == r["Z"]


def test_nyquist_random():
    rng = np.random.default_rng(7)
    checked = 0
    for i in range(150):
        n = int(rng.integers(1, 6))
        d = rng.integers(-3, 9, n + 1).astype(float)
        d[0] = 1
        if i % 3 == 0:
            d = np.append(d, 0)
        if i % 5 == 0:
            d = np.polymul(d, [1, 0, 4])
        num = rng.integers(-3, 9, int(rng.integers(1, n + 1))).astype(float)
        num[0] = num[0] or 1
        s = System.from_spec({"mode": "coeff", "num": ",".join(map(str, num)), "den": ",".join(map(str, d))})
        r = Q.nyquist(s)
        if r["on_critical"] or r["hidden"]:
            continue
        checked += 1
        assert r["Z_nyq"] == r["Z"], (num, d)
    assert checked > 100


def test_nyquist_critical():
    assert Q.nyquist(System.of("60/((s+1)(s+2)(s+3))"))["on_critical"]

"""时域：与解析解、python-control 对比。"""
import math

import control as ct
import numpy as np
import pytest

from app.core import poly as P
from app.core import timeresp as T
from app.core.errors import ControlLabError
from app.core.system import System


@pytest.mark.parametrize("z,wn", [(0.1, 1), (0.3, 5), (0.5, 10), (0.707, 200), (0.9, 0.01)])
def test_second_order_analytic(z, wn):
    n, d = P.poly([wn * wn]), P.poly([1, 2 * z * wn, wn * wn])
    m = T.analyze(n, d, {})["metrics"]
    wd = wn * math.sqrt(1 - z * z)
    assert m["overshoot"] == pytest.approx(100 * math.exp(-math.pi * z / math.sqrt(1 - z * z)), abs=1e-5)
    assert m["peak_time"] == pytest.approx(math.pi / wd, rel=1e-5)
    assert m["rise_time"] == pytest.approx((math.pi - math.acos(z)) / wd, rel=1e-6)
    t, _, y = T.curve(n, d, {}, 8 / (z * wn))
    ref = 1 - np.exp(-z * wn * t) / math.sqrt(1 - z * z) * np.sin(wd * t + math.acos(z))
    assert np.max(np.abs(y - ref)) < 1e-9
    # 调节时间：最后一次离开误差带
    i = np.nonzero(np.abs(ref - 1) > 0.02)[0][-1]
    assert m["settling"] == pytest.approx(t[i], abs=1.01 * t[1])


def test_example1():
    """例题 1：G=K/(s²+30s)。"""
    a = System.of("K/(s^2+30s)", K=100)
    r = T.analyze(*a.closed, {"band": 0.02})
    assert r["theory"]["zeta"] == pytest.approx(1.5) and r["theory"]["kind"] == "over"
    assert r["metrics"]["overshoot"] == 0 and r["metrics"]["peak_time"] is None
    p1, p2 = 15 - math.sqrt(125), 15 + math.sqrt(125)
    ts = r["metrics"]["settling"]
    y = 1 - p2 / (p2 - p1) * math.exp(-p1 * ts) + p1 / (p2 - p1) * math.exp(-p2 * ts)
    assert y == pytest.approx(0.98, abs=1e-9)
    b = System.of("K/(s^2+30s)", K=400)
    r = T.analyze(*b.closed, {"band": 0.02})
    assert r["theory"]["zeta"] == pytest.approx(0.75)
    assert r["metrics"]["overshoot"] == pytest.approx(100 * math.exp(-math.pi * 0.75 / math.sqrt(1 - 0.75**2)), abs=1e-6)
    assert r["theory"]["settling"] == pytest.approx(4 / 15)


def test_critical_damping():
    r = T.analyze(P.poly([25]), P.poly([1, 10, 25]), {"band": 0.05})
    assert r["theory"]["kind"] == "critical"
    assert r["metrics"]["settling"] == pytest.approx(r["theory"]["settling"], rel=1e-3)
    assert r["metrics"]["overshoot"] == 0


def test_repeated_pole_ramp_parabola_sine():
    n, d = P.poly([1]), P.poly([1, 1])
    t, _, y = T.curve(n, d, {"input": "ramp"}, 5)
    assert np.allclose(y, t - 1 + np.exp(-t), atol=1e-10)
    t, _, y = T.curve(n, d, {"input": "parabola"}, 5)
    assert np.allclose(y, t * t / 2 - t + 1 - np.exp(-t), atol=1e-9)
    t, _, y = T.curve(n, d, {"input": "sine", "omega": 2}, 5)
    assert np.allclose(y, (2 * np.exp(-t) + np.sin(2 * t) - 2 * np.cos(2 * t)) / 5, atol=1e-10)
    t, _, y = T.curve(n, d, {"input": "impulse"}, 5)
    assert np.allclose(y, np.exp(-t), atol=1e-10)
    t, _, y = T.curve(n, P.poly([1, 3, 3, 1]), {"input": "step"}, 12)
    assert np.allclose(y, 1 - np.exp(-t) * (1 + t + t * t / 2), atol=1e-10)


def test_custom_input_matches():
    n, d = P.poly([1]), P.poly([1, 1])
    t, _, y = T.curve(n, d, {"input": "custom", "expr": "sin(2t)"}, 5)
    assert np.allclose(y, (2 * np.exp(-t) + np.sin(2 * t) - 2 * np.cos(2 * t)) / 5, atol=1e-6)


@pytest.mark.parametrize("seed", range(12))
def test_against_python_control(seed):
    rng = np.random.default_rng(seed)
    d = np.real(np.poly(np.concatenate([-rng.uniform(0.2, 9, 2), [-1 + 3j, -1 - 3j]])))
    n = rng.uniform(-3, 5, rng.integers(1, 5))
    pn, pd = P.poly(n), P.poly(d)
    t, _, y = T.curve(pn, pd, {}, 8)
    _, yc = ct.step_response(ct.tf(n, d), t)
    assert np.allclose(y, yc, atol=1e-7)


def test_stiff_rise_time():
    """极点相差 10^5 倍时上升时间仍要准确。"""
    n, d = P.poly([1e5]), P.mul(P.poly([1, 1e5]), P.poly([1]))
    m = T.analyze(n, d, {})["metrics"]
    assert m["rise_time"] == pytest.approx(math.log(9) / 1e5, rel=1e-6)


def test_steady_errors():
    s = System.of("10(s+1)/(s^2(s+5))")
    ec = T.error_constants(s)
    assert (ec["type"], ec["Ka"]) == (2, 2) and T.steady_error(s, "parabola", 1) == pytest.approx(0.5)
    assert T.steady_error(s, "ramp", 1) == 0
    s = System.of("5/((s+1)(s+2))")
    assert T.steady_error(s, "step", 1) == pytest.approx(1 / 3.5) and math.isinf(T.steady_error(s, "ramp", 1))
    assert T.steady_error(System.of("100/((s+1)(s+2)(s+3))"), "step", 1) is None


def test_unstable_and_hidden():
    r = T.analyze(*System.of("100/((s+1)(s+2)(s+3))").closed, {})
    assert r["stability"]["state"] == "unstable" and r["metrics"]["settling"] is None and r["metrics"]["overshoot"] is None
    r = T.analyze(*System.of("(s-1)/((s-1)(s+2))").closed, {})
    assert r["stability"]["state"] == "unstable" and r["warnings"]


def test_improper():
    with pytest.raises(ControlLabError):
        T.analyze(P.poly([1, 0, 0]), P.poly([1, 1]), {})


def test_theory_not_forced():
    assert T.second_order_theory(P.poly([1, 1]), P.poly([1, 1, 1]), 0.02) is None
    assert T.second_order_theory(P.poly([1]), P.poly([1, 2, 2, 1]), 0.02) is None

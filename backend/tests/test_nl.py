"""非线性系统模块。"""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import report
from app.core import nl as C
from app.core.errors import ControlLabError
from app.main import app
from app.teach import engine

c = TestClient(app)
KINDS = [dict(kind="relay", M=2), dict(kind="relay_dz", M=2, h=0.5), dict(kind="relay_hys", M=2, h=0.5), dict(kind="sat", k=1.5, h=0.5), dict(kind="dead", k=1.5, h=0.5), dict(kind="backlash", k=1.5, h=0.5)]


def S(expr, **q):
    return C.Sys(q, {"expr": expr})


@pytest.mark.parametrize("q", KINDS)
@pytest.mark.parametrize("A", [0.6, 0.9, 2.0, 7.0])
def test_describing_function_by_fourier(q, A):
    """用环节本身对正弦输入的输出作数值傅里叶积分，核对公式。"""
    e = C.NL(q)
    n = 20000
    t = np.arange(3 * n) * 2 * np.pi / n
    x = A * np.sin(t)
    u, m = np.empty_like(x), e.init(x[:1])
    for i in range(len(x)):
        m = e.out(x[i:i + 1], m)
        u[i] = m[0]
    t, u = t[-n:], u[-n:]
    b, a = 2 * np.mean(u * np.sin(t)), 2 * np.mean(u * np.cos(t))
    assert complex(e.N(A)) == pytest.approx((b + 1j * a) / A, abs=2e-3)


def test_relay_textbook():
    s = S("10/(s(s+1)(s+2))", kind="relay", M=1)
    cy = s.cycles()
    assert len(cy) == 1 and cy[0]["stable"]
    assert cy[0]["w"] == pytest.approx(2**0.5, rel=1e-6) and cy[0]["A"] == pytest.approx(4 / np.pi * 10 / 6, rel=1e-6)


@pytest.mark.parametrize("g,q,n", [
    ("10/(s(0.5s+1)(0.1s+1))", dict(kind="relay_dz", M=3, h=1), 2), ("10/(s(s+1))", dict(kind="relay_hys", M=1, h=0.2), 1), ("20/(s(0.1s+1)(0.2s+1))", dict(kind="sat", k=1, h=1), 1),
    ("15/(s(0.1s+1)(0.2s+1))", dict(kind="dead", k=2, h=0.2), 1), ("20/(s(s+1))", dict(kind="backlash", k=1, h=0.2), 2), ("1/(s(s+1))", dict(kind="relay", M=1), 0), ("10/(s(0.1s+1)(0.2s+1))", dict(kind="sat", k=1, h=1), 0)])
def test_cycles_satisfy_harmonic_balance(g, q, n):
    s = S(g, **q)
    cy = s.cycles()
    assert len(cy) == n
    for v in cy:
        assert abs(1 + complex(s.nl.N(v["A"])) * complex(s.G(v["w"]))) < 1e-5


@pytest.mark.parametrize("g,q,r", [("10/(s(s+1)(s+2))", dict(kind="relay", M=1), 1), ("10/(s(0.5s+1)(0.1s+1))", dict(kind="relay_dz", M=3, h=1), 3), ("20/(s(0.1s+1)(0.2s+1))", dict(kind="sat", k=1, h=1), 1), ("20/(s(s+1))", dict(kind="backlash", k=1, h=0.2), 1)])
def test_simulation_confirms_stable_cycle(g, q, r):
    s = S(g, **q)
    cy = s.cycles()
    m = s.simulate({"r": r}, cy)["measured"]
    st = [v for v in cy if v["stable"]][0]
    assert m["A"] == pytest.approx(st["A"], rel=0.06) and m["w"] == pytest.approx(st["w"], rel=0.04)


def test_unstable_cycle_separates_motions():
    s = S("10/(s(0.1s+1)(0.2s+1))", kind="dead", k=3, h=0.2)
    v = s.cycles()[0]
    assert not v["stable"] and s.verdict([v])[0] == "limit"
    end = lambda r: np.abs(s.simulate({"r": r, "duration": 12}, [v])["e"][-300:]).max()
    assert end(0.5 * v["A"]) < 0.3 and end(3 * v["A"]) > 100 * v["A"]


def test_relay_double_integrator_is_parabola():
    """1/s² 加理想继电：相轨迹 ė²=2M(|e0|-|e|)，周期 4√(2e0/M)。"""
    s = S("1/s^2", kind="relay", M=2)
    assert s.verdict(s.cycles())[0] == "center"
    r = s.simulate({"r": 1, "duration": 30}, [])
    assert np.allclose(r["de"]**2, 4 * (1 - np.abs(r["e"])), atol=2e-3)
    assert r["measured"]["w"] == pytest.approx(2 * np.pi / 4, rel=1e-3)


def test_saturation_against_ode():
    from scipy.integrate import solve_ivp
    s = S("10/(s(s+1))", kind="sat", k=2, h=0.3)
    r = s.simulate({"r": 1, "y0": -0.5, "duration": 5}, [])
    f = lambda t, x: [x[1], -x[1] + 20 * np.clip(1 - x[0], -0.3, 0.3)]
    y = solve_ivp(f, (0, 5), [-0.5, 0], t_eval=r["t"], rtol=1e-10, atol=1e-12, max_step=0.01).y
    assert np.allclose(r["y"], y[0], atol=1e-4) and np.allclose(r["de"], -y[1], atol=1e-3)


def test_phase_starts():
    s = S("10/(s(s+1))", kind="relay_dz", M=1, h=0.2)
    p = s.phase({"r": 1, "starts": [[0.5, -2], [-1, 0]]}, 5, [])
    assert [(q["e"][0], q["de"][0]) for q in p["tr"]] == [pytest.approx((0.5, -2)), pytest.approx((-1, 0))]
    assert not S("10/(s(s+1)(s+2))", kind="relay", M=1).phase_ok and not S("(s+1)/(s(s+2))", kind="relay", M=1).phase_ok


def test_bad_inputs():
    for g, q in [("s/(s+1)", dict(kind="relay", M=1)), ("1/(s+1)", dict(kind="relay", M=0)), ("1/(s+1)", dict(kind="sat", k=1, h=0)), ("1/(s+1)", dict(kind="x")), ("0", dict(kind="relay", M=1))]:
        with pytest.raises(ControlLabError):
            S(g, **q)


@pytest.mark.parametrize("q", KINDS)
@pytest.mark.parametrize("g,h", [("K/(s(s+1))", "1"), ("K/(s^2+2s+5)", "1/(0.1s+1)"), ("K/s^2", "1"), ("K/(s+1)", "2")])
def test_teaching_and_api(q, g, h):
    b = {"nl": {**q, "r": 1, "starts": [[1, 1]]}, "system": {"expr": g, "h": h, "params": {"K": 5}}}
    r = engine.solve("nl", b)
    for x in [f["latex"] for f in r["formulas"]] + [t["latex"] for v in r["sections"] for t in v["steps"] if t["latex"]]:
        report.omml(x)
    j = c.post("/api/nl", json=b)
    assert j.status_code == 200, j.text
    assert r["answer"] and "NaN" not in j.text


def test_small_range_stability_and_bias():
    """不稳定对象加饱和：小偏差收敛、大偏差发散；0 型系统在非零给定下振荡可能消失。"""
    s = C.Sys(dict(kind="sat", k=3, h=1), {"expr": "10/(0.5s-1)"})
    assert s.cycles() == [] and s.verdict([])[0] == "limit"
    for y0, ok in ((0.5, True), (40, False)):
        e = s.simulate({"r": 0, "y0": y0, "duration": 5}, [])["e"]
        assert (abs(e[-1]) < 1e-3) == ok
    q = dict(kind="relay_hys", M=1, h=0.2, r=1)
    b = {"nl": q, "system": {"expr": "4/((s+1.068)(s+3.932))"}}
    r = c.post("/api/nl", json=b).json()
    assert r["verdict"] == "cycle" and r["bias"] and r["sim"]["measured"] is None
    assert "$r=0$" in engine.solve("nl", b)["answer"][0]
    r = c.post("/api/nl", json={**b, "nl": {**q, "r": 0}}).json()
    assert r["bias"] is None and r["sim"]["measured"]

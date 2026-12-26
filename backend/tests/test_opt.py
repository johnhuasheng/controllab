"""1.1 优化项：快速路径与逐步递推一致、频率游标精确、稳态误差与仿真一致。"""
import numpy as np
import pytest

from app.core import pid
from app.core.system import System

C = {"kp": 1.2, "ki": 2.0, "kd": 0.05, "n": 100}
CASES = [
    ("400/[s(s+30)]", {}),
    ("400/[s(s+30)]", {"disturbance_on": True, "disturbance": 0.3, "disturbance_time": 1.0}),
    ("5/[(s+1)(s+2)]", {"disturbance_on": True, "disturbance": -0.4, "disturbance_time": 2.0, "disturbance_at": "output", "d_on_measurement": True}),
    ("5/[(s+1)(s+2)]", {"reference": "square", "period": 3}),
    ("30/[(s+1)(s+2)(s+3)]", {"duration": 40}),  # 不稳定
]


@pytest.mark.parametrize("expr,o", CASES)
def test_linear_fast_path_equals_stepping(expr, o):
    s = System.of(expr)
    a = pid.simulate(s, C, o)
    # 限幅设得极大时走逐步递推，但永远不会饱和
    b = pid.simulate(s, C, {**o, "saturation_on": True, "umax": 1e60, "umin": -1e60})
    for k in ("y", "e", "u", "integral"):
        scale = np.nanmax(np.abs(b[k])) or 1
        assert np.allclose(a[k], b[k], rtol=1e-7, atol=1e-9 * scale, equal_nan=True), k


@pytest.mark.parametrize("expr,c,o,exp", [
    ("5/[(s+1)(s+2)]", {"kp": 2, "ki": 0, "kd": 0, "n": 100}, {}, 1 / 6),  # Kp=2×2.5=5，ess=1/(1+5)
    ("5/[(s+1)(s+2)]", {"kp": 2, "ki": 0, "kd": 0, "n": 100}, {"disturbance_on": True, "disturbance": 0.3, "disturbance_time": 1}, 1 / 6 - 0.3 * 2.5 / 6),
    ("5/[(s+1)(s+2)]", {"kp": 2, "ki": 0, "kd": 0, "n": 100}, {"disturbance_on": True, "disturbance": 0.3, "disturbance_at": "output"}, 1 / 6 - 0.3 / 6),
    ("400/[s(s+30)]", {"kp": 1, "ki": 0, "kd": 0, "n": 100}, {"disturbance_on": True, "disturbance": 0.2}, -0.2),
    ("400/[s(s+30)]", {"kp": 1, "ki": 2, "kd": 0, "n": 100}, {"disturbance_on": True, "disturbance": 0.2}, 0.0),
])
def test_steady_error(expr, c, o, exp):
    s = System.of(expr)
    assert pid.steady_error(s, c, o) == pytest.approx(exp, abs=1e-12)
    r = pid.simulate(s, c, {**o, "duration": 60})
    assert r["e"][-1] == pytest.approx(exp, abs=1e-6)


def test_steady_error_not_applicable():
    s = System.of("30/[(s+1)(s+2)(s+3)]")
    assert pid.steady_error(s, {"kp": 3, "ki": 0, "kd": 0, "n": 100}, {}) is None
    assert pid.steady_error(s, {"kp": 1, "ki": 0, "kd": 0, "n": 100}, {"reference": "ramp"}) is None
    assert pid.steady_error(s, {"kp": 1, "ki": 0, "kd": 0, "n": 100}, {"saturation_on": True, "umax": 1, "umin": -1}) is None


def test_nyquist_polynomials_and_nonminimum_phase_comp():
    from fastapi.testclient import TestClient

    from app.main import app

    c = TestClient(app)
    sys = {"mode": "expr", "expr": "K(s+1)/[s(s-1)(s+6)]", "h": "1", "params": {"K": 15}}
    d = c.post("/api/nyquist", json={"system": sys}).json()
    g = lambda w: np.polyval(d["num"], 1j * w) / np.polyval(d["den"], 1j * w)
    assert abs(g(d["margins"]["wc"])) == pytest.approx(1, abs=1e-9)
    assert g(d["w"][200]) == pytest.approx(d["re"][200] + 1j * d["im"][200], rel=1e-6)
    r = c.post("/api/comp", json={"system": sys, "spec": {"method": "lead", "pm": 45}})
    assert r.status_code == 200
    q = r.json()
    assert not q["feasible"] and "最小相位" in q["reason"] and q["before"]["state"]["state"] == "stable" and q["step"]["before"]["y"]

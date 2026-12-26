"""状态空间模块。"""
import numpy as np
import pytest
import sympy as sp
from fastapi.testclient import TestClient

from app import report
from app.core import ss as C
from app.core.errors import ControlLabError
from app.core.system import System
from app.main import app
from app.teach import engine

c = TestClient(app)
BASE = {"A": "0,1,0;0,0,1;-6,-11,-6", "B": "0;0;1", "C": "6,0,0", "D": "0", "x0": "1,0,-1"}


def test_matrix_parsing():
    assert C.parse_matrix("1 1/2; -0.25 3", "A") == sp.Matrix([[1, sp.Rational(1, 2)], [sp.Rational(-1, 4), 3]])
    for bad in ("1,2;3", "", "a,1", "1,,x"):
        with pytest.raises(ControlLabError):
            C.parse_matrix(bad, "A")
    with pytest.raises(ControlLabError):
        C.SS.from_spec({"A": "1,2;3,4", "B": "1;2;3", "C": "1,0"})


def test_ackermann_matches_scipy():
    from scipy.signal import place_poles
    s = C.SS.from_spec(BASE)
    ds = C.design(s, {"feedback": True, "poles": "-2±3j,-7", "observer": True, "opoles": "-10,-11,-12"})
    A, B, Cm = (np.array(M, float) for M in (s.A, s.B, s.C))
    assert np.allclose(np.array(ds["K"], float), place_poles(A, B, [-2 + 3j, -2 - 3j, -7]).gain_matrix)
    assert np.allclose(np.sort(np.linalg.eigvals(A - np.array(ds["L"], float) @ Cm).real), [-12, -11, -10])


def test_tf_roundtrip():
    y = System.of("10(s+2)/[s(s+1)(s+5)]")
    n, d = C.SS.from_tf(y.gn, y.gd).tf()
    for z in (1 + 2j, 3.0):
        assert np.polyval([float(v) for v in n], z) / np.polyval([float(v) for v in d], z) == pytest.approx(10 * (z + 2) / (z * (z + 1) * (z + 5)))
    y = System.of("(2s^2+1)/(s^2+3s+2)")
    assert C.SS.from_tf(y.gn, y.gd).D == 2


def test_hidden_modes():
    m = C.SS.from_spec({"A": "-1,0;0,2", "B": "1;0", "C": "1,1"}).hidden()
    assert {(q["re"], q["ctrb"], q["obsv"]) for q in m} == {(-1.0, True, True), (2.0, False, True)}


def test_simulation_against_solve_ivp():
    from scipy.integrate import solve_ivp
    q = {**BASE, "feedback": True, "poles": "-2±2j,-6", "observer": True, "opoles": "-10,-11,-12", "r": 2, "duration": 3}
    s = C.SS.from_spec(q)
    ds = C.design(s, q)
    r = C.simulate(s, q, ds)
    A, B, Cm = (np.array(M, float) for M in (s.A, s.B, s.C))
    K, L, Nr = np.array(ds["K"], float), np.array(ds["L"], float), float(ds["Nr"])

    def f(t, z):
        x, xh = z[:3], z[3:]
        u = -K @ xh + Nr * 2
        return np.concatenate([A @ x + B @ u, A @ xh + B @ u + L @ (Cm @ (x - xh))])

    z = solve_ivp(f, (0, 3), [1, 0, -1, 0, 0, 0], rtol=1e-10, atol=1e-12, t_eval=r["t"]).y
    assert np.allclose(r["obs"]["x"], z[:3], atol=1e-6) and np.allclose(r["obs"]["xh"], z[3:], atol=1e-6)
    assert r["fb"]["y"][-1] == pytest.approx(2, abs=0.02)


def test_lyapunov():
    A = sp.Matrix([[0, 1], [-2, -3]])
    X = C.lyapunov(A)
    assert A.T * X + X * A == -sp.eye(2)
    assert C.lyapunov(sp.Matrix([[0, 1], [0, 0]])) is None


def test_design_errors_are_reported():
    b = {"A": "-1,0;0,-2", "B": "1;0", "C": "1,1", "feedback": True, "poles": "-3,-4", "observer": True, "opoles": "-1,-2,-3"}
    r = c.post("/api/ss", json=b).json()
    assert "不完全能控" in r["error"] and "需要 2 个" in r["oerror"] and r["K"] is False
    assert c.post("/api/ss", json={**b, "poles": "-1+2j,-3"}).json()["error"]


@pytest.mark.parametrize("b", [
    {**BASE, "feedback": True, "poles": "-2±2j,-6", "observer": True, "opoles": "-10,-11,-12"},
    {"A": "1/3", "B": "1", "C": "2", "D": "1", "feedback": True, "poles": "-1"},
    {"A": "0,1;0,0", "B": "0;1", "C": "1,0"},
    {"A": "0,1;-4,0", "B": "0;1", "C": "0,1", "x0": "1,0", "feedback": True, "poles": "-1,-2"},
    {"A": "0 1 0 0 0;0 0 1 0 0;0 0 0 1 0;0 0 0 0 1;-1 -5 -10 -10 -5", "B": "0;0;0;0;1", "C": "1 0 0 0 0", "feedback": True, "poles": "-1,-2,-3,-4,-5", "observer": True, "opoles": "-6,-7,-8,-9,-10"},
])
def test_teaching_exports(b):
    r = engine.solve("ss", {"ss": b})
    for x in [f["latex"] for f in r["formulas"]] + [t["latex"] for q in r["sections"] for t in q["steps"] if t["latex"]]:
        report.omml(x)
    assert r["answer"] and c.post("/api/ss", json=b).status_code == 200


def test_tf_conversion_api():
    r = c.post("/api/ss/from-tf", json={"system": {"expr": "K/(s(s+30))", "params": {"K": 400}}}).json()
    t = c.post("/api/ss/to-tf", json=r).json()
    assert t == {"num": "400", "den": "1, 30, 0"}

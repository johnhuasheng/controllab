import math

import control as ct
import numpy as np
import pytest

from app.core import compensator as C
from app.core import pid, routh
from app.core import poly as P
from app.core.errors import ControlLabError
from app.core.system import System, stability


@pytest.mark.parametrize("p", ["s^3+6s^2+11s+6", "1,2,3,4,5", "s^4+2s^3+s^2+2s+1", "s^6+2s^5+8s^4+12s^3+20s^2+16s+16",
                               "s^5+2s^4+24s^3+48s^2-25s-50", "s^3-3s+2", "s^4-1", "s^4+4", "s^5+s^4+2s^3+2s^2+3s+5", "s^2+4", "s^3+s"])
def test_rhp_count(p):
    r = routh.analyze(p)
    assert r["changes"] == r["stability"]["rhp"]


def test_random_rhp():
    rng = np.random.default_rng(3)
    for _ in range(80):
        c = rng.integers(-2, 9, int(rng.integers(2, 8)))
        c[0] = 1
        r = routh.analyze(",".join(map(str, c)))
        assert r["changes"] == r["stability"]["rhp"], c


def test_ranges():
    r = routh.analyze("s^3+6s^2+11s+6+K")["range"]["ranges"]
    assert [x["latex"] for x in r] == ["-6<K<60"] and r[0]["hi_w"] == pytest.approx(math.sqrt(11))
    r = routh.analyze("s^4+s^3+2s^2+2s+K")["range"]["ranges"]
    assert r == []
    r = routh.analyze("s^3+3s^2+2s+K")["range"]["ranges"]
    assert (r[0]["lo"], r[0]["hi"]) == (0, 6)


def test_region():
    g = routh.region2d("s^3+(K+1)s^2+K*s+T", {}, "K", "T", (0, 4), (0, 10), 21)
    for i, T in enumerate(g["y"]):
        for j, K in enumerate(g["x"]):
            m = K * (K + 1) - T
            if min(abs(m), T, K) > 1e-3:
                assert (g["max_re"][i, j] < 0) == (m > 0 and T > 0)


C0 = dict(kp=2.0, ki=0.5, kd=0.3, n=50)


def test_pid_linear_vs_control():
    s = System.of("1/(s(0.5s+1)(0.1s+1))")
    r = pid.simulate(s, C0, {"duration": 10})
    n, d = pid.controller_tf(**{k: C0[k] for k in ("kp", "ki", "kd")}, nf=50)
    G = ct.tf(P.fl(P.mul(n, s.gn)), P.fl(P.mul(d, s.gd)))
    _, y = ct.step_response(ct.feedback(G, 1), r["t"])
    assert np.max(np.abs(y - r["y"])) < 1e-6


def test_pid_saturation_converges():
    """饱和时与小步长 RK4 参考解对比。"""
    s = System.of("1/(s(0.5s+1))")
    o = dict(duration=6, saturation_on=True, umax=0.8, umin=-0.8, antiwindup="back", tt=0.7)
    r = pid.simulate(s, C0, o)
    h, x1, x2, I, xd = 2e-4, 0.0, 0.0, 0.0, 0.0
    z = np.zeros(4)

    def f(z):
        x1, v1, I, xd = z
        e = 1 - x1
        v = C0["kp"] * e + I + C0["kd"] * 50 * (e - xd)
        u = min(0.8, max(-0.8, v))
        return np.array([v1, (u - v1) / 0.5, C0["ki"] * e + (u - v) / 0.7, 50 * (e - xd)])

    ys = [0.0]
    for _ in range(int(6 / h)):
        a = f(z); b = f(z + h / 2 * a); c = f(z + h / 2 * b); d = f(z + h * c)
        z = z + h / 6 * (a + 2 * b + 2 * c + d)
        ys.append(z[0])
    ref = np.interp(r["t"], np.arange(len(ys)) * h, ys)
    assert np.max(np.abs(ref - r["y"])) < 2e-4
    assert r["u"].max() <= 0.8 and r["u"].min() >= -0.8


def test_antiwindup_reduces_overshoot():
    s = System.of("1/(s+1)")
    c = dict(kp=2.0, ki=3.0, kd=0.0, n=100)
    o = dict(duration=12, saturation_on=True, umax=1.2, umin=-1.2)
    os_ = {a: pid.metrics(pid.simulate(s, c, {**o, "antiwindup": a}), o, 0.02)["overshoot"] for a in ("none", "back", "clamp")}
    assert os_["back"] < os_["none"] and os_["clamp"] < os_["none"]


def test_integral_removes_disturbance():
    s = System.of("1/(s+1)")
    o = dict(duration=30, disturbance_on=True, disturbance=0.5, disturbance_time=10)
    p = pid.metrics(pid.simulate(s, dict(kp=4.0, ki=0.0, kd=0.0, n=100), o), o, 0.02)
    i = pid.metrics(pid.simulate(s, dict(kp=4.0, ki=4.0, kd=0.0, n=100), o), o, 0.02)
    assert p["ess"] == pytest.approx(1 - 4.5 / 5, abs=1e-6) and abs(i["ess"]) < 1e-5


def test_noise_reproducible():
    s = System.of("1/(s+1)")
    o = dict(duration=5, noise_on=True, noise=0.05, seed=3)
    assert np.array_equal(pid.simulate(s, C0, o)["y"], pid.simulate(s, C0, o)["y"])


def test_zn():
    r = pid.tune_zn(System.of("1/((s+1)(s+2)(s+3))"))
    assert r["Ku"] == pytest.approx(60) and r["Tu"] == pytest.approx(2 * math.pi / math.sqrt(11))
    with pytest.raises(ControlLabError):
        pid.tune_zn(System.of("1/(s+1)"))


def test_reaction_curve():
    """1/(s+1)^4 的拐点在 t=3，最大斜率 27e^-3/6；积分对象的渐近线滞后等于各时间常数之和。"""
    q = pid.reaction_curve(System.of("1/(s+1)^4"))
    R = 27 * math.exp(-3) / 6
    yi = 1 - math.exp(-3) * (1 + 3 + 4.5 + 4.5)
    assert q["ti"] == pytest.approx(3, abs=1e-4) and q["R"] == pytest.approx(R, rel=1e-6) and q["L"] == pytest.approx(3 - yi / R, rel=1e-5)
    q = pid.reaction_curve(System.of("4/(s(2s+1)(s+2))"))
    assert q["integrating"] and q["R"] == pytest.approx(2) and q["L"] == pytest.approx(2.5)
    v = pid.tune_reaction(System.of("4/(s(2s+1)(s+2))"))["PID"]
    assert v["kp"] == pytest.approx(1.2 / 5) and v["ki"] == pytest.approx(v["kp"] / 5) and v["kd"] == pytest.approx(v["kp"] * 1.25)
    v = pid.tune_reaction(System.of("1/(s+1)^4"), "cc")
    assert set("P PI PD PID".split()) <= set(v)
    # Cohen-Coon 对该四阶对象过于激进，PI 参数使闭环不稳定（劳斯表可手算验证），必须如实标出
    assert v["PI"]["kp"] == pytest.approx(2.9, abs=0.02) and v["PI"]["stable"] is False
    assert stability(pid.closed_char(System.of("1/(s+1)^4"), {**v["PI"], "n": 100}))["state"] == "unstable"
    assert all(pid.tune_reaction(System.of("1/(s+1)^4"))[k]["stable"] for k in ("P", "PI", "PID"))
    for e in ("1/(s+1)", "1/(s^2+0.2s+1)", "1/(s-1)", "1/s^2", "-1/(s+1)^3", "s/(s+1)"):
        with pytest.raises(ControlLabError):
            pid.tune_reaction(System.of(e))


@pytest.mark.parametrize("m", ["zn", "rc", "cc", "itae"])
@pytest.mark.parametrize("e", ["2/((s+1)(2s+1)(0.5s+1))", "1/(s(s+1)(s+5))", "1/(s+1)"])
@pytest.mark.parametrize("k", [{"kp": 2}, {"kp": 2, "ki": 1}, {"kp": 2, "kd": 1}, {"kp": 2, "ki": 1, "kd": 1}])
def test_tuning_steps(m, e, k):
    from app import report
    from app.teach import engine
    r = engine.solve("pid", {"system": {"expr": e}, "pid": {"tune": m, "c": {"kp": 0, "ki": 0, "kd": 0, "n": 100, **k}}})
    assert r["sections"][0]["title"].startswith("参数整定")
    for s in r["sections"]:
        for t in s["steps"]:
            t["latex"] and report.omml(t["latex"])


def test_lead_textbook():
    """胡寿松例：G0=K/[s(s+1)]，ess≤0.1，ωc≥4.4，γ≥45°，h≥10dB → a≈4，T≈0.114。"""
    r = C.design(System.of("1/(s(s+1))"), dict(method="lead", pm=45, wc=4.4, gm_db=10, error_kind="ess_ramp", error_value=0.1))
    assert r["params"]["a"] == pytest.approx(3.94, abs=0.05) and r["params"]["T"] == pytest.approx(0.114, abs=1e-3)
    assert all(c["ok"] for c in r["checks"])


def test_lag_and_laglead():
    r = C.design(System.of("K/(s(0.1s+1)(0.2s+1))", K=30), dict(method="lag", pm=40, wc=2.3, gm_db=10, error_kind="Kv", error_value=30))
    assert all(c["ok"] for c in r["checks"])
    r = C.design(System.of("180/(s(s/6+1)(s/2+1))"), dict(method="laglead", pm=45, wc=3.5, error_kind="Kv", error_value=180))
    assert all(c["ok"] for c in r["checks"])


@pytest.mark.parametrize("e,spec", [
    ("30/(s(0.1s+1)(0.2s+1))", dict(method="lead", pm=75)),
    ("10/((s+1)(s+2))", dict(method="lead", pm=45, error_kind="ess_ramp", error_value=0.1)),
    ("100/(s^2)", dict(method="lag", pm=45))])
def test_infeasible_explained(e, spec):
    with pytest.raises(C.Infeasible) as x:
        C.design(System.of(e), spec)
    assert len(x.value.message) > 10


def test_compensation_not_needed_is_not_reported_as_failure():
    from fastapi.testclient import TestClient

    from app.main import app
    c = TestClient(app, base_url="http://127.0.0.1")
    b = {"system": {"mode": "expr", "expr": "K/(s*(s+30))", "h": "1", "params": {"K": 400}}}
    d = str(c.post("/api/teach/comp", json={**b, "comp": {"method": "lead", "pm": 45}}).json())
    assert "无需此校正" in d and "无法" not in d
    d = str(c.post("/api/teach/comp", json={**b, "comp": {"method": "lead", "pm": 45, "error_kind": "Ka", "error_value": 10}}).json())
    assert "在给定校正方式下指标无法实现" in d

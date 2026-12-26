"""按阻尼比、按相位裕度反求增益。"""
import math

import numpy as np
import pytest
from fastapi.testclient import TestClient

from app.core import freq as Q
from app.core import poly as P
from app.core import rlocus as R
from app.core.errors import ControlLabError
from app.core.system import System
from app.main import app
from app.teach import engine

SYS = ["K/[s(s+30)]", "K/[(s+1)(s+2)(s+3)]", "K(s+2)/[s(s+1)(s^2+4s+8)]", "K(s+1)/(s(s-1)(s^2+4s+16))", "K/(s(s+1)(0.05s+1))"]


def test_damping_hand_calculation():
    # 手算：s=ωn∠120°，虚部 -6ωn²+11ωn=0，得 ωn=11/6；实部 K=-(ωn³-3ωn²-5.5ωn+6)
    w = 11 / 6
    (q,) = R.at_damping(R.build(System.of("K/[(s+1)(s+2)(s+3)]")), 0.5)
    assert q["wn"] == pytest.approx(w) and q["K"] == pytest.approx(-(w**3 - 3 * w**2 - 5.5 * w + 6))
    (q,) = R.at_damping(R.build(System.of("K/[s(s+30)]")), 0.75)
    assert q["K"] == pytest.approx(400) and q["ratio"] is None and q["stable"]


@pytest.mark.parametrize("e", SYS)
@pytest.mark.parametrize("z", [0.1, 0.35, 0.707, 0.95])
def test_damping_roots_lie_on_line(e, z):
    L = R.build(System.of(e))
    for q in R.at_damping(L, z):
        rs = np.roots(P.fl(L.char(P.frac(q["K"]))))
        r = rs[np.argmin(np.abs(rs - complex(q["re"], q["im"])))]
        assert abs(r - complex(q["re"], q["im"])) < 1e-6 * q["wn"]
        assert -r.real / abs(r) == pytest.approx(z, abs=1e-6)
        assert q["stable"] == bool((rs.real < 0).all())


@pytest.mark.parametrize("e", SYS[:3])
def test_damping_finds_every_intersection(e):
    """与逐点扫描根轨迹得到的穿越次数一致。"""
    L, z = R.build(System.of(e)), 0.45
    n = 0
    br = R.branches(L)
    for b in br["roots"].T:
        g = np.where((b.imag > 1e-9) & (np.abs(b) > 1e-9), -b.real / np.maximum(np.abs(b), 1e-12) - z, np.nan)
        n += int(np.sum(g[1:] * g[:-1] < 0))
    assert len(R.at_damping(L, z)) == n > 0


def test_damping_ignores_open_loop_pole_on_line():
    # s²+4s+16 的极点恰在 ζ=0.5 线上，K=0 不是解
    r = R.at_damping(R.build(System.of("K(s+1)/(s(s-1)(s^2+4s+16))")), 0.5)
    assert len(r) == 1 and r[0]["K"] > 1


def test_damping_invalid_and_degenerate():
    L = R.build(System.of("K/[s(s+30)]"))
    for z in (0, 1, -0.2, 1.5):
        with pytest.raises(ControlLabError):
            R.at_damping(L, z)
    with pytest.raises(ControlLabError, match="本身就是根轨迹"):
        R.at_damping(R.build(System.of("-K/s^3")), 0.5)


@pytest.mark.parametrize("e", ["K/[s(s+30)]", "K/[(s+1)(s+2)(s+3)]", "K(s+2)/[s(s+1)(s^2+4s+8)]", "K(0.4s+1)/[s^2(0.05s+1)]"])
@pytest.mark.parametrize("pm", [20, 45])
def test_gain_for_pm_reaches_target(e, pm):
    s = System.of(e)
    r = Q.gain_for_pm(*s.loop, pm)["solutions"]
    assert r and Q.gain_param(s) == "K"
    mg = Q.margins(*System.of(e, K=r[0]["mult"]).loop)
    assert r[0]["exact"] and mg["pm"] == pytest.approx(pm, abs=1e-6) and mg["wc"] == pytest.approx(r[0]["wc"])


def test_gain_for_pm_unreachable():
    assert Q.gain_for_pm(*System.of("K/s^2").loop, 45)["solutions"] == []


def test_gain_param_requires_pure_gain():
    assert Q.gain_param(System.of("(K+2)/(s(s+1))")) is None
    assert Q.gain_param(System.of("10/(s(s+a))")) is None
    assert Q.gain_param(System.of("5/(s(s+1))")) is None
    assert Q.gain_param(System.of("2K/(s(s+a))", K=3, a=2)) == "K"


def test_api_and_teaching():
    c = TestClient(app)
    s = {"mode": "expr", "expr": "K/[(s+1)(s+2)(s+3)]", "h": "1", "params": {"K": 5}}
    d = c.post("/api/rlocus/damping", json={"system": s, "zeta": 0.5}).json()
    assert d["overshoot"] == pytest.approx(100 * math.exp(-math.pi / math.sqrt(3))) and d["points"][0]["K"] == pytest.approx(8.00463, abs=1e-4)
    g = c.post("/api/bode/gain", json={"system": s, "pm": 45}).json()
    assert g["param"] == "K" and g["value"] == 5
    assert c.post("/api/bode/gain", json={"system": s, "pm": 200}).status_code == 422
    r = engine.solve("rlocus", {"system": s, "rlocus": {"zeta": 0.5}})
    assert any("8.005" in a for a in r["answer"])
    r = engine.solve("bode", {"system": s, "bode": {"pm": 45}})
    assert any("45^" in a and "倍" in a for a in r["answer"])
    base = engine.solve("bode", {"system": s, "bode": {"pm": None}})
    assert not any("倍，此时" in a for a in base["answer"])


def test_new_steps_export_to_word():
    from app import report

    s = {"mode": "expr", "expr": "K/[(s+1)(s+2)(s+3)]", "h": "1", "params": {"K": 5}}
    for m, extra in (("rlocus", {"rlocus": {"zeta": 0.5}}), ("bode", {"bode": {"pm": 45}})):
        r = engine.solve(m, {"system": s, **extra})
        for x in [f["latex"] for f in r["formulas"]] + [t["latex"] for q in r["sections"] for t in q["steps"] if t["latex"]]:
            report.omml(x)
        assert len(report.build({"title": "实验报告", "solution": r})) > 5000

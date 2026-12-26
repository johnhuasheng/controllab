"""离散系统模块。"""
import numpy as np
import pytest
from fastapi.testclient import TestClient

from app import report
from app.core import dz as C
from app.core import poly as P
from app.core.errors import ControlLabError
from app.main import app
from app.teach import engine

c = TestClient(app)


def L(expr, T, h="1", params=None, **q):
    return C.Loop({"T": T, **q}, {"expr": expr, "h": h, "params": params or {}})


def test_textbook_case():
    l = L("K/(s(s+1))", 1, params={"K": 1})
    e = np.exp(-1)
    assert np.allclose(P.fl(l.G[0]), [e, 1 - 2 * e]) and np.allclose(P.fl(l.G[1]), [1, -1 - e, e])
    r = l.gain_range()["ranges"]
    assert len(r) == 1 and r[0]["lo"] == 0 and r[0]["hi"] == pytest.approx((1 - e) / (1 - 2 * e), rel=1e-9)
    assert l.constants()["type"] == 1 and l.ess("ramp", 2) == pytest.approx(2)
    assert np.allclose(l.simulate({})["c"][:5], [0, 0.36788, 1, 1.39958, 1.39958], atol=1e-5)


@pytest.mark.parametrize("num,den,T", [([10], [1, 2, 10], 0.2), ([1, 3], [1, 6, 11, 6], 0.3), ([2, 1], [1, 1], 0.5), ([4], [1, 4, 4, 0], 0.1)])
def test_zoh_matches_scipy(num, den, T):
    from scipy.signal import cont2discrete
    t = lambda p: "(" + "+".join(f"{a}*s^{len(p) - 1 - i}" for i, a in enumerate(p)) + ")"
    l = L(t(num) + "/" + t(den), T)
    n, d, _ = cont2discrete((num, den), T, "zoh")
    for z in (1.7, -0.3 + 1.1j):
        assert P.val(l.G[0], z) / P.val(l.G[1], z) == pytest.approx(np.polyval(n[0], z) / np.polyval(d, z), rel=1e-7)


def test_locus():
    l = L("K/(s(s+1))", 1, params={"K": 1})
    r = l.locus()
    e = np.exp(-1)
    lim = (1 - e) / (1 - 2 * e)
    # 第二个交点：D(-1)=0，该分支由圆外回到圆内，趋向零点 -0.718
    back = 2 * (1 + e) / (3 * e - 1)
    assert r["name"] == "K" and [q["K"] for q in r["cross"]] == [pytest.approx(lim, rel=1e-6), pytest.approx(back, rel=1e-6)]
    assert abs(complex(r["cross"][0]["re"], r["cross"][0]["im"])) == pytest.approx(1, abs=1e-6)
    for i in (5, 100, -1):  # 轨迹上的点满足特征方程
        k, R = r["K"][i], r["roots"][i]
        a, b = P.fl(r["L"].A), P.fl(r["L"].B)
        for z in R:
            assert abs(np.polyval(a, z) + k * np.polyval(b, z)) < 1e-6 * max(1, k * abs(z) ** 2)
    # 分离点与汇合点：K=-A/B 的极值
    d = [b["re"] for b in r["breakaway"]]
    assert len(d) == 2 and d[0] == pytest.approx(0.6479, abs=2e-3)
    g = C.Loop({"source": "gz", "gz": "0.5/((z-0.5)(z-0.2))", "T": 1})
    assert g.locus()["name"] == "K*"
    # |z|=1 的复根：积为 0.1+0.5K*=1
    assert g.locus()["cross"][0]["K"] == pytest.approx(1.8)


def test_ideal_sampler():
    l = L("1/(s+2)", 0.5, hold="none")
    assert np.allclose(P.fl(l.G[0]), [1, 0]) and np.allclose(P.fl(l.G[1]), [1, -np.exp(-1)])
    with pytest.raises(ControlLabError):
        L("(s+1)/(s+2)", 0.5, hold="none")


@pytest.mark.parametrize("hold", ["zoh", "none"])
def test_between_samples_against_ode(hold):
    """采样间输出与逐段数值积分一致，采样时刻与差分方程一致。"""
    from scipy.integrate import solve_ivp
    l = L("10/(s^2+2s+10)", 0.2, h="1/(0.1s+1)", hold=hold)
    s = l.simulate({"N": 15})
    m = (len(s["t"]) - 1) // 15
    assert np.allclose(s["y"][::m], s["c"], atol=1e-9)
    p, x, r = l.plant, np.zeros(3), []
    for k in range(15):
        if hold == "none":
            e = (1 - p.Cb @ x) / (1 + p.Cb @ p.B)
            x = x + p.B * e
            f = lambda t, v: p.A @ v
        else:
            e = 1 - p.Cb @ x
            f = lambda t, v, e=e: p.A @ v + p.B * e
        q = solve_ivp(f, (0, 0.2), x, t_eval=np.linspace(0, 0.2, m + 1), rtol=1e-10, atol=1e-12)
        r += list(p.Cy @ q.y[:, :-1])
        x = q.y[:, -1]
    assert np.allclose(s["y"][:-1], r, atol=1e-6)


def test_direct_gz_and_marginal():
    l = L("", 0.1, source="gz", gz="K(z+0.5)/((z-1)(z-0.3))", params=None)
    l = C.Loop({"source": "gz", "T": 0.1, "gz": "K(z+0.5)/((z-1)(z-0.3))", "params": {"K": 1.4}})
    assert C.stability(l.char)["state"] == "marginal" and l.gain_range()["ranges"][0]["hi"] == pytest.approx(1.4)
    a = C.Loop({"source": "gz", "T": 1, "gz": "0.5z^-1/(1-0.5z^-1)"})
    assert P.fl(a.G[0]).tolist() == [0.5] and P.fl(a.G[1]).tolist() == [1, -0.5]
    for bad in ("1/(s+1)", "z^2/(z+1)", "0"):
        with pytest.raises(ControlLabError):
            C.Loop({"source": "gz", "T": 1, "gz": bad})


def test_w_and_jury_agree_with_roots():
    from app.core import routh
    rng = np.random.default_rng(3)
    for _ in range(40):
        p = P.poly([1] + [round(float(v), 3) for v in rng.uniform(-1.2, 1.2, 3)])
        n = sum(abs(r) > 1 for r in P.roots(p))
        w = C.w_poly([C.rat(v) for v in p])
        if w[0] == 0:
            continue
        assert routh.sign_changes(routh.first_col(routh.build_table(tuple(w))))[0] == n
        rows = C.jury(p)
        ok = P.val(p, 1.0) > 0 and -P.val(p, -1.0) > 0 and abs(rows[0][0]) < rows[0][-1] and all(abs(r[0]) > abs(r[-1]) for r in rows[1:])
        assert ok == (n == 0)


def test_sampling_period_limit():
    l = L("10/(s(s+2))", 0.5)
    t = l.t_limit()
    assert C.stability(l.char)["state"] == "unstable"
    assert C.stability(L("10/(s(s+2))", t * 0.999).char)["state"] == "stable" and C.stability(L("10/(s(s+2))", t * 1.001).char)["state"] == "unstable"


def test_series_formula_matches_recursion():
    r = engine.solve("dz", {"dz": {"T": 1}, "system": {"expr": "1/(s(s+1))"}})
    f = [t["latex"] for t in r["sections"][-1]["steps"]][-1]
    assert "c(kT)=1+1.0226(0.79506)^k" in f


@pytest.mark.parametrize("y,q", [
    ({"expr": "10/(s^2+2s+10)", "h": "1/(0.1s+1)"}, {"T": 0.2, "input": "ramp"}), ({"expr": "K/s^2", "params": {"K": 1}}, {"T": 0.5}),
    ({"expr": "K/(s(s+1)(s+2))", "params": {"K": 1}}, {"T": 0.5, "hold": "none", "amplitude": 3}), ({"expr": "2/(s+1)^4"}, {"T": 0.3, "input": "parabola"}),
    ({}, {"source": "gz", "gz": "1/(z-1)", "T": 1}), ({"expr": "1/(s^2+4)"}, {"T": 0.3}),
])
def test_teaching_and_api(y, q):
    r = engine.solve("dz", {"dz": q, "system": y})
    for x in [f["latex"] for f in r["formulas"]] + [t["latex"] for g in r["sections"] for t in g["steps"] if t["latex"]]:
        report.omml(x)
    j = c.post("/api/dz", json={"dz": q, "system": y})
    assert j.status_code == 200 and j.json()["stability"]["state"]


def test_stiff_plant_does_not_fail():
    """离散化后系数相差很多个数量级时，稳定范围与根轨迹仍应给出结果。"""
    for e, h, T in (("10*(s+1)s/((s-0.1)(0.5s+10)(0.5s-10)(2s+0.5))", "1", 1), ("2/((0.5s+3)(0.1s-1)(0.5s-2))", "1/(0.1s+1)", 2), ("K/((0.5s+3)(0.1s-1)(0.5s-2))", "1/(0.1s+1)", 2)):
        r = c.post("/api/dz", json={"dz": {"T": T}, "system": {"expr": e, "h": h, "params": {"K": 2}}})
        assert r.status_code == 200 and r.json()["locus"]["branches"]


def test_locus_crossings_match_routh_range():
    for e in ("K/(s(s+1))", "K(s+3)/(s(s+1)(s+5))", "K/((s+1)(s+2)(s+4))"):
        for T in (0.1, 0.5, 1.5):
            l = L(e, T, params={"K": 1})
            hi = l.gain_range()["ranges"][0]["hi"]
            assert min(abs(q["K"] / hi - 1) for q in l.locus()["cross"]) < 1e-6

"""信号流图模块。"""
import random

import pytest
import sympy as sp
from fastapi.testclient import TestClient

from app import report
from app.core import sfg as C
from app.core.errors import ControlLabError
from app.main import app
from app.teach import engine

c = TestClient(app)


def E(t):
    return [dict(zip("abg", x.split(","))) for x in t.split()]


def graph(t, a="R", b="C"):
    return C.Graph(C.parse_edges(E(t)), a, b)


def same(x, y):
    return sp.cancel(sp.together(x - sp.sympify(y))) == 0


def test_textbook_nontouching():
    g = graph("R,x1,1 x1,x2,G1 x2,x3,G2 x3,x4,G3 x4,C,1 x2,x1,-H1 x4,x3,-H2 x1,x4,G4")
    m = g.mason()
    assert len(g.paths) == 2 and len(g.loops) == 2 and g.groups == [[(0, 1)]]
    assert same(m["T"], "(G1*G2*G3+G4)/(1+G1*H1+G3*H2+G1*G3*H1*H2)")


def test_cofactor():
    """与通路不接触的回路保留在余子式中。"""
    g = graph("R,C,G1 R,a,1 a,b,G2 b,a,-H1 b,C,1")
    m = g.mason()
    assert [sp.simplify(k) for k in m["dk"]] == [1 + sp.Symbol("G2") * sp.Symbol("H1"), 1]


def test_three_nontouching_loops():
    g = graph("R,a,1 a,b,1 b,c,1 c,C,1 a,a,L1 b,b,L2 c,c,L3")
    assert [len(x) for x in g.groups] == [3, 1]
    assert same(g.mason()["T"], "1/((1-L1)*(1-L2)*(1-L3))")


def test_random_graphs_match_elimination():
    """随机结构的信号流图：梅森公式与节点方程消元一致。"""
    r = random.Random(7)
    for k in range(25):
        n = r.randint(3, 6)
        vs = [f"x{i}" for i in range(n)]
        es = ["R,x0,1", f"x{n - 1},C,1"] + [f"x{i},x{i + 1},G{i}" for i in range(n - 1)]
        for j in range(r.randint(1, 5)):
            es.append(f"{r.choice(vs)},{r.choice(vs)},a{j}")
        g = graph(" ".join(es))
        assert same(g.mason()["T"], g.solve()), es


def test_definitions():
    g = graph("R,E,1 E,C,G1 C,E,-H1")
    r = C.substitute(g.mason()["T"], C.parse_defs("G1 = K*G2; G2=1/(s+1)\nH1=0.5"))
    assert same(r.n.as_expr() / r.d.as_expr(), "2*K/(2*s+2+K)")
    for bad in ("G1", "G1=G2;G2=G1", "s=2", "G1=1/(0)", "Gr=1"):
        with pytest.raises(ControlLabError):
            C.parse_defs(bad)


@pytest.mark.parametrize("t,a,b", [("R,C,1", "R", "R"), ("R,C,1", "R", "X"), ("R,C,1 C,R,1", "R", "C"), ("R,C,0", "R", "C"), ("R,C,G(", "R", "C"), ("R,2x,1", "R", "C"), ("R,C,1 C,C,1", "R", "C")])
def test_bad_graphs(t, a, b):
    r = c.post("/api/sfg", json={"edges": E(t), "src": a, "dst": b, "defs": ""})
    assert r.status_code == 422 and r.json()["error"]


def test_api_step_response():
    j = c.post("/api/sfg", json={"edges": E("R,E,1 E,C,G1 C,E,-1"), "src": "R", "dst": "C", "defs": "G1=K/s", "params": {"K": 2}}).json()
    assert j["names"] == ["K"] and j["stability"]["state"] == "stable" and j["poles"][0]["re"] == -2
    assert j["step"]["y"][-1] == pytest.approx(1, abs=1e-2)
    t = c.post("/api/tf/analyze", json={"system": {"expr": j["expr"], "params": {"K": 2}}}).json()
    assert t["latex"] == r"\frac{K}{s+K}"


@pytest.mark.parametrize("q", [
    {"edges": E("R,E,1 E,C,K/(s(s+2)) C,E,-1"), "src": "R", "dst": "C"}, {"edges": E("R,C,G1 R,C,G2 C,C,-0.5"), "src": "R", "dst": "C"},
    {"edges": E("R,A,1 C,B,1"), "src": "R", "dst": "C"}, {"edges": E("R,a,1 a,b,1 b,c,1 c,C,1 a,a,L1 b,b,L2 c,c,L3"), "src": "R", "dst": "C", "defs": "L1=0.5"},
])
def test_teaching_exports(q):
    r = engine.solve("sfg", {"sfg": q})
    assert not any("请检查" in t["text"] for g in r["sections"] for t in g["steps"])
    for x in [f["latex"] for f in r["formulas"]] + [t["latex"] for g in r["sections"] for t in g["steps"] if t["latex"]]:
        report.omml(x)
    assert c.post("/api/sfg", json=q).status_code == 200

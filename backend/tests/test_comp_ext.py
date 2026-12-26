"""截止频率要求下的增益联合设计与两级超前校正，用频率特性直接复核。"""
import cmath
import math

import pytest
from fastapi.testclient import TestClient

from app.core import compensator as C
from app.core import poly as P
from app.core.system import System
from app.main import app
from app.teach import comp as teach

CASES = [  # 对象、K、方式、γ、ωc、期望方式、期望级数
    ("K/[s(s+25)]", 1, "lead", 45, 2, "gain", None),
    ("K/[(s+1)(s+1)(s+25)]", 5, "auto", 45, 2, "gain", None),
    ("K/[s(s+1)]", 1, "lead", 50, 5, "lead", 1),
    ("K/[s(s+4)(s+0.5)]", 5, "auto", 60, 2, "lead", 2),
    ("K/(s(0.1s+1)(0.2s+1))", 30, "lead", 40, None, "lead", 2),
    ("K/[s*s*(s+1)]", 1, "lead", 30, None, "lead", 2),
]


@pytest.mark.parametrize("e,k,m,pm,wc,method,stages", CASES)
def test_design(e, k, m, pm, wc, method, stages):
    s = System.from_spec({"mode": "expr", "expr": e, "h": "1", "params": {"K": k}})
    spec = {"method": m, "pm": pm, "wc": wc}
    r = C.design(s, spec)
    assert r["method"] == method and r["params"].get("stages") == stages
    a = r["after"]
    g = complex(P.val(r["n1"], 1j * a["wc"])) / complex(P.val(r["d1"], 1j * a["wc"]))
    assert abs(g) == pytest.approx(1, abs=1e-6)
    ph = math.degrees(cmath.phase(g))
    assert (180 + ph) % 360 == pytest.approx(a["pm"], abs=1e-3) and a["pm"] >= pm - 0.05
    if wc:
        assert a["wc"] == pytest.approx(wc, rel=2e-3)
    assert a["state"]["state"] == "stable" and all(c["ok"] for c in r["checks"])
    t = teach.solve(s, spec)
    assert t["answer"] and t["pitfalls"]


def test_free_gain_respects_error_spec():
    """降低增益会破坏稳态要求时必须判为不可行。"""
    s = System.from_spec({"mode": "expr", "expr": "K/[s(s+2)(s+4)]", "h": "1", "params": {"K": 5}})
    with pytest.raises(C.Infeasible):
        C.design(s, {"method": "lead", "pm": 45, "wc": 3, "error_kind": "Kv", "error_value": 5})


def test_plant_expr_for_all_input_modes():
    api = TestClient(app)
    for sysd in ({"mode": "coeff", "num": "K", "den": "1, 30, 0", "h": "1", "params": {"K": 400}},
                 {"mode": "zpk", "zeros": "", "poles": "0, -1+2j, -1-2j", "gain": "K", "h": "1", "params": {"K": 4}}):
        r = api.post("/api/comp", json={"system": sysd, "spec": {"method": "lead", "pm": 75}}).json()
        a = api.post("/api/tf/analyze", json={"system": {"mode": "expr", "expr": r["gExpr"], "h": "1", "params": sysd["params"]}}).json()
        b = api.post("/api/tf/analyze", json={"system": sysd}).json()
        assert a["closedPoles"] == b["closedPoles"]


def test_unstable_teaching_has_formula():
    t = TestClient(app).post("/api/teach/time", json={"system": {"mode": "expr", "expr": "K/(s-1)", "h": "1", "params": {"K": 0.5}}}).json()
    assert t["formulas"]

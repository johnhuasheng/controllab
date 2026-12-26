import io
import re

import pytest
from fastapi.testclient import TestClient

from app import examples, report
from app.main import app
from app.teach import engine

c = TestClient(app)
SYS = {"mode": "expr", "expr": "K/[s(s+30)]", "h": "1", "params": {"K": 400}}
IDS = [e["id"] for e in examples.EX]


def post(url, body, code=200):
    r = c.post(url, json=body)
    assert r.status_code == code, r.text
    return r.json()


def test_count_and_required():
    assert len(IDS) >= 30
    assert len({e["title"] for e in examples.EX}) == len(IDS)


@pytest.mark.parametrize("i", IDS)
def test_example_solution(i):
    d = c.get(f"/api/examples/{i}/solution").json()
    assert all(d[k] for k in ("title", "statement", "given", "asks", "formulas", "sections", "answer", "figures", "pitfalls")), d.keys()
    assert sum(len(s["steps"]) for s in d["sections"]) >= 4
    txt = str(d)
    assert "nan" not in txt.lower().replace("nance", "") and "zoo" not in txt and "None" not in str([d["answer"], d["given"]])
    # 每个公式都能转换为 Word 公式，且花括号配平
    for s in d["sections"]:
        for q in s["steps"]:
            for lx in [q["latex"]] + re.findall(r"\$([^$]+)\$", q["text"] or ""):
                if lx:
                    assert lx.replace(r"\{", "").count("{") == lx.replace(r"\}", "").count("}"), lx
                    report.omml(lx)


def test_example1_answers():
    d = examples.solution(1)
    a = "".join(d["answer"])
    assert "过阻尼" in a and "1.065" in a and "2.838" in a and "0.2667" in a


def test_example2_answers():
    a = "".join(examples.solution(2)["answer"])
    assert "0<K<60" in a and "3.317" in a


@pytest.mark.parametrize("m", ["tf", "time", "rlocus", "bode", "nyquist", "routh", "pid", "comp", "lab"])
def test_teach_all_modules(m):
    p = examples.deep(examples.DEFAULT, {"system": SYS, "lab": {"ctrl": examples.LAB_CTRL}})
    d = post(f"/api/teach/{m}", p)
    assert d["sections"] and d["answer"] and d["pitfalls"] and d["formulas"]


@pytest.mark.parametrize("e", ["1/s", "5", "s/(s+1)", "1/(s^2+1)", "(s-1)/(s+2)^3", "1/s^3", "-2/(s+1)", "10(s+1)/(s^2(s^2+s+4))", "1/((s-1)(s^2+4))"])
def test_modules_robust(e):
    """各种特殊系统：要么给出结果，要么给出可读错误，不允许 500。"""
    s = {"mode": "expr", "expr": e, "h": "1", "params": {}}
    p = examples.deep(examples.DEFAULT, {"system": s})
    for url, b in [("/api/tf/analyze", {"system": s}), ("/api/time", {"systems": [{"system": s}], "options": {}}), ("/api/rlocus", {"system": s}), ("/api/rlocus/at", {"system": s, "K": 2}),
                   ("/api/bode", {"system": s}), ("/api/bode", {"system": s, "target": "closed"}), ("/api/nyquist", {"system": s}), ("/api/pid/simulate", {"system": s, "runs": [{"c": {"kp": 1, "ki": 1, "kd": 0.1}}]}),
                   ("/api/pid/tune", {"system": s}), ("/api/comp", {"system": s, "spec": {"method": "lead", "pm": 45}})] + [
                       (f"/api/teach/{m}", examples.deep(p, {"time": {"input": k}})) for m in ("tf", "rlocus", "bode", "nyquist", "pid", "comp", "time") for k in (("step", "ramp", "impulse", "sine", "custom") if m == "time" else ("step",))]:
        r = c.post(url, json=b)
        assert r.status_code in (200, 422), (url, e, r.text)
        if r.status_code == 422:
            assert r.json()["error"]


def test_time_compare_and_custom():
    d = post("/api/time", {"systems": [{"name": "a", "system": SYS}, {"name": "b", "system": {**SYS, "params": {"K": 100}}}], "options": {"input": "step"}})
    assert len(d["items"]) == 2 and d["items"][0]["metrics"]["overshoot"] > 2
    post("/api/time", {"systems": [{"system": SYS}], "options": {"input": "custom", "expr": "sin(t)*u(t-1)"}})
    post("/api/time", {"systems": [{"system": SYS}], "options": {"input": "custom", "expr": "import os"}}, 422)


def test_storage_roundtrip():
    i = post("/api/projects", {"name": "测试项目", "data": {"a": 1}})["id"]
    assert c.get(f"/api/projects/{i}").json()["data"] == {"a": 1}
    assert post("/api/projects", {"name": "改名", "data": {"a": 2}, "id": i})["id"] == i
    c.delete(f"/api/projects/{i}")
    assert c.get(f"/api/projects/{i}").status_code == 422
    post("/api/systems/history", {"system": SYS})
    post("/api/systems/history", {"system": {**SYS, "params": {"K": 5}}})
    h = c.get("/api/systems/history").json()
    assert len(h) == 1 and h[0]["data"]["params"]["K"] == 5
    assert c.put("/api/autosave", json={"x": "中文"}).status_code == 200 and c.get("/api/autosave").json()["data"] == {"x": "中文"}


def test_cross_origin_blocked():
    assert c.get("/api/projects", headers={"origin": "https://evil.example"}).status_code == 403
    assert c.get("/api/projects", headers={"host": "evil.example"}).status_code == 403


def test_docx():
    from docx import Document
    r = c.post("/api/report/docx", json={"title": "实验报告", "solution": examples.solution(1), "metrics": [["超调量", "2.84%"]]})
    assert r.status_code == 200
    d = Document(io.BytesIO(r.content))
    assert "实验报告" in d.paragraphs[0].text and r.content.count(b"") > 0
    assert len(d.element.body.findall(".//{http://schemas.openxmlformats.org/officeDocument/2006/math}oMath")) > 30


def test_lab_lqr_and_reference():
    from app.core import lab
    r = lab.lqr("pendulum", {}, [10, 1, 100, 1], 0.1)
    assert max(p["re"] for p in r["poles"]) < 0
    K = r["K"]
    t, y = lab.reference("pendulum", {}, [0, 0, 0.2, 0], lambda t, x: -sum(a * b for a, b in zip(K, x)), 8, 200)
    assert abs(y[2, -1]) < 1e-3 and abs(y[0, -1]) < 2e-2

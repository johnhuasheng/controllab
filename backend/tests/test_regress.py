"""由浏览器实测发现的问题。"""
from fastapi.testclient import TestClient

from app.main import app

api = TestClient(app)


def test_irrational_routh_bound_in_pid_teaching():
    """稳定边界为无理数时，教学求解曾因类型转换崩溃。"""
    sysd = {"mode": "expr", "expr": "K/[s(s+30)]", "h": "1", "params": {"K": 400}}
    for c in ({"kp": 1, "ki": 2, "kd": 0.05, "n": 100}, {"kp": 0.7, "ki": 3.3, "kd": 0.13, "n": 37}, {"kp": 1, "ki": 0, "kd": 0.05, "n": 100}):
        r = api.post("/api/teach/pid", json={"system": sysd, "pid": {"c": c, "opt": {}}})
        assert r.status_code == 200, r.text


def test_char_from_system():
    r = api.post("/api/tf/char", json={"system": {"mode": "expr", "expr": "K/[s(s+1)(s+5)]", "h": "1/(s+a)", "params": {"K": 1, "a": 2}}}).json()
    t = r["closedCoeffs"]["text"]
    d = api.post("/api/routh", json={"text": t, "params": {"K": 1, "a": 2}})
    assert d.status_code == 200 and d.json()["n"] == 4


def test_history_snapshots():
    api.put("/api/autosave", json={"p": {"x": 1}, "name": "甲"})
    h = api.get("/api/history").json()
    assert h and api.get(f"/api/history/{h[0]['id']}").json()["data"]

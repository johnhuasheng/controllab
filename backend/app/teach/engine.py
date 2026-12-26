"""按模块名分派到对应的教学求解器。project 为前端的完整项目状态。"""
from __future__ import annotations

from ..core.errors import ControlLabError
from ..core.system import System
from . import comp, dz, freq, lab, nl, pid, rlocus, routh, sfg, ss, tf, timedomain


def solve(module: str, prj: dict) -> dict:
    if module == "routh":
        r = prj.get("routh") or {}
        return routh.solve(r.get("text", ""), r.get("params") or {}, r.get("free"))
    if module == "lab":
        return lab.solve(prj.get("lab") or {})
    if module == "ss":
        return ss.solve(prj.get("ss") or {})
    if module == "sfg":
        return sfg.solve(prj.get("sfg") or {})
    if module == "dz":
        return dz.solve(prj.get("dz") or {}, prj.get("system") or {})
    sys = System.from_spec(prj.get("system") or {})
    if module == "nl":
        return nl.solve(prj.get("nl") or {}, prj.get("system") or {})
    if module == "tf":
        return tf.solve(sys, {})
    if module == "time":
        return timedomain.solve(sys, prj.get("time") or {})
    if module == "rlocus":
        return rlocus.solve(sys, prj.get("rlocus") or {})
    if module == "bode":
        return freq.bode(sys, prj.get("bode") or {})
    if module == "nyquist":
        return freq.nyquist(sys, {})
    if module == "pid":
        p = prj.get("pid") or {}
        return pid.solve(sys, p.get("c") or {}, p.get("opt") or {}, p.get("tune") or "")
    if module == "comp":
        return comp.solve(sys, prj.get("comp") or {})
    raise ControlLabError(f"模块 {module} 没有教学解题内容")

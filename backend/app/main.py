"""ControlLab 后端入口。只监听本机，前端静态文件由同一进程托管。"""
from __future__ import annotations

import json
import logging
import math
from pathlib import Path
from typing import Any

import numpy as np
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from . import __version__, db, examples, report
from .core import compensator, fmt as F, dz, freq, lab, nl, pid, poly as P, rlocus, routh, sfg, ss, timeresp as T
from .core.errors import ControlLabError
from .core.system import System, precedence_hint, rf_latex, roots_info, stability
from .teach import engine

log = logging.getLogger("controllab")
app = FastAPI(title="ControlLab", version=__version__, docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"


def clean(x: Any):
    """numpy / inf / nan → 标准 JSON。无穷大用字符串 "inf" 表示。"""
    if isinstance(x, dict):
        return {k: clean(v) for k, v in x.items()}
    if isinstance(x, np.ndarray):
        if np.iscomplexobj(x):
            return {"re": clean(x.real), "im": clean(x.imag)}
        if x.dtype.kind == "f":
            v = x.ravel()
            if not np.isfinite(v).all():
                return _nan(np.array([float(f"{q:.8g}") if math.isfinite(q) else np.nan for q in v]).reshape(x.shape).tolist())
            return np.array(["%.8g" % q for q in v.tolist()], dtype=object).astype(float).reshape(x.shape).tolist()
        return x.tolist()
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (float, np.floating)):
        x = float(x)
        return x if math.isfinite(x) else None if math.isnan(x) else "inf" if x > 0 else "-inf"
    if isinstance(x, (np.integer, np.bool_)):
        return x.item()
    if isinstance(x, complex):
        return {"re": clean(x.real), "im": clean(x.imag)}
    return x


def _nan(v):
    if isinstance(v, list):
        return [_nan(i) for i in v]
    return None if v != v else v


def ok(d) -> Response:
    return Response(json.dumps(clean(d), ensure_ascii=False, separators=(",", ":")), media_type="application/json")


@app.exception_handler(ControlLabError)
async def _err(_: Request, e: ControlLabError):
    return JSONResponse({"error": e.message, "position": e.position}, 422)


@app.exception_handler(Exception)
async def _crash(_: Request, e: Exception):
    log.exception("未处理的异常")
    return JSONResponse({"error": f"计算过程出现内部错误：{type(e).__name__}。请检查输入或把 data/logs 中的日志反馈给开发者"}, 500)


@app.middleware("http")
async def local_only(req: Request, call):
    """拒绝跨站页面调用本机接口，防止 DNS 重绑定与 CSRF。"""
    host = (req.headers.get("host") or "").rsplit(":", 1)[0].strip("[]")
    org = req.headers.get("origin")
    if req.url.path.startswith("/api") and (host not in ("127.0.0.1", "localhost", "::1", "testserver") or (
            org and org.split("//")[-1].rsplit(":", 1)[0].strip("[]") not in ("127.0.0.1", "localhost", "::1"))):
        return JSONResponse({"error": "仅允许本机访问"}, 403)
    return await call(req)


def closed_or_open(s: System, loop: str):
    return s.closed if loop != "open" else (s.gn, s.gd)


@app.get("/api/health")
def health():
    return {"ok": True, "app": "ControlLab", "version": __version__}


@app.post("/api/tf/analyze")
def tf_analyze(b: dict):
    s = System.from_spec(b["system"])
    out = {"names": s.names, "latex": s.sym_latex(), "latexH": s.sym_latex("H"), "expanded": rf_latex(s.G, True), "hint": precedence_hint(s.source) if s.source else None}
    try:
        gn, gd, ch = s.gn, s.gd, s.char
    except ControlLabError as e:
        return ok({**out, "error": e.message})
    n, d = s.loop
    cl = s.closed
    ec = T.error_constants(s)
    _, _, g = P.gcd_cancel(gn, gd)
    out |= {"numeric": F.tf_latex(gn, gd, 6), "zpk": F.zpk_latex(gn, gd), "bode": F.bode_form(gn, gd), "loop": F.zpk_latex(n, d), "closed": F.tf_latex(*cl, 6), "closedZpk": F.zpk_latex(*cl),
            "error": None, "errorTf": F.tf_latex(*s.error_tf, 6), "charPoly": F.poly_num(ch, sig=6), "unity": s.unity, "proper": P.deg(gn) <= P.deg(gd),
            "num": [float(c) for c in gn], "den": [float(c) for c in gd], "openZeros": roots_info(n), "openPoles": roots_info(d), "closedZeros": roots_info(cl[0]), "closedPoles": roots_info(ch),
            "constants": ec, "rootGain": float(n[0] / d[0]), "stability": stability(ch), "openStability": stability(d), "cancel": F.poly_num(g) if P.deg(g) else None, "rlocusParams": rlocus.candidates(s)}
    return ok(out)


@app.post("/api/tf/char")
def tf_char(b: dict):
    """当前系统的闭环特征多项式（保留参数符号），供劳斯模块载入。"""
    import sympy as sp
    s = System.from_spec(b["system"])
    e = sp.Poly(sp.expand(s.G.d.as_expr() * s.H.d.as_expr() + s.G.n.as_expr() * s.H.n.as_expr()), P.S)
    n = e.degree()
    if n < 1:
        raise ControlLabError("当前系统的闭环特征方程不含 s")
    ts = []
    for i, c in enumerate(e.all_coeffs()):
        if c != 0:
            t = str(sp.nsimplify(c)).replace("**", "^").replace(" ", "")
            ts.append(f"({t})" + ("" if n == i else "*s" if n - i == 1 else f"*s^{n - i}"))
    return {"closedCoeffs": {"text": " + ".join(ts).replace("(1)*", "")}}


@app.post("/api/time")
def time_resp(b: dict):
    o = b.get("options") or {}
    res = []
    for it in b["systems"]:
        try:
            s = System.from_spec(it["system"])
            n, d = closed_or_open(s, it.get("loop", "closed"))
            res.append((it, s, n, d, T.analyze(n, d, o)))
        except ControlLabError as e:
            if len(b["systems"]) == 1 or it is b["systems"][0]:
                raise
            res.append((it, None, None, None, e.message))
    horizon = float(o.get("duration") or 0) or max(r[4]["T"] for r in res if r[1] is not None)
    if not 0 < horizon < 1e7:
        raise ControlLabError("仿真时长超出允许范围")
    out = []
    for it, s, n, d, r in res:
        if s is None:
            out.append({"name": it.get("name", ""), "error": r})
            continue
        t, u, y = T.curve(n, d, o, horizon)
        kind = o.get("input", "step")
        closed = it.get("loop", "closed") != "open"
        poles = roots_info(d)
        dp = None
        if r["stability"]["state"] == "stable" and P.deg(r["cancelled"][1]) > 2:
            q = T.dominant_pair(*r["cancelled"])
            dp = {"valid": q["valid"], "reason": q["reason"]}
        ess = T.steady_error(s, kind, float(o.get("amplitude", 1))) if closed else None
        if y.size and np.max(np.abs(y)) >= 1e149:
            y = np.where(np.abs(y) > 1e100, np.nan, y)
        out.append({"name": it.get("name", ""), "t": t, "r": u, "y": y, "metrics": r["metrics"], "theory": r["theory"], "stability": r["stability"], "warnings": r["warnings"],
                    "poles": poles, "dominant": dp, "ess": ess, "constants": T.error_constants(s) if closed else None, "band": r["band"], "steady": r["steady"], "closed": closed,
                    "tf": F.tf_latex(n, d, 5)})
    return ok({"T": horizon, "items": out})


@app.post("/api/rlocus")
def rlocus_full(b: dict):
    s = System.from_spec(b["system"])
    r = rlocus.analyze(s, b.get("param"))
    L, br = r["locus"], r["branches"]
    R = br["roots"]
    lim = 60 * br["view"]
    R = np.where(np.abs(R) > lim, np.nan + 0j, R)
    return ok({"param": L.param, "isGain": L.is_gain, "value": L.value, "lead": L.lead, "K": br["K"], "branches": [{"re": R[:, i].real, "im": R[:, i].imag} for i in range(R.shape[1])],
               "view": br["view"], "kmax": br["kmax"], "poles": roots_info(L.A), "zeros": roots_info(L.B), "asymptotes": r["asymptotes"], "segments": r["segments"], "breakaway": r["breakaway"],
               "angles": r["angles"], "crossings": r["crossings"], "ranges": r["ranges"], "candidates": r["candidates"], "charLatex": rf"({F.poly_num(L.A)})+{'K^*' if L.param == rlocus.K_AUX else F.sym_tex(L.param)}({F.poly_num(L.B)})=0"})


@app.post("/api/rlocus/at")
def rlocus_at(b: dict):
    s = System.from_spec(b["system"])
    k = float(b["K"])
    L = rlocus.build(s, b.get("param"))
    ch = L.char(P.frac(k))
    o = {"input": "step", "band": b.get("band", 0.02)}
    if L.param == rlocus.K_AUX:
        n, d = P.mul(P.scale(s.gn, k), s.hd), ch
    else:
        n, d = s.with_params(**{L.param: k}).closed
    out = {"K": k, "poles": roots_info(ch), "stability": stability(ch), "charPoly": F.poly_num(ch), "step": None}
    if P.deg(n) <= P.deg(d) and not P.is_zero(n):
        r = T.analyze(n, d, o)
        t, _, y = T.curve(n, d, o, float(b.get("duration") or 0) or r["T"], 600)
        out["step"] = {"t": t, "y": np.clip(y, -1e6, 1e6), "metrics": r["metrics"], "theory": r["theory"], "steady": r["steady"]}
    return ok(out)


@app.post("/api/rlocus/pick")
def rlocus_pick(b: dict):
    return ok(rlocus.gain_at(rlocus.build(System.from_spec(b["system"]), b.get("param")), complex(float(b["re"]), float(b["im"]))))


@app.post("/api/rlocus/damping")
def rlocus_damping(b: dict):
    z = float(b["zeta"])
    r = rlocus.at_damping(rlocus.build(System.from_spec(b["system"]), b.get("param")), z)
    return ok({"zeta": z, "overshoot": rlocus.overshoot_of(z), "points": r})


def bode_data(n, d, lo=None, hi=None):
    fs = freq.factors(n, d)
    mg = freq.margins(n, d, fs)
    a, b = freq.freq_range(fs, mg)
    lo, hi = lo or a, hi or b
    if not 0 < lo < hi:
        raise ControlLabError("频率范围无效")
    w = freq.grid(fs, lo, hi)
    return fs, mg, lo, hi, w


@app.post("/api/bode")
def bode(b: dict):
    s = System.from_spec(b["system"])
    tgt = b.get("target", "open")
    n, d = s.loop if tgt == "open" else s.closed
    fs, mg, lo, hi, w = bode_data(n, d, b.get("wmin"), b.get("wmax"))
    facs = [{"name": f.name, "kind": f.kind, "latex": f.latex, "mult": f.mult, "wc": f.wc, "zeta": f.zeta, "slope": f.slope if f.wc else f.sign * f.mult * 20 if f.kind != "gain" else 0,
             "mag": f.mag_db(w), "phase": f.phase(w), "magA": f.mag_asym(w), "phaseA": f.phase_asym(w)} for f in fs]
    return ok({"w": w, "mag": freq.total_mag(fs, w), "phase": freq.total_phase(fs, w), "magA": sum(f.mag_asym(w) for f in fs), "phaseA": sum(f.phase_asym(w) for f in fs), "factors": facs,
               "segments": freq.segments(fs, lo, hi), "margins": mg, "asymWc": freq.asym_crossover(fs), "form": F.bode_form(n, d), "range": [lo, hi], "minPhase": freq.min_phase(n, d),
               "stability": stability(s.char), "resonance": freq.resonance(*s.closed) if stability(s.char)["state"] == "stable" else None})


@app.post("/api/bode/gain")
def bode_gain(b: dict):
    s = System.from_spec(b["system"])
    p = freq.gain_param(s)
    return ok(freq.gain_for_pm(*s.loop, float(b["pm"])) | {"param": p, "value": None if p is None else float(s.params.get(p, 1))})


@app.post("/api/nyquist")
def nyquist(b: dict):
    r = freq.nyquist(System.from_spec(b["system"]))
    return ok({k: r[k] for k in ("w", "arcs", "P", "R", "N", "Z", "Z_nyq", "on_critical", "crossings", "margins", "hidden", "stability", "type", "start", "inf")}
              | {"num": [float(c) for c in r["num"]], "den": [float(c) for c in r["den"]], "re": r["L"].real, "im": r["L"].imag, "jw": [{"w": w, "mult": m} for w, m in r["jw_poles"]]})


@app.post("/api/routh")
def routh_api(b: dict):
    r = routh.analyze(b.get("text", ""), b.get("params"), b.get("free"))
    t = r["table"]
    n = t["n"]
    rows = []
    for i, row in enumerate(t["rows"]):
        info = t["info"][i]
        used = (n - i) // 2 + 1
        rows.append({"power": n - i, "cells": [routh.tex(v) for v in row[:used]], "formulas": [c["latex"] for c in info.get("cells", [])], "kind": info["kind"], "eps": bool(info.get("eps")),
                     "orig": [routh.tex(v) for v in info["orig"][:used]] if "orig" in info else None, "sign": r["signs"][i]})
    ev = [{"type": e["type"], "row": e["row"], "power": e["power"]} for e in t["events"]]
    rg = r["range"] and {"conditions": [{"power": c["power"], "latex": c["latex"]} for c in r["range"]["conditions"]],
                         "ranges": [{"lo": q["lo"], "hi": q["hi"], "latex": q["latex"], "loW": q.get("lo_w"), "hiW": q.get("hi_w")} for q in r["range"]["ranges"]]}
    from .teach.routh import char_tex
    return ok({"n": n, "width": t["width"], "rows": rows, "events": ev, "names": r["names"], "free": r["free"], "changes": r["changes"], "where": r["where"], "range": rg, "conditions": r.get("conditions"),
               "charLatex": char_tex(r["coeffs"]), "roots": [{"re": z.real, "im": z.imag, "mult": m} for z, m in r["roots"] or []], "stability": r["stability"],
               "auxRoots": [{"re": z.real, "im": z.imag, "mult": m} for z, m in r["aux_roots"]]})


@app.post("/api/routh/region")
def routh_region(b: dict):
    x, y = b["x"], b["y"]
    if not (float(x["max"]) > float(x["min"]) and float(y["max"]) > float(y["min"])):
        raise ControlLabError("参数范围无效")
    return ok(routh.region2d(b["text"], b.get("params") or {}, x["name"], y["name"], (float(x["min"]), float(x["max"])), (float(y["min"]), float(y["max"])), 101))


@app.post("/api/pid/simulate")
def pid_sim(b: dict):
    s = System.from_spec(b["system"])
    o = dict(b.get("options") or {})
    band = float(o.get("band", 0.02))
    out = []
    T0 = float(o.get("duration") or 0) or pid.auto_time(s, {**b["runs"][0]["c"], "n": b["runs"][0]["c"].get("n") or 100})
    if o.get("disturbance_on") and not o.get("duration"):
        T0 = max(T0, 2.2 * float(o.get("disturbance_time") or 0))
    o["duration"] = T0
    for run in b["runs"][:8]:
        c = {**run["c"], "n": float(run["c"].get("n") or 100)}
        r = pid.simulate(s, c, o)
        step = max(1, len(r["t"]) // 2000)
        ch = pid.closed_char(s, c)
        out.append({"name": run.get("name", ""), **{k: r[k][::step] for k in ("t", "r", "y", "e", "u", "v", "d")}, "metrics": pid.metrics(r, o, band), "ess": pid.steady_error(s, c, o), "stability": stability(ch), "poles": roots_info(ch),
                    "controller": F.tf_latex(*pid.controller_tf(c["kp"], c["ki"], c["kd"], c["n"]), 5)})
    return ok({"T": T0, "runs": out, "plant": F.tf_latex(s.gn, s.gd, 5)})


@app.post("/api/pid/tune")
def pid_tune(b: dict):
    s = System.from_spec(b["system"])
    if b.get("method") == "itae":
        return ok(pid.tune_itae(s, b.get("kind", "PID"), b.get("c") or {}, b.get("options") or {}))
    if b.get("method") in pid.RC_KINDS:
        return ok(pid.tune_reaction(s, b["method"]))
    return ok(pid.tune_zn(s))


@app.post("/api/comp")
def comp(b: dict):
    s = System.from_spec(b["system"])
    try:
        r = compensator.design(s, b.get("spec") or {})
        feasible, reason = True, None
    except compensator.Infeasible as e:
        n, d = s.loop
        r = {"n0": n, "d0": d, "before": compensator.perf(n, d), "after": None, "checks": [], "method": (b.get("spec") or {}).get("method"), "params": {}}
        feasible, reason = False, e.message
    fs0 = freq.factors(r["n0"], r["d0"])
    lo, hi = freq.freq_range(fs0, freq.margins(r["n0"], r["d0"], fs0))
    sets = [("before", fs0)]
    if feasible:
        fs1 = freq.factors(r["n1"], r["d1"])
        a, c = freq.freq_range(fs1, freq.margins(r["n1"], r["d1"], fs1))
        lo, hi = min(lo, a), max(hi, c)
        sets += [("after", fs1), ("comp", freq.factors(r["cn"], r["cd"]))]
    w = np.unique(np.concatenate([freq.grid(f, lo, hi, 500) for _, f in sets]))
    bd = {k: {"mag": freq.total_mag(f, w), "phase": freq.total_phase(f, w)} for k, f in sets}
    T0 = max([p["T"] for p in (r["before"], r["after"]) if p and p["state"]["state"] == "stable"] or [r["before"]["T"]])
    steps = {}
    for k, nn, dd in [("before", r["n0"], r["d0"])] + ([("after", r["n1"], r["d1"])] if feasible else []):
        t, _, y = T.curve(nn, P.add(dd, nn), {}, T0, 1000)
        steps[k] = {"t": t, "y": np.clip(y, -1e3, 1e3)}
    return ok({"feasible": feasible, "reason": reason, "w": w, "bode": bd, "step": steps, "before": r["before"], "after": r["after"], "checks": r["checks"], "method": r["method"], "params": r["params"],
               "gc": F.bode_form(r["cn"], r["cd"], 5) if feasible else None, "g0": F.bode_form(r["n0"], r["d0"]), "g1": F.bode_form(r["n1"], r["d1"]) if feasible else None,
               "gcExpr": (_expr(r["cn"], r["cd"]) if feasible else None), "gExpr": _sym_expr(s.G)})


def _sym_expr(rf) -> str:
    """任意输入方式的开环传递函数转为表达式文本，参数保留为符号。"""
    t = lambda p: str(p.as_expr()).replace("**", "^")
    return f"({t(rf.n)})/({t(rf.d)})"


def _expr(n, d) -> str:
    q = lambda p: "+".join(f"{float(c):.8g}" + ("" if i == len(p) - 1 else "*s" if i == len(p) - 2 else f"*s^{len(p) - 1 - i}") for i, c in enumerate(p) if c != 0)
    return f"({q(n)})/({q(d)})"


@app.post("/api/lab/lqr")
def lab_lqr(b: dict):
    return ok(lab.lqr(b["kind"], b.get("params") or {}, [float(x) for x in b["q"]], float(b["r"])))


@app.post("/api/teach/{module}")
def teach(module: str, b: dict):
    return ok(engine.solve(module, b))


@app.get("/api/examples")
def ex_list():
    return ok(examples.catalog())


@app.get("/api/examples/{eid}/solution")
def ex_sol(eid: int):
    return ok(examples.solution(eid))


# ---------------------------------------------------------------- 存储

@app.get("/api/projects")
def projects():
    return db.run("SELECT id,name,created,updated FROM projects ORDER BY updated DESC")


@app.get("/api/projects/{pid_}")
def project_get(pid_: int):
    r = db.run("SELECT * FROM projects WHERE id=?", (pid_,), one=True)
    if not r:
        raise ControlLabError("项目不存在")
    return {**r, "data": json.loads(r["data"])}


@app.post("/api/projects")
def project_save(b: dict):
    name = str(b.get("name") or "").strip()[:80]
    if not name:
        raise ControlLabError("请输入项目名称")
    return {"id": db.save_project(name, b["data"], b.get("id"))}


@app.delete("/api/projects/{pid_}")
def project_del(pid_: int):
    db.run("DELETE FROM projects WHERE id=?", (pid_,), write=True)
    return {"ok": True}


@app.get("/api/autosave")
def autosave_get():
    r = db.run("SELECT * FROM kv WHERE key='autosave'", one=True)
    return {"data": json.loads(r["data"]), "updated": r["updated"]} if r else {"data": None}


@app.put("/api/autosave")
def autosave_put(b: dict):
    import time
    db.run("INSERT INTO kv(key,data,updated) VALUES('autosave',?,?) ON CONFLICT(key) DO UPDATE SET data=excluded.data, updated=excluded.updated", (json.dumps(b, ensure_ascii=False), time.time()), write=True)
    if b.get("p"):
        db.snapshot(str(b.get("name") or "")[:80], b["p"])
    return {"ok": True}


@app.get("/api/history")
def history():
    return db.run("SELECT id,name,updated FROM snapshots ORDER BY id DESC")


@app.get("/api/history/{sid}")
def history_get(sid: int):
    r = db.run("SELECT * FROM snapshots WHERE id=?", (sid,), one=True)
    if not r:
        raise ControlLabError("该历史版本已不存在")
    return {**r, "data": json.loads(r["data"])}


@app.get("/api/systems/{kind}")
def systems(kind: str):
    return [{**r, "data": json.loads(r["data"])} for r in db.run("SELECT id,title,data,updated FROM systems WHERE kind=? ORDER BY updated DESC", (kind,))]


@app.post("/api/systems/{kind}")
def system_add(kind: str, b: dict):
    if kind not in ("history", "favorite"):
        raise ControlLabError("未知类型")
    s = System.from_spec(b["system"])  # 只保存能够解析的系统
    db.add_system(kind, str(b.get("title") or "")[:80], {**b["system"], "latex": s.sym_latex(), "latexH": s.sym_latex("H")})
    return {"ok": True}


@app.delete("/api/systems/{kind}/{sid}")
def system_del(kind: str, sid: int):
    db.run("DELETE FROM systems WHERE kind=? AND (id=? OR ?=0)", (kind, sid, sid), write=True)
    return {"ok": True}


@app.post("/api/report/docx")
def docx(b: dict):
    return Response(report.build(b), media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")


# ---------------------------------------------------------------- 状态空间
@app.post("/api/ss")
def ss_api(b: dict):
    from .teach.ss import mat, q
    s = ss.SS.from_spec(b)
    ds = ss.design(s, b)
    n, d = s.tf()
    cn, cd, g = P.gcd_cancel(n, d)
    eig, st = ss.eig_info(s.A)
    out = {"n": s.n, "eig": eig, "stability": st, "rankC": s.ctrb().rank(), "rankO": s.obsv().rank(), "modes": s.hidden(),
           "tf": F.tf_latex(cn, cd, 5), "cancelled": F.poly_num(g) if P.deg(g) and not P.is_zero(n) else None, "error": ds["error"], "oerror": ds["oerror"],
           "latex": {"A": mat(s.A), "B": mat(s.B), "C": mat(s.C), "D": q(s.D), "K": ds["K"] is not None and mat(ds["K"]), "L": ds["L"] is not None and mat(ds["L"]), "Nr": ds["Nr"] is not None and q(ds["Nr"])},
           "K": ds["K"] is not None, "L": ds["L"] is not None, "sim": ss.simulate(s, b, ds)}
    if ds["K"] is not None:
        out["fbEig"], out["fbStability"] = ss.eig_info(s.A - s.B * ds["K"])
    if ds["L"] is not None:
        out["obsEig"], _ = ss.eig_info(s.A - ds["L"] * s.C)
    return ok(out)


@app.post("/api/ss/from-tf")
def ss_from_tf(b: dict):
    """由传递函数建立能控标准型：which=G 取开环 G(s)，closed 取闭环。"""
    from .teach.ss import C
    y = System.from_spec(b["system"])
    s = C.SS.from_tf(*(y.closed if b.get("which") == "closed" else (y.gn, y.gd)))
    t = lambda M: "; ".join(", ".join(str(v) if v.is_Integer or v.q < 1000 else repr(float(v)) for v in M.row(i)) for i in range(M.shape[0]))
    return {"A": t(s.A), "B": t(s.B), "C": t(s.C), "D": str(s.D)}


@app.post("/api/ss/to-tf")
def ss_to_tf(b: dict):
    s = ss.SS.from_spec(b)
    n, d, _ = P.gcd_cancel(*s.tf())
    if P.is_zero(n):
        raise ControlLabError("传递函数恒为零：输入与输出之间没有联系")
    t = lambda p: ", ".join(str(c) if c.denominator < 1000 else repr(float(c)) for c in p)
    return {"num": t(n), "den": t(d)}


# ---------------------------------------------------------------- 信号流图
@app.post("/api/sfg")
def sfg_api(b: dict):
    from .teach.sfg import node, walk
    g = sfg.Graph(sfg.parse_edges(b.get("edges") or []), str(b.get("src", "")), str(b.get("dst", "")))
    m, pos = g.mason(), g.layout()
    lhs = rf"\frac{{{node(g.dst)}}}{{{node(g.src)}}}"
    row = lambda q: {"edges": q, "nodes": g.via(q), "via": walk(g.via(q)), "latex": sfg.tex(g.gain(q))}
    out = {"nodes": [{"name": v, "x": pos[v][0], "y": pos[v][1], "label": sfg.label(v)} for v in g.nodes],
           "edges": [{"a": e.a, "b": e.b, "label": sfg.label(e.text), "latex": sfg.tex(e.g)} for e in g.E],
           "paths": [row(p) | {"delta": sfg.tex(k), "free": g.free_loops(p)} for p, k in zip(g.paths, m["dk"])], "loops": [row(p) for p in g.loops],
           "groups": g.groups, "delta": sfg.tex(m["D"]), "lhs": lhs, "T": sfg.tex(m["T"]), "names": [], "expr": None, "step": None}
    r = sfg.substitute(m["T"], sfg.parse_defs(b.get("defs", "")))
    y = System.of(sfg.to_text(r), **(b.get("params") or {}))
    out |= {"names": y.names, "expr": y.source, "sub": rf_latex(r, expand=True), "dynamic": max(r.n.degree(), r.d.degree()) > 0}
    if out["dynamic"]:
        n, d = y.gn, y.gd
        out["stability"], out["poles"] = stability(d), roots_info(d)
        if not P.is_zero(n) and P.deg(n) <= P.deg(d):
            end = T.nice_time(T.horizon(d)[0] * 0.6)
            t, _, v = T.curve(n, d, {"input": "step"}, end, 801)
            out["step"] = {"T": end, "t": t, "y": np.clip(np.nan_to_num(v), -1e12, 1e12)}
    return ok(out)


# ---------------------------------------------------------------- 非线性系统
@app.post("/api/nl")
def nl_api(b: dict):
    from .teach.nl import df_tex, params_tex
    q = b["nl"]
    s = nl.Sys(q, b.get("system"))
    cy = s.cycles()
    kind, text = s.verdict(cy)
    sim = s.simulate(q, cy)
    out = {"name": nl.KINDS[s.nl.kind], "df": df_tex(s.nl), "params": params_tex(s.nl), "amin": s.nl.amin, "shape": s.nl.shape(), "cycles": [c | {"re": float(s.G(c["w"]).real), "im": float(s.G(c["w"]).imag)} for c in cy],
           "verdict": kind, "text": text, "bias": s.BIAS.replace("$", "") if kind == "cycle" and s.biased(q) and not sim["measured"] else None, "curves": s.curves(cy), "sim": sim, "phaseOk": s.phase_ok, "phase": None, "field": None}
    if s.phase_ok:
        out["phase"] = s.phase(q, sim["T"], cy)
        E = np.concatenate([sim["e"], *[v["e"] for v in out["phase"]["tr"]]])
        D = np.concatenate([sim["de"], *[v["de"] for v in out["phase"]["tr"]]])
        big = lambda v: float(min(np.abs(v).max(), 30 * max(1e-3, abs(sim["r"]), s.nl.h, s.nl.M if s.nl.kind == "relay" else 0, *[abs(x) for p in out["phase"]["starts"] for x in p], *[3 * c["A"] for c in cy]))) or 1.0
        R = [1.12 * big(E), 1.12 * big(D)]
        out["R"] = R
        if s.nl.kind not in ("relay_hys", "backlash"):
            x, y = np.meshgrid(np.linspace(-R[0], R[0], 25), np.linspace(-R[1], R[1], 17))
            u, v = s.field(x, y, sim["r"])
            out["field"] = {"x": x.ravel(), "y": y.ravel(), "u": u.ravel(), "v": v.ravel()}
    return ok(out)


# ---------------------------------------------------------------- 离散系统
def _dz_locus(l: dz.Loop) -> dict | None:
    r = l.locus()
    if not r:
        return None
    R = r["roots"]
    return {"name": r["name"], "K": r["K"], "branches": [{"re": R[:, i].real, "im": R[:, i].imag} for i in range(R.shape[1])], "breakaway": r["breakaway"], "cross": r["cross"]}


@app.post("/api/dz")
def dz_api(b: dict):
    from .teach.dz import range_tex, zfac, zp, ztf
    q = b["dz"]
    l = dz.Loop(q, b.get("system"))
    kind, amp = q.get("input", "step"), float(q.get("amplitude", 1))
    ri = lambda p: [{"re": r.real, "im": r.imag, "mult": m, "abs": abs(r)} for r, m in P.roots_mult(p)]
    rng, sim = l.gain_range(), l.simulate(q)
    unity = not l.plant or l.plant.hs == (dz.ONE, dz.ONE)
    return ok({"names": l.names, "unity": unity, "latex": {"G": zfac(*l.G), "Gx": ztf(*l.G), "GH": zfac(*l.L), "Phi": ztf(l.phi, l.char), "D": zp(l.char)},
               "zeros": ri(l.L[0]), "poles": ri(l.L[1]), "roots": ri(l.char), "stability": dz.stability(l.char), "locus": _dz_locus(l), "constants": l.constants(),
               "ess": l.ess(kind, amp), "range": rng and {"name": l.name, "value": l.value, "latex": [range_tex(l.name, r) for r in rng["ranges"]]},
               "tLimit": l.t_limit(), "contStable": l.plant and stability(l.plant.y.char)["state"], "metrics": dz.metrics(l, sim, amp) if kind == "step" else None, "sim": sim})


# ---------------------------------------------------------------- 前端静态资源
if (DIST / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def spa(path: str):
    if path.startswith("api/"):
        return JSONResponse({"error": "接口不存在"}, 404)
    f = (DIST / path).resolve()
    if path and f.is_file() and DIST.resolve() in f.parents:
        return FileResponse(f)
    if (DIST / "index.html").is_file():
        return FileResponse(DIST / "index.html", headers={"Cache-Control": "no-cache"})
    return JSONResponse({"error": "前端尚未构建，请先运行 scripts/build.bat 或在 frontend 目录执行 npm run build"}, 503)

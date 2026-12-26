"""频率法串联校正：超前、滞后、滞后-超前。每一步都保留中间量，供教学模式展示。"""
from __future__ import annotations

import math

import numpy as np

from . import poly as P
from .errors import ControlLabError
from .freq import factors, margins, min_phase, total_mag, total_phase
from .system import System, stability


class Infeasible(ControlLabError):
    """设计指标无法满足。steps 中保留已完成的设计步骤。"""

    def __init__(self, msg, steps=None):
        super().__init__(msg)
        self.steps = steps or []


def perf(n: P.Poly, d: P.Poly, band=0.02) -> dict:
    """开环 n/d 单位反馈后的综合性能。"""
    from .timeresp import analyze

    mg = margins(n, d)
    r = analyze(n, P.add(d, n), {"band": band})
    m = r["metrics"] or {}
    return {"wc": mg["wc"], "pm": mg["pm"], "gm_db": mg["gm_db"], "wg": mg["wg"], "state": r["stability"],
            "overshoot": m.get("overshoot"), "settling": m.get("settling"), "rise": m.get("rise_time"),
            "steady": m.get("steady"), "T": r["T"]}


def _solve_mag(fs, level: float, w0: float) -> float | None:
    """求 L(ω)=level dB 的频率（取最靠近高频的下降穿越）。"""
    w = np.geomspace(w0 * 1e-5, w0 * 1e5, 6000)
    y = total_mag(fs, w) - level
    idx = np.nonzero((y[:-1] > 0) & (y[1:] <= 0))[0]
    if not len(idx):
        return None
    a, b = w[idx[-1]], w[idx[-1] + 1]
    for _ in range(60):
        c = math.sqrt(a * b)
        if float(total_mag(fs, c)) > level:
            a = c
        else:
            b = c
    return math.sqrt(a * b)


def _solve_phase(fs, phase: float, w0: float) -> float | None:
    w = np.geomspace(w0 * 1e-5, w0 * 1e5, 6000)
    y = total_phase(fs, w) - phase
    idx = np.nonzero((y[:-1] > 0) & (y[1:] <= 0))[0]
    if not len(idx):
        return None
    a, b = w[idx[-1]], w[idx[-1] + 1]
    for _ in range(60):
        c = math.sqrt(a * b)
        if float(total_phase(fs, c)) > phase:
            a = c
        else:
            b = c
    return math.sqrt(a * b)


def _sig(x: float, n: int = 5) -> float:
    return float(f"{x:.{n}g}")


def _lead_tf(a: float, T: float):
    """Gc=(1+aTs)/(1+Ts)，a>1 超前，a<1 滞后。"""
    aT, T = _sig(a * T), _sig(T)
    return P.poly([aT, 1]), P.poly([T, 1])


def gain_for_error(sys: System, spec: dict) -> dict:
    """由稳态误差要求确定附加增益 Kc。"""
    n, d = sys.loop
    n, d, _ = P.gcd_cancel(n, d)
    v = P.low_zeros(d) - P.low_zeros(n)
    k0 = float(n[len(n) - 1 - P.low_zeros(n)] / d[len(d) - 1 - P.low_zeros(d)])
    kind, val = spec.get("error_kind", "none"), spec.get("error_value")
    out = {"type": v, "K0": k0, "Kc": 1.0, "need": None, "kind": kind, "target": val}
    if kind == "none" or not val:
        return out
    val = float(val)
    if val <= 0:
        raise Infeasible("稳态误差（或误差系数）指标必须为正数")
    if k0 <= 0:
        raise Infeasible("开环增益为负，不能直接按稳态误差要求确定增益")
    order = {"ess_step": 0, "ess_ramp": 1, "Kp": 0, "Kv": 1, "Ka": 2}[kind]
    if v < order:
        nm = {0: "阶跃", 1: "斜坡", 2: "抛物线"}[order]
        raise Infeasible(f"原系统为 {v} 型，对单位{nm}输入的稳态误差为无穷大，仅靠增益和超前/滞后校正无法达到要求，需要在校正装置中增加积分环节")
    if v > order:
        out["note"] = f"原系统为 {v} 型，对该输入的稳态误差已为 0，无需调整增益"
        return out
    need = {"ess_step": (1 / val - 1) if val < 1 else None, "ess_ramp": 1 / val}.get(kind, val)
    if need is None or need <= 0:
        raise Infeasible("单位阶跃稳态误差指标应在 0 与 1 之间")
    out["need"] = need
    kc = _sig(need / k0)
    if kc > 1:
        out["Kc"] = kc
    else:
        out["note"] = "现有开环增益已满足稳态误差要求，保持不变"
    return out


def design(sys: System, spec: dict) -> dict:
    """spec: {method: lead|lag|laglead|auto|manual, pm, wc, gm_db, error_kind, error_value, gc}"""
    if not sys.unity:
        raise ControlLabError("串联校正设计针对单位负反馈系统。非单位反馈时请先化为等效单位反馈")
    n, d = sys.loop
    if P.deg(n) > P.deg(d):
        raise ControlLabError("被校正对象分子阶次高于分母，无法设计")
    log: list[dict] = []
    method = spec.get("method", "lead")
    base = {"n0": n, "d0": d, "before": perf(n, d)}
    if method == "manual":
        from .parser import parse_rational
        from .system import _subs

        g = parse_rational(spec.get("gc") or "1")
        prm = tuple((str(x), 1) for x in (g.n.as_expr() / g.d.as_expr()).free_symbols if str(x) != "s")
        if prm:
            raise ControlLabError("自定义校正器 Gc(s) 中不能含未赋值的参数：" + "、".join(k for k, _ in prm))
        cn, cd = _subs(g.n, ()), _subs(g.d, ())
        if P.deg(cn) > P.deg(cd):
            raise ControlLabError("Gc(s) 分子阶次高于分母，物理上不可实现")
        return finish(base, cn, cd, spec, log, "manual", {"Kc": 1.0})
    if not min_phase(n, d) or stability(d)["rhp"]:
        raise Infeasible("频率法串联校正公式只适用于最小相位系统；当前对象含右半平面零极点或负增益，请改用“自定义”校正，并以闭环极点判断稳定性", log)
    ge = gain_for_error(sys, spec)
    kn = P.scale(n, ge["Kc"])
    fs = factors(kn, d)
    mg = margins(kn, d, fs)
    log.append({"id": "gain", **ge})
    pm = float(spec.get("pm") or 45)
    if not 0 < pm < 90:
        raise Infeasible("期望相位裕度应在 0°–90° 之间", log)
    wc_t = float(spec.get("wc") or 0) or None
    if mg["wc"] is None and not (wc_t and method in ("lead", "auto")):
        raise Infeasible("开环幅频特性不穿越 0 dB 线，不存在截止频率，需要先提高开环增益。请给出稳态误差要求，或给出截止频率要求并选用超前校正", log)
    log.append({"id": "uncomp", "wc": mg["wc"], "pm": mg["pm"], "gm_db": mg["gm_db"], "wg": mg["wg"]})
    ctx = dict(sys=sys, n=kn, d=d, fs=fs, mg=mg, pm=pm, wc_t=wc_t, gm=spec.get("gm_db"), log=log, Kc=ge["Kc"], spec=spec, base=base)
    if method == "auto" and mg["wc"] is not None and mg["pm"] >= pm and (wc_t is None or mg["wc"] >= wc_t * 0.999):
        log.append({"id": "enough"})
        return finish(base, (P.frac(ge["Kc"]),), (P.frac(1),), spec, log, "gain", ge)
    if method == "auto":
        errs = []
        for m in ("lead", "lag", "laglead", "lead2") if mg["wc"] is not None else ("lead", "lead2"):
            ctx["log"] = list(log)
            try:
                r = {"lead": design_lead1, "lead2": design_lead2}.get(m, METHODS.get(m))(ctx)
                if all(c["ok"] for c in r["checks"]):
                    r["log"].insert(0, {"id": "auto", "chosen": "gain" if r["method"] == "gain" else m, "rejected": errs})
                    return r
                errs.append((m, "校验后有指标未达到"))
            except Infeasible as e:
                errs.append((m, e.message))
        nm = {"lead": "超前", "lag": "滞后", "laglead": "滞后-超前", "lead2": "两级超前"}
        raise Infeasible("各种校正方式都不能满足指标。" + "；".join(f"{nm[m]}：{t}" for m, t in errs), log)
    if method not in METHODS:
        raise ControlLabError("未知的校正方式")
    return METHODS[method](ctx)


def _a_of(phm: float) -> float:
    """最大超前角 φm（度）对应的分度系数 a。"""
    q = math.sin(math.radians(phm))
    return (1 + q) / (1 - q)


def _lead_finish(x, log, a, wm, stages=1, extra=1.0):
    """由 a、ωm 求时间常数并校验。extra 为在 Kc 之外再附加的增益。"""
    T = 1 / (wm * math.sqrt(a))
    cn, cd = _lead_tf(a, T)
    log.append({"id": "lead_T", "a": a, "wm": wm, "T": T, "aT": a * T, "stages": stages})
    if stages == 2:
        cn, cd = P.mul(cn, cn), P.mul(cd, cd)
    kc = x["Kc"] if extra == 1.0 else _sig(x["Kc"] * extra)
    return finish(x["base"], P.scale(cn, kc), cd, x["spec"], log, "lead", {"a": a, "T": T, "wm": wm, "Kc": kc, "stages": stages})


def _lead_fixed(x, log, stages) -> dict:
    """开环增益不变，由 stages 级相同的超前网络满足指标。"""
    fs, mg, pm, wc_t = x["fs"], x["mg"], x["pm"], x["wc_t"]
    if mg["wc"] is None:
        raise Infeasible("开环幅频特性不穿越 0 dB 线，不存在截止频率，需要同时提高开环增益", log)
    nm = "两级超前网络" if stages == 2 else "超前网络"
    if wc_t:
        L = float(total_mag(fs, wc_t))
        a = 10 ** (-L / 10 / stages)
        ph1 = math.degrees(math.asin((a - 1) / (a + 1)))
        phm = ph1 * stages
        g0 = 180 + float(total_phase(fs, wc_t))
        log.append({"id": "lead_wc", "wm": wc_t, "L": L, "a": a, "phm": phm, "ph1": ph1, "g0": g0, "pm": g0 + phm, "stages": stages})
        if g0 + phm < pm - 0.05:
            raise Infeasible(f"按 ωc={wc_t:g} rad/s 设计时，a={a:.3g}，{nm}最多提供 {phm:.1f}°，而原系统在该频率处的相位裕度为 {g0:.1f}°，"
                             f"校正后只有 {g0 + phm:.1f}°，达不到 {pm:g}°。可适当提高 ωc、降低相位裕度要求，或改用滞后-超前校正", log)
        if a > 20:
            raise Infeasible(f"所需分度系数 a={a:.3g} 过大（工程上一般不超过 20），会严重放大高频噪声。请降低 ωc 要求", log)
        return _lead_finish(x, log, a, wc_t, stages)
    lim = 65 * stages - (10 if stages == 2 else 0)
    eps, tries, hit = 5.0 * stages, [], None
    while eps <= 60 * stages:
        phm = pm - mg["pm"] + eps
        if phm >= lim:
            break
        if phm > 0:
            a = _a_of(phm / stages)
            wm = _solve_mag(fs, -10 * stages * math.log10(a), mg["wc"])
            got = 180 + float(total_phase(fs, wm)) + phm
            tries.append({"eps": eps, "phm": phm, "a": a, "wm": wm, "pm": got})
            if got >= pm:
                hit = tries[-1]
                break
        eps += 1.0 if eps < 15 else 2.5
    # 教材惯例先取 ε=5°，不满足时再加大；log 保存首次与最终两次
    log.append({"id": "lead_pm", "g0": mg["pm"], "target": pm, "tries": [tries[0], tries[-1]] if len(tries) > 1 else tries,
                "count": len(tries), "stages": stages})
    if not hit:
        best = max(tries, key=lambda q: q["pm"])["pm"] if tries else mg["pm"]
        raise Infeasible(f"需要的超前角已超过 {lim}°，{'两级' if stages == 2 else '单级'}超前网络无法实现（尝试范围内最好只能达到 {best:.1f}°）。原因是原系统在截止频率附近相角下降过快，"
                         "超前网络带来的截止频率右移抵消了补偿。可改用滞后校正或滞后-超前校正", log)
    return _lead_finish(x, log, hit["a"], hit["wm"], stages)


def _lead_free(x, log, stages) -> dict:
    """允许同时调整开环增益：截止频率取要求值，由相位裕度定 a，再由幅值条件定增益。"""
    fs, pm, wc = x["fs"], x["pm"], x["wc_t"]
    if not wc:
        raise Infeasible("没有给出截止频率要求，不能确定附加增益", log)
    g0 = 180 + float(total_phase(fs, wc))
    phm = pm - g0 + 1.0  # 留 1° 余量
    L = float(total_mag(fs, wc))
    lim = 65 if stages == 1 else 120
    if phm >= lim:
        raise Infeasible(f"在 {wc:g} rad/s 处需要 {phm:.1f}° 的超前角，超过{'单级' if stages == 1 else '两级'}超前网络的实际能力（约 {lim}°）。请降低截止频率或相位裕度要求", log)
    if phm <= 0:
        stages, phm, a = 0, 0.0, 1.0
    else:
        a = _a_of(phm / stages)
    k = 10 ** (-(L + 10 * stages * math.log10(a)) / 20)
    if k < 1 and x["spec"].get("error_kind", "none") != "none" and x["spec"].get("error_value"):
        raise Infeasible(f"要使截止频率为 {wc:g} rad/s，需把开环增益降为 {k:.3g} 倍，这会破坏稳态误差要求", log)
    log.append({"id": "free", "wc": wc, "g0": g0, "phm": phm, "ph1": phm / stages if stages else 0.0, "a": a, "L": L, "k": k, "stages": stages, "target": pm})
    if stages == 0:
        kc = _sig(x["Kc"] * k)
        return finish(x["base"], (P.frac(kc),), (P.frac(1),), x["spec"], log, "gain", {"Kc": kc})
    return _lead_finish(x, log, a, wc, stages, k)


def _lead_need(x) -> None:
    mg, pm, wc_t, log = x["mg"], x["pm"], x["wc_t"], x["log"]
    if mg["wc"] is None:
        return
    if mg["pm"] >= pm and (wc_t is None or mg["wc"] >= wc_t):
        raise Infeasible(f"原系统相位裕度 {mg['pm']:.1f}° 已不低于要求的 {pm:g}°，且截止频率满足要求，不需要超前校正", log)
    if wc_t and wc_t <= mg["wc"]:
        raise Infeasible(f"要求的截止频率 {wc_t:g} rad/s 低于原系统的 {mg['wc']:.3g} rad/s。超前校正只会提高截止频率，请改用滞后校正", log)


def _first_ok(x, plans) -> dict:
    """依次尝试各方案，返回第一个全部达标的；都不达标时返回第一个可算出的结果或报告最初的原因。"""
    _lead_need(x)
    first, err = None, None
    for f, stages in plans:
        log = list(x["log"])
        if err:
            log.append({"id": "retry", "why": err.message, "how": "free" if f is _lead_free else "two", "stages": stages})
        try:
            r = f(x, log, stages)
        except Infeasible as e:
            err = err or e
            continue
        if all(c["ok"] for c in r["checks"]):
            return r
        first = first or r
    if first:
        return first
    raise err


def design_lead1(x) -> dict:
    return _first_ok(x, [(_lead_fixed, 1), (_lead_free, 1)])


def design_lead2(x) -> dict:
    return _first_ok(x, [(_lead_fixed, 2), (_lead_free, 2)])


def design_lead(x) -> dict:
    return _first_ok(x, [(_lead_fixed, 1), (_lead_free, 1), (_lead_fixed, 2), (_lead_free, 2)])


def design_lag(x) -> dict:
    fs, mg, pm, wc_t, log = x["fs"], x["mg"], x["pm"], x["wc_t"], x["log"]
    if mg["pm"] >= pm and not wc_t:
        raise Infeasible(f"原系统相位裕度 {mg['pm']:.1f}° 已不低于要求的 {pm:g}°，不需要滞后校正", log)
    lagp = 6.0
    w2 = _solve_phase(fs, -180 + pm + lagp, mg["wc"])
    if w2 is None:
        raise Infeasible(f"原系统的相角在整个频段都达不到 -180°+{pm:g}°+{lagp:g}°，通过降低截止频率不能获得足够的相位裕度，需要引入超前作用", log)
    pick = w2
    if wc_t:
        if wc_t > w2 * 1.0005:
            g = 180 + float(total_phase(fs, wc_t)) - lagp
            raise Infeasible(f"若保证相位裕度 {pm:g}°，滞后校正后的截止频率最高只能取 {w2:.3g} rad/s，达不到要求的 {wc_t:g} rad/s"
                             f"（在该频率处仅有 {g:.1f}°）。请降低 ωc 要求或采用滞后-超前校正", log)
        pick = w2
    L = float(total_mag(fs, pick))
    if L <= 0:
        raise Infeasible(f"所需截止频率 {pick:.3g} rad/s 处原系统幅值已低于 0 dB，滞后网络只能衰减，不能提高幅值", log)
    b = 10 ** (-L / 20)
    if b < 0.01:
        raise Infeasible(f"所需衰减系数 b={b:.2g} 过小，滞后网络时间常数会大到难以实现", log)
    T = 1 / (b * 0.1 * pick)
    log.append({"id": "lag_wc", "target": pm, "lagp": lagp, "wc2": pick, "phase": float(total_phase(fs, pick)), "wc_t": wc_t})
    log.append({"id": "lag_b", "L": L, "b": b, "wc2": pick, "T": T, "bT": b * T})
    cn, cd = _lead_tf(b, T)
    return finish(x["base"], P.scale(cn, x["Kc"]), cd, x["spec"], log, "lag", {"b": b, "T": T, "wc2": pick, "Kc": x["Kc"]})


def design_laglead(x) -> dict:
    fs, mg, pm, wc_t, log = x["fs"], x["mg"], x["pm"], x["wc_t"], x["log"]
    if wc_t:
        wc2 = wc_t
        src = "given"
    else:  # 取原系统相角为 -180° 的频率，此处由超前部分提供全部相位裕度
        wc2 = mg["wg"] or mg["wc"] * 0.7
        src = "wg" if mg["wg"] else "wc"
        if wc2 > mg["wc"]:
            wc2 = mg["wc"]
            src = "wc"
    lagp = 6.0
    g0 = 180 + float(total_phase(fs, wc2))
    phm = pm - g0 + lagp
    if phm <= 2:
        raise Infeasible(f"原系统在 {wc2:.3g} rad/s 处的相位裕度已有 {g0:.1f}°，不需要超前部分，采用滞后校正即可", log)
    if phm >= 65:
        raise Infeasible(f"在 {wc2:.3g} rad/s 处需要 {phm:.1f}° 的超前角，超过单级网络的实际能力（约 65°）。请降低截止频率或相位裕度要求", log)
    a = (1 + math.sin(math.radians(phm))) / (1 - math.sin(math.radians(phm)))
    Ta = 1 / (wc2 * math.sqrt(a))
    L = float(total_mag(fs, wc2)) + 10 * math.log10(a)
    if L <= 0:
        raise Infeasible(f"在 {wc2:.3g} rad/s 处加入超前部分后幅值仍低于 0 dB（{L:.1f} dB），无需滞后衰减。请改用超前校正", log)
    b = 10 ** (-L / 20)
    if b < 0.005:
        raise Infeasible(f"滞后部分所需衰减系数 b={b:.2g} 过小，难以实现", log)
    Tb = 1 / (b * 0.1 * wc2)
    log.append({"id": "ll_wc", "wc2": wc2, "src": src, "g0": g0, "lagp": lagp, "phm": phm, "target": pm})
    log.append({"id": "ll_lead", "a": a, "Ta": Ta, "aTa": a * Ta, "phm": phm, "wc2": wc2})
    log.append({"id": "ll_lag", "L0": float(total_mag(fs, wc2)), "L": L, "a": a, "b": b, "Tb": Tb, "bTb": b * Tb, "wc2": wc2})
    n1, d1 = _lead_tf(a, Ta)
    n2, d2 = _lead_tf(b, Tb)
    return finish(x["base"], P.scale(P.mul(n1, n2), x["Kc"]), P.mul(d1, d2), x["spec"], log, "laglead",
                  {"a": a, "Ta": Ta, "b": b, "Tb": Tb, "wc2": wc2, "Kc": x["Kc"]})


METHODS = {"lead": design_lead, "lag": design_lag, "laglead": design_laglead}


def finish(base, cn, cd, spec, log, method, par) -> dict:
    n, d = P.mul(base["n0"], cn), P.mul(base["d0"], cd)
    after = perf(n, d)
    checks = [{"name": "闭环稳定性", "target": "稳定", "value": after["state"]["text"], "ok": after["state"]["state"] == "stable"}]
    if method != "manual" or spec.get("pm"):
        t = float(spec.get("pm") or 45)
        checks.append({"name": "相位裕度 γ", "target": f"≥ {t:g}°", "value": after["pm"], "unit": "°",
                       "ok": after["pm"] is not None and after["pm"] >= t - 0.05})
    if spec.get("wc"):
        t = float(spec["wc"])
        checks.append({"name": "截止频率 ωc", "target": f"≥ {t:g} rad/s", "value": after["wc"], "unit": "rad/s",
                       "ok": after["wc"] is not None and after["wc"] >= t * 0.995})
    if spec.get("gm_db"):
        t = float(spec["gm_db"])
        g = after["gm_db"]
        ok = after["state"]["state"] == "stable" and (g is None or g >= t - 0.01)
        checks.append({"name": "幅值裕度", "target": f"≥ {t:g} dB", "value": g if g is not None else math.inf, "unit": "dB", "ok": ok})
    kind, val = spec.get("error_kind", "none"), spec.get("error_value")
    if kind != "none" and val:
        nn, dd, _ = P.gcd_cancel(n, d)
        v = P.low_zeros(dd) - P.low_zeros(nn)
        k = float(nn[len(nn) - 1 - P.low_zeros(nn)] / dd[len(dd) - 1 - P.low_zeros(dd)])
        order = {"ess_step": 0, "ess_ramp": 1, "Kp": 0, "Kv": 1, "Ka": 2}[kind]
        c = math.inf if v > order else k if v == order else 0.0
        val = float(val)
        if kind.startswith("ess"):
            e = (1 / (1 + c) if order == 0 else 1 / c if c else math.inf) if not math.isinf(c) else 0.0
            checks.append({"name": "稳态误差（单位%s）" % ("阶跃" if order == 0 else "斜坡"), "target": f"≤ {val:g}", "value": e, "ok": e <= val * 1.0005})
        else:
            checks.append({"name": f"误差系数 {kind}", "target": f"≥ {val:g}", "value": c, "ok": c >= val * 0.9995})
    log.append({"id": "verify", "after": after, "checks": checks})
    return {**base, "method": method, "cn": cn, "cd": cd, "n1": n, "d1": d, "after": after, "params": par, "log": log, "checks": checks}

from __future__ import annotations

import math

from ..core import compensator as C
from ..core import fmt as F
from ..core import poly as P
from ..core.system import System
from .base import N, Sol
from .tf import give_system

NAME = {"lead": "串联超前校正", "lead2": "两级串联超前校正", "lag": "串联滞后校正", "laglead": "串联滞后-超前校正", "gain": "增益调整", "manual": "自定义串联校正", "auto": "串联校正"}


def solve(sys: System, spec: dict) -> dict:
    s = Sol(NAME.get(spec.get("method", "lead"), "串联校正") + "设计")
    give_system(s, sys)
    req = []
    if spec.get("method") != "manual":
        req.append(f"相位裕度 $\\gamma\\ge{N(float(spec.get('pm') or 45))}^\\circ$")
    if spec.get("wc"):
        req.append(f"截止频率 $\\omega_c\\ge{N(float(spec['wc']))}$ rad/s")
    if spec.get("gm_db"):
        req.append(f"幅值裕度 $h\\ge{N(float(spec['gm_db']))}$ dB")
    if spec.get("error_kind", "none") != "none" and spec.get("error_value"):
        v = N(float(spec["error_value"]))
        req.append({"ess_step": f"单位阶跃输入稳态误差 $e_{{ss}}\\le{v}$", "ess_ramp": f"单位斜坡输入稳态误差 $e_{{ss}}\\le{v}$", "Kp": f"$K_p\\ge{v}$",
                    "Kv": f"静态速度误差系数 $K_v\\ge{v}$", "Ka": f"静态加速度误差系数 $K_a\\ge{v}$"}[spec["error_kind"]])
    if req:
        s.given("性能指标要求：" + "，".join(req))
    s.ask("设计串联校正装置 $G_c(s)$，并校验性能指标")
    try:
        r = C.design(sys, spec)
    except C.Infeasible as e:
        _formulas(s, spec.get("method", "lead"))
        _log(s, sys, e.steps, spec)
        s.sec("结论")
        if "不需要" in e.message and not e.message.startswith("各种"):  # 原系统已达标，不是设计失败
            s.step("无需此校正。" + e.message + "。", None, "result")
            s.ans("无需此校正：" + e.message)
            s.pit("设计前先校核原系统。指标已经满足时不必附加校正网络。")
        else:
            s.step("设计条件无法满足。" + e.message, None, "result")
            s.ans("在给定校正方式下指标无法实现：" + e.message)
            s.pit("设计失败时应说明原因并调整方案，不能勉强给出不满足要求的参数。")
        s.fig("comp", "原系统伯德图")
        return s.out()
    _formulas(s, r["method"])
    _log(s, sys, r["log"], spec)
    gc = F.bode_form(r["cn"], r["cd"], 5)
    s.sec("校验")
    s.step("校正装置传递函数", rf"G_c(s)={gc}", "result")
    s.step("校正后开环传递函数", rf"G_c(s)G(s)={F.bode_form(r['n1'], r['d1'], 4)}")
    b, a = r["before"], r["after"]
    f = lambda x, u="": "—" if x is None else f"${N(x)}$" + u
    s.step("校正前后性能对比", None, "calc", {"head": ["指标", "校正前", "校正后"], "rows": [
        ["截止频率 $\\omega_c$ (rad/s)", f(b["wc"]), f(a["wc"])], ["相位裕度 $\\gamma$ (°)", f(b["pm"]), f(a["pm"])],
        ["幅值裕度 (dB)", f(b["gm_db"]) if b["gm_db"] is not None else "$\\infty$", f(a["gm_db"]) if a["gm_db"] is not None else "$\\infty$"],
        ["超调量 (%)", f(b["overshoot"]), f(a["overshoot"])], ["调节时间 ±2% (s)", f(b["settling"]), f(a["settling"])],
        ["闭环稳定性", b["state"]["text"].split("（")[0], a["state"]["text"].split("（")[0]]]})
    s.step("指标校验", None, "result", {"head": ["指标", "要求", "实际", "结论"], "rows": [
        [c["name"], c["target"], c["value"].split("（")[0] if isinstance(c["value"], str) else f(c["value"]), "满足" if c["ok"] else "**不满足**"] for c in r["checks"]]})
    ok = all(c["ok"] for c in r["checks"])
    s.ans(rf"$G_c(s)={gc}$", rf"校正后 $\omega_c={N(a['wc']) if a['wc'] else '—'}$ rad/s，$\gamma={N(a['pm']) if a['pm'] is not None else '—'}^\circ$，" + ("全部指标满足要求" if ok else "仍有指标未满足，需调整方案"))
    s.fig("comp", "校正前后伯德图与阶跃响应对比")
    s.pit({"lead": "超前校正会使截止频率右移，原系统在新 $\\omega_c$ 处相角更滞后，所以计算 $\\varphi_m$ 时要加 $5^\\circ\\sim15^\\circ$ 补偿量。",
           "lag": "滞后校正利用的是高频幅值衰减，不是相角滞后；转折频率 $1/(bT)$ 要远小于 $\\omega_c$（取 $0.1\\omega_c$）以减小相角损失。",
           "laglead": "先用超前部分保证相角，再用滞后部分把幅值降到 0 dB，次序颠倒会使计算复杂。"}.get(r["method"], "校正后必须重新计算裕度进行校验。"))
    s.pit("先按稳态误差确定开环增益 $K$，再设计校正网络；顺序颠倒会使裕度计算失效。", "超前网络本身有 $1/a$ 的衰减，实际电路需补偿增益；这里的 $G_c(s)=\\frac{1+aTs}{1+Ts}$ 已假设衰减被补偿。")
    return s.out()


def _formulas(s: Sol, m: str):
    if m in ("lead", "laglead"):
        s.formula("超前网络", r"G_c(s)=\frac{1+aTs}{1+Ts}\ (a>1),\quad \varphi_m=\arcsin\frac{a-1}{a+1},\quad \omega_m=\frac{1}{T\sqrt a},\quad L_c(\omega_m)=10\lg a")
    if m in ("lag", "laglead"):
        s.formula("滞后网络", r"G_c(s)=\frac{1+bTs}{1+Ts}\ (b<1),\quad 20\lg b+L(\omega_c'')=0,\quad \frac{1}{bT}=0.1\omega_c''")
    s.formula("相位裕度", r"\gamma=180^\circ+\varphi(\omega_c)")


def _log(s: Sol, sys, log, spec):
    for g in log:
        i = g["id"]
        if i == "auto":
            s.sec("校正方式选择")
            for m, why in g["rejected"]:
                s.step(f"{NAME[m]}：不可行。{why}")
            s.step(f"选用{NAME[g['chosen']]}。", None, "result")
        elif i == "gain":
            s.sec("1. 确定开环增益")
            s.step(f"原系统开环增益 $K_0={N(g['K0'])}$，积分环节数 $\\nu={g['type']}$。")
            if g["need"]:
                s.step("由稳态误差要求", rf"K\ge {N(g['need'])}", "derive")
            if g.get("note"):
                s.step(g["note"] + "。")
            elif g["Kc"] != 1:
                s.step("需附加增益", rf"K_c=\frac{{{N(g['need'])}}}{{{N(g['K0'])}}}={N(g['Kc'])}", "subst")
            else:
                s.step("没有稳态误差要求，保持原开环增益不变。")
        elif i == "uncomp" and g["wc"] is None:
            s.sec("2. 校核未校正系统")
            s.step("开环幅频特性始终低于 0 dB，不存在截止频率。要达到要求的截止频率，必须同时提高开环增益。")
        elif i == "uncomp":
            s.sec("2. 校核未校正系统")
            s.step("截止频率与相位裕度", rf"\omega_{{c0}}={N(g['wc'])}\ \text{{rad/s}},\quad \gamma_0={N(g['pm'])}^\circ,\quad h_0={N(g['gm_db']) + chr(92) + ' ' + chr(92) + 'text{dB}' if g['gm_db'] is not None else chr(92) + 'infty'}")
        elif i == "enough":
            s.step("相位裕度和截止频率均已满足要求，不需要附加校正网络。", None, "result")
        elif i == "retry":
            s.sec("调整方案")
            s.step(f"按原方案设计不可行：{g['why']}。", None)
            two = "采用两级相同的超前网络串联" if g["stages"] == 2 else ""
            free = "同时调整开环增益，使截止频率恰好等于要求值" if g["how"] == "free" else ""
            s.step("改为" + "，并".join(q for q in (two, free) if q) + "。", None, "derive")
        elif i == "free":
            s.sec("3. 由截止频率与相位裕度确定 $a$ 和附加增益")
            s.step(f"取 $\\omega_c''={N(g['wc'])}$ rad/s，原系统在该频率处", rf"L_0={N(g['L'])}\ \text{{dB}},\quad \gamma_0=180^\circ+\varphi_0={N(g['g0'])}^\circ")
            if not g["stages"]:
                s.step("该处相位裕度已满足要求，只需调整增益，令 $L_0+20\\lg K_c=0$", rf"K_c=10^{{{N(-g['L'])}/20}}={N(g['k'])}", "result")
            else:
                s.step("所需超前角（留 $1^\\circ$ 余量）", rf"\varphi={N(g['target'])}^\circ-({N(g['g0'])}^\circ)+1^\circ={N(g['phm'])}^\circ", "subst")
                if g["stages"] == 2:
                    s.step("两级各承担一半", rf"\varphi_m=\frac{{{N(g['phm'])}^\circ}}{{2}}={N(g['ph1'])}^\circ", "subst")
                s.step("由 $\\varphi_m$ 求 $a$", rf"a=\frac{{1+\sin\varphi_m}}{{1-\sin\varphi_m}}={N(g['a'])}", "subst")
                q = 10 * g["stages"]
                s.step(f"令 $L_0(\\omega_c'')+{q}\\lg a+20\\lg K_c=0$，求附加增益", rf"K_c=10^{{-({N(g['L'])}+{N(q * math.log10(g['a']))})/20}}={N(g['k'])}", "subst")
        elif i == "lead_pm":
            s.sec("3. 确定超前角 $\\varphi_m$ 与 $a$")
            two = g["stages"] == 2
            for k, t in enumerate(g["tries"]):
                if k == 1:
                    s.step(f"相位裕度不足，逐步增大补偿量 $\\varepsilon$（共试算 {g['count']} 次），取 $\\varepsilon={N(t['eps'])}^\\circ$ 重新计算。")
                s.step("两级共需提供的超前角" if two else "所需最大超前角", rf"{chr(92) + 'varphi' if two else chr(92) + 'varphi_m'}=\gamma^*-\gamma_0+\varepsilon={N(g['target'])}^\circ-({N(g['g0'])}^\circ)+{N(t['eps'])}^\circ={N(t['phm'])}^\circ", "subst")
                if two:
                    s.step("每级承担一半", rf"\varphi_m=\frac{{{N(t['phm'])}^\circ}}{{2}}={N(t['phm'] / 2)}^\circ", "subst")
                s.step("由 $\\varphi_m$ 求 $a$", rf"a=\frac{{1+\sin\varphi_m}}{{1-\sin\varphi_m}}={N(t['a'])}", "subst")
                s.step("取 $\\omega_m=\\omega_c''$，由 $L_0(\\omega_c'')=-" + str(10 * g["stages"]) + "\\lg a$ 求新的截止频率", rf"L_0(\omega_c'')=-{10 * g['stages']}\lg {N(t['a'])}={N(-10 * g['stages'] * math.log10(t['a']))}\ \text{{dB}}\ \Rightarrow\ \omega_c''={N(t['wm'])}\ \text{{rad/s}}")
                s.step("验算相位裕度", rf"\gamma=180^\circ+\varphi_0(\omega_c'')+{'2' if two else ''}\varphi_m={N(t['pm'])}^\circ{chr(92) + 'ge' if t['pm'] >= g['target'] else '<'}{N(g['target'])}^\circ", "result")
        elif i == "lead_wc":
            s.sec("3. 由截止频率确定 $a$")
            s.step(f"取 $\\omega_m=\\omega_c''={N(g['wm'])}$ rad/s，原系统在该频率处的幅值", rf"L_0({N(g['wm'])})={N(g['L'])}\ \text{{dB}}")
            q = 10 * g["stages"]
            s.step(f"令 $L_0(\\omega_c'')+{q}\\lg a=0$", rf"a=10^{{{N(-g['L'])}/{q}}}={N(g['a'])}", "subst")
            s.step("最大超前角与校正后相位裕度", rf"\varphi_m=\arcsin\frac{{a-1}}{{a+1}}={N(g['ph1'])}^\circ,\quad \gamma={N(g['g0'])}^\circ+{N(g['phm'])}^\circ={N(g['pm'])}^\circ", "subst")
        elif i == "lead_T":
            s.sec("4. 确定时间常数 $T$")
            if g["stages"] == 2:
                s.step("两级网络参数相同", r"G_c(s)=K_c\left(\frac{1+aTs}{1+Ts}\right)^2")
            s.step("由 $\\omega_m=\\dfrac{1}{T\\sqrt a}$", rf"T=\frac{{1}}{{{N(g['wm'])}\sqrt{{{N(g['a'])}}}}}={N(g['T'])}\ \text{{s}},\quad aT={N(g['aT'])}\ \text{{s}}", "subst")
        elif i == "lag_wc":
            s.sec("3. 选择校正后截止频率")
            s.step(f"考虑滞后网络在 $\\omega_c''$ 处带来约 $-{N(g['lagp'])}^\\circ$ 的相角，要求原系统相角满足", rf"\varphi_0(\omega_c'')=-180^\circ+{N(g['target'])}^\circ+{N(g['lagp'])}^\circ={N(-180 + g['target'] + g['lagp'])}^\circ", "derive")
            s.step("由相频特性求得", rf"\omega_c''={N(g['wc2'])}\ \text{{rad/s}}", "result")
        elif i == "lag_b":
            s.sec("4. 确定滞后网络参数")
            s.step("原系统在 $\\omega_c''$ 处的幅值", rf"L_0({N(g['wc2'])})={N(g['L'])}\ \text{{dB}}")
            s.step("令 $20\\lg b+L_0(\\omega_c'')=0$", rf"b=10^{{-{N(g['L'])}/20}}={N(g['b'])}", "subst")
            s.step("取 $\\dfrac{1}{bT}=0.1\\omega_c''$", rf"T=\frac{{1}}{{0.1\times {N(g['wc2'])}\times {N(g['b'])}}}={N(g['T'])}\ \text{{s}},\quad bT={N(g['bT'])}\ \text{{s}}", "subst")
        elif i == "ll_wc":
            s.sec("3. 选择截止频率与超前角")
            src = {"given": "按指标要求取", "wg": "取原系统相角为 $-180^\\circ$ 处的频率作为", "wc": "取原系统截止频率附近作为"}[g["src"]]
            s.step(f"{src}校正后截止频率 $\\omega_c''={N(g['wc2'])}$ rad/s，原系统在此处的相位裕度", rf"\gamma_0(\omega_c'')={N(g['g0'])}^\circ")
            s.step(f"超前部分需提供的相角（预留 ${N(g['lagp'])}^\\circ$ 抵消滞后部分影响）", rf"\varphi_m={N(g['target'])}^\circ-({N(g['g0'])}^\circ)+{N(g['lagp'])}^\circ={N(g['phm'])}^\circ", "subst")
        elif i == "ll_lead":
            s.sec("4. 设计超前部分")
            s.step("", rf"a=\frac{{1+\sin {N(g['phm'])}^\circ}}{{1-\sin {N(g['phm'])}^\circ}}={N(g['a'])},\quad T_a=\frac{{1}}{{\omega_c''\sqrt a}}={N(g['Ta'])}\ \text{{s}},\quad aT_a={N(g['aTa'])}\ \text{{s}}", "subst")
        elif i == "ll_lag":
            s.sec("5. 设计滞后部分")
            s.step("加入超前部分后在 $\\omega_c''$ 处的幅值", rf"L=L_0(\omega_c'')+10\lg a={N(g['L0'])}+{N(10 * math.log10(g['a']))}={N(g['L'])}\ \text{{dB}}", "subst")
            s.step("由滞后部分把该幅值降到 0 dB", rf"b=10^{{-{N(g['L'])}/20}}={N(g['b'])},\quad T_b=\frac{{1}}{{0.1\omega_c''b}}={N(g['Tb'])}\ \text{{s}},\quad bT_b={N(g['bTb'])}\ \text{{s}}", "subst")

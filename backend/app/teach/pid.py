from __future__ import annotations

import math

import sympy as sp

from ..core import fmt as F
from ..core.errors import ControlLabError
from ..core import pid as C
from ..core import poly as P
from ..core import routh as R
from ..core import timeresp as T
from ..core.system import System, stability
from .base import N, Sol, poly_ex, roman


def ctype(c) -> str:
    return "P" + ("I" if c["ki"] else "") + ("D" if c["kd"] else "")


def solve(sys: System, c: dict, o: dict, tune: str = "") -> dict:
    c = {**c, "n": float(c.get("n") or 100)}
    kp, ki, kd, nf = (float(c[k]) for k in ("kp", "ki", "kd", "n"))
    ty = ctype(c)
    s = Sol(f"{ty} 控制系统分析")
    s.given(f"被控对象 $G_p(s)={sys.sym_latex()}$" + ("，" + "，".join(f"${F.sym_tex(k)}={N(sys.params.get(k, 1), 6)}$" for k in sys.names) if sys.names else ""))
    s.given(f"{ty} 控制器参数 $K_p={N(kp)}$" + (f"，$K_i={N(ki)}$" if ki else "") + (f"，$K_d={N(kd)}$（微分滤波系数 $N={N(nf)}$）" if kd else "") + "，单位负反馈")
    amp = float(o.get("setpoint", 1))
    s.given(f"目标值 $r={N(amp)}$（{'阶跃' if o.get('reference', 'step') == 'step' else '其他波形，指标按误差积分评价'}）")
    dv, td = float(o.get("disturbance", 0)), float(o.get("disturbance_time", 0) or 0)
    has_d = bool(o.get("disturbance_on")) and dv != 0
    if has_d:
        s.given(f"$t={N(td)}$ s 时在{'对象输入端' if o.get('disturbance_at', 'input') == 'input' else '输出端'}施加幅值 {N(dv)} 的阶跃扰动")
    if o.get("saturation_on"):
        s.given(f"执行器限幅 $u\\in[{N(o.get('umin', 0))},\\ {N(o.get('umax', 0))}]$，抗饱和方式：" + {"none": "无", "back": "反算法", "clamp": "条件积分"}[o.get("antiwindup", "none")])
    s.ask("控制器与闭环传递函数、稳定性", "稳态误差与暂态性能指标")
    s.formula("PID 控制律", r"u(t)=K_pe(t)+K_i\int_0^te(\tau)d\tau+K_d\frac{de(t)}{dt}")
    s.formula("控制器传递函数", r"G_c(s)=K_p+\frac{K_i}{s}+\frac{K_dNs}{s+N}", "实际微分带一阶滤波")
    if tune:
        _tuning(s, sys, c, ty, tune)
    n, d = C.controller_tf(kp, ki, kd, nf)
    s.sec("一、控制器与开环传递函数")
    s.step("代入参数", rf"G_c(s)={N(kp)}{'+' + chr(92) + 'frac{' + N(ki) + '}{s}' if ki else ''}{'+' + chr(92) + 'frac{' + N(kd * nf) + 's}{s+' + N(nf) + '}' if kd else ''}" + (rf"={F.tf_latex(n, d, 5)}" if ki or kd else ""), "subst")
    ln, ld = P.mul(n, sys.gn), P.mul(d, sys.gd)
    s.step("开环传递函数", rf"G_c(s)G_p(s)={F.zpk_latex(ln, ld)}")
    s.sec("二、闭环稳定性")
    ch = P.add(ld, ln)
    s.step("闭环特征方程 $1+G_cG_p=0$", poly_ex(ch, 5) + "=0", "derive")
    s.step("闭环极点", F.root_list(P.roots_mult(ch), "s"))
    st = stability(ch)
    s.step(f"闭环系统{st['text']}。", None, "result")
    # 用理想 PID 的特征方程求 Kp 稳定范围（劳斯）
    x = sp.Symbol("K_p")
    rt = lambda q: sp.Rational(q.numerator, q.denominator)
    try:
        rest = P.sub(n, P.scale(d, kp))
        a = P.add(ld, P.mul(rest, sys.gn))
        b = P.mul(d, sys.gn)
        L = max(len(a), len(b))
        cs = tuple(sp.Rational(0) + (rt(a[i - (L - len(a))]) if i >= L - len(a) else 0) + x * (rt(b[i - (L - len(b))]) if i >= L - len(b) else 0) for i in range(L))
        if L <= 8:
            rg = R.param_ranges(cs, "K_p")["ranges"]
            tx = r"\ \text{或}\ ".join(_rng(q) for q in rg) if rg else r"\varnothing"
            s.step(f"保持{'其余参数' if ki or kd else '控制器形式'}不变，由劳斯判据得 $K_p$ 的稳定范围", tx, "calc")
    except (ControlLabError, sp.PolynomialError, ArithmeticError):
        pass  # 高阶退化情形略去该步，其余结论不受影响
    s.sec("三、稳态误差")
    v = P.low_zeros(ld) - P.low_zeros(ln)
    s.step(f"开环含 {max(v, 0)} 个积分环节（{roman(v)} 型）" + ("，其中 1 个来自控制器的积分作用。" if ki else "。"))
    if st["state"] == "stable":
        if v >= 1:
            s.step("故对阶跃给定无静差", r"e_{ss}=0", "result")
            e0 = 0.0
        else:
            k0 = float(ln[-1] / ld[-1])
            e0 = amp / (1 + k0)
            s.step("静态位置误差系数与稳态误差", rf"K_p^\text{{pos}}=G_c(0)G_p(0)={N(k0)},\quad e_{{ss}}=\frac{{{N(amp)}}}{{1+{N(k0)}}}={N(e0)}", "subst")
        if has_d:
            # 扰动到误差：e = -Gp/(1+GcGp) d（输入端）或 -1/(1+GcGp) d（输出端）
            nn, dd2 = (P.mul(sys.gn, d), ch) if o.get("disturbance_at", "input") == "input" else (ld, ch)
            g0 = T.dcgain(nn, dd2)
            ed = -g0 * dv if g0 is not None else math.nan
            s.step("扰动引起的稳态误差由终值定理", (r"e_{ssd}=-\lim_{s\to0}\frac{G_p(s)}{1+G_c(s)G_p(s)}\cdot d" if o.get("disturbance_at", "input") == "input" else r"e_{ssd}=-\lim_{s\to0}\frac{1}{1+G_c(s)G_p(s)}\cdot d") + f"={N(ed)}", "subst")
        s.ans(rf"阶跃给定的稳态误差 $e_{{ss}}={N(e0)}$" + ("（线性分析）" if o.get("saturation_on") else ""))
    else:
        s.step("系统不稳定，稳态误差无意义。", None, "result")
    s.sec("四、暂态性能（数值仿真）")
    s.step("把被控对象、积分器和微分滤波器写成状态方程，" + ("按执行器饱和状态分段" if o.get("saturation_on") else "") + "用矩阵指数精确离散求解", r"\dot x=Ax+Bu,\quad y=Cx", "derive")
    r = C.simulate(sys, c, o)
    band = 0.05 if float(o.get("band", 0.02)) > 0.03 else 0.02
    m = C.metrics(r, o, band)
    if m["overshoot"] is not None and st["state"] == "stable":
        ts = f"{N(m['settling'])}" + r"\ \text{s}" if m["settling"] is not None else r"\text{仿真时间内未进入误差带}"
        s.step("由响应曲线读取", rf"\sigma\%={N(m['overshoot'])}\%,\quad t_s={ts}\ (\pm{N(band * 100)}\%),\quad u_{{\max}}={N(m['umax'])}", "result")
        s.step("误差积分指标", rf"\mathrm{{IAE}}=\int|e|dt={N(m['iae'])},\quad \mathrm{{ITAE}}=\int t|e|dt={N(m['itae'])}")
        s.ans(rf"$\sigma\%={N(m['overshoot'])}\%$，$t_s={ts}$（数值仿真）")
    s.ans(f"闭环系统{st['text']}")
    s.fig("pid", "目标值、输出、误差与控制量曲线")
    s.pit("比例作用加快响应、减小稳态误差，但 $K_p$ 过大会使振荡加剧甚至失稳。",
          "积分作用消除阶跃静差，但引入 $-90^\\circ$ 相角滞后，使稳定性变差。",
          "微分作用提供超前相角、抑制超调，但会放大测量噪声，实际必须加滤波。")
    if o.get("saturation_on"):
        s.pit("执行器饱和后系统是非线性的，由传递函数求得的超调量等不再成立，必须看仿真曲线；积分器在饱和期间继续累积会造成较大超调（积分饱和）。")
    return s.out()


def _rng(q) -> str:
    a, b = q["lo"], q["hi"]
    if math.isinf(a) and math.isinf(b):
        return r"K_p\in\mathbb{R}"
    if math.isinf(b):
        return f"K_p>{N(a)}"
    if math.isinf(a):
        return f"K_p<{N(b)}"
    return f"{N(a)}<K_p<{N(b)}"


ZN_TABLE = {"P": (r"0.5K_u", "", ""), "PI": (r"0.45K_u", r"\frac{T_u}{1.2}", ""), "PD": (r"0.8K_u", "", r"\frac{T_u}{8}"), "PID": (r"0.6K_u", r"\frac{T_u}{2}", r"\frac{T_u}{8}")}
RC_TABLE = {"P": (r"\frac{1}{RL}", "", ""), "PI": (r"\frac{0.9}{RL}", r"\frac{L}{0.3}", ""), "PID": (r"\frac{1.2}{RL}", "2L", "0.5L")}
CC_TABLE = {"P": (r"\frac{1}{Kr}\left(1+\frac{r}{3}\right)", "", ""), "PI": (r"\frac{1}{Kr}\left(0.9+\frac{r}{12}\right)", r"L\frac{30+3r}{9+20r}", ""),
            "PD": (r"\frac{1}{Kr}\left(\frac54+\frac{r}{6}\right)", "", r"L\frac{6-2r}{22+3r}"), "PID": (r"\frac{1}{Kr}\left(\frac43+\frac{r}{4}\right)", r"L\frac{32+6r}{13+8r}", r"\frac{4L}{11+2r}")}


def _tuning(s: Sol, sys: System, c: dict, ty: str, method: str):
    """参数整定过程。整定方法对当前对象或控制器类型不适用时说明原因。"""
    names = {"zn": "临界比例度法", **C.RC_KINDS, "itae": "ITAE 数值寻优"}
    if method not in names:
        return
    s.ask(f"用{names[method]}整定控制器参数")
    s.sec(f"参数整定（{names[method]}）")
    if method == "itae":
        s.step("在保证闭环稳定的前提下，搜索使下列目标函数最小的参数。第二项限制控制量，避免增益无限增大", r"J=\int_0^{T}t|e(t)|dt+\lambda\int_0^{T}u^2(t)dt", "derive")
        s.step("用 Nelder-Mead 单纯形法迭代，每次迭代都对闭环系统作完整仿真，超调超过 5% 时加罚，得到下面分析所用的参数附近的最优解。")
        return
    try:
        if method == "zn":
            q = C.tune_zn(sys)
            table = ZN_TABLE
            s.formula("临界比例度法", r"K_u:\ \text{使闭环等幅振荡的比例增益},\quad T_u:\ \text{振荡周期}")
            s.step("只保留比例作用，增大 $K_p$ 直到闭环等幅振荡。此时特征根在虚轴上", r"1+K_uG_p(j\omega_u)=0\ \Rightarrow\ \angle G_p(j\omega_u)=-180^\circ,\quad K_u=\frac{1}{|G_p(j\omega_u)|}", "derive")
            s.step("解得临界频率、临界增益和临界周期", rf"\omega_u={N(q['wu'])}\ \text{{rad/s}},\quad K_u={N(q['Ku'])},\quad T_u=\frac{{2\pi}}{{\omega_u}}={N(q['Tu'])}\ \text{{s}}", "calc")
        else:
            q = C.tune_reaction(sys, method)
            table = CC_TABLE if method == "cc" else RC_TABLE
            g = q["curve"]
            if g["integrating"]:
                s.step("对象含一个积分环节，开环单位阶跃响应最终按直线上升。渐近线的斜率为 $R$，它与时间轴的交点为等效滞后 $L$", rf"R=\lim_{{s\to0}}sG_p(s)={N(g['R'])},\quad L={N(g['L'])}\ \text{{s}}", "calc")
            else:
                s.step("对对象施加单位阶跃，得到 S 形响应曲线，稳态值即增益", rf"K=G_p(0)={N(g['K'])}")
                s.step("在拐点（斜率最大处）作切线，拐点位置和切线斜率为", rf"t_i={N(g['ti'])}\ \text{{s}},\quad y(t_i)={N(g['yi'])},\quad R={N(g['R'])}", "calc")
                s.step("切线与时间轴的交点为等效滞后 $L$，由切线从 0 升到 $K$ 所需时间得等效时间常数 $T$", rf"L=t_i-\frac{{y(t_i)}}{{R}}={N(g['L'])}\ \text{{s}},\quad T=\frac{{K}}{{R}}={N(g['T'])}\ \text{{s}}", "subst")
                s.step("对象可近似为带纯滞后的一阶环节", rf"G_p(s)\approx\frac{{{N(g['K'])}}}{{{N(g['T'])}s+1}}e^{{-{N(g['L'])}s}}", "result")
                if method == "cc":
                    s.step("滞后与时间常数之比", rf"r=\frac{{L}}{{T}}={N(g['L'] / g['T'])}")
    except ControlLabError as e:
        s.step(f"对当前对象不能使用该方法：{e.message}。下面按给定参数分析。", None, "result")
        return
    if ty not in table:
        s.step(f"该方法没有给出 {ty} 控制器的公式，下面按给定参数分析。", None, "result")
        return
    s.step("整定公式", None, "derive", {"head": ["控制器", "$K_p$", "$T_i$", "$T_d$"], "rows": [[k, f"${v[0]}$"] + [f"${x}$" if x else "—" for x in v[1:]] for k, v in table.items()], "changes": []})
    v, f = q[ty], table[ty]
    ti, td = (v["kp"] / v["ki"] if v["ki"] else 0), (v["kd"] / v["kp"] if v["kd"] else 0)
    s.step(f"按 {ty} 一行代入", rf"K_p={f[0]}={N(v['kp'])}" + (rf",\quad T_i={f[1]}={N(ti)}\ \text{{s}}" if ti else "") + (rf",\quad T_d={f[2]}={N(td)}\ \text{{s}}" if td else ""), "subst")
    if ti or td:
        s.step("换算为并联形式", r",\quad ".join([rf"K_i=\frac{{K_p}}{{T_i}}={N(v['ki'])}"] * bool(ti) + [rf"K_d=K_pT_d={N(v['kd'])}"] * bool(td)), "result")
    same = all(abs(float(c.get(k) or 0) - v[k]) <= 2e-3 * max(abs(v[k]), 1e-9) for k in ("kp", "ki", "kd"))
    s.ans(f"{names[method]}整定值：$K_p={N(v['kp'])}$" + (f"，$K_i={N(v['ki'])}$" if ti else "") + (f"，$K_d={N(v['kd'])}$" if td else ""))
    if v.get("stable") is False:
        s.step("经验公式不保证闭环稳定。用特征方程核对，这组整定值使闭环不稳定，不能直接使用，应减小 $K_p$、增大 $T_i$，或改用其他整定方法。", None, "result")
    s.step("以下按整定结果分析闭环性能。" if same else "当前控制器参数已在整定值基础上调整，以下按当前参数分析。")
    s.pit("整定公式是经验公式，按约 4:1 的衰减比设计，超调量通常偏大，得到的参数应作为微调起点。")

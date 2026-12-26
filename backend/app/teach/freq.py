from __future__ import annotations

import math

from ..core import fmt as F
from ..core import freq as Q
from ..core import poly as P
from ..core.system import System, stability
from .base import N, Sol
from .tf import give_system


def bode(sys: System, body: dict) -> dict:
    n, d = sys.loop
    fs = Q.factors(n, d)
    mg = Q.margins(n, d, fs)
    k, v = fs[0].k, sum(-f.sign * f.mult for f in fs if f.kind in ("integ", "diff"))
    s = Sol("伯德图绘制与稳定裕度计算")
    give_system(s, sys)
    s.ask("绘制开环对数幅频渐近特性与相频特性", "截止频率 $\\omega_c$、相位裕度 $\\gamma$、幅值裕度 $h$，并判断稳定性")
    s.formula("对数幅频与相频特性", r"L(\omega)=20\lg|G(j\omega)H(j\omega)|,\quad \varphi(\omega)=\angle G(j\omega)H(j\omega)")
    s.formula("相位裕度", r"\gamma=180^\circ+\varphi(\omega_c),\quad |G(j\omega_c)H(j\omega_c)|=1")
    s.formula("幅值裕度", r"h=\frac{1}{|G(j\omega_x)H(j\omega_x)|},\quad h(\text{dB})=-L(\omega_x),\quad \varphi(\omega_x)=-180^\circ")
    s.sec("一、化为典型环节乘积（尾一形式）")
    s.step("将开环传递函数写成时间常数形式", rf"G(s){'' if sys.unity else 'H(s)'}={F.bode_form(n, d)}", "derive")
    rows = []
    for f in fs:
        wc = N(f.wc) if f.wc else "—"
        sl = f"{f.slope:+d}" if f.wc else (f"{f.sign * f.mult * 20:+d}" if f.kind != "gain" else "0")
        ph = {"gain": "$0^\\circ$" if k > 0 else "$-180^\\circ$"}.get(f.kind) or (
            f"${f.sign * f.mult * 90}^\\circ$" if f.kind in ("integ", "diff") else
            f"$0\\to{int(f.sign * f.mult * (-1 if f.kind.endswith('_ns') else 1) * (180 if f.kind.startswith('osc') else 90))}^\\circ$")
        ex = f"（$\\zeta={N(f.zeta)}$）" if f.zeta is not None else ""
        rows.append([f.name + (f" ×{f.mult}" if f.mult > 1 else "") + ex, f"${f.latex}$", f"${wc}$" if f.wc else "—", f"${sl}$", ph])
    s.step("典型环节分解", None, "calc", {"head": ["环节", "表达式", "转折频率 (rad/s)", "斜率变化 (dB/dec)", "相角"], "rows": rows})
    s.sec("二、绘制渐近对数幅频特性")
    lk = 20 * math.log10(abs(k))
    s.step("低频段（第一个转折频率以前）由比例和积分环节决定", rf"L(\omega)=20\lg {N(abs(k))}{'' if v == 0 else ('-' if v > 0 else '+') + (str(20 * abs(v)) + r'\lg\omega')}={N(lk)}{'' if v == 0 else ('-' if v > 0 else '+') + (str(20 * abs(v)) + r'\lg\omega')}\ \text{{dB}}", "derive")
    s.step(f"低频段斜率为 ${-20 * v}$ dB/dec，其延长线过点 $(\\omega=1,\\ {N(lk)}\\ \\text{{dB}})$" + (f"，并与 0 dB 线交于 $\\omega={N(abs(k) ** (1 / v))}$。" if v > 0 else "。"), None, "subst")
    lo, hi = Q.freq_range(fs, mg)
    sg = Q.segments(fs, lo, hi)
    if len(sg) > 1:
        s.step("沿频率增大方向，每经过一个转折频率按上表改变斜率，各频段斜率为", None, "calc",
               {"head": ["频段 (rad/s)", "斜率 (dB/dec)", "右端点 $L(\\omega)$ (dB)"],
                "rows": [[("$\\omega<" + N(q["w1"]) + "$") if i == 0 else ("$\\omega>" + N(q["w0"]) + "$") if i == len(sg) - 1 else f"${N(q['w0'])}<\\omega<{N(q['w1'])}$",
                          f"${q['slope']}$", f"${N(q['y1'])}$" if i < len(sg) - 1 else "—"] for i, q in enumerate(sg)]})
    for f in fs:
        if f.zeta is not None and abs(f.zeta) < 0.5 and f.zeta != 0:
            c = -f.sign * 20 * math.log10(1 / (2 * abs(f.zeta))) * f.mult
            s.step(f"{f.name}在 $\\omega={N(f.wc)}$ 处需修正，精确值与渐近线相差", rf"\Delta L=20\lg\frac{{1}}{{2\zeta}}=20\lg\frac{{1}}{{2\times {N(abs(f.zeta))}}}={N(abs(c))}\ \text{{dB}}", "subst")
    s.sec("三、相频特性")
    ph = []
    for f in fs:
        if f.kind == "gain":
            if k < 0:
                ph.append(r"-180^\circ")
        elif f.kind in ("integ", "diff"):
            ph.append(rf"{f.sign * f.mult * 90:+d}^\circ")
        else:
            sg_ = f.sign * (-1 if f.kind.endswith("_ns") else 1)
            c = ("+" if sg_ > 0 else "-") + (str(f.mult) if f.mult > 1 else "")
            if f.kind.startswith("osc"):
                ph.append(rf"{c}\arctan\frac{{{N(2 * abs(f.zeta) / f.wc)}\omega}}{{1-{N(1 / f.wc ** 2)}\omega^2}}")
            else:
                ph.append(rf"{c}\arctan {N(f.T)}\omega" if N(f.T) != "1" else rf"{c}\arctan\omega")
    expr = "".join(ph).lstrip("+") or r"0^\circ"
    s.step("各环节相角相加" + ("（二阶环节在 $\\omega$ 大于转折频率后取 $90^\\circ\\sim180^\\circ$ 的角）" if any(f.zeta is not None for f in fs) else ""), rf"\varphi(\omega)={expr}", "derive")
    pts = sorted({f"{x:.6g}": x for x in [f.wc for f in fs if f.wc] + [c["w"] for c in mg["gain_cross"]] + [c["w"] for c in mg["phase_cross"]] + [lo * 10 ** 0.5, hi / 10 ** 0.5]}.values())
    s.step("取若干频率点计算", None, "subst", {"head": ["$\\omega$"] + [f"${N(w, 3)}$" for w in pts],
                                        "rows": [["$\\varphi(\\omega)$"] + [f"${N(float(Q.total_phase(fs, w)))}^\\circ$" for w in pts],
                                                 ["$L(\\omega)$ (dB)"] + [f"${N(float(Q.total_mag(fs, w)), 3)}$" for w in pts]]})
    s.sec("四、稳定裕度")
    wa = Q.asym_crossover(fs)
    if mg["wc"] is None:
        s.step("$L(\\omega)$ 不穿越 0 dB 线，截止频率不存在，相位裕度无定义。", None, "result")
    else:
        if wa:
            s.step("由渐近线与 0 dB 线的交点估算截止频率", rf"\omega_c'\approx {N(wa)}\ \text{{rad/s}}")
        s.step("由 $|G(j\\omega_c)H(j\\omega_c)|=1$ 精确求解（平方后为 $\\omega^2$ 的多项式方程）", r",\quad ".join(rf"\omega_c={N(c['w'])}\ \text{{rad/s}}" for c in mg["gain_cross"]))
        for c in mg["gain_cross"]:
            s.step("相位裕度", rf"\gamma=180^\circ+\varphi({N(c['w'])})=180^\circ+({N(c['phase'])}^\circ)={N(c['pm'])}^\circ", "subst")
    if mg["wg"] is None:
        s.step("$\\varphi(\\omega)$ 在有限频率内不穿越 $-180^\\circ$，幅值裕度为无穷大。", r"h=\infty", "result")
    else:
        for c in mg["phase_cross"]:
            s.step("由 $\\varphi(\\omega_x)=-180^\\circ$（即虚部为零）解得相位交叉频率及幅值裕度",
                   rf"\omega_x={N(c['w'])}\ \text{{rad/s}},\quad h=\frac{{1}}{{{N(c['mag'])}}}={N(c['gm'])}\ ,\ 20\lg h={N(c['gm_db'])}\ \text{{dB}}", "subst")
    st = stability(sys.char)
    mp = Q.min_phase(n, d)
    if mp and mg["wc"] and len(mg["gain_cross"]) == 1:
        s.step(f"开环为最小相位系统，$\\gamma={N(mg['pm'])}^\\circ{'>0' if mg['pm'] > 1e-9 else '<0' if mg['pm'] < -1e-9 else '=0'}$，故闭环系统{st['text']}。", None, "result")
    else:
        s.step(("开环为非最小相位系统，不能只凭裕度正负判稳。" if not mp else "") + f"由闭环特征根判断：系统{st['text']}。", None, "result")
    want = body.get("pm")
    picked = _by_pm(s, sys, n, d, float(want)) if want else None
    s.fig("bode", "开环对数频率特性（伯德图）")
    s.ans(rf"$\omega_c={N(mg['wc'])}$ rad/s，$\gamma={N(mg['pm'])}^\circ$" if mg["wc"] else "截止频率不存在",
          rf"$\omega_x={N(mg['wg'])}$ rad/s，$h={N(mg['gm'])}$（{N(mg['gm_db'])} dB）" if mg["wg"] else r"幅值裕度 $h=\infty$", f"闭环系统{st['text']}")
    if picked:
        s.ans(rf"使 $\gamma={N(want)}^\circ$ 的开环增益为原来的 {N(picked['mult'])} 倍，此时 $\omega_c={N(picked['wc'])}$ rad/s")
    s.pit("绘制前必须化成尾一（时间常数）形式，否则低频段高度 $20\\lg K$ 会算错。",
          "由渐近线求得的 $\\omega_c$ 是近似值，在转折频率附近误差最大可达 3 dB/环节。",
          "“$\\gamma>0$ 且 $h>1$ 则稳定”只对最小相位系统成立。")
    if any(f.kind.endswith("_ns") for f in fs):
        s.pit("右半平面零极点的幅频特性与左半平面相同，但相角变化方向相反。")
    return s.out()


def _by_pm(s: Sol, sys: System, n, d, pm: float) -> dict | None:
    """只调开环增益，使相位裕度达到给定值。"""
    s.ask(rf"只调节开环增益，使相位裕度 $\gamma={N(pm)}^\circ$")
    s.sec("五、按相位裕度确定开环增益")
    s.step("增益只使对数幅频特性上下平移，不改变相频特性。因此先由相角求新的截止频率", rf"\varphi(\omega_c^*)=-180^\circ+{N(pm)}^\circ={N(pm - 180)}^\circ", "derive")
    r = Q.gain_for_pm(n, d, pm)["solutions"]
    if not r:
        s.step("该方程没有正实数解，只调节增益达不到要求，需要加入校正装置。", None, "result")
        return None
    c = r[0]
    s.step("解得", rf"\omega_c^*={N(c['wc'])}\ \text{{rad/s}}")
    s.step("设开环增益变为原来的 $\\lambda$ 倍，由幅值条件", rf"\lambda=\frac{{1}}{{|G(j\omega_c^*)H(j\omega_c^*)|}}=\frac{{1}}{{{N(1 / c['mult'])}}}={N(c['mult'])}\quad({N(c['db'])}\ \text{{dB}})", "subst")
    p = Q.gain_param(sys)
    if p:
        v = float(sys.params.get(p, 1))
        t = F.sym_tex(p)
        s.step("对应的参数值", rf"{t}={N(c['mult'])}\times{N(v)}={N(c['mult'] * v)}", "result")
    if not (c["stable"] and c["exact"]):
        s.step("该增益下" + ("闭环系统不稳定" if not c["stable"] else "幅频特性多次穿越 0 dB 线，最小裕度出现在另一处") + "，不能采用，需要加入校正装置。", None, "result")
        return None
    return c


def nyquist(sys: System, body: dict) -> dict:
    r = Q.nyquist(sys)
    n, d = sys.loop
    fs = r["factors"]
    s = Sol("奈奎斯特稳定判据")
    give_system(s, sys)
    s.ask("概略绘制开环幅相曲线", "用奈奎斯特判据判断闭环稳定性，并求右半平面闭环极点数")
    s.formula("奈奎斯特判据", r"Z=P-R=P-2N", "$R$：$\\omega$ 由 $-\\infty\\to+\\infty$ 时曲线逆时针包围 $(-1,j0)$ 的圈数")
    s.formula("半闭合曲线穿越法", r"N=N_+-N_-", "$N_+$、$N_-$ 为 $\\omega:0\\to+\\infty$ 时对 $(-\\infty,-1)$ 段的正、负穿越次数")
    s.sec("一、开环右半平面极点数")
    s.step("开环极点", F.root_list(P.roots_mult(d), "p"))
    s.step(f"其中位于右半平面的有 $P={r['P']}$ 个" + ("，位于虚轴上的有 " + "、".join(f"$s={'0' if x == 0 else chr(92) + 'pm j' + N(x)}$（{m} 重）" for x, m in r["jw_poles"]) if r["jw_poles"] else "") + "。", None, "result")
    s.sec("二、幅相曲线的特征点")
    a, b = r["start"], r["inf"]
    s.step("起点（$\\omega\\to0^+$）", rf"|G(j0^+)|={N(a['mag'])},\quad \angle G(j0^+)={N(a['phase'])}^\circ")
    s.step("终点（$\\omega\\to\\infty$）", rf"|G(j\infty)|={N(b['mag'])},\quad \angle G(j\infty)={N(b['phase'])}^\circ")
    pc = r["margins"]["phase_cross"]
    if pc:
        for c in pc:
            s.step("令 $\\mathrm{Im}[G(j\\omega)H(j\\omega)]=0$，与负实轴交点", rf"\omega_x={N(c['w'])}\ \text{{rad/s}},\quad \mathrm{{Re}}[G(j\omega_x)H(j\omega_x)]=-{N(c['mag'])}", "subst")
    else:
        s.step("幅相曲线与负实轴在有限频率处没有交点。")
    if r["jw_poles"]:
        s.sec("三、虚轴极点的处理（补画无穷大圆弧）")
        s.step("奈氏围线在虚轴极点处取半径 $\\varepsilon\\to0$ 的右侧小半圆绕过，令 $s=p+\\varepsilon e^{j\\theta}$，$\\theta:-90^\\circ\\to+90^\\circ$", r"G(s)H(s)\approx\frac{c}{\varepsilon^{\nu}}e^{-j\nu\theta}\to\infty", "derive")
        for q in r["arcs"]:
            if q["w"] == 0:
                s.step(f"原点处有 {q['mult']} 重极点：从 $\\omega=0$（相角 ${N(q['half_start'])}^\\circ$）到 $\\omega=0^+$（相角 ${N(q['end'])}^\\circ$）顺时针补画 ${q['mult']}\\times90^\\circ={q['mult'] * 90}^\\circ$ 的无穷大圆弧。", None, "result")
            else:
                s.step(f"$s=\\pm j{N(q['w'])}$ 处有 {q['mult']} 重极点：从 $\\omega={N(q['w'])}^-$ 到 ${N(q['w'])}^+$ 顺时针补画 ${q['mult']}\\times180^\\circ={q['mult'] * 180}^\\circ$ 的无穷大圆弧。", None, "result")
    s.sec(("四" if r["jw_poles"] else "三") + "、应用判据")
    st = r["stability"]
    if r["on_critical"]:
        s.step("幅相曲线恰好通过临界点 $(-1,j0)$，闭环系统在虚轴上有特征根，圈数 $R$ 无定义。", None, "result")
        s.ans(f"曲线穿过 $(-1,j0)$，闭环系统{st['text']}")
    else:
        if r["crossings"]:
            s.step("在 $(-\\infty,-1)$ 段的穿越：" + "；".join(f"$\\omega={N(c['w'])}$ 处{c['kind']}" for c in r["crossings"]) + ("。补画的无穷大圆弧若经过负实轴，也计入穿越。" if r["jw_poles"] else "。"))
        else:
            s.step("幅相曲线在有限频率处没有穿越 $(-\\infty,-1)$ 段。" + ("补画的无穷大圆弧若经过负实轴，也计入穿越（起止于负实轴记半次）。" if r["jw_poles"] else ""))
        s.step("沿完整奈氏曲线累计 $1+G(s)H(s)$ 的辐角变化，得逆时针包围 $(-1,j0)$ 的圈数", rf"R=2N={r['R']},\quad N={N(r['N'])}")
        s.step("由奈奎斯特判据", rf"Z=P-R={r['P']}-({r['R']})={r['Z_nyq']}", "subst")
        s.step(("$Z=0$，" if r["Z_nyq"] == 0 else f"$Z={r['Z_nyq']}\\ne0$，") + f"闭环系统{st['text']}。", None, "result")
        s.step("校核：直接求闭环特征根", F.root_list(P.roots_mult(sys.char), "s") + rf"\ \Rightarrow\ Z={r['Z']}")
        s.ans(f"$P={r['P']}$，$R={r['R']}$，$Z={r['Z_nyq']}$", f"闭环系统{st['text']}")
    if r["hidden"]:
        s.pit("开环传递函数存在零极点对消，奈奎斯特曲线只反映对消后的部分，被对消的极点要单独检查。")
    s.fig("nyquist", "开环幅相曲线（奈奎斯特图）")
    s.pit("有积分环节时必须补画 $\\nu\\times90^\\circ$ 的无穷大圆弧，否则会漏计穿越。",
          "半条曲线（$\\omega:0\\to\\infty$）得到的是 $N$，$Z=P-2N$，不要漏乘 2。",
          "正穿越指相角增大（自上向下穿过负实轴），负穿越指相角减小。")
    return s.out()

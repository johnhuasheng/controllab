"""采样控制系统的解题步骤。"""
from __future__ import annotations

import math

import numpy as np
import sympy as sp

from ..core import dz as C
from ..core import fmt as F
from ..core import poly as P
from ..core import routh as R
from ..core.system import System
from .base import N, Sol, pf_expr, residues

SIG = 5


def zp(p, var="z") -> str:
    return F.poly_num(p, var, SIG)


def ztf(n, d) -> str:
    return "0" if P.is_zero(n) else zp(n) if P.deg(d) == 0 else rf"\frac{{{zp(n)}}}{{{zp(d)}}}"


def zfac(n, d) -> str:
    """因式分解形式。"""
    k, a = F.factored(n, SIG, "z")
    kd, b = F.factored(d, SIG, "z")
    c = N(k / kd, SIG)
    top = a if a and c == "1" else c + a
    return rf"\frac{{{F.strip_paren(top)}}}{{{F.strip_paren(b)}}}" if b else top


def lin(e, var: sp.Symbol | None) -> str:
    """单参数有理式，数值保留五位有效数字。"""
    e = sp.cancel(sp.sympify(e))
    if not e.free_symbols:
        return N(float(e), SIG)
    if var is None or e.free_symbols != {var}:
        return sp.latex(e.evalf(SIG))
    n, d = (sp.Poly(q, var) for q in sp.fraction(sp.together(e)))
    k = d.LC()
    t = lambda p: F.poly_num([float(c / k) for c in p.all_coeffs()], F.sym_tex(str(var)), SIG)
    return t(n) if d.degree() == 0 else rf"\frac{{{t(n)}}}{{{t(d)}}}"


def spoly(cs, name: str | None, var: str) -> str:
    x = sp.Symbol(name) if name else None
    n, out = len(cs) - 1, []
    for i, c in enumerate(cs):
        if c == 0:
            continue
        t = lin(c, x)
        if sp.sympify(c).free_symbols and ("+" in t or "-" in t[1:]) and i < n:
            t = f"({t})"
        v = "" if i == n else var if i == n - 1 else f"{var}^{{{n - i}}}"
        out.append((t[:-1] if v and t in ("1", "-1") else t) + v)
    return F._join(out)


def range_tex(name: str, r: dict) -> str:
    nm, a, b = F.sym_tex(name), r["lo"], r["hi"]
    if math.isinf(a) and math.isinf(b):
        return rf"-\infty<{nm}<\infty"
    return f"{nm}>{N(a, SIG)}" if math.isinf(b) else f"{nm}<{N(b, SIG)}" if math.isinf(a) else f"{N(a, SIG)}<{nm}<{N(b, SIG)}"


def _z_terms(n, d, T) -> str | None:
    """逐项查 z 变换表；含表外形式时返回 None。"""
    rr = residues(n, d)
    big = max(abs(a) for _, _, a in rr)
    out = []
    for p, k, a in rr:
        if p.imag < 0 or abs(a) < 1e-12 * big:
            continue
        q = np.exp(p * T)
        if p.imag:
            if k > 1:
                return None
            top = [2 * a.real, -2 * (a * q.conjugate()).real, 0]
            sg = "-" if top[0] < 0 else ""
            out.append(sg + rf"\frac{{{zp([-v for v in top] if sg else top)}}}{{{zp([1, -2 * q.real, abs(q) ** 2])}}}")
            continue
        q, a = q.real, a.real
        c = {1: a, 2: a * T * q, 3: a * T * T * q / 2}.get(k)
        if c is None:
            return None
        base = zp([1, -q])
        sg, m = "-" if c < 0 else "", N(abs(c), SIG)
        m = "" if m == "1" else m
        out.append(sg + (rf"\frac{{{m}z}}{{{base}}}" if k == 1 else rf"\frac{{{m}z}}{{({base})^2}}" if k == 2 else rf"\frac{{{m}z({zp([1, q])})}}{{({base})^3}}"))
    return F._join(out)


REF = {"step": ("阶跃输入", "r(t)={}\\cdot 1(t)"), "ramp": ("斜坡输入", "r(t)={}t"), "parabola": ("加速度输入", r"r(t)=\frac{{{}}}{{2}}t^2")}


def solve(q: dict, system: dict) -> dict:
    l = C.Loop(q, system)
    T, kind, amp = l.T, q.get("input", "step"), float(q.get("amplitude", 1))
    d = Sol("采样控制系统分析" if l.plant else "离散系统分析")
    H1 = not l.plant or l.plant.hs == (C.ONE, C.ONE)
    GH = "G(z)" if H1 else "GH(z)"
    if l.plant:
        y: System = l.plant.y
        d.given(rf"被控对象 $G(s)={y.sym_latex()}$" + ("，单位反馈" if H1 else rf"，$H(s)={y.sym_latex('H')}$"))
        if y.names:
            d.given("参数取值：" + "，".join(f"${F.sym_tex(x)}={N(y.params.get(x, 1), 6)}$" for x in y.names))
        d.given(f"误差信号每隔 $T={N(T)}$ s 采样一次，" + ("经零阶保持器作用于对象" if l.zoh else "采样后直接作用于对象，无保持器"))
        d.ask("开环脉冲传递函数")
    else:
        d.given(rf"开环脉冲传递函数 $G(z)={ztf(*l.G)}$，单位反馈，采样周期 $T={N(T)}$ s" + (f"（${F.sym_tex(l.name)}={N(l.value)}$）" if l.name else ""))
    d.ask("闭环脉冲传递函数与稳定性", "稳态误差", "采样时刻的输出响应")
    if l.name:
        d.ask(f"使系统稳定的 ${F.sym_tex(l.name)}$ 的范围")
    if l.plant:
        d.formula("带零阶保持器的脉冲传递函数" if l.zoh else "脉冲传递函数", r"G(z)=(1-z^{-1})\,\mathcal{Z}\left[\frac{G(s)}{s}\right]" if l.zoh else r"G(z)=\mathcal{Z}[G(s)]")
    d.formula("闭环脉冲传递函数", rf"\Phi(z)=\frac{{G(z)}}{{1+{GH}}}")
    d.formula("稳定条件", r"|z_i|<1", "全部闭环极点位于单位圆内")
    d.formula("双线性变换", r"z=\frac{w+1}{w-1}", "单位圆内部对应 w 左半平面")

    if l.plant:
        _pulse(d, l, H1, GH)
    d.sec("闭环脉冲传递函数")
    d.step(f"代入 $\\Phi(z)=\\dfrac{{G(z)}}{{1+{GH}}}$", rf"\Phi(z)={ztf(l.phi, l.char)}", "subst")
    d.step("闭环特征方程", rf"D(z)={zp(l.char)}=0", "derive")

    d.sec("稳定性")
    st = C.stability(l.char)
    if P.deg(l.char):
        rs = P.roots_mult(l.char)
        d.step("解特征方程得闭环极点", F.root_list(rs, "z"))
        d.step("各极点的模", r",\quad ".join(rf"|z|={N(abs(r), SIG)}" for r, _ in rs if r.imag >= 0), "calc")
    d.step(f"系统{st['text']}。", None, "result")
    _w_check(d, l)
    if 2 <= P.deg(l.char) <= 5:
        _jury(d, l)
    rng = l.gain_range()
    if rng:
        _range(d, l, rng)
    _locus(d, l)

    d.sec("稳态误差")
    c = l.constants()
    v = c["type"]
    inf = lambda x: r"\infty" if math.isinf(x) else N(x, SIG)
    d.step(f"${GH}$ 在 $z=1$ 处有 {max(v, 0)} 个极点，系统为 {max(v, 0)} 型。", None, "derive")
    d.step("静态误差系数", rf"K_p=\lim_{{z\to1}}{GH}={inf(c['Kp'])},\quad K_v=\lim_{{z\to1}}(z-1){GH}={inf(c['Kv'])},\quad K_a=\lim_{{z\to1}}(z-1)^2{GH}={inf(c['Ka'])}")
    nm, rt = REF[kind]
    fm = {"step": r"\frac{R}{1+K_p}", "ramp": r"\frac{RT}{K_v}", "parabola": r"\frac{RT^2}{K_a}"}[kind]
    e = l.ess(kind, amp)
    if e is None:
        d.step("系统不稳定，稳态误差没有意义。" if st["state"] == "unstable" else "系统临界稳定，不能用终值定理求稳态误差。", None, "result")
    else:
        d.step(f"{nm} ${rt.format("" if amp == 1 and kind != "parabola" else N(amp)).replace("=" + chr(92) + "cdot ", "=")}$ 作用下", rf"e_{{ss}}={fm}={inf(e)}", "result")

    d.sec("采样时刻的输出")
    _response(d, l, q, kind, amp)
    d.fig("dz", "输出响应与 z 平面根轨迹")
    d.ans(rf"$\Phi(z)={ztf(l.phi, l.char)}$", f"系统{st['text']}")
    if rng:
        nm = F.sym_tex(l.name)
        d.ans(f"稳定范围：${r' \text{ 或 } '.join(range_tex(l.name, r) for r in rng['ranges'])}$" if rng["ranges"] else f"不存在使系统稳定的 ${nm}$")
    if e is not None:
        d.ans(f"{REF[kind][0]}下的稳态误差 $e_{{ss}}={inf(e)}$")
    d.pit("判断稳定看极点是否在单位圆内，不是看实部的正负。", "在 $w$ 域才能使用劳斯判据，不能对 $D(z)$ 直接列劳斯表。")
    if l.plant:
        d.pit(r"$\mathcal{Z}[G_1(s)G_2(s)]\ne G_1(z)G_2(z)$，两环节之间没有采样开关时必须先相乘再取 $z$ 变换。", "同一对象采样周期变长，稳定裕度下降，连续系统稳定时采样系统也可能不稳定。")
    return d.out()


def _pulse(d: Sol, l: C.Loop, H1: bool, GH: str):
    T = l.T
    n, dd = P.gcd_cancel(*l.plant.y.loop)[:2]
    d.sec("开环脉冲传递函数")
    s1 = P.poly([1, 0])
    nn, den = (n, P.mul(dd, s1)) if l.zoh else (n, dd)
    lhs = (r"\frac{G(s)}{s}" if H1 else r"\frac{G(s)H(s)}{s}") if l.zoh else ("G(s)" if H1 else "G(s)H(s)")
    a = [0] * (len(den) - len(nn)) + list(nn)
    if a[0] == 0:
        d.step("作部分分式展开", rf"{lhs}={F.zpk_latex(nn, den)}={pf_expr(nn, den, SIG)}", "derive")
        t = _z_terms(nn, den, T)
        if t:
            d.step(f"查 $z$ 变换表，代入 $T={N(T)}$", rf"\mathcal{{Z}}\left[{lhs}\right]={t}", "subst")
        else:
            d.step("展开式含有常用变换表之外的重极点项，用留数法求其 $z$ 变换。")
    d.step("乘以 $(1-z^{-1})$ 并整理" if l.zoh else "通分整理", rf"{GH}={ztf(*l.L)}", "result")
    if P.deg(l.L[0]) and not P.is_zero(l.L[0]):
        d.step("写成零极点形式", rf"{GH}={zfac(*l.L)}")
    if not H1:
        d.step("前向通道单独取 $z$ 变换", rf"G(z)={ztf(*l.G)}", "calc")


def _w_check(d: Sol, l: C.Loop):
    cs = [sp.Rational(c.numerator, c.denominator) for c in l.char]
    if len(cs) < 2:
        return
    w = C.w_poly(cs)
    if w[0] == 0:
        d.step("$D(1)=0$，$z=1$ 是特征根，对应 $w=\\infty$，此时不能用 $w$ 域劳斯判据。")
        return
    if w[0] < 0:
        w = [-c for c in w]
    d.step(r"用双线性变换校核。令 $z=\dfrac{w+1}{w-1}$ 并去分母", rf"D(w)={F.poly_num([float(c) for c in w], 'w', SIG)}=0", "derive")
    t = R.build_table(tuple(w))
    n = t["n"]
    rows = [[f"$w^{{{n - i}}}$"] + [f"${lin(v, None)}$" if j <= (n - i) // 2 else "" for j, v in enumerate(r)] for i, r in enumerate(t["rows"])]
    k, where, _ = R.sign_changes(R.first_col(t))
    d.step("劳斯表", None, "calc", {"head": [], "rows": rows, "changes": where})
    d.step(f"首列符号变化 {k} 次，" + (f"有 {k} 个特征根在单位圆外。" if k else "没有特征根在单位圆外" + ("，但出现了全零行，单位圆上有特征根。" if any(e["type"] == "zero_row" for e in t["events"]) else "。")) + "与直接求根的结论一致。")


def _jury(d: Sol, l: C.Loop):
    n = P.deg(l.char)
    D1, Dm = float(P.val(l.char, 1.0)), float(P.val(l.char, -1.0)) * (-1) ** n
    rows = C.jury(l.char)
    d.step("也可用朱利判据，条件为", rf"D(1)={N(D1, SIG)}>0,\quad (-1)^{{{n}}}D(-1)={N(Dm, SIG)}>0,\quad |a_0|={N(abs(rows[0][0]), SIG)}<a_{{{n}}}={N(rows[0][-1], SIG)}")
    ok = D1 > 0 and Dm > 0 and abs(rows[0][0]) < rows[0][-1]
    if len(rows) > 1:
        tb = [[f"$z^{{{j}}}$" for j in range(n + 1)]]
        d.step("朱利表（偶数行是上一行的逆序，略去）", None, "calc", {"head": [], "rows": tb + [[f"${N(v, SIG)}$" for v in r] + [""] * (n + 1 - len(r)) for r in rows], "changes": []})
        d.step("从第二行起，每行首元素的绝对值应大于末元素的绝对值", r",\quad ".join(rf"{N(abs(r[0]), SIG)}{'>' if abs(r[0]) > abs(r[-1]) else r'\le'} {N(abs(r[-1]), SIG)}" for r in rows[1:]))
        ok = ok and all(abs(r[0]) > abs(r[-1]) for r in rows[1:])
    d.step("全部条件成立，系统稳定。" if ok else "条件不全成立，系统不稳定或临界稳定。")


def _range(d: Sol, l: C.Loop, rng: dict):
    x, nm = sp.Symbol(l.name), F.sym_tex(l.name)
    d.sec(f"参数 ${nm}$ 的稳定范围")
    d.step(f"保留 ${nm}$，特征方程为", rf"D(z)={spoly(l.sym, l.name, 'z')}=0", "derive")
    d.step("作双线性变换", rf"D(w)={spoly(C.w_poly(l.sym), l.name, 'w')}=0", "derive")
    d.step("劳斯表首列各元素大于零", r",\quad ".join(lin(c["expr"], x) + ">0" for c in rng["conditions"]) or None, "calc")
    if not rng["ranges"]:
        d.step(f"没有 ${nm}$ 能同时满足各条件。", None, "result")
        return
    d.step("取交集", r"\ \text{或}\ ".join(range_tex(l.name, r) for r in rng["ranges"]), "result")
    for r in rng["ranges"]:
        for v in (r["lo"], r["hi"]):
            if math.isinf(v):
                continue
            z = [u for u in np.roots([float(sp.sympify(c).subs(x, v)) for c in l.sym]) if abs(abs(u) - 1) < 1e-5 and u.imag >= -1e-9]
            if z and abs(z[0] - 1) > 1e-5:
                d.step(f"${nm}={N(v, SIG)}$ 时闭环极点到达单位圆，$z={F.cplx(complex(z[0]) if z[0].imag > 1e-7 else complex(round(z[0].real, 9)))}$，系统等幅振荡，振荡频率为", rf"\omega=\frac{{\angle z}}{{T}}={N(abs(np.angle(z[0])) / l.T)}\ \text{{rad/s}}")


def _locus(d: Sol, l: C.Loop):
    from .rlocus import seg_tex

    r = l.locus()
    if not r:
        return
    L, nm = r["L"], F.sym_tex(r["name"])
    d.sec("z 平面根轨迹")
    d.step(f"特征方程写成 $1+{nm}\\dfrac{{B(z)}}{{A(z)}}=0$。它与 s 域的形式相同，绘制法则全部适用，只是稳定边界由虚轴变为单位圆" + ("" if l.name == r["name"] else f"。这里 ${nm}$ 为附加增益，当前系统对应 ${nm}=1$"), rf"1+{nm}\,\frac{{{zp(L.B)}}}{{{zp(L.A)}}}=0", "derive")
    d.step(f"起点（${nm}=0$）为开环极点", F.root_list(L.poles, "z"))
    q = P.deg(L.A) - P.deg(L.B)
    if L.zeros:
        d.step(f"终点（${nm}\\to\\infty$）为开环零点" + (f"，另有 {q} 条趋于无穷远" if q > 0 else ""), F.root_list(L.zeros, "z"))
    elif q > 0:
        d.step(f"没有开环零点，{q} 条分支都趋于无穷远。")
    d.step("实轴上的根轨迹区间", seg_tex(r["segments"]) or r"\text{无}")
    for b in r["breakaway"]:
        if b["K"] > 0 and b["im"] == 0:
            d.step(f"由 $\\dfrac{{dK}}{{dz}}=0$ 求得{b['kind']}", rf"d={N(b['re'], SIG)},\quad {nm}={N(b['K'], SIG)}", "calc")
    for c in r["cross"]:
        z = complex(c["re"], c["im"]) if c["im"] > 1e-7 else complex(round(c["re"], 9))
        d.step(f"根轨迹在 ${nm}={N(c['K'], SIG)}$ 时穿过单位圆", rf"z={F.cplx(z)}" + (r",\quad |z|=1" if c["im"] > 1e-7 else ""), "result")
    if not r["cross"]:
        d.step(f"${nm}$ 由 0 增大到无穷的过程中，根轨迹不穿过单位圆。", None, "result")


def _response(d: Sol, l: C.Loop, q: dict, kind: str, amp: float):
    n = P.deg(l.char)
    a = [float(c / l.char[0]) for c in l.char]
    b = [0.0] * (n + 1 - len(l.phi)) + [float(c / l.char[0]) for c in l.phi]

    def term(c, v, i):
        if c == 0:
            return None
        k = N(c, SIG)
        k = k[:-1] if k in ("1", "-1") else k
        return k + (f"{v}(k)" if i == 0 else f"{v}(k-{i})")

    rhs = [t for t in [term(-a[i], "c", i) for i in range(1, n + 1)] + [term(b[i], "r", i) for i in range(n + 1)] if t]
    d.step("由 $\\Phi(z)$ 写出差分方程（零初始条件）", rf"c(k)={F._join(rhs)}", "derive")
    s = l.simulate({**q, "compare": False})
    m = min(8, s["N"]) + 1
    d.step("逐步递推", None, "calc", {"head": ["$k$"] + [str(i) for i in range(m)], "rows": [["$r(k)$"] + [f"${N(v)}$" for v in s["r"][:m]], ["$c(k)$"] + [f"${N(v)}$" for v in s["c"][:m]]], "changes": []})
    z1 = P.poly([1, -1])
    T = l.T
    num, den = {"step": ([1], z1), "ramp": ([T], P.mul(z1, z1)), "parabola": ([T * T / 2, T * T / 2], P.mul(z1, P.mul(z1, z1)))}[kind]
    num, den = P.mul(P.scale(l.phi, amp), P.poly(num)), P.mul(l.char, den)
    if P.deg(den) > 6:
        return
    rr = residues(num, den)
    big = max(abs(x) for *_, x in rr)
    rr = [t for t in rr if abs(t[2]) > 1e-10 * big and t[0].imag >= 0]
    if any(k > 2 or abs(p) < 1e-9 or (k > 1 and p.imag) for p, k, _ in rr):
        return
    out = []
    for p, k, x in rr:
        if p.imag:
            ph = np.degrees(np.angle(x))
            rp = N(abs(p), SIG)
            out.append(rf"{N(2 * abs(x), SIG)}{'' if rp == '1' else rf'({rp})^k'}\cos({N(np.degrees(np.angle(p)), SIG)}^\circ k{'+' if ph >= 0 else '-'}{N(abs(ph), SIG)}^\circ)")
        else:
            c, base = x.real, p.real
            if k == 2:
                c /= base
            v = N(c, SIG)
            pw = "" if base == 1 else rf"({N(base, SIG)})^k"
            suf = ("k" if k == 2 else "") + pw
            out.append((v[:-1] if suf and v in ("1", "-1") else v) + suf)
    d.step(r"对 $\dfrac{C(z)}{z}$ 作部分分式展开并取 $z$ 反变换，得通式", rf"c(kT)={F._join(out)}", "result")

"""非线性系统（描述函数法、相平面法）的解题步骤。"""
from __future__ import annotations

import math

import numpy as np

from ..core import fmt as F
from ..core import nl as C
from ..core import poly as P
from .base import N, Sol

SIG = 5


def params_tex(e: C.NL) -> str:
    M, h, k = N(e.M), N(e.h), N(e.k)
    return {"relay": f"M={M}", "relay_dz": rf"M={M},\ h={h}", "relay_hys": rf"M={M},\ h={h}", "sat": rf"k={k},\ a={h}",
            "dead": rf"k={k},\ \Delta={h}", "backlash": rf"k={k},\ b={h}"}[e.kind]


def df_tex(e: C.NL) -> str:
    return {
        "relay": r"N(A)=\frac{4M}{\pi A}",
        "relay_dz": r"N(A)=\frac{4M}{\pi A}\sqrt{1-\left(\frac{h}{A}\right)^2},\quad A\ge h",
        "relay_hys": r"N(A)=\frac{4M}{\pi A}\sqrt{1-\left(\frac{h}{A}\right)^2}-j\frac{4Mh}{\pi A^2},\quad A\ge h",
        "sat": r"N(A)=\frac{2k}{\pi}\left[\arcsin\frac{a}{A}+\frac{a}{A}\sqrt{1-\left(\frac{a}{A}\right)^2}\right],\quad A\ge a",
        "dead": r"N(A)=\frac{2k}{\pi}\left[\frac{\pi}{2}-\arcsin\frac{\Delta}{A}-\frac{\Delta}{A}\sqrt{1-\left(\frac{\Delta}{A}\right)^2}\right],\quad A\ge\Delta",
        "backlash": r"N(A)=\frac{k}{\pi}\left[\frac{\pi}{2}+\arcsin\left(1-\frac{2b}{A}\right)+2\left(1-\frac{2b}{A}\right)\sqrt{\frac{b}{A}\left(1-\frac{b}{A}\right)}\right]+j\frac{4kb}{\pi A}\left(\frac{b}{A}-1\right),\quad A\ge b",
    }[e.kind]


OUT = {
    "relay": ("输出是与输入同相的方波，关于原点奇对称，$A_1=0$，只需计算 $B_1$", r"B_1=\frac{4}{\pi}\int_0^{\pi/2}M\sin\omega t\,d(\omega t)=\frac{4M}{\pi}"),
    "relay_dz": (r"输入超过 $h$ 后才有输出，导通角从 $\psi=\arcsin\dfrac{h}{A}$ 开始，$A_1=0$", r"B_1=\frac{4}{\pi}\int_{\psi}^{\pi/2}M\sin\omega t\,d(\omega t)=\frac{4M}{\pi}\cos\psi=\frac{4M}{\pi}\sqrt{1-\left(\frac{h}{A}\right)^2}"),
    "relay_hys": (r"输出为方波，相位滞后 $\psi=\arcsin\dfrac{h}{A}$，因此 $A_1\ne0$", r"A_1=-\frac{4M}{\pi}\sin\psi=-\frac{4Mh}{\pi A},\quad B_1=\frac{4M}{\pi}\cos\psi=\frac{4M}{\pi}\sqrt{1-\left(\frac{h}{A}\right)^2}"),
    "sat": (r"在 $\psi=\arcsin\dfrac{a}{A}$ 以内按直线输出，以外保持 $ka$，$A_1=0$", r"B_1=\frac{4}{\pi}\left[\int_0^{\psi}kA\sin^2\omega t\,d(\omega t)+\int_{\psi}^{\pi/2}ka\sin\omega t\,d(\omega t)\right]=\frac{2kA}{\pi}\left[\psi+\frac{a}{A}\sqrt{1-\left(\frac{a}{A}\right)^2}\right]"),
    "dead": (r"在 $\psi=\arcsin\dfrac{\Delta}{A}$ 以内输出为零，以外为 $k(A\sin\omega t-\Delta)$，$A_1=0$", r"B_1=\frac{4}{\pi}\int_{\psi}^{\pi/2}k(A\sin\omega t-\Delta)\sin\omega t\,d(\omega t)=\frac{2kA}{\pi}\left[\frac{\pi}{2}-\psi-\frac{\Delta}{A}\sqrt{1-\left(\frac{\Delta}{A}\right)^2}\right]"),
    "backlash": (r"输入反向后，要先走完宽度为 $2b$ 的间隙，输出才跟随变化，输出相位滞后，$A_1$ 与 $B_1$ 都不为零", r"A_1=\frac{4kb}{\pi}\left(\frac{b}{A}-1\right),\quad B_1=\frac{kA}{\pi}\left[\frac{\pi}{2}+\arcsin\left(1-\frac{2b}{A}\right)+2\left(1-\frac{2b}{A}\right)\sqrt{\frac{b}{A}\left(1-\frac{b}{A}\right)}\right]"),
}


def _c(z, dg=SIG) -> str:
    z = complex(z)
    if abs(z.imag) < 1e-7 * abs(z):
        z = complex(z.real, 0)
    return F.cplx(z, dg)


def _freq(s: C.Sys) -> list[float]:
    """Im G(jω)=0 的正根。"""
    n, d = P.fl(s.n).astype(complex), P.fl(s.d).astype(complex)
    j = lambda p: p * (1j ** np.arange(len(p) - 1, -1, -1))
    im = np.trim_zeros(np.where(np.abs(np.polymul(j(n), np.conj(j(d))).imag) < 1e-13, 0, np.polymul(j(n), np.conj(j(d))).imag), "f")
    r = np.roots(im) if len(im) > 1 else np.array([])
    return sorted(float(v.real) for v in r if abs(v.imag) < 1e-7 * abs(v) and v.real > 1e-9)


def solve(q: dict, system: dict) -> dict:
    s = C.Sys(q, system)
    e = s.nl
    cy = s.cycles()
    kind, text = s.verdict(cy)
    d = Sol("非线性系统的描述函数分析" + ("与相平面分析" if s.phase_ok else ""))
    H1 = s.y.unity
    GH = "G" if H1 else "GH"
    d.given(f"非线性环节为{C.KINDS[e.kind]}，${params_tex(e)}$", rf"线性部分 $G(s)={s.y.sym_latex()}$" + ("，单位负反馈" if H1 else rf"，$H(s)={s.y.sym_latex('H')}$"))
    if s.y.names:
        d.given("参数取值：" + "，".join(f"${F.sym_tex(x)}={N(s.y.params.get(x, 1), 6)}$" for x in s.y.names))
    d.ask("非线性环节的描述函数", "判断系统是否产生自激振荡，并求振幅和频率")
    d.formula("描述函数", r"N(A)=\frac{B_1+jA_1}{A}", "只取输出的基波分量，要求线性部分有良好的低通特性")
    d.formula("自激振荡条件", rf"{GH}(j\omega)=-\frac{{1}}{{N(A)}}")
    d.formula("极限环稳定性", r"A\uparrow:\ \text{不稳定区}\to\text{稳定区}\ \Rightarrow\ \text{振荡稳定}", "振幅增大时由不稳定区进入稳定区的交点，对应稳定的自激振荡。线性部分为最小相位时，不稳定区就是幅相曲线包围的区域")

    d.sec("一、描述函数")
    t, b = OUT[e.kind]
    d.step(r"设输入 $e(t)=A\sin\omega t$。" + t, b, "derive")
    d.step("除以输入幅值，得描述函数", df_tex(e), "result")
    _trend(d, e)

    d.sec("二、线性部分的幅相特性")
    d.step("开环频率特性", rf"{GH}(j\omega)=\left.{F.zpk_latex(s.n, s.d, SIG)}\right|_{{s=j\omega}}", "subst")
    ws = _freq(s)
    if kind == "center":
        d.step("$-1/N(A)$ 在实轴上。线性部分无阻尼，幅相曲线也落在实轴上，两者重合。")
    elif e.kind not in ("relay_hys", "backlash"):
        if ws:
            for w in ws[:3]:
                d.step("$-1/N(A)$ 在实轴上，故求幅相曲线与实轴的交点。令虚部为零", rf"\omega={N(w, SIG)}\ \text{{rad/s}},\quad {GH}(j\omega)={_c(s.G(w))}")
        else:
            d.step(r"$\omega$ 取任何有限正值时虚部都不为零，幅相曲线与实轴没有交点。")

    d.sec("三、自激振荡分析")
    if cy:
        for i, c in enumerate(cy, 1):
            g = complex(s.G(c["w"]))
            if e.kind in ("relay_hys", "backlash"):
                d.step(f"$-1/N(A)$ 不在实轴上，令实部、虚部分别相等并用数值方法联立求解，得第 {i} 个交点", rf"A_{{{i}}}={N(c['A'], SIG)},\quad \omega_{{{i}}}={N(c['w'], SIG)}\ \text{{rad/s}}")
            elif e.kind == "relay":
                d.step("令两者相等", rf"\frac{{\pi A}}{{4M}}={N(-g.real, SIG)}\ \Rightarrow\ A=\frac{{4\times {N(e.M)}\times {N(-g.real, SIG)}}}{{\pi}}={N(c['A'], SIG)}")
            else:
                d.step(f"由 $N(A)=-1/{GH}(j\\omega)$ 解出第 {i} 个交点的幅值", rf"N(A)={N(-1 / g.real, SIG)}\ \Rightarrow\ A_{{{i}}}={N(c['A'], SIG)},\quad \omega_{{{i}}}={N(c['w'], SIG)}\ \text{{rad/s}}")
            d.step("校核", rf"-\frac{{1}}{{N({N(c['A'], SIG)})}}={_c(-1 / complex(e.N(c['A'])))},\quad {GH}(j{N(c['w'], SIG)})={_c(g)}")
            if c["stable"]:
                d.step("判断稳定性：振幅受扰动略增时，工作点移出不稳定区，振荡衰减；振幅略减时，工作点进入不稳定区，振荡增强。两种情况都回到原振幅，该自激振荡稳定。", None, "result")
            else:
                d.step("判断稳定性：" + ("振幅受扰动略增时，工作点进入不稳定区，振荡继续增大；略减时振荡衰减。该极限环不稳定，实际中观察不到，只是收敛与发散的分界。" if not c["grow"] else "该交点附近仍有其他不稳定的特征根，振荡不能维持。"), None, "result")
    elif kind == "center":
        d.step("每个振幅 $A$ 都有一个频率 $\\omega$ 满足自激振荡条件，因此没有孤立的极限环。" + text + "。", None, "result")
    else:
        d.step(r"$1+N(A)" + GH + r"(j\omega)=0$ 没有实数解。" + text + "。", None, "result")
    if cy:
        d.step(text + "。", None, "result")
    st = [c for c in cy if c["stable"]]
    sim = s.simulate(q, cy)
    m = sim["measured"]
    if m and st:
        c = min(st, key=lambda c: abs(c["A"] - m["A"]))
        d.step("用时域仿真校核。对非线性方程直接求解，稳态振荡的实测值为", rf"A={N(m['A'])},\quad \omega={N(m['w'])}\ \text{{rad/s}}")
        d.step(f"与描述函数法相比，振幅相差 {N(100 * abs(c['A'] - m['A']) / m['A'], 2)}%，频率相差 {N(100 * abs(c['w'] - m['w']) / m['w'], 2)}%，差别来自被忽略的高次谐波。")
    elif st and s.biased(q):
        d.step(s.BIAS + "。按当前给定值仿真，没有进入自激振荡。")
    elif st:
        d.step("按当前初始条件仿真，没有进入自激振荡。" if len(cy) > 1 or e.amin else "在当前仿真时长内还没有形成等幅振荡，可延长仿真时间。")
    if st:
        for c in st:
            d.ans(("零输入（$r=0$）时，" if s.biased(q) else "") + f"系统产生稳定的自激振荡，非线性环节输入端振幅 $A={N(c['A'])}$，频率 $\\omega={N(c['w'])}$ rad/s，周期 ${N(2 * math.pi / c['w'])}$ s")
    else:
        d.ans(text)
    for c in cy:
        if not c["stable"]:
            d.ans(f"不稳定极限环：$A={N(c['A'])}$，$\\omega={N(c['w'])}$ rad/s")
    if s.phase_ok:
        _phase(d, s, float(q.get("r") or 0))
    d.fig("nl", "负倒描述函数、幅相曲线与响应")
    d.pit("描述函数法是近似方法，线性部分低通特性越好越准确，一阶、二阶线性部分的结论要用相平面或仿真核对。",
          "$A$ 是非线性环节输入端的振幅，不是系统输出端的振幅。", "两条曲线相交不等于一定有自激振荡，还要判断交点是否稳定。")
    return d.out()


def _trend(d: Sol, e: C.NL):
    a = e.amin
    A = [0.5, 1, 2, 5, 10] if a == 0 else [a * x for x in ((1.05, math.sqrt(2), 2, 5, 10) if e.kind in ("relay_hys", "backlash") else (1.05, 1.2, math.sqrt(2), 2, 3, 5, 10))]
    v = [complex(e.N(x)) for x in A]
    cplx = e.kind in ("relay_hys", "backlash")
    rows = [["$N(A)$"] + [f"${_c(x, 3) if cplx else N(x.real)}$" for x in v], ["$-1/N(A)$"] + [f"${_c(-1 / x, 3) if cplx else N(-1 / x.real)}$" for x in v]]
    head = ["$A$"] + [N(x) for x in A]
    if cplx:  # 复数较长，改为竖排
        head, *rows = [list(r) for r in zip(head, *rows)]
    d.step("负倒描述函数随 $A$ 的变化", None, "calc", {"head": head, "rows": rows, "changes": []})
    d.step({
        "relay": r"$A$ 由 0 增大到 $\infty$ 时，$-1/N(A)$ 从原点沿负实轴移向 $-\infty$。",
        "relay_dz": rf"$A=\sqrt2h={N(math.sqrt(2) * e.h)}$ 时 $N(A)$ 取最大值 $\dfrac{{2M}}{{\pi h}}={N(2 * e.M / math.pi / e.h) if e.h else ''}$，$-1/N(A)$ 先由 $-\infty$ 沿负实轴移到 $-{N(math.pi * e.h / 2 / e.M) if e.M else ''}$，再返回 $-\infty$。",
        "relay_hys": rf"$-1/N(A)$ 的虚部恒为 $-\dfrac{{\pi h}}{{4M}}={N(-math.pi * e.h / 4 / e.M) if e.M else ''}$，图像是一条平行于实轴的直线，从 $A=h$ 处向左延伸。",
        "sat": rf"$A\le a$ 时 $N=k$；$A$ 增大时 $N(A)$ 减小，$-1/N(A)$ 从 $-1/k={N(-1 / e.k) if e.k else ''}$ 沿负实轴移向 $-\infty$。",
        "dead": rf"$A\le\Delta$ 时 $N=0$；$A$ 增大时 $N(A)$ 趋近于 $k$，$-1/N(A)$ 从 $-\infty$ 沿负实轴移向 $-1/k={N(-1 / e.k) if e.k else ''}$。",
        "backlash": rf"$A$ 由 $b$ 增大到 $\infty$ 时，$-1/N(A)$ 从第三象限无穷远处移向 $-1/k={N(-1 / e.k) if e.k else ''}$。",
    }[e.kind])


def _phase(d: Sol, s: C.Sys, r: float):
    e = s.nl
    a1, a0, K = s.coeffs()
    d.formula("相轨迹斜率", r"\frac{d\dot e}{de}=\frac{\ddot e}{\dot e}")
    d.sec("四、相平面分析")
    v = "y" if s.y.unity else "b"

    def rhs(terms, const=0.0):
        t = [F.poly_num([c, 0], x, SIG) for c, x in terms if c]
        return F._join(t + ([N(const, SIG)] if const else []))

    d.step("线性部分的微分方程", rf"{rhs([(1, chr(92) + 'ddot ' + v), (a1, chr(92) + 'dot ' + v), (a0, v)])}={rhs([(K, 'u')])}", "derive")
    c = a0 * r
    d.step(rf"代入 ${v}=r-e$，$r={N(r)}$ 为常数，得", rf"{rhs([(1, r'\ddot e'), (a1, r'\dot e'), (a0, 'e'), (K, 'u')])}={N(c, SIG)}", "derive")
    d.step("非线性环节把相平面分成以下区域，各区内方程为线性")

    def reg(name, u=None, lin=None):
        """u 为常数输出；lin=(斜率, 常数) 表示 u=斜率·e+常数。"""
        k, b = lin or (0, u)
        d.step(name, rf"{rhs([(1, r'\ddot e'), (a1, r'\dot e'), (a0 + K * k, 'e')])}={N(c - K * b, SIG)}", "subst")

    M, h, k = e.M, e.h, e.k
    if e.kind == "relay":
        reg("$e>0$", M)
        reg("$e<0$", -M)
        d.step("开关线为 $e=0$，即纵轴。", None, "result")
    elif e.kind == "relay_dz":
        reg("$e>h$", M)
        reg("$|e|\\le h$", 0)
        reg("$e<-h$", -M)
        d.step(rf"开关线为 $e=\pm h=\pm {N(h)}$。", None, "result")
    elif e.kind == "relay_hys":
        reg("输出为 $+M$ 的区域", M)
        reg("输出为 $-M$ 的区域", -M)
        d.step(rf"开关线不是一条直线：$\dot e>0$ 时在 $e=h={N(h)}$ 处切换，$\dot e<0$ 时在 $e=-h$ 处切换。", None, "result")
    elif e.kind == "sat":
        reg("$|e|\\le a$（线性区）", lin=(k, 0))
        reg("$e>a$（正饱和区）", k * h)
        reg("$e<-a$（负饱和区）", -k * h)
        d.step(rf"分界线为 $e=\pm a=\pm {N(h)}$。", None, "result")
    elif e.kind == "dead":
        reg("$|e|\\le\\Delta$（死区）", 0)
        reg("$e>\\Delta$", lin=(k, -k * h))
        reg("$e<-\\Delta$", lin=(k, k * h))
        d.step(rf"分界线为 $e=\pm\Delta=\pm {N(h)}$。", None, "result")
    else:
        reg("输入增大、间隙已走完", lin=(k, -k * h))
        reg("输入减小、间隙已走完", lin=(k, k * h))
        d.step("输入反向后的间隙区内，输出保持不变，方程右端为常数。", None, "result")
    if a0 == 0 and a1 == 0 and e.kind in ("relay", "relay_dz", "relay_hys"):
        d.step(r"$u=\pm M$ 时 $\ddot e=\mp " + N(K * M, SIG) + r"$ 为常数，积分得相轨迹是抛物线", rf"\dot e^2=\mp {N(2 * K * M, SIG)}\,e+C", "derive")
    elif a0 == 0 and a1 and e.kind in ("relay", "relay_dz"):
        d.step(r"$u=\pm M$ 时，相轨迹趋近水平渐近线", rf"\dot e=\mp\frac{{KM}}{{a_1}}=\mp {N(K * M / a1, SIG)}", "derive")
    d.step(rf"初始点为 $e(0)={N(r)}$，$\dot e(0)=0$ 时（输出初值为零），按各区方程依次连接得到图中的相轨迹。横轴上方 $\dot e>0$，轨迹向右；横轴下方轨迹向左。")

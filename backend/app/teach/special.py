"""由指标反求参数、由伯德图反推传递函数等“逆问题”题型。"""
from __future__ import annotations

import math

import sympy as sp

from ..core import fmt as F
from ..core import poly as P
from ..core import timeresp as T
from ..core.system import System, stability
from .base import N, Sol, roman


def zeta_from_os(sig: float) -> float:
    q = math.log(100 / sig)
    return q / math.sqrt(math.pi**2 + q * q)


def _invert_zeta(s: Sol, sig):
    z = zeta_from_os(sig)
    s.step("由超调量公式反解阻尼比", r"\sigma\%=e^{-\pi\zeta/\sqrt{1-\zeta^2}}\times100\%\ \Rightarrow\ \zeta=\frac{\ln(100/\sigma)}{\sqrt{\pi^2+\ln^2(100/\sigma)}}", "derive")
    s.step("代入", rf"\zeta=\frac{{\ln(100/{N(sig)})}}{{\sqrt{{\pi^2+\ln^2(100/{N(sig)})}}}}={N(z)}", "subst")
    return z


def inverse_kt(sig: float, tp: float) -> dict:
    """G=K/[s(Ts+1)]，给定 σ%、tp 求 K、T。"""
    s = Sol("由响应曲线指标反求系统参数")
    s.given("单位负反馈系统 $G(s)=\\dfrac{K}{s(Ts+1)}$", f"单位阶跃响应实测 $\\sigma\\%={N(sig)}\\%$，$t_p={N(tp)}$ s")
    s.ask("参数 $K$ 和 $T$")
    s.formula("超调量与峰值时间", r"\sigma\%=e^{-\pi\zeta/\sqrt{1-\zeta^2}}\times100\%,\quad t_p=\frac{\pi}{\omega_n\sqrt{1-\zeta^2}}", "$0<\\zeta<1$")
    s.sec("一、由指标求 $\\zeta$、$\\omega_n$")
    z = _invert_zeta(s, sig)
    wn = math.pi / (tp * math.sqrt(1 - z * z))
    s.step("由峰值时间求自然频率", rf"\omega_n=\frac{{\pi}}{{t_p\sqrt{{1-\zeta^2}}}}=\frac{{3.1416}}{{{N(tp)}\times\sqrt{{1-{N(z)}^2}}}}={N(wn)}\ \text{{rad/s}}", "subst")
    s.sec("二、与闭环传递函数比较")
    s.step("闭环传递函数化为标准形式", r"\Phi(s)=\frac{K}{Ts^2+s+K}=\frac{K/T}{s^2+\frac1Ts+\frac KT}", "derive")
    s.step("比较系数", r"2\zeta\omega_n=\frac1T,\quad \omega_n^2=\frac KT", "derive")
    Tc = 1 / (2 * z * wn)
    K = wn * wn * Tc
    s.step("解得", rf"T=\frac{{1}}{{2\times{N(z)}\times{N(wn)}}}={N(Tc)}\ \text{{s}},\quad K=\omega_n^2T={N(K)}", "subst")
    s.sec("三、校核")
    r = T.analyze(*System.of("K/(s(T s+1))", K=float(f"{K:.6g}"), T=float(f"{Tc:.6g}")).closed, {})["metrics"]
    s.step("把求得的参数代回系统作数值仿真", rf"\sigma\%={N(r['overshoot'])}\%,\quad t_p={N(r['peak_time'])}\ \text{{s}}", "result")
    s.ans(rf"$K={N(K)}$，$T={N(Tc)}$ s")
    s.fig("time", "求得参数下的单位阶跃响应")
    s.pit("比较系数前必须先把特征多项式首项化为 1。", "超调量中的百分数要先除以 100 再取对数。")
    return s.out(), {"K": float(f"{K:.6g}"), "T": float(f"{Tc:.6g}")}


def velocity_feedback(K: float, a: float, zeta: float) -> dict:
    """G=K/[s(s+a)]，H=1+Kh·s，求 Kh 使阻尼比达到 zeta。"""
    s = Sol("测速反馈改善二阶系统阻尼")
    s.given(f"前向通道 $G(s)=\\dfrac{{{N(K)}}}{{s(s+{N(a)})}}$，反馈通道 $H(s)=1+K_hs$")
    s.ask(f"使阻尼比 $\\zeta={N(zeta)}$ 的测速反馈系数 $K_h$", "比较加入测速反馈前后的超调量与调节时间")
    s.formula("闭环传递函数", r"\Phi(s)=\frac{G}{1+GH}")
    s.sec("一、未加测速反馈")
    wn = math.sqrt(K)
    z0 = a / (2 * wn)
    s.step("特征方程", rf"s^2+{N(a)}s+{N(K)}=0\ \Rightarrow\ \omega_n={N(wn)},\ \zeta_0={N(z0)}")
    m0 = T.analyze(*System.of("K/(s(s+a))", K=K, a=a).closed, {})["metrics"]
    s.sec("二、加入测速反馈")
    s.step("特征方程变为", rf"s^2+({N(a)}+{N(K)}K_h)s+{N(K)}=0", "derive")
    s.step("$\\omega_n$ 不变，阻尼比为", rf"\zeta=\frac{{{N(a)}+{N(K)}K_h}}{{2\times{N(wn)}}}", "derive")
    kh = (2 * zeta * wn - a) / K
    s.step(f"令 $\\zeta={N(zeta)}$", rf"K_h=\frac{{2\times{N(zeta)}\times{N(wn)}-{N(a)}}}{{{N(K)}}}={N(kh)}", "subst")
    kh = float(f"{kh:.6g}")
    m1 = T.analyze(*System.of("K/(s(s+a))", h="1+b*s", K=K, a=a, b=kh).closed, {})["metrics"]
    s.sec("三、性能比较")
    s.step("", None, "result", {"head": ["", "$\\zeta$", "$\\sigma\\%$", "$t_s$ (±2%)"], "rows": [
        ["无测速反馈", f"${N(z0)}$", f"${N(m0['overshoot'])}\\%$", f"${N(m0['settling'])}$ s"], ["有测速反馈", f"${N(zeta)}$", f"${N(m1['overshoot'])}\\%$", f"${N(m1['settling'])}$ s"]]})
    s.step("代价：开环增益下降，斜坡输入的稳态误差增大", rf"K_v=\frac{{{N(K)}}}{{{N(a)}+{N(K)}K_h}}={N(K / (a + K * kh))}\ (\text{{原为 }}{N(K / a)})", "subst")
    s.ans(f"$K_h={N(kh)}$", f"超调量由 {N(m0['overshoot'])}% 降为 {N(m1['overshoot'])}%")
    s.fig("time", "加入测速反馈后的响应")
    s.pit("测速反馈增大阻尼但不改变 $\\omega_n$；同时会降低 $K_v$，增大斜坡误差。")
    return s.out(), {"K": K, "a": a, "b": kh}


def bode_identify(w1: float, L1: float, corners: list[tuple[float, int]], v: int) -> tuple[dict, str]:
    """最小相位系统：已知低频段一点 (w1, L1)、积分环节数 v 及各转折频率处斜率变化，求 G(s)。"""
    s = Sol("由渐近对数幅频特性求传递函数")
    sl = [-20 * v]
    for _, ds in corners:
        sl.append(sl[-1] + ds)
    s.given("最小相位系统的开环渐近对数幅频特性：低频段斜率 $%d$ dB/dec，且过点 $\\omega=%s$ rad/s、$L=%s$ dB" % (sl[0], N(w1), N(L1)))
    s.given("转折频率与斜率：" + "；".join(f"$\\omega={N(w)}$ rad/s 处斜率由 ${sl[i]}$ 变为 ${sl[i + 1]}$ dB/dec" for i, (w, _) in enumerate(corners)))
    s.ask("开环传递函数 $G(s)$", "相位裕度并判断稳定性")
    s.formula("低频渐近线", r"L(\omega)=20\lg K-20\nu\lg\omega")
    s.sec("一、确定积分环节数与环节类型")
    s.step(f"低频段斜率为 ${sl[0]}$ dB/dec，故 $\\nu={v}$。")
    num, den = "", ""
    for w, ds in corners:
        k = abs(ds) // 20
        f = rf"\left(\frac{{s}}{{{N(w)}}}+1\right)" + (f"^{k}" if k > 1 else "")
        num, den = (num + f, den) if ds > 0 else (num, den + f)
        s.step(f"$\\omega={N(w)}$ 处斜率变化 ${ds:+d}$ dB/dec，对应" + ("一阶微分" if ds > 0 else "惯性") + (f"环节（{k} 重）" if k > 1 else "环节"), f if ds > 0 else rf"\frac{{1}}{{{f}}}", "derive")
    sv = "" if v == 0 else "s" if v == 1 else f"s^{v}"
    s.step("传递函数形式为", rf"G(s)=\frac{{K{num}}}{{{sv}{den}}}", "derive")
    s.sec("二、确定开环增益")
    K = 10 ** ((L1 + 20 * v * math.log10(w1)) / 20)
    s.step("把已知点代入低频渐近线方程", rf"{N(L1)}=20\lg K-{20 * v}\lg {N(w1)}\ \Rightarrow\ K={N(K)}", "subst")
    Kr = float(f"{K:.5g}")
    ex = f"{Kr}" + "".join(f"*(s/{w}+1)^{abs(ds) // 20}" for w, ds in corners if ds > 0)
    ex += "/(" + "*".join((["s^%d" % v] if v else []) + [f"(s/{w}+1)^{abs(ds) // 20}" for w, ds in corners if ds < 0]) + ")"
    sy = System.of(ex)
    s.step("故", rf"G(s)={F.bode_form(sy.gn, sy.gd)}", "result")
    from ..core.freq import margins
    m = margins(*sy.loop)
    s.sec("三、稳定裕度")
    s.step("精确计算截止频率与相位裕度", rf"\omega_c={N(m['wc'])}\ \text{{rad/s}},\quad \gamma={N(m['pm'])}^\circ")
    st = stability(sy.char)
    s.ans(rf"$G(s)={F.bode_form(sy.gn, sy.gd)}$", rf"$\gamma={N(m['pm'])}^\circ$，闭环系统{st['text']}")
    s.fig("bode", "所得系统的伯德图")
    s.pit("只有最小相位系统才能由幅频特性唯一确定传递函数。", "$K$ 要由低频段（第一个转折频率以前）的点或其延长线确定。")
    return s.out(), ex


def error_combo(expr: str, coef: tuple[float, float, float]) -> dict:
    """输入 r(t)=a+bt+ct²/2 的稳态误差。"""
    a, b, c = coef
    sy = System.of(expr)
    s = Sol("组合输入下的稳态误差")
    r = F._join([x for x in (N(a) if a else "", (N(b) if b != 1 else "") + "t" if b else "", rf"\frac{{{N(c) if c != 1 else ''}t^2}}{{2}}" if c else "") if x])
    s.given(f"单位负反馈系统 $G(s)={sy.sym_latex()}$，输入 $r(t)={r}$")
    s.ask("稳态误差 $e_{ss}$")
    s.formula("静态误差系数", r"K_p=\lim_{s\to0}G,\quad K_v=\lim_{s\to0}sG,\quad K_a=\lim_{s\to0}s^2G")
    s.formula("叠加原理", r"e_{ss}=\frac{A}{1+K_p}+\frac{B}{K_v}+\frac{C}{K_a},\quad r(t)=A+Bt+\tfrac12Ct^2", "线性、稳定系统")
    s.sec("一、判断稳定性")
    s.step("闭环特征方程", F.poly_num(sy.char) + "=0")
    s.step("特征根", F.root_list(P.roots_mult(sy.char), "s"))
    st = stability(sy.char)
    s.step(f"系统{st['text']}" + ("，可以使用终值定理。" if st["state"] == "stable" else "，稳态误差不存在。"), None, "result")
    ec = T.error_constants(sy)
    s.sec("二、计算误差系数")
    s.step(f"开环为 {roman(ec['type'])} 型系统", rf"K_p={N(ec['Kp'])},\quad K_v={N(ec['Kv'])},\quad K_a={N(ec['Ka'])}", "subst")
    parts = [T.steady_error(sy, k, x) if x else 0 for k, x in (("step", a), ("ramp", b), ("parabola", c))]
    s.sec("三、叠加")
    s.step("各分量的稳态误差相加", rf"e_{{ss}}={'+'.join(N(x) for x in parts)}={N(sum(parts))}", "subst")
    s.ans(rf"$e_{{ss}}={N(sum(parts))}$")
    s.fig("time", "误差随时间的变化可由响应曲线观察")
    s.pit("抛物线输入按 $\\frac12Ct^2$ 定义，若题目给出 $r=t^2$，则 $C=2$。", "先判稳再求误差。")
    return s.out()

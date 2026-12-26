from __future__ import annotations

import math

from ..core import fmt as F
from ..core import poly as P
from ..core import timeresp as T
from ..core.system import System, stability
from .base import N, Sol, pf_expr, poly_ex, roman, time_expr
from .tf import closed_loop_steps, give_system

IN_NAME = {"step": "阶跃", "impulse": "脉冲", "ramp": "斜坡", "parabola": "抛物线", "sine": "正弦", "custom": "自定义"}


def in_tex(kind, a, w):
    A = N(a, 5)
    pre = "" if A == "1" else A
    return {"step": (rf"{A}\cdot 1(t)" if pre else "1(t)", rf"\frac{{{A}}}{{s}}"), "impulse": (pre + r"\delta(t)", A),
            "ramp": (pre + "t", rf"\frac{{{A}}}{{s^2}}"), "parabola": (rf"\frac{{{pre}t^2}}{{2}}" if pre else r"\frac{t^2}{2}", rf"\frac{{{A}}}{{s^3}}"),
            "sine": (rf"{pre}\sin({N(w)}t)", rf"\frac{{{N(a * w, 5)}}}{{s^2+{N(w * w, 5)}}}")}.get(kind, ("r(t)", "R(s)"))


def solve(sys: System, o: dict) -> dict:
    kind = o.get("input", "step")
    closed = o.get("loop", "closed") == "closed"
    n, d = sys.closed if closed else (sys.gn, sys.gd)
    r = T.analyze(n, d, o)
    band = r["band"]
    s = Sol(f"时域分析：{'单位' if r['amp'] == 1 else ''}{IN_NAME[kind]}响应")
    give_system(s, sys)
    rt, rs = in_tex(kind, r["amp"], r["omega"])
    if kind == "custom":
        s.given(f"输入信号 $r(t)$ 的表达式：{o.get('expr', '')}，零初始条件")
    else:
        s.given(f"输入信号 $r(t)={rt}$，即 $R(s)={rs}$，零初始条件" + ("" if closed else "（直接作用于开环系统）"))
    if kind == "step":
        s.given(f"误差带取 $\\pm{N(band * 100)}\\%$")
    s.sec("一、" + ("闭环传递函数" if closed else "系统传递函数"))
    if closed:
        closed_loop_steps(s, sys)
    else:
        s.step("系统传递函数为", rf"G(s)={F.tf_latex(n, d, 6)}")
    st = r["stability"]
    s.step("特征方程及其根", rf"{poly_ex(d)}=0\ \Rightarrow\ {F.root_list(P.roots_mult(d), 's')}")
    s.step(f"故系统{st['text']}。", None, "result")
    for w in r["warnings"]:
        s.pit(w + "。")
    if kind == "step":
        _step(s, sys, n, d, r, closed)
    else:
        _other(s, sys, n, d, r, kind, rs, closed)
    s.fig("time", f"{IN_NAME[kind]}响应曲线")
    return s.out()


def _pm(x):
    return N(x, 4)


def _step(s: Sol, sys, n, d, r, closed):
    band, th, m = r["band"], r["theory"], r["metrics"]
    bp = N(band * 100)
    s.ask("最大超调量 $\\sigma\\%$、峰值时间 $t_p$、上升时间 $t_r$", f"$\\pm{bp}\\%$ 误差带下的调节时间 $t_s$", "稳态误差 $e_{ss}$")
    if r["stability"]["state"] != "stable":
        s.formula("线性系统稳定的充分必要条件", r"\operatorname{Re}(p_i)<0\quad(i=1,2,\dots,n)", "$p_i$ 为系统传递函数的全部极点")
        s.sec("二、性能指标")
        s.step("系统不稳定或临界稳定，阶跃响应不收敛到稳态值，超调量、调节时间、稳态误差等指标均无定义，不能套用公式计算。", None, "result")
        s.ans(f"系统{r['stability']['text']}，暂态性能指标不存在。")
        s.pit("计算任何性能指标之前必须先判断稳定性，不稳定系统套用 $\\sigma\\%$、$t_s$、终值定理公式得到的数值没有意义。")
        return
    if th and th["kind"] in ("under", "over", "critical"):
        cn, cd = r["cancelled"]
        z, wn = th["zeta"], th["wn"]
        s.formula("典型二阶系统标准形式", r"\Phi(s)=\frac{K_\Phi\,\omega_n^2}{s^2+2\zeta\omega_n s+\omega_n^2}")
        s.sec("二、确定阻尼比与自然频率")
        md = P.poly([c / cd[0] for c in cd])
        s.step("将闭环特征多项式与标准形式 $s^2+2\\zeta\\omega_n s+\\omega_n^2$ 逐项比较",
               rf"s^2+2\zeta\omega_n s+\omega_n^2={poly_ex(md)}", "derive")
        s.step("由常数项得自然频率", rf"\omega_n=\sqrt{{{N(md[2], 6)}}}={_pm(wn)}\ \text{{rad/s}}")
        s.step("由一次项得阻尼比", rf"\zeta=\frac{{{N(md[1], 6)}}}{{2\omega_n}}=\frac{{{N(md[1], 6)}}}{{2\times {_pm(wn)}}}={_pm(z)}")
        c = "4" if band == 0.02 else "3"
        if th["kind"] == "under":
            s.formula("最大超调量", r"\sigma\%=e^{-\pi\zeta/\sqrt{1-\zeta^2}}\times100\%", "$0<\\zeta<1$，无闭环零点")
            s.formula("峰值时间", r"t_p=\frac{\pi}{\omega_d},\quad \omega_d=\omega_n\sqrt{1-\zeta^2}", "$0<\\zeta<1$")
            s.formula("上升时间（0→100%）", r"t_r=\frac{\pi-\beta}{\omega_d},\quad \beta=\arccos\zeta", "$0<\\zeta<1$")
            s.formula(f"调节时间近似式（±{bp}%）", rf"t_s\approx\frac{{{c}}}{{\zeta\omega_n}}", "包络线近似，$\\zeta<0.8$ 时较准")
            s.step(f"因为 $0<\\zeta={_pm(z)}<1$，系统为**欠阻尼**，可以使用欠阻尼二阶系统的指标公式。", None, "result")
            _derive_under(s)
            s.sec("四、数据代入与计算")
            q = math.sqrt(1 - z * z)
            s.step("阻尼振荡频率", rf"\omega_d=\omega_n\sqrt{{1-\zeta^2}}={_pm(wn)}\times\sqrt{{1-{_pm(z)}^2}}={_pm(th['wd'])}\ \text{{rad/s}}", "subst")
            s.step("最大超调量", rf"\sigma\%=e^{{-\pi\times {_pm(z)}/\sqrt{{1-{_pm(z)}^2}}}}\times100\%=e^{{-{_pm(math.pi * z / q)}}}\times100\%={_pm(th['overshoot'])}\%", "subst")
            s.step("峰值时间", rf"t_p=\frac{{\pi}}{{{_pm(th['wd'])}}}={_pm(th['peak_time'])}\ \text{{s}}", "subst")
            s.step("上升时间", rf"t_r=\frac{{\pi-\arccos {_pm(z)}}}{{{_pm(th['wd'])}}}=\frac{{3.1416-{_pm(math.acos(z))}}}{{{_pm(th['wd'])}}}={_pm(th['rise_time'])}\ \text{{s}}", "subst")
            s.step(f"调节时间（±{bp}% 误差带，近似公式）", rf"t_s\approx\frac{{{c}}}{{\zeta\omega_n}}=\frac{{{c}}}{{{_pm(z)}\times {_pm(wn)}}}={_pm(th['settling'])}\ \text{{s}}", "subst")
            dv = (m["settling"] - th["settling"]) / th["settling"] * 100 if th["settling"] else 0
            s.step(f"与精确响应曲线对比：曲线最后一次进入 ±{bp}% 误差带的时刻为 $t_s={_pm(m['settling'])}$ s（数值解），与包络线近似值相差 {N(dv, 3)}%。"
                   "近似式以包络线代替响应曲线，因此两者不相等是正常的。", None, "calc")
            s.ans(rf"$\zeta={_pm(z)}$，$\omega_n={_pm(wn)}$ rad/s，系统欠阻尼", rf"$\sigma\%={_pm(th['overshoot'])}\%$，$t_p={_pm(th['peak_time'])}$ s，$t_r={_pm(th['rise_time'])}$ s",
                  rf"$t_s\approx {_pm(th['settling'])}$ s（公式近似，$\pm{bp}\%$）；数值精确值 ${_pm(m['settling'])}$ s")
            s.pit("$t_s\\approx4/(\\zeta\\omega_n)$ 对应 ±2% 误差带，$3/(\\zeta\\omega_n)$ 对应 ±5%。部分教材（如胡寿松版）取 $4.4/(\\zeta\\omega_n)$ 与 $3.5/(\\zeta\\omega_n)$，作答时应写明所用公式。",
                  "超调量只取决于 $\\zeta$，与 $\\omega_n$ 无关；改变开环增益 $K$ 会同时改变 $\\zeta$ 和 $\\omega_n$。")
        elif th["kind"] == "critical":
            s.step("因为 $\\zeta=1$，系统为**临界阻尼**，响应单调上升，无超调。欠阻尼公式中 $\\sqrt{1-\\zeta^2}=0$，不能使用。", None, "result")
            s.formula("临界阻尼阶跃响应", r"h(t)=1-(1+\omega_n t)e^{-\omega_n t}", "$\\zeta=1$")
            s.sec("三、调节时间")
            k = 5.834 if band == 0.02 else 4.744
            s.step(f"令 $1-h(t_s)={N(band)}$，即", rf"(1+\omega_n t_s)e^{{-\omega_n t_s}}={N(band)}", "derive")
            s.step("该超越方程的数值解为", rf"\omega_n t_s={k}\ \Rightarrow\ t_s=\frac{{{k}}}{{{_pm(wn)}}}={_pm(th['settling'])}\ \text{{s}}", "subst")
            s.ans(r"$\zeta=1$，临界阻尼，$\sigma\%=0$，不存在峰值时间", rf"$t_s={_pm(m['settling'])}$ s（$\pm{bp}\%$）")
            s.pit("临界阻尼时 $t_s=4/(\\zeta\\omega_n)$ 误差很大，应使用 $5.83/\\omega_n$（±2%）或 $4.74/\\omega_n$（±5%）。")
        else:
            T1, T2 = th["T1"], th["T2"]
            s.formula("过阻尼阶跃响应", r"h(t)=1+\frac{e^{-t/T_1}}{T_2/T_1-1}+\frac{e^{-t/T_2}}{T_1/T_2-1},\quad T_{1,2}=\frac{1}{\omega_n(\zeta\mp\sqrt{\zeta^2-1})}", "$\\zeta>1$")
            s.step(f"因为 $\\zeta={_pm(z)}>1$，系统为**过阻尼**，阶跃响应单调上升、不出现峰值，故", r"\sigma\%=0,\quad t_p\ \text{不存在}", "result")
            s.step("此时 $\\sqrt{1-\\zeta^2}$ 为虚数，欠阻尼的 $\\sigma\\%$、$t_p$、$t_s\\approx4/(\\zeta\\omega_n)$ 公式均不适用，应由两个实极点求解。")
            s.sec("三、调节时间")
            s.step("闭环极点为两个负实数", rf"s_{{1,2}}=-\omega_n(\zeta\mp\sqrt{{\zeta^2-1}})=-{_pm(1 / T1)},\ -{_pm(1 / T2)}")
            s.step("对应时间常数", rf"T_1=\frac{{1}}{{{_pm(1 / T1)}}}={_pm(T1)}\ \text{{s}},\qquad T_2=\frac{{1}}{{{_pm(1 / T2)}}}={_pm(T2)}\ \text{{s}},\qquad \frac{{T_1}}{{T_2}}={_pm(T1 / T2)}", "subst")
            c1, c2 = 1 / (T2 / T1 - 1), 1 / (T1 / T2 - 1)
            s.step("归一化单位阶跃响应", rf"h(t)=1{N(c1)}e^{{-{_pm(1 / T1)}t}}+{N(c2)}e^{{-{_pm(1 / T2)}t}}", "subst")
            if th["settling"]:
                c = 4 if band == 0.02 else 3
                s.step(f"$T_1\\ge4T_2$，快极点的影响可以忽略，系统近似为时间常数为 $T_1$ 的一阶系统", rf"t_s\approx {c}T_1={c}\times {_pm(T1)}={_pm(th['settling'])}\ \text{{s}}", "subst")
            else:
                s.step("$T_1<4T_2$，两极点作用相当，不能简化为一阶系统，直接求解方程。")
            s.step(f"精确值：令 $h(t_s)={N(1 - band)}$，数值求解该方程得", rf"t_s={_pm(m['settling'])}\ \text{{s}}", "calc")
            s.ans(rf"$\zeta={_pm(z)}>1$，过阻尼，$\sigma\%=0$",
                  rf"$t_s={_pm(m['settling'])}$ s（$\pm{bp}\%$，精确求解）" + (rf"；一阶近似 $t_s\approx {_pm(th['settling'])}$ s" if th["settling"] else ""))
            s.pit(f"最常见的错误是对过阻尼系统套用 $t_s=4/(\\zeta\\omega_n)={_pm(4 / (z * wn))}$ s，该值与真实调节时间 {_pm(m['settling'])} s 相差很大。",
                  "过阻尼系统的快慢由距虚轴最近的极点决定，$\\zeta$ 越大响应越慢。")
    else:
        _high(s, n, d, r)
    _ess(s, sys, "step", r["amp"], closed, r)


def _derive_under(s: Sol):
    s.sec("三、公式推导")
    s.step("欠阻尼时闭环极点为共轭复数", r"s_{1,2}=-\zeta\omega_n\pm j\omega_n\sqrt{1-\zeta^2}=-\zeta\omega_n\pm j\omega_d", "derive")
    s.step("对 $H(s)=\\Phi(s)/s$ 作拉氏反变换得归一化单位阶跃响应",
           r"h(t)=1-\frac{e^{-\zeta\omega_n t}}{\sqrt{1-\zeta^2}}\sin(\omega_d t+\beta),\quad \beta=\arccos\zeta", "derive")
    s.step("令 $\\dfrac{dh}{dt}=0$，得 $\\sin\\omega_d t=0$，第一个峰值对应 $\\omega_d t_p=\\pi$", r"t_p=\frac{\pi}{\omega_d}", "derive")
    s.step("把 $t_p$ 代回 $h(t)$，并利用 $\\sin(\\pi+\\beta)=-\\sqrt{1-\\zeta^2}$", r"\sigma\%=\frac{h(t_p)-h(\infty)}{h(\infty)}\times100\%=e^{-\pi\zeta/\sqrt{1-\zeta^2}}\times100\%", "derive")
    s.step("第一次到达稳态值时 $\\sin(\\omega_d t_r+\\beta)=0$", r"\omega_d t_r+\beta=\pi\ \Rightarrow\ t_r=\frac{\pi-\beta}{\omega_d}", "derive")
    s.step("调节时间用包络线 $1\\pm\\dfrac{e^{-\\zeta\\omega_n t}}{\\sqrt{1-\\zeta^2}}$ 进入误差带 $\\Delta$ 的时刻估计", r"t_s\approx-\frac{\ln(\Delta\sqrt{1-\zeta^2})}{\zeta\omega_n}\approx\begin{cases}4/(\zeta\omega_n),&\Delta=0.02\\3/(\zeta\omega_n),&\Delta=0.05\end{cases}", "derive")


def _high(s: Sol, n, d, r):
    m, band = r["metrics"], r["band"]
    cn, cd = r["cancelled"]
    bp = N(band * 100)
    order = P.deg(cd)
    if m["overshoot"] is None:  # 稳态值为 0（含微分环节），相对稳态值定义的指标没有意义
        an, ad = T.input_laplace("step", r["amp"], 1)
        yn, yd = P.gcd_cancel(P.mul(cn, an), P.mul(cd, ad))[:2]
        s.sec("二、求响应表达式")
        s.step("输出的像函数", rf"Y(s)={F.tf_latex(yn, yd, 5)}", "subst")
        if P.deg(yn) < P.deg(yd):
            s.step("拉氏反变换得", rf"y(t)={time_expr(yn, yd)}", "result")
        s.step("稳态值为 0，超调量、调节时间等以稳态值为基准的指标没有定义。", None, "result")
        s.ans("输出稳态值为 0，暂态指标无定义")
        s.pit("传递函数含有 $s=0$ 的零点时，阶跃响应稳态值为 0，不能计算相对超调量。")
        return
    s.formula("部分分式法", r"Y(s)=\Phi(s)R(s)=\sum_i\frac{A_i}{s-p_i}\ \Rightarrow\ y(t)=\sum_i A_ie^{p_it}")
    s.sec("二、求响应表达式")
    zero = P.deg(cn) > 0
    if order == 1 and not zero:
        Tc = float(cd[0] / cd[1])
        k = float(cn[-1] / cd[1])
        s.step(f"闭环为一阶系统，化为尾一形式，时间常数 $T={_pm(Tc)}$ s", rf"\Phi(s)=\frac{{{_pm(k)}}}{{{_pm(Tc)}s+1}}")
    else:
        s.step(("系统含有闭环零点" if zero else f"系统为 {order} 阶") + "，不是典型二阶系统，不能直接套用二阶系统指标公式，应由响应表达式计算。")
    an, ad = T.input_laplace("step", r["amp"], 1)
    yn, yd = P.mul(cn, an), P.mul(cd, ad)
    s.step("输出的像函数及部分分式展开", rf"Y(s)={F.tf_latex(yn, yd, 5)}={pf_expr(yn, yd)}", "derive")
    s.step("拉氏反变换得", rf"y(t)={time_expr(yn, yd)}", "result")
    s.sec("三、性能指标")
    s.step("由终值定理求稳态值", rf"y(\infty)=\lim_{{s\to0}}s\,Y(s)={_pm(m['steady'])}" if m["steady"] is not None else r"y(\infty)")
    if order > 1:
        dp = T.dominant_pair(cn, cd)
        if dp["valid"]:
            p = dp["pole"]
            sg, w = -p.real, abs(p)
            c = 4 if band == 0.02 else 3
            s.step(f"主导极点判断：最靠近虚轴的极点为 $s={F.cplx(p)}$，其余极点实部是它的 {'∞' if math.isinf(dp['ratio']) else N(dp['ratio'], 3)} 倍以上，附近无闭环零点，满足主导极点条件。")
            if p.imag:
                z = sg / w
                s.step("按主导极点近似为二阶系统", rf"\zeta\approx {_pm(z)},\ \omega_n\approx {_pm(w)},\ \sigma\%\approx {_pm(100 * math.exp(-math.pi * z / math.sqrt(1 - z * z)))}\%,\ t_s\approx\frac{{{c}}}{{\zeta\omega_n}}={_pm(c / sg)}\ \text{{s}}", "subst")
            else:
                s.step("按主导极点近似为一阶系统", rf"T\approx {_pm(1 / sg)}\ \text{{s}},\ \sigma\%\approx0,\ t_s\approx {c}T={_pm(c / sg)}\ \text{{s}}", "subst")
        else:
            s.step(f"主导极点判断：{dp['reason']}，不满足主导极点条件，不能降阶近似。")
    elif order == 1 and not zero:
        c = 4 if band == 0.02 else 3
        s.step("一阶系统无超调，调节时间", rf"t_s\approx {c}T={_pm(c * float(cd[0] / cd[1]))}\ \text{{s}}", "subst")
    parts = [rf"\sigma\%={_pm(m['overshoot'])}\%"]
    if m["peak_time"] is not None:
        parts.append(rf"t_p={_pm(m['peak_time'])}\ \text{{s}}")
    if m["rise_time"] is not None:
        parts.append(rf"t_r={_pm(m['rise_time'])}\ \text{{s}}\ (\text{{{m['rise_def'].replace('%', chr(92) + '%')}}})")
    if m["settling"] is not None:
        parts.append(rf"t_s={_pm(m['settling'])}\ \text{{s}}\ (\pm{bp}\%)")
    s.step("由 $y(t)$ 的精确表达式求极值点及进入误差带的时刻（数值求解）", r",\quad ".join(parts), "calc")
    s.ans("$" + r",\ ".join(parts) + "$")
    if m["undershoot"]:
        s.step(f"初始阶段响应反向，最大反向量为稳态值的 {_pm(m['undershoot'])}%，这是右半平面零点（非最小相位）的特征。", None, "result")
    if zero:
        s.pit("闭环零点会使上升加快、超调增大，此时用无零点二阶公式计算的 $\\sigma\\%$ 偏小。")
    s.pit("只有当其他极点到虚轴的距离是主导极点的 5 倍以上，且附近没有闭环零点时，才能用主导极点近似。")


def _ess(s: Sol, sys, kind, amp, closed, r):
    if not closed:
        return
    ec = T.error_constants(sys)
    e = T.steady_error(sys, kind, amp)
    v = ec["type"]
    A = N(amp)
    GH = "G(s)" if sys.unity else "G(s)H(s)"
    k, lim, frm = {"step": ("p", rf"\lim_{{s\to0}}{GH}", r"\frac{A}{1+K_p}"), "ramp": ("v", rf"\lim_{{s\to0}}s\,{GH}", r"\frac{A}{K_v}"),
                   "parabola": ("a", rf"\lim_{{s\to0}}s^2{GH}", r"\frac{A}{K_a}")}[kind]
    val = ec["K" + k]
    s.formula("稳态误差（终值定理）", rf"e_{{ss}}=\lim_{{s\to0}}\frac{{s\,R(s)}}{{1+{GH}}}={frm}", "系统稳定")
    s.sec("稳态误差")
    s.step(f"开环传递函数含 {max(v, 0)} 个积分环节，为 {roman(v)} 型系统，静态误差系数", rf"K_{k}={lim}={N(val)}")
    if e is None:
        return
    if math.isinf(e):
        s.step("误差随时间无限增大", rf"e_{{ss}}=\frac{{{A}}}{{{N(val)}}}=\infty", "result")
    else:
        s.step("稳态误差", rf"e_{{ss}}={'\\frac{%s}{1+%s}' % (A, N(val)) if kind == 'step' else '\\frac{%s}{%s}' % (A, N(val))}={N(e)}", "subst")
    s.ans(rf"稳态误差 $e_{{ss}}={N(e)}$")
    s.pit("使用终值定理前必须确认闭环系统稳定。")
    if not sys.unity:
        s.pit("非单位反馈系统的稳态误差有两种定义：输入端 $E=R-HY$ 与输出端 $E'=R/H-Y$，本题按输入端定义计算。")


def _other(s: Sol, sys, n, d, r, kind, rs, closed):
    s.ask(f"系统的{IN_NAME[kind]}响应" + ("及稳态误差" if kind in ("ramp", "parabola") else "") + ("（稳态幅值与相位）" if kind == "sine" else ""))
    cn, cd = r["cancelled"]
    if kind == "custom":
        s.sec("二、响应计算")
        s.formula("卷积积分", r"y(t)=\int_0^t g(\tau)\,r(t-\tau)\,d\tau")
        s.step("任意输入信号的响应由卷积积分给出，$g(t)$ 为系统的单位脉冲响应", rf"g(t)={time_expr(cn, cd) if P.deg(cn) < P.deg(cd) else chr(92) + 'text{含冲激项}'}", "derive")
        s.step("对给定的 $r(t)$，用一阶保持离散化状态方程逐点递推求得响应曲线（见图）。", None, "result")
        s.ans("响应曲线见图。")
        s.pit("卷积积分只对线性定常系统、零初始条件成立；分段输入应写成阶跃、斜坡等信号的延时叠加，再分别求响应后相加。")
        return
    s.formula("输出响应", r"Y(s)=\Phi(s)R(s),\quad y(t)=\mathscr{L}^{-1}[Y(s)]")
    s.sec("二、求响应表达式")
    an, ad = T.input_laplace(kind, r["amp"], r["omega"])
    yn, yd = P.mul(cn, an), P.mul(cd, ad)
    if P.deg(yn) >= P.deg(yd):
        s.step("$Y(s)$ 分子分母同阶，响应在 $t=0$ 处含有冲激函数 $\\delta(t)$，曲线只绘制其余部分。")
        k = yn[0] / yd[0]
        yn = P.sub(yn, P.scale(yd, k))
        if P.is_zero(yn):
            s.ans("$y(t)=" + N(k) + r"\delta(t)$")
            return
    else:
        s.step("代入 $R(s)$ 得", rf"Y(s)=\Phi(s)\cdot {rs}={F.tf_latex(yn, yd, 5)}", "subst")
    s.step("部分分式展开", rf"Y(s)={pf_expr(yn, yd)}", "derive")
    ex = time_expr(yn, yd)
    s.step("拉氏反变换", rf"y(t)={ex}", "result")
    s.ans(rf"$y(t)={ex}\quad(t\ge0)$")
    if r["stability"]["state"] != "stable":
        s.pit("系统不稳定或临界稳定时，终值定理和频率特性法都不能使用，此时不存在稳态误差或正弦稳态响应。")
    stable = r["stability"]["state"] == "stable"
    if kind == "impulse":
        s.pit("脉冲响应是阶跃响应的导数，也是传递函数的拉氏反变换；其最大值不是超调量。")
    if kind in ("ramp", "parabola"):
        if stable:
            _ess(s, sys, kind, r["amp"], closed, r)
            s.pit("0 型系统不能跟踪斜坡输入，I 型系统跟踪斜坡有恒定误差，II 型系统无差。")
        else:
            s.step("系统不稳定，稳态误差不存在。", None, "result")
            s.ans("系统不稳定，不存在稳态误差。")
    if kind == "sine":
        w = r["omega"]
        if stable:
            import cmath
            g = complex(P.val(cn, 1j * w)) / complex(P.val(cd, 1j * w))
            s.formula("频率特性", r"y_{ss}(t)=A|\Phi(j\omega)|\sin(\omega t+\angle\Phi(j\omega))", "系统稳定")
            s.sec("三、稳态响应")
            ph = math.degrees(cmath.phase(g))
            s.step(f"令 $s=j\\omega=j{N(w)}$", rf"\Phi(j{N(w)})={F.cplx(g)}={N(abs(g))}\angle {N(ph)}^\circ", "subst")
            s.step("稳态输出", rf"y_{{ss}}(t)={N(r['amp'] * abs(g))}\sin({N(w)}t{'+' if ph >= 0 else '-'}{N(abs(ph))}^\circ)", "result")
            s.ans(rf"稳态输出幅值 ${N(r['amp'] * abs(g))}$，相位 ${N(ph)}^\circ$")
            s.pit("稳定系统的正弦稳态响应与输入同频率，但频率特性描述的只是稳态分量，暂态分量不包含在内。")
        else:
            s.step("系统不稳定，不存在正弦稳态响应。", None, "result")

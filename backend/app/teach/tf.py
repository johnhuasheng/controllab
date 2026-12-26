from __future__ import annotations

import math

from ..core import fmt as F
from ..core import poly as P
from ..core import timeresp as T
from ..core.system import System, rf_latex, stability
from .base import N, Sol, poly_ex, roman


def param_text(sys: System) -> str:
    return "，".join(f"${F.sym_tex(k)}={N(sys.params.get(k, 1), 6)}$" for k in sys.names)


def give_system(s: Sol, sys: System):
    s.given(("单位负反馈系统" if sys.unity else "负反馈系统") + f"的{'开环' if sys.unity else '前向通道'}传递函数为 $G(s)={sys.sym_latex()}$" +
            ("" if sys.unity else f"，反馈通道传递函数为 $H(s)={sys.sym_latex('H')}$"))
    if sys.names:
        s.given("参数取值：" + param_text(sys))


def closed_loop_steps(s: Sol, sys: System):
    s.step("由负反馈系统的闭环传递函数公式" if not sys.unity else "单位负反馈系统的闭环传递函数为",
           r"\Phi(s)=\frac{G(s)}{1+G(s)}" if sys.unity else r"\Phi(s)=\frac{G(s)}{1+G(s)H(s)}", "derive")
    n, d = sys.closed
    if sys.unity:
        s.step("代入 $G(s)$ 并通分，分子分母同乘开环分母", rf"\Phi(s)=\frac{{{poly_ex(sys.gn)}}}{{({poly_ex(sys.gd)})+({poly_ex(sys.gn)})}}", "subst")
    else:
        s.step("代入 $G(s)$、$H(s)$ 并通分",
               rf"\Phi(s)=\frac{{({poly_ex(sys.gn)})({poly_ex(sys.hd)})}}{{({poly_ex(sys.gd)})({poly_ex(sys.hd)})+({poly_ex(sys.gn)})({poly_ex(sys.hn)})}}", "subst")
    s.step("整理得", rf"\Phi(s)={F.tf_latex(n, d, 6)}", "result")


def solve(sys: System, body: dict) -> dict:
    s = Sol("传递函数分析：零极点、典型形式与闭环传递函数")
    give_system(s, sys)
    s.ask("开环零点、极点与标准形式", "闭环传递函数与闭环特征方程", "判断闭环稳定性")
    s.formula("闭环传递函数", r"\Phi(s)=\frac{G(s)}{1+G(s)H(s)}", "负反馈")
    s.formula("闭环特征方程", r"1+G(s)H(s)=0")
    s.formula("零极点形式与时间常数形式",
              r"G(s)=K^*\frac{\prod(s-z_i)}{\prod(s-p_j)}=\frac{K\prod(\tau_i s+1)}{s^{\nu}\prod(T_j s+1)},\quad K=K^*\frac{\prod(-z_i)}{\prod(-p_j)}", "连乘不含零值极点")
    n, d = sys.loop
    s.sec("一、开环零极点")
    if sys.names:
        s.step("代入参数值", rf"G(s)={F.tf_latex(sys.gn, sys.gd, 6)}", "subst")
    if P.deg(n) > 0:
        s.step("令分子为零求零点", rf"{poly_ex(n)}=0\ \Rightarrow\ {F.root_list(P.roots_mult(n), 'z')}")
    else:
        s.step("分子为常数，系统没有有限开环零点。")
    if P.deg(d) > 0:
        s.step("令分母为零求极点", rf"{poly_ex(d)}=0\ \Rightarrow\ {F.root_list(P.roots_mult(d), 'p')}")
    s.sec("二、标准形式")
    s.step("因式分解，写成零极点（首一）形式", rf"G(s){'' if sys.unity else 'H(s)'}={F.zpk_latex(n, d)}")
    s.step("各因子提出常数项，写成时间常数（尾一）形式", rf"G(s){'' if sys.unity else 'H(s)'}={F.bode_form(n, d)}")
    ec = T.error_constants(sys)
    ks = float(n[0] / d[0])
    s.step(f"由此得根轨迹增益 $K^*={N(ks)}$，开环增益 $K={N(ec['K'])}$，积分环节个数 $\\nu={ec['type']}$，即 {roman(ec['type'])} 型系统。", None, "result")
    s.sec("三、闭环传递函数")
    closed_loop_steps(s, sys)
    ch = sys.char
    s.step("闭环特征方程", poly_ex(ch) + "=0")
    if P.deg(ch) > 0:
        s.step("解得闭环极点", F.root_list(P.roots_mult(ch), "s"))
    st = stability(ch)
    s.step(f"系统{st['text']}。", None, "result")
    s.fig("tf", "开环与闭环零极点分布图")
    s.ans(rf"$\Phi(s)={F.tf_latex(*sys.closed, 6)}$", rf"开环增益 $K={N(ec['K'])}$，{roman(ec['type'])} 型系统", f"闭环系统{st['text']}")
    _, _, g = P.gcd_cancel(*sys.closed)
    if P.deg(g) > 0:
        s.pit(f"$\\Phi(s)$ 的分子分母含公因子 ${poly_ex(g)}$。判稳必须使用对消前的特征方程，否则会丢失隐藏模态。")
    s.pit("根轨迹增益 $K^*$ 与开环增益 $K$ 不同：前者对应首一形式，后者对应尾一形式，求稳态误差时必须用后者。",
          "闭环极点由 $1+GH=0$ 决定，不是开环极点；闭环零点由 $G$ 的零点和 $H$ 的极点组成。")
    if not sys.unity:
        s.pit("非单位反馈时不能直接套用 $\\Phi=G/(1+G)$。")
    return s.out()

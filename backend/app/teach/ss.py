"""状态空间分析与综合的解题步骤。"""
from __future__ import annotations

import sympy as sp

from ..core import fmt as F
from ..core import poly as P
from ..core import ss as C
from ..core.errors import ControlLabError
from ..core.poly import S
from ..core.system import stability
from .base import N, Sol, poly_ex, time_expr


def q(x) -> str:
    """精确数：分母较小时写成分数，否则写成小数。"""
    x = sp.sympify(x)
    if x.is_Rational and not x.is_Integer and x.q <= 60 and abs(x.p) < 1000:
        return N(x) if F._finite_decimal(x) else ("-" if x < 0 else "") + rf"\frac{{{abs(x.p)}}}{{{x.q}}}"
    return N(x, 5)


def mat(M, f=q) -> str:
    return r"\begin{bmatrix}" + r"\\".join("&".join(f(v) for v in M.row(i)) for i in range(M.shape[0])) + r"\end{bmatrix}"


def _s_entry(e) -> str:
    return F.poly_num(P.poly(sp.Poly(e, S).all_coeffs()), sig=5)


def _fac(p) -> str:
    a, b = F.strip_paren(F.factored(p)[1]), poly_ex(p)
    return a if a == b else f"{a}={b}"


def stab_text(p) -> str:
    st = stability(p)
    return {"stable": "全部特征值具有负实部，系统渐近稳定", "marginal": "虚轴上有单特征值，其余在左半平面，系统临界稳定（李雅普诺夫意义下稳定，但不渐近稳定）",
            "unstable": "存在正实部特征值或虚轴重特征值，系统不稳定"}[st["state"]]


def solve(body: dict) -> dict:
    s = C.SS.from_spec(body)
    n = s.n
    d = Sol("状态空间分析" + ("与极点配置" if body.get("feedback") else "") + ("、观测器设计" if body.get("observer") else ""))
    d.given(rf"$A={mat(s.A)}$，$B={mat(s.B)}$，$C={mat(s.C)}$" + (rf"，$D={q(s.D)}$" if s.D != 0 else ""))
    d.ask("系统的特征值与稳定性", "能控性与能观性", "传递函数")
    d.formula("状态空间表达式", r"\dot x=Ax+Bu,\quad y=Cx+Du")
    d.formula("能控性判据", r"\operatorname{rank}\begin{bmatrix}B&AB&\cdots&A^{n-1}B\end{bmatrix}=n")
    d.formula("能观性判据", r"\operatorname{rank}\begin{bmatrix}C\\CA\\\vdots\\CA^{n-1}\end{bmatrix}=n")
    d.formula("传递函数", r"G(s)=C(sI-A)^{-1}B+D")

    d.sec("一、特征值与稳定性")
    ch = s.char()
    SI = S * sp.eye(n) - s.A
    d.step("特征多项式", rf"|sI-A|={mat(SI, _s_entry).replace('bmatrix', 'vmatrix')}={poly_ex(ch)}", "derive")
    d.step("令其为零，解得特征值", F.root_list(P.roots_mult(ch), r"\lambda"))
    d.step(stab_text(ch) + "。", None, "result")
    X = C.lyapunov(s.A)
    if X is not None and n <= 3:
        minors = [X[:i, :i].det() for i in range(1, n + 1)]
        pos = all(m > 0 for m in minors)
        d.step("用李雅普诺夫第二法核对：取 $Q=I$，解 $A^TP+PA=-I$", rf"P={mat(X)}", "calc")
        d.step(f"各阶顺序主子式为 ${'，\\ '.join(q(m) for m in minors)}$，" + ("全部大于零，$P$ 正定，系统渐近稳定，与特征值结论一致。" if pos else "不全大于零，$P$ 不是正定矩阵，系统不是渐近稳定，与特征值结论一致。"))

    d.sec("二、能控性与能观性")
    Qc, Qo = s.ctrb(), s.obsv()
    rc, ro = Qc.rank(), Qo.rank()
    d.step("能控性矩阵", rf"Q_c={mat(Qc)},\quad \det Q_c={q(Qc.det())},\quad \operatorname{{rank}}Q_c={rc}", "subst")
    d.step("秩等于系统阶数，系统完全能控。" if rc == n else f"秩为 {rc}，小于阶数 {n}，系统不完全能控，有 {n - rc} 个状态分量不受输入影响。", None, "result")
    d.step("能观性矩阵", rf"Q_o={mat(Qo)},\quad \det Q_o={q(Qo.det())},\quad \operatorname{{rank}}Q_o={ro}", "subst")
    d.step("秩等于系统阶数，系统完全能观。" if ro == n else f"秩为 {ro}，小于阶数 {n}，系统不完全能观，有 {n - ro} 个状态分量无法由输出推知。", None, "result")
    for h in s.hidden():
        if not (h["ctrb"] and h["obsv"]):
            z = F.cplx(complex(h["re"], h["im"])).replace("+j", r"\pm j")
            bad = "、".join(t for t, ok in (("不能控", h["ctrb"]), ("不能观", h["obsv"])) if not ok)
            d.step(f"由 PBH 判据，模态 $\\lambda={z}$ {bad}" + ("。它具有负实部，会自行衰减。" if h["re"] < 0 else "。它不衰减，系统无法靠该通道稳定。" if not h["ctrb"] else "。它不衰减，却不能由输出观察到。"))

    d.sec("三、传递函数")
    nn, dd = s.tf()
    if n <= 3:
        adj = SI.adjugate().applyfunc(sp.expand)
        d.step("求逆矩阵", rf"(sI-A)^{{-1}}=\frac{{1}}{{{poly_ex(ch)}}}{mat(adj, _s_entry)}", "derive")
    tex = F.tf_latex(nn, dd, 5)
    cn, cd, g = P.gcd_cancel(nn, dd)
    d.step("代入 $G(s)=C(sI-A)^{-1}B+D$", rf"G(s)={tex}" + (rf"={F.tf_latex(cn, cd, 5)}" if P.deg(g) and not P.is_zero(nn) else ""), "subst")
    if P.deg(g) and not P.is_zero(nn):
        d.step(f"分子、分母有公因子 ${poly_ex(g)}$，发生零极点对消，对应不能控或不能观的模态。传递函数只反映既能控又能观的部分。")
    if n <= 3:
        d.sec("四、状态转移矩阵")
        ents = [[time_expr(P.poly(sp.Poly(adj[i, j], S).all_coeffs()), ch) if adj[i, j] != 0 else "0" for j in range(n)] for i in range(n)]
        d.step(r"$\Phi(t)=e^{At}=\mathcal{L}^{-1}[(sI-A)^{-1}]$，逐个元素作部分分式展开",
               r"e^{At}=\begin{bmatrix}" + r"\\".join("&".join(r) for r in ents) + r"\end{bmatrix}", "calc")
        x0 = C.parse_matrix(body.get("x0") or ",".join(["0"] * n), "x(0)")
        if len(x0) == n and any(v != 0 for v in x0):
            x0 = sp.Matrix(list(x0))
            v = (adj * x0).applyfunc(sp.expand)
            d.step(rf"初始状态 $x(0)={mat(x0)}$ 引起的零输入响应",
                   r"x(t)=e^{At}x(0)=\begin{bmatrix}" + r"\\".join(time_expr(P.poly(sp.Poly(e, S).all_coeffs()), ch) if e != 0 else "0" for e in v) + r"\end{bmatrix}", "subst")
    d.ans(rf"特征值：${F.root_list(P.roots_mult(ch), chr(92) + 'lambda')}$。{stab_text(ch)}", f"系统{'完全能控' if rc == n else '不完全能控'}，{'完全能观' if ro == n else '不完全能观'}",
          rf"$G(s)={F.tf_latex(cn, cd, 5)}$")
    ds = C.design(s, body)
    if body.get("feedback"):
        _feedback(d, s, body, ds)
    if body.get("observer"):
        _observer(d, s, body, ds)
    d.fig("ss", "输出响应与状态响应")
    d.pit("能控性由 $A$、$B$ 决定，能观性由 $A$、$C$ 决定，两者互不包含。",
          "传递函数有零极点对消时，仅凭传递函数判断稳定性会漏掉被对消的模态。",
          "计算 $AB$、$CA$ 时注意左右乘的次序。")
    return d.out()


def _feedback(d: Sol, s: C.SS, body: dict, ds: dict):
    n = s.n
    d.ask(f"设计状态反馈 $u=-Kx$，使闭环极点为 ${body.get('poles', '')}$".replace("±", r"\pm "))
    d.formula("状态反馈闭环", r"\dot x=(A-BK)x+BN_rr")
    d.formula("阿克曼公式", r"K=\begin{bmatrix}0&\cdots&0&1\end{bmatrix}Q_c^{-1}\varphi^*(A)")
    d.sec("状态反馈极点配置")
    if ds["error"]:
        d.step(ds["error"] + "。", None, "result")
        d.ans("状态反馈：" + ds["error"])
        return
    tp = ds["target"]
    d.step("期望特征多项式", rf"\varphi^*(s)={_fac(tp)}", "derive")
    if n <= 4:
        ks = sp.symbols(f"k1:{n + 1}")
        M = s.A - s.B * sp.Matrix([list(ks)])
        cs = sp.Poly(M.charpoly(S).as_expr(), S).all_coeffs()
        d.step(r"设 $K=[" + r"\ ".join(f"k_{i + 1}" for i in range(n)) + "]$，闭环特征多项式", rf"|sI-(A-BK)|={F.poly_sym(cs)}", "derive")
        eq = [rf"{F.expr(sp.expand(cs[i]))}={q(C.rat(tp[i]))}" for i in range(1, n + 1)]
        d.step("与期望多项式比较同次幂系数", r",\quad ".join(eq), "subst")
    else:
        d.step("计算 $\\varphi^*(A)$ 并代入阿克曼公式", rf"\varphi^*(A)={mat(C.poly_at(tp, s.A))}", "subst")
    d.step("解得反馈增益", rf"K={mat(ds['K'])}", "result")
    if ds["Nr"] is not None:
        d.step("为使阶跃输入无稳态误差，取前馈增益 $N_r$ 使闭环直流增益为 1", rf"N_r=\frac{{1}}{{(C-DK)(BK-A)^{{-1}}B+D}}={q(ds['Nr'])}", "subst")
    else:
        d.step("系统在 $s=0$ 处有零点，闭环直流增益为零，不能用前馈消除稳态误差。")
    d.step("状态反馈只移动极点，不改变传递函数的零点。")
    d.ans(rf"状态反馈增益 $K={mat(ds['K'])}$" + (rf"，前馈增益 $N_r={q(ds['Nr'])}$" if ds["Nr"] is not None else ""))
    d.pit("极点配置得越靠左，响应越快，但所需控制量也越大，实际中受执行器限制。")


def _observer(d: Sol, s: C.SS, body: dict, ds: dict):
    n = s.n
    d.ask(f"设计全维状态观测器，极点为 ${body.get('opoles', '')}$".replace("±", r"\pm "))
    d.formula("全维观测器", r"\dot{\hat x}=(A-LC)\hat x+(B-LD)u+Ly")
    d.sec("全维状态观测器")
    if ds["oerror"]:
        d.step(ds["oerror"] + "。", None, "result")
        d.ans("观测器：" + ds["oerror"])
        return
    op = ds["otarget"]
    d.step("观测误差 $\\tilde x=x-\\hat x$ 满足", r"\dot{\tilde x}=(A-LC)\tilde x", "derive")
    d.step("期望特征多项式", rf"\varphi_o(s)={_fac(op)}", "derive")
    if n <= 4:
        ls = sp.symbols(f"l1:{n + 1}")
        M = s.A - sp.Matrix(list(ls)) * s.C
        cs = sp.Poly(M.charpoly(S).as_expr(), S).all_coeffs()
        eq = [rf"{F.expr(sp.expand(cs[i]))}={q(C.rat(op[i]))}" for i in range(1, n + 1)]
        d.step("令 $|sI-(A-LC)|$ 与之同次幂系数相等", r",\quad ".join(eq), "subst")
    d.step("解得观测器增益", rf"L={mat(ds['L'])}", "result")
    if ds["K"] is not None:
        d.step("由分离定理，带观测器的闭环系统特征值由 $A-BK$ 和 $A-LC$ 的特征值共同组成，两部分可以独立设计。", None, "result")
    d.ans(rf"观测器增益 $L={mat(ds['L'])}$")
    d.pit("观测器极点一般取为闭环极点实部的 3 至 5 倍；取得过快会放大测量噪声。")

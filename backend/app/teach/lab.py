from __future__ import annotations

import numpy as np
import sympy as sp

from ..core import fmt as F
from ..core import lab as M
from ..core import poly as P
from .base import N, Sol, poly_ex, roman

TITLE = {"pendulum": "一级倒立摆", "motor": "直流电机调速", "msd": "弹簧-质量-阻尼系统", "tank": "水箱液位控制", "ballbeam": "球杆（小球平衡梁）系统"}
PNAME = {
    "pendulum": {"M": "小车质量 $M={}$ kg", "m": "摆杆质量 $m={}$ kg", "l": "半杆长 $l={}$ m", "b": "小车摩擦系数 $b={}$ N·s/m", "g": "$g={}$ m/s²"},
    "motor": {"R": "电枢电阻 $R={}$ Ω", "L": "电枢电感 $L={}$ H", "Kt": "转矩系数 $K_t={}$ N·m/A", "Ke": "反电势系数 $K_e={}$ V·s/rad", "J": "转动惯量 $J={}$ kg·m²", "b": "粘性摩擦 $b={}$ N·m·s/rad"},
    "msd": {"m": "质量 $m={}$ kg", "c": "阻尼系数 $c={}$ N·s/m", "k": "弹簧刚度 $k={}$ N/m"},
    "tank": {"A": "水箱截面积 $A={}$ m²", "a": "出水口面积 $a={}$ m²", "g": "$g={}$ m/s²", "Kq": "水泵流量系数 $K_q={}$ m³/(s·V)", "h0": "工作点液位 $h_0={}$ m"},
    "ballbeam": {"m": "小球质量 $m={}$ kg", "Rb": "小球半径 $R_b={}$ m", "g": "$g={}$ m/s²", "ws": "舵机自然频率 $\\omega_s={}$ rad/s", "zs": "舵机阻尼比 $\\zeta_s={}$"},
}
EQ = {
    "pendulum": [("以小车位移 $x$、摆杆偏离竖直方向的角度 $\\theta$ 为广义坐标，由拉格朗日方程得水平方向", r"(M+m)\ddot x+b\dot x+ml\ddot\theta\cos\theta-ml\dot\theta^2\sin\theta=u"),
                 ("转动方向（均质杆 $J=\\frac13ml^2$）", r"(J+ml^2)\ddot\theta+ml\ddot x\cos\theta-mgl\sin\theta=0")],
    "motor": [("电枢回路电压平衡（基尔霍夫定律）", r"L\frac{di}{dt}+Ri+K_e\omega=u"), ("转轴力矩平衡（牛顿第二定律）", r"J\frac{d\omega}{dt}+b\omega=K_ti-T_L")],
    "msd": [("对质量块应用牛顿第二定律", r"m\ddot x+c\dot x+kx=F(t)")],
    "tank": [("由质量守恒，液位变化率等于流入与流出之差", r"A\frac{dh}{dt}=q_{in}-q_{out}"), ("流出量由托里拆利定律给出，流入量与泵电压成正比", r"q_{out}=a\sqrt{2gh},\quad q_{in}=K_qu")],
    "ballbeam": [("小球沿梁纯滚动，$J=\\frac25mR_b^2$", r"\left(m+\frac{J}{R_b^2}\right)\ddot r=mr\dot\varphi^2-mg\sin\varphi"), ("梁角由舵机驱动，按二阶环节近似", r"\ddot\varphi+2\zeta_s\omega_s\dot\varphi+\omega_s^2\varphi=\omega_s^2u")],
}
OUT = {"pendulum": 2, "motor": 1, "msd": 0, "tank": 0, "ballbeam": 0}
OUTN = {"pendulum": r"\frac{\Theta(s)}{U(s)}", "motor": r"\frac{\Omega(s)}{U(s)}", "msd": r"\frac{X(s)}{F(s)}", "tank": r"\frac{\Delta H(s)}{\Delta U(s)}", "ballbeam": r"\frac{R(s)}{U(s)}"}


def _charpoly(A) -> np.ndarray:
    c = np.real(np.poly(A))
    c[np.abs(c) < 1e-12 * np.max(np.abs(c))] = 0
    return c


def plant_tf(kind: str, params: dict):
    """线性化后主输出的传递函数（数值）。"""
    _, _, A, B, _, _ = M.linearize(kind, params)
    d = _charpoly(A)
    C = np.zeros(len(A))
    C[OUT[kind]] = 1
    n = _charpoly(A - B @ C[None]) - d
    n[np.abs(n) < 1e-10 * max(np.max(np.abs(n)), 1e-300)] = 0
    f = lambda c: P.poly([float(f"{x:.10g}") for x in c])
    return f(n), f(d)


def solve(st: dict) -> dict:
    kind = st.get("kind", "pendulum")
    A, B, An, Bn, (x0, u0), p = M.linearize(kind, st.get("params", {}).get(kind, {}))
    c = st.get("ctrl", {}).get(kind, {})
    s = Sol(TITLE[kind] + "：建模、线性化与控制器分析")
    s.given(*[t.replace("{}", N(p[k])) for k, t in PNAME[kind].items()])
    s.ask("建立运动微分方程", "在工作点附近线性化，求传递函数", "分析闭环稳定性")
    s.formula("小偏差线性化", r"\Delta\dot x=\left.\frac{\partial f}{\partial x}\right|_0\Delta x+\left.\frac{\partial f}{\partial u}\right|_0\Delta u", "偏离工作点较小")
    s.sec("一、机理建模")
    for t, l in EQ[kind]:
        s.step(t, l, "derive")
    X, u, ps, f = M.model(kind)
    tx = lambda e: sp.latex(e)
    s.sec("二、线性化")
    if kind == "tank":
        s.step("工作点满足 $q_{in}=q_{out}$", rf"u_0=\frac{{a\sqrt{{2gh_0}}}}{{K_q}}={N(u0)}\ \text{{V}}", "subst")
        s.step("对 $\\sqrt h$ 在 $h_0$ 处求偏导", r"\left.\frac{\partial}{\partial h}a\sqrt{2gh}\right|_{h_0}=a\sqrt{\frac{g}{2h_0}}", "derive")
    elif kind in ("motor", "msd"):
        s.step("模型本身是线性的，无需线性化，直接写成状态方程。")
    else:
        s.step({"pendulum": "在 $\\theta=0$（竖直向上）附近取 $\\sin\\theta\\approx\\theta$，$\\cos\\theta\\approx1$，略去 $\\dot\\theta^2$ 项。", "ballbeam": "在 $\\varphi=0$ 附近取 $\\sin\\varphi\\approx\\varphi$，略去 $\\dot\\varphi^2$ 项。"}[kind], None, "derive")
    vec = r"\begin{bmatrix}" + r"\\".join(tx(x) for x in X) + r"\end{bmatrix}"
    s.step("状态变量取", rf"x={vec},\quad \dot x=Ax+Bu", "derive")
    s.step("由雅可比矩阵得", rf"A={tx(sp.Matrix(A))},\quad B={tx(sp.Matrix(B))}", "derive")
    mat = lambda a: r"\begin{bmatrix}" + r"\\".join("&".join(N(v) for v in row) for row in a) + r"\end{bmatrix}"
    s.step("代入数值", rf"A={mat(An)},\quad B={mat(Bn)}", "subst")
    n, d = plant_tf(kind, p)
    n1, d1, _ = P.gcd_cancel(n, d)
    if P.deg(d1) == P.deg(d):
        n1, d1 = n, d
    k = d1[0]
    s.step("由 $G(s)=C(sI-A)^{-1}B$ 得传递函数", rf"{OUTN[kind]}={F.tf_latex(P.scale(n1, 1 / k), P.scale(d1, 1 / k), 4)}", "result")
    ev = P.roots_mult(d)
    s.step("开环极点", F.root_list(ev, "p"))
    un = any(r.real > 1e-9 for r, _ in ev)
    s.step("开环系统" + ("含右半平面极点，自身不稳定，必须加反馈控制。" if un else "没有右半平面极点。"), None, "result")
    s.sec("三、控制器与闭环分析")
    if kind in ("pendulum", "ballbeam") and c.get("mode", "lqr") != "off":
        K = np.array([float(x) for x in c.get("K", [0, 0, 0, 0])])
        s.step("采用状态反馈", r"u=-k_1(x_1-r)-k_2x_2-k_3x_3-k_4x_4", "derive")
        s.step("反馈增益（LQR 设计时由黎卡提方程 $A^TP+PA-PBR^{-1}B^TP+Q=0$ 得 $K=R^{-1}B^TP$）", rf"K=\begin{{bmatrix}}{'&'.join(N(x) for x in K)}\end{{bmatrix}}", "subst")
        ch = _charpoly(An - Bn @ K[None])
    elif kind == "msd" and c.get("mode", "force") == "force":
        w, z = np.sqrt(p["k"] / p["m"]), p["c"] / (2 * np.sqrt(p["k"] * p["m"]))
        s.step("无反馈，直接由外力驱动，与二阶标准形式比较", rf"\omega_n=\sqrt{{\frac{{k}}{{m}}}}={N(w)}\ \text{{rad/s}},\quad \zeta=\frac{{c}}{{2\sqrt{{mk}}}}={N(z)}", "subst")
        s.ans(rf"$\omega_n={N(w)}$ rad/s，$\zeta={N(z)}$（{'欠阻尼' if z < 1 else '过阻尼' if z > 1 else '临界阻尼'}）")
        ch = P.fl(d)
    elif c.get("mode") == "off":
        s.step("控制器未投入，系统按开环运行。")
        ch = P.fl(d)
    else:
        kp, ki, kd = (float(c.get(q, 0)) for q in ("kp", "ki", "kd"))
        s.step("采用 PID 控制", r"G_c(s)=K_p+\frac{K_i}{s}+K_ds=" + "+".join([N(kp)] + ([rf"\frac{{{N(ki)}}}{{s}}"] if ki else []) + ([f"{N(kd)}s"] if kd else [])), "subst")
        cn = P.poly([kd, kp, ki]) if ki else P.poly([kd, kp])
        cd = P.poly([1, 0]) if ki else P.poly([1])
        v = P.low_zeros(d) + (1 if ki else 0)
        ch = P.fl(P.add(P.mul(d, cd), P.mul(n, cn)))
        s.step(f"开环为 {roman(v)} 型系统，" + ("对阶跃给定和阶跃负载扰动均无静差。" if ki else "对阶跃给定存在静差。" if v == 0 else "对阶跃给定无静差。"))
    cp = P.poly([float(f"{x:.8g}") for x in ch / ch[0]])
    s.step("闭环特征方程", poly_ex(cp, 5) + "=0", "derive")
    rs = P.roots_mult(cp)
    s.step("闭环极点", F.root_list(rs, "s"))
    ok = all(r.real < -1e-9 for r, _ in rs)
    s.step("线性化闭环系统" + ("全部极点位于左半平面，工作点附近稳定。" if ok else "不满足全部极点在左半平面，工作点附近不稳定或临界稳定。"), None, "result")
    s.ans(rf"${OUTN[kind]}={F.tf_latex(P.scale(n1, 1 / k), P.scale(d1, 1 / k), 4)}$", "闭环系统在工作点附近" + ("稳定" if ok else "不稳定（或临界稳定）"))
    s.fig("lab", "3D 物理仿真与响应曲线")
    s.pit("线性化结论只在工作点附近成立。偏离较大时要以非线性仿真为准，例如倒立摆初始角过大时线性控制器会失效。",
          "执行器有幅值限制，线性分析给出的响应速度不一定能实现。")
    if kind == "tank":
        s.pit("水箱的时间常数随工作点液位变化，$h_0$ 越高时间常数越大，换工作点后控制器参数要重新整定。")
    return s.out()

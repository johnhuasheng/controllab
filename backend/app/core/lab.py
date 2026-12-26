"""3D 实验室物理模型的符号形式。

前端用同一组微分方程做 RK4 实时积分；这里负责用 SymPy 做雅可比线性化、LQR 设计，
并给出 SciPy 高精度参考解，用于自动化测试中校验前端积分器。
"""
from __future__ import annotations

import math

import numpy as np
import sympy as sp
from scipy.linalg import solve_continuous_are

from .errors import ControlLabError

DEFAULTS = {
    "pendulum": {"M": 1.0, "m": 0.2, "l": 0.5, "b": 0.1, "g": 9.81},
    "motor": {"R": 1.0, "L": 0.01, "Kt": 0.05, "Ke": 0.05, "J": 0.0005, "b": 0.0001},
    "msd": {"m": 1.0, "c": 0.8, "k": 20.0},
    "tank": {"A": 0.5, "a": 0.004, "g": 9.81, "Kq": 0.002, "h0": 1.0},
    "ballbeam": {"m": 0.05, "Rb": 0.02, "g": 9.81, "ws": 12.0, "zs": 0.8},
}


def _pos(p, *names):
    for n in names:
        if not p.get(n, 0) > 0:
            raise ControlLabError(f"参数 {n} 必须为正数")


def model(kind: str):
    """返回 (状态符号, 输入符号, 参数符号字典, f(x,u))。"""
    u = sp.Symbol("u")
    if kind == "pendulum":
        M, m, l, b, g = sp.symbols("M m l b g", positive=True)
        x, v, th, w = sp.symbols("x v theta omega")
        J = m * l**2 / 3  # 均质杆绕质心，l 为半杆长
        a11, a12, a22 = M + m, m * l * sp.cos(th), J + m * l**2
        r1 = u - b * v + m * l * w**2 * sp.sin(th)
        r2 = m * g * l * sp.sin(th)
        det = a11 * a22 - a12**2
        return [x, v, th, w], u, dict(M=M, m=m, l=l, b=b, g=g), [v, (a22 * r1 - a12 * r2) / det, w, (a11 * r2 - a12 * r1) / det]
    if kind == "motor":
        R, L, Kt, Ke, J, b = sp.symbols("R L K_t K_e J b", positive=True)
        i, w = sp.symbols("i omega")
        return [i, w], u, dict(R=R, L=L, Kt=Kt, Ke=Ke, J=J, b=b), [(u - R * i - Ke * w) / L, (Kt * i - b * w) / J]
    if kind == "msd":
        m, c, k = sp.symbols("m c k", positive=True)
        x, v = sp.symbols("x v")
        return [x, v], u, dict(m=m, c=c, k=k), [v, (u - c * v - k * x) / m]
    if kind == "tank":
        A, a, g, Kq = sp.symbols("A a g K_q", positive=True)
        h = sp.Symbol("h", positive=True)
        return [h], u, dict(A=A, a=a, g=g, Kq=Kq), [(Kq * u - a * sp.sqrt(2 * g * h)) / A]
    if kind == "ballbeam":
        m, Rb, g, ws, zs = sp.symbols("m R_b g omega_s zeta_s", positive=True)
        r, v, ph, w = sp.symbols("r v varphi omega")
        J = sp.Rational(2, 5) * m * Rb**2
        return [r, v, ph, w], u, dict(m=m, Rb=Rb, g=g, ws=ws, zs=zs), [
            v, (m * r * w**2 - m * g * sp.sin(ph)) / (m + J / Rb**2), w, ws**2 * (u - ph) - 2 * zs * ws * w]
    raise ControlLabError("未知实验")


def equilibrium(kind: str, p: dict):
    if kind == "tank":
        h0 = float(p.get("h0", 1.0))
        return [h0], p["a"] * math.sqrt(2 * p["g"] * h0) / p["Kq"]
    n = {"pendulum": 4, "motor": 2, "msd": 2, "ballbeam": 4}[kind]
    return [0.0] * n, 0.0


def linearize(kind: str, params: dict):
    """返回 (A符号, B符号, A数值, B数值, 平衡点)。"""
    p = {**DEFAULTS[kind], **{k: float(v) for k, v in params.items() if k in DEFAULTS[kind]}}
    _pos(p, *[k for k in p if k != "b"])
    X, u, ps, f = model(kind)
    x0, u0 = equilibrium(kind, p)
    F = sp.Matrix(f)
    if kind == "tank":
        h0 = sp.Symbol("h_0", positive=True)
        sub0 = {X[0]: h0}
        num0 = {h0: p["h0"]}
    else:
        sub0, num0 = {x: 0 for x in X}, {}
    A = sp.simplify(F.jacobian(X).subs(sub0).subs(u, 0 if kind != "tank" else u))
    B = sp.simplify(F.jacobian([u]).subs(sub0))
    num = {ps[k]: p[k] for k in ps} | num0
    return A, B, np.array(A.subs(num), float), np.array(B.subs(num), float), (x0, u0), p


def lqr(kind: str, params: dict, q: list[float], r: float) -> dict:
    if kind not in ("pendulum", "ballbeam"):
        raise ControlLabError("该实验不使用 LQR")
    _, _, A, B, _, _ = linearize(kind, params)
    if len(q) != len(A) or any(x < 0 for x in q) or r <= 0:
        raise ControlLabError("LQR 权重要求 Q≥0、R>0")
    n = len(A)
    ctr = np.hstack([np.linalg.matrix_power(A, i) @ B for i in range(n)])
    if np.linalg.matrix_rank(ctr / np.linalg.norm(ctr, axis=0)) < n:
        raise ControlLabError("线性化模型不完全可控，无法设计 LQR")
    try:
        S = solve_continuous_are(A, B, np.diag(q), np.array([[r]]))
    except (np.linalg.LinAlgError, ValueError) as e:
        raise ControlLabError("黎卡提方程无解，请增大位置权重（Q 的第一项不能为 0）") from e
    K = (B.T @ S / r)[0]
    e = np.linalg.eigvals(A - B @ K[None])
    return {"K": K.tolist(), "poles": [{"re": float(z.real), "im": float(z.imag)} for z in e], "A": A.tolist(), "B": B.ravel().tolist()}


def reference(kind: str, params: dict, x0, ufun, T: float, N: int):
    """SciPy DOP853 高精度参考解。"""
    from scipy.integrate import solve_ivp

    p = {**DEFAULTS[kind], **params}
    X, u, ps, f = model(kind)
    fn = sp.lambdify([X, u], [e.subs({ps[k]: p[k] for k in ps}) for e in f], "math")
    t = np.linspace(0, T, N)
    s = solve_ivp(lambda tt, x: fn(list(x), ufun(tt, x)), (0, T), x0, method="DOP853", t_eval=t, rtol=1e-11, atol=1e-13, max_step=T / 200)
    return t, s.y

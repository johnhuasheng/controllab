"""状态空间：能控能观性、传递函数、极点配置、全维观测器与闭环仿真。

矩阵元素以有理数保存，秩、特征多项式、增益矩阵均为精确运算，只有特征值与仿真使用浮点数。
"""
from __future__ import annotations

import re

import numpy as np
import sympy as sp
from scipy.linalg import expm

from . import poly as P
from .errors import ControlLabError
from .parser import normalize, parse_rational
from .poly import S
from .system import _roots_poly, stability

N_MAX = 6


def rat(q) -> sp.Rational:
    return sp.Rational(q.numerator, q.denominator)


def parse_matrix(text: str, what: str) -> sp.Matrix:
    """行之间用分号或换行分隔，元素之间用逗号或空格分隔；元素可为小数、分数。"""
    rows = [r for r in re.split(r"[;；\n]", (text or "").strip().strip("[]")) if r.strip()]
    if not rows:
        raise ControlLabError(f"矩阵 {what} 不能为空")
    out = []
    for r in rows:
        cells = [c for c in (re.split(r"[,，]", r) if re.search(r"[,，]", r) else r.split()) if c.strip()]
        line = []
        for c in cells:
            v = parse_rational(normalize(c.strip())).const
            if v is None or not v.is_Rational:
                raise ControlLabError(f"矩阵 {what} 的元素 “{c.strip()}” 不是数字")
            line.append(v)
        out.append(line)
    if len({len(r) for r in out}) != 1:
        raise ControlLabError(f"矩阵 {what} 各行的元素个数不同")
    return sp.Matrix(out)


class SS:
    """单输入单输出线性定常系统 ẋ=Ax+Bu，y=Cx+Du。"""

    def __init__(self, A, B, C, D):
        self.A, self.B, self.C, self.D = A, B, C, D
        self.n = A.shape[0]

    @classmethod
    def from_spec(cls, q: dict) -> "SS":
        A, B, C = (parse_matrix(q.get(k, ""), k) for k in ("A", "B", "C"))
        D = parse_matrix(q.get("D") or "0", "D")
        n = A.shape[0]
        if A.shape[1] != n:
            raise ControlLabError(f"A 必须是方阵，当前为 {A.shape[0]}×{A.shape[1]}")
        if n > N_MAX:
            raise ControlLabError(f"最多支持 {N_MAX} 阶系统")
        if B.shape == (1, n) and n > 1:
            B = B.T
        if C.shape == (n, 1) and n > 1:
            C = C.T
        if B.shape != (n, 1):
            raise ControlLabError(f"B 应为 {n}×1（单输入），当前为 {B.shape[0]}×{B.shape[1]}")
        if C.shape != (1, n):
            raise ControlLabError(f"C 应为 1×{n}（单输出），当前为 {C.shape[0]}×{C.shape[1]}")
        if D.shape != (1, 1):
            raise ControlLabError("D 应为一个数")
        return cls(A, B, C, D[0, 0])

    @classmethod
    def from_tf(cls, n: P.Poly, d: P.Poly) -> "SS":
        """能控标准型实现（先约去公因子）。"""
        n, d, _ = P.gcd_cancel(n, d)
        N = P.deg(d)
        if N < 1:
            raise ControlLabError("传递函数不含动态环节，没有状态变量")
        if P.deg(n) > N:
            raise ControlLabError("分子阶次高于分母，不能写成状态空间形式")
        if N > N_MAX:
            raise ControlLabError(f"最多支持 {N_MAX} 阶系统")
        d1 = [rat(c / d[0]) for c in d]
        n1 = [sp.Integer(0)] * (N + 1 - len(n)) + [rat(c / d[0]) for c in n]
        D = n1[0]
        b = [x - D * a for x, a in zip(n1[1:], d1[1:])]
        A = sp.zeros(N)
        for i in range(N - 1):
            A[i, i + 1] = 1
        for i in range(N):
            A[N - 1, i] = -d1[N - i]
        B = sp.zeros(N, 1)
        B[N - 1] = 1
        return cls(A, B, sp.Matrix([list(reversed(b))]), D)

    # ---- 基本量 ----
    def char(self, M=None) -> P.Poly:
        return P.poly((self.A if M is None else M).charpoly(S).all_coeffs())

    def tf(self) -> tuple[P.Poly, P.Poly]:
        """未约去公因子的传递函数 C·adj(sI-A)·B+D，其分母为特征多项式。"""
        d = sp.Poly((self.A).charpoly(S).as_expr(), S)
        # det(sI-A+BC)-det(sI-A) = C adj(sI-A) B
        e = sp.Poly((self.A - self.B * self.C).charpoly(S).as_expr(), S)
        n = e - d + self.D * d
        return P.poly(n.all_coeffs()), P.poly(d.all_coeffs())

    def ctrb(self) -> sp.Matrix:
        return sp.Matrix.hstack(*[self.A**i * self.B for i in range(self.n)])

    def obsv(self) -> sp.Matrix:
        return sp.Matrix.vstack(*[self.C * self.A**i for i in range(self.n)])

    def hidden(self) -> dict:
        """各模态的能控、能观性（PBH 秩判据；用特征多项式的公因子精确判定）。"""
        out = []
        A, B, C = (np.array(M, float) for M in (self.A, self.B, self.C))
        for r, m in P.roots_mult(self.char()):
            if r.imag < -1e-14:
                continue
            M = r * np.eye(self.n) - A
            rk = lambda X: int(np.linalg.matrix_rank(X, tol=1e-8 * max(1.0, np.linalg.norm(X))))
            out.append({"re": r.real, "im": r.imag, "mult": m, "ctrb": rk(np.hstack([M, B])) == self.n, "obsv": rk(np.vstack([M, C])) == self.n})
        return out

    # ---- 设计 ----
    def place(self, target: P.Poly) -> sp.Matrix:
        """阿克曼公式 K=[0…0 1]Qc⁻¹φ(A)。"""
        Q = self.ctrb()
        if Q.rank() < self.n:
            raise ControlLabError("系统不完全能控，不能任意配置极点")
        e = sp.zeros(1, self.n)
        e[self.n - 1] = 1
        return e * Q.inv() * poly_at(target, self.A)

    def dual(self) -> "SS":
        return SS(self.A.T, self.C.T, self.B.T, self.D)

    def observer(self, target: P.Poly) -> sp.Matrix:
        if self.obsv().rank() < self.n:
            raise ControlLabError("系统不完全能观，不能任意配置观测器极点")
        return self.dual().place(target).T


def poly_at(p: P.Poly, A: sp.Matrix) -> sp.Matrix:
    M = sp.zeros(A.shape[0])
    for c in p:
        M = M * A + rat(c) * sp.eye(A.shape[0])
    return M


def target_poly(text: str, n: int, what: str) -> P.Poly:
    p = P.poly(_roots_poly(text, what).all_coeffs())
    if P.deg(p) != n:
        raise ControlLabError(f"{what}需要 {n} 个，当前给出 {P.deg(p)} 个")
    return p


def lyapunov(A: sp.Matrix) -> sp.Matrix | None:
    """解 AᵀP+PA=-I；无唯一解时返回 None。"""
    n = A.shape[0]
    v = sp.symbols(f"p0:{n * (n + 1) // 2}")
    X, k = sp.zeros(n), 0
    for i in range(n):
        for j in range(i, n):
            X[i, j] = X[j, i] = v[k]
            k += 1
    E = A.T * X + X * A + sp.eye(n)
    M, b = sp.linear_eq_to_matrix([E[i, j] for i in range(n) for j in range(i, n)], v)
    if M.det() == 0:
        return None
    sol = M.LUsolve(b)
    return X.subs(dict(zip(v, sol)))


def design(s: SS, q: dict) -> dict:
    """按请求计算反馈增益 K、前馈增益 Nr、观测器增益 L。无法设计时给出原因。"""
    out = {"K": None, "Nr": None, "L": None, "error": None, "oerror": None}
    if q.get("feedback"):
        try:
            tp = target_poly(q.get("poles", ""), s.n, "期望闭环极点")
            K = s.place(tp)
            out |= {"K": K, "target": tp}
            Ac = s.A - s.B * K
            g = (s.C - s.D * K) * Ac.inv() * s.B if Ac.det() != 0 else None
            g0 = -g[0, 0] + s.D if g is not None else 0
            out["Nr"] = 1 / g0 if g0 != 0 else None
        except ControlLabError as e:
            out["error"] = e.message
    if q.get("observer"):
        try:
            op = target_poly(q.get("opoles", ""), s.n, "观测器极点")
            out |= {"L": s.observer(op), "otarget": op}
        except ControlLabError as e:
            out["oerror"] = e.message
    return out


def _run(A, B, C, D, x0, T, N):
    """恒定输入 1（已并入 B）的精确离散仿真。"""
    n = len(A)
    M = np.zeros((n + 1, n + 1))
    M[:n, :n], M[:n, n] = A, B
    E = expm(M * T / N)
    X = np.empty((n + 1, N + 1))
    X[:, 0] = np.append(x0, 1.0)
    k = 1
    with np.errstate(all="ignore"):
        while k <= N:
            m = min(k, N + 1 - k)
            X[:, k:k + m] = E @ X[:, :m]
            E = E @ E
            k += m
        X = np.clip(np.nan_to_num(X, nan=1e12, posinf=1e12, neginf=-1e12), -1e12, 1e12)
    return X[:n], C @ X[:n] + D


def horizon(M: np.ndarray) -> float:
    from .timeresp import nice_time

    w = np.linalg.eigvals(M)
    mag = max(np.abs(w).max(), 1e-9)
    neg = -w.real[w.real < -1e-9 * mag]
    pos = w.real[w.real > 1e-9 * mag]
    if len(pos):
        return nice_time(4 / pos.max())
    return nice_time(8 / neg.min()) if len(neg) else nice_time(20 / mag)


def simulate(s: SS, q: dict, ds: dict, N: int = 1200) -> dict:
    """原系统、状态反馈、带观测器的状态反馈三种情形，参考输入为阶跃（幅值 r）或零。"""
    n = s.n
    A, B, C = np.array(s.A, float), np.array(s.B, float)[:, 0], np.array(s.C, float)[0]
    D = float(s.D)
    x0 = parse_matrix(q.get("x0") or ",".join(["0"] * n), "x(0)")
    if x0.shape in ((1, n), (n, 1)):
        x0 = np.array(list(x0), float)
    else:
        raise ControlLabError(f"初始状态 x(0) 需要 {n} 个数")
    r = float(q.get("r", 1)) if q.get("input", "step") == "step" else 0.0
    runs = [("open", A)]
    K = None if ds["K"] is None else np.array(ds["K"], float)[0]
    L = None if ds["L"] is None else np.array(ds["L"], float)[:, 0]
    Nr = 0.0 if ds["Nr"] is None else float(ds["Nr"])
    if K is not None:
        runs.append(("fb", A - np.outer(B, K)))
    if K is not None and L is not None:
        runs.append(("obs", np.block([[A, -np.outer(B, K)], [np.outer(L, C), A - np.outer(B, K) - np.outer(L, C)]])))
    T = float(q.get("duration") or 0) or horizon(runs[-1][1])
    out = {"T": T, "t": np.linspace(0, T, N + 1), "r": r, "x0": x0}
    for name, M in runs:
        if name == "open":
            X, y = _run(M, B * r, C, D * r, x0, T, N)
            out[name] = {"x": X, "y": y, "u": np.full(N + 1, r)}
        elif name == "fb":
            v = Nr * r
            X, y = _run(M, B * v, C - D * K, D * v, x0, T, N)
            out[name] = {"x": X, "y": y, "u": v - K @ X}
        else:
            v = Nr * r  # 观测器同时引入已知输入 u，D 项在误差中抵消
            Z, _ = _run(M, np.concatenate([B, B]) * v, np.zeros(2 * n), 0.0, np.concatenate([x0, np.zeros(n)]), T, N)
            u = v - K @ Z[n:]
            out[name] = {"x": Z[:n], "xh": Z[n:], "y": C @ Z[:n] + D * u, "u": u}
    return out


def eig_info(M: sp.Matrix) -> tuple[list[dict], dict]:
    from .system import roots_info

    p = P.poly(M.charpoly(S).all_coeffs())
    return roots_info(p), stability(p)

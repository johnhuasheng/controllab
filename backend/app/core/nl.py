"""非线性系统：描述函数、自激振荡、相平面与时域仿真。

结构为 r → (−) → 非线性环节 → G(s) → y，经 H(s) 反馈。线性部分用状态转移矩阵精确推进，继电类环节的切换时刻在步内插值定位。
"""
from __future__ import annotations

import math

import numpy as np
from scipy.linalg import expm

from . import poly as P
from .dz import _real
from .errors import ControlLabError
from .freq import factors, freq_range
from .system import System
from .timeresp import nice_time

KINDS = {"relay": "理想继电特性", "relay_dz": "带死区的继电特性", "relay_hys": "带滞环的继电特性", "sat": "饱和特性", "dead": "死区特性", "backlash": "间隙特性"}
JUMP = ("relay", "relay_dz", "relay_hys")


class NL:
    def __init__(self, q: dict):
        self.kind = q.get("kind", "relay")
        if self.kind not in KINDS:
            raise ControlLabError("未知的非线性环节")
        self.M, self.h, self.k = (float(q.get(v) or 0) for v in "Mhk")
        if self.kind in JUMP and self.M <= 0:
            raise ControlLabError("继电器输出幅值 M 必须大于零")
        if self.kind != "relay" and self.h <= 0:
            raise ControlLabError("宽度参数必须大于零")
        if self.kind not in JUMP and self.k <= 0:
            raise ControlLabError("斜率 k 必须大于零")

    @property
    def amin(self) -> float:
        """描述函数的定义域下限：幅值小于它时环节没有输出，或仍工作在线性段。"""
        return 0.0 if self.kind == "relay" else self.h

    def N(self, A):
        """描述函数 N(A)，A 为正弦输入幅值。"""
        A = np.asarray(A, float)
        M, h, k = self.M, self.h, self.k
        if self.kind == "relay":
            return 4 * M / (np.pi * A) + 0j
        r = np.clip(h / A, 0, 1)
        q = np.sqrt(1 - r * r)
        if self.kind == "relay_dz":
            return 4 * M / (np.pi * A) * q + 0j
        if self.kind == "relay_hys":
            return 4 * M / (np.pi * A) * (q - 1j * r)
        if self.kind == "sat":
            return 2 * k / np.pi * (np.arcsin(r) + r * q) + 0j
        if self.kind == "dead":
            return 2 * k / np.pi * (np.pi / 2 - np.arcsin(r) - r * q) + 0j
        c = 1 - 2 * r
        return k / np.pi * (np.pi / 2 + np.arcsin(c) + 2 * c * np.sqrt(r * (1 - r))) + 4j * k * r / np.pi * (r - 1)

    def init(self, e):
        if self.kind == "relay_hys":
            return np.where(e >= 0, self.M, -self.M)
        return self.out(e, np.zeros_like(e))

    def out(self, e, mem):
        M, h, k = self.M, self.h, self.k
        if self.kind == "relay":
            return M * np.sign(e)
        if self.kind == "relay_dz":
            return M * np.sign(e) * (np.abs(e) > h)
        if self.kind == "relay_hys":
            return np.where(e > h, M, np.where(e < -h, -M, mem))
        if self.kind == "sat":
            return k * np.clip(e, -h, h)
        if self.kind == "dead":
            return k * np.sign(e) * np.maximum(np.abs(e) - h, 0)
        return np.minimum(np.maximum(mem, k * (e - h)), k * (e + h))

    def shape(self) -> dict:
        """静特性曲线，带滞环的环节分去程与回程。"""
        M, h, k = self.M, self.h, self.k
        L = 3 * h if h else 1.0
        if self.kind == "relay":
            return {"L": 1.0, "lines": [[[-1, -M], [0, -M], [0, M], [1, M]]]}
        if self.kind == "relay_dz":
            return {"L": L, "lines": [[[-L, -M], [-h, -M], [-h, 0], [h, 0], [h, M], [L, M]]]}
        if self.kind == "relay_hys":
            return {"L": L, "lines": [[[-L, -M], [h, -M], [h, M], [L, M]], [[L, M], [-h, M], [-h, -M], [-L, -M]]]}
        if self.kind == "sat":
            return {"L": L, "lines": [[[-L, -k * h], [-h, -k * h], [h, k * h], [L, k * h]]]}
        if self.kind == "dead":
            return {"L": L, "lines": [[[-L, -k * (L - h)], [-h, 0], [h, 0], [L, k * (L - h)]]]}
        A = L
        return {"L": L, "lines": [[[-A, -k * (A - h)], [-A + 2 * h, -k * (A - h)], [A, k * (A - h)]], [[A, k * (A - h)], [A - 2 * h, k * (A - h)], [-A, -k * (A - h)]]]}


class Sys:
    def __init__(self, q: dict, system: dict):
        self.y = y = System.from_spec(system)
        self.nl = NL(q)
        gn, gd, _ = P.gcd_cancel(y.gn, y.gd)
        hn, hd, _ = P.gcd_cancel(y.hn, y.hd)
        self.n, self.d, _ = P.gcd_cancel(*y.loop)
        if P.is_zero(gn) or P.is_zero(hn):
            raise ControlLabError("G(s) 或 H(s) 恒为零，没有构成反馈回路")
        if P.deg(gn) >= P.deg(gd) or P.deg(hn) > P.deg(hd):
            raise ControlLabError("非线性系统分析要求 G(s) 的分子阶次低于分母，H(s) 的分子阶次不高于分母")
        g, h = _real(gn, gd), _real(hn, hd)
        a, b = len(g[0]), len(h[0])
        self.A = np.block([[g[0], np.zeros((a, b))], [np.outer(h[1], g[2]), h[0]]])
        self.B = np.concatenate([g[1], np.zeros(b)])
        self.Cy = np.concatenate([g[2], np.zeros(b)])
        self.Cb = np.concatenate([h[3] * g[2], h[2]])
        self.na = a

    # ---- 描述函数分析 ----
    def G(self, w):
        s = 1j * np.asarray(w, float)
        with np.errstate(all="ignore"):
            return P.val(self.n, s) / P.val(self.d, s)

    def _roots(self, A: float):
        n, d = P.fl(self.n), P.fl(self.d)
        return np.roots(np.polyadd(d.astype(complex), complex(self.nl.N(A)) * n))

    def _rhp(self, A: float) -> int:
        r = self._roots(A)
        return int(np.sum(r.real > 1e-9 * (np.abs(r).max() + 1e-300)))

    def grid(self) -> np.ndarray:
        a = self.nl.amin
        if a == 0:
            return self.nl.M * np.geomspace(1e-7, 1e7, 700)
        return a * (1 + np.geomspace(1e-7, 1e5, 700))

    def cycles(self) -> list[dict]:
        """1+N(A)G(jω)=0 的解。沿 A 增大方向跟踪特征根，根穿越虚轴处即为极限环。"""
        As = self.grid()
        cnt = lambda A: int(np.sum((lambda r: (r.real > 0) & (r.imag > 1e-7 * np.abs(r)))(self._roots(A))))
        c = [cnt(a) for a in As]
        out = []
        for i in range(len(As) - 1):
            if c[i] == c[i + 1]:
                continue
            a, b = As[i], As[i + 1]
            for _ in range(60):
                m = (a + b) / 2
                a, b = (m, b) if cnt(m) == c[i] else (a, m)
            r = self._roots(a)
            r = r[r.imag > 1e-7 * np.abs(r)]
            if not len(r):
                continue
            z = r[np.argmin(np.abs(r.real) / np.abs(r))]
            if abs(z.real) > 1e-5 * abs(z):  # 实根与复根的转换，不是穿越虚轴
                continue
            lo, hi = self._rhp(a * (1 - 1e-4) if a * (1 - 1e-4) > self.nl.amin else As[i]), self._rhp(b * (1 + 1e-4))
            out.append({"A": float(a), "w": float(z.imag), "stable": lo > 0 and hi == 0, "grow": lo > hi})
        return out

    def verdict(self, cy: list[dict]) -> tuple[str, str]:
        As = self.grid()
        lo, hi = self._rhp(As[0]), self._rhp(As[-1])
        st = [c for c in cy if c["stable"]]
        if st:
            return "cycle", "存在稳定的自激振荡" + ("，另有不稳定极限环，起始扰动较小时可能不起振" if any(not c["stable"] for c in cy) and lo == 0 else "")
        if cy:
            return "limit", "只有不稳定的极限环：扰动较小时系统收敛，扰动较大时发散" if hi else "极限环不稳定"
        r = self._roots(As[len(As) // 2])
        if hi == 0 and lo == 0 and np.any((np.abs(r.real) < 1e-9 * np.abs(r)) & (r.imag > 0)):
            return "center", "特征根始终在虚轴上，系统作等幅振荡，振幅由初始条件决定"
        if hi == 0 and lo == 0:
            return "stable", "两条曲线不相交，系统不产生自激振荡，自由运动收敛"
        if hi and lo == 0:
            return "limit", "系统不产生自激振荡，但只在小范围内稳定：偏差较小时收敛，超过一定界限后单调增大"
        if hi:
            return "unstable", "两条曲线不相交，系统不稳定，偏差持续增大"
        return "stable", "系统不产生自激振荡。平衡点附近不稳定，偏差会离开零点，但不会无限增大"

    BIAS = "描述函数分析以零输入（$r=0$）为前提。线性部分没有积分环节时，不为零的给定值会使误差带有直流分量，振荡可能消失或改变"

    def biased(self, q: dict) -> bool:
        return bool(float(q.get("r") or 0)) and P.low_zeros(self.d) == 0

    def curves(self, cy: list[dict]) -> dict:
        fs = factors(self.n, self.d)
        lo, hi = freq_range(fs)
        ws = [c["w"] for c in cy]
        lo, hi = min([lo] + [w / 30 for w in ws]), max([hi] + [w * 30 for w in ws])
        w = np.unique(np.concatenate([np.geomspace(lo / 10, hi * 10, 1400), *[np.geomspace(x / 3, x * 3, 300) for x in ws]]))
        g = self.G(w)
        A = self.grid()
        i = -1 / self.nl.N(A)
        # 观察范围：以交点为主；没有交点时以 -1/N 起点和幅相曲线穿越负实轴处为准
        neg = [abs(v) for v in g[:-1][np.diff(np.sign(g.imag)) != 0] if v.real < 0]
        ref = [abs(self.G(c["w"])) for c in cy if c["stable"]] or [abs(self.G(x)) for x in ws] or neg[:1] + [float(np.min(np.abs(i)))]
        ref = [v for v in ref if 1e-9 < v < 1e9] or [float(np.median(np.abs(g)))]
        return {"w": w, "re": g.real, "im": g.imag, "A": A, "ire": i.real, "iim": i.imag, "R": 2.2 * max(ref)}

    # ---- 仿真 ----
    def obsv_state(self, y0: float) -> np.ndarray:
        """使 y(0)=y0 且各阶导数为零的初始状态。"""
        x = np.zeros(len(self.A))
        if y0:
            a = self.na
            A, C = self.A[:a, :a], self.Cy[:a]
            O = np.array([C @ np.linalg.matrix_power(A, i) for i in range(a)])
            x[:a] = np.linalg.solve(O, np.eye(a)[0] * y0)
        return x

    def run(self, X0: np.ndarray, r: float, T: float, N: int):
        """X0 每列一个初始状态，返回 (t, e, de, y, u)，各为 (N+1, m)。"""
        nl, A, B, Cb = self.nl, self.A, self.B, self.Cb
        n, h = len(A), T / N
        M = np.zeros((n + 2, n + 2))
        M[:n, :n], M[:n, n], M[n, n + 1] = A * h, B * h, 1.0
        F = expm(M)
        Ad, B0, B1 = F[:n, :n], F[:n, n][:, None], F[:n, n + 1][:, None]
        B, CA = B[:, None], Cb @ A
        X = X0.astype(float)
        e = r - Cb @ X
        mem = nl.init(e)
        jump, cbb = nl.kind in JUMP, float(Cb @ self.B)
        out = np.empty((4, N + 1, X.shape[1]))

        def part(X, u, dt):
            v = A @ X + B * u
            a = A @ v
            return X + dt * (v + dt / 2 * (a + dt / 3 * (A @ a)))

        with np.errstate(all="ignore"):
            for i in range(N + 1):
                u = mem
                out[0, i], out[1, i], out[2, i], out[3, i] = e, -(CA @ X) - cbb * u, self.Cy @ X, u
                if i == N:
                    break
                X1 = Ad @ X + B0 * u
                e1 = r - Cb @ X1
                u1 = nl.out(e1, u)
                if jump:
                    sw = u1 != u
                    if sw.any():
                        c = np.sign(np.where(u1 != 0, u1, u)) * nl.h if nl.kind != "relay" else 0.0
                        de = e1 - e
                        th = np.clip(np.where(de != 0, (c - e) / np.where(de == 0, 1, de), 1.0), 0, 1) * h
                        X1 = np.where(sw, part(part(X, u, th), u1, h - th), X1)
                        e1 = r - Cb @ X1
                else:
                    X1 = X1 + B1 * (u1 - u)
                    e1 = r - Cb @ X1
                    u1 = nl.out(e1, u)
                X, e, mem = X1, e1, u1
        return np.linspace(0, T, N + 1), *np.clip(np.nan_to_num(out, nan=1e9, posinf=1e9, neginf=-1e9), -1e9, 1e9)

    def horizon(self, cy: list[dict], amp: float) -> float:
        st = [c for c in cy if c["stable"]] or cy
        if st:
            return nice_time(14 * 2 * math.pi / min(c["w"] for c in st))
        A = max(1.5 * self.nl.amin, amp, 1e-6 if self.nl.amin else 0.05 * self.nl.M)
        r = self._roots(A)
        neg = -r.real[r.real < -1e-6 * np.abs(r).max()]
        return nice_time(min(8 / neg.min(), 400 / np.abs(r).max()) if len(neg) else 20 / np.abs(r).max())

    def steps(self, T: float, cy: list[dict]) -> int:
        f = max([abs(p) for p, _ in P.roots_mult(self.d)] + [c["w"] * 3 for c in cy])
        return int(min(16000, max(4000, T * f * 25)))

    def simulate(self, q: dict, cy: list[dict]) -> dict:
        r, y0 = float(q.get("r") or 0), float(q.get("y0") or 0)
        T = float(q.get("duration") or 0) or self.horizon(cy, max(abs(r), abs(y0)))
        N = self.steps(T, cy)
        t, e, de, y, u = (v if v.ndim == 1 else v[:, 0] for v in self.run(self.obsv_state(y0)[:, None], r, T, N))
        k = max(1, N // 2500)
        return {"T": T, "t": t[::k], "e": e[::k], "de": de[::k], "y": y[::k], "u": u[::k], "r": r, "measured": measure(t, e)}

    # ---- 相平面 ----
    @property
    def phase_ok(self) -> bool:
        return P.deg(self.d) == 2 and len(self.A) == 2 and P.deg(self.n) == 0

    def coeffs(self) -> tuple[float, float, float]:
        """ẍ_b + a1 ẋ_b + a0 x_b = K u，x_b 为反馈量。"""
        d = P.fl(self.d)
        return d[1] / d[0], d[2] / d[0], float(self.n[-1]) / d[0]

    def phase(self, q: dict, T: float, cy: list[dict]) -> dict:
        """(e, ė) 平面轨迹；starts 为给定的初始点。"""
        r = float(q.get("r") or 0)
        st = [(float(a), float(b)) for a, b in (q.get("starts") or [])[:16]]
        out = {"starts": st, "tr": []}
        if st:
            O = np.array([self.Cb, self.Cb @ self.A])
            X0 = np.linalg.solve(O, np.array([[r - a for a, _ in st], [-b for _, b in st]]))
            N = min(6000, self.steps(T, cy))
            _, e, de, _, _ = self.run(X0, r, T, N)
            k = max(1, N // 1500)
            out["tr"] = [{"e": e[::k, i], "de": de[::k, i]} for i in range(len(st))]
        return out

    def field(self, E: np.ndarray, D: np.ndarray, r: float):
        """单值环节的方向场 (ė, ë)。"""
        a1, a0, K = self.coeffs()
        u = self.nl.out(E, np.zeros_like(E))
        return D, -a1 * D + a0 * (r - E) - K * u


def measure(t, e) -> dict | None:
    """从仿真后段提取振荡幅值与频率；没有持续等幅振荡时返回 None。"""
    i = len(t) // 2
    tt, v = t[i:], e[i:]
    mid = (v.max() + v.min()) / 2
    amp = (v.max() - v.min()) / 2
    if amp < 1e-6 * max(1e-9, np.abs(e).max()) or amp >= 1e8:
        return None
    s = v - mid
    z = np.nonzero((s[:-1] < 0) & (s[1:] >= 0))[0]
    if len(z) < 3:
        return None
    tc = tt[z] - s[z] * (tt[z + 1] - tt[z]) / (s[z + 1] - s[z])
    q = len(v) // 3
    a = [np.ptp(v[:q]) / 2, np.ptp(v[-q:]) / 2]
    if abs(a[0] - a[1]) > 0.05 * max(a) or np.ptp(np.diff(tc)) > 0.2 * np.mean(np.diff(tc)):
        return None
    return {"A": float(a[1]), "w": float(2 * math.pi / np.mean(np.diff(tc)))}

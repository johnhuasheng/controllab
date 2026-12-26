"""采样控制系统：脉冲传递函数、z 域稳定性、稳态误差与采样间响应。

分母由 s 平面极点经 z=e^{pT} 逐个映射后精确相乘，因此 z=1 处的极点重数是严格的；分子由离散单位脉冲响应序列与分母卷积得到。
"""
from __future__ import annotations

import math

import numpy as np
import sympy as sp
from scipy.linalg import expm
from scipy.signal import lfilter

from . import poly as P
from . import routh
from .errors import ControlLabError
from .freq import gain_param
from .parser import parse_rational
from .poly import S
from .ss import SS, rat
from .system import System, _rat, _subs
from .timeresp import nice_time

Z = sp.Symbol("z")
ONE = P.poly([1])


def _r15(x: float) -> float:
    return float(f"{x:.15g}")


def zden(d: P.Poly, T: float) -> P.Poly:
    """s 域分母各极点按 z=e^{pT} 映射后的首一多项式。"""
    out = ONE
    for p, m in P.roots_mult(d):
        if p.imag < 0:
            continue
        a = math.exp(p.real * T)
        f = P.poly([1, -_r15(a)]) if p.imag == 0 else P.poly([1, -_r15(2 * a * math.cos(p.imag * T)), _r15(a * a)])
        for _ in range(m):
            out = P.mul(out, f)
    return out


def _real(n: P.Poly, d: P.Poly):
    """状态空间实现 (A,B,C,D)，常数环节返回零维状态。"""
    n, d, _ = P.gcd_cancel(n, d)
    if P.deg(d) == 0:
        return np.zeros((0, 0)), np.zeros(0), np.zeros(0), float(n[0] / d[0]) if P.deg(n) == 0 else math.nan
    s = SS.from_tf(n, d)
    return np.array(s.A, float), np.array(s.B, float)[:, 0], np.array(s.C, float)[0], float(s.D)


def _disc(A, B, T):
    n = len(A)
    M = np.zeros((n + 1, n + 1))
    M[:n, :n], M[:n, n] = A, B
    E = expm(M * T)
    return E[:n, :n], E[:n, n]


def _num(A, B, C, D, den: P.Poly, T: float, zoh: bool) -> P.Poly:
    N = P.deg(den)
    Ad, Bd = _disc(A, B, T)
    g, x = [D], Bd
    if not zoh:
        g, x = [float(C @ B) if len(B) else 0.0], Ad @ B
    for _ in range(N):
        g.append(float(C @ x) if len(B) else 0.0)
        x = Ad @ x
    c = np.convolve(P.fl(den), g)[: N + 1]
    if not zoh and N:
        c[N] = 0.0
    big = np.abs(c).max() or 1.0
    return P.poly([0 if abs(v) < 1e-13 * big else _r15(v) for v in c])


class Plant:
    """采样器 + (零阶保持器) + G(s)，反馈通道 H(s)。"""

    def __init__(self, y: System, T: float, zoh: bool):
        self.y, self.T, self.zoh = y, T, zoh
        gn, gd, _ = P.gcd_cancel(y.gn, y.gd)
        hn, hd, _ = P.gcd_cancel(y.hn, y.hd)
        if P.is_zero(gn):
            raise ControlLabError("G(s) 恒为零")
        if P.deg(gd) == 0:
            raise ControlLabError("G(s) 不含动态环节，无法进行采样分析")
        if P.deg(gn) > P.deg(gd) or P.deg(hn) > P.deg(hd):
            raise ControlLabError("G(s) 或 H(s) 的分子阶次高于分母，物理上不可实现")
        if not zoh and P.deg(gn) == P.deg(gd):
            raise ControlLabError("没有零阶保持器时，G(s) 的分子阶次必须低于分母阶次")
        self.gs, self.hs = (gn, gd), (hn, hd)
        g, h = _real(gn, gd), _real(hn, hd)
        a, b = len(g[0]), len(h[0])
        self.A = np.block([[g[0], np.zeros((a, b))], [np.outer(h[1], g[2]), h[0]]])
        self.B = np.concatenate([g[1], h[1] * g[3]])
        self.Cy, self.Dy = np.concatenate([g[2], np.zeros(b)]), g[3]
        self.Cb, self.Db = np.concatenate([h[3] * g[2], h[2]]), h[3] * g[3]
        dg, self.dh = zden(gd, T), zden(hd, T)
        self.G = _num(*g, dg, T, zoh), dg
        self.L = self.G if self.hs == (ONE, ONE) else (_num(self.A, self.B, self.Cb, self.Db, P.mul(dg, self.dh), T, zoh), P.mul(dg, self.dh))


class Loop:
    """离散闭环：G(z)=G[0]/G[1]，GH(z)=L[0]/L[1]，Φ=phi/char。"""

    def __init__(self, q: dict, system: dict | None = None):
        self.T = T = float(q.get("T") or 0)
        self.src = q.get("source", "plant")
        self.zoh = q.get("hold", "zoh") == "zoh"
        self.plant = self.name = self.sym = None
        if not (0 < T < 1e6):
            raise ControlLabError("采样周期 T 必须大于零")
        if self.src == "gz":
            self.names, gn, gd = parse_z(q.get("gz", ""))
            pt = tuple((k, _rat((q.get("params") or {}).get(k, 1))) for k in self.names)
            self.G = _subs(gn, pt), _subs(gd, pt)
            if P.is_zero(self.G[1]):
                raise ControlLabError("G(z) 的分母为零")
            if P.is_zero(self.G[0]):
                raise ControlLabError("G(z) 恒为零")
            if P.deg(self.G[0]) > P.deg(self.G[1]):
                raise ControlLabError("G(z) 的分子阶次高于分母，系统不满足因果性")
            self.L, self.phi = self.G, P.scale(self.G[0], 1 / self.G[1][0])
            self.value = None
            if len(self.names) == 1:
                self.name = self.names[0]
                self.value = float(pt[0][1])
                e = sp.Poly(gn.as_expr() + gd.as_expr(), S)
                self.sym = [sp.expand(c) for c in e.all_coeffs()]
        else:
            y = System.from_spec(system or {})
            self.names = []
            self.plant = p = Plant(y, T, self.zoh)
            self.G, self.L = p.G, p.L
            self.phi = P.mul(p.G[0], p.dh)
            self.name = gain_param(y)
            if self.name:
                self.value = float(y.params.get(self.name, 1))
                b = Plant(y.with_params(**{self.name: 1}), T, self.zoh).L
                k = sp.Symbol(self.name)
                n = [0] * (len(b[1]) - len(b[0])) + list(b[0])
                self.sym = [rat(u) + k * rat(P.frac(v)) for u, v in zip(b[1], n)]
        self.G, self.L = _monic(*self.G), _monic(*self.L)
        self.char = P.add(*self.L)
        if P.is_zero(self.char):
            raise ControlLabError("闭环特征多项式恒为零，系统无意义")
        if P.deg(self.char) < P.deg(self.L[1]):
            raise ControlLabError("1+GH(z) 的最高次项系数为零，闭环不满足因果性")

    # ---- 稳态 ----
    def constants(self) -> dict:
        if self.plant:
            y = self.plant.y
            n, d, _ = P.gcd_cancel(*y.loop)
            v = P.low_zeros(d) - P.low_zeros(n)
        else:
            n, d, _ = P.gcd_cancel(*self.L)
            v = _ones(d) - _ones(n)
        n, d = self.L
        a, b = _ones(d), 0
        for _ in range(a):
            d = _div1(d)
        if v < a:  # 分子在 z=1 处有零点，与分母对消
            b = a - v
            for _ in range(b):
                n = _div1(n)
        k = float(P.val(n, 1.0) / P.val(d, 1.0))
        c = lambda i: (math.inf if v > i else k if v == i else 0.0)
        return {"type": v, "Kp": c(0), "Kv": c(1), "Ka": c(2)}

    def ess(self, kind: str, amp: float) -> float | None:
        if stability(self.char)["state"] != "stable":
            return None
        c = self.constants()
        den = {"step": 1 + c["Kp"], "ramp": c["Kv"] / self.T, "parabola": c["Ka"] / self.T**2}[kind]
        return math.inf if den == 0 else 0.0 if math.isinf(den) else amp / den

    # ---- 参数范围 ----
    def gain_range(self) -> dict | None:
        if not self.sym or len(self.sym) < 2:
            return None
        return routh.param_ranges(tuple(w_poly(self.sym)), self.name)

    def locus(self) -> dict | None:
        """z 平面根轨迹。含单个增益参数时以该参数为变量，否则以附加增益 K* 为变量。"""
        from . import rlocus as R

        k = sp.Symbol(self.name) if self.sym else None
        if k is not None and all(sp.degree(c, k) <= 1 for c in self.sym if c.has(k)):
            A, B = (P.trim(P.poly([sp.expand(c).coeff(k, i) for c in self.sym])) for i in (0, 1))
            if P.is_zero(A) or P.is_zero(B):
                return None
            name, value = self.name, self.value
        else:
            (B, A), name, value = self.L, R.K_AUX, 1.0
        if max(P.deg(A), P.deg(B)) < 1:
            return None
        L = R.Locus(A, B, name, True, value)
        br = R.branches(L)
        return {"L": L, "name": name, "K": br["K"], "roots": br["roots"], "segments": R.real_axis_segments(L), "breakaway": R.breakaway(L), "cross": _cross(L, br)}

    def t_limit(self) -> float | None:
        """当前参数下，从 T→0 起保持稳定的最大采样周期；始终稳定或始终不稳定时返回 None。"""
        if not self.plant:
            return None
        y = self.plant.y
        mag = max([abs(r) for r, _ in P.roots_mult(y.char)] + [abs(r) for r, _ in P.roots_mult(y.loop[1])] + [1e-6])

        def ok(T):
            r = np.roots(np.polyadd(*(P.fl(q) for q in Plant(y, T, self.zoh).L)))
            return bool(np.all(np.abs(r) < 1))

        Ts = np.geomspace(1e-2 / mag, 60 / mag, 70)
        if not ok(Ts[0]):
            return None
        for a, b in zip(Ts, Ts[1:]):
            if not ok(b):
                for _ in range(40):
                    m = (a + b) / 2
                    a, b = (m, b) if ok(m) else (a, m)
                return float(a)
        return None

    # ---- 响应 ----
    def simulate(self, q: dict) -> dict:
        kind, amp, T = q.get("input", "step"), float(q.get("amplitude", 1)), self.T
        N = int(q.get("N") or 0) or auto_steps(self.char)
        N = max(2, min(N, 2000))
        k = np.arange(N + 1)
        ref = lambda t: amp * (np.ones_like(t) if kind == "step" else t if kind == "ramp" else t * t / 2)
        r = ref(k * T * 1.0)
        pad = lambda p, d: np.concatenate([np.zeros(len(d) - len(p)), P.fl(p)])
        with np.errstate(all="ignore"):
            c = lfilter(pad(self.phi, self.char), P.fl(self.char), r)
            e = lfilter(pad(self.L[1], self.char), P.fl(self.char), r)
        cl = lambda v: np.clip(np.nan_to_num(v, nan=1e12, posinf=1e12, neginf=-1e12), -1e12, 1e12)
        out = {"N": N, "k": k, "tk": k * T, "r": r, "c": cl(c), "e": cl(e), "t": None}
        if self.plant:
            m = max(4, min(60, 4000 // N))
            out["t"], out["y"], out["rt"] = *self._inter(cl(e), N, m), None
            out["rt"] = ref(out["t"])
            if q.get("compare", True):
                out["yc"] = self._cont(kind, amp, N * T)
        return out

    def _inter(self, e, N, m):
        """采样时刻之间的真实输出：保持器输出为阶梯波，或理想采样得到脉冲序列。"""
        p, h = self.plant, self.T / m
        Ad, Bd = _disc(p.A, p.B, h)
        t, y, x = [], [], np.zeros(len(p.A))
        with np.errstate(all="ignore"):
            for i in range(N):
                if not self.zoh:
                    x = x + p.B * e[i]
                for j in range(m):
                    t.append((i + j / m) * self.T)
                    y.append(p.Cy @ x + (p.Dy * e[i] if self.zoh else 0))
                    x = Ad @ x + (Bd * e[i] if self.zoh else 0)
                if not np.all(np.isfinite(x)) or np.abs(x).max() > 1e12:
                    x = np.clip(np.nan_to_num(x), -1e12, 1e12)
            t.append(N * self.T)
            y.append(p.Cy @ x + (p.Dy * e[N] if self.zoh else p.Cy @ p.B * e[N]))
        return np.array(t), np.clip(np.nan_to_num(np.array(y)), -1e12, 1e12)

    def _cont(self, kind, amp, T):
        """去掉采样器与保持器后的连续系统响应。"""
        from .timeresp import curve

        y = self.plant.y
        if P.deg(y.closed[0]) > P.deg(y.char):
            return None
        t, _, v = curve(*y.closed, {"input": kind, "amplitude": amp}, T, 801)
        return {"t": t, "y": np.clip(np.nan_to_num(v), -1e12, 1e12)}


def _cross(L, br: dict) -> list[dict]:
    """根轨迹穿过单位圆处的增益：沿各分支找模越过 1 的区间，再二分求精。"""
    n = max(len(L.A), len(L.B))
    A, B = (np.concatenate([np.zeros(n - len(p)), P.fl(p)]) for p in (L.A, L.B))
    Ks, W = br["K"], np.abs(br["roots"]) - 1
    out = []
    for j in range(W.shape[1]):
        for i in np.nonzero((W[:-1, j] < 0) != (W[1:, j] < 0))[0]:
            a, b, up = Ks[i], Ks[i + 1], W[i, j] < 0
            za, zb = br["roots"][i, j], br["roots"][i + 1, j]
            for _ in range(60):
                m = (a + b) / 2
                r = np.roots(A + m * B)
                z = r[np.argmin(np.abs(r - (za + zb) / 2))]
                if (abs(z) < 1) == up:
                    a, za = m, z
                else:
                    b, zb = m, z
            k = (a + b) / 2
            z = min(np.roots(A + k * B), key=lambda v: abs(v - (za + zb) / 2))
            if k > 1e-9 * Ks[-1] and abs(abs(z) - 1) < 1e-6 and z.imag > -1e-9:
                out.append({"K": float(k), "re": float(z.real), "im": float(z.imag) if z.imag > 1e-9 else 0.0})
    return sorted(out, key=lambda c: c["K"])


def _monic(n: P.Poly, d: P.Poly):
    return P.scale(n, 1 / d[0]), P.scale(d, 1 / d[0])


def _ones(p: P.Poly) -> int:
    v = 0
    while P.deg(p) > 0 and sum(p) == 0:
        p, v = _div1(p), v + 1
    return v


def _div1(p: P.Poly) -> P.Poly:
    """除以 (z-1)，舍去余数。"""
    out, a = [], 0
    for c in p[:-1]:
        a += c
        out.append(a)
    return P.trim(out)


def parse_z(text: str):
    """解析 G(z)，返回 (参数名, 分子, 分母)，多项式变量统一记作 S。"""
    f = parse_rational(text)
    e = f.n.as_expr() / f.d.as_expr()
    if e.has(S):
        raise ControlLabError("G(z) 中不应出现 s，请用 z 作变量")
    n, d = sp.fraction(sp.cancel(sp.together(e.subs(Z, S))))
    names = sorted(str(v) for v in (n.free_symbols | d.free_symbols) - {S})
    return names, sp.Poly(n, S), sp.Poly(d, S)


def stability(char: P.Poly) -> dict:
    rs = P.roots_mult(char)
    out = sum(m for r, m in rs if abs(r) > 1 + 1e-9)
    on = [(r, m) for r, m in rs if abs(abs(r) - 1) <= 1e-9]
    if out:
        st, tx = "unstable", f"不稳定（单位圆外有 {out} 个闭环极点）"
    elif any(m > 1 for _, m in on):
        st, tx = "unstable", "不稳定（单位圆上存在重极点）"
    elif on:
        st, tx = "marginal", "临界稳定（单位圆上存在单极点，其余在圆内）"
    else:
        st, tx = "stable", "稳定（全部闭环极点位于单位圆内）"
    return {"state": st, "text": tx, "out": out, "on": sum(m for _, m in on)}


def w_poly(cs) -> list:
    """令 z=(w+1)/(w-1)，返回 w 域特征多项式系数。单位圆内部对应 w 左半平面。"""
    n = len(cs) - 1
    e = sum(c * (S + 1) ** (n - i) * (S - 1) ** i for i, c in enumerate(cs))
    p = sp.Poly(sp.expand(e), S)
    a = p.all_coeffs()
    return [sp.Integer(0)] * (n + 1 - len(a)) + a


def jury(cs) -> list[list[float]]:
    """朱利表的奇数行（按 z 的升幂排列），末行有三个元素。"""
    row = [float(c) for c in reversed(cs)]
    rows = [row]
    while len(row) > 3:
        n = len(row) - 1
        row = [row[0] * row[j] - row[n] * row[n - j] for j in range(n)]
        rows.append(row)
    return rows


def auto_steps(char: P.Poly) -> int:
    m = [abs(r) for r, _ in P.roots_mult(char)]
    top = max(m, default=0.0)
    if top > 1 + 1e-9:
        n = math.log(60) / math.log(top)
    elif top > 1 - 1e-9:
        return 40
    else:
        n = math.log(0.005) / math.log(top) if top > 0 else 0
    return int(nice_time(max(10, min(400, n))) + 0.5)


def metrics(l: Loop, s: dict, amp: float, band: float = 0.05) -> dict | None:
    """由采样点求阶跃响应指标，末值为 Φ(1)·amp。"""
    if stability(l.char)["state"] != "stable":
        return None
    end = float(P.val(l.phi, 1.0) / P.val(l.char, 1.0)) * amp
    if abs(end) < 1e-9 * abs(amp):
        return None
    v = s["c"] / end
    i = int(np.argmax(v))
    bad = np.nonzero(np.abs(v - 1) > band)[0]
    over = v[i] > 1 + 1e-6
    return {"final": end, "overshoot": (float(v[i]) - 1) * 100 if over else 0.0, "peak_k": i if over else None,
            "settling_k": None if len(bad) and bad[-1] == len(v) - 1 else int(bad[-1]) + 1 if len(bad) else 0}

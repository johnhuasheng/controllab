"""根轨迹：对任意线性出现在特征方程中的参数 K，化为 A(s)+K·B(s)=0。

当 K 为开环增益时 A、B 即开环分母、分子；当 K 为其他参数时自动得到等效开环传递函数（参数根轨迹）。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from fractions import Fraction

import numpy as np
import sympy as sp

from . import poly as P
from .errors import ControlLabError
from .poly import S
from .system import System, stability

K_AUX = "K*"  # 传函中没有可变参数时引入的附加增益


@dataclass
class Locus:
    A: P.Poly
    B: P.Poly
    param: str
    is_gain: bool          # 参数是否为开环增益（而非广义参数）
    value: float           # 参数当前值

    @property
    def lead(self) -> float:
        return float(self.B[0] / self.A[0])

    @property
    def poles(self):
        return P.roots_mult(self.A)

    @property
    def zeros(self):
        return P.roots_mult(self.B)

    def char(self, k) -> P.Poly:
        return P.add(self.A, P.scale(self.B, k))


def candidates(sys: System) -> list[str]:
    """特征方程对其为一次的参数。"""
    e = (sys.G.d.as_expr() * sys.H.d.as_expr() + sys.G.n.as_expr() * sys.H.n.as_expr())
    out = []
    for n in sys.names:
        x = sp.Symbol(n)
        if sp.degree(sp.expand(e), x) == 1:
            out.append(n)
    return out


def build(sys: System, param: str | None = None) -> Locus:
    if max(P.deg(sys.loop[0]), P.deg(sys.loop[1])) < 1:
        raise ControlLabError("开环传递函数是纯比例环节，没有极点和零点，不存在根轨迹")
    cands = candidates(sys)
    if not cands:
        n, d = sys.loop
        if P.is_zero(n):
            raise ControlLabError("开环传递函数为零，无法绘制根轨迹")
        return Locus(d, n, K_AUX, True, 1.0)
    p = param if param in cands else cands[0]
    # 直接在表达式层面提取 A、B（参数取 0 时 G 可能退化）
    e = sp.expand(sys.G.d.as_expr() * sys.H.d.as_expr() + sys.G.n.as_expr() * sys.H.n.as_expr())
    x = sp.Symbol(p)
    subs = {sp.Symbol(n): v for n, v in sys.ptuple if n != p}
    a = sp.Poly(e.coeff(x, 0).subs(subs), S)
    b = sp.Poly(e.coeff(x, 1).subs(subs), S)
    if b.is_zero or a.is_zero:
        raise ControlLabError(f"当前参数取值下特征方程不随 {p} 变化，无法绘制根轨迹")
    A, B = P.poly(a.all_coeffs()), P.poly(b.all_coeffs())
    if A[0] < 0:
        A, B = P.scale(A, -1), P.scale(B, -1)
    num_dep = x in (sys.G.n.as_expr() * sys.H.n.as_expr()).free_symbols
    den_dep = x in (sys.G.d.as_expr() * sys.H.d.as_expr()).free_symbols
    return Locus(A, B, p, num_dep and not den_dep, float(sys.params.get(p, 1)))


def real_axis_segments(L: Locus) -> list[list[float | None]]:
    """实轴上的根轨迹区间：右侧实零极点总数为奇数（B/A 首项系数为负时为偶数）。None 表示无穷。"""
    pts: dict[float, int] = {}
    for r, m in list(L.poles) + list(L.zeros):
        if r.imag == 0:
            pts[r.real] = pts.get(r.real, 0) + m
    xs = sorted(pts, reverse=True)
    want = 1 if L.lead > 0 else 0
    out, cnt = [], 0
    bounds = [None] + xs + [None]
    for i in range(len(bounds) - 1):
        if i > 0:
            cnt += pts[bounds[i]]
        if cnt % 2 == want:
            out.append([bounds[i + 1], bounds[i]])
    return out


def asymptotes(L: Locus) -> dict:
    n, m = P.deg(L.A), P.deg(L.B)
    q = n - m
    if q <= 0:
        return {"count": 0, "center": None, "angles": []}
    sp_ = sum((r * k).real for r, k in L.poles)
    sz = sum((r * k).real for r, k in L.zeros)
    base = 180.0 if L.lead > 0 else 0.0
    ang = [((base + 360.0 * k) / q) for k in range(q)]
    ang = [a - 360 if a > 180 else a for a in ang]
    return {"count": q, "center": (sp_ - sz) / q, "angles": ang}


def breakaway(L: Locus) -> list[dict]:
    """分离点/汇合点：A'B - AB' = 0 且 K>0。"""
    eq = P.sub(P.mul(P.deriv(L.A), L.B), P.mul(L.A, P.deriv(L.B)))
    out = []
    mag = max([abs(r) for r, _ in L.poles + L.zeros] + [1e-12])
    poles = [(r, m) for r, m in L.poles if m > 1]
    for r, m in poles:
        if r.imag >= 0:
            out.append({"re": r.real, "im": r.imag, "K": 0.0, "mult": m, "kind": "重极点出发", "angles": []})
    for r, mult in P.roots_mult(eq):
        if any(abs(r - q) < 1e-7 * mag for q, m in L.poles) or any(abs(r - q) < 1e-7 * mag for q, m in L.zeros):
            continue
        if r.imag < 0:
            continue
        k = -complex(P.val(L.A, r)) / complex(P.val(L.B, r))
        if abs(k.imag) > 1e-6 * abs(k) or k.real <= 0:
            continue
        kind = "分离点"
        if r.imag == 0:
            # K 沿实轴取极大为分离点，取极小为汇合点
            h = 1e-4 * mag
            f = lambda x: float(-P.val(L.A, x) / P.val(L.B, x))
            if f(r.real + h) > k.real and f(r.real - h) > k.real:
                kind = "汇合点"
            elif not (f(r.real + h) < k.real and f(r.real - h) < k.real):
                kind = "分离/汇合点"
        else:
            kind = "复平面分离点"
        l = mult + 1
        out.append({"re": r.real, "im": r.imag, "K": k.real, "mult": l, "kind": kind,
                    "angles": [180.0 * (2 * i + 1) / l for i in range(l)] if l > 1 else []})
    out.sort(key=lambda d: d["K"])
    return out


def _angle(z: complex) -> float:
    return math.degrees(math.atan2(z.imag, z.real))


def _norm(a: float) -> float:
    a = (a + 180.0) % 360.0 - 180.0
    return 180.0 if abs(a + 180) < 1e-9 else a


def departure_angles(L: Locus) -> list[dict]:
    """复极点的出射角与复零点的入射角（只列上半平面，下半平面取负）。"""
    out = []
    base = 180.0 if L.lead > 0 else 0.0
    for which, own, other in (("pole", L.poles, L.zeros), ("zero", L.zeros, L.poles)):
        for r, m in own:
            if r.imag <= 0:
                continue
            same = [(q, k, _angle(r - q)) for q, k in own if q != r]
            opp = [(q, k, _angle(r - q)) for q, k in other if abs(q - r) > 1e-12]
            tot = base + sum(k * a for _, k, a in opp) - sum(k * a for _, k, a in same)
            angs = sorted({round(_norm((tot + 360.0 * i) / m), 9) for i in range(m)})
            out.append({"type": which, "re": r.real, "im": r.imag, "mult": m, "angles": angs,
                        "from_same": [{"re": q.real, "im": q.imag, "mult": k, "angle": a} for q, k, a in same],
                        "from_other": [{"re": q.real, "im": q.imag, "mult": k, "angle": a} for q, k, a in opp]})
    return out


def _split_jw(p: P.Poly) -> tuple[P.Poly, P.Poly]:
    """p(jω) 的实部、虚部，作为 ω 的多项式（降幂）。"""
    n = P.deg(p)
    re = [Fraction(0)] * (n + 1)
    im = [Fraction(0)] * (n + 1)
    for i, c in enumerate(p):
        k = n - i
        if k % 2 == 0:
            re[i] = c * (-1) ** (k // 2)
        else:
            im[i] = c * (-1) ** ((k - 1) // 2)
    return P.trim(re), P.trim(im)


def jw_crossings(L: Locus) -> list[dict]:
    """与虚轴交点：Re、Im 联立消去 K，得到 ω 的多项式精确求解。"""
    ar, ai = _split_jw(L.A)
    br, bi = _split_jw(L.B)
    eq = P.sub(P.mul(ai, br), P.mul(ar, bi))
    out = []
    ws = [r.real for r, _ in P.roots_mult(eq) if r.imag == 0 and r.real >= 0] if not P.is_zero(eq) else []
    if 0.0 not in ws:
        ws.append(0.0)
    mag = max([abs(r) for r, _ in L.poles + L.zeros] + [1e-12])
    for w in sorted(ws):
        s = complex(0, w)
        a, b = complex(P.val(L.A, s)), complex(P.val(L.B, s))
        if abs(b) == 0 or any(abs(s - z) < 1e-9 * mag for z, _ in L.zeros):
            continue
        k = -a / b
        if abs(k.imag) > 1e-6 * max(abs(k), 1e-12):
            continue
        if k.real <= 1e-12 or any(abs(s - p) < 1e-9 * mag for p, _ in L.poles):
            continue
        out.append({"w": w, "K": k.real})
    out.sort(key=lambda d: d["K"])
    return out


def stable_ranges(L: Locus) -> list[dict]:
    """K>0 范围内的稳定区间：以虚轴交点为分界，区间内取点判稳。"""
    ks = sorted({c["K"] for c in jw_crossings(L)})
    if P.deg(L.A) == P.deg(L.B) and L.lead < 0:
        ks = sorted(set(ks) | {-1 / L.lead})
    edges = [0.0] + ks + [math.inf]
    out = []
    for lo, hi in zip(edges, edges[1:]):
        mid = (lo + hi) / 2 if math.isfinite(hi) else (2 * lo + 1 if lo else 1.0)
        ok = all(stability(L.char(P.frac(q)))["state"] == "stable"
                 for q in ([mid] if math.isfinite(hi) else [mid, 100 * mid]))
        if ok:
            if out and out[-1]["hi"] == lo:
                out[-1]["hi"] = hi
            else:
                out.append({"lo": lo, "hi": hi})
    return out


def _eig_roots(cs: np.ndarray) -> np.ndarray:
    """批量求根。cs: (M, n+1) 降幂系数。"""
    n = cs.shape[1] - 1
    if n == 0:
        return np.zeros((len(cs), 0), complex)
    c = cs[:, 1:] / cs[:, :1]
    M = np.zeros((len(cs), n, n))
    M[:, 0, :] = -c
    if n > 1:
        M[:, range(1, n), range(n - 1)] = 1
    return np.linalg.eigvals(M).astype(complex)


def _match(prev: np.ndarray, cur: np.ndarray, vel: np.ndarray | None) -> np.ndarray:
    from scipy.optimize import linear_sum_assignment

    pred = prev if vel is None else prev + vel
    _, j = linear_sum_assignment(np.abs(pred[:, None] - cur[None, :]))
    return cur[j]


def branches(L: Locus, kmax: float | None = None) -> dict:
    n, m = P.deg(L.A), P.deg(L.B)
    N = max(n, m)
    A = np.concatenate([np.zeros(N - n), P.fl(L.A)])
    B = np.concatenate([np.zeros(N - m), P.fl(L.B)])
    crit = [d["K"] for d in breakaway(L) if d["K"] > 0] + [c["K"] for c in jw_crossings(L)]
    pz = [r for r, _ in L.poles + L.zeros]
    span = max([abs(r) for r in pz] + [1.0])
    # 视野半径：让关键点都可见
    view = max([abs(r) for r in pz] + [abs(complex(d["re"], d["im"])) for d in breakaway(L)]
               + [c["w"] for c in jw_crossings(L)] + [1e-9])
    lead = abs(L.lead)
    q = n - m
    if kmax is None:
        # 渐近线方向上走出约 4 倍视野所需的增益
        kfar = (4 * view) ** max(q, 1) / lead if q > 0 else 200.0 * max([abs(P.val(L.A, 1j * view)) / max(abs(P.val(L.B, 1j * view)), 1e-300), 1e-9])
        kmax = max(kfar, 3 * max(crit, default=0), 2 * L.value)
    kref = max(min(crit, default=kmax) * 1e-3, kmax * 1e-9)
    ks = np.concatenate([[0.0], np.geomspace(kref * 1e-3, kmax, 260), np.linspace(0, kmax, 60)[1:], crit])
    for c in crit:  # 临界点附近加密，保证分离点处曲线光滑
        ks = np.concatenate([ks, c * (1 + np.array([-1, 1])[:, None] * np.geomspace(1e-7, 0.2, 24)[None]).ravel()])
    if n < m:
        ks = ks[ks > 0]
    ks = np.unique(ks[(ks >= 0) & (ks <= kmax)])
    if P.deg(L.A) == P.deg(L.B) and L.lead < 0:
        ks = ks[np.abs(1 + ks * L.lead) > 1e-9]
    tol = 0.02 * view
    for _ in range(6):  # 自适应加密
        R = _eig_roots(A[None] + ks[:, None] * B[None])
        R = _track(R)
        step = np.abs(np.diff(R, axis=0))
        inside = (np.abs(R[:-1]) < 5 * view) | (np.abs(R[1:]) < 5 * view)
        bad = np.any((step > tol) & inside, axis=1)
        if not bad.any() or len(ks) > 2500:
            break
        ks = np.unique(np.concatenate([ks, (ks[:-1] + ks[1:])[bad] / 2]))
    R = _track(_eig_roots(A[None] + ks[:, None] * B[None]))
    return {"K": ks, "roots": R, "view": view, "kmax": float(kmax)}


def _track(R: np.ndarray) -> np.ndarray:
    out = R.copy()
    for i in range(1, len(R)):
        vel = out[i - 1] - out[i - 2] if i > 1 else None
        d = np.abs(out[i - 1][:, None] - R[i][None])
        j = d.argmin(axis=1)
        if len(set(j.tolist())) == len(j) and np.all(d[range(len(j)), j] < 0.2 * np.partition(d, 1, axis=1)[:, 1] if d.shape[1] > 1 else True):
            out[i] = R[i][j]
        else:
            out[i] = _match(out[i - 1], R[i], None if vel is None else np.where(np.abs(vel) < 1e6, vel * 0.5, 0))
    return out


def gain_at(L: Locus, s: complex) -> dict:
    """由平面上的点反求增益：先投影到最近的根轨迹点，再用幅值条件计算 K。"""
    br = branches(L)
    d = np.abs(br["roots"] - s)
    i, j = np.unravel_index(np.argmin(d), d.shape)
    ks = br["K"]
    lo, hi = ks[max(i - 1, 0)], ks[min(i + 1, len(ks) - 1)]
    A, B = P.fl(L.A), P.fl(L.B)

    def dist(k):
        c = np.polyadd(A, k * B)
        r = P.scaled_roots(c)
        q = np.abs(r - s)
        return q.min(), r[q.argmin()]

    g = (math.sqrt(5) - 1) / 2
    a, b = lo, hi
    for _ in range(60):
        x1, x2 = b - g * (b - a), a + g * (b - a)
        if dist(x1)[0] < dist(x2)[0]:
            b = x2
        else:
            a = x1
    k = (a + b) / 2
    dd, r = dist(k)
    if d[i, j] < dd:
        k, r, dd = float(ks[i]), br["roots"][i, j], d[i, j]
    v = complex(P.val(L.B, r)) / complex(P.val(L.A, r)) if abs(P.val(L.A, r)) > 0 else math.inf
    ph = _angle(v) if v != math.inf else None
    return {"K": float(k), "re": r.real, "im": r.imag, "distance": float(dd), "phase": ph}


def overshoot_of(zeta: float) -> float:
    """典型二阶系统的超调量（%）。"""
    return 100 * math.exp(-math.pi * zeta / math.sqrt(1 - zeta * zeta))


def at_damping(L: Locus, zeta: float) -> list[dict]:
    """根轨迹与等阻尼比线 s=ωn(-ζ+j√(1-ζ²)) 的交点，按 K 从小到大排列。

    A(s)+K·B(s)=0 且 K 为实数，等价于 Im[A(s)·conj B(s)]=0；沿射线这是 ωn 的实系数多项式，可直接求根。
    """
    if not 0 < zeta < 1:
        raise ControlLabError("阻尼比 ζ 必须在 0 与 1 之间（不含端点）")
    e = complex(-zeta, math.sqrt(1 - zeta * zeta))
    A, B = P.fl(L.A), P.fl(L.B)
    a = np.array([c * e ** (len(A) - 1 - i) for i, c in enumerate(A)])
    b = np.array([c * e ** (len(B) - 1 - i) for i, c in enumerate(B)])
    pr = np.polymul(a, b.conj())
    im = np.where(np.abs(pr.imag) < 1e-12 * np.abs(pr), 0.0, pr.imag)
    if not im.any():
        raise ControlLabError("这条等阻尼比线本身就是根轨迹，该阻尼比对任意增益都成立")
    out = []
    for r in P.scaled_roots(im):
        if r.real <= 0 or abs(r.imag) > 1e-6 * abs(r):
            continue
        w = float(P._polish(im, complex(r.real)).real)
        s = w * e
        va, vb = complex(np.polyval(A, s)), complex(np.polyval(B, s))
        # 射线恰好经过开环极点（K=0）或开环零点（K→∞）时不是有效解
        if w <= 0 or any(abs(v) < 1e-9 * np.polyval(np.abs(c), w) for v, c in ((va, A), (vb, B))):
            continue
        k = (-va / vb).real
        if k <= 0 or any(abs(q["K"] - k) < 1e-9 * k and abs(q["wn"] - w) < 1e-9 * w for q in out):
            continue
        ch = L.char(P.frac(k))
        rest = [q for q in P.scaled_roots(P.fl(ch)) if min(abs(q - s), abs(q - s.conjugate())) > 1e-5 * w]
        near = max((float(q.real) for q in rest), default=None)
        out.append({"K": k, "wn": w, "re": s.real, "im": s.imag, "stable": stability(ch)["state"] == "stable",
                    # 其余极点到虚轴的距离与这对极点之比；不小于 5 时可按典型二阶系统估算
                    "ratio": None if near is None else near / s.real})
    return sorted(out, key=lambda q: q["K"])


def analyze(sys: System, param: str | None = None) -> dict:
    L = build(sys, param)
    br = branches(L)
    return {"locus": L, "branches": br, "asymptotes": asymptotes(L), "segments": real_axis_segments(L),
            "breakaway": breakaway(L), "angles": departure_angles(L), "crossings": jw_crossings(L),
            "ranges": stable_ranges(L), "candidates": candidates(sys)}

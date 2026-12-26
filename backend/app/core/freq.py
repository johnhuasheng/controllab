"""频域分析：伯德图、典型环节分解、渐近线、裕度、奈奎斯特判据。

相频特性由各典型环节的相角逐项相加得到，天然连续，不依赖 unwrap，低频起始相角与教材一致。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from . import fmt as F
from . import poly as P
from .errors import ControlLabError
from .rlocus import _split_jw
from .system import System, stability


@dataclass
class Factor:
    kind: str       # gain | integ | diff | lag | lead | osc | osc_lead | *_ns（右半平面）
    name: str
    latex: str
    mult: int       # 重数（≥1）
    sign: int       # +1 在分子，-1 在分母
    wc: float | None = None
    T: float | None = None
    zeta: float | None = None
    k: float | None = None
    order: int = 0

    @property
    def slope(self) -> int:
        """经过转折频率后引起的斜率变化（dB/dec）。"""
        return self.sign * self.mult * 20 * (2 if self.kind.startswith("osc") else 1)

    def mag_db(self, w):
        w = np.asarray(w, float)
        if self.kind == "gain":
            return np.full_like(w, 20 * math.log10(abs(self.k)))
        if self.kind in ("integ", "diff"):
            return self.sign * self.mult * 20 * np.log10(w)
        x = w / self.wc
        if self.kind.startswith("osc"):
            with np.errstate(divide="ignore"):
                return self.sign * self.mult * 10 * np.log10((1 - x * x) ** 2 + (2 * self.zeta * x) ** 2)
        return self.sign * self.mult * 10 * np.log10(1 + x * x)

    def phase(self, w):
        w = np.asarray(w, float)
        if self.kind == "gain":
            return np.full_like(w, 0.0 if self.k > 0 else -180.0)
        if self.kind in ("integ", "diff"):
            return np.full_like(w, self.sign * self.mult * 90.0)
        x = w / self.wc
        ns = -1 if self.kind.endswith("_ns") else 1
        if self.kind.startswith("osc"):
            z = abs(self.zeta)
            a = np.degrees(np.arctan2(2 * z * x, 1 - x * x))
        else:
            a = np.degrees(np.arctan(x))
        return self.sign * self.mult * ns * a

    def mag_asym(self, w):
        w = np.asarray(w, float)
        if self.kind in ("gain", "integ", "diff"):
            return self.mag_db(w)
        return self.slope * np.maximum(0, np.log10(w / self.wc))

    def phase_asym(self, w):
        """0.1ωc–10ωc 之间按直线近似。"""
        w = np.asarray(w, float)
        if self.kind in ("gain", "integ", "diff"):
            return self.phase(w)
        ns = -1 if self.kind.endswith("_ns") else 1
        full = self.sign * self.mult * ns * (180.0 if self.kind.startswith("osc") else 90.0)
        return full * np.clip((np.log10(w / self.wc) + 1) / 2, 0, 1)


def factors(n: P.Poly, d: P.Poly) -> list[Factor]:
    if P.is_zero(n):
        raise ControlLabError("传递函数为零，无法进行频域分析")
    n, d, _ = P.gcd_cancel(n, d)
    vn, vd = P.low_zeros(n), P.low_zeros(d)
    k = float(n[len(n) - 1 - vn] / d[len(d) - 1 - vd])
    out = [Factor("gain", "比例环节", F.num(k), 1, 1, k=k)]
    v = vd - vn
    if v > 0:
        out.append(Factor("integ", "积分环节", r"\frac{1}{s}" if v == 1 else rf"\frac{{1}}{{s^{{{v}}}}}", v, -1))
    elif v < 0:
        out.append(Factor("diff", "微分环节", "s" if v == -1 else f"s^{{{-v}}}", -v, 1))
    rest = []
    for p, sign in ((d, -1), (n, 1)):
        for r, m in P.roots_mult(p):
            if r == 0 or r.imag < 0:
                continue
            w = abs(r)
            pw = f"^{{{m}}}" if m > 1 else ""
            rhp = r.real > 0
            if r.imag == 0:
                body = F.poly_num([-1 / r.real, 1])
                kind = ("lag" if sign < 0 else "lead") + ("_ns" if rhp else "")
                name = {"lag": "惯性环节", "lead": "一阶微分环节", "lag_ns": "不稳定惯性环节", "lead_ns": "非最小相位一阶微分环节"}[kind]
                f = Factor(kind, name, "", m, sign, wc=w, T=1 / w)
            else:
                z = -r.real / w
                body = F.poly_num([1 / w**2, 2 * z / w, 1])
                kind = ("osc" if sign < 0 else "osc_lead") + ("_ns" if rhp else "")
                name = {"osc": "振荡环节", "osc_lead": "二阶微分环节", "osc_ns": "不稳定振荡环节", "osc_lead_ns": "非最小相位二阶微分环节"}[kind]
                f = Factor(kind, name, "", m, sign, wc=w, T=1 / w, zeta=z)
            q = rf"({body}){pw}" if m > 1 or sign > 0 else body
            f.latex = rf"\frac{{1}}{{{q}}}" if sign < 0 else q
            rest.append(f)
    rest.sort(key=lambda f: f.wc)
    out += rest
    for i, f in enumerate(out):
        f.order = i
    return out


def total_phase(fs, w):
    return sum(f.phase(w) for f in fs)


def total_mag(fs, w):
    return sum(f.mag_db(w) for f in fs)


def _pos_real_roots(p: P.Poly) -> list[float]:
    if P.is_zero(p) or P.deg(p) < 1:
        return []
    return sorted({r.real for r, _ in P.roots_mult(p) if r.imag == 0 and r.real > 0})


def margins(n: P.Poly, d: P.Poly, fs: list[Factor] | None = None) -> dict:
    """裕度：|L|=1 与 Im L=0 均转化为 ω 的多项式精确求根。"""
    fs = fs or factors(n, d)
    n, d, _ = P.gcd_cancel(n, d)
    nr, ni = _split_jw(n)
    dr, di = _split_jw(d)
    n2 = P.add(P.mul(nr, nr), P.mul(ni, ni))
    d2 = P.add(P.mul(dr, dr), P.mul(di, di))
    im = P.sub(P.mul(ni, dr), P.mul(nr, di))
    L = lambda w: complex(P.val(n, 1j * w)) / complex(P.val(d, 1j * w))
    gc = []
    for w in _pos_real_roots(P.sub(n2, d2)):
        ph = float(total_phase(fs, w))
        pm = (ph + 180.0) % 360.0
        pm = pm - 360 if pm > 180 else pm
        gc.append({"w": w, "phase": ph, "pm": pm})
    pc = []
    for w in _pos_real_roots(im):
        if abs(P.val(d, 1j * w)) < 1e-9 * abs(float(d[0])) * max(w, 1e-9) ** P.deg(d):
            continue
        g = L(w)
        if g.real < 0 and abs(g) > 1e-12:
            pc.append({"w": w, "gm": 1 / abs(g), "gm_db": -20 * math.log10(abs(g)), "mag": abs(g)})
    pick_pm = min(gc, key=lambda c: abs(c["pm"])) if gc else None
    pick_gm = min(pc, key=lambda c: abs(c["gm_db"])) if pc else None
    return {"gain_cross": gc, "phase_cross": pc,
            "wc": pick_pm["w"] if pick_pm else None, "pm": pick_pm["pm"] if pick_pm else None,
            "wg": pick_gm["w"] if pick_gm else None, "gm": pick_gm["gm"] if pick_gm else None,
            "gm_db": pick_gm["gm_db"] if pick_gm else None}


def gain_for_pm(n: P.Poly, d: P.Poly, pm: float) -> dict:
    """只改变开环增益时，使相位裕度等于 pm（度）所需的增益倍数。

    增益不影响相频特性，故先由 ∠L(jω)=-180°+pm 求出新的截止频率，再由幅值条件得到倍数 1/|L(jω)|。
    """
    if not 0 < pm < 180:
        raise ControlLabError("期望相位裕度必须在 0° 与 180° 之间")
    n, d, _ = P.gcd_cancel(n, d)
    if P.is_zero(n) or max(P.deg(n), P.deg(d)) < 1:
        raise ControlLabError("开环传递函数为常数，相角不随频率变化")
    nr, ni = _split_jw(n)
    dr, di = _split_jw(d)
    re = P.fl(P.add(P.mul(nr, dr), P.mul(ni, di)))
    im = P.fl(P.sub(P.mul(ni, dr), P.mul(nr, di)))
    g = math.radians(pm)
    q = np.polysub(math.cos(g) * im, math.sin(g) * re)
    out = []
    for r in P.scaled_roots(q):
        if r.real <= 0 or abs(r.imag) > 1e-6 * abs(r):
            continue
        w = float(P._polish(q, complex(r.real)).real)
        if w <= 0 or abs(P.val(d, 1j * w)) == 0:
            continue
        v = complex(P.val(n, 1j * w)) / complex(P.val(d, 1j * w))
        if abs(v) == 0 or (v * complex(math.cos(g), -math.sin(g))).real >= 0:
            continue
        k = 1 / abs(v)
        n1 = P.scale(n, k)
        mg = margins(n1, d)
        out.append({"mult": k, "db": 20 * math.log10(k), "wc": w, "stable": stability(P.add(n1, d))["state"] == "stable",
                    # 幅频多次穿越 0 dB 时，最小裕度可能出现在另一处
                    "exact": mg["pm"] is not None and abs(mg["pm"] - pm) < 1e-3, "gm_db": mg["gm_db"]})
    out.sort(key=lambda c: (not (c["stable"] and c["exact"]), -c["wc"]))
    return {"solutions": out}


def gain_param(sys: System) -> str | None:
    """整体乘在开环传递函数上的参数名；没有时返回 None。"""
    from . import rlocus

    n, d = sys.loop
    for p in rlocus.candidates(sys):
        v = sys.params.get(p, 1)
        try:
            L = rlocus.build(sys, p)
        except ControlLabError:
            continue
        if L.is_gain and P.is_zero(P.sub(P.mul(P.scale(L.B, P.frac(v)), d), P.mul(n, L.A))):
            return p
    return None


def min_phase(n: P.Poly, d: P.Poly) -> bool:
    fs = factors(n, d)
    return fs[0].k > 0 and not any(f.kind.endswith("_ns") for f in fs)


def freq_range(fs: list[Factor], mg: dict | None = None) -> tuple[float, float]:
    ws = [f.wc for f in fs if f.wc]
    if mg:
        ws += [c["w"] for c in mg["gain_cross"]] + [c["w"] for c in mg["phase_cross"]]
    if not ws:
        ws = [abs(fs[0].k) if len(fs) > 1 else 1.0]
    lo, hi = math.floor(math.log10(min(ws)) - 0.9), math.ceil(math.log10(max(ws)) + 0.9)
    return 10.0**lo, 10.0**hi


def grid(fs: list[Factor], lo: float, hi: float, N: int = 700) -> np.ndarray:
    w = np.geomspace(lo, hi, N)
    for f in fs:  # 谐振峰附近加密
        if f.zeta is not None:
            z = max(abs(f.zeta), 1e-4)
            q = f.wc * (1 + np.concatenate([-np.geomspace(z / 20, 0.5, 40), [0], np.geomspace(z / 20, 0.8, 40)]))
            w = np.concatenate([w, q])
        elif f.wc:
            w = np.append(w, f.wc)
    w = np.unique(w[(w >= lo) & (w <= hi)])
    jw = [f.wc for f in fs if f.zeta is not None and abs(f.zeta) < 1e-12]
    for x in jw:
        w = w[np.abs(w / x - 1) > 1e-7]
    return w


def segments(fs: list[Factor], lo: float, hi: float) -> list[dict]:
    """对数幅频渐近线各频段斜率。"""
    base = sum(f.sign * f.mult * 20 for f in fs if f.kind in ("integ", "diff"))
    corners = sorted(((f.wc, f) for f in fs if f.wc), key=lambda t: t[0])
    out, slope, a = [], base, lo
    for wc, f in corners:
        if wc > a:
            out.append({"w0": a, "w1": wc, "slope": slope})
        slope += f.slope
        a = max(a, wc)
    out.append({"w0": a, "w1": hi, "slope": slope})
    for s in out:
        s["y0"] = float(sum(f.mag_asym(s["w0"]) for f in fs))
        s["y1"] = float(sum(f.mag_asym(s["w1"]) for f in fs))
    return out


def asym_crossover(fs) -> float | None:
    """渐近线与 0 dB 线的交点（截止频率的近似值）。"""
    for s in segments(fs, 1e-9, 1e12):
        if (s["y0"] >= 0) != (s["y1"] >= 0) and s["slope"]:
            return float(10 ** (math.log10(s["w0"]) - s["y0"] / s["slope"]))
    return None


def resonance(n: P.Poly, d: P.Poly) -> dict:
    """闭环频域指标：谐振峰值、谐振频率、带宽。"""
    fs = factors(n, d)
    dc = None if any(f.kind in ("integ", "diff") for f in fs) else abs(fs[0].k)
    if dc is None:
        return {"dc": None, "Mr": None, "wr": None, "wb": None}
    lo, hi = freq_range(fs)
    w = grid(fs, lo / 10, hi * 10, 4000)
    m = total_mag(fs, w)
    m0 = 20 * math.log10(dc)
    i = int(np.argmax(m))
    Mr = wr = None
    if 0 < i < len(w) - 1 and m[i] > m0 + 1e-6:
        x = np.log(w[i - 1:i + 2])
        c = np.polyfit(x - x[1], m[i - 1:i + 2], 2)
        dx = -c[1] / (2 * c[0]) if c[0] < 0 else 0
        wr = float(math.exp(x[1] + dx))
        Mr = float(10 ** ((float(total_mag(fs, wr)) - m0) / 20))
    wb = None
    below = np.nonzero(m < m0 - 20 * math.log10(math.sqrt(2)))[0]
    if len(below) and below[0] > 0:
        a, b = w[below[0] - 1], w[below[0]]
        lev = m0 - 20 * math.log10(math.sqrt(2))
        for _ in range(60):
            c = math.sqrt(a * b)
            if float(total_mag(fs, c)) < lev:
                b = c
            else:
                a = c
        wb = float(math.sqrt(a * b))
    return {"dc": dc, "Mr": Mr, "wr": wr, "wb": wb}


# ------------------------------------------------------------------ 奈奎斯特

def nyquist(sys: System) -> dict:
    n, d = sys.loop
    if P.deg(n) > P.deg(d):
        raise ControlLabError("开环传递函数分子阶次高于分母，奈奎斯特判据不适用")
    n0, d0 = n, d
    n, d, g = P.gcd_cancel(n, d)
    if P.is_zero(n):
        raise ControlLabError("开环传递函数为零")
    fs = factors(n, d)
    mg = margins(n, d, fs)
    poles = P.roots_mult(d)
    mag = max([abs(r) for r, _ in poles] + [1e-9])
    jw = sorted((r.imag, m) for r, m in poles if r.real == 0 and r.imag >= 0)
    Pn = sum(m for r, m in poles if r.real > 0)
    lo, hi = freq_range(fs, mg)
    w = grid(fs, lo / 10, hi * 10, 1600)
    ex = [x for x, _ in jw if x > 0]
    for x in ex:
        w = np.concatenate([w, x * (1 + np.geomspace(1e-5, 0.3, 80)), x * (1 - np.geomspace(1e-5, 0.3, 80))])
    w = np.unique(w[w > 0])
    for x in ex:
        w = w[np.abs(w - x) > 0.9e-5 * x]
    fn, fd = P.fl(n), P.fl(d)
    L = lambda s: np.polyval(fn, s) / np.polyval(fd, s)
    curve = L(1j * w)

    # 虚轴极点处右侧小半圆（θ: -90°→90°）映射为无穷大圆弧
    arcs = []
    for x, m in jw:
        p = 1j * x
        # 留数型首系数 c：L(s) ≈ c/(s-p)^m
        dm = fd.astype(complex)
        for _ in range(m):
            dm, _r = np.polydiv(dm, np.array([1, -p]))
        c = np.polyval(fn, p) / np.polyval(dm, p)
        a0 = math.degrees(np.angle(c))
        arcs.append({"w": x, "mult": m, "start": a0 + 90.0 * m, "end": a0 - 90.0 * m,
                     "half_start": a0 if x == 0 else a0 + 90.0 * m, "c": abs(c)})
    # 是否穿过 (-1, j0)
    clp = P.roots_mult(sys.char)
    on = [r for r, m in P.roots_mult(P.add(d, n)) if abs(r.real) < 1e-9 * max(mag, abs(r))]
    if P.deg(P.add(d, n)) < P.deg(d):
        on = [complex(math.inf)]  # L(j∞) = -1
    R = None
    if not on:
        R = _winding(fn, fd, jw, w, L)
    Z = sum(m for r, m in clp if r.real > 1e-9 * max(mag, abs(r)))
    # 负实轴 (-∞,-1) 穿越（ω: 0→∞）
    cr = []
    for c in mg["phase_cross"]:
        if c["mag"] > 1:
            h = 1e-5 * c["w"]
            dy = (L(1j * (c["w"] + h)).imag - L(1j * (c["w"] - h)).imag)
            kind = "正穿越" if dy < 0 else "负穿越"  # 自上而下为正穿越（相角增大）
            cr.append({"w": c["w"], "re": -c["mag"], "kind": kind, "value": 1.0 if dy < 0 else -1.0})
    return {"num": fn, "den": fd, "w": w, "L": curve, "arcs": arcs, "P": Pn, "R": R, "N": None if R is None else R / 2,
            "Z": Z, "Z_nyq": None if R is None else Pn - R, "on_critical": bool(on), "jw_poles": jw, "crossings": cr,
            "margins": mg, "factors": fs, "hidden": P.deg(g) > 0, "stability": stability(sys.char),
            "type": sum(m for x, m in jw if x == 0), "start": _limit0(fs), "inf": _limit_inf(fn, fd, fs)}


def _limit0(fs):
    v = sum(-f.sign * f.mult for f in fs if f.kind in ("integ", "diff"))
    return {"phase": float(total_phase(fs, 1e-30)), "mag": math.inf if v > 0 else 0.0 if v < 0 else abs(fs[0].k)}


def _limit_inf(fn, fd, fs):
    q = len(fd) - len(fn)
    return {"phase": float(total_phase(fs, 1e30)), "mag": abs(fn[0] / fd[0]) if q == 0 else 0.0}


def _winding(fn, fd, jw, w, L) -> int:
    """沿完整奈氏围线对 1+L(s) 做辐角累计，得到逆时针包围 (-1,j0) 的圈数 R。

    该值完全来自开环曲线，与闭环极点求解相互独立，可用于交叉检验 Z=P-R。
    """
    mags = [abs(r) for r in P.scaled_roots(np.polyadd(fd, fn))] + [abs(r) for r in P.scaled_roots(fd)]
    crit = [r for r in P.scaled_roots(np.polyadd(fd, fn))] + [r for r in P.scaled_roots(fd)]
    eps = 1e-3
    xs = [x for x, _ in jw]
    base = min([m for m in mags if m > 0], default=1.0)
    rad = {}
    for x in xs:
        near = [abs(c - 1j * x) for c in crit if abs(c - 1j * x) > 1e-7 * max(mags + [1e-9])]
        rad[x] = eps * min(near + [base])
    top = max(mags + [1e-9]) * 1e3
    ww = np.unique(np.concatenate([[0.0], w, np.geomspace(max(min(w[0], base * 1e-4), 1e-12), top, 1500)]))
    for x in xs:
        ww = ww[np.abs(ww - x) > rad[x]]
    seq = []
    last = 0.0
    for x in sorted(xs):
        if x > 0:
            seg = ww[(ww >= last) & (ww < x - rad[x])]
            seq.append(1j * np.append(seg, x - rad[x]))
        th = np.linspace(-math.pi / 2 if x > 0 else 0, math.pi / 2, 400)
        seq.append(1j * x + rad[x] * np.exp(1j * th))
        last = x + rad[x]
    seq.append(1j * np.concatenate([[last], ww[ww > last]]))
    s = np.concatenate(seq)
    for _ in range(12):
        f = 1 + L(s)
        da = np.angle(f[1:] / f[:-1])
        bad = np.abs(da) > 0.7
        if not bad.any():
            break
        s = np.insert(s, np.nonzero(bad)[0] + 1, (s[:-1] + s[1:])[bad] / 2)
    f = 1 + L(s)
    tot = float(np.sum(np.angle(f[1:] / f[:-1])))
    # ω→∞ 的大半圆：L 为常数，辐角不再变化
    f_inf = 1 + (fn[0] / fd[0] if len(fn) == len(fd) else 0.0)
    tot += float(np.angle(f_inf / f[-1]))
    return int(round(2 * tot / (2 * math.pi)))

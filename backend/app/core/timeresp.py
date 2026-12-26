"""时域响应：矩阵指数精确离散，不使用近似积分。

有理像函数输入（阶跃/脉冲/斜坡/抛物线/正弦）直接构造 Y(s)=Φ(s)R(s) 的状态空间实现，
y(t)=C·e^{At}·B 在每个采样点上都是精确值；自定义输入按一阶保持（FOH）精确离散。
"""
from __future__ import annotations

import math

import numpy as np
from scipy.linalg import expm

from . import poly as P
from .errors import ControlLabError
from .parser import compile_time_function

N_MAX = 60000


def _companion(n: P.Poly, d: P.Poly):
    """时间缩放后的可控标准型。返回 (A, B, C, D, w0)，其中 τ = w0·t。"""
    num, den = P.fl(n), P.fl(d)
    num, den = num / den[0], den / den[0]
    N = len(den) - 1
    if N == 0:
        return np.zeros((0, 0)), np.zeros(0), np.zeros(0), float(num[-1]) if len(num) else 0.0, 1.0
    rs = [abs(r) for r in P.scaled_roots(den) if abs(r) > 0]
    w0 = float(np.exp(np.mean(np.log(rs)))) if rs else 1.0
    num = np.concatenate([np.zeros(N + 1 - len(num)), num])
    D = num[0]
    c = num[1:] - D * den[1:]
    k = np.arange(1, N + 1)
    a = den[1:] * w0**-k.astype(float)
    c = c * w0 ** (1.0 - k)  # 使 y(t)=C e^{Aτ}B
    A = np.zeros((N, N))
    A[0] = -a
    A[range(1, N), range(N - 1)] = 1
    B = np.zeros(N)
    B[0] = 1
    return A, B, c, D, w0


def _propagate(A, x0, dtau, N):
    """X[:, k] = e^{A k dτ} x0，用倍增法向量化。"""
    X = np.empty((len(x0), N))
    X[:, 0] = x0
    k = 1
    Phi = expm(A * dtau)
    while k < N:
        m = min(k, N - k)
        X[:, k:k + m] = Phi @ X[:, :m]
        Phi = Phi @ Phi
        k += m
    return X


def inverse_laplace(n: P.Poly, d: P.Poly, dt: float, N: int):
    """严格真有理像函数的原函数及导数在均匀网格上的精确值。"""
    if P.is_zero(n):
        return np.zeros(N), np.zeros(N)
    if P.deg(n) >= P.deg(d):
        raise ControlLabError("响应中含有冲激函数 δ(t)，无法用普通曲线表示")
    A, B, C, _, w0 = _companion(n, d)
    with np.errstate(all="ignore"):
        X = _propagate(A, B, w0 * dt, N)
        y, dy = C @ X, w0 * (C @ A @ X)
    lim = 1e150
    return np.clip(np.nan_to_num(y, nan=lim, posinf=lim, neginf=-lim), -lim, lim), np.clip(
        np.nan_to_num(dy, nan=lim, posinf=lim, neginf=-lim), -lim, lim)


def input_laplace(kind: str, amp: float, omega: float) -> tuple[P.Poly, P.Poly]:
    a = P.frac(amp)
    w = P.frac(omega)
    return {
        "step": ((a,), P.poly([1, 0])),
        "impulse": ((a,), P.poly([1])),
        "ramp": ((a,), P.poly([1, 0, 0])),
        "parabola": ((a,), P.poly([1, 0, 0, 0])),
        "sine": ((a * w,), P.poly([1, 0, w * w])),
    }[kind]


def input_signal(kind: str, amp: float, omega: float, t: np.ndarray, expr: str = "") -> np.ndarray:
    if kind == "step":
        return np.full_like(t, amp)
    if kind == "impulse":
        return np.zeros_like(t)
    if kind == "ramp":
        return amp * t
    if kind == "parabola":
        return amp * t * t / 2
    if kind == "sine":
        return amp * np.sin(omega * t)
    return compile_time_function(expr)(t)


def lsim(n: P.Poly, d: P.Poly, u: np.ndarray, dt: float) -> np.ndarray:
    """任意输入的零状态响应（一阶保持精确离散）。"""
    if P.deg(n) > P.deg(d):
        raise ControlLabError("传递函数分子阶次高于分母，无法仿真")
    A, B, C, D, w0 = _companion(n, d)
    m = len(B)
    if m == 0:
        return D * u
    h = w0 * dt
    M = np.zeros((m + 2, m + 2))
    M[:m, :m] = A * h
    M[:m, m] = B * h
    M[m, m + 1] = 1
    E = expm(M)
    Phi, G0, G1 = E[:m, :m], E[:m, m], E[:m, m + 1]
    # C 已按 w0 缩放成 y=C e^{Aτ}B（冲激响应对 t），卷积时需除以 w0
    C = C / w0
    x = np.zeros(m)
    y = np.empty(len(u))
    Bu0 = G0 - G1
    for k in range(len(u)):
        y[k] = C @ x
        if k + 1 < len(u):
            x = Phi @ x + Bu0 * u[k] + G1 * u[k + 1]
    return y + D * u


def horizon(char: P.Poly, extra: float = 0.0) -> tuple[float, float]:
    """根据极点选择 (指标计算时长, 最高关注频率)。"""
    rs = [r for r, _ in P.roots_mult(char)]
    if not rs:
        return 1.0, 1.0
    mag = max(abs(r) for r in rs) or 1.0
    neg = [-r.real for r in rs if r.real < -1e-9 * mag]
    pos = [r.real for r in rs if r.real > 1e-9 * mag]
    if pos:
        T = 6.0 / max(pos)
        osc = [abs(r.imag) for r in rs if r.real > 1e-9 * mag and r.imag]
        if osc:
            T = max(T, min(6 * 2 * math.pi / max(osc), 14 / max(pos)))
    elif neg:
        mult = max(m for r, m in P.roots_mult(char) if abs(-r.real - min(neg)) < 1e-6 * mag) if min(neg) else 1
        T = (10 + 3 * mult) / min(neg)
    else:
        T = 20.0 / mag
    jw = [abs(r.imag) for r in rs if abs(r.real) <= 1e-9 * mag and abs(r) > 1e-9 * mag]
    if jw and not pos:
        T = max(T if neg else 0, 10 * 2 * math.pi / min(jw))
    if any(abs(r) <= 1e-9 * mag for r in rs) and not neg and not pos and not jw:
        T = 10.0
    return T, mag


def _hermite(t0, dt, y0, y1, d0, d1, level):
    """三次 Hermite 插值求 y=level 的穿越时刻。"""
    f = lambda q: ((1 + 2 * q) * (1 - q) ** 2 * y0 + q * (1 - q) ** 2 * dt * d0 + q * q * (3 - 2 * q) * y1
                   + q * q * (q - 1) * dt * d1) - level
    a, b = 0.0, 1.0
    fa = f(a)
    if fa == 0:
        return t0
    for _ in range(50):
        m = (a + b) / 2
        fm = f(m)
        if (fm > 0) == (fa > 0):
            a, fa = m, fm
        else:
            b = m
    return t0 + dt * (a + b) / 2


def step_metrics(y, dy, dt, yss, band) -> dict:
    """由精确采样数据求阶跃指标（数值仿真值）。"""
    out = dict(steady=yss, peak=None, peak_time=None, overshoot=None, rise_time=None, rise_def=None, rise_10_90=None,
               settling=None, undershoot=None, delay=None)
    if yss is None or not math.isfinite(yss):
        return out
    if abs(yss) < 1e-12 * max(1.0, float(np.max(np.abs(y)))):
        return out
    z, dz = y / yss, dy / yss

    def cross(level):
        if z[0] >= level:
            return 0.0
        idx = np.nonzero(z >= level)[0]
        if not len(idx):
            return None
        i = int(idx[0])
        return _hermite((i - 1) * dt, dt, z[i - 1], z[i], dz[i - 1], dz[i], level)

    k = int(np.argmax(z))
    zmax = float(z[k])
    tp = None
    if 0 < k < len(z) - 1 and zmax > 1 + 1e-6:
        for i in (k - 1, k):
            if dz[i] > 0 >= dz[i + 1]:
                q = dz[i] / (dz[i] - dz[i + 1])
                tp = (i + q) * dt
                h = q
                zmax = float((1 + 2 * h) * (1 - h) ** 2 * z[i] + h * (1 - h) ** 2 * dt * dz[i]
                             + h * h * (3 - 2 * h) * z[i + 1] + h * h * (h - 1) * dt * dz[i + 1])
                break
        else:
            tp = k * dt
    elif k == 0 and zmax > 1 + 1e-6:
        tp = 0.0
    out["overshoot"] = max(0.0, (zmax - 1) * 100) if tp is not None else 0.0
    if tp is not None:
        out["peak"], out["peak_time"] = zmax * yss, tp
    t10, t90, t100 = cross(0.1), cross(0.9), cross(1.0)
    if t10 is not None and t90 is not None:
        out["rise_10_90"] = t90 - t10
    if out["overshoot"] > 1e-4 and t100 is not None:
        out["rise_time"], out["rise_def"] = t100, "0→100%"
    else:
        out["rise_time"], out["rise_def"] = out["rise_10_90"], "10%→90%"
    out["delay"] = cross(0.5)
    zmin = float(np.min(z))
    if zmin < -1e-4:
        out["undershoot"] = -zmin * 100
    e = np.abs(z - 1)
    idx = np.nonzero(e > band)[0]
    if not len(idx):
        out["settling"] = 0.0
    elif idx[-1] < len(z) - 1:
        i = int(idx[-1])
        lev = 1 + band if z[i] > 1 else 1 - band
        out["settling"] = _hermite(i * dt, dt, z[i], z[i + 1], dz[i], dz[i + 1], lev)
    return out


def dcgain(n: P.Poly, d: P.Poly) -> float | None:
    n, d, _ = P.gcd_cancel(n, d)
    if d[-1] == 0:
        return None
    return float(n[-1] / d[-1])


def second_order_theory(n: P.Poly, d: P.Poly, band: float) -> dict | None:
    """仅当 Φ(s) 为无零点二阶系统时给出理论公式值，否则返回 None。"""
    n, d, _ = P.gcd_cancel(n, d)
    if P.deg(d) != 2 or P.deg(n) != 0 or float(d[2] / d[0]) <= 0:
        return None
    wn = math.sqrt(float(d[2] / d[0]))
    zeta = float(d[1] / d[0]) / (2 * wn)
    exact_crit = d[1] * d[1] == 4 * d[0] * d[2]
    r = dict(zeta=zeta, wn=wn, wd=None, sigma=zeta * wn, overshoot=None, peak_time=None, rise_time=None, settling=None,
             settling_note=None, kind="", T1=None, T2=None)
    if exact_crit:
        r["kind"], r["zeta"] = "critical", 1.0
        r["overshoot"] = 0.0
        r["settling"] = {0.02: 5.834, 0.05: 4.744}[band] / wn
        r["settling_note"] = r"%s/\omega_n" % ("5.834" if band == 0.02 else "4.744")
    elif zeta > 1:
        r["kind"] = "over"
        q = math.sqrt(zeta * zeta - 1)
        r["T1"], r["T2"] = 1 / (wn * (zeta - q)), 1 / (wn * (zeta + q))
        r["overshoot"] = 0.0
        if r["T1"] / r["T2"] >= 4:
            c = 4 if band == 0.02 else 3
            r["settling"] = c * r["T1"]
            r["settling_note"] = f"{c}T_1"
    elif zeta > 0:
        r["kind"] = "under"
        q = math.sqrt(1 - zeta * zeta)
        r["wd"] = wn * q
        r["overshoot"] = 100 * math.exp(-math.pi * zeta / q)
        r["peak_time"] = math.pi / r["wd"]
        r["rise_time"] = (math.pi - math.acos(zeta)) / r["wd"]
        c = 4 if band == 0.02 else 3
        r["settling"] = c / (zeta * wn)
        r["settling_note"] = rf"\frac{{{c}}}{{\zeta\omega_n}}"
    elif zeta == 0:
        r["kind"], r["wd"], r["overshoot"] = "undamped", wn, 100.0
    else:
        r["kind"] = "negative"
    return r


def dominant_pair(n: P.Poly, d: P.Poly) -> dict:
    """主导极点分析（高阶系统的近似依据）。"""
    n, d, _ = P.gcd_cancel(n, d)
    poles = [(r, m) for r, m in P.roots_mult(d)]
    zs = P.roots(n)
    if not poles or any(r.real >= 0 for r, _ in poles):
        return {"valid": False, "reason": "系统不稳定或临界稳定，主导极点近似不适用"}
    poles.sort(key=lambda t: -t[0].real)
    p, m = poles[0]
    sig = -p.real
    others = [r for r, _ in poles if abs(r - p) > 1e-9 * abs(p) and abs(r - p.conjugate()) > 1e-9 * abs(p)]
    ratio = min((-r.real / sig for r in others), default=math.inf)
    zr = min((abs(z) / abs(p) for z in zs), default=math.inf)
    ok = m == 1 and ratio >= 5 and zr >= 5
    why = []
    if m > 1:
        why.append("最靠近虚轴的极点为重极点")
    if ratio < 5:
        why.append(f"其余极点实部与主导极点实部之比仅为 {ratio:.2f}（要求 ≥5）")
    if zr < 5:
        why.append(f"附近存在闭环零点（模值比 {zr:.2f}，要求 ≥5）")
    return {"valid": ok, "pole": p, "ratio": ratio, "reason": "；".join(why) or "满足主导极点条件"}


def analyze(n: P.Poly, d_full: P.Poly, opts: dict) -> dict:
    """单个系统（传递函数 n/d_full）的响应与指标。"""
    kind = opts.get("input", "step")
    amp = float(opts.get("amplitude", 1))
    omega = float(opts.get("omega", 1))
    band = 0.05 if float(opts.get("band", 0.02)) > 0.035 else 0.02
    if P.deg(n) > P.deg(d_full):
        raise ControlLabError("传递函数的分子阶次高于分母（非真有理分式），物理上不可实现，无法仿真时域响应")
    cn, cd, g = P.gcd_cancel(n, d_full)
    from .system import stability

    st = stability(d_full)
    warn = []
    if P.deg(g) > 0:
        rs = [r for r in P.roots(g)]
        bad = any(r.real >= 0 for r in rs)
        warn.append("存在零极点对消：" + "、".join(f"s={F_txt(r)}" for r in rs)
                    + ("。被对消的模态不衰减，系统内部不稳定，输出曲线不能反映该模态" if bad else "。该模态不出现在输出中，但仍影响内部状态"))
    T_auto, wmax = horizon(cd)
    if kind == "sine" and omega > 0:
        T_auto = max(min(T_auto, 60 * 2 * math.pi / omega), 5 * 2 * math.pi / omega)
        wmax = max(wmax, omega)
    metrics = theory = None
    yss = None
    if kind == "step":
        dc = dcgain(cn, cd)
        rn, rd = input_laplace("step", amp, omega)
        stable_out = stability(cd)["state"] == "stable"
        yss = dc * amp if dc is not None and stable_out else None
        if yss is not None:
            osc = max([abs(r.imag) for r, _ in P.roots_mult(cd)] + [0])
            T = T_auto
            N = int(min(N_MAX, max(8000, T * osc / (2 * math.pi) * 60)))
            dt = T / (N - 1)
            if P.deg(cn) == P.deg(cd) or not P.is_zero(cn):
                y, dy = inverse_laplace(P.mul(cn, rn), P.mul(cd, rd), dt, N)
            else:
                y = dy = np.zeros(N)
            metrics = step_metrics(y, dy, dt, yss, band)
            # 快速极点使首段网格过疏时，用细网格重新求上升时间
            tr = metrics["rise_time"]
            if tr is not None and tr < 30 * dt:
                T2 = max(tr * 8, 40 * dt)
                dt2 = T2 / 7999
                y2, dy2 = inverse_laplace(P.mul(cn, rn), P.mul(cd, rd), dt2, 8000)
                m2 = step_metrics(y2, dy2, dt2, yss, band)
                for key in ("rise_time", "rise_10_90", "delay"):
                    if m2[key] is not None:
                        metrics[key] = m2[key]
                if metrics["peak_time"] is not None and metrics["peak_time"] < T2 * 0.9 and m2["peak_time"] is not None:
                    for key in ("peak_time", "peak", "overshoot"):
                        metrics[key] = m2[key]
        else:
            metrics = step_metrics(np.zeros(2), np.zeros(2), 1, None, band)
        theory = second_order_theory(cn, cd, band)
    T = float(opts.get("duration") or 0)
    if T <= 0:
        T = T_auto
        if metrics and metrics.get("settling"):
            T = min(T_auto, max(1.7 * metrics["settling"], 2.2 * (metrics["peak_time"] or 0)))
        T = nice_time(T)
    return dict(band=band, amp=amp, kind=kind, omega=omega, T=T, stability=st, metrics=metrics, theory=theory,
                warnings=warn, steady=yss, cancelled=(cn, cd))


def F_txt(z: complex) -> str:
    from .fmt import cplx, txt
    return cplx(z).replace("{", "").replace("}", "") if z.imag else txt(z.real)


def nice_time(T: float) -> float:
    if not math.isfinite(T) or T <= 0:
        return 10.0
    e = 10 ** math.floor(math.log10(T))
    for m in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10):
        if T <= m * e * 1.0001:
            return m * e
    return 10 * e


def curve(n: P.Poly, d: P.Poly, opts: dict, T: float, N: int = 1501):
    """绘图用曲线。返回 (t, r, y)。"""
    kind = opts.get("input", "step")
    amp, omega = float(opts.get("amplitude", 1)), float(opts.get("omega", 1))
    osc = max([abs(r.imag) for r, _ in P.roots_mult(d)] + [omega if kind == "sine" else 0])
    N = int(min(8001, max(N, T * osc / (2 * math.pi) * 40)))
    t = np.linspace(0, T, N)
    dt = t[1]
    if kind == "custom":
        M = max(1, 6000 // N)
        tf = np.linspace(0, T, (N - 1) * M + 1)
        u = input_signal(kind, amp, omega, tf, opts.get("expr", "u(t)"))
        y = lsim(n, d, u, tf[1])
        return t, u[::M], y[::M]
    rn, rd = input_laplace(kind, amp, omega)
    nn, dd = P.mul(n, rn), P.mul(d, rd)
    if P.deg(nn) >= P.deg(dd):  # 仅脉冲 + 直通项
        lead = nn[0] / dd[0]
        nn = P.sub(nn, P.scale(dd, lead))
    y, _ = inverse_laplace(nn, dd, dt, N)
    return t, input_signal(kind, amp, omega, t), y


def error_constants(sys) -> dict:
    """系统型别与静态误差系数（开环传函 GH）。"""
    n, d = sys.loop
    n, d, _ = P.gcd_cancel(n, d)
    v = P.low_zeros(d) - P.low_zeros(n)
    k = float(n[len(n) - 1 - P.low_zeros(n)] / d[len(d) - 1 - P.low_zeros(d)]) if not P.is_zero(n) else 0.0
    c = lambda i: (math.inf if v > i else k if v == i else 0.0)
    return {"type": v, "K": k, "Kp": c(0), "Kv": c(1), "Ka": c(2)}


def steady_error(sys, kind: str, amp: float) -> float | None:
    """终值定理求稳态误差（按输入端定义 E=R-HY）；系统不稳定时返回 None。"""
    from .system import stability

    if stability(sys.char)["state"] != "stable" or kind not in ("step", "ramp", "parabola"):
        return None
    ec = error_constants(sys)
    den = {"step": 1 + ec["Kp"], "ramp": ec["Kv"], "parabola": ec["Ka"]}[kind]
    if den == 0:
        return math.inf
    return 0.0 if math.isinf(den) else amp / den

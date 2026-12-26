"""PID 控制仿真。

被控对象、积分器、微分滤波器组成的闭环在“线性 / 上饱和 / 下饱和”每个模式下都是线性系统，
因此每个模式用矩阵指数精确离散；一步之内发生模式切换时再细分步长，兼顾刚性、速度与精度。
"""
from __future__ import annotations

import math

import numpy as np
from scipy.linalg import expm

from . import poly as P
from .errors import ControlLabError
from .freq import margins
from .system import System, stability
from .timeresp import nice_time

SUB = 16


def controller_tf(kp, ki, kd, nf) -> tuple[P.Poly, P.Poly]:
    """C(s)=Kp+Ki/s+Kd·N·s/(s+N)。"""
    kp, ki, kd, nf = map(P.frac, (kp, ki, kd, nf))
    n, d = (kp,), (P.frac(1),)
    if ki:
        n, d = P.poly([kp, ki]), P.poly([1, 0])
    if kd:
        nn, dd = P.poly([kd * nf, 0]), P.poly([1, nf])
        n, d = P.add(P.mul(n, dd), P.mul(nn, d)), P.mul(d, dd)
    return n, d


def _plant(n, d):
    num, den = P.fl(n), P.fl(d)
    num, den = num / den[0], den / den[0]
    m = len(den) - 1
    A = np.zeros((m, m))
    A[0] = -den[1:]
    if m > 1:
        A[range(1, m), range(m - 1)] = 1
    B = np.zeros(m)
    B[0] = 1
    C = np.concatenate([np.zeros(m - len(num)), num])
    # 平衡缩放，改善条件数
    rs = [abs(r) for r in P.scaled_roots(den) if abs(r) > 0]
    w = float(np.exp(np.mean(np.log(rs)))) if rs else 1.0
    s = w ** np.arange(m)
    return A * s[:, None] / s[None, :], B * s, C / s


def closed_char(sys: System, c: dict) -> P.Poly:
    n, d = controller_tf(c["kp"], c["ki"], c["kd"], c["n"])
    return P.add(P.mul(sys.gd, d), P.mul(sys.gn, n))


def auto_time(sys: System, c: dict) -> float:
    rs = [r for r, _ in P.roots_mult(closed_char(sys, c))]
    mag = max((abs(r) for r in rs), default=1)
    neg = sorted(-r.real for r in rs if r.real < -1e-9 * mag)
    pos = [r.real for r in rs if r.real > 1e-9 * mag]
    if pos:
        return nice_time(min(max(8 / max(pos), 2), 100 / max(pos)))
    return nice_time(7 / neg[0] if neg else 20 / mag)


def simulate(sys: System, c: dict, opt: dict, N: int | None = None) -> dict:
    gn, gd = sys.gn, sys.gd
    if P.is_zero(gn):
        raise ControlLabError("被控对象传递函数为零")
    if P.deg(gn) >= P.deg(gd):
        raise ControlLabError("PID 仿真要求被控对象为严格真分式（分子阶次低于分母阶次），请检查 G(s)")
    kp, ki, kd, nf = (float(c[k]) for k in ("kp", "ki", "kd", "n"))
    A, B, C = _plant(gn, gd)
    m = len(B)
    T = float(opt.get("duration") or 0) or auto_time(sys, c)
    N = N or 4000
    dt = T / N
    t = np.linspace(0, T, N + 1)
    amp = float(opt.get("setpoint", 1))
    kind = opt.get("reference", "step")
    per = float(opt.get("period") or T / 2)
    if kind == "square":
        r = np.where(np.mod(t, per) < per / 2 - 1e-12, amp, 0.0)
    elif kind == "sine":
        r = amp * np.sin(2 * math.pi * t / per)
    elif kind == "ramp":
        r = amp * t
    else:
        r = np.full(N + 1, amp)
    dv = float(opt.get("disturbance", 0)) if opt.get("disturbance_on") else 0.0
    td = float(opt.get("disturbance_time", 0) or 0)
    where = opt.get("disturbance_at", "input")
    dist = np.where(t >= td - 1e-12, dv, 0.0)
    noise = np.zeros(N + 1)
    ns = float(opt.get("noise", 0)) if opt.get("noise_on") else 0.0
    if ns > 0:  # 可复现的带限高斯测量噪声：固定种子，按采样周期保持
        hold = max(1, int(round(float(opt.get("noise_period") or T / 1000) / dt)))
        g = np.random.default_rng(int(opt.get("seed", 1))).normal(0, ns, N // hold + 2)
        noise = np.repeat(g, hold)[: N + 1]
    sat = bool(opt.get("saturation_on"))
    hi, lo = (float(opt.get("umax", 1e9)), float(opt.get("umin", -1e9))) if sat else (math.inf, -math.inf)
    if sat and hi <= lo:
        raise ControlLabError("执行器上限必须大于下限")
    aw = opt.get("antiwindup", "none") if sat else "none"
    donm = bool(opt.get("d_on_measurement"))
    Ti = kp / ki if ki and kp else 1.0
    Td = kd / kp if kp else 0.0
    Tt = float(opt.get("tt") or 0) or (math.sqrt(Ti * Td) if Td > 0 else Ti) or 1.0
    kb = 1 / abs(Tt) if aw == "back" else 0.0

    # z=[x(m), I, xd]；w=[r, di, do, n, 1]
    q = m + 2
    Cy = np.concatenate([C, [0, 0]])
    y_w = np.array([0, 0, 1.0, 0, 0])
    e_z, e_w = -Cy, np.array([1.0, 0, 0, 0, 0]) - y_w - np.array([0, 0, 0, 1.0, 0])
    ed_z, ed_w = (e_z, e_w) if not donm else (-Cy, -y_w - np.array([0, 0, 0, 1.0, 0]))
    v_z = kp * e_z + kd * nf * ed_z
    v_z[m] += 1
    v_z[m + 1] -= kd * nf
    v_w = kp * e_w + kd * nf * ed_w

    def mode_mats(md, h):
        M, W = np.zeros((q, q)), np.zeros((q, 5))
        M[:m, :m] = A
        W[:m, 1] += B
        if md == 0:
            M[:m] += np.outer(B, v_z)
            W[:m] += np.outer(B, v_w)
        else:
            W[:m, 4] += B * (hi if md in (1, 3) else lo)
        frozen = md in (3, 4)
        if not frozen:
            M[m] += ki * e_z
            W[m] += ki * e_w
            if md and kb:
                M[m] -= kb * v_z
                W[m] -= kb * v_w
                W[m, 4] += kb * (hi if md == 1 else lo)
        M[m + 1] += nf * ed_z
        M[m + 1, m + 1] -= nf
        W[m + 1] += nf * ed_w
        E = np.zeros((q + 5, q + 5))
        E[:q, :q], E[:q, q:] = M * h, W * h
        X = expm(E)
        return X[:q, :q], X[:q, q:]

    mats: dict = {}

    def get(md, fine):
        if (md, fine) not in mats:
            mats[(md, fine)] = mode_mats(md, dt / SUB if fine else dt)
        return mats[(md, fine)]

    def mode(z, w):
        v = v_z @ z + v_w @ w
        if lo < v < hi or not sat:
            return 0
        md = 1 if v >= hi else 2
        if aw == "clamp" and (e_z @ z + e_w @ w) * ki * (1 if md == 1 else -1) > 0:
            return md + 2
        return md

    def run_const(z0, w, n):
        """线性且外部输入恒定的一段：把输入并入状态，用倍增法一次算完，结果与逐步递推相同。"""
        Ph, Ga = get(0, False)
        A1 = np.zeros((q + 1, q + 1))
        A1[:q, :q], A1[:q, q], A1[q, q] = Ph, Ga @ w, 1
        X = np.empty((q + 1, n + 1))
        X[:, 0] = np.append(z0, 1)
        k = 1
        while k <= n:
            j = min(k, n + 1 - k)
            X[:, k:k + j] = A1 @ X[:, :j]
            A1 = A1 @ A1
            k += j
        return X[:q].T

    W = np.stack([r, dist if where == "input" else 0 * dist, dist if where == "output" else 0 * dist, noise,
                  np.ones(N + 1)], axis=1)
    Z = np.empty((N + 1, q))
    z = np.zeros(q)
    Z[0] = z
    cuts = [0, *(np.nonzero((W[1:N] != W[:N - 1]).any(axis=1))[0] + 1), N]
    fast = not sat and len(cuts) <= 60
    with np.errstate(all="ignore"):
        if fast:
            for a, b in zip(cuts, cuts[1:]):
                Z[a:b + 1] = run_const(Z[a], W[a], b - a)
            big = np.nonzero(~(np.abs(Z) < 1e80).all(axis=1))[0]
            if len(big):
                Z[big[0]:] = np.nan
        for k in range(0 if fast else N):
            w = W[k]
            md = mode(z, w)
            Ph, Ga = get(md, False)
            zn = Ph @ z + Ga @ w
            if sat and mode(zn, w) != md:
                for _ in range(SUB):
                    Ph, Ga = get(mode(z, w), True)
                    z = Ph @ z + Ga @ w
                zn = z
            z = zn
            if k % 200 == 0 and not (np.abs(z) < 1e80).all():
                Z[k + 1:] = np.nan
                break
            Z[k + 1] = z
        y = Z @ Cy + W @ y_w
        e = r - y
        v = Z @ v_z + W @ v_w
        u = np.clip(v, lo, hi) if sat else v
    return {"t": t, "r": r, "y": y, "e": e, "v": v, "u": u, "d": dist, "noise": noise, "T": T, "dt": dt,
            "integral": Z[:, m]}


def steady_error(sys: System, c: dict, opt: dict) -> float | None:
    """阶跃给定（及阶跃扰动）下的稳态误差，由终值定理计算；闭环不稳定、非阶跃给定或执行器会饱和时不适用。"""
    from .timeresp import dcgain

    if opt.get("reference", "step") != "step" or opt.get("saturation_on"):
        return None
    ch = closed_char(sys, c)
    if stability(ch)["state"] != "stable":
        return None
    n, d = controller_tf(c["kp"], c["ki"], c["kd"], c["n"])
    e = (dcgain(P.mul(d, sys.gd), ch) or 0.0) * float(opt.get("setpoint", 1))
    if opt.get("disturbance_on"):
        at_in = opt.get("disturbance_at", "input") == "input"
        e -= (dcgain(P.mul(sys.gn if at_in else sys.gd, d), ch) or 0.0) * float(opt.get("disturbance", 0))
    return e


def metrics(res: dict, opt: dict, band: float) -> dict:
    t, r, y, e, u, dt = (res[k] for k in ("t", "r", "y", "e", "u", "dt"))
    ok = np.isfinite(y).all()
    out = {"overshoot": None, "peak": None, "peak_time": None, "rise_time": None, "settling": None, "ess": None,
           "iae": None, "ise": None, "itae": None, "umax": None, "umin": None, "recover": None, "dev": None, "settled": False}
    if not ok:
        return out
    tz = lambda f: float(np.trapezoid(f, t))
    out.update(iae=tz(np.abs(e)), ise=tz(e * e), itae=tz(t * np.abs(e)), umax=float(u.max()), umin=float(u.min()))
    tail = max(3, len(t) // 20)
    out["ess"] = float(np.mean(e[-tail:]))
    if opt.get("reference", "step") != "step" or r[0] == 0:
        return out
    td = float(opt.get("disturbance_time", 0) or 0)
    has_d = bool(opt.get("disturbance_on")) and float(opt.get("disturbance", 0)) != 0 and 0 < td < t[-1]
    end = int(np.searchsorted(t, td - 1e-12)) if has_d else len(t)
    if end < 10:
        end = len(t)
    z = y[:end] / r[0]
    k = int(np.argmax(z))
    out["overshoot"] = max(0.0, float(z[k] - 1) * 100)
    if out["overshoot"] > 1e-3:
        out["peak"], out["peak_time"] = float(y[k]), float(t[k])
    i1, i9 = np.nonzero(z >= 0.1)[0], np.nonzero(z >= 0.9)[0]
    if len(i1) and len(i9):
        ip = lambda i, lv: t[i] if i == 0 else t[i - 1] + dt * (lv - z[i - 1]) / (z[i] - z[i - 1])
        out["rise_time"] = float(ip(i9[0], 0.9) - ip(i1[0], 0.1))
    bad = np.nonzero(np.abs(z - 1) > band)[0]
    if not len(bad):
        out["settling"] = 0.0
    elif bad[-1] < end - 1:
        i = bad[-1]
        lv = 1 + band if z[i] > 1 else 1 - band
        out["settling"] = float(t[i] + dt * (lv - z[i]) / (z[i + 1] - z[i])) if z[i + 1] != z[i] else float(t[i + 1])
    out["settled"] = out["settling"] is not None
    if has_d and end < len(t):
        zz = y[end:] / r[0]
        out["dev"] = float(np.max(np.abs(y[end:] - y[end - 1])))
        b2 = np.nonzero(np.abs(zz - 1) > band)[0]
        out["recover"] = 0.0 if not len(b2) else float(t[end + b2[-1]] - td + dt) if b2[-1] < len(zz) - 1 else None
    return out


def tune_zn(sys: System) -> dict:
    """齐格勒-尼科尔斯临界比例度法：Ku、Tu 由对象的相位交叉点精确求得。"""
    n, d = sys.gn, sys.gd
    mg = margins(n, d)
    pcs = [p for p in mg["phase_cross"]]
    if not pcs:
        raise ControlLabError("该对象的相频特性不穿越 -180°，不存在临界增益，临界比例度法不适用。可改用 ITAE 数值寻优")
    pc = min(pcs, key=lambda p: p["gm"])
    ku, tu = pc["gm"], 2 * math.pi / pc["w"]
    ch = lambda k: stability(P.add(d, P.scale(n, k)))["state"]
    if ch(0.98 * ku) != "stable" or ch(1.02 * ku) == "stable":
        raise ControlLabError("比例控制下该对象在临界增益附近不满足“由稳定进入等幅振荡”的条件，临界比例度法不适用")
    return {"Ku": ku, "Tu": tu, "wu": pc["w"], "P": {"kp": 0.5 * ku, "ki": 0, "kd": 0},
            "PI": {"kp": 0.45 * ku, "ki": 0.54 * ku / tu, "kd": 0},
            "PD": {"kp": 0.8 * ku, "ki": 0, "kd": 0.1 * ku * tu},
            "PID": {"kp": 0.6 * ku, "ki": 1.2 * ku / tu, "kd": 0.075 * ku * tu}}


def reaction_curve(sys: System) -> dict:
    """由对象的开环单位阶跃响应用切线法求 K、T、L（有自衡）或 R、L（含一个积分环节）。"""
    from .timeresp import curve, dcgain

    n, d, _ = P.gcd_cancel(sys.gn, sys.gd)
    if P.is_zero(n) or P.deg(n) >= P.deg(d):
        raise ControlLabError("响应曲线法要求被控对象的分子阶次低于分母阶次")
    v = P.low_zeros(d)
    core = d[: len(d) - v] if v else d
    if v > 1 or (P.deg(core) and stability(core)["state"] != "stable"):
        raise ControlLabError("响应曲线法只适用于开环稳定、或只含一个积分环节的对象")
    K = dcgain(n, core)
    if not K or K <= 0:
        raise ControlLabError("响应曲线法要求对象的稳态增益（或稳态上升速度）为正")
    rs = [abs(r.real) for r in P.roots(core)] or [1.0]
    T = 14 / min(rs) if P.deg(core) else 10.0
    t, _, y = curve(n, d, {"input": "step"}, T, 4001)
    _, _, g = curve(n, d, {"input": "impulse"}, T, 4001)
    t, y, g = (np.asarray(x, float) for x in (t, y, g))
    out = {"integrating": bool(v), "K": float(K)}
    if v:
        # 含积分环节：响应最终按斜率 K 直线上升，渐近线与横轴交点即为等效滞后
        R = float(K)
        lo = lambda p: float(p[-2] / p[-1]) if P.deg(p) else 0.0
        L = lo(core) - lo(n)  # y(t)→R(t-L)，L 由 G(s)·s 在 s=0 处的一阶展开系数求得
        out.update(R=R, L=L, ti=None, yi=None)
        if g.max() > 1.05 * R:
            raise ControlLabError("该对象的阶跃响应上升速度有超调，不是单调过程，响应曲线法不适用")
    else:
        if y.max() > 1.05 * K:
            raise ControlLabError("该对象的开环阶跃响应有超调，不是 S 形曲线，响应曲线法不适用。可改用临界比例度法或 ITAE 寻优")
        i = int(np.argmax(g))
        if 0 < i < len(t) - 1:  # 三点抛物线求拐点的精确位置
            a, b, c = g[i - 1:i + 2]
            s = 0.5 * (a - c) / (a - 2 * b + c) if a - 2 * b + c else 0.0
            ti, R = t[i] + s * (t[1] - t[0]), b - 0.25 * (a - c) * s
            yi = float(y[i] + (g[i] + R) / 2 * (ti - t[i]))
        else:
            ti, R, yi = float(t[i]), float(g[i]), float(y[i])
        L = float(ti - yi / R)
        out.update(R=float(R), L=L, T=float(K / R), ti=float(ti), yi=yi)
    if L < 1e-3 * (out.get("T") or T):
        raise ControlLabError("该对象的阶跃响应没有等效滞后（例如一阶惯性环节），公式给出的增益趋于无穷大，响应曲线法不适用。可改用 ITAE 寻优")
    end = nice_time(min(T, 1.35 * float(t[np.nonzero(y >= 0.98 * K)[0][0]])) if not v else 6 * L)
    t2, _, y2 = curve(n, d, {"input": "step"}, end, 401)
    return out | {"end": end, "t": t2, "y": y2}


RC_KINDS = {"rc": "齐格勒-尼科尔斯响应曲线法", "cc": "Cohen-Coon 法"}


def tune_reaction(sys: System, method: str = "rc") -> dict:
    """由响应曲线参数计算控制器参数，Ti、Td 换算为 Ki=Kp/Ti、Kd=Kp·Td。"""
    q = reaction_curve(sys)
    L, R = q["L"], q["R"]
    if method == "cc":
        if q["integrating"]:
            raise ControlLabError("Cohen-Coon 公式要求对象有自衡能力，含积分环节的对象请用响应曲线法")
        K, r = q["K"], L / q["T"]
        if r > 3:
            raise ControlLabError("等效滞后远大于时间常数，Cohen-Coon 公式不适用")
        f = {"P": ((1 + r / 3) / (K * r), 0, 0), "PI": ((0.9 + r / 12) / (K * r), L * (30 + 3 * r) / (9 + 20 * r), 0),
             "PD": ((5 / 4 + r / 6) / (K * r), 0, L * (6 - 2 * r) / (22 + 3 * r)),
             "PID": ((4 / 3 + r / 4) / (K * r), L * (32 + 6 * r) / (13 + 8 * r), 4 * L / (11 + 2 * r))}
    else:
        f = {"P": (1 / (R * L), 0, 0), "PI": (0.9 / (R * L), L / 0.3, 0), "PID": (1.2 / (R * L), 2 * L, 0.5 * L)}
    out = {"method": method, "curve": q}
    for k, (kp, ti, td) in f.items():
        out[k] = {"kp": kp, "ki": kp / ti if ti else 0, "kd": kp * td, "ti": ti, "td": td}
        # 经验公式不保证稳定，逐个用闭环特征方程核对
        out[k]["stable"] = stability(closed_char(sys, out[k] | {"n": 100}))["state"] == "stable"
    return out


def tune_itae(sys: System, kind: str, c0: dict, opt: dict) -> dict:
    """以 ITAE + 控制量惩罚为目标，用 Nelder–Mead 在对数空间寻优，目标函数由同一仿真内核计算。"""
    from scipy.optimize import minimize

    use = {"P": ["kp"], "PI": ["kp", "ki"], "PD": ["kp", "kd"], "PID": ["kp", "ki", "kd"]}[kind]
    n, d = sys.gn, sys.gd
    rs = [abs(r) for r in P.roots(d) if abs(r) > 0] or [1.0]
    w = float(np.exp(np.mean(np.log(rs))))
    g = abs(complex(P.val(n, 1j * w) / P.val(d, 1j * w))) or 1.0
    k0 = 1 / g
    nf = float(c0.get("n", 100))
    base = {"kp": k0, "ki": k0 * w / 3, "kd": k0 / w / 4}
    o = {**opt, "disturbance_on": False, "noise_on": False, "reference": "step", "setpoint": opt.get("setpoint") or 1}
    T = nice_time(12 / w) if not opt.get("duration") else float(opt["duration"])
    o["duration"] = T
    r0 = abs(float(o["setpoint"])) or 1.0

    def cost(x):
        c = {"kp": 0.0, "ki": 0.0, "kd": 0.0, "n": nf}
        for name, v in zip(use, x):
            c[name] = float(math.exp(np.clip(v, -18, 18)))
        if stability(closed_char(sys, c))["state"] != "stable":
            return 1e6 + float(np.sum(np.abs(x)))
        s = simulate(sys, c, o, 600)
        if not np.isfinite(s["y"]).all():
            return 1e6
        e, u, t = s["e"] / r0, s["u"] * g / r0, s["t"]
        os_ = max(0.0, float(np.max(s["y"] / o["setpoint"])) - 1.05)
        return float(np.trapezoid(t * np.abs(e), t)) * w * w + 0.004 * float(np.trapezoid(u * u, t)) * w + 20 * os_

    best = None
    for f in (1.0, 0.2, 4.0):
        x0 = [math.log(base[k] * f) for k in use]
        r = minimize(cost, x0, method="Nelder-Mead", options={"maxiter": 90, "xatol": 0.02, "fatol": 1e-4})
        if best is None or r.fun < best.fun:
            best = r
    if best.fun >= 1e6:
        raise ControlLabError(f"在搜索范围内没有找到使闭环稳定的 {kind} 参数，请换用其他控制器类型")
    out = {"kp": 0.0, "ki": 0.0, "kd": 0.0}
    for name, v in zip(use, best.x):
        out[name] = float(f"{math.exp(v):.3g}")
    return {kind: out, "cost": float(best.fun)}

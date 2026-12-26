"""劳斯判据：符号化劳斯表，含首列为零（ε 法）、整行为零（辅助方程）与参数稳定范围。"""
from __future__ import annotations

import math
from functools import lru_cache

import sympy as sp
from mpmath.libmp import NoConvergence

from . import fmt as F
from . import poly as P
from .errors import ControlLabError
from .parser import parse_poly
from .poly import S
from .system import _tex_syms, stability

EPS = sp.Symbol("varepsilon", positive=True)


def tex(e) -> str:
    e = sp.sympify(e)
    e = sp.factor(e) if e.free_symbols else e
    if e.is_Rational and not e.is_Integer and int(e.q) > 1000:
        return F.num(e, 5)
    names = {x: (r"\varepsilon" if x == EPS else F.sym_tex(str(x))) for x in e.free_symbols}
    n, d = sp.fraction(sp.together(e))
    if len(e.free_symbols) == 1 and sp.Poly(n, *e.free_symbols).is_irreducible or (n.is_Add and len(e.free_symbols) == 1):
        # 形如 -(K-60)/6 的式子改写成 (60-K)/6
        x = next(iter(e.free_symbols))
        cs = sp.Poly(sp.expand(n), x).all_coeffs() if x in n.free_symbols else [n]
        k = len(cs) - 1
        ts = [(c, k - i) for i, c in enumerate(cs) if c != 0]
        if ts[0][0] < 0:
            ts.reverse()
        top = F._join([sp.latex(c * x**q, symbol_names=names) for c, q in ts])
        return top if d == 1 else rf"\frac{{{top}}}{{{sp.latex(d, symbol_names=names)}}}"
    return sp.latex(e, symbol_names=names)


def eps_lead(e):
    """ε→0⁺ 时的主导系数（去掉 ε 的正幂次因子，不改变符号）。"""
    out = []
    for q in sp.fraction(sp.cancel(e)):
        out.append([c for c in reversed(sp.Poly(q, EPS).all_coeffs()) if c != 0][0])
    return sp.cancel(out[0] / out[1])


def eps_sign(e) -> int | None:
    """元素在 ε→0⁺ 时的符号；含其他参数时返回 None。"""
    e = sp.cancel(e)
    if e.free_symbols - {EPS}:
        return None
    if e == 0:
        return 0
    n, d = sp.fraction(e)
    s = 1
    for q in (n, d):
        p = sp.Poly(q, EPS) if q.has(EPS) else None
        c = q if p is None else [x for x in reversed(p.all_coeffs()) if x != 0][0]
        s *= 1 if c > 0 else -1
    return s


def build_table(cs: tuple) -> dict:
    n = len(cs) - 1
    if n < 1:
        raise ControlLabError("特征方程至少应为一阶")
    w = n // 2 + 1
    pad = lambda r: list(r) + [sp.Integer(0)] * (w - len(r))
    rows = [pad(cs[0::2]), pad(cs[1::2])]
    info = [{"kind": "coef"}, {"kind": "coef"}]
    events = []

    def fix(i):
        """处理第 i 行的特殊情况（i 从 0 起，对应 s^{n-i}）。"""
        r = rows[i]
        used = (n - i) // 2 + 1
        if all(x == 0 for x in r[:used]):
            up, k = rows[i - 1], n - i + 1
            aux = [(up[j], k - 2 * j) for j in range(k // 2 + 1)]
            new = pad([c * e for c, e in aux if e > 0])
            ap = sp.Poly(sum(c * S**e for c, e in aux), S)
            events.append({"type": "zero_row", "row": i, "power": n - i, "aux": aux, "poly": ap, "new": new})
            rows[i] = new
            info[i] = {**info[i], "kind": "aux", "orig": r}
        elif r[0] == 0:
            events.append({"type": "zero_first", "row": i, "power": n - i})
            rows[i] = [EPS] + r[1:]
            info[i] = {**info[i], "eps": True, "orig": r}

    fix(1)
    for i in range(2, n + 1):
        a, b = rows[i - 2], rows[i - 1]
        new, cells = [], []
        used = (n - i) // 2 + 1
        for j in range(w):
            a2 = a[j + 1] if j + 1 < w else sp.Integer(0)
            b2 = b[j + 1] if j + 1 < w else sp.Integer(0)
            v = sp.cancel((b[0] * a2 - a[0] * b2) / b[0])
            new.append(v)
            if j < used:
                cells.append({"pivot": b[0], "a1": a[0], "a2": a2, "b2": b2, "value": v,
                              "latex": rf"\frac{{{_mul(b[0], a2)}-{_mul(a[0], b2)}}}{{{tex(b[0])}}}={tex(v)}"})
        rows.append(new)
        info.append({"kind": "calc", "cells": cells})
        fix(i)
    return {"n": n, "rows": rows, "info": info, "events": events, "width": w}


def _mul(a, b) -> str:
    q = lambda e: rf"\left({tex(e)}\right)" if sp.sympify(e).is_Add or tex(e).startswith("-") else tex(e)
    return rf"{q(a)}\times {q(b)}"


def first_col(t) -> list:
    return [r[0] for r in t["rows"]]


def sign_changes(col) -> tuple[int, list[int], list[int | None]]:
    sg = [eps_sign(x) for x in col]
    if any(s is None for s in sg):
        return -1, [], sg
    ch = [i for i in range(1, len(sg)) if sg[i] * sg[i - 1] < 0]
    return len(ch), ch, sg


def to_exact(cs, subs: dict | None = None) -> P.Poly:
    subs = {sp.Symbol(k): sp.Rational(repr(float(v))) if not isinstance(v, sp.Basic) else v for k, v in (subs or {}).items()}
    return P.poly([sp.sympify(c).subs(subs) for c in cs])


def _real_roots(pq: sp.Poly) -> list:
    try:
        return [sp.Float(r, 15) for r in pq.nroots(n=20, maxsteps=100) if abs(sp.im(r)) < 1e-12]
    except NoConvergence:  # 系数相差悬殊时迭代不收敛，改用精确的实根隔离
        return [sp.Float((a + b) / 2, 15) for (a, b), _ in pq.intervals(eps=sp.Rational(1, 10**20))]


@lru_cache(maxsize=64)
def param_ranges(cs: tuple, name: str) -> dict:
    """求唯一参数的稳定范围（全实数域）。边界来自首列各元素分子、分母的实根。"""
    x = sp.Symbol(name)
    t = build_table(cs)
    col = first_col(t)
    conds, bnds = [], []
    for i, c in enumerate(col):
        c = sp.factor(sp.cancel(c))
        if c.has(EPS):
            c = eps_lead(c)
        if c.has(x):
            conds.append({"power": t["n"] - i, "expr": c, "latex": tex(c) + ">0"})
            for q in sp.fraction(sp.together(c)):
                if q.has(x):
                    pq = sp.Poly(q, x)
                    rs = pq.real_roots() if pq.degree() <= 2 else _real_roots(pq)
                    bnds += [sp.nsimplify(r) if r.is_Rational else (sp.re(r) if r.is_Float else r) for r in rs]
    for c in cs:  # 首项系数等也可能改变阶次
        if sp.sympify(c).has(x):
            pq = sp.Poly(sp.fraction(sp.together(c))[0], x)
            if pq.degree() == 1:
                bnds += pq.real_roots()
    uniq = []
    for b in sorted(bnds, key=lambda e: float(e)):
        if not uniq or abs(float(b) - float(uniq[-1])) > 1e-10 * max(1, abs(float(b))):
            uniq.append(b)
    fs = [float(b) for b in uniq]
    edges = [-math.inf] + fs + [math.inf]
    ex = [-sp.oo] + uniq + [sp.oo]
    out = []
    for i in range(len(edges) - 1):
        lo, hi = edges[i], edges[i + 1]
        mid = ((lo + hi) / 2 if math.isfinite(lo) and math.isfinite(hi) else hi - 1 - abs(hi) if math.isfinite(hi)
               else lo + 1 + abs(lo) if math.isfinite(lo) else 0.0)
        p = to_exact(cs, {name: mid})
        ok = P.deg(p) == len(cs) - 1 and stability(p)["state"] == "stable"
        if ok:
            if out and out[-1]["hi"] == lo and stability(to_exact(cs, {name: lo}))["state"] == "stable":
                out[-1]["hi"], out[-1]["hi_ex"] = hi, ex[i + 1]
            else:
                out.append({"lo": lo, "hi": hi, "lo_ex": ex[i], "hi_ex": ex[i + 1]})
    for r in out:
        a, b, nm = r["lo_ex"], r["hi_ex"], F.sym_tex(name)
        r["latex"] = (nm + r"\in(-\infty,+\infty)" if a == -sp.oo and b == sp.oo else rf"{nm}>{tex(a)}" if b == sp.oo
                      else rf"{nm}<{tex(b)}" if a == -sp.oo else rf"{tex(a)}<{nm}<{tex(b)}")
        for key, v in (("lo", a), ("hi", b)):
            if v not in (sp.oo, -sp.oo):
                q = to_exact(cs, {name: v if v.is_Rational else sp.Float(sp.N(v, 30), 30)})
                rs = [z for z in P.scaled_roots(P.fl(q)) if abs(z.real) < 1e-6 * max(1, abs(z)) and z.imag > 1e-6]
                r[key + "_w"] = float(rs[0].imag) if rs else None
    return {"conditions": conds, "ranges": out}


def analyze(text: str, params: dict | None = None, free: list[str] | None = None) -> dict:
    cs = parse_poly(text)
    names = sorted({str(x) for c in cs for x in sp.sympify(c).free_symbols})
    free = names if free is None else [f for f in free if f in names]
    params = params or {}
    sub = {sp.Symbol(n): sp.Rational(repr(float(params.get(n, 1)))) for n in names if n not in free}
    work = tuple(sp.cancel(sp.sympify(c).subs(sub)) for c in cs)
    while len(work) > 1 and work[0] == 0:
        work = work[1:]
    if work[0].is_number and work[0] < 0:
        work = tuple(-c for c in work)
    if len(work) - 1 > 12:
        raise ControlLabError("劳斯表最多支持 12 阶")
    t = build_table(work)
    col = first_col(t)
    n_ch, where, sg = sign_changes(col)
    res = {"coeffs": work, "names": names, "free": free, "table": t, "changes": n_ch, "where": where, "signs": sg,
           "special": bool(t["events"]), "range": None, "roots": None, "stability": None, "aux_roots": []}
    for ev in t["events"]:
        if ev["type"] == "zero_row" and not ev["poly"].free_symbols - {S}:
            res["aux_roots"] += list(P.roots_mult(P.poly(ev["poly"].all_coeffs())))
    num = to_exact(work, {n: params.get(n, 1) for n in free})
    res["num"] = num
    if P.deg(num) >= 1:
        res["roots"] = P.roots_mult(num)
        res["stability"] = stability(num)
    if len(free) == 1:
        res["range"] = param_ranges(work, free[0])
    elif free:
        res["conditions"] = [{"power": t["n"] - i, "latex": tex(c) + ">0"} for i, c in enumerate(col) if sp.sympify(c).free_symbols - {EPS}]
    return res


def region2d(text: str, params: dict, px: str, py: str, rx, ry, N: int = 81) -> dict:
    """两个参数的稳定域（逐点求特征根的最大实部）。"""
    import numpy as np

    from .rlocus import _eig_roots

    cs = parse_poly(text)
    names = {str(x) for c in cs for x in sp.sympify(c).free_symbols}
    sub = {sp.Symbol(n): sp.Rational(repr(float(params.get(n, 1)))) for n in names if n not in (px, py)}
    X, Y = np.meshgrid(np.linspace(*rx, N), np.linspace(*ry, N))
    a, b = sp.symbols([px, py])
    C = np.empty((N * N, len(cs)))
    for i, c in enumerate(cs):
        q = sp.sympify(c).subs(sub)
        num, den = (sp.Poly(z, a, b) for z in sp.fraction(sp.together(q)))
        ev = lambda p: sum(float(k) * X**i_ * Y**j_ for (i_, j_), k in p.terms())
        with np.errstate(all="ignore"):
            C[:, i] = (ev(num) / ev(den) + np.zeros_like(X)).ravel()
    bad = (np.abs(C[:, 0]) < 1e-12) | ~np.isfinite(C).all(axis=1)
    C[bad] = 0
    C[bad, 0] = 1
    m = _eig_roots(C).real.max(axis=1)
    m[bad] = np.nan
    return {"x": np.linspace(*rx, N), "y": np.linspace(*ry, N), "max_re": m.reshape(N, N)}

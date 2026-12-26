"""多项式工具。系数统一采用降幂排列。

精确运算使用 ``fractions.Fraction``，这样重根的重数可由无平方因子分解严格得到，
不会因为 ``numpy.roots`` 对重根的病态而误判。
"""
from __future__ import annotations

from fractions import Fraction
from functools import lru_cache
from typing import Iterable, Sequence

import numpy as np
import sympy as sp

S = sp.Symbol("s")
Poly = tuple  # tuple[Fraction, ...] 降幂


def frac(x) -> Fraction:
    if isinstance(x, Fraction):
        return x
    if isinstance(x, (int, np.integer)):
        return Fraction(int(x))
    if isinstance(x, sp.Rational):
        return Fraction(int(x.p), int(x.q))
    if isinstance(x, sp.Expr):
        r = sp.Rational(str(sp.N(x, 20)))
        return Fraction(int(r.p), int(r.q))
    return Fraction(repr(float(x)))


def trim(p: Iterable) -> Poly:
    p = list(p)
    i = 0
    while i < len(p) - 1 and p[i] == 0:
        i += 1
    return tuple(p[i:]) if p else (Fraction(0),)


def poly(p: Iterable) -> Poly:
    return trim(frac(c) for c in p)


def deg(p: Sequence) -> int:
    return len(p) - 1


def is_zero(p: Sequence) -> bool:
    return all(c == 0 for c in p)


def mul(a: Sequence, b: Sequence) -> Poly:
    out = [Fraction(0)] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        if x == 0:
            continue
        for j, y in enumerate(b):
            out[i + j] += x * y
    return trim(out)


def add(a: Sequence, b: Sequence) -> Poly:
    n = max(len(a), len(b))
    a = [Fraction(0)] * (n - len(a)) + list(a)
    b = [Fraction(0)] * (n - len(b)) + list(b)
    return trim(x + y for x, y in zip(a, b))


def scale(a: Sequence, k) -> Poly:
    k = frac(k)
    return trim(c * k for c in a)


def sub(a: Sequence, b: Sequence) -> Poly:
    return add(a, scale(b, -1))


def deriv(p: Sequence) -> Poly:
    n = deg(p)
    if n == 0:
        return (Fraction(0),)
    return trim(c * (n - i) for i, c in enumerate(p[:-1]))


def fl(p: Sequence) -> np.ndarray:
    return np.array([float(c) for c in p], dtype=float)


def val(p: Sequence, x):
    return np.polyval(fl(p), x)


def low_zeros(p: Sequence) -> int:
    """多项式在 s=0 处零点的重数。"""
    k = 0
    for c in reversed(p):
        if c != 0:
            break
        k += 1
    return min(k, deg(p))


def scaled_roots(c: np.ndarray) -> np.ndarray:
    """带变量缩放的求根，改善系数量级悬殊时的数值条件。"""
    c = np.trim_zeros(np.asarray(c, dtype=float), "f")
    n = len(c) - 1
    if n < 1:
        return np.array([], dtype=complex)
    nz = 0
    while nz < n and c[n - nz] == 0:
        nz += 1
    core = c[: n - nz + 1]
    m = len(core) - 1
    if m == 0:
        return np.zeros(nz, dtype=complex)
    w = abs(core[-1] / core[0]) ** (1.0 / m)
    if not np.isfinite(w) or w == 0:
        w = 1.0
    r = np.roots(core / core[0] * w ** -np.arange(m + 1.0)) * w
    return np.concatenate([r.astype(complex), np.zeros(nz, dtype=complex)])


def _polish(c: np.ndarray, r: complex) -> complex:
    d = np.polyder(c)
    for _ in range(3):
        dv = np.polyval(d, r)
        if dv == 0:
            break
        step = np.polyval(c, r) / dv
        if not np.isfinite(step) or abs(step) > 1e-3 * (abs(r) + 1e-12):
            break
        r = r - step
    return r


def _snap(p: sp.Poly, r: complex) -> complex:
    """若附近存在简单有理根且严格满足方程，则取其精确值。"""
    if not np.isfinite(r.real):
        return r
    q = Fraction(r.real).limit_denominator(1000)
    if abs(float(q) - r.real) < 1e-7 * max(1.0, abs(r.real)) and p.eval(sp.Rational(q.numerator, q.denominator)) == 0:
        return complex(float(q))
    return r


@lru_cache(maxsize=2048)
def roots_mult(p: Poly) -> tuple[tuple[complex, int], ...]:
    """返回 ((根, 重数), ...)，重数由精确的无平方因子分解给出。"""
    if deg(p) < 1:
        return ()
    sy = sp.Poly([sp.Rational(c.numerator, c.denominator) for c in p], S, domain="QQ")
    out: list[tuple[complex, int]] = []
    for f, m in sy.sqf_list()[1]:
        c = np.array([float(x) for x in f.monic().all_coeffs()])
        if len(c) == 2:
            rs = [complex(-c[1])]
        elif len(c) == 3:
            b, q = c[1], c[2]
            disc = b * b - 4 * q
            if disc >= 0:
                t = -(b + np.copysign(np.sqrt(disc), b)) / 2 if b != 0 else np.sqrt(disc) / 2
                rs = [complex(t), complex(q / t if t != 0 else -b)]
            else:
                rs = [complex(-b / 2, np.sqrt(-disc) / 2), complex(-b / 2, -np.sqrt(-disc) / 2)]
        else:
            rs = [_polish(c, r) for r in scaled_roots(c)]
            mag = max(1e-300, max(abs(r) for r in rs))
            clean = []
            for r in rs:
                if abs(r.imag) < 1e-10 * max(abs(r), 1e-6 * mag):
                    r = complex(r.real, 0)
                if abs(r.real) < 1e-11 * mag:
                    r = complex(0, r.imag)
                clean.append(_snap(sy, r) if r.imag == 0 else r)
            rs = clean
        out += [(complex(r.real + 0.0, r.imag + 0.0), m) for r in rs]
    out.sort(key=lambda t: (-round(t[0].real, 9), abs(t[0].imag), -t[0].imag))
    return tuple(out)


def roots(p: Poly) -> list[complex]:
    return [r for r, m in roots_mult(p) for _ in range(m)]


def from_roots(rs: Sequence[complex]) -> np.ndarray:
    return np.real(np.poly(rs)) if len(rs) else np.array([1.0])


def gcd_cancel(n: Poly, d: Poly) -> tuple[Poly, Poly, Poly]:
    """精确约去公因子，返回 (n', d', 首一公因子)。"""
    if is_zero(n):
        return (Fraction(0),), (Fraction(1),), (Fraction(1),)
    to = lambda p: sp.Poly([sp.Rational(c.numerator, c.denominator) for c in p], S, domain="QQ")
    a, b = to(n), to(d)
    g = a.gcd(b).monic()
    back = lambda q: poly(q.all_coeffs())
    if g.degree() < 1:
        return n, d, (Fraction(1),)
    return back(a.quo(g)), back(b.quo(g)), back(g)

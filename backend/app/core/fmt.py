"""数字、多项式与传递函数的 LaTeX 排版。"""
from __future__ import annotations

import math
from fractions import Fraction
from typing import Sequence

import sympy as sp

from . import poly as P


def num(x, sig: int = 4) -> str:
    """数值 -> LaTeX。整数直接输出，其余保留 sig 位有效数字。"""
    if isinstance(x, sp.Basic):
        x = float(x)
    x = float(x)
    if math.isnan(x):
        return r"\text{—}"
    if math.isinf(x):
        return r"\infty" if x > 0 else r"-\infty"
    if x == 0 or abs(x) < 1e-14:
        return "0"
    r = round(x)
    if abs(x - r) < 1e-9 * max(1, abs(x)) and abs(r) < 1e7:
        return str(int(r))
    e = math.floor(math.log10(abs(x)))
    if e >= 6 or e <= -4:
        m = round(x / 10**e, sig - 1)
        if abs(m) >= 10:
            m, e = m / 10, e + 1
        ms = f"{m:.{sig - 1}f}".rstrip("0").rstrip(".")
        if ms in ("1", "-1"):
            return ("-" if ms == "-1" else "") + rf"10^{{{e}}}"
        return rf"{ms}\times 10^{{{e}}}"
    s = f"{x:.{max(0, sig - 1 - e)}f}"
    return s.rstrip("0").rstrip(".") if "." in s else s


def txt(x, sig: int = 4) -> str:
    """纯文本数值。"""
    s = num(x, sig)
    return s.replace(r"\times 10^{", "e").replace("}", "").replace(r"\infty", "∞").replace(r"\text{—", "—").replace("10^{", "1e")


def par(x, sig: int = 4) -> str:
    """代入公式时，负数加括号。"""
    s = num(x, sig)
    return f"({s})" if s.startswith("-") else s


def cplx(z: complex, sig: int = 4) -> str:
    z = complex(z)
    m = abs(z)
    re, im = z.real, z.imag
    if abs(im) < 1e-9 * max(m, 1e-9):
        return num(re, sig)
    ims = num(abs(im), sig)
    ims = "j" if ims == "1" else "j" + ims
    if abs(re) < 1e-9 * m:
        return ("-" if im < 0 else "") + ims
    return f"{num(re, sig)}{'-' if im < 0 else '+'}{ims}"


def root_list(rs: Sequence[tuple[complex, int]], name: str = "p", sig: int = 4) -> str:
    """把根列表排成 p_1=…, p_{2,3}=a±jb。"""
    out, i, used = [], 1, set()
    rs = list(rs)
    for k, (r, m) in enumerate(rs):
        if k in used:
            continue
        if abs(r.imag) > 1e-12:
            for j in range(k + 1, len(rs)):
                if j not in used and abs(rs[j][0] - r.conjugate()) < 1e-9 * abs(r):
                    used.add(j)
                    break
            im = num(abs(r.imag), sig)
            im = "" if im == "1" else im
            re = "" if abs(r.real) < 1e-9 * abs(r) else num(r.real, sig)
            body = rf"{re}\pm j{im}"
            c = 2 * m
        else:
            body, c = num(r.real, sig), m
        idx = ",".join(str(q) for q in range(i, i + c))
        out.append(rf"{name}_{{{idx}}}={body}")
        i += c
    return r",\quad ".join(out) if out else r"\text{无}"


def _join(terms: list[str]) -> str:
    s = ""
    for t in terms:
        s += t if not s or t.startswith("-") else "+" + t
    return s or "0"


def poly_num(c: Sequence, var: str = "s", sig: int = 4) -> str:
    """数值系数多项式。"""
    n = len(c) - 1
    terms = []
    for i, a in enumerate(c):
        a = float(a)
        if a == 0:
            continue
        k = n - i
        v = "" if k == 0 else var if k == 1 else f"{var}^{{{k}}}"
        ns = num(a, sig)
        if v and ns in ("1", "-1"):
            ns = ns[:-1]
        terms.append(ns + v)
    if len(terms) == 2 and terms[0].startswith("-") and not terms[1].startswith("-"):
        return terms[1] + terms[0]  # 写成 1-Ts，而不是 -Ts+1
    return _join(terms)


def expr(e, sig: int = 4) -> str:
    """sympy 表达式 -> LaTeX，有理数用分数或有限小数。"""
    e = sp.sympify(e)
    e = e.replace(lambda q: isinstance(q, sp.Rational) and not q.is_Integer and _finite_decimal(q),
                  lambda q: sp.Float(str(float(q)), 12))
    return sp.latex(e, imaginary_unit="j", mul_symbol=None, fold_short_frac=False).replace("I", "I")


def _finite_decimal(q) -> bool:
    d = int(q.q)
    for f in (2, 5):
        while d % f == 0:
            d //= f
    return d == 1 and len(str(float(q))) < 9


def poly_sym(c: Sequence, var: str = "s") -> str:
    """符号系数多项式。"""
    n = len(c) - 1
    terms = []
    for i, a in enumerate(c):
        a = sp.expand(sp.sympify(a))
        if a == 0:
            continue
        k = n - i
        v = "" if k == 0 else var if k == 1 else f"{var}^{{{k}}}"
        t = expr(a)
        if v:
            if a == 1:
                t = ""
            elif a == -1:
                t = "-"
            elif a.is_Add:
                t = rf"\left({t}\right)"
        terms.append(t + v)
    return _join(terms)


def factored(p: P.Poly, sig: int = 4, var: str = "s") -> tuple[float, str]:
    """实系数因式分解，返回 (首项系数, 首一因式乘积的 LaTeX；为常数时返回空串)。"""
    lead = float(p[0])
    parts = []
    for r, m in P.roots_mult(p):
        if r.imag < -1e-14:
            continue
        pw = f"^{{{m}}}" if m > 1 else ""
        if abs(r.imag) <= 1e-14:
            if r.real == 0:
                parts.insert(0, f"{var}{pw}")
            else:
                parts.append(rf"({poly_num([1, -r.real], var, sig)}){pw}")
        else:
            parts.append(rf"({poly_num([1, -2 * r.real, abs(r) ** 2], var, sig)}){pw}")
    return lead, "".join(parts)


def strip_paren(s: str) -> str:
    """单个括号因子独占分母时去掉外层括号。"""
    if s.startswith("(") and s.endswith(")") and s.count("(") == 1:
        return s[1:-1]
    return s


def zpk_latex(n: P.Poly, d: P.Poly, sig: int = 4) -> str:
    """零极点（首一）形式。"""
    if P.is_zero(n):
        return "0"
    kn, ns = factored(n, sig)
    kd, ds = factored(d, sig)
    k = num(kn / kd, sig)
    if ns:
        top = strip_paren(ns) if k == "1" else ("-" + ns if k == "-1" else k + ns)
    else:
        top = k
    return rf"\frac{{{top}}}{{{strip_paren(ds)}}}" if ds else top


def tf_latex(n: Sequence, d: Sequence, sig: int = 5) -> str:
    """展开多项式形式。"""
    if all(c == 0 for c in n):
        return "0"
    if len(d) == 1:
        return poly_num([float(c) / float(d[0]) for c in n], sig=sig)
    return rf"\frac{{{poly_num(n, sig=sig)}}}{{{poly_num(d, sig=sig)}}}"


def time_const_factors(p: P.Poly, sig: int = 4) -> tuple[float, int, list[str]]:
    """时间常数形式：返回 (低频系数, s 的重数, 尾一因子列表)。"""
    v = P.low_zeros(p)
    core = p[: len(p) - v] if v else p
    k = float(core[-1])
    out = []
    for r, m in P.roots_mult(P.trim(core)):
        if r.imag < -1e-14:
            continue
        pw = f"^{{{m}}}" if m > 1 else ""
        if abs(r.imag) <= 1e-14:
            out.append(rf"({poly_num([-1 / r.real, 1], sig=sig)}){pw}")
        else:
            w2 = abs(r) ** 2
            out.append(rf"({poly_num([1 / w2, -2 * r.real / w2, 1], sig=sig)}){pw}")
    return k, v, out


def bode_form(n: P.Poly, d: P.Poly, sig: int = 4) -> str:
    if P.is_zero(n):
        return "0"
    kn, vn, fn = time_const_factors(n, sig)
    kd, vd, fd = time_const_factors(d, sig)
    k = num(kn / kd, sig)
    v = vd - vn
    s = lambda q: "s" if q == 1 else f"s^{{{q}}}"
    top = (s(-v) if v < 0 else "") + "".join(fn)
    bot = (s(v) if v > 0 else "") + "".join(fd)
    top = (strip_paren(top) if k == "1" else "-" + top if k == "-1" else k + top) if top else k
    return rf"\frac{{{top}}}{{{strip_paren(bot)}}}" if bot else top


GREEK = {
    "zeta": r"\zeta", "xi": r"\xi", "wn": r"\omega_n", "tau": r"\tau", "alpha": r"\alpha", "beta": r"\beta",
    "omega": r"\omega", "lambda": r"\lambda", "mu": r"\mu",
}


def sym_tex(name: str) -> str:
    if name in GREEK:
        return GREEK[name]
    if len(name) > 1:
        return rf"{name[0]}_{{{name[1:].lstrip('_')}}}"
    return name


def frac_tex(q: Fraction) -> str:
    return str(q.numerator) if q.denominator == 1 else rf"\frac{{{q.numerator}}}{{{q.denominator}}}"

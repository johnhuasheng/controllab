"""控制系统描述：把用户输入（表达式 / 系数 / 零极点）统一为 G(s)、H(s) 的精确多项式。"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from fractions import Fraction
from functools import lru_cache

import sympy as sp

from . import fmt as F
from . import poly as P
from .errors import ControlLabError
from .parser import RF, _pl, normalize, parse_poly, parse_rational, symbols_of
from .poly import S

_CNUM = r"(?:\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+)"
_CPLX = re.compile(rf"^([+-]?{_CNUM})?(?:([+-]?)(?:({_CNUM})?\*?[ijIJ]|[ijIJ]\*?({_CNUM})?))?$")


def parse_complex(tok: str) -> tuple[Fraction, Fraction]:
    t = normalize(tok).replace(" ", "")
    m = _CPLX.match(t)
    if not t or not m:
        raise ControlLabError(f"无法识别的复数 “{tok.strip()}”，示例：-2、-1+3j")
    has_j = t[-1] in "ijIJ" or any(c in t for c in "ijIJ")
    re_, sign, a, b = m.groups()
    if has_j and re_ and not sign:
        # “3j” 会被先匹配为实部 3 + j，这里纠正
        return Fraction(0), Fraction(re_)
    im = Fraction(0)
    if has_j:
        im = Fraction(a or b or "1") * (-1 if sign == "-" else 1)
    return Fraction(re_ or 0), im


def _roots_poly(text: str, what: str) -> sp.Poly:
    text = (text or "").strip().strip("[]")
    if not text:
        return _pl(1)
    toks = [x for x in re.split(r"[,，;；]", text) if x.strip()]
    real, cx = [], []
    for tk in toks:
        pair = re.match(r"^(.*?)(±|\+-|\+/-)(.*)$", tk.strip())
        if pair:
            a = parse_complex(pair.group(1) or "0")[0]
            b = abs(parse_complex(pair.group(3))[1])
            cx += [(a, b), (a, -b)]
            continue
        a, b = parse_complex(tk)
        (cx if b != 0 else real).append((a, b))
    e = _pl(1)
    for a, _ in real:
        e = e * sp.Poly(S - sp.Rational(a.numerator, a.denominator), S)
    while cx:
        a, b = cx.pop()
        if (a, -b) not in cx:
            raise ControlLabError(f"{what}中的复数必须成共轭对出现")
        cx.remove((a, -b))
        q = a * a + b * b
        e = e * sp.Poly(S**2 - 2 * sp.Rational(a.numerator, a.denominator) * S + sp.Rational(q.numerator, q.denominator), S)
    return e


@lru_cache(maxsize=512)
def build_rf(mode: str, expr: str, num: str, den: str, zeros: str, poles: str, gain: str) -> RF:
    if mode == "coeff":
        n, d = parse_poly(num), parse_poly(den)
        pn, pd = sp.Poly(list(n), S), sp.Poly(list(d), S)
        if pd.is_zero:
            raise ControlLabError("分母为零")
        a, b = sp.fraction(sp.together(pn.as_expr())), sp.fraction(sp.together(pd.as_expr()))
        return RF(sp.Poly(sp.expand(a[0] * b[1]), S), sp.Poly(sp.expand(b[0] * a[1]), S))
    if mode == "zpk":
        k = parse_rational(gain or "1")
        if k.n.degree() > 0 or k.d.degree() > 0:
            raise ControlLabError("增益中不应出现 s")
        return RF(_roots_poly(zeros, "零点") * k.n, _roots_poly(poles, "极点") * k.d)
    return parse_rational(expr)


def _rat(v) -> sp.Rational:
    return sp.Rational(repr(float(v))) if not isinstance(v, (int, Fraction)) else sp.Rational(v)


@lru_cache(maxsize=4096)
def _subs(p: sp.Poly, params: tuple) -> P.Poly:
    e = p.as_expr()
    if e.free_symbols - {S}:
        e = e.subs({sp.Symbol(k): v for k, v in params})
    try:
        q = sp.Poly(e, S)
    except sp.PolynomialError as ex:
        raise ControlLabError("参数取值使表达式失去意义（分母为零）") from ex
    cs = q.all_coeffs()
    if any(c.has(sp.zoo, sp.nan, sp.oo) for c in cs):
        raise ControlLabError("参数取值使表达式失去意义（分母为零）")
    return P.poly(cs)


@dataclass
class System:
    G: RF
    H: RF
    params: dict[str, float] = field(default_factory=dict)
    source: str = ""

    @classmethod
    def from_spec(cls, spec: dict) -> "System":
        mode = spec.get("mode", "expr")
        G = build_rf(mode, spec.get("expr", ""), spec.get("num", ""), spec.get("den", ""), spec.get("zeros", ""),
                     spec.get("poles", ""), spec.get("gain", "1"))
        H = parse_rational(spec.get("h") or "1")
        return cls(G, H, dict(spec.get("params") or {}), spec.get("expr", "") if mode == "expr" else "")

    @classmethod
    def of(cls, expr: str, h: str = "1", **params) -> "System":
        return cls.from_spec({"expr": expr, "h": h, "params": params})

    # ---- 参数 ----
    @property
    def names(self) -> list[str]:
        return symbols_of(self.G, self.H)

    @property
    def ptuple(self) -> tuple:
        return tuple((n, _rat(self.params.get(n, 1))) for n in self.names)

    def with_params(self, **kw) -> "System":
        return System(self.G, self.H, {**self.params, **kw}, self.source)

    # ---- 数值多项式（精确有理数）----
    def _num(self, p: sp.Poly) -> P.Poly:
        return _subs(p, self.ptuple)

    @property
    def gn(self):
        return self._num(self.G.n)

    @property
    def gd(self):
        d = self._num(self.G.d)
        if P.is_zero(d):
            raise ControlLabError("当前参数取值下分母为零")
        return d

    @property
    def hn(self):
        return self._num(self.H.n)

    @property
    def hd(self):
        d = self._num(self.H.d)
        if P.is_zero(d):
            raise ControlLabError("当前参数取值下 H(s) 的分母为零")
        return d

    @property
    def unity(self) -> bool:
        return self.hn == self.hd

    @property
    def loop(self) -> tuple[P.Poly, P.Poly]:
        """开环传递函数 G(s)H(s)。"""
        return P.mul(self.gn, self.hn), P.mul(self.gd, self.hd)

    @property
    def char(self) -> P.Poly:
        """闭环特征多项式（不做零极点对消，保留隐藏模态）。"""
        n, d = self.loop
        c = P.add(d, n)
        if P.is_zero(c):
            raise ControlLabError("闭环特征多项式恒为零，系统无意义")
        return c

    @property
    def closed(self) -> tuple[P.Poly, P.Poly]:
        """闭环传递函数 Φ(s)=G/(1+GH)。"""
        return P.mul(self.gn, self.hd), self.char

    @property
    def error_tf(self) -> tuple[P.Poly, P.Poly]:
        """误差传递函数 Φ_e(s)=1/(1+GH)（按输入端定义）。"""
        return self.loop[1], self.char

    def check_proper(self, what: str = "G(s)"):
        n, d = self.loop
        if P.deg(self.gn) > P.deg(self.gd):
            raise ControlLabError(f"{what} 的分子阶次高于分母阶次，物理上不可实现，无法进行时域仿真")

    # ---- LaTeX ----
    def sym_latex(self, which: str = "G") -> str:
        r = self.G if which == "G" else self.H
        return rf_latex(r)


def _tex_syms(e) -> str:
    syms = {x: F.sym_tex(str(x)) for x in sp.sympify(e).free_symbols}
    return sp.latex(e, symbol_names=syms)


def _coef_tex(a) -> str:
    a = sp.factor_terms(sp.expand(a))
    a = a.replace(lambda q: isinstance(q, sp.Rational) and not q.is_Integer and F._finite_decimal(q),
                  lambda q: sp.Float(str(float(q)), 12))
    return _tex_syms(a)


def sympoly_latex(p: sp.Poly) -> str:
    n = p.degree()
    terms = []
    for i, a in enumerate(p.all_coeffs()):
        if a == 0:
            continue
        k = n - i
        v = "" if k <= 0 else "s" if k == 1 else f"s^{{{k}}}"
        t = _coef_tex(a)
        if v:
            t = "" if a == 1 else "-" if a == -1 else (rf"\left({t}\right)" if sp.factor_terms(sp.expand(a)).is_Add else t)
            if t and t[-1].isalpha():
                t += " "
        terms.append(t + v)
    return F._join(terms)


def _factor_tex(p: sp.Poly) -> tuple[sp.Expr, list[str]]:
    """在有理数域上因式分解（保留参数），返回 (常数系数, 因子列表)。"""
    try:
        c, fs = p.factor_list()
    except sp.PolynomialError:
        return sp.Integer(1), [sympoly_latex(p)]
    out = []
    for f, m in fs:
        if f.degree() == 0:
            c = c * f.as_expr() ** m
            continue
        lc = f.LC()
        if lc.is_number and lc != 1:
            c, f = c * lc**m, f.monic()
        t = sympoly_latex(f)
        pw = f"^{{{m}}}" if m > 1 else ""
        out.append((f"s{pw}", 0) if t == "s" else (rf"\left({t}\right){pw}", 1))
    out.sort(key=lambda x: x[1])
    return sp.sympify(c), [x[0] for x in out]


def rf_latex(r: RF, expand: bool = False) -> str:
    if r.n.is_zero:
        return "0"
    if expand:
        if r.d.degree() < 1:
            return sympoly_latex(sp.Poly(r.n.as_expr() / r.d.as_expr(), S))
        return rf"\frac{{{sympoly_latex(r.n)}}}{{{sympoly_latex(r.d)}}}"
    cn, fn = _factor_tex(r.n)
    cd, fd = _factor_tex(r.d)
    k = sp.cancel(cn / cd)
    kn, kd = sp.fraction(k)
    if kd.is_number and F._finite_decimal(sp.Rational(1, 1) / kd if kd.is_Integer else sp.Rational(1)):
        kn, kd = k, sp.Integer(1)
    neg = ""
    if kn.could_extract_minus_sign():
        neg, kn = "-", -kn

    def side(c, fs):
        s = "".join(fs)
        if not s:
            return _coef_tex(c)
        if c == 1:
            return s[6:-7] if len(fs) == 1 and s.startswith(r"\left(") and s.endswith(r"\right)") else s
        ct = _coef_tex(c)
        return (rf"\left({ct}\right)" if sp.expand(c).is_Add else ct) + s

    top, bot = side(kn, fn), side(kd, fd)
    return neg + (top if bot == "1" else rf"\frac{{{top}}}{{{bot}}}")


def roots_info(p: P.Poly) -> list[dict]:
    return [{"re": r.real, "im": r.imag, "mult": m, "wn": abs(r),
             "zeta": (-r.real / abs(r) if abs(r) > 0 else None)} for r, m in P.roots_mult(p)]


def stability(char: P.Poly) -> dict:
    """由闭环特征根判稳。"""
    rs = P.roots_mult(char)
    mag = max([abs(r) for r, _ in rs], default=1.0) or 1.0
    tol = 1e-9 * mag
    rhp = sum(m for r, m in rs if r.real > tol)
    jw = [(r, m) for r, m in rs if abs(r.real) <= tol]
    if rhp:
        st, tx = "unstable", f"不稳定（右半平面有 {rhp} 个闭环极点）"
    elif any(m > 1 for _, m in jw):
        st, tx = "unstable", "不稳定（虚轴上存在重极点）"
    elif jw:
        st, tx = "marginal", "临界稳定（虚轴上存在单极点，其余在左半平面）"
    else:
        st, tx = "stable", "稳定（全部闭环极点位于左半平面）"
    return {"state": st, "text": tx, "rhp": rhp, "jw": sum(m for _, m in jw)}


def precedence_hint(text: str) -> str | None:
    """K/s(s+30) 这类写法按运算优先级是 (K/s)(s+30)，提醒用户确认。"""
    t = normalize(text)
    if re.search(r"/\s*(?:[A-Za-z]\w*|\d+\.?\d*|\([^()]*\))(?:\^\d+)?\s*(?=[A-Za-z(])", t):
        return "除号后存在省略乘号的写法，按从左到右计算，例如 K/s(s+30) 会理解为 (K/s)·(s+30)。若本意是整体作分母，请写成 K/[s(s+30)]。"
    return None

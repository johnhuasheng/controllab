"""有理传递函数的安全解析器。

手写词法分析 + 递归下降语法分析，只接受白名单内的记号，全程不调用 eval / sympify(str)。
解析过程直接在“分子多项式 / 分母多项式”上运算，因此：
  * 用户写出的零极点对消（如 (s-1)/(s-1)）会被保留下来，用于正确判断内部稳定性；
  * 小数按十进制精确转为有理数，避免 0.1 之类的二进制误差。
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import sympy as sp

from .errors import ControlLabError
from .poly import S

MAX_LEN = 600
MAX_DEG = 24

NAMES = [
    "omega_n", "omegan", "lambda", "alpha", "omega", "zeta", "beta", "sqrt", "tau", "exp", "sin", "cos", "tan",
    "log", "ln", "wn", "xi", "mu", "pi", "Kp", "Ki", "Kd", "Kv", "Ka", "Kt", "Kc", "Kh", "Tm", "Td", "Ti", "Tf",
]
ALIASES = {"omega_n": "wn", "omegan": "wn", "ζ": "zeta", "ξ": "xi", "ω": "omega", "τ": "tau", "α": "alpha",
           "β": "beta", "π": "pi", "μ": "mu", "λ": "lambda"}
SUPER = {c: str(i) for i, c in enumerate("⁰¹²³⁴⁵⁶⁷⁸⁹")} | {"⁻": "-"}
SUB = {c: str(i) for i, c in enumerate("₀₁₂₃₄₅₆₇₈₉")}
TRANS = {"（": "(", "）": ")", "【": "(", "】": ")", "[": "(", "]": ")", "{": "(", "}": ")", "×": "*", "·": "*",
         "⋅": "*", "∙": "*", "−": "-", "–": "-", "—": "-", "＋": "+", "÷": "/", "／": "/", "＊": "*", "，": ",",
         "＝": "=", "。": ".", "Ｋ": "K", "ｓ": "s"}
FORBIDDEN = {"exp": "纯滞后（指数）环节 e^(-τs) 不是有理函数。可用 Padé 近似代替，例如 (1-0.5*τ*s)/(1+0.5*τ*s)",
             "sin": None, "cos": None, "tan": None, "log": None, "ln": None}


@dataclass(frozen=True)
class Tok:
    kind: str  # num | name | op | end
    text: str
    pos: int


def normalize(text: str) -> str:
    out = []
    in_sup = False
    for ch in text:
        if ch in SUPER:
            if not in_sup:
                out.append("^")
                in_sup = True
            out.append(SUPER[ch])
            continue
        in_sup = False
        out.append(SUB.get(ch, TRANS.get(ch, ch)))
    return "".join(out)


def strip_lhs(text: str) -> tuple[str, int]:
    """去掉 “G(s)=” 与 “=0”，返回 (表达式, 去掉的前缀长度)。"""
    if "=" not in text:
        return text, 0
    parts = text.split("=")
    if len(parts) == 2 and parts[1].strip() == "0":
        return parts[0], 0
    if len(parts) == 2 and parts[0].replace(" ", "").endswith("(s)") and parts[0].strip()[:1].isalpha():
        return parts[1], len(parts[0]) + 1
    raise ControlLabError("等号用法无法识别，请只输入 G(s)=… 右侧的表达式", text.find("="))


def tokenize(text: str) -> list[Tok]:
    toks: list[Tok] = []
    i, n = 0, len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            i += 1
        elif ch.isdigit() or (ch == "." and i + 1 < n and text[i + 1].isdigit()):
            j = i
            while j < n and (text[j].isdigit() or text[j] == "."):
                j += 1
            # 科学计数法 1e-3 / 1E5（后面必须跟数字，避免误吞变量 e）
            if j < n and text[j] in "eE":
                k = j + 1
                if k < n and text[k] in "+-":
                    k += 1
                if k < n and text[k].isdigit():
                    while k < n and text[k].isdigit():
                        k += 1
                    j = k
            lit = text[i:j]
            if lit.count(".") > 1:
                raise ControlLabError(f"数字 “{lit}” 格式不正确", i)
            toks.append(Tok("num", lit, i))
            i = j
        elif ch.isascii() and ch.isalpha() or ch in ALIASES:
            name = None
            if ch in ALIASES:
                name, j = ALIASES[ch], i + 1
                if name == "omega" and text[j:j + 2] == "_n":
                    name, j = "wn", j + 2
                elif name == "omega" and text[j:j + 1] == "n":
                    name, j = "wn", j + 1
            else:
                for w in NAMES:
                    if text.startswith(w, i):
                        name, j = ALIASES.get(w, w), i + len(w)
                        break
                if name is None:
                    name, j = ch, i + 1
            if name != "s":
                if j < n and text[j] == "_":
                    j += 1
                    k = j
                    while k < n and text[k].isalnum() and text[k].isascii():
                        k += 1
                    if k == j:
                        raise ControlLabError("下划线后缺少下标", j)
                    name, j = f"{name}{text[j:k]}", k
                else:
                    k = j
                    while k < n and text[k].isdigit():
                        k += 1
                    name, j = name + text[j:k], k
            toks.append(Tok("name", name, i))
            i = j
        elif text.startswith("**", i):
            toks.append(Tok("op", "^", i))
            i += 2
        elif ch in "+-*/^(),":
            toks.append(Tok("op", ch, i))
            i += 1
        else:
            raise ControlLabError(f"无法识别的字符 “{ch}”", i)
    toks.append(Tok("end", "", n))
    return toks


def _pl(e) -> sp.Poly:
    return sp.Poly(e, S)


@dataclass(frozen=True)
class RF:
    """有理分式：n/d 均为以 s 为主变量、系数含参数的多项式。"""
    n: sp.Poly
    d: sp.Poly

    def _chk(self) -> "RF":
        if self.n.degree() > MAX_DEG or self.d.degree() > MAX_DEG:
            raise ControlLabError(f"多项式阶次过高（上限 {MAX_DEG} 阶）")
        return self

    def __add__(self, o: "RF") -> "RF":
        if self.d == o.d:
            return RF(self.n + o.n, self.d)
        if self.d.degree() < 1 or o.d.degree() < 1:
            return RF(self.n * o.d + o.n * self.d, self.d * o.d)._chk()
        try:
            g = self.d.gcd(o.d)
            a, b = self.d.quo(g), o.d.quo(g)
            if a * g == self.d and b * g == o.d:
                return RF(self.n * b + o.n * a, a * o.d)._chk()
        except sp.PolynomialError:
            pass
        return RF(self.n * o.d + o.n * self.d, self.d * o.d)._chk()

    def __neg__(self):
        return RF(-self.n, self.d)

    def __mul__(self, o: "RF") -> "RF":
        return RF(self.n * o.n, self.d * o.d)._chk()

    def inv(self, pos: int) -> "RF":
        if self.n.is_zero:
            raise ControlLabError("分母为零", pos)
        return RF(self.d, self.n)

    def pow(self, k: int, pos: int) -> "RF":
        if abs(k) > MAX_DEG:
            raise ControlLabError(f"指数过大（上限 {MAX_DEG}）", pos)
        base = self if k >= 0 else self.inv(pos)
        k = abs(k)
        if max(base.n.degree(), base.d.degree()) * k > MAX_DEG:
            raise ControlLabError(f"多项式阶次过高（上限 {MAX_DEG} 阶）", pos)
        return RF(base.n**k, base.d**k)

    @property
    def const(self):
        """若为纯数字则返回其值。"""
        if self.n.degree() <= 0 and self.d.degree() <= 0:
            v = self.n.as_expr() / self.d.as_expr()
            if not v.free_symbols:
                return v
        return None


class _Parser:
    def __init__(self, text: str, offset: int):
        self.toks = tokenize(text)
        self.i = 0
        self.off = offset
        self.depth = 0

    @property
    def t(self) -> Tok:
        return self.toks[self.i]

    def err(self, msg: str, tok: Tok | None = None):
        return ControlLabError(msg, (tok or self.t).pos + self.off)

    def eat(self, op: str) -> bool:
        if self.t.kind == "op" and self.t.text == op:
            self.i += 1
            return True
        return False

    def parse(self) -> RF:
        if self.t.kind == "end":
            raise self.err("请输入表达式")
        r = self.expr()
        if self.t.kind != "end":
            raise self.err("多余的右括号" if self.t.text == ")" else f"此处不应出现 “{self.t.text}”")
        return r

    def expr(self) -> RF:
        self.depth += 1
        if self.depth > 40:
            raise self.err("括号嵌套过深")
        r = self.term()
        while self.t.kind == "op" and self.t.text in "+-":
            op = self.t.text
            self.i += 1
            q = self.term()
            r = r + (q if op == "+" else -q)
        self.depth -= 1
        return r

    def term(self) -> RF:
        if self.eat("-"):
            return -self.term()
        if self.eat("+"):
            return self.term()
        r = self.power()
        while True:
            if self.eat("*"):
                r = r * self.signed()
            elif self.t.kind == "op" and self.t.text == "/":
                p = self.t
                self.i += 1
                r = r * self.signed().inv(p.pos + self.off)
            elif self.t.kind in ("num", "name") or (self.t.kind == "op" and self.t.text == "("):
                r = r * self.power()  # 省略乘号
            else:
                return r

    def signed(self) -> RF:
        if self.eat("-"):
            return -self.signed()
        self.eat("+")
        return self.power()

    def power(self) -> RF:
        b = self.atom()
        if self.t.kind == "op" and self.t.text == "^":
            p = self.t
            self.i += 1
            neg = self.eat("-")
            e = self.atom().const
            if e is None or not e.is_Integer:
                raise self.err("指数必须是整数", p)
            k = int(e)
            b = b.pow(-k if neg else k, p.pos + self.off)
        return b

    def atom(self) -> RF:
        t = self.t
        one = _pl(1)
        if t.kind == "num":
            self.i += 1
            return RF(_pl(sp.Rational(t.text)), one)
        if t.kind == "op" and t.text == "(":
            self.i += 1
            r = self.expr()
            if not self.eat(")"):
                raise self.err("缺少右括号")
            return r
        if t.kind == "name":
            self.i += 1
            if t.text == "s":
                return RF(sp.Poly(S, S), one)
            if t.text == "pi":
                return RF(_pl(sp.Rational("3.14159265358979323846")), one)
            if t.text == "sqrt":
                if not self.eat("("):
                    raise self.err("sqrt 后需要括号")
                v = self.expr().const
                if not self.eat(")"):
                    raise self.err("缺少右括号")
                if v is None or v < 0:
                    raise self.err("sqrt 内只能是非负数字", t)
                r = sp.sqrt(v)
                return RF(_pl(r if r.is_Rational else sp.Rational(str(sp.N(r, 20)))), one)
            if t.text in FORBIDDEN:
                raise self.err(FORBIDDEN[t.text] or f"传递函数中不支持函数 {t.text}()", t)
            if t.text in ("e", "j", "i"):
                raise self.err(FORBIDDEN["exp"] if t.text == "e" else "传递函数系数必须为实数，不支持虚数单位", t)
            return RF(_pl(sp.Symbol(t.text)), one)
        if t.kind == "end":
            raise self.err("表达式不完整")
        raise self.err(f"此处不应出现 “{t.text}”")


@lru_cache(maxsize=512)
def parse_rational(text: str) -> RF:
    if len(text) > MAX_LEN:
        raise ControlLabError(f"表达式过长（上限 {MAX_LEN} 个字符）")
    body, off = strip_lhs(normalize(text))
    r = _Parser(body, off).parse()
    if r.d.is_zero:
        raise ControlLabError("分母为零")
    return r


@lru_cache(maxsize=512)
def parse_poly(text: str) -> tuple:
    """解析多项式：既接受 “s^3+6s^2+K”，也接受系数列表 “1, 6, 11, 6+K”（或空格分隔的数字）。"""
    raw = normalize(text).strip().strip("()").strip() if "," in text or "，" in text else normalize(text).strip()
    if "," in raw or ("s" not in raw and len(raw.split()) > 1 and not any(c in raw for c in "+*/^(")):
        items = [x for x in (raw.split(",") if "," in raw else raw.split())]
        cs = []
        for x in items:
            if not x.strip():
                raise ControlLabError("系数列表中有空项")
            r = parse_rational(x.strip())
            if r.n.degree() > 0 or r.d.degree() > 0:
                raise ControlLabError("系数列表中不应出现 s")
            cs.append(sp.cancel(r.n.as_expr() / r.d.as_expr()))
        if len(cs) > MAX_DEG + 1:
            raise ControlLabError("系数过多")
        while len(cs) > 1 and cs[0] == 0:
            cs.pop(0)
        return tuple(cs)
    r = parse_rational(raw)
    if r.d.degree() > 0:
        raise ControlLabError("这里需要输入多项式，不能含有 s 的分式")
    d = r.d.as_expr()
    return tuple(sp.cancel(c / d) for c in r.n.all_coeffs())


def symbols_of(*rfs: RF) -> list[str]:
    names = set()
    for r in rfs:
        for p in (r.n, r.d):
            names |= {str(x) for x in p.as_expr().free_symbols if x != S}
    return sorted(names, key=lambda n: (not n.startswith("K"), n))


# ---------------------------------------------------------------- 时间函数（自定义输入信号）

T_FUNCS = {"sin", "cos", "exp", "sqrt", "abs", "u", "step", "tan", "square", "tri", "min", "max"}


def compile_time_function(text: str):
    """把 r(t) 表达式编译为 numpy 可调用对象。只允许白名单函数，不使用 eval。"""
    import re

    import numpy as np

    if len(text) > MAX_LEN:
        raise ControlLabError("表达式过长")
    src = normalize(text)
    if "=" in src:
        src = src.split("=", 1)[1]
    toks: list[tuple[str, str, int]] = []
    i = 0
    rx = re.compile(r"\s*(?:(\d+\.?\d*(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?)|([A-Za-zπω]+)|(\*\*|[-+*/^(),]))")
    while i < len(src):
        if src[i:].isspace():
            break
        m = rx.match(src, i)
        if not m:
            raise ControlLabError(f"无法识别的字符 “{src[i:].strip()[0]}”", i)
        kind = "num" if m.group(1) else "name" if m.group(2) else "op"
        toks.append((kind, (m.group(1) or m.group(2) or m.group(3)).replace("**", "^"), m.start(m.lastindex)))
        i = m.end()
    toks.append(("end", "", len(src)))
    pos = 0
    fns = {
        "sin": np.sin, "cos": np.cos, "tan": np.tan, "exp": np.exp, "abs": np.abs,
        "sqrt": lambda x: np.sqrt(np.maximum(x, 0)),
        "u": lambda x: (np.asarray(x) >= -1e-12).astype(float), "step": lambda x: (np.asarray(x) >= -1e-12).astype(float),
        "square": lambda x: np.where(np.mod(x, 2 * np.pi) < np.pi, 1.0, -1.0),
        "tri": lambda x: 2 / np.pi * np.arcsin(np.sin(x)),
    }

    def bad(msg):
        raise ControlLabError(msg, toks[pos][2])

    def eat(op):
        nonlocal pos
        if toks[pos][0] == "op" and toks[pos][1] == op:
            pos += 1
            return True
        return False

    def expr(d=0):
        if d > 40:
            bad("括号嵌套过深")
        f = term(d)
        while toks[pos][0] == "op" and toks[pos][1] in "+-":
            op = toks[pos][1]
            nxt()
            g = term(d)
            f = (lambda a, b: lambda t: a(t) + b(t))(f, g) if op == "+" else (lambda a, b: lambda t: a(t) - b(t))(f, g)
        return f

    def nxt():
        nonlocal pos
        pos += 1

    def term(d):
        if eat("-"):
            return (lambda a: lambda t: -a(t))(term(d))
        eat("+")
        f = power(d)
        while True:
            if eat("*"):
                f = (lambda a, b: lambda t: a(t) * b(t))(f, signed(d))
            elif eat("/"):
                f = (lambda a, b: lambda t: a(t) / b(t))(f, signed(d))
            elif toks[pos][0] in ("num", "name") or toks[pos][1] == "(":
                f = (lambda a, b: lambda t: a(t) * b(t))(f, power(d))
            else:
                return f

    def signed(d):
        if eat("-"):
            return (lambda a: lambda t: -a(t))(signed(d))
        return power(d)

    def power(d):
        b = atom(d)
        if eat("^"):
            e = signed(d)
            return (lambda a, c: lambda t: np.power(a(t), c(t)))(b, e)
        return b

    def atom(d):
        kind, tx, _ = toks[pos]
        if kind == "num":
            nxt()
            v = float(tx)
            return lambda t: np.full_like(t, v)
        if kind == "op" and tx == "(":
            nxt()
            f = expr(d + 1)
            if not eat(")"):
                bad("缺少右括号")
            return f
        if kind == "name":
            if tx == "t":
                nxt()
                return lambda t: t
            if tx in ("pi", "π"):
                nxt()
                return lambda t: np.full_like(t, np.pi)
            if tx in T_FUNCS:
                nxt()
                if not eat("("):
                    bad(f"{tx} 后需要括号")
                args = [expr(d + 1)]
                while eat(","):
                    args.append(expr(d + 1))
                if not eat(")"):
                    bad("缺少右括号")
                if tx in ("min", "max"):
                    if len(args) != 2:
                        bad(f"{tx} 需要两个参数")
                    op = np.minimum if tx == "min" else np.maximum
                    return lambda t: op(args[0](t), args[1](t))
                if len(args) != 1:
                    bad(f"{tx} 只接受一个参数")
                fn = fns[tx]
                return lambda t: fn(args[0](t))
            bad(f"未知名称 “{tx}”。可用：t, pi, sin, cos, exp, sqrt, abs, u(t), square, tri, min, max")
        bad("表达式不完整" if kind == "end" else f"此处不应出现 “{tx}”")

    f = expr()
    if toks[pos][0] != "end":
        bad(f"此处不应出现 “{toks[pos][1]}”")

    def run(t):
        with np.errstate(all="ignore"):
            y = np.asarray(f(np.asarray(t, dtype=float)), dtype=float) + np.zeros_like(t)
        if not np.all(np.isfinite(y)):
            raise ControlLabError("输入信号在仿真区间内出现无穷大或未定义的值")
        return y

    return run

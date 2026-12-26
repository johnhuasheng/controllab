"""教学解题的统一数据结构。

一份解答 = 已知条件、求解目标、所用公式、分节推导（公式推导/数据代入/中间计算）、最终答案、对应图像、易错点。
文本中 $...$ 为行内公式。所有数值都来自计算内核或 SymPy，不允许手写结果。
"""
from __future__ import annotations

import numpy as np

from ..core import fmt as F
from ..core import poly as P

N = F.num


class Sol:
    def __init__(self, title: str):
        self.d = {"title": title, "given": [], "asks": [], "formulas": [], "sections": [], "figures": [], "answer": [], "pitfalls": []}

    def given(self, *t):
        self.d["given"] += t
        return self

    def ask(self, *t):
        self.d["asks"] += t
        return self

    def formula(self, name: str, latex: str, cond: str = ""):
        self.d["formulas"].append({"name": name, "latex": latex, "cond": cond})
        return self

    def sec(self, title: str):
        self.d["sections"].append({"title": title, "steps": []})
        return self

    def step(self, text: str = "", latex: str | None = None, tag: str = "calc", table: dict | None = None):
        """tag: derive 推导 | subst 代入 | calc 计算 | result 结论"""
        s = {"text": text, "latex": latex, "tag": tag}
        if table:
            s["table"] = table
        self.d["sections"][-1]["steps"].append(s)
        return self

    def fig(self, module: str, caption: str, view: str = "", patch: dict | None = None):
        self.d["figures"].append({"module": module, "caption": caption, "view": view, "patch": patch or {}})
        return self

    def ans(self, *t):
        self.d["answer"] += t
        return self

    def pit(self, *t):
        for x in t:
            if x not in self.d["pitfalls"]:
                self.d["pitfalls"].append(x)
        return self

    def out(self) -> dict:
        return self.d


def merge(title: str, statement: str, parts: list[tuple[str, dict]]) -> dict:
    """把多问的解答合成一份卷面。"""
    d = Sol(title).out()
    d["statement"] = statement
    seen = set()
    multi = len(parts) > 1
    for head, p in parts:
        pre = f"{head}　" if head and multi else ""
        d["given"] += [g for g in p["given"] if g not in d["given"]]
        d["asks"] += [a for a in p["asks"] if a not in d["asks"]]
        for f in p["formulas"]:
            if f["latex"] not in seen:
                seen.add(f["latex"])
                d["formulas"].append(f)
        d["sections"] += [{**s, "title": pre + s["title"]} for s in p["sections"]]
        d["figures"] += [{**g, "caption": pre + g["caption"]} for g in p["figures"]]
        d["answer"] += [pre + a for a in p["answer"]]
        d["pitfalls"] += [q for q in p["pitfalls"] if q not in d["pitfalls"]]
    return d


def poly_ex(p: P.Poly, sig: int = 6) -> str:
    return F.poly_num(p, sig=sig)


def eqs(*lines: str) -> str:
    """多行等号对齐。"""
    return r"\begin{aligned}" + r"\\".join(lines) + r"\end{aligned}"


def residues(n: P.Poly, d: P.Poly) -> list[tuple[complex, int, complex]]:
    """部分分式：[(极点, 幂次k, 系数 A)]，对应项 A/(s-p)^k。用泰勒展开精确处理重极点。"""
    lead = float(d[0])
    rs = P.roots_mult(d)
    out = []
    for p, m in rs:
        # g(s) = n(s)/(lead·∏_{q≠p}(s-q)^mq)，在 p 处展开
        num = np.array(P.fl(n), complex)
        den = np.array([lead], complex)
        for q, mq in rs:
            if q != p:
                den = np.polymul(den, np.poly([q] * mq))
        tn, td = _taylor(num, p, m), _taylor(den, p, m)
        g = []
        for k in range(m):
            g.append((tn[k] - sum(g[j] * td[k - j] for j in range(k))) / td[0])
        for k in range(m, 0, -1):
            out.append((p, k, g[m - k]))
    return out


def _taylor(c, p, m):
    out, f, fact = [], c, 1.0
    for k in range(m):
        out.append(np.polyval(f, p) / fact)
        f = np.polyder(f) if len(f) > 1 else np.array([0j])
        fact *= k + 1
    return out


def time_expr(n: P.Poly, d: P.Poly, sig: int = 4) -> str:
    """像函数 n/d 的原函数 LaTeX（由部分分式得到）。"""
    terms = []
    rr = residues(n, d)
    big = max([abs(a) for _, _, a in rr] + [1e-300])
    for p, k, a in rr:
        if p.imag < 0 or abs(a) < 1e-12 * big:
            continue
        fact = 1
        for i in range(2, k):
            fact *= i
        t = "" if k == 1 else "t" if k == 2 else f"t^{{{k - 1}}}"
        ex = "" if p.real == 0 else rf"e^{{{'' if N(p.real, sig) == '1' else '-' if N(p.real, sig) == '-1' else N(p.real, sig)}t}}"
        if p.imag == 0:
            c = N(a.real / fact, sig)
            if (t or ex) and c in ("1", "-1"):
                c = c[:-1]
            terms.append(c + t + ex)
        else:
            amp, ph = 2 * abs(a) / fact, np.degrees(np.angle(a)) + 90  # 化成 sin
            ph = (ph + 180) % 360 - 180
            if abs(ph) > 90:
                amp, ph = -amp, ph - 180 * np.sign(ph)
            w = N(p.imag, sig)
            phs = "" if abs(ph) < 1e-9 else f"{'+' if ph > 0 else '-'}{N(abs(ph), sig)}^\\circ"
            c = N(amp, sig)
            c = c[:-1] if c in ("1", "-1") else c
            terms.append(rf"{c}{t}{ex}\sin({'' if w == '1' else w}t{phs})")
    return F._join(terms)


def pf_expr(n: P.Poly, d: P.Poly, sig: int = 4) -> str:
    """部分分式展开式 LaTeX（共轭极点合并为二次项）。"""
    terms = []
    rr = residues(n, d)
    big = max([abs(a) for _, _, a in rr] + [1e-300])
    for p, k, a in rr:
        if p.imag < 0 or abs(a) < 1e-12 * big:
            continue
        pw = f"^{{{k}}}" if k > 1 else ""
        if p.imag == 0:
            den = f"s{pw}" if p.real == 0 else (rf"({F.poly_num([1, -p.real], sig=sig)}){pw}" if k > 1 else F.poly_num([1, -p.real], sig=sig))
            c = a.real
            terms.append(("-" if c < 0 else "") + rf"\frac{{{N(abs(c), sig)}}}{{{den}}}")
        elif k == 1:
            q = [2 * a.real, -2 * (a * p.conjugate()).real]
            q = [x if abs(x) > 1e-10 * big * max(1, abs(p)) else 0 for x in q]
            body = F.poly_num(q, sig=sig)
            sign = ""
            if body.startswith("-"):
                sign, body = "-", F.poly_num([-x for x in q], sig=sig)
            terms.append(sign + rf"\frac{{{body}}}{{{F.poly_num([1, -2 * p.real, abs(p) ** 2], sig=sig)}}}")
        else:
            terms.append(rf"\left[\frac{{{F.cplx(a, sig)}}}{{(s-({F.cplx(p, sig)})){pw}}}+\text{{共轭}}\right]")
    return F._join(terms)


def roman(v: int) -> str:
    """系统型别。"""
    return {0: "0", 1: "Ⅰ", 2: "Ⅱ", 3: "Ⅲ", 4: "Ⅳ"}.get(max(v, 0), str(v))

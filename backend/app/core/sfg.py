"""信号流图：前向通路、回路、互不接触组合与梅森增益公式。增益用 SymPy 符号运算，结果与节点方程消元互相校核。"""
from __future__ import annotations

import re
from dataclasses import dataclass

import sympy as sp

from . import fmt as F
from .errors import ControlLabError
from .parser import RF, parse_rational
from .poly import S
from .system import rf_latex

MAX_E, MAX_N, MAX_L = 40, 16, 60
NAME = re.compile(r"^[^\W_][\w']{0,9}$")


@dataclass
class Edge:
    a: str
    b: str
    text: str
    g: sp.Expr


def _name(v, i: int) -> str:
    v = str(v or "").strip()
    if not NAME.match(v):
        raise ControlLabError(f"第 {i} 条支路的节点名“{v}”无效，请用字母开头的短名称" if v else f"第 {i} 条支路缺少节点名")
    return v


def parse_edges(items: list) -> list[Edge]:
    if not items:
        raise ControlLabError("请至少添加一条支路")
    if len(items) > MAX_E:
        raise ControlLabError(f"支路过多（上限 {MAX_E} 条）")
    out = []
    for i, e in enumerate(items, 1):
        a, b, t = _name(e.get("a"), i), _name(e.get("b"), i), str(e.get("g") or "").strip()
        try:
            r = parse_rational(t or "1")
        except ControlLabError as ex:
            raise ControlLabError(f"第 {i} 条支路的增益有误：{ex.message}") from ex
        g = r.n.as_expr() / r.d.as_expr()
        if g == 0:
            raise ControlLabError(f"第 {i} 条支路的增益为零，请删除该支路")
        out.append(Edge(a, b, t or "1", g))
    return out


# ---------------------------------------------------------------- LaTeX
def _names(e) -> dict:
    return {x: F.sym_tex(str(x)) for x in e.free_symbols}


def tex(e) -> str:
    """多项式各项按因子个数由少到多排列，便于与课本写法对照。"""
    e = sp.sympify(e)
    if S in e.free_symbols:
        n, d = sp.fraction(sp.cancel(sp.together(e)))
        return rf_latex(RF(sp.Poly(n, S), sp.Poly(d, S)))
    if e.is_number:
        return F.expr(e)
    n, d = sp.fraction(sp.together(e))
    if d != 1 and n.could_extract_minus_sign():
        return "-" + tex(-e)
    if d != 1:
        return rf"\frac{{{tex(n)}}}{{{tex(d)}}}"
    e = sp.expand(e)
    ts = sorted(sp.Add.make_args(e), key=lambda t: (sum(sp.degree(t, x) for x in t.free_symbols), str(t).lstrip("-")))
    return F._join([re.sub(r"^- ", "-", sp.latex(t, symbol_names=_names(t))) for t in ts])


def wrap(e) -> str:
    t = tex(e)
    return rf"\left({t}\right)" if sp.sympify(e).is_Add or t.startswith("-") else t


def label(text: str) -> str:
    """图中使用的 HTML 文本，变量名数字写成下标。"""
    t = re.sub(r"([A-Za-z])(\d+)", r"\1<sub>\2</sub>", text.replace("*", "·").replace("**", "^"))
    return re.sub(r"\^(\d+)", r"<sup>\1</sup>", t).replace("-", "−")


# ---------------------------------------------------------------- 图搜索
class Graph:
    def __init__(self, edges: list[Edge], src: str, dst: str):
        self.E = edges
        self.nodes = list(dict.fromkeys(v for e in edges for v in (e.a, e.b)))
        if len(self.nodes) > MAX_N:
            raise ControlLabError(f"节点过多（上限 {MAX_N} 个）")
        for v, w in ((src, "输入"), (dst, "输出")):
            if v not in self.nodes:
                raise ControlLabError(f"{w}节点“{v}”不在图中" if v else f"请选择{w}节点")
        if src == dst:
            raise ControlLabError("输入节点与输出节点不能相同")
        if any(e.b == src for e in edges):
            raise ControlLabError(f"节点 {src} 有进入的支路，不是源节点。请新增一个输入节点，并用增益为 1 的支路连到 {src}")
        self.src, self.dst = src, dst
        self.out = {v: [i for i, e in enumerate(edges) if e.a == v] for v in self.nodes}
        self.paths = self._paths()
        self.loops = self._loops()
        self.groups = self._groups()

    def gain(self, es) -> sp.Expr:
        return sp.Mul(*[self.E[i].g for i in es])

    def via(self, es) -> list[str]:
        return [self.E[es[0]].a] + [self.E[i].b for i in es]

    def _paths(self):
        out = []

        def go(v, es, seen):
            if v == self.dst:
                out.append(tuple(es))
                if len(out) > MAX_L:
                    raise ControlLabError(f"前向通路过多（上限 {MAX_L} 条）")
                return
            for i in self.out[v]:
                b = self.E[i].b
                if b not in seen:
                    go(b, es + [i], seen | {b})

        go(self.src, [], {self.src})
        return out

    def _loops(self):
        idx, out = {v: i for i, v in enumerate(self.nodes)}, []

        def go(s, v, es, seen):
            for i in self.out[v]:
                b = self.E[i].b
                if b == s:
                    out.append(tuple(es + [i]))
                    if len(out) > MAX_L:
                        raise ControlLabError(f"回路过多（上限 {MAX_L} 个）")
                elif b not in seen and idx[b] > idx[s]:
                    go(s, b, es + [i], seen | {b})

        for v in self.nodes:
            go(v, v, [], {v})
        out.sort(key=lambda q: (len(q), q))
        return out

    def _groups(self):
        """互不接触回路组合：groups[k] 为 k+2 个一组的下标元组。"""
        sets = [frozenset(self.via(q)) for q in self.loops]
        cur, out = [(i,) for i in range(len(sets))], []
        while cur:
            nxt = [g + (j,) for g in cur for j in range(g[-1] + 1, len(sets)) if all(not sets[i] & sets[j] for i in g)]
            if not nxt:
                break
            if len(nxt) > 400:
                raise ControlLabError("互不接触回路组合过多，请简化信号流图")
            out.append(nxt)
            cur = nxt
        return out

    # ---- 梅森公式 ----
    def delta(self, avoid=frozenset()) -> sp.Expr:
        ok = [i for i, q in enumerate(self.loops) if not avoid & set(self.via(q))]
        L = {i: self.gain(self.loops[i]) for i in ok}
        d = 1 - sp.Add(*L.values())
        for k, gs in enumerate(self.groups):
            d += (-1) ** k * sp.Add(*[sp.Mul(*[L[i] for i in g]) for g in gs if all(i in L for i in g)])
        return d

    def free_loops(self, path) -> list[int]:
        """与指定前向通路不接触的回路。"""
        p = set(self.via(path))
        return [i for i, q in enumerate(self.loops) if not p & set(self.via(q))]

    def mason(self) -> dict:
        D = sp.expand(self.delta())
        if sp.cancel(sp.together(D)) == 0:
            raise ControlLabError("特征式 Δ 恒为零，各节点变量没有唯一解")
        dk = [self.delta(frozenset(self.via(p))) for p in self.paths]
        num = sp.Add(*[self.gain(p) * k for p, k in zip(self.paths, dk)])
        return {"D": D, "dk": dk, "num": num, "T": num / D}

    def solve(self) -> sp.Expr:
        """由节点方程 x=Mx+b 直接消元求总增益，用于校核。"""
        vs = [v for v in self.nodes if v != self.src]
        n = len(vs)
        M, b = sp.eye(n), sp.zeros(n, 1)
        for e in self.E:
            j = vs.index(e.b)
            if e.a == self.src:
                b[j] += e.g
            else:
                M[j, vs.index(e.a)] -= e.g
        A = M.copy()
        A[:, vs.index(self.dst)] = b
        return A.det(method="berkowitz") / M.det(method="berkowitz")

    # ---- 布局 ----
    def layout(self) -> dict:
        """最长前向通路排成一行，其余节点放在相邻节点的上方或下方。"""
        spine = self.via(max(self.paths, key=len)) if self.paths else [self.src, self.dst]
        pos = {v: [float(i), 0.0] for i, v in enumerate(spine)}
        rest, k = [v for v in self.nodes if v not in pos], 0
        while rest:
            near = lambda v: [pos[w][0] for e in self.E for u, w in ((e.a, e.b), (e.b, e.a)) if u == v and w in pos]
            v = next((v for v in rest if near(v)), rest[0])
            rest.remove(v)
            x = near(v)
            x = sum(x) / len(x) if x else 0.0
            y = 1.1 if k % 2 == 0 else -1.1
            while any(abs(q[0] - x) < 0.7 and abs(q[1] - y) < 0.5 for q in pos.values()):
                x += 0.8
            pos[v] = [x, y]
            k += 1
        return pos


def parse_defs(text: str) -> dict:
    """“G1 = 10/(s+1); H1 = 0.5” 形式的定义。"""
    out = {}
    for ln in re.split(r"[;；\n]", text or ""):
        if not ln.strip():
            continue
        m = re.match(r"^\s*([A-Za-z]\w*)\s*[=＝]\s*(.+)$", ln)
        if not m:
            raise ControlLabError(f"无法识别“{ln.strip()}”，请写成 G1 = 10/(s+1) 的形式")
        if m[1] == "s":
            raise ControlLabError("不能给 s 赋值")
        k = parse_rational(m[1]).n.as_expr()
        if not k.is_Symbol:  # 解析器把 Gr 理解为 G·r，作名称会与增益中的写法对不上
            raise ControlLabError(f"名称“{m[1]}”会被理解为几个量相乘，请用一个字母加数字，例如 G1")
        r = parse_rational(m[2])
        out[k] = r.n.as_expr() / r.d.as_expr()
    for _ in range(5):  # 允许定义中引用其他定义
        out = {k: v.subs(out) for k, v in out.items()}
    if any(k in v.free_symbols for k, v in out.items()):
        raise ControlLabError("各传递函数的定义互相引用，无法代入")
    return out


def substitute(T, defs: dict) -> RF:
    n, d = sp.fraction(sp.cancel(sp.together(T.subs(defs))))
    if d == 0 or d.has(sp.zoo, sp.nan):
        raise ControlLabError("代入后分母为零")
    return RF(sp.Poly(n, S), sp.Poly(d, S))


def to_text(r: RF) -> str:
    """可被本软件解析器读回的表达式。"""
    q = lambda p: str(p.as_expr()).replace("**", "^")
    return q(r.n) if r.d.as_expr() == 1 else f"({q(r.n)})/({q(r.d)})"

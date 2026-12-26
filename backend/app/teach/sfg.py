"""信号流图与梅森公式的解题步骤。"""
from __future__ import annotations

import sympy as sp

from ..core import fmt as F
from ..core import sfg as C
from ..core.system import rf_latex
from .base import Sol

CN = "两三四五六七八"


def node(v: str) -> str:
    return F.sym_tex(v) if v.isascii() else rf"\text{{{v}}}"


def walk(vs) -> str:
    return r"\to ".join(node(v) for v in vs)


def product(g: C.Graph, es) -> str:
    """各支路增益相乘的代入式。"""
    fs = [g.E[i].g for i in es if g.E[i].g != 1]
    if len(fs) < 2:
        return ""
    return r"\cdot ".join(C.wrap(f) for f in fs) + "="


def solve(q: dict) -> dict:
    g = C.Graph(C.parse_edges(q.get("edges") or []), str(q.get("src", "")), str(q.get("dst", "")))
    m = g.mason()
    a, b = node(g.src), node(g.dst)
    lhs = rf"\frac{{{b}}}{{{a}}}"
    d = Sol("用梅森公式求总增益")
    d.given(f"信号流图有 {len(g.nodes)} 个节点、{len(g.E)} 条支路，输入节点 ${a}$，输出节点 ${b}$",
            "节点方程：" + "，".join(f"${eq}$" for eq in equations(g)))
    d.ask(f"总增益 ${lhs}$")
    d.formula("梅森增益公式", r"P=\frac{1}{\Delta}\sum_{k=1}^{n}P_k\Delta_k")
    d.formula("特征式", r"\Delta=1-\sum L_a+\sum L_bL_c-\sum L_dL_eL_f+\cdots", "依次为单独回路、每两个和每三个互不接触回路的增益乘积之和")
    d.formula("余子式", r"\Delta_k=\left.\Delta\right|_{\text{除去接触回路}}", "除去与第 k 条前向通路接触的回路后，Δ 中剩余的部分")

    d.sec("一、前向通路")
    if not g.paths:
        d.step(f"从 ${a}$ 沿箭头方向到不了 ${b}$，没有前向通路，总增益为 0。", None, "result")
        d.ans(f"${lhs}=0$")
        d.fig("sfg", "信号流图")
        d.pit("前向通路必须全程沿箭头方向，不能逆着箭头走。总增益为 0 时，先检查支路方向和输入、输出节点是否选对。")
        return d.out()
    d.step(f"从 ${a}$ 到 ${b}$，沿箭头方向且每个节点只经过一次的通路共 {len(g.paths)} 条。")
    for i, p in enumerate(g.paths, 1):
        d.step(f"第 {i} 条：${walk(g.via(p))}$", rf"P_{{{i}}}={product(g, p)}{C.tex(g.gain(p))}", "subst")

    d.sec("二、单独回路")
    if not g.loops:
        d.step("图中没有回路，故", r"\Delta=1", "result")
    else:
        d.step(f"起点与终点重合、每个节点只经过一次的回路共 {len(g.loops)} 个。")
        for i, p in enumerate(g.loops, 1):
            d.step(f"回路 {i}：${walk(g.via(p))}$", rf"L_{{{i}}}={product(g, p)}{C.tex(g.gain(p))}", "subst")
        d.sec("三、互不接触回路")
        if not g.groups:
            d.step("任意两个回路都有公共节点，不存在互不接触的回路。" if len(g.loops) > 1 else "只有一个回路，不存在互不接触的回路组合。")
        for k, gs in enumerate(g.groups):
            d.step(f"每{CN[k]}个互不接触的回路有 {len(gs)} 组", None)
            for t in gs[:12]:
                d.step("", "".join(f"L_{{{i + 1}}}" for i in t) + "=" + C.tex(sp.Mul(*[g.gain(g.loops[i]) for i in t])), "subst")
            if len(gs) > 12:
                d.step(f"其余 {len(gs) - 12} 组按同样方法计算。")
        d.sec("四、特征式")
        sy = r"1-(" + "+".join(f"L_{{{i + 1}}}" for i in range(len(g.loops))) + ")"
        for k, gs in enumerate(g.groups):
            sy += ("+" if k % 2 == 0 else "-") + "(" + "+".join("".join(f"L_{{{i + 1}}}" for i in t) for t in gs) + ")"
        d.step("代入特征式", rf"\Delta={sy}", "derive")
        d.step("整理得", rf"\Delta={C.tex(m['D'])}", "result")

    d.sec("五、余子式" if g.loops else "三、余子式")
    for i, (p, k) in enumerate(zip(g.paths, m["dk"]), 1):
        fr = g.free_loops(p)
        d.step(f"第 {i} 条前向通路" + ("与所有回路都接触" if not fr else "与回路 " + "、".join(str(j + 1) for j in fr) + " 不接触") if g.loops else f"第 {i} 条前向通路，图中没有回路", rf"\Delta_{{{i}}}={C.tex(k)}", "calc")

    d.sec("六、总增益" if g.loops else "四、总增益")
    n = len(g.paths)
    d.step("代入梅森公式", rf"{lhs}=\frac{{{'+'.join(rf'P_{{{i}}}' + chr(92) + rf'Delta_{{{i}}}' for i in range(1, n + 1))}}}{{\Delta}}", "derive")
    T = C.tex(m["T"])
    d.step("得", rf"{lhs}={T}", "result")
    ok = sp.cancel(sp.together(m["T"] - g.solve())) == 0
    d.step("校核：由各节点方程联立消元，得到的结果与上式" + ("相同。" if ok else "不同，请检查。"))
    d.ans(f"${lhs}={T}$", rf"特征式 $\Delta={C.tex(m['D'])}$")
    defs = C.parse_defs(q.get("defs", ""))
    if defs:
        d.sec("代入各环节传递函数")
        d.step("已知", r",\quad ".join(f"{F.sym_tex(str(k))}={C.tex(v)}" for k, v in defs.items()))
        r = C.substitute(m["T"], defs)
        d.step("代入并化简", rf"{lhs}={rf_latex(r, expand=True)}", "result")
        d.ans(f"代入后 ${lhs}={rf_latex(r, expand=True)}$")
    d.fig("sfg", "信号流图")
    d.pit("两个回路只要有一个公共节点就算接触，不要求有公共支路。", "求 $\\Delta_k$ 时要去掉与该前向通路接触的所有回路，包括含有这些回路的乘积项。",
          "回路增益要带上反馈支路自身的符号，负反馈回路的 $L$ 为负。")
    return d.out()


def equations(g: C.Graph) -> list[str]:
    out = []
    for v in g.nodes:
        es = [e for e in g.E if e.b == v]
        if es:
            ts = []
            for e in es:
                t = C.tex(e.g)
                t = "" if t == "1" else "-" if t == "-1" else rf"\left({t}\right)" if e.g.is_Add else t + (r"\," if t[-1:] == "}" else "")
                ts.append(t + node(e.a))
            out.append(node(v) + "=" + F._join(ts))
    return out

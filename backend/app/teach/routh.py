from __future__ import annotations

import sympy as sp

from ..core import fmt as F
from ..core import poly as P
from ..core import routh as R
from ..core.poly import S
from .base import N, Sol


def char_tex(cs) -> str:
    n, out = len(cs) - 1, []
    for i, c in enumerate(cs):
        if c == 0:
            continue
        v = "" if i == n else "s" if n - i == 1 else f"s^{{{n - i}}}"
        t = R.tex(c)
        if v:
            t = "" if c == 1 else "-" if c == -1 else (f"({t})" if sp.sympify(c).is_Add or "+" in t else t)
        out.append(t + v)
    return F._join(out)


def table_rows(t):
    out = []
    for i, row in enumerate(t["rows"]):
        used = (t["n"] - i) // 2 + 1
        out.append([f"$s^{{{t['n'] - i}}}$"] + [f"${R.tex(v)}$" if j < used else "" for j, v in enumerate(row)])
    return out


def solve(text: str, params: dict, free) -> dict:
    r = R.analyze(text, params, free)
    t, cs, n = r["table"], r["coeffs"], r["table"]["n"]
    s = Sol("劳斯稳定判据")
    s.given(f"系统特征方程 $D(s)={char_tex(cs)}=0$")
    fixed = [x for x in r["names"] if x not in r["free"]]
    if fixed:
        s.given("参数取值：" + "，".join(f"${F.sym_tex(x)}={N(params.get(x, 1), 6)}$" for x in fixed))
    s.ask("判断系统稳定性及右半平面特征根个数" if not r["free"] else "使系统稳定的参数范围")
    s.formula("劳斯表元素", r"b_1=\frac{a_{n-1}a_{n-2}-a_na_{n-3}}{a_{n-1}},\quad b_2=\frac{a_{n-1}a_{n-4}-a_na_{n-5}}{a_{n-1}},\ \cdots")
    s.formula("劳斯判据", r"\text{首列符号变化次数}=\text{右半平面特征根个数}", "首列全为正 ⇔ 系统稳定")
    s.sec("一、必要条件检查")
    num = [c for c in cs if not sp.sympify(c).free_symbols]
    if any(c < 0 for c in num) or any(c == 0 for c in num):
        s.step("特征多项式存在缺项或负系数，不满足稳定的必要条件，系统不稳定（或临界稳定）。继续列表确定右半平面根的个数。", None, "result")
    elif r["free"]:
        s.step("稳定的必要条件是各项系数均大于零：", r",\ ".join(R.tex(c) + ">0" for c in cs if sp.sympify(c).free_symbols) or None)
    else:
        s.step("各项系数均为正，满足必要条件，需进一步列劳斯表。")
    s.sec("二、列劳斯表")
    s.step("前两行由特征多项式系数交错排列", rf"s^{{{n}}}:\ {r',\ '.join(R.tex(x) for x in cs[0::2])}\qquad s^{{{n - 1}}}:\ {r',\ '.join(R.tex(x) for x in cs[1::2])}")
    ev = {e["row"]: e for e in t["events"]}

    def special(i):
        e = ev.get(i)
        if not e:
            return
        if e["type"] == "zero_row":
            ap = "+".join(f"{R.tex(c) if c != 1 or p == 0 else ''}{'' if p == 0 else 's' if p == 1 else f's^{{{p}}}'}" for c, p in e["aux"] if c != 0).replace("+-", "-")
            s.step(f"$s^{{{e['power']}}}$ 行全为零，说明存在关于原点对称的特征根。用上一行构造辅助方程", rf"F(s)={ap}=0", "derive")
            dp = "+".join(f"{R.tex(c * p)}{'' if p == 1 else 's' if p == 2 else f's^{{{p - 1}}}'}" for c, p in e["aux"] if p > 0 and c != 0).replace("+-", "-")
            s.step("求导，用其系数代替全零行", rf"\frac{{dF(s)}}{{ds}}={dp}", "derive")
            if not e["poly"].free_symbols - {S}:
                s.step("解辅助方程得对称根", F.root_list(P.roots_mult(P.poly(e["poly"].all_coeffs())), "s"))
        else:
            s.step(f"$s^{{{e['power']}}}$ 行首列为零而其余元素不全为零，用无穷小正数 $\\varepsilon$ 代替首列的 0，继续计算。", None, "derive")

    special(1)
    for i in range(2, n + 1):
        info = t["info"][i]
        cells = [c["latex"] for c in info["cells"]]
        s.step(f"$s^{{{n - i}}}$ 行", r",\qquad ".join(cells))
        special(i)
    s.step("完整劳斯表", None, "result", {"head": [], "rows": table_rows(t), "changes": r["where"]})
    s.sec("三、判断稳定性")
    if not r["free"]:
        if any(e["type"] == "zero_first" for e in t["events"]):
            s.step("令 $\\varepsilon\\to0^+$，首列各元素符号为", r",\ ".join({1: "+", -1: "-", 0: "0"}[x] for x in r["signs"]))
        st = r["stability"]
        s.step(f"首列符号变化 {r['changes']} 次，故有 {r['changes']} 个特征根位于右半平面。")
        if any(e["type"] == "zero_row" for e in t["events"]) and st["state"] == "marginal":
            s.step("首列无符号变化，但出现全零行，对称根位于虚轴上，系统临界稳定。")
        s.step("校核：直接求根", F.root_list(r["roots"], "s"))
        s.ans(f"系统{st['text']}", f"右半平面特征根 {r['changes']} 个")
        if r["aux_roots"]:
            s.ans("对称根：$" + F.root_list(r["aux_roots"], "s") + "$")
    elif r["range"]:
        nm = F.sym_tex(r["free"][0])
        for c in r["range"]["conditions"]:
            s.step(f"$s^{{{c['power']}}}$ 行首列大于零", c["latex"], "derive")
        rg = r["range"]["ranges"]
        ans = r"\ \text{或}\ ".join(q["latex"] for q in rg)
        s.step("各条件取交集", ans if rg else r"\varnothing", "result")
        s.ans(f"系统稳定的范围：${ans}$" if rg else f"不存在使系统稳定的 ${nm}$")
        for q in rg:
            for key, v in (("lo", q["lo_ex"]), ("hi", q["hi_ex"])):
                if q.get(key + "_w"):
                    s.step(f"${nm}={R.tex(v)}$ 时系统临界稳定，由 $s=j\\omega$ 代入得等幅振荡频率", rf"\omega={N(q[key + '_w'])}\ \text{{rad/s}}")
                    s.ans(f"${nm}={R.tex(v)}$ 时临界稳定，振荡频率 $\\omega={N(q[key + '_w'])}$ rad/s")
    else:
        cd = r.get("conditions", [])
        for c in cd:
            s.step(f"$s^{{{c['power']}}}$ 行首列大于零", c["latex"], "derive")
        s.ans("稳定条件：" + "，".join(f"${c['latex']}$" for c in cd) + "（需同时成立）")
    s.fig("routh", "特征根分布图")
    s.pit("判断的是**首列**符号变化次数，不是整张表的符号。", "由正变负再变正算两次变化。",
          "某行可以整行同乘一个正数化简，不影响结论；不能乘负数。")
    if t["events"]:
        s.pit("首列为零用 $\\varepsilon$ 法，整行为零用辅助方程，两种特殊情况处理方法不同，不能混用。")
    if r["free"]:
        s.pit("边界值处系统为临界稳定，不属于稳定范围，应取开区间。")
    return s.out()

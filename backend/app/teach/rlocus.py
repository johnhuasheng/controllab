from __future__ import annotations

import math

import sympy as sp

from ..core import fmt as F
from ..core import poly as P
from ..core import rlocus as R
from ..core import routh
from ..core.errors import ControlLabError
from ..core.system import System
from .base import N, Sol, poly_ex


def ptex(L) -> str:
    return "K^*" if L.param == R.K_AUX else F.sym_tex(L.param)


def seg_tex(segs) -> str:
    out = []
    for a, b in segs:
        lo = r"(-\infty" if a is None else f"[{N(a)}"
        hi = r"+\infty)" if b is None else f"{N(b)}]"
        out.append(f"{lo},\\,{hi}")
    return r",\quad ".join(out) if out else r"\text{无}"


def solve(sys: System, body: dict) -> dict:
    r = R.analyze(sys, body.get("param"))
    L: R.Locus = r["locus"]
    k = ptex(L)
    s = Sol("根轨迹绘制与稳定性分析")
    s.given(("单位负反馈系统" if sys.unity else "负反馈系统") + f"的开环传递函数 $G(s)={sys.sym_latex()}$" + ("" if sys.unity else f"，$H(s)={sys.sym_latex('H')}$"))
    others = [n for n in sys.names if n != L.param]
    if others:
        s.given("其余参数：" + "，".join(f"${F.sym_tex(n)}={N(sys.params.get(n, 1), 6)}$" for n in others))
    s.given(f"可变参数 ${k}$ 由 $0\\to+\\infty$")
    s.ask("按绘制法则求各特征量并绘制根轨迹", f"使系统稳定的 ${k}$ 取值范围")
    n, m = P.deg(L.A), P.deg(L.B)
    pos = L.lead > 0
    s.formula("根轨迹方程", r"G(s)H(s)=K^*\frac{\prod_{i=1}^{m}(s-z_i)}{\prod_{j=1}^{n}(s-p_j)}=-1")
    s.formula("幅值条件", r"K^*=\frac{\prod_{j=1}^{n}|s-p_j|}{\prod_{i=1}^{m}|s-z_i|}")
    s.formula("相角条件", r"\sum_{i=1}^{m}\angle(s-z_i)-\sum_{j=1}^{n}\angle(s-p_j)=(2l+1)\pi" if pos else r"\sum_{i=1}^{m}\angle(s-z_i)-\sum_{j=1}^{n}\angle(s-p_j)=2l\pi",
              "负反馈，$K^*>0$" if pos else "首一形式增益为负，按零度根轨迹处理")
    s.formula("渐近线", r"\sigma_a=\frac{\sum p_j-\sum z_i}{n-m},\quad \varphi_a=\frac{(2l+1)\pi}{n-m}" if pos else r"\sigma_a=\frac{\sum p_j-\sum z_i}{n-m},\quad \varphi_a=\frac{2l\pi}{n-m}")
    s.formula("分离点", r"\sum_{i=1}^{m}\frac{1}{d-z_i}=\sum_{j=1}^{n}\frac{1}{d-p_j}\ \Leftrightarrow\ \frac{dK}{ds}=0")

    s.sec("法则 1、2　开环零极点、起点、终点与分支数")
    if not L.is_gain:
        s.step(f"参数 ${k}$ 不是开环增益，先将特征方程中含 ${k}$ 的项归并，化为等效开环传递函数（参数根轨迹）",
               rf"({poly_ex(L.A)})+{k}({poly_ex(L.B)})=0\ \Rightarrow\ G_e(s)=\frac{{{k}({poly_ex(L.B)})}}{{{poly_ex(L.A)}}}", "derive")
    lead = abs(L.lead)
    if abs(lead - 1) > 1e-12:
        s.step("化为首一形式，根轨迹增益与给定参数的关系为", rf"K^*={N(lead)}\,{k}", "derive")
    s.step("开环极点（起点，标记 ×）", F.root_list(L.poles, "p") if n else r"\text{无}")
    s.step("开环零点（终点，标记 ○）" if m else "没有有限开环零点。", F.root_list(L.zeros, "z") if m else None)
    s.step(f"$n={n}$，$m={m}$，根轨迹共有 {max(n, m)} 条分支，对称于实轴；" +
           (f"${n - m}$ 条趋于无穷远。" if n > m else "全部终止于有限零点。" if n == m else f"{m - n} 条起始于无穷远。"), None, "result")
    s.sec("法则 3　实轴上的根轨迹")
    s.step(f"实轴某区段右侧的开环实零点、实极点总数为{'奇数' if pos else '偶数'}时，该区段是根轨迹", seg_tex(r["segments"]), "result")
    s.sec("法则 4　渐近线")
    a = r["asymptotes"]
    if a["count"] > 0:
        ps = "+".join(f"({F.cplx(p)})" if (p.real < 0 or p.imag) else F.cplx(p) for p in P.roots(L.A))
        zs = "+".join(f"({F.cplx(z)})" if (z.real < 0 or z.imag) else F.cplx(z) for z in P.roots(L.B)) or "0"
        if a["count"] == 1:
            s.step("$n-m=1$，唯一的渐近线就是实轴。", rf"\varphi_a={N(a['angles'][0])}^\circ", "result")
        else:
            s.step(f"渐近线有 {a['count']} 条，与实轴交点", rf"\sigma_a=\frac{{[{ps}]-[{zs}]}}{{{n}-{m}}}={N(a['center'])}", "subst")
            s.step("与实轴正方向夹角", rf"\varphi_a={r',\ '.join(N(x) + '^' + chr(92) + 'circ' for x in a['angles'])}", "subst")
    else:
        s.step("$n\\le m$，没有趋于无穷远的渐近线。")
    s.sec("法则 5　分离点与汇合点")
    bw = r["breakaway"]
    eq = P.sub(P.mul(P.deriv(L.A), L.B), P.mul(L.A, P.deriv(L.B)))
    if P.deg(eq) > 0:
        x = sp.Symbol("s")
        g = lambda p: sum(sp.Rational(c.numerator, c.denominator) * x ** (len(p) - 1 - i) for i, c in enumerate(p))
        eqp = P.poly(sp.Poly(sp.primitive(sp.expand(g(eq)))[1], x).all_coeffs())
        s.step(f"由特征方程解出 ${k}$", rf"{k}=-\frac{{{poly_ex(L.A)}}}{{{poly_ex(L.B)}}}" if poly_ex(L.B) != "1" else f"{k}=-({poly_ex(L.A)})", "derive")
        s.step(f"令 $\\dfrac{{d{k}}}{{ds}}=0$，整理得", rf"{poly_ex(eqp)}=0", "derive")
        s.step("解得", F.root_list(P.roots_mult(eqp), "d"))
        good = [b for b in bw if b["K"] > 0]
        for b in good:
            pt = F.cplx(complex(b["re"], b["im"]))
            if b["im"]:
                pt = pt.replace("+j", r"\pm j")
            s.step(f"检验 $d={pt}$：代入得 ${k}={N(b['K'])}>0$，在根轨迹上，为{b['kind']}" +
                   (f"，分离角 $\\pm{N(180 / b['mult'])}^\\circ$。" if b["mult"] == 2 and not b["im"] else "。"), None, "result")
        nb = sum(1 if q.imag == 0 else 0.5 for q, _ in P.roots_mult(eqp)) - len(good)
        if nb > 0.4:
            s.step(f"其余根对应的 ${k}\\le0$ 或不为实数，不在根轨迹上，舍去。" if good else f"各根对应的 ${k}$ 均不满足 ${k}>0$，无分离点。")
    else:
        s.step("该方程无解，根轨迹没有分离点。")
    s.sec("法则 6　出射角与入射角")
    if r["angles"]:
        for d in r["angles"]:
            nm = "出射角" if d["type"] == "pole" else "入射角"
            pt = F.cplx(complex(d["re"], d["im"]))
            zz = d["from_other"] if d["type"] == "pole" else d["from_same"]
            pp = d["from_same"] if d["type"] == "pole" else d["from_other"]
            t1 = "+".join((f"{q['mult']}\\times" if q["mult"] > 1 else "") + F.par(q["angle"]) + r"^\circ" for q in zz) or "0"
            t2 = "+".join((f"{q['mult']}\\times" if q["mult"] > 1 else "") + F.par(q["angle"]) + r"^\circ" for q in pp) or "0"
            base = r"180^\circ" if pos else r"0^\circ"
            ex = rf"{base}+({t1})-({t2})" if d["type"] == "pole" else rf"{base}+({t2})-({t1})"
            mu = d["mult"]
            res = r",\ ".join(N(x) + r"^\circ" for x in d["angles"])
            lhs = r"\theta_p" if d["type"] == "pole" else r"\theta_z"
            s.step(f"复{'极' if d['type'] == 'pole' else '零'}点 ${pt}$ 的{nm}（零点相角取{'正' if d['type'] == 'pole' else '负'}，极点相角取{'负' if d['type'] == 'pole' else '正'}）",
                   (rf"{lhs}=\frac{{1}}{{{mu}}}\left[{ex}+360^\circ l\right]={res}" if mu > 1 else rf"{lhs}={ex}\ \Rightarrow\ {res}"), "subst")
        s.step("共轭点的角度取相反数。")
    else:
        s.step("开环零极点均为实数，不需要计算出射角和入射角。")
    s.sec("法则 7　与虚轴的交点及稳定范围")
    ch = [c for c in _char_sym(L)]
    s.step("闭环特征方程", _poly_sym(ch, k) + "=0", "derive")
    ks = sp.Symbol(L.param if L.param != R.K_AUX else "K")
    c2 = [c.subs(sp.Symbol("K__"), ks) for c in ch]
    if n >= 1 and max(n, m) <= 10:
        try:
            t = routh.build_table(tuple(c2))
            rows = [[f"$s^{{{t['n'] - i}}}$"] + [f"${routh.tex(v)}$" if j < (t["n"] - i) // 2 + 1 else "" for j, v in enumerate(row)] for i, row in enumerate(t["rows"])]
            if L.param == R.K_AUX:
                rows = [[q.replace("K", "K^*") for q in row] for row in rows]
            s.step("列劳斯表", None, "calc", {"head": [], "rows": rows})
        except (ControlLabError, sp.PolynomialError, ArithmeticError):  # 劳斯表退化时略去，仍由下面的虚轴交点给出结论
            pass
    if r["crossings"]:
        for c in r["crossings"]:
            if c["w"] == 0:
                s.step("根轨迹经过原点，对应", rf"{k}={N(c['K'])},\quad s=0")
            else:
                s.step("令 $s=j\\omega$ 代入特征方程，令实部、虚部分别为零，解得", rf"\omega={N(c['w'])}\ \text{{rad/s}},\quad {k}={N(c['K'])}", "result")
    else:
        s.step(f"对所有 ${k}>0$，特征方程没有纯虚根，根轨迹不穿越虚轴。")
    rg = r["ranges"]
    rt = range_tex(rg, k)
    s.step("稳定范围", rt, "result")
    zeta = body.get("zeta")
    picked = _by_damping(s, L, k, float(zeta), P.deg(sys.closed[0]) > 0) if zeta else []
    s.fig("rlocus", "根轨迹图")
    s.ans(f"使闭环系统稳定的范围：${rt}$")
    for c in r["crossings"]:
        if c["w"]:
            s.ans(rf"临界增益 ${k}={N(c['K'])}$，等幅振荡频率 $\omega={N(c['w'])}$ rad/s")
    g = [b for b in bw if b["K"] > 0]
    if g:
        s.ans("分离/汇合点：" + "，".join(f"$d={F.cplx(complex(b['re'], b['im'])).replace('+j', chr(92) + 'pm j') if b['im'] else N(b['re'])}$（${k}={N(b['K'])}$）" for b in g))
    for q in picked:
        s.ans(rf"阻尼比 $\zeta={N(zeta)}$ 对应 ${k}={N(q['K'])}$，闭环极点 $s=-{N(-q['re'])}\pm j{N(q['im'])}$" + ("" if q["stable"] else "（此时系统不稳定，不可取）"))
    s.pit("分离点方程的根必须逐一检验是否落在根轨迹上（对应增益为正实数），不能全部保留。",
          "根轨迹增益 $K^*$ 与开环增益 $K$ 不同，题目若问开环增益范围，要再换算。",
          "图上要用箭头标出增益增大的方向，起点标 ×，终点标 ○。")
    return s.out()


def _by_damping(s: Sol, L, k: str, z: float, has_zero: bool) -> list[dict]:
    """按给定阻尼比确定参数值。"""
    s.ask(rf"求阻尼比 $\zeta={N(z)}$ 时的 ${k}$")
    s.formula("等阻尼比线", r"s=-\zeta\omega_n\pm j\omega_n\sqrt{1-\zeta^2},\quad \beta=\arccos\zeta")
    s.formula("超调量与阻尼比", r"\sigma\%=e^{-\pi\zeta/\sqrt{1-\zeta^2}}\times100\%", "典型欠阻尼二阶系统")
    s.sec(f"按阻尼比确定 ${k}$")
    q = math.sqrt(1 - z * z)
    s.step("等阻尼比线与负实轴的夹角", rf"\beta=\arccos {N(z)}={N(math.degrees(math.acos(z)))}^\circ", "subst")
    s.step("设闭环极点位于该线上", rf"s=\omega_n(-{N(z)}+j\sqrt{{1-{N(z)}^2}})=\omega_n(-{N(z)}+j{N(q)})", "subst")
    try:
        r = R.at_damping(L, z)
    except ControlLabError as e:
        s.step(e.message + "。", None, "result")
        return []
    s.step("代入闭环特征方程，由虚部为零解出 $\\omega_n$，再由实部为零求出 " + f"${k}$", rf"\operatorname{{Im}}\,D(s)=0\Rightarrow\omega_n,\qquad \operatorname{{Re}}\,D(s)=0\Rightarrow {k}", "derive")
    if not r:
        s.step(rf"方程没有 $\omega_n>0$、${k}>0$ 的解，根轨迹与 $\zeta={N(z)}$ 的等阻尼比线不相交，仅调节 ${k}$ 达不到该阻尼比。", None, "result")
    for c in r:
        s.step("解得", rf"\omega_n={N(c['wn'])}\ \text{{rad/s}},\quad {k}={N(c['K'])},\quad s={N(c['re'])}\pm j{N(c['im'])}", "result")
        if not c["stable"]:
            s.step(f"此时还有其他闭环极点不在左半平面，系统不稳定，该 ${k}$ 不可取。")
        elif c["ratio"] is None:
            s.step("闭环只有这一对极点" + (rf"，超调量 $\sigma\%={N(R.overshoot_of(z))}\%$。" if not has_zero else "，但闭环零点也会影响超调量，应以仿真结果为准。"))
        elif c["ratio"] >= 5 and not has_zero:
            s.step(rf"其余极点到虚轴的距离是这对极点的 {N(c['ratio'], 3)} 倍（不小于 5 倍），这对极点为主导极点，可估算 $\sigma\%\approx{N(R.overshoot_of(z))}\%$。")
        else:
            why = "闭环零点的影响不能忽略" if c["ratio"] >= 5 else f"其余极点到虚轴的最近距离是这对极点的 {N(c['ratio'], 3)} 倍，不足 5 倍"
            s.step(f"{why}，按典型二阶系统公式估算超调量误差较大，应以仿真结果为准。")
    return r


def range_tex(rg, k) -> str:
    if not rg:
        return rf"\text{{不存在使系统稳定的 }}{k}>0"
    out = []
    for q in rg:
        if math.isinf(q["hi"]):
            out.append(rf"{k}>{N(q['lo'])}")
        else:
            out.append(rf"{N(q['lo'])}<{k}<{N(q['hi'])}")
    return r"\ \text{或}\ ".join(out)


def _char_sym(L):
    a = [sp.Rational(c.numerator, c.denominator) for c in L.A]
    b = [sp.Rational(c.numerator, c.denominator) for c in L.B]
    q = max(len(a), len(b))
    a, b = [sp.Integer(0)] * (q - len(a)) + a, [sp.Integer(0)] * (q - len(b)) + b
    K = sp.Symbol("K__")
    return [x + K * y for x, y in zip(a, b)]


def _poly_sym(cs, k) -> str:
    K = sp.Symbol("K__")
    terms, n = [], len(cs) - 1
    for i, c in enumerate(cs):
        if c == 0:
            continue
        a, b = c.coeff(K, 0), c.coeff(K, 1)
        v = "" if i == n else "s" if n - i == 1 else f"s^{{{n - i}}}"
        parts = []
        if a != 0:
            parts.append(N(a, 6))
        if b != 0:
            parts.append(("" if b == 1 else "-" if b == -1 else N(b, 6)) + k)
        t = F._join(parts)
        if v:
            t = f"({t})" if len(parts) > 1 else ("" if t == "1" else "-" if t == "-1" else t)
        terms.append(t + v)
    return F._join(terms)

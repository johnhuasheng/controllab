"""Word 实验报告。公式由 LaTeX → MathML → OMML 转换为 Word 原生可编辑公式。"""
from __future__ import annotations

import base64
import io
import re
import time

import latex2mathml.converter as l2m
from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from lxml import etree

M = "http://schemas.openxmlformats.org/officeDocument/2006/math"


def _e(tag, *kids, val=None):
    x = etree.Element(f"{{{M}}}{tag}", nsmap={"m": M})
    if val is not None:
        x.set(f"{{{M}}}val", val)
    for k in kids:
        if k is not None:
            x.append(k)
    return x


def _run(text, plain=False):
    r = _e("r")
    if plain:
        r.append(_e("rPr", _e("nor")))
    t = _e("t")
    t.text = text
    t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    r.append(t)
    return r


def _wrap(tag, nodes):
    e = _e(tag)
    for n in nodes:
        e.append(n)
    return e


def _nm(el):
    return etree.QName(el).localname


UNDER = {"lim", "max", "min", "∑"}
HALF = {"(": "]", "[": ")"}
PAIR = {"(": ")", "[": "]", "{": "}", "|": "|", "‖": "‖"}
FUNC = {"sin", "cos", "tan", "arcsin", "arccos", "arctan", "sinh", "cosh", "tanh", "lg", "ln", "log", "exp", "det", "rank", "lim", "max", "min"}
THIN = "\u2009"


def _delim(b, c, nodes):
    """定界符随内容伸缩；c 为空时只有左侧，如分段函数。"""
    return _e("d", _e("dPr", _e("begChr", val=b), _e("endChr", val=c)), _wrap("e", nodes))


def _func(el) -> bool:
    """函数名，可带上下标，如 sin、sin²、lim。"""
    while _nm(el) in ("msup", "msub", "msubsup", "munder", "mover", "munderover"):
        el = el[0]
    return _nm(el) in ("mi", "mo") and (el.text or "").strip() in FUNC


def _space(width: str) -> str:
    """按宽度选用空格字符。Word 会忽略公式中普通空格的宽度。"""
    m = re.match(r"(-?[\d.]+)em$", width or "")
    w = float(m[1]) if m else 0.33
    return "" if w <= 0 else "\u2003" * round(w) if w >= 0.9 else "\u2002" if w >= 0.45 else THIN


def _half_open(ks: list) -> tuple[int, int] | None:
    """半开区间 (a, b] 或 [a, b) 的括号位置；一般的成对括号不在此处理。"""
    st = []
    for i, k in enumerate(ks):
        t = (k.text or "").strip() if _nm(k) == "mo" and k.get("stretchy") != "true" else ""
        if t in ("(", "["):
            st.append((t, i))
        elif t in (")", "]") and st:
            o, j = st.pop()
            if HALF[o] == t:
                return j, i
    return None


def conv(el) -> list:
    n = _nm(el)
    ch = list(el)
    txt = (el.text or "")
    if n in ("mi", "mn"):
        return [_run(txt, plain=len(txt) > 1 and txt.isalpha())] if txt else []
    if n == "mo":
        return [_run(txt, plain=len(txt) > 1 and txt.isalpha())] if txt and txt not in ("\u2061", "\u2062") else []
    if n == "mtext":
        return [_run(txt.replace("\xa0", " "), plain=True)]
    if n == "mspace":
        t = _space(el.get("width"))
        return [_run(t, plain=True)] if t else []
    if n in ("mrow", "math", "mstyle", "mpadded", "semantics", "mphantom"):
        ks = [k for k in ch if _nm(k) != "annotation"]
        # 成对的伸缩括号 → m:d
        if len(ks) >= 2 and _nm(ks[0]) == "mo" and ks[0].get("stretchy") == "true" and _nm(ks[-1]) == "mo" and ks[-1].get("stretchy") == "true":
            b, c = (ks[0].text or "").strip(), (ks[-1].text or "").strip()
            inner = [y for k in ks[1:-1] for y in conv(k)]
            return [_e("d", _e("dPr", _e("begChr", val=b), _e("endChr", val=c)), _wrap("e", inner))]
        return seq(ks)
    if n == "mfrac":
        return [_e("f", _wrap("num", conv(ch[0])), _wrap("den", conv(ch[1])))]
    if n == "msqrt":
        return [_e("rad", _e("radPr", _e("degHide", val="1")), _e("deg"), _wrap("e", seq(ch)))]
    if n == "mroot":
        return [_e("rad", _wrap("deg", conv(ch[1])), _wrap("e", conv(ch[0])))]
    if n == "msup":
        return [_e("sSup", _wrap("e", conv(ch[0])), _wrap("sup", conv(ch[1])))]
    if n == "msub" and (ch[0].text or "").strip() in UNDER:
        return [_e("limLow", _wrap("e", conv(ch[0])), _wrap("lim", conv(ch[1])))]
    if n == "msubsup" and (ch[0].text or "").strip() == "∑":
        return [_e("limUpp", _e("e", _e("limLow", _wrap("e", conv(ch[0])), _wrap("lim", conv(ch[1])))), _wrap("lim", conv(ch[2])))]
    if n == "msub":
        return [_e("sSub", _wrap("e", conv(ch[0])), _wrap("sub", conv(ch[1])))]
    if n == "msubsup":
        return [_e("sSubSup", _wrap("e", conv(ch[0])), _wrap("sub", conv(ch[1])), _wrap("sup", conv(ch[2])))]
    if n == "munder":
        return [_e("limLow", _wrap("e", conv(ch[0])), _wrap("lim", conv(ch[1])))]
    if n == "mover":
        a = (ch[1].text or "").strip()
        acc = {"˙": "\u0307", ".": "\u0307", "¨": "\u0308", "^": "\u0302", "¯": "\u0305", "→": "\u20d7"}.get(a)
        if acc:
            return [_e("acc", _e("accPr", _e("chr", val=acc)), _wrap("e", conv(ch[0])))]
        return [_e("limUpp", _wrap("e", conv(ch[0])), _wrap("lim", conv(ch[1])))]
    if n == "munderover":
        return [_e("limUpp", _e("e", _e("limLow", _wrap("e", conv(ch[0])), _wrap("lim", conv(ch[1])))), _wrap("lim", conv(ch[2])))]
    if n == "mtable":
        m = _e("m")
        rows = [list(r) for r in ch]
        w = max((len(r) for r in rows), default=1)
        for r in rows:
            mr = _e("mr")
            for i in range(w):
                mr.append(_wrap("e", conv(r[i]) if i < len(r) else []))
            m.append(mr)
        return [m]
    if n == "mtd":
        return seq(ch)
    if n == "mfenced":
        return [_e("d", _e("dPr", _e("begChr", val=el.get("open", "(")), _e("endChr", val=el.get("close", ")"))), _wrap("e", seq(ch)))]
    return seq(ch) if ch else ([_run(txt)] if txt else [])


def seq(ks) -> list:
    """处理未被 mrow 包裹的 \\left…\\right 括号。"""
    h = _half_open(ks)
    if h:
        i, j = h
        return seq(ks[:i]) + [_e("d", _e("dPr", _e("begChr", val=ks[i].text.strip()), _e("endChr", val=ks[j].text.strip())), _wrap("e", seq(ks[i + 1:j])))] + seq(ks[j + 1:])
    out, stack = [], []
    skip = 0
    for i, k in enumerate(ks):
        if skip:
            skip -= 1
            continue
        nx = ks[i + 1] if i + 1 < len(ks) else None
        # 矩阵两侧的括号没有伸缩标记，需要识别后配对
        if nx is not None and _nm(nx) == "mtable" and _nm(k) == "mo" and k.get("stretchy") != "true" and i + 2 < len(ks):
            b = (k.text or "").strip()
            if b in PAIR and _nm(ks[i + 2]) == "mo" and (ks[i + 2].text or "").strip() == PAIR[b]:
                out.append(_delim(b, PAIR[b], conv(nx)))
                skip = 2
                continue
        if _func(k):
            if i and _nm(ks[i - 1]) not in ("mo", "mspace", "mtext"):
                out.append(_run(THIN, plain=True))
            out += conv(k)
            if nx is not None and (_nm(nx) not in ("mo", "mspace", "mtext") or _func(nx)):
                out.append(_run(THIN, plain=True))
            continue
        st = _nm(k) == "mo" and k.get("stretchy") == "true"
        form = k.get("form") if st else None
        if st and form == "prefix":
            stack.append(((k.text or "").strip(), out))
            out = []
        elif st and form == "postfix" and stack:
            b, up = stack.pop()
            up.append(_e("d", _e("dPr", _e("begChr", val=b), _e("endChr", val=(k.text or "").strip())), _wrap("e", out)))
            out = up
        else:
            out += conv(k)
    while stack:
        b, up = stack.pop()
        if b and any(_nm(x) == "m" for x in out):
            up.append(_delim(b, "", out))
        else:
            up += [_run(b)] + out if b else out
        out = up
    return out


def omml(latex: str):
    s = latex.replace(r"\lg", r"\operatorname{lg}").replace(r"\dfrac", r"\frac").replace(r"\varnothing", r"\emptyset").replace(r"\mathscr", r"\mathcal")
    # 成对的竖线转为定界符，否则部分文字处理软件会把它当作“或”运算符
    s = re.sub(r"(?<!\\left)(?<!\\right)(?<!\\)\|([^|]+)\|(?!_)", lambda m: rf"\left|{m[1]}\right|" if m[1].count("{") == m[1].count("}") and r"\left" not in m[1] and r"\right" not in m[1] else m[0], s)
    root = etree.fromstring(l2m.convert(s).encode())
    e = _e("oMath")
    for k in conv(root):
        e.append(k)
    return e


def _font(run, size=None, bold=None, color=None):
    run.font.name = "Times New Roman"
    run._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "宋体")
    if size:
        run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color:
        run.font.color.rgb = RGBColor(*color)
    return run


def rich(p, text: str, size=10.5, bold=False):
    """含 $公式$ 与 **加粗** 的段落。"""
    for part in re.split(r"(\$[^$]+\$|\*\*[^*]+\*\*)", text):
        if not part:
            continue
        if part.startswith("$"):
            p._p.append(omml(part[1:-1]))
        elif part.startswith("**"):
            _font(p.add_run(part[2:-2]), size, True)
        else:
            _font(p.add_run(part), size, bold)
    return p


def _table(doc, head, rows):
    t = doc.add_table(rows=0, cols=max(len(r) for r in ([head] if head else []) + rows))
    t.style = "Table Grid"
    data = ([head] if head else []) + rows
    for i, r in enumerate(data):
        row = t.add_row()
        pr = row._tr.get_or_add_trPr()
        pr.append(OxmlElement("w:cantSplit"))
        if head and i == 0:
            pr.append(OxmlElement("w:tblHeader"))
        for j, c in enumerate(row.cells):
            c.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            f = p.paragraph_format
            f.space_before = f.space_after = Pt(2)
            # 一页放得下的表格不跨页；很长的表格只保证表头不与首行分开
            f.keep_with_next = i < len(data) - 1 if len(data) <= 25 else i == 0
            if j < len(r):
                rich(p, str(r[j]), 9.5, bold=bool(head) and i == 0)
    doc.add_paragraph().paragraph_format.space_after = Pt(0)


def _titles(ts: list[str]) -> list[str]:
    """小节统一编号为 1. 2. 3.，避免与报告的大标题“一、二、”混淆；多问的例题每一问重新编号，根轨迹的“法则 n”保持原样。"""
    sp = [re.match(r"(（\d+）[^　]*　)?(?:[一二三四五六七八九十]+、|\d+\.)?\s*(.*)", t, re.S).groups(default="") for t in ts]
    out, n = [], {}
    for pre, t in sp:
        if any(q == pre and x.startswith("法则") for q, x in sp):
            out.append(pre + t)
        else:
            n[pre] = n.get(pre, 0) + 1
            out.append(f"{pre}{n[pre]}. {t}")
    return out


def build(body: dict) -> bytes:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    sec.left_margin = sec.right_margin = Cm(2.5)
    sec.top_margin = sec.bottom_margin = Cm(2.3)
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Times New Roman", Pt(10.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), "宋体")
    for lv, sz in ((1, 14), (2, 12)):
        h = doc.styles[f"Heading {lv}"]
        h.font.name, h.font.size, h.font.bold = "Times New Roman", Pt(sz), True
        h.font.color.rgb = RGBColor(0, 0, 0)
        h.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "黑体")
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _font(p.add_run(body.get("title") or "自动控制原理实验报告"), 18, True)
    info = [("实验项目", body.get("project", "")), ("姓　　名", body.get("author", "")), ("学　　号", body.get("student_id", "")), ("班　　级", body.get("class_name", "")),
            ("日　　期", body.get("date") or time.strftime("%Y-%m-%d"))]
    t = doc.add_table(rows=0, cols=2)
    t.style = "Table Grid"
    for a, b in info:
        c = t.add_row().cells
        c[0].width, c[1].width = Cm(3.5), Cm(12.5)
        _font(c[0].paragraphs[0].add_run(a), 10.5, True)
        _font(c[1].paragraphs[0].add_run(str(b)), 10.5)
    n = 0
    cn = "一二三四五六七八九十"

    def head(x):
        nonlocal n
        doc.add_heading(f"{cn[n]}、{x}" if n < 10 else x, 1)
        n += 1

    if body.get("purpose"):
        head("实验目的")
        for line in body["purpose"].splitlines():
            rich(doc.add_paragraph(), line)
    sol = body.get("solution") or {}
    if sol.get("statement"):
        head("题目")
        rich(doc.add_paragraph(), sol["statement"])
    if sol.get("given"):
        head("已知条件")
        for g in sol["given"]:
            rich(doc.add_paragraph(), g)
        if sol.get("asks"):
            rich(doc.add_paragraph(), "**求：**" + "；".join(sol["asks"]) + "。")
    if sol.get("formulas"):
        head("所用公式")
        for f in sol["formulas"]:
            rich(doc.add_paragraph(), f["name"] + "：$" + f["latex"] + "$" + (f"　（{f['cond']}）" if f.get("cond") else ""))
    if sol.get("sections"):
        head("分析与计算过程")
        for s, t in zip(sol["sections"], _titles([s["title"] for s in sol["sections"]])):
            doc.add_heading(re.sub(r"\$[^$]+\$", lambda m: _plain(m.group()[1:-1]), t), 2)
            for q in s["steps"]:
                if q.get("text"):
                    p = rich(doc.add_paragraph(), q["text"])
                    p.paragraph_format.keep_with_next = bool(q.get("latex") or q.get("table"))
                if q.get("latex"):
                    p = doc.add_paragraph()
                    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                    p._p.append(omml(q["latex"]))
                    p.paragraph_format.keep_with_next = bool(q.get("table"))
                if q.get("table"):
                    _table(doc, q["table"].get("head"), q["table"]["rows"])
    if body.get("metrics"):
        head("性能指标")
        _table(doc, ["指标", "数值"], [[a, b] for a, b in body["metrics"]])
    if body.get("figures"):
        head("仿真曲线")
        for i, f in enumerate(body["figures"], 1):
            raw = base64.b64decode(f["png"].split(",")[-1])
            doc.add_picture(io.BytesIO(raw), width=Cm(15.5))
            doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
            doc.paragraphs[-1].paragraph_format.keep_with_next = True
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            rich(p, f"图 {i}　{f.get('caption', '')}", 9)
    if sol.get("answer"):
        head("结论")
        for a in sol["answer"]:
            rich(doc.add_paragraph(), a)
    if body.get("notes"):
        head("实验分析与思考")
        for line in body["notes"].splitlines():
            rich(doc.add_paragraph(), line)
    if sol.get("pitfalls") and body.get("include_pitfalls", True):
        head("注意事项")
        for a in sol["pitfalls"]:
            rich(doc.add_paragraph(style="List Bullet"), a)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _plain(x: str) -> str:
    for a, b in ((r"\varphi", "φ"), (r"\zeta", "ζ"), (r"\omega", "ω"), ("_m", "m"), ("_n", "n")):
        x = x.replace(a, b)
    return x

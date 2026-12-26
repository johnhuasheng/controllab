"""Word 公式转换：极限、求和的下标写在正下方，半开区间的括号成对。"""
from lxml import etree

from app import report


def tags(t):
    return etree.tostring(report.omml(t)).decode()


def test_limits_and_intervals():
    x = tags(r"K_p=\lim_{z\to1}G(z)")
    assert "limLow" in x and "nor" in x
    assert "limUpp" in tags(r"\sum_{k=1}^{n}P_k")
    x = tags(r"[0.05,\ 1],\quad (-\infty,\ -0.39]")
    assert x.count("begChr") == 1 and 'endChr m:val="]"' in x
    assert "begChr" not in tags("G(s)=K(s+1)")


def test_sections_are_renumbered():
    import io

    from docx import Document
    s = {"title": "", "given": ["甲"], "formulas": [], "sections": [{"title": "一、描述函数", "steps": []}, {"title": "二、判断", "steps": []}], "answer": [], "pitfalls": []}
    h = [p.text for p in Document(io.BytesIO(report.build({"solution": s}))).paragraphs if p.style.name == "Heading 2"]
    assert h == ["1. 描述函数", "2. 判断"]


def test_matrix_brackets_stretch():
    x = tags(r"A=\begin{bmatrix}0&1\\-2&-3\end{bmatrix},\quad K=2")
    assert 'begChr m:val="["' in x and 'endChr m:val="]"' in x and "\u2003" in report.omml(r"a,\quad b").xpath("string()")
    assert 'begChr m:val="|"' in tags(r"\begin{vmatrix}s&-1\\2&s\end{vmatrix}")
    x = tags(r"t=\begin{cases}4,&a\\3,&b\end{cases}")
    assert 'begChr m:val="{"' in x and 'endChr m:val=""' in x


def test_function_names_are_separated():
    f = lambda t: report.omml(t).xpath("string()")
    assert f(r"20\lg K") == "20\u2009lg\u2009K"
    assert f(r"\sin(x)") == "sin(x)"


def test_titles_restart_for_each_question():
    assert report._titles(["一、甲", "乙"]) == ["1. 甲", "2. 乙"]
    assert report._titles(["（1）K=1　一、甲", "（1）K=1　二、乙", "（2）K=2　一、甲"]) == ["（1）K=1　1. 甲", "（1）K=1　2. 乙", "（2）K=2　1. 甲"]
    assert report._titles(["法则 1、2　甲", "法则 3　乙"]) == ["法则 1、2　甲", "法则 3　乙"]

import pytest

from app.core import poly as P
from app.core.errors import ControlLabError
from app.core.parser import compile_time_function, parse_poly, parse_rational
from app.core.system import System, precedence_hint

SAME = [
    ("K/[s(s+30)]", "K", "s^2+30s"),
    ("G(s)=K/[(s+1)(s+2)(s+3)]", "K", "s^3+6s^2+11s+6"),
    ("G(s)=100/(s²+10s+100)", "100", "s^2+10s+100"),
    ("2（s＋1）/（s²＋3s＋2）", "2s+2", "s^2+3s+2"),
    ("1/(0.1s+1)**2", "1", "0.01s^2+0.2s+1"),
    ("wn^2/(s^2+2ζω_n s+ωn^2)", "wn^2", "s^2+2*zeta*wn*s+wn^2"),
    ("K1K2/(Ts+1)", "K1*K2", "T*s+1"),
    ("1e-3/(2.5E2 s+1)", "0.001", "250s+1"),
    ("1/s+2+3s", "3s^2+2s+1", "s"),
    ("-s^2/(s+1)^2", "-s^2", "s^2+2s+1"),
    ("s^-1", "1", "s"),
]


@pytest.mark.parametrize("text,n,d", SAME)
def test_equivalent(text, n, d):
    r = parse_rational(text)
    a, b = parse_rational(n), parse_rational(d)
    assert (r.n.as_expr() * b.n.as_expr() * a.d.as_expr() - a.n.as_expr() * r.d.as_expr() * b.d.as_expr()).expand() == 0


@pytest.mark.parametrize("bad", [
    "", "1/(s+1", "1/s)", "1//s", "s^s", "s^1.5", "__import__('os')", "open('x')", "1;2", "s.real", "exp(-s)/(s+1)",
    "1/0", "1/(s-s)", "s^999", "lambda x: x", "sin(s)", "2j/s", "1..2", "(" * 100 + "s" + ")" * 100, "a" * 700, "1=2=3"])
def test_rejects(bad):
    with pytest.raises(ControlLabError):
        parse_rational(bad)


def test_no_false_cancellation():
    s = System.of("1/(s+1)+1/(s+1)")
    assert P.deg(s.gd) == 1
    s = System.of("(s-1)/((s-1)(s+2))")
    assert P.deg(s.gd) == 2


def test_modes_agree():
    a = System.of("K(s+2)/(s(s^2+2s+5))", K=3)
    b = System.from_spec({"mode": "coeff", "num": "K, 2K", "den": "1 2 5 0", "params": {"K": 3}})
    c = System.from_spec({"mode": "zpk", "zeros": "-2", "poles": "0, -1±2j", "gain": "K", "params": {"K": 3}})
    assert a.gn == b.gn == c.gn and a.gd == b.gd == c.gd


def test_zpk_requires_conjugates():
    with pytest.raises(ControlLabError):
        System.from_spec({"mode": "zpk", "zeros": "", "poles": "-1+2j", "gain": "1"})


def test_poly_and_hint():
    assert [str(c) for c in parse_poly("s^3+6s^2+11s+6+K=0")] == ["1", "6", "11", "K + 6"]
    assert [str(c) for c in parse_poly("1, 6, 11, 6+K")] == ["1", "6", "11", "K + 6"]
    assert precedence_hint("K/s(s+30)") and not precedence_hint("K/[s(s+30)]")


def test_multiplicity_exact():
    s = System.of("1/((s+1)^3(s^2+2s+5)^2)")
    assert sorted(m for _, m in P.roots_mult(s.gd)) == [2, 2, 3]


def test_time_function():
    import numpy as np
    t = np.linspace(0, 2, 201)
    f = compile_time_function("2sin(3t)u(t-1)+t^2/2")
    assert np.allclose(f(t), 2 * np.sin(3 * t) * (t >= 1 - 1e-12) + t**2 / 2)
    for bad in ["__import__", "t.real", "foo(t)", "sin t", "1+", "eval(t)"]:
        with pytest.raises(ControlLabError):
            compile_time_function(bad)

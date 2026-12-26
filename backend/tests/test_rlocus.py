import math

import numpy as np
import pytest

from app.core import poly as P
from app.core import rlocus as R
from app.core.system import System


def test_example2():
    r = R.analyze(System.of("K/[(s+1)(s+2)(s+3)]"))
    assert r["asymptotes"]["center"] == pytest.approx(-2)
    assert sorted(r["asymptotes"]["angles"]) == pytest.approx([-60, 60, 180])
    assert r["breakaway"][0]["re"] == pytest.approx(-2 + 1 / math.sqrt(3))
    assert r["crossings"][0]["w"] == pytest.approx(math.sqrt(11)) and r["crossings"][0]["K"] == pytest.approx(60)
    assert r["ranges"] == [{"lo": 0.0, "hi": pytest.approx(60)}]
    assert r["segments"] == [[-2.0, -1.0], [None, -3.0]]


def test_textbook_angles():
    # 胡寿松例：G=K(s+2)/(s²+2s+3) 出射角 ±144.7°，汇合点 -3.732
    r = R.analyze(System.of("K(s+2)/(s^2+2s+3)"))
    assert r["angles"][0]["angles"][0] == pytest.approx(180 + math.degrees(math.atan(math.sqrt(2))) - 90, abs=1e-6)
    assert r["breakaway"][0]["re"] == pytest.approx(-2 - math.sqrt(3)) and r["breakaway"][0]["kind"] == "汇合点"


def test_conditional_stability_range():
    r = R.analyze(System.of("K(s+1)/(s(s-1)(s^2+4s+16))"))
    lo, hi = r["ranges"][0]["lo"], r["ranges"][0]["hi"]
    assert lo == pytest.approx((59 - math.sqrt(153)) / 2) and hi == pytest.approx((59 + math.sqrt(153)) / 2)


def test_parameter_locus():
    """参数根轨迹：G=10/[s(s+a)]，等效开环 a·s/(s²+10)。"""
    s = System.of("10/(s(s+a))", a=2)
    L = R.build(s)
    assert not L.is_gain and L.A == P.poly([1, 0, 10]) and L.B == P.poly([1, 0])


@pytest.mark.parametrize("e", ["K/(s(s+4)(s^2+4s+20))", "K(s+1)/(s^2(s+9))", "K(s+3)/((s+1)(s^2+2s+2)(s+6))", "K(s-1)/((s+1)(s+2))"])
def test_branches_satisfy_equation(e):
    L = R.build(System.of(e))
    b = R.branches(L)
    A, B = P.fl(L.A), P.fl(L.B)
    for k, rs in list(zip(b["K"], b["roots"]))[::23]:
        c = np.polyadd(A, k * B)
        assert np.all(np.abs(np.polyval(c, rs)) <= 1e-7 * np.polyval(np.abs(c), np.abs(rs)))
    inside = np.abs(b["roots"][:-1]) < 2 * b["view"]
    assert np.max(np.abs(np.diff(b["roots"], axis=0))[inside]) < 0.2 * b["view"]


def test_pick_gain():
    L = R.build(System.of("K/(s(s+30))"))
    g = R.gain_at(L, complex(-15, 13.2))
    assert g["re"] == pytest.approx(-15) and g["K"] == pytest.approx(225 + g["im"] ** 2, rel=1e-6)
    assert abs(g["phase"]) == pytest.approx(180, abs=1e-3)

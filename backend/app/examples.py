"""内置经典例题。每题由若干小问组成，每问对应一个模块求解器和一份状态补丁；
解答在请求时由求解器实时计算，不保存任何写死的结果。"""
from __future__ import annotations

import copy
from functools import lru_cache

from .core.errors import ControlLabError
from .teach import engine, special
from .teach.base import merge

DEFAULT = {
    "system": {"mode": "expr", "expr": "K/[s(s+30)]", "num": "K", "den": "1, 30, 0", "zeros": "", "poles": "0, -30", "gain": "K", "h": "1", "params": {}},
    "time": {"input": "step", "amplitude": 1, "omega": 1, "band": 0.02, "duration": 0, "loop": "closed", "expr": "u(t)"},
    "rlocus": {"param": None}, "routh": {"text": "s^3+6s^2+11s+6+K", "params": {}, "free": None},
    "pid": {"c": {"kp": 1, "ki": 0, "kd": 0, "n": 100}, "opt": {"setpoint": 1, "reference": "step", "band": 0.02}},
    "comp": {"method": "lead", "pm": 45}, "lab": {"kind": "pendulum"},
}


def deep(a: dict, b: dict) -> dict:
    out = copy.deepcopy(a)
    for k, v in b.items():
        out[k] = deep(out[k], v) if isinstance(v, dict) and isinstance(out.get(k), dict) and k not in ("params", "ranges") else copy.deepcopy(v)
    return out


def S(expr, h="1", **params):
    return {"system": {"mode": "expr", "expr": expr, "h": h, "params": params}}


def P_(c, **opt):
    kp, ki, kd = c
    return {"pid": {"c": {"kp": kp, "ki": ki, "kd": kd, "n": 100}, "opt": opt}}


EX: list[dict] = []


def add(title, cat, level, module, statement, state, parts=None, compare=None, custom=None):
    i = len(EX) + 1
    if compare:
        base = state
        extra = {"time": {"compare": compare}}
        state = (lambda: deep(base(), extra)) if callable(base) else deep(base, extra)
    EX.append({"id": i, "title": title, "category": cat, "level": level, "module": module, "statement": statement, "state": state,
               "parts": parts or [("", module, {})], "custom": custom})


def cmp_(name, expr, h="1", **params):
    return {"name": name, "visible": True, "loop": "closed", "system": {"mode": "expr", "expr": expr, "h": h, "params": params}}


# ---------------------------------------------------------------- 1–5 指定例题
add("开环增益对二阶系统性能的影响", "时域分析", "基础", "time",
    "单位负反馈系统的开环传递函数为 $G(s)=\\dfrac{K}{s^2+30s}$。分别取 $K=100$ 与 $K=400$，求系统的最大超调量 $\\sigma\\%$ 及 $\\pm2\\%$ 误差带下的调节时间 $t_s$。",
    S("K/(s^2+30s)", K=400), [("（1）K=100", "time", S("K/(s^2+30s)", K=100) | {"time": {"compare": [cmp_("K=400", "K/(s^2+30s)", K=400)]}}), ("（2）K=400", "time", S("K/(s^2+30s)", K=400))],
    [cmp_("K=100", "K/(s^2+30s)", K=100)])
add("三阶系统根轨迹与稳定增益范围", "根轨迹", "基础", "rlocus",
    "单位负反馈系统 $G(s)=\\dfrac{K}{(s+1)(s+2)(s+3)}$。绘制 $K$ 由 $0\\to\\infty$ 的根轨迹，并求系统稳定的 $K$ 值范围。",
    S("K/[(s+1)(s+2)(s+3)]", K=10))
add("典型二阶系统阻尼比变化实验", "时域分析", "基础", "time",
    "典型二阶系统 $\\Phi(s)=\\dfrac{\\omega_n^2}{s^2+2\\zeta\\omega_ns+\\omega_n^2}$，$\\omega_n=5$ rad/s。比较 $\\zeta=0.3$、$1$、$2$ 时的单位阶跃响应，说明欠阻尼、临界阻尼、过阻尼的特点。",
    S("wn^2/[s(s+2*zeta*wn)]", zeta=0.3, wn=5),
    [("（1）ζ=0.3", "time", S("wn^2/[s(s+2*zeta*wn)]", zeta=0.3, wn=5)), ("（2）ζ=1", "time", S("wn^2/[s(s+2*zeta*wn)]", zeta=1, wn=5)), ("（3）ζ=2", "time", S("wn^2/[s(s+2*zeta*wn)]", zeta=2, wn=5))],
    [cmp_("ζ=1", "wn^2/[s(s+2*zeta*wn)]", zeta=1, wn=5), cmp_("ζ=2", "wn^2/[s(s+2*zeta*wn)]", zeta=2, wn=5)])
add("PID 控制直流电机调速", "PID 控制", "综合", "pid",
    "直流电机电枢电压到转速的传递函数由机理建模得到（$R=1$ Ω，$L=0.01$ H，$K_t=K_e=0.05$，$J=5\\times10^{-4}$ kg·m²，$b=10^{-4}$）。采用 PI 控制器 $K_p=0.2$、$K_i=1.5$ 跟踪 100 rad/s 转速指令，分析稳态误差与动态性能，并在 3D 实验室中观察负载扰动的影响。",
    deep(deep(S("10000/(s^2+100.2s+520)"), P_((0.2, 1.5, 0), setpoint=100, disturbance_on=True, disturbance=-4, disturbance_time=1.5, duration=3)),
         {"lab": {"kind": "motor", "ctrl": {"motor": {"mode": "pid", "kp": 0.2, "ki": 1.5, "kd": 0}}}}),
    [("（1）建模", "lab", {}), ("（2）PI 控制", "pid", {})])
add("串联超前校正设计", "系统校正", "综合", "comp",
    "单位负反馈系统 $G_0(s)=\\dfrac{K}{s(s+1)}$。要求单位斜坡输入时稳态误差 $e_{ss}\\le0.1$，截止频率 $\\omega_c\\ge4.4$ rad/s，相位裕度 $\\gamma\\ge45^\\circ$，幅值裕度 $h\\ge10$ dB。设计串联超前校正网络。",
    deep(S("1/[s(s+1)]"), {"comp": {"method": "lead", "pm": 45, "wc": 4.4, "gm_db": 10, "error_kind": "ess_ramp", "error_value": 0.1}}))
# ---------------------------------------------------------------- 传递函数
add("非单位反馈系统的闭环传递函数", "传递函数", "基础", "tf", "已知 $G(s)=\\dfrac{10}{s(s+2)}$，$H(s)=\\dfrac{1}{0.1s+1}$（负反馈），求闭环传递函数、特征方程并判断稳定性。", S("10/[s(s+2)]", "1/(0.1s+1)"))
add("零极点形式与时间常数形式的转换", "传递函数", "基础", "tf", "将 $G(s)=\\dfrac{20s+40}{s^3+7s^2+10s}$ 化为零极点形式和时间常数形式，指出根轨迹增益与开环增益。注意检查零极点对消。", S("(20s+40)/(s^3+7s^2+10s)"))
# ---------------------------------------------------------------- 时域
add("一阶系统的阶跃响应", "时域分析", "基础", "time", "单位负反馈系统 $G(s)=\\dfrac{4}{s+1}$，求单位阶跃响应、调节时间（±5%）与稳态误差。", deep(S("4/(s+1)"), {"time": {"band": 0.05}}))
add("由响应曲线反求系统参数", "时域分析", "提高", "time", "单位负反馈系统 $G(s)=\\dfrac{K}{s(Ts+1)}$ 的单位阶跃响应实测超调量为 25%，峰值时间为 0.5 s，求 $K$ 和 $T$。",
    lambda: S("K/[s(T*s+1)]", **special.inverse_kt(25, 0.5)[1]), custom=lambda: special.inverse_kt(25, 0.5)[0])
add("测速反馈改善系统阻尼", "时域分析", "提高", "time", "前向通道 $G(s)=\\dfrac{100}{s(s+4)}$，加入测速反馈 $H(s)=1+K_hs$。求使 $\\zeta=0.6$ 的 $K_h$，并比较加入前后的性能。",
    lambda: S("K/[s(s+a)]", "1+b*s", **special.velocity_feedback(100, 4, 0.6)[1]), compare=[cmp_("无测速反馈", "100/[s(s+4)]")], custom=lambda: special.velocity_feedback(100, 4, 0.6)[0])
add("斜坡输入下的响应与稳态误差", "时域分析", "基础", "time", "单位负反馈系统 $G(s)=\\dfrac{25}{s(s+6)}$，求单位斜坡输入 $r(t)=t$ 时的响应与稳态误差。", deep(S("25/[s(s+6)]"), {"time": {"input": "ramp"}}))
add("组合输入信号的稳态误差", "时域分析", "提高", "time", "单位负反馈系统 $G(s)=\\dfrac{10(s+1)}{s^2(0.1s+1)}$，输入 $r(t)=1+2t+\\dfrac{t^2}{2}$，求稳态误差。",
    deep(S("10(s+1)/[s^2(0.1s+1)]"), {"time": {"input": "custom", "expr": "1+2*t+t^2/2", "duration": 6}}), custom=lambda: special.error_combo("10(s+1)/[s^2(0.1s+1)]", (1, 2, 1)))
add("高阶系统的主导极点近似", "时域分析", "提高", "time", "闭环传递函数 $\\Phi(s)=\\dfrac{100}{(s+20)(s^2+2s+5)}$（按开环直接输入处理），判断能否用主导极点近似，并估算超调量与调节时间。", deep(S("100/[(s+20)(s^2+2s+5)]"), {"time": {"loop": "open"}}), compare=[
        {"name": "主导极点近似", "visible": True, "loop": "open", "system": {"mode": "expr", "expr": "5/(s^2+2s+5)", "h": "1", "params": {}}}])
add("闭环零点对动态性能的影响", "时域分析", "提高", "time", "单位负反馈系统 $G(s)=\\dfrac{16(0.4s+1)}{s(s+1.6)}$，求单位阶跃响应的性能指标，并与无零点系统 $\\dfrac{16}{s^2+8s+16}$ 比较。", S("16(0.4s+1)/[s(s+1.6)]"), compare=[
        {"name": "无零点", "visible": True, "loop": "open", "system": {"mode": "expr", "expr": "16/(s^2+8s+16)", "h": "1", "params": {}}}])
add("系统的单位脉冲响应", "时域分析", "基础", "time", "单位负反馈系统 $G(s)=\\dfrac{6}{s(s+5)}$，求单位脉冲响应 $g(t)$。", deep(S("6/[s(s+5)]"), {"time": {"input": "impulse"}}))
add("正弦输入的稳态响应", "频域分析", "基础", "time", "单位负反馈系统 $G(s)=\\dfrac{1}{s+1}$，输入 $r(t)=\\sin2t$，求稳态输出。", deep(S("1/(s+1)"), {"time": {"input": "sine", "omega": 2}}))
# ---------------------------------------------------------------- 劳斯
add("劳斯判据判断四阶系统稳定性", "稳定性", "基础", "routh", "特征方程 $s^4+2s^3+3s^2+4s+5=0$，用劳斯判据判断稳定性及右半平面根的个数。", {"routh": {"text": "s^4+2s^3+3s^2+4s+5", "free": None}})
add("劳斯表首列出现零元素", "稳定性", "提高", "routh", "特征方程 $s^4+2s^3+s^2+2s+1=0$，判断系统稳定性。", {"routh": {"text": "s^4+2s^3+s^2+2s+1", "free": None}})
add("劳斯表出现全零行", "稳定性", "提高", "routh", "特征方程 $s^6+2s^5+8s^4+12s^3+20s^2+16s+16=0$，判断系统稳定性，并求对称于原点的特征根。", {"routh": {"text": "s^6+2s^5+8s^4+12s^3+20s^2+16s+16", "free": None}})
add("劳斯判据求参数稳定范围", "稳定性", "基础", "routh", "单位负反馈系统 $G(s)=\\dfrac{K}{s(0.1s+1)(0.25s+1)}$，求系统稳定的 $K$ 范围及临界振荡频率。",
    deep(S("K/[s(0.1s+1)(0.25s+1)]", K=5), {"routh": {"text": "0.025s^3+0.35s^2+s+K", "free": None, "params": {"K": 5}}}))
add("两参数系统的稳定条件", "稳定性", "提高", "routh", "特征方程 $s^3+(T+1)s^2+(K+1)s+2K=0$，求参数 $K$、$T$ 应满足的稳定条件，并画出稳定域。", {"routh": {"text": "s^3+(T+1)s^2+(K+1)s+2K", "free": None, "params": {"K": 2, "T": 1}}})
# ---------------------------------------------------------------- 根轨迹
add("含零点的根轨迹与圆弧轨迹", "根轨迹", "基础", "rlocus", "单位负反馈系统 $G(s)=\\dfrac{K(s+2)}{s^2+2s+3}$，绘制根轨迹，求出射角与汇合点。", S("K(s+2)/(s^2+2s+3)", K=2))
add("复极点系统的根轨迹", "根轨迹", "提高", "rlocus", "单位负反馈系统 $G(s)=\\dfrac{K}{s(s+4)(s^2+4s+20)}$，绘制根轨迹，求分离点（含复平面分离点）、出射角及稳定范围。", S("K/[s(s+4)(s^2+4s+20)]", K=64))
add("条件稳定系统的根轨迹", "根轨迹", "提高", "rlocus", "单位负反馈系统 $G(s)=\\dfrac{K(s+1)}{s(s-1)(s^2+4s+16)}$，绘制根轨迹并求稳定的 $K$ 范围。", S("K(s+1)/[s(s-1)(s^2+4s+16)]", K=30))
add("参数根轨迹", "根轨迹", "提高", "rlocus", "单位负反馈系统 $G(s)=\\dfrac{10}{s(s+a)}$，绘制参数 $a$ 由 $0\\to\\infty$ 变化时的根轨迹。", S("10/[s(s+a)]", a=2))
# ---------------------------------------------------------------- 频域
add("伯德图绘制与稳定裕度", "频域分析", "基础", "bode", "单位负反馈系统 $G(s)=\\dfrac{10}{s(0.5s+1)(0.1s+1)}$，绘制伯德图，求 $\\omega_c$、$\\gamma$、$h$ 并判断稳定性。", S("10/[s(0.5s+1)(0.1s+1)]"))
add("含振荡环节的伯德图", "频域分析", "提高", "bode", "开环传递函数 $G(s)=\\dfrac{4(0.5s+1)}{s(2s+1)(0.0156s^2+0.05s+1)}$，绘制伯德图，注意振荡环节的谐振峰修正，并求稳定裕度。", S("4(0.5s+1)/[s(2s+1)(0.0156s^2+0.05s+1)]"))
add("由渐近幅频特性求传递函数", "频域分析", "提高", "bode", "最小相位系统的渐近幅频特性：低频段斜率 $-20$ dB/dec，过点（1 rad/s，40 dB）；转折频率 2、10、100 rad/s 处斜率依次变为 $-40$、$-20$、$-40$ dB/dec。求开环传递函数及相位裕度。",
    lambda: S(special.bode_identify(1, 40, [(2, -20), (10, 20), (100, -20)], 1)[1].replace("^1", "")), custom=lambda: special.bode_identify(1, 40, [(2, -20), (10, 20), (100, -20)], 1)[0])
add("奈奎斯特判据：含积分环节", "频域分析", "提高", "nyquist", "单位负反馈系统 $G(s)=\\dfrac{K}{s(s+1)(s+2)}$，$K=10$，用奈奎斯特判据判断闭环稳定性。", S("K/[s(s+1)(s+2)]", K=10))
add("奈奎斯特判据：开环不稳定系统", "频域分析", "提高", "nyquist", "单位负反馈系统 $G(s)=\\dfrac{10(s+3)}{s(s-1)}$，用奈奎斯特判据判断闭环稳定性。", S("10(s+3)/[s(s-1)]"))
# ---------------------------------------------------------------- 校正
add("串联滞后校正设计", "系统校正", "综合", "comp", "单位负反馈系统 $G_0(s)=\\dfrac{K}{s(0.1s+1)(0.2s+1)}$，要求 $K_v\\ge30$，$\\gamma\\ge40^\\circ$，$h\\ge10$ dB，$\\omega_c\\ge2.3$ rad/s，设计串联滞后校正。",
    deep(S("1/[s(0.1s+1)(0.2s+1)]"), {"comp": {"method": "lag", "pm": 40, "wc": 2.3, "gm_db": 10, "error_kind": "Kv", "error_value": 30}}))
add("串联滞后-超前校正设计", "系统校正", "综合", "comp", "未校正系统 $G_0(s)=\\dfrac{K}{s(\\frac{s}{6}+1)(\\frac{s}{2}+1)}$，要求 $K_v\\ge180$，$\\gamma\\ge45^\\circ$，$\\omega_c\\ge3.5$ rad/s，设计滞后-超前校正。",
    deep(S("1/[s(s/6+1)(s/2+1)]"), {"comp": {"method": "laglead", "pm": 45, "wc": 3.5, "gm_db": 0, "error_kind": "Kv", "error_value": 180}}))
# ---------------------------------------------------------------- PID / 实验
add("比例控制与比例积分控制的静差", "PID 控制", "基础", "pid", "对象 $G_p(s)=\\dfrac{1}{(s+1)(s+2)}$。分别采用 P 控制（$K_p=8$）与 PI 控制（$K_p=8$，$K_i=6$），比较阶跃给定下的稳态误差。",
    deep(deep(S("1/[(s+1)(s+2)]"), P_((8, 6, 0))), {"pid": {"schemes": [{"name": "P 控制", "visible": True, "c": {"kp": 8, "ki": 0, "kd": 0, "n": 100}}]}}),
    [("（1）P 控制", "pid", P_((8, 0, 0))), ("（2）PI 控制", "pid", P_((8, 6, 0)))])
add("用响应曲线法整定 PID", "PID 控制", "提高", "pid", "对象 $G_p(s)=\\dfrac{2}{(s+1)(2s+1)(0.5s+1)}$。由开环单位阶跃响应用切线法求等效的 $K$、$T$、$L$，按齐格勒-尼科尔斯公式整定 PID 参数，并分析闭环性能。",
    S("2/((s+1)(2s+1)(0.5s+1))") | {"pid": {"type": "PID", "tune": "rc", "c": {"kp": 3.323, "ki": 2.136, "kd": 1.293, "n": 100}, "opt": {"band": 0.05}}})
add("用临界比例度法整定 PID", "PID 控制", "提高", "pid", "对象 $G_p(s)=\\dfrac{1}{s(s+1)(s+5)}$。用临界比例度法求 $K_u$、$T_u$，整定 PID 参数，并分析闭环性能。",
    S("1/(s(s+1)(s+5))") | {"pid": {"type": "PID", "tune": "zn", "c": {"kp": 18.0, "ki": 12.81, "kd": 6.322, "n": 100}, "opt": {"band": 0.05}}})
add("执行器饱和与积分抗饱和", "PID 控制", "提高", "pid", "对象 $G_p(s)=\\dfrac{1}{s+1}$，PI 控制 $K_p=2$、$K_i=3$，执行器限幅 $\\pm1.2$。分析积分饱和现象及反算法抗饱和的效果。",
    deep(S("1/(s+1)"), P_((2, 3, 0), saturation_on=True, umax=1.2, umin=-1.2, antiwindup="back", duration=8)),
    [("（1）无抗饱和", "pid", {"pid": {"opt": {"antiwindup": "none"}}}), ("（2）反算法抗饱和", "pid", {})])
add("一级倒立摆的 LQR 稳定控制", "物理实验", "综合", "lab", "小车质量 1 kg，摆杆质量 0.2 kg，半杆长 0.5 m。建立倒立摆模型，在竖直位置线性化，用状态反馈使其稳定，并在 3D 场景中施加扰动验证。", {"lab": {"kind": "pendulum"}})
add("水箱液位的 PI 控制", "物理实验", "综合", "lab", "水箱截面积 0.5 m²，出水口面积 0.004 m²，工作点液位 1 m。建立液位模型并线性化，用 PI 控制保持液位，分析闭环极点。",
    {"lab": {"kind": "tank", "ctrl": {"tank": {"mode": "pid", "kp": 20, "ki": 0.6, "kd": 0}}}})

# ---------------------------------------------------------------- 状态空间
def SS(A, B, C, **kw):
    return {"ss": {"A": A, "B": B, "C": C, "D": "0", "x0": ", ".join(["0"] * len(C.split(","))), "feedback": False, "observer": False, "input": "step", "r": 1, "duration": 0} | kw}


add("能控性、能观性与状态转移矩阵", "状态空间", "基础", "ss", "系统 $\\dot x=\\begin{bmatrix}0&1\\\\-2&-3\\end{bmatrix}x+\\begin{bmatrix}0\\\\1\\end{bmatrix}u$，$y=\\begin{bmatrix}1&0\\end{bmatrix}x$，$x(0)=\\begin{bmatrix}1\\\\0\\end{bmatrix}$。判断稳定性、能控性和能观性，求传递函数、状态转移矩阵与零输入响应。",
    SS("0, 1; -2, -3", "0; 1", "1, 0", x0="1, 0", input="zero"))
add("零极点对消与不能观模态", "状态空间", "提高", "ss", "系统 $A=\\begin{bmatrix}0&1&0\\\\0&0&1\\\\-6&-11&-6\\end{bmatrix}$，$B=\\begin{bmatrix}0\\\\0\\\\1\\end{bmatrix}$，$C=\\begin{bmatrix}1&1&0\\end{bmatrix}$。判断能控性与能观性，并说明传递函数阶次降低的原因。",
    SS("0, 1, 0; 0, 0, 1; -6, -11, -6", "0; 0; 1", "1, 1, 0"))
add("状态反馈极点配置", "状态空间", "提高", "ss", "对象 $G(s)=\\dfrac{10}{s(s+1)(s+2)}$ 取能控标准型实现，设计状态反馈 $u=-Kx+N_rr$，使闭环极点为 $-2$、$-1\\pm j$，且阶跃输入无稳态误差。",
    SS("0, 1, 0; 0, 0, 1; 0, -2, -3", "0; 0; 1", "10, 0, 0", feedback=True, poles="-2, -1±1j"))
add("带全维观测器的状态反馈", "状态空间", "综合", "ss", "双积分对象 $\\ddot y=u$，仅输出可测。设计状态反馈使闭环极点为 $-2\\pm j2$，并设计全维观测器，极点取 $-8$、$-8$。",
    SS("0, 1; 0, 0", "0; 1", "1, 0", feedback=True, observer=True, poles="-2±2j", opoles="-8, -8", x0="0.5, 0"))

# ---------------------------------------------------------------- 离散系统
def DZ(T, **kw):
    return {"dz": {"source": "plant", "hold": "zoh", "T": T, "input": "step", "amplitude": 1, "N": 0, "compare": True} | kw}


add("带零阶保持器的采样系统", "离散系统", "基础", "dz", "单位反馈采样系统，$G(s)=\\dfrac{K}{s(s+1)}$，采用零阶保持器，$T=1$ s，$K=1$。求 $G(z)$、$\\Phi(z)$，判断稳定性，求 $K$ 的稳定范围，并画出单位阶跃响应。",
    S("K/(s(s+1))", K=1) | DZ(1))
add("无保持器的采样系统与斜坡误差", "离散系统", "基础", "dz", "单位反馈采样系统，误差采样后不经保持器直接作用于 $G(s)=\\dfrac{K}{s(0.1s+1)}$，$T=0.1$ s，$K=5$。求 $G(z)$、$K$ 的稳定范围和单位斜坡输入下的稳态误差。",
    S("K/(s(0.1s+1))", K=5) | DZ(0.1, hold="none", input="ramp"))
add("采样周期对稳定性的影响", "离散系统", "提高", "dz", "$G(s)=\\dfrac{10}{s(s+2)}$，单位反馈，零阶保持器，$T=0.5$ s。连续系统稳定，判断采样系统是否稳定，并说明采样周期应小于多少。",
    S("10/(s(s+2))") | DZ(0.5))
add("由脉冲传递函数用朱利判据判稳", "离散系统", "提高", "dz", "单位反馈离散系统 $G(z)=\\dfrac{K(z+0.5)}{z(z-1)(z-0.4)}$，$T=0.1$ s，$K=0.3$。用 $w$ 变换与朱利判据判断稳定性，求 $K$ 的稳定范围和阶跃响应的前几个采样值。",
    DZ(0.1, source="gz", gz="K(z+0.5)/(z(z-1)(z-0.4))", params={"K": 0.3}))

# ---------------------------------------------------------------- 信号流图
def SFG(edges, src, dst, defs="", **params):
    return {"sfg": {"edges": [dict(zip("abg", e.split(","))) for e in edges.split()], "src": src, "dst": dst, "defs": defs, "params": params}}


add("梅森公式：多回路反馈系统", "信号流图", "基础", "sfg", "信号流图的主通路为 $R\\to E\\to x_1\\to x_2\\to C$，增益依次为 $1$、$G_1$、$G_2$、$G_3$。反馈支路有 $x_2\\to E$（$-H_1$）、$C\\to x_1$（$-H_2$）、$C\\to E$（$-1$）。用梅森公式求 $C/R$。",
    SFG("R,E,1 E,x1,G1 x1,x2,G2 x2,C,G3 x2,E,-H1 C,x1,-H2 C,E,-1", "R", "C"))
add("梅森公式：互不接触回路", "信号流图", "提高", "sfg", "主通路 $R\\to x_1\\to x_2\\to x_3\\to x_4\\to x_5\\to C$ 的增益依次为 $1$、$G_1$、$G_2$、$G_3$、$G_4$、$1$，另有支路 $x_1\\to x_3$（$G_5$）。反馈支路有 $x_2\\to x_1$（$-H_1$）、$x_4\\to x_3$（$-H_2$）、$x_5\\to x_4$（$-H_3$）。求 $C/R$。",
    SFG("R,x1,1 x1,x2,G1 x2,x3,G2 x3,x4,G3 x4,x5,G4 x5,C,1 x1,x3,G5 x2,x1,-H1 x4,x3,-H2 x5,x4,-H3", "R", "C"))
add("由信号流图求传递函数并仿真", "信号流图", "综合", "sfg", "单位反馈系统带顺馈支路，$G_1=4$，$G_2=\\dfrac{2}{s(s+3)}$，顺馈环节 $G_3=\\dfrac{0.5s}{0.05s+1}$ 由 $R$ 直接加到 $G_2$ 的输入端。用梅森公式求 $C(s)/R(s)$，并画出阶跃响应。",
    SFG("R,E,1 E,x1,G1 R,x1,G3 x1,C,G2 C,E,-1", "R", "C", "G1 = 4; G2 = 2/(s(s+3)); G3 = 0.5s/(0.05s+1)"))

# ---------------------------------------------------------------- 非线性系统
def NLS(kind, M=1, h=0, k=1, r=1, **kw):
    return {"nl": {"kind": kind, "M": M, "h": h or 0.2, "k": k, "r": r, "y0": 0, "duration": 0, "starts": [], "view": "df"} | kw}


add("描述函数法求继电系统的自激振荡", "非线性系统", "基础", "nl", "单位反馈系统的前向通路由理想继电环节（$M=1$）和 $G(s)=\\dfrac{10}{s(s+1)(s+2)}$ 串联而成。用描述函数法判断是否产生自激振荡，求振幅和频率。",
    S("10/(s(s+1)(s+2))") | NLS("relay"))
add("带死区继电系统的两个极限环", "非线性系统", "提高", "nl", "带死区的继电环节 $M=3$，$h=1$，线性部分 $G(s)=\\dfrac{K}{s(0.5s+1)(0.1s+1)}$，$K=10$，单位反馈。求极限环的振幅和频率，并判断哪一个能稳定存在。",
    S("K/(s(0.5s+1)(0.1s+1))", K=10) | NLS("relay_dz", 3, 1, r=3))
add("饱和特性对稳定性的影响", "非线性系统", "提高", "nl", "饱和环节 $k=1$，$a=1$，线性部分 $G(s)=\\dfrac{K}{s(0.1s+1)(0.2s+1)}$，$K=20$，单位反馈。线性系统在 $K>15$ 时不稳定，分析加入饱和环节后的运动。",
    S("K/(s(0.1s+1)(0.2s+1))", K=20) | NLS("sat", h=1))
add("滞环继电系统的相平面分析", "非线性系统", "综合", "nl", "滞环继电环节 $M=1$，$h=0.2$，线性部分 $G(s)=\\dfrac{10}{s(s+1)}$，单位反馈，$r(t)=1(t)$。写出各区的相轨迹方程和开关线，画出相轨迹，并与描述函数法的结果比较。",
    S("10/(s(s+1))") | NLS("relay_hys", 1, 0.2, view="phase", starts=[[-0.5, 3], [0.1, 0]]))

LAB_CTRL = {"pendulum": {"mode": "lqr", "K": [-10, -12.29, -79.77, -18.94]}, "ballbeam": {"mode": "lqr", "K": [-10, -3.844, 3.827, 0.2801]},
            "motor": {"mode": "pid", "kp": 0.2, "ki": 1.5, "kd": 0}, "msd": {"mode": "force", "kp": 60, "ki": 60, "kd": 10}, "tank": {"mode": "pid", "kp": 20, "ki": 0.6, "kd": 0}}


def _state(e) -> dict:
    return e["state"]() if callable(e["state"]) else e["state"]


def catalog() -> list[dict]:
    out = []
    for e in EX:
        out.append({k: e[k] for k in ("id", "title", "category", "level", "module", "statement")} | {"state": _state(e), "figures": [m for _, m, _ in e["parts"]]})
    return out


@lru_cache(maxsize=64)
def solution(eid: int) -> dict:
    e = next((x for x in EX if x["id"] == eid), None)
    if e is None:
        raise ControlLabError("没有这道例题")
    if e["custom"]:
        d = e["custom"]()
        return merge(f"例题 {eid}　{e['title']}", e["statement"], [("", d)])
    base = deep(deep(DEFAULT, {"lab": {"ctrl": LAB_CTRL}}), _state(e))
    parts = []
    for head, m, patch in e["parts"]:
        d = engine.solve(m, deep(base, patch))
        for f in d["figures"]:
            f["patch"] = patch
        parts.append((head, d))
    return merge(f"例题 {eid}　{e['title']}", e["statement"], parts)

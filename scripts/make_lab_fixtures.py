"""生成 3D 实验室物理引擎的参考解（SciPy DOP853），供 frontend/src/lab/engine.test.ts 校验。

用法：在 backend 目录执行 .venv/Scripts/python ../scripts/make_lab_fixtures.py
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core import lab  # noqa: E402

K = [-10, -12.29, -79.77, -18.94]
CASES = [
    ("pendulum", {}, [0, 0, 0.3, 0], "zero", lambda t, x: 0.0, 3),
    ("pendulum", {"l": 0.7, "m": 0.4, "b": 0.5}, [0.2, 0, 2.5, 1], "sin", lambda t, x: 5 * math.sin(3 * t), 4),
    ("motor", {}, [0, 0], "const", lambda t, x: 12.0, 1),
    ("msd", {}, [0.5, -1], "sin", lambda t, x: 5 * math.sin(3 * t), 6),
    ("tank", {}, [0.4], "const", lambda t, x: 12.0, 200),
    ("ballbeam", {}, [0.2, 0, 0.05, 0], "small", lambda t, x: 0.1 * math.sin(3 * t), 2),
]
out = []
for kind, p, x0, u, f, T in CASES:
    t, y = lab.reference(kind, p, x0, f, T, 11)
    out.append({"kind": kind, "params": p, "x0": x0, "u": u, "t": t.tolist(), "x": y.T.tolist()})
(ROOT / "frontend/src/lab/fixtures.json").write_text(json.dumps(out, indent=1), encoding="utf-8")
print("已写入", len(out), "组参考解")

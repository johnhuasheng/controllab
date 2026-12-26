# 架构

```
浏览器 (React)  ──JSON──  FastAPI (127.0.0.1)  ──  数值内核 / 教学求解 / 报告 / SQLite
     └─ 3D 实验室：前端 RK4 实时积分
```

FastAPI 同时托管 `frontend/dist`，因此运行时只有一个进程、一个端口，不需要 Node.js。

## 后端 `backend/app`

| 位置 | 职责 |
| --- | --- |
| `core/parser.py` | 自写的词法和递归下降解析器。只识别数字、符号和运算，**不使用 eval/sympify** |
| `core/poly.py` | 有理系数多项式、重根识别、求根与牛顿修正 |
| `core/system.py` | 输入规格转为 `System`（开环、闭环、零极点、公式） |
| `core/timeresp.py` | 时域响应与指标，由部分分式得到解析响应 |
| `core/rlocus.py` `freq.py` `routh.py` | 根轨迹；伯德与奈奎斯特；劳斯表与参数范围 |
| `core/pid.py` `compensator.py` | 含饱和、噪声、抗积分饱和的闭环仿真与整定；串联校正 |
| `core/ss.py` `dz.py` | 状态空间；离散系统 |
| `core/sfg.py` `nl.py` | 信号流图与梅森公式；描述函数、相平面与非线性仿真 |
| `core/lab.py` | 3D 对象的线性化与 LQR，SciPy 参考模型 |
| `teach/*` | 教学模式。每个模块返回步骤列表，数值取自 `core`，不重复计算 |
| `examples.py` | 53 道例题，解答由 `teach` 现场求解 |
| `report.py` | Word 报告，LaTeX 转为 Word 原生公式 |
| `db.py` | SQLite：项目、自动保存、历史快照、收藏 |
| `launcher.py`（上一级） | 端口选择、单实例（数据目录文件锁）、打开浏览器、日志 |

约定：API 中无穷大写作 `"inf"`，NaN 写作 `null`。可预期的输入错误返回 422 和中文说明。中间件只接受本机 Host 与 Origin。

## 前端 `frontend/src`

| 位置 | 职责 |
| --- | --- |
| `store/project.ts` | 项目状态，撤销重做，外部数据校验 `sanitize()` |
| `store/ui.ts` | 主题、布局、缩放，保存在 localStorage |
| `modules/*` | 每个功能一个文件，`Frame` 提供统一布局 |
| `components/Plot.tsx` | Plotly 封装；`charts` 登记当前图表供导出与报告使用 |
| `components/Solution.tsx` | 教学步骤 |
| `lab/engine.ts` | 物理模型、RK4（步长 0.5 ms）和控制器 |
| `lab/scenes.ts` | Three.js 场景，只读取引擎状态，不含动画脚本 |
| `lib/export.ts` | PNG、SVG、PDF、CSV 导出 |

字体、公式、图标全部随软件打包，没有 CDN 引用。

## 关键决定

- **理论值与仿真值分开**：二阶欠阻尼公式只用于无零点的标准二阶系统，其余返回“不适用”。
- **精确有理数**：系数以分数保存，临界增益等结果不受浮点误差影响。
- **3D 在前端积分**：避免网络往返，`fixtures.json` 用 SciPy DOP853 的结果校验。
- **便携包**：使用 NuGet 上的官方 Python，加上解压后的 Windows wheel，用户端不执行 pip。

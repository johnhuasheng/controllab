# ControlLab 开发约定

自动控制原理仿真与教学软件，本机离线运行。进度见 PROGRESS.md，结构见 ARCHITECTURE.md，用户原始需求见 docs/原始需求.md。

项目经过、用户要求、待办和注意事项：

@docs/交接说明.md

## 命令（Windows，在工程根目录执行）

- 准备开发环境：`scripts\dev_setup.bat /q`（首次，需联网）
- 启动软件：`.\start.bat`；测试实例：设置 `CONTROLLAB_DATA` 为临时目录后 `backend\.venv\Scripts\python backend\launcher.py --no-browser --port 18700`
- 后端测试：`cd backend`，`.venv\Scripts\python -m pytest -q -n 4`
- 前端：`cd frontend`，`npm run build`（含类型检查），`npm test`；热更新用 `npm run dev`（后端需在 18650 运行）
- 端到端：先启动测试实例，设置 `URL_=http://127.0.0.1:18700/`，再 `node frontend\e2e\check.mjs`（只测主流程加 `flow`）。**会写入数据，不要对用户正在使用的实例运行**
- 截图：`node frontend\e2e\shots.mjs 输出目录 宽 高 light|dark sim|teach 模块…`，同样用 `URL_` 指定地址
- 便携包：`backend\.venv\Scripts\python scripts\build_portable.py 输出目录`（仅在用户要分享给别人时需要）

Linux/macOS 上把 `.venv\Scripts\python` 换成 `.venv/bin/python`。

## 必须遵守

- 禁止对用户输入使用 eval、exec、sympify；统一走 `core/parser.py`。
- 不用随机数或预设曲线代替计算。PID 噪声是用户主动开启的可重复仿真输入，不属于此列。
- 理论近似与仿真结果分开显示，公式不适用时写“不适用”。
- 教学步骤的数值必须来自 `core`。改动内核后，对照解析解补测试。
- 改动 `lab/engine.ts` 的方程时，同步 `core/lab.py`，并重新运行 `scripts/make_lab_fixtures.py`。
- 界面文案为简体中文，坐标轴带单位。不引用 CDN。
- `.bat` 保持 CRLF 且只含 ASCII，中文提示放在 `scripts/msg_*.txt`。
- 运行依赖写入 `requirements.txt`，仅测试使用的写入 `requirements-dev.txt`。

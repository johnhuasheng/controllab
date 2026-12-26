"""ControlLab 启动器：选择端口、启动本机服务、打开浏览器。

由 start.bat 调用，也可以直接运行：python backend/launcher.py [--no-browser] [--port 18650]
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from logging.handlers import RotatingFileHandler
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))  # 访问本机时忽略系统代理


PORT = 18650  # 避开 8000、8080、8765 等其他本机软件常用的端口


def data_dir() -> Path:
    """优先使用软件目录下的 data；目录不可写时（如放在 Program Files）改用用户目录。"""
    if os.environ.get("CONTROLLAB_DATA"):
        return Path(os.environ["CONTROLLAB_DATA"])
    d = ROOT / "data"
    try:
        d.mkdir(exist_ok=True)
        t = d / ".write_test"
        t.write_text("ok")
        t.unlink()
        return d
    except OSError:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home()) / "ControlLab" / "data"


def running(port: int) -> str | None:
    """端口上正在运行的 ControlLab 版本号；没有则为 None。"""
    try:
        with OPENER.open(f"http://127.0.0.1:{port}/api/health", timeout=1) as r:
            d = json.load(r)
            return d["version"] if d.get("app") == "ControlLab" else None
    except Exception:
        return None


def log_console_close(log: logging.Logger) -> None:
    """Windows 上关闭窗口、注销、关机会直接结束进程，在系统回调里先记下原因。"""
    if sys.platform != "win32":
        return
    import ctypes
    names = {0: "按下 Ctrl+C", 1: "按下 Ctrl+Break", 2: "启动窗口被关闭", 5: "用户注销", 6: "系统关机"}

    @ctypes.WINFUNCTYPE(ctypes.c_int, ctypes.c_uint)
    def handler(ev):
        log.info("退出原因：%s", names.get(ev, ev))
        return 0  # 继续交给默认处理

    log_console_close.keep = handler  # 防止回调被回收
    ctypes.windll.kernel32.SetConsoleCtrlHandler(handler, 1)


def free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def acquire(d: Path):
    """独占数据目录：同一份数据只允许一个实例，与端口无关。成功返回需一直持有的文件对象，已被占用返回 None。

    用操作系统文件锁，进程以任何方式结束都会自动释放，不会留下失效的锁。
    """
    f = open(d / "running.lock", "a+b")
    try:
        if sys.platform == "win32":
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def open_existing(info: Path, browser: bool) -> int:
    """打开已在运行（或正在启动）的实例。"""
    for _ in range(60):
        try:
            port = int(json.loads(info.read_text("utf-8"))["port"])
        except (OSError, ValueError, KeyError):
            port = 0
        if port and running(port):
            print("ControlLab 已经在运行，正在打开浏览器。")
            if browser:
                webbrowser.open(f"http://127.0.0.1:{port}/")
            return 0
        time.sleep(0.5)
    print("另一个 ControlLab 正在使用同一数据目录，但没有响应。请先关闭它的窗口，再重新启动。")
    return 1


def main() -> int:
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    from app import __version__

    if not (ROOT / "frontend" / "dist" / "index.html").is_file():
        print("缺少界面文件 frontend/dist。若使用的是源代码，请先运行 scripts\\build.bat。")
        return 1
    d = data_dir()
    (d / "logs").mkdir(parents=True, exist_ok=True)
    info = d / "running.json"
    lock = acquire(d)
    if lock is None:
        return open_existing(info, not a.no_browser)
    info.unlink(missing_ok=True)
    port = next((p for p in range(a.port, a.port + 30) if free(p)), None)
    if port is None:
        print(f"端口 {a.port} 至 {a.port + 29} 都被占用，无法启动。")
        return 1
    info.write_text(json.dumps({"port": port}), "utf-8")
    os.environ["CONTROLLAB_DATA"] = str(d)
    h = RotatingFileHandler(d / "logs" / "controllab.log", maxBytes=1_000_000, backupCount=2, encoding="utf-8")
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s"))
    logging.basicConfig(level=logging.WARNING, handlers=[h])
    print("ControlLab 控制系统交互式仿真实验室")
    print("正在启动计算服务，首次启动可能需要十几秒……", flush=True)
    url = f"http://127.0.0.1:{port}/"
    log = logging.getLogger("controllab")
    log.setLevel(logging.INFO)
    log.info("启动 %s，端口 %s，Python %s，%s", __version__, port, sys.version.split()[0], sys.platform)
    log_console_close(log)

    def ready():
        for _ in range(240):
            if running(port):
                print(f"\n已启动：{url}\n数据目录：{d}\n使用期间请保留本窗口，关闭本窗口即退出软件。", flush=True)
                if not a.no_browser:
                    webbrowser.open(url)
                return
            time.sleep(0.5)

    threading.Thread(target=ready, daemon=True).start()
    import uvicorn

    try:
        uvicorn.run("app.main:app", host="127.0.0.1", port=port, log_config=None, access_log=False)
    except BaseException as e:
        if not isinstance(e, KeyboardInterrupt):
            log.exception("服务异常结束")
        raise
    finally:
        log.info("服务已停止")
        info.unlink(missing_ok=True)
        lock.close()
    return 0


if __name__ == "__main__":
    try:
        code = main()
    except KeyboardInterrupt:
        code = 0
    sys.exit(code)

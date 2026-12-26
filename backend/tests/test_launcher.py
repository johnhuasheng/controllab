"""启动器：同一数据目录只运行一份，且不受端口占用影响。"""
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

WIN = sys.platform == "win32"  # Windows 不能向单个子进程发送 Ctrl+C，只能直接结束
ROOT = Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not (ROOT / "frontend/dist/index.html").is_file(), reason="需要先构建前端")


def start(data, port):
    return subprocess.Popen([sys.executable, str(ROOT / "backend/launcher.py"), "--no-browser", "--port", str(port)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, encoding="utf-8", env={**os.environ, "CONTROLLAB_DATA": str(data), "PYTHONUNBUFFERED": "1"})


def wait_port(data, p, t=40):
    end = time.time() + t
    sys.path.insert(0, str(ROOT / "backend"))
    from launcher import running
    while time.time() < end and p.poll() is None:
        try:
            port = json.loads((data / "running.json").read_text())["port"]
            if running(port):
                return port
        except (OSError, ValueError):
            pass
        time.sleep(0.1)
    raise AssertionError("没有启动成功")


def stop(p):
    if p.poll() is None:
        p.terminate() if WIN else p.send_signal(signal.SIGINT)
        p.wait(15)


@pytest.fixture
def busy():
    """别的软件占用默认端口。"""
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    s.listen()
    yield s.getsockname()[1]
    s.close()


def test_second_start_reuses_when_default_port_taken(tmp_path, busy):
    a = start(tmp_path, busy)
    try:
        port = wait_port(tmp_path, a)
        assert port != busy
        b = start(tmp_path, busy)
        out = b.communicate(timeout=30)[0]
        assert b.returncode == 0 and "已经在运行" in out
        assert a.poll() is None
    finally:
        stop(a)
    if WIN:
        return
    assert not (tmp_path / "running.json").exists()
    assert re.search("启动 .*服务已停止", (tmp_path / "logs/controllab.log").read_text("utf-8"), re.S)


def test_simultaneous_start_runs_once(tmp_path, busy):
    ps = [start(tmp_path, busy) for _ in range(3)]
    try:
        end = time.time() + 40
        while sum(p.poll() is None for p in ps) > 1 and time.time() < end:
            time.sleep(0.1)
        assert sum(p.poll() is None for p in ps) == 1
        assert all(p.returncode in (None, 0) for p in ps)
    finally:
        for p in ps:
            stop(p)


def test_restart_after_kill(tmp_path, busy):
    a = start(tmp_path, busy)
    wait_port(tmp_path, a)
    a.kill()
    a.wait(10)
    b = start(tmp_path, busy)
    try:
        assert wait_port(tmp_path, b)
    finally:
        stop(b)


def test_separate_folders_run_side_by_side(tmp_path, busy):
    d1, d2 = tmp_path / "a", tmp_path / "b"
    a = start(d1, busy)
    try:
        p1 = wait_port(d1, a)
        b = start(d2, busy)
        try:
            assert wait_port(d2, b) != p1
        finally:
            stop(b)
    finally:
        stop(a)

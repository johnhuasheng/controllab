"""安装后的自检与桌面快捷方式。由 install.bat 调用。"""
import base64
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def check() -> None:
    if sys.version_info < (3, 12):
        raise RuntimeError(f"需要 Python 3.12 或更高版本，当前为 {sys.version.split()[0]}")
    from app.core.system import System
    from app.core import rlocus, timeresp as T
    s = System.from_spec({"mode": "expr", "expr": "K/[s(s+30)]", "h": "1", "params": {"K": 400}})
    m = T.analyze(*s.closed, {"input": "step", "band": 0.02})["metrics"]
    assert abs(m["overshoot"] - 2.8375) < 1e-3, m
    s = System.from_spec({"mode": "expr", "expr": "K/[(s+1)(s+2)(s+3)]", "h": "1", "params": {"K": 1}})
    assert abs(rlocus.analyze(s)["crossings"][0]["K"] - 60) < 1e-6
    from app import main, report  # noqa: F401  确认网页服务与 Word 组件可以导入
    if not (ROOT / "frontend/dist/index.html").is_file():
        raise RuntimeError("缺少界面文件 frontend/dist，请运行 scripts\\build.bat（需要 Node.js）")


def shortcut() -> None:
    q = lambda p: str(p).replace("'", "''")
    ps = (f"$w=New-Object -ComObject WScript.Shell;$s=$w.CreateShortcut([IO.Path]::Combine([Environment]::GetFolderPath('Desktop'),'ControlLab.lnk'));"
          f"$s.TargetPath='{q(ROOT / 'start.bat')}';$s.WorkingDirectory='{q(ROOT)}';$s.IconLocation='{q(ROOT / 'scripts' / 'controllab.ico')}';$s.Save();[Console]::OutputEncoding=[Text.Encoding]::UTF8;$s.FullName")
    r = subprocess.run(["powershell", "-NoProfile", "-EncodedCommand", base64.b64encode(ps.encode("utf-16-le")).decode()], check=True, capture_output=True, timeout=60)
    if not Path(r.stdout.decode("utf-8", "replace").strip().lstrip("\ufeff") or "?").is_file():
        raise RuntimeError("快捷方式没有生成")


if __name__ == "__main__":
    print("正在自检计算内核与界面文件……", flush=True)
    try:
        check()
    except Exception as e:
        print(f"自检未通过：{e}")
        sys.exit(1)
    print("自检通过。")
    if sys.platform == "win32":
        try:
            shortcut()
            print("已在桌面创建快捷方式 ControlLab。")
        except Exception:
            print("没有创建桌面快捷方式，可以直接双击 start.bat 启动。")
    print("安装完成，双击 start.bat 即可使用。")

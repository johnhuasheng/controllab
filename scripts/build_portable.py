"""制作 Windows 便携版：官方 Python（NuGet 包）+ 已解压的依赖 + 已构建的前端，解压即用、全程离线。

用法：python scripts/build_portable.py 输出目录   （需要联网、uv，以及已执行过 npm run build）
可在 Windows、Linux、macOS 上运行。
"""
import io
import shutil
import subprocess
import sys
from importlib.util import find_spec
import urllib.request
import zipfile
from pathlib import Path

for _s in (sys.stdout, sys.stderr):
    _s.reconfigure(encoding="utf-8", errors="replace")

PY = "3.13.17"
ROOT = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]).resolve()
dst = out / "ControlLab"
if dst.exists():
    sys.exit(f"{dst} 已存在，请先移走")
dst.mkdir(parents=True)

print("下载 Python", PY)
z = zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(f"https://api.nuget.org/v3-flatcontainer/python/{PY}/python.{PY}.nupkg").read()))
rt = dst / "runtime"
SKIP = ("Lib/test/", "Lib/idlelib/", "Lib/turtledemo/", "Lib/tkinter/", "Lib/lib2to3/", "include/", "libs/", "Lib/site-packages/")
for n in z.namelist():
    if n.startswith("tools/") and not n.endswith("/") and not n[6:].startswith(SKIP):
        p = rt / n[6:]
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(z.read(n))
print("安装依赖")
sp = rt / "Lib" / "site-packages"
UV = [sys.executable, "-m", "uv"] if find_spec("uv") else ["uv"]
subprocess.run([*UV, "pip", "install", "-q", "--python-platform", "x86_64-pc-windows-msvc", "--python-version", "3.13", "--only-binary", ":all:",
                "--target", str(sp), "-r", str(ROOT / "backend/requirements.txt")], check=True)
for pat in ("numpy/**/tests", "scipy/**/tests", "sympy/**/tests", "**/__pycache__"):
    for p in sorted(sp.glob(pat), reverse=True):
        if p.is_dir():
            shutil.rmtree(p)
ign = shutil.ignore_patterns("__pycache__", ".venv", ".pytest_cache", "tests", "requirements-dev.txt")
shutil.copytree(ROOT / "backend", dst / "backend", ignore=ign)
shutil.copytree(ROOT / "frontend/dist", dst / "frontend/dist")
shutil.copytree(ROOT / "docs", dst / "docs", ignore=shutil.ignore_patterns("交接说明.md", "原始需求.md"))
shutil.copytree(ROOT / "scripts", dst / "scripts", ignore=shutil.ignore_patterns("build*", "make*", "dev*", "__pycache__"))
for f in ("start.bat", "install.bat", "README.md"):
    shutil.copy2(ROOT / f, dst / f)
print("压缩")
files = [p for p in dst.rglob("*") if p.is_file()]
with zipfile.ZipFile(out / "ControlLab-Windows便携版.zip", "w", zipfile.ZIP_DEFLATED, compresslevel=9) as f:
    for p in files:
        f.write(p, p.relative_to(out))
print("完成：", len(files), "个文件，", (out / "ControlLab-Windows便携版.zip").stat().st_size // 2**20, "MB")

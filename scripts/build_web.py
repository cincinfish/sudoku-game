"""組出網頁版：把 web/ 和遊戲核心 sudoku/engine 打包到 dist/（GitHub Pages 發佈的就是這個資料夾）。

執行：python3 scripts/build_web.py
本機試玩：python3 -m http.server -d dist 8000，再開 http://localhost:8000
"""

from __future__ import annotations

import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DIST = ROOT / "dist"
WEB_FILES = ("index.html", "style.css", "app.js", "worker.js")
# Python 檔：sudoku/__init__.py、sudoku/engine/*.py，加上網頁版的橋接層
ENGINE_FILES = [ROOT / "sudoku" / "__init__.py", *sorted((ROOT / "sudoku" / "engine").glob("*.py"))]
BRIDGE = WEB / "sudoku_web.py"
FIXED_TIME = (2020, 1, 1, 0, 0, 0)  # zip 內的時間固定，內容沒變時產出的檔案也一樣


def build() -> Path:
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "py").mkdir(parents=True)
    for name in WEB_FILES:
        shutil.copy2(WEB / name, DIST / name)
    with zipfile.ZipFile(DIST / "py" / "sudoku.zip", "w", zipfile.ZIP_DEFLATED) as archive:
        for path in [*ENGINE_FILES, BRIDGE]:
            arcname = path.name if path == BRIDGE else path.relative_to(ROOT).as_posix()
            info = zipfile.ZipInfo(arcname, FIXED_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())
    (DIST / ".nojekyll").touch()  # GitHub Pages 不要用 Jekyll 處理
    return DIST


if __name__ == "__main__":
    out = build()
    files = sorted(p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file())
    print(f"已輸出到 {out}：", ", ".join(files))
    sys.exit(0)

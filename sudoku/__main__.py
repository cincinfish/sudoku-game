"""進入點：python -m sudoku"""

import sys

if sys.version_info < (3, 10):
    sys.exit(f"需要 Python 3.10 以上，目前是 {sys.version.split()[0]}")


def _enable_windows_dpi_awareness() -> None:
    if sys.platform != "win32":
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except (AttributeError, OSError):
        # Windows 8.1 以前沒有這個 API：遊戲照樣能玩，只是高解析度螢幕上字會比較糊
        pass


def main() -> int:
    try:
        import tkinter as tk
    except ImportError:
        sys.exit(
            "找不到 tkinter（Python 的視窗套件）。\n"
            "  macOS + Homebrew：brew install python-tk\n"
            "  Ubuntu／Debian：sudo apt install python3-tk\n"
            "  或改用 uv 安裝的 Python：uv run --python 3.12 python -m sudoku"
        )
    _enable_windows_dpi_awareness()
    from .ui.app import SudokuApp

    root = tk.Tk()
    SudokuApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    sys.exit(main())

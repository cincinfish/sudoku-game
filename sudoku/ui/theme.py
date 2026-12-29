"""顏色、字型、尺寸與時間格式。所有畫面元件都從這裡取，方便統一調整。"""

from __future__ import annotations

import os
import sys
import tkinter as tk
import tkinter.font as tkfont

COLORS = {
    "window": "#f4f5f7",
    "surface": "#ffffff",
    "text": "#1f2328",
    "text_muted": "#6b7280",
    "line": "#c8cdd5",
    "box_line": "#2b3036",
    "given": "#1f2328",
    "player": "#1d5fd1",
    "hinted": "#7b3fc4",
    "note": "#6b7280",
    "note_match": "#1d5fd1",
    "selected": "#bcd5f7",
    "same_digit": "#dbe8fb",
    "peer": "#eef1f5",
    "wrong_bg": "#fbd3d3",
    "wrong_fg": "#c62828",
    "heart": "#d93838",
    "heart_lost": "#d3d7de",
    "button": "#ffffff",
    "button_hover": "#eef1f5",
    "button_border": "#c8cdd5",
    "button_selected": "#dbe8fb",
    "button_selected_fg": "#174ea9",
    "button_disabled_fg": "#b5bcc6",
    "primary": "#1d5fd1",
    "primary_hover": "#174ea9",
    "primary_fg": "#ffffff",
    "overlay": "#e8ecf1",
    "danger": "#c62828",
    "success": "#1f7a3d",
}

# 依序找第一個存在的字型：中文介面用的、數字用的
_UI_FAMILIES = (
    "PingFang TC",
    "Microsoft JhengHei UI",
    "Microsoft JhengHei",
    "Noto Sans CJK TC",
    "Noto Sans TC",
    "Source Han Sans TC",
)
_DIGIT_FAMILIES = ("Helvetica Neue", "Segoe UI", "Helvetica", "Arial", "DejaVu Sans")


def detect_scale(root: tk.Misc) -> float:
    """畫面放大倍率。可用環境變數 SUDOKU_SCALE 指定，例如 1.25。"""
    override = os.environ.get("SUDOKU_SCALE")
    if override:
        try:
            value = float(override)
        except ValueError as e:
            raise ValueError(f"SUDOKU_SCALE 必須是數字，例如 1.25，收到 {override!r}") from e
        if not 0.5 <= value <= 4:
            raise ValueError(f"SUDOKU_SCALE 必須介於 0.5 到 4，收到 {value}")
        return value
    if sys.platform == "darwin":
        return 1.0  # macOS 的 Tk 以「點」為單位，Retina 螢幕由系統負責放大
    return min(3.0, max(1.0, root.winfo_fpixels("1i") / 96))


class Theme:
    def __init__(self, root: tk.Misc):
        self.scale = detect_scale(root)
        self.cell = self.px(60)
        families = set(tkfont.families(root))
        default_family = tkfont.nametofont("TkDefaultFont").actual("family")
        ui = next((f for f in _UI_FAMILIES if f in families), default_family)
        digit = next((f for f in _DIGIT_FAMILIES if f in families), default_family)
        self.ui_family = ui
        self.digit_family = digit

        def font(family: str, size: int, bold: bool = False) -> tkfont.Font:
            return tkfont.Font(root=root, family=family, size=-self.px(size), weight="bold" if bold else "normal")

        self.digit = font(digit, 30)
        self.digit_bold = font(digit, 30, True)
        self.note = font(digit, 13)
        self.note_bold = font(digit, 13, True)
        self.pad_digit = font(digit, 22)
        self.pad_count = font(digit, 11)
        self.timer = font(digit, 26, True)
        self.hearts = font(digit, 22)
        self.title = font(ui, 34, True)
        self.heading = font(ui, 18, True)
        self.body = font(ui, 15)
        self.body_bold = font(ui, 15, True)
        self.small = font(ui, 13)
        self.button = font(ui, 14)
        self.big_button = font(ui, 20, True)

    def px(self, value: float) -> int:
        return max(1, round(value * self.scale))


def format_time(seconds: int) -> str:
    """125 → '02:05'；3725 → '1:02:05'。"""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}" if hours else f"{minutes:02d}:{secs:02d}"

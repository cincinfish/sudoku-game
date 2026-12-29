"""共用小元件：平面按鈕、數字鍵、可自訂按鈕文字的對話框。

macOS 的原生按鈕不能改底色，所以按鈕都用 Label 或 Canvas 自己畫，三個平台外觀一致。
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable, Sequence

from .theme import COLORS, Theme


def rounded_rect(canvas: tk.Canvas, x0: float, y0: float, x1: float, y1: float, r: float, **kwargs):
    points = (
        x0 + r,
        y0,
        x1 - r,
        y0,
        x1,
        y0,
        x1,
        y0 + r,
        x1,
        y1 - r,
        x1,
        y1,
        x1 - r,
        y1,
        x0 + r,
        y1,
        x0,
        y1,
        x0,
        y1 - r,
        x0,
        y0 + r,
        x0,
        y0,
    )
    return canvas.create_polygon(points, smooth=True, **kwargs)


class FlatButton(tk.Label):
    """用 Label 做的按鈕，支援 hover、選取、停用三種狀態。"""

    def __init__(
        self,
        master: tk.Misc,
        text: str,
        command: Callable[[], None],
        *,
        font,
        kind: str = "normal",
        padx: int = 14,
        pady: int = 7,
    ):
        super().__init__(
            master,
            text=text,
            font=font,
            padx=padx,
            pady=pady,
            borderwidth=0,
            highlightthickness=1,
            cursor="hand2",
            takefocus=0,
        )
        self._command = command
        self._kind = kind  # "normal" 或 "primary"
        self._selected = False
        self._enabled = True
        self._hover = False
        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._refresh()

    def set_selected(self, selected: bool) -> None:
        if selected != self._selected:
            self._selected = selected
            self._refresh()

    def set_enabled(self, enabled: bool) -> None:
        if enabled != self._enabled:
            self._enabled = enabled
            self.configure(cursor="hand2" if enabled else "")
            self._refresh()

    @property
    def enabled(self) -> bool:
        return self._enabled

    def invoke(self) -> None:
        if self._enabled:
            self._command()

    def _on_enter(self, _event) -> None:
        self._hover = True
        self._refresh()

    def _on_leave(self, _event) -> None:
        self._hover = False
        self._refresh()

    def _on_release(self, event) -> None:
        if 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height():
            self.invoke()

    def _refresh(self) -> None:
        if not self._enabled:
            bg, fg, border = COLORS["button"], COLORS["button_disabled_fg"], COLORS["button_border"]
        elif self._selected:
            bg, fg, border = COLORS["button_selected"], COLORS["button_selected_fg"], COLORS["primary"]
        elif self._kind == "primary":
            bg = COLORS["primary_hover"] if self._hover else COLORS["primary"]
            fg, border = COLORS["primary_fg"], bg
        else:
            bg = COLORS["button_hover"] if self._hover else COLORS["button"]
            fg, border = COLORS["text"], COLORS["button_border"]
        self.configure(bg=bg, fg=fg, highlightbackground=border, highlightcolor=border)


class PadButton(tk.Canvas):
    """數字鍵：大字是數字，右上小字是還剩幾個要填；填完就變灰。"""

    def __init__(
        self,
        master: tk.Misc,
        digit: int,
        command: Callable[[int], None],
        theme: Theme,
        width: int,
        height: int,
        bg: str,
    ):
        super().__init__(master, width=width, height=height, bg=bg, highlightthickness=0, borderwidth=0, cursor="hand2")
        self.digit = digit
        self._command = command
        self._theme = theme
        self._size = (width, height)
        self._remaining = 9
        self._enabled = True
        self._hover = False
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonRelease-1>", self._on_release)
        self._draw()

    @property
    def active(self) -> bool:
        return self._enabled and self._remaining > 0

    def set_state(self, remaining: int, enabled: bool) -> None:
        if (remaining, enabled) != (self._remaining, self._enabled):
            self._remaining, self._enabled = remaining, enabled
            self.configure(cursor="hand2" if self.active else "")
            self._draw()

    def _set_hover(self, hover: bool) -> None:
        self._hover = hover
        self._draw()

    def _on_release(self, event) -> None:
        width, height = self._size
        if self.active and 0 <= event.x < width and 0 <= event.y < height:
            self._command(self.digit)

    def _draw(self) -> None:
        self.delete("all")
        width, height = self._size
        px = self._theme.px
        fill = COLORS["button_hover"] if self._hover and self.active else COLORS["button"]
        rounded_rect(self, 1, 1, width - 1, height - 1, px(8), fill=fill, outline=COLORS["button_border"])
        fg = COLORS["text"] if self.active else COLORS["button_disabled_fg"]
        self.create_text(width / 2, height / 2 + px(2), text=str(self.digit), fill=fg, font=self._theme.pad_digit)
        if self._remaining > 0:
            self.create_text(
                width - px(7),
                px(5),
                text=str(self._remaining),
                anchor="ne",
                fill=COLORS["text_muted"],
                font=self._theme.pad_count,
            )


def ask_choice(
    root: tk.Misc,
    theme: Theme,
    title: str,
    message: str,
    choices: Sequence[tuple[str, str, bool]],
    *,
    detail: str | None = None,
    rows: Sequence[tuple[str, str]] = (),
    cancel: str | None = None,
) -> str | None:
    """跳出對話框並等待選擇。

    choices 是 (代號, 按鈕文字, 是否為主要按鈕) 的清單，由左到右排列。
    回傳按下的代號；按 Esc 或關閉視窗回傳 cancel；按 Enter 等於按主要按鈕。
    """
    bg = COLORS["surface"]
    px = theme.px
    top = tk.Toplevel(root)
    top.withdraw()
    top.title(title)
    top.transient(root)
    top.resizable(False, False)
    top.configure(bg=bg)
    body = tk.Frame(top, bg=bg, padx=px(26), pady=px(22))
    body.pack(fill="both", expand=True)
    tk.Label(body, text=message, font=theme.heading, fg=COLORS["text"], bg=bg, justify="left", anchor="w").pack(
        fill="x"
    )
    if detail:
        tk.Label(
            body, text=detail, font=theme.body, fg=COLORS["text"], bg=bg, justify="left", anchor="w", wraplength=px(380)
        ).pack(fill="x", pady=(px(10), 0))
    if rows:
        table = tk.Frame(body, bg=bg)
        table.pack(fill="x", pady=(px(12), 0))
        for r, (label, value) in enumerate(rows):
            tk.Label(table, text=label, font=theme.body, fg=COLORS["text_muted"], bg=bg, anchor="w").grid(
                row=r, column=0, sticky="w", pady=px(2)
            )
            tk.Label(table, text=value, font=theme.body_bold, fg=COLORS["text"], bg=bg, anchor="w").grid(
                row=r, column=1, sticky="w", padx=(px(18), 0), pady=px(2)
            )

    result: dict[str, str | None] = {"key": cancel}

    def choose(key: str | None) -> None:
        result["key"] = key
        top.destroy()

    buttons = tk.Frame(body, bg=bg)
    buttons.pack(fill="x", pady=(px(20), 0))
    for key, label, primary in choices:
        FlatButton(
            buttons,
            label,
            lambda k=key: choose(k),
            font=theme.button,
            kind="primary" if primary else "normal",
            padx=px(16),
            pady=px(8),
        ).pack(side="left", padx=(0, px(10)))
    default = next((key for key, _label, primary in choices if primary), None)
    top.protocol("WM_DELETE_WINDOW", lambda: choose(cancel))
    top.bind("<Escape>", lambda _e: choose(cancel))
    if default is not None:
        top.bind("<Return>", lambda _e: choose(default))
        top.bind("<KP_Enter>", lambda _e: choose(default))

    top.update_idletasks()
    x = root.winfo_rootx() + (root.winfo_width() - top.winfo_reqwidth()) // 2
    y = root.winfo_rooty() + (root.winfo_height() - top.winfo_reqheight()) // 3
    top.geometry(f"+{max(x, 0)}+{max(y, 0)}")
    top.deiconify()
    try:
        top.wait_visibility()
        top.grab_set()
    except tk.TclError:
        # 少數視窗管理員不允許獨占輸入；對話框照樣可以用，只是背後的視窗還點得到
        pass
    top.focus_set()
    root.wait_window(top)
    return result["key"]

"""遊戲畫面的上方列（難度、編號、計時、命）與右側面板（模式、數字鍵、操作按鈕）。"""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from ..engine.game import HINT_PENALTY, MAX_LIVES, Status
from .theme import COLORS, Theme, format_time
from .widgets import FlatButton, PadButton

FILL = "fill"
NOTE = "note"


class TopBar(tk.Frame):
    def __init__(self, master: tk.Misc, theme: Theme):
        bg = COLORS["window"]
        super().__init__(master, bg=bg)
        px = theme.px
        self._penalty_job: str | None = None

        self.info = tk.Label(self, font=theme.body, fg=COLORS["text_muted"], bg=bg, anchor="w")
        self.info.grid(row=0, column=0, sticky="w")

        center = tk.Frame(self, bg=bg)
        center.grid(row=0, column=1)
        self.timer = tk.Label(center, text="00:00", font=theme.timer, fg=COLORS["text"], bg=bg)
        self.timer.pack(side="left")
        self.penalty = tk.Label(center, text="", font=theme.body_bold, fg=COLORS["danger"], bg=bg, width=5, anchor="w")
        self.penalty.pack(side="left", padx=(px(6), 0))

        right = tk.Frame(self, bg=bg)
        right.grid(row=0, column=2, sticky="e")
        self.hearts = []
        for _ in range(MAX_LIVES):
            heart = tk.Label(right, text="♥", font=theme.hearts, fg=COLORS["heart"], bg=bg, padx=0)
            heart.pack(side="left")
            self.hearts.append(heart)
        self.lives_text = tk.Label(right, font=theme.small, fg=COLORS["text_muted"], bg=bg)
        self.lives_text.pack(side="left", padx=(px(6), 0))

        self.columnconfigure(0, weight=1, uniform="side")
        self.columnconfigure(2, weight=1, uniform="side")

    def set_info(self, text: str) -> None:
        self.info.configure(text=text)

    def set_time(self, seconds: int) -> None:
        self.timer.configure(text=format_time(seconds))

    def set_lives(self, lives: int) -> None:
        for k, heart in enumerate(self.hearts):
            heart.configure(fg=COLORS["heart"] if k < lives else COLORS["heart_lost"])
        self.lives_text.configure(text=f"{lives}/{MAX_LIVES}")

    def flash_penalty(self, text: str, ms: int = 1500) -> None:
        if self._penalty_job is not None:
            self.after_cancel(self._penalty_job)
        self.penalty.configure(text=text)
        self._penalty_job = self.after(ms, self._clear_penalty)

    def _clear_penalty(self) -> None:
        self._penalty_job = None
        self.penalty.configure(text="")


class SidePanel(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        *,
        on_mode: Callable[[str], None],
        on_digit: Callable[[int], None],
        on_clear: Callable[[], None],
        on_hint: Callable[[], None],
        on_pause: Callable[[], None],
        on_new: Callable[[], None],
    ):
        bg = COLORS["window"]
        super().__init__(master, bg=bg)
        px = theme.px
        muted = COLORS["text_muted"]

        toggle = tk.Frame(self, bg=bg)
        toggle.pack(fill="x")
        toggle.columnconfigure((0, 1), weight=1, uniform="mode")
        self.fill_button = FlatButton(toggle, "填數字", lambda: on_mode(FILL), font=theme.button, pady=px(8))
        self.note_button = FlatButton(toggle, "筆記", lambda: on_mode(NOTE), font=theme.button, pady=px(8))
        self.fill_button.grid(row=0, column=0, sticky="ew")
        self.note_button.grid(row=0, column=1, sticky="ew", padx=(px(8), 0))
        tk.Label(self, text="N 或空白鍵切換模式", font=theme.small, fg=muted, bg=bg).pack(
            anchor="w", pady=(px(6), px(14))
        )

        pad = tk.Frame(self, bg=bg)
        pad.pack(anchor="w")
        self.pad_buttons: list[PadButton] = []
        gap = px(8)
        for k in range(9):
            button = PadButton(pad, k + 1, on_digit, theme, px(72), px(58), bg)
            button.grid(row=k // 3, column=k % 3, padx=(0 if k % 3 == 0 else gap, 0), pady=(0 if k < 3 else gap, 0))
            self.pad_buttons.append(button)
        tk.Label(self, text="右上小字＝這個數字還剩幾個", font=theme.small, fg=muted, bg=bg).pack(
            anchor="w", pady=(px(6), px(16))
        )

        actions = tk.Frame(self, bg=bg)
        actions.pack(fill="x")
        actions.columnconfigure((0, 1), weight=1, uniform="actions")
        self.clear_button = FlatButton(actions, "清除筆記", on_clear, font=theme.button)
        self.hint_button = FlatButton(actions, f"提示 +{HINT_PENALTY}秒", on_hint, font=theme.button)
        self.pause_button = FlatButton(actions, "暫停", on_pause, font=theme.button)
        self.new_button = FlatButton(actions, "新遊戲", on_new, font=theme.button)
        self.clear_button.grid(row=0, column=0, sticky="ew")
        self.hint_button.grid(row=0, column=1, sticky="ew", padx=(px(8), 0))
        self.pause_button.grid(row=1, column=0, sticky="ew", pady=(px(8), 0))
        self.new_button.grid(row=1, column=1, sticky="ew", padx=(px(8), 0), pady=(px(8), 0))

        tk.Label(
            self,
            text="方向鍵移動　1–9 填入\nBackspace 清除筆記　P 暫停",
            font=theme.small,
            fg=muted,
            bg=bg,
            justify="left",
        ).pack(anchor="w", pady=(px(16), 0))

    def set_mode(self, mode: str) -> None:
        self.fill_button.set_selected(mode == FILL)
        self.note_button.set_selected(mode == NOTE)

    def set_pad(self, remaining: list[int], enabled: bool) -> None:
        for button, count in zip(self.pad_buttons, remaining):
            button.set_state(count, enabled)

    def set_status(self, status: Status) -> None:
        playing = status is Status.PLAYING
        for button in (self.fill_button, self.note_button, self.clear_button, self.hint_button):
            button.set_enabled(playing)
        self.pause_button.set_enabled(status in (Status.PLAYING, Status.PAUSED))
        self.pause_button.configure(text="繼續" if status is Status.PAUSED else "暫停")

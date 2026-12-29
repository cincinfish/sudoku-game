"""開始畫面：選難度、繼續上次的遊戲、用題目編號開始、紀錄與統計。"""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from ..engine.generator import SPECS, Difficulty
from ..storage import Records
from .theme import COLORS, Theme, format_time
from .widgets import FlatButton


class MenuScreen(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        theme: Theme,
        *,
        on_start: Callable[[Difficulty], None],
        on_continue: Callable[[], None],
        on_start_id: Callable[[str], None],
    ):
        bg = COLORS["window"]
        super().__init__(master, bg=bg)
        self.theme = theme
        px = theme.px
        muted = COLORS["text_muted"]

        inner = tk.Frame(self, bg=bg)
        inner.place(relx=0.5, rely=0.46, anchor="center")

        tk.Label(inner, text="數獨", font=theme.title, fg=COLORS["text"], bg=bg).pack()
        tk.Label(inner, text="選一個難度開始新遊戲", font=theme.body, fg=muted, bg=bg).pack(pady=(px(4), px(18)))

        row = tk.Frame(inner, bg=bg)
        row.pack()
        self.difficulty_buttons: dict[Difficulty, FlatButton] = {}
        for k, difficulty in enumerate(Difficulty):
            cell = tk.Frame(row, bg=bg)
            cell.grid(row=0, column=k, padx=px(8))
            button = FlatButton(
                cell,
                difficulty.label,
                lambda d=difficulty: on_start(d),
                font=theme.big_button,
                padx=px(34),
                pady=px(14),
            )
            button.pack()
            spec = SPECS[difficulty]
            tk.Label(cell, text=f"提示 {spec.min_clues}–{spec.max_clues} 個", font=theme.small, fg=muted, bg=bg).pack(
                pady=(px(4), 0)
            )
            self.difficulty_buttons[difficulty] = button

        self.continue_slot = tk.Frame(inner, bg=bg)
        self.continue_slot.pack()
        self.continue_button = FlatButton(
            self.continue_slot, "", on_continue, font=theme.body_bold, kind="primary", padx=px(18), pady=px(10)
        )

        id_row = tk.Frame(inner, bg=bg)
        id_row.pack(pady=(px(18), 0))
        tk.Label(id_row, text="用題目編號開始", font=theme.body, fg=COLORS["text"], bg=bg).pack(side="left")
        self.id_entry = tk.Entry(
            id_row,
            font=theme.body,
            width=12,
            relief="solid",
            borderwidth=1,
            highlightthickness=0,
            bg=COLORS["surface"],
            fg=COLORS["text"],
            insertbackground=COLORS["text"],
        )
        self.id_entry.pack(side="left", padx=(px(10), px(8)), ipady=px(4))
        self.id_entry.bind("<Return>", lambda _e: on_start_id(self.id_entry.get()))
        self.id_entry.bind("<KP_Enter>", lambda _e: on_start_id(self.id_entry.get()))
        FlatButton(id_row, "開始", lambda: on_start_id(self.id_entry.get()), font=theme.button).pack(side="left")
        self.id_error = tk.Label(inner, text="", font=theme.small, fg=COLORS["danger"], bg=bg)
        self.id_error.pack(pady=(px(4), 0))

        self.status = tk.Label(inner, text="", font=theme.body, fg=muted, bg=bg)
        self.status.pack(pady=(px(4), px(10)))

        self.table = tk.Frame(inner, bg=bg)
        self.table.pack()

    def set_saved(self, summary: str | None) -> None:
        if summary:
            self.continue_button.configure(text=summary)
            self.continue_button.pack(pady=(self.theme.px(18), 0))
        else:
            self.continue_button.pack_forget()
            # Tk 移除最後一個子元件時外框不會自動縮回，要手動縮成 1px
            self.continue_slot.configure(width=1, height=1)

    def set_status(self, text: str, error: bool = False) -> None:
        self.status.configure(text=text, fg=COLORS["danger"] if error else COLORS["text_muted"])

    def set_id_error(self, text: str) -> None:
        self.id_error.configure(text=text)

    def set_records(self, records: Records) -> None:
        for child in self.table.winfo_children():
            child.destroy()
        bg = COLORS["window"]
        px = self.theme.px
        headers = ("紀錄", "最佳時間", "過關／完成", "勝率", "累計遊玩")
        for col, text in enumerate(headers):
            tk.Label(self.table, text=text, font=self.theme.small, fg=COLORS["text_muted"], bg=bg).grid(
                row=0, column=col, padx=px(10), pady=(0, px(4))
            )
        for row, difficulty in enumerate(Difficulty, start=1):
            stats = records.stats[difficulty]
            values = (
                difficulty.label,
                format_time(stats.best_seconds) if stats.best_seconds is not None else "—",
                f"{stats.won}／{stats.finished}",
                f"{stats.win_rate:.0%}" if stats.win_rate is not None else "—",
                format_time(stats.total_play_seconds),
            )
            for col, text in enumerate(values):
                tk.Label(self.table, text=text, font=self.theme.body, fg=COLORS["text"], bg=bg).grid(
                    row=row, column=col, padx=px(10), pady=px(2)
                )

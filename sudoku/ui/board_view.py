"""盤面：格線、數字、筆記、選取高亮、填錯紅閃、暫停遮罩。"""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from ..engine.board import PEER_SETS, digits_of
from ..engine.game import Game
from .theme import COLORS, Theme


class BoardView(tk.Canvas):
    def __init__(self, master: tk.Misc, theme: Theme, on_click: Callable[[int | None], None]):
        self.theme = theme
        self.cell = theme.cell
        self.box_line = max(2, round(self.cell / 22))
        self.margin = self.box_line // 2 + 1
        size = self.cell * 9 + self.margin * 2
        super().__init__(
            master, width=size, height=size, bg=COLORS["surface"], highlightthickness=0, borderwidth=0, cursor="hand2"
        )
        self._on_click = on_click
        self.bind("<Button-1>", lambda e: self._on_click(self.index_at(e.x, e.y)))

    def index_at(self, x: int, y: int) -> int | None:
        col = (x - self.margin) // self.cell
        row = (y - self.margin) // self.cell
        if 0 <= row < 9 and 0 <= col < 9:
            return row * 9 + col
        return None

    def cell_origin(self, i: int) -> tuple[int, int]:
        row, col = divmod(i, 9)
        return self.margin + col * self.cell, self.margin + row * self.cell

    def render(self, game: Game | None, selected: int | None, flash: tuple[int, int] | None, paused: bool) -> None:
        self.delete("all")
        if game is None:
            return
        c = self.cell
        board = game.board
        sel_value = board.values[selected] if selected is not None and not paused else 0
        peers = PEER_SETS[selected] if selected is not None and not paused else frozenset()

        for i in range(81):
            x0, y0 = self.cell_origin(i)
            fill = COLORS["surface"]
            if selected is not None and not paused:
                if i == selected:
                    fill = COLORS["selected"]
                elif sel_value and board.values[i] == sel_value:
                    fill = COLORS["same_digit"]
                elif i in peers:
                    fill = COLORS["peer"]
            if flash is not None and flash[0] == i and not paused:
                fill = COLORS["wrong_bg"]
            self.create_rectangle(x0, y0, x0 + c, y0 + c, fill=fill, width=0)
            if paused:
                continue
            cx, cy = x0 + c / 2, y0 + c / 2
            if flash is not None and flash[0] == i:
                self.create_text(cx, cy, text=str(flash[1]), fill=COLORS["wrong_fg"], font=self.theme.digit)
                continue
            value = board.values[i]
            if value:
                if board.given[i]:
                    color, font = COLORS["given"], self.theme.digit_bold
                elif i in game.hinted:
                    color, font = COLORS["hinted"], self.theme.digit
                else:
                    color, font = COLORS["player"], self.theme.digit
                self.create_text(cx, cy, text=str(value), fill=color, font=font)
            elif board.notes[i]:
                for d in digits_of(board.notes[i]):
                    mini_row, mini_col = divmod(d - 1, 3)
                    match = d == sel_value
                    self.create_text(
                        x0 + c * (2 * mini_col + 1) / 6,
                        y0 + c * (2 * mini_row + 1) / 6,
                        text=str(d),
                        fill=COLORS["note_match"] if match else COLORS["note"],
                        font=self.theme.note_bold if match else self.theme.note,
                    )

        end = self.margin + 9 * c
        for k in range(1, 9):
            if k % 3:
                p = self.margin + k * c
                self.create_line(p, self.margin, p, end, fill=COLORS["line"], width=1)
                self.create_line(self.margin, p, end, p, fill=COLORS["line"], width=1)
        for k in range(0, 10, 3):
            p = self.margin + k * c
            self.create_line(p, self.margin, p, end, fill=COLORS["box_line"], width=self.box_line)
            self.create_line(self.margin, p, end, p, fill=COLORS["box_line"], width=self.box_line)

        if paused:
            size = 9 * c
            self.create_rectangle(
                self.margin,
                self.margin,
                end,
                end,
                fill=COLORS["overlay"],
                outline=COLORS["box_line"],
                width=self.box_line,
            )
            middle = self.margin + size / 2
            self.create_text(
                middle, middle - self.theme.px(22), text="已暫停", fill=COLORS["text"], font=self.theme.title
            )
            self.create_text(
                middle,
                middle + self.theme.px(24),
                text="按 P、Esc 或點這裡繼續",
                fill=COLORS["text_muted"],
                font=self.theme.body,
            )
        elif selected is not None:
            x0, y0 = self.cell_origin(selected)
            inset = self.box_line / 2 + 1
            self.create_rectangle(
                x0 + inset, y0 + inset, x0 + c - inset, y0 + c - inset, outline=COLORS["primary"], width=2
            )

"""遊戲規則：命、罰時、計時、狀態、提示、存檔序列化。

正常會發生的結果用回傳值表示（PlaceResult）；程式用錯（數字超出範圍、
遊戲結束後還在填）直接丟出例外，不悄悄忽略。
"""

from __future__ import annotations

import math
import time
from enum import Enum
from typing import Callable

from .board import CELLS, PEERS, Board, bit, check_digit, check_index, format_grid, parse_grid
from .generator import MAX_SEED, Difficulty, Puzzle
from .grader import grade
from .solver import solve_unique

MAX_LIVES = 5
MISTAKE_PENALTY = 10  # 秒
HINT_PENALTY = 30  # 秒
SAVE_VERSION = 1


class Status(Enum):
    PLAYING = "playing"
    PAUSED = "paused"
    WON = "won"
    LOST = "lost"


class PlaceResult(Enum):
    CORRECT = "correct"
    WRONG = "wrong"
    IGNORED = "ignored"  # 題目格、已填的格子、9 個都填完的數字


class GameStateError(RuntimeError):
    """在不允許的狀態下操作，例如遊戲結束後還在填數字。"""


class Game:
    def __init__(self, puzzle: Puzzle, clock: Callable[[], float] = time.monotonic):
        self.puzzle = puzzle
        self._clock = clock
        self.restart()

    # ---- 生命週期 ----

    def restart(self) -> None:
        """同一題從頭來：盤面、命、罰時、時間全部歸零。"""
        self.board = Board.from_puzzle(self.puzzle.puzzle)
        self.lives = MAX_LIVES
        self.mistakes = 0
        self.hints = 0
        self.hinted: set[int] = set()
        self.penalty_seconds = 0
        self._elapsed = 0.0
        self._running_since: float | None = self._clock()
        self.status = Status.PLAYING

    @property
    def in_progress(self) -> bool:
        return self.status in (Status.PLAYING, Status.PAUSED)

    def pause(self) -> None:
        if self.status is not Status.PLAYING:
            raise GameStateError(f"只有進行中可以暫停，目前是 {self.status.value}")
        self._stop_clock()
        self.status = Status.PAUSED

    def resume(self) -> None:
        if self.status is not Status.PAUSED:
            raise GameStateError(f"只有暫停中可以繼續，目前是 {self.status.value}")
        self._running_since = self._clock()
        self.status = Status.PLAYING

    # ---- 計時 ----

    def elapsed(self) -> float:
        """實際遊玩秒數（不含罰時）；只在進行中累計。"""
        if self._running_since is None:
            return self._elapsed
        return self._elapsed + (self._clock() - self._running_since)

    def play_seconds(self) -> int:
        return int(self.elapsed())

    def display_seconds(self) -> int:
        """畫面上的時間 = 實際遊玩秒數 + 罰時。"""
        return self.play_seconds() + self.penalty_seconds

    def _stop_clock(self) -> None:
        if self._running_since is not None:
            self._elapsed += self._clock() - self._running_since
            self._running_since = None

    def _finish(self, status: Status) -> None:
        self._stop_clock()
        self.status = status

    # ---- 操作 ----

    def _require_playing(self) -> None:
        if self.status is not Status.PLAYING:
            raise GameStateError(f"遊戲不在進行中（目前是 {self.status.value}），不能操作盤面")

    def place(self, i: int, d: int) -> PlaceResult:
        """填數字。填錯：命 −1、時間 +10 秒，盤面不留錯誤的數字。"""
        check_index(i)
        check_digit(d)
        self._require_playing()
        if self.board.values[i] or self.board.count(d) >= 9:
            return PlaceResult.IGNORED
        if d == self.puzzle.solution[i]:
            self._fill(i, d)
            return PlaceResult.CORRECT
        self.mistakes += 1
        self.lives -= 1
        self.penalty_seconds += MISTAKE_PENALTY
        if self.lives == 0:
            self._finish(Status.LOST)
        return PlaceResult.WRONG

    def toggle_note(self, i: int, d: int) -> bool:
        """切換筆記；不檢查對錯、不扣命。已有數字的格子回傳 False。"""
        check_index(i)
        check_digit(d)
        self._require_playing()
        if self.board.values[i]:
            return False
        self.board.notes[i] ^= bit(d)
        return True

    def clear_notes(self, i: int) -> bool:
        check_index(i)
        self._require_playing()
        if not self.board.notes[i]:
            return False
        self.board.notes[i] = 0
        return True

    def hint(self, preferred: int | None = None) -> int:
        """揭示一格答案，時間 +30 秒。preferred 是空格就揭示它，否則挑候選最少的空格。"""
        self._require_playing()
        values = self.board.values
        if preferred is not None and not values[check_index(preferred)]:
            target = preferred
        else:
            empties = [i for i in range(CELLS) if not values[i]]
            target = min(empties, key=lambda i: (self.candidates(i).bit_count(), i))
        self.hints += 1
        self.penalty_seconds += HINT_PENALTY
        self.hinted.add(target)
        self._fill(target, self.puzzle.solution[target])
        return target

    def _fill(self, i: int, d: int) -> None:
        self.board.set_value(i, d)
        if self.board.is_filled():
            self._finish(Status.WON)

    # ---- 查詢 ----

    def remaining(self, d: int) -> int:
        """數字 d 還有幾個要填。"""
        check_digit(d)
        return 9 - self.board.count(d)

    def is_locked(self, i: int) -> bool:
        return bool(self.board.values[check_index(i)])

    def candidates(self, i: int) -> int:
        """依目前盤面（不看筆記）算出的候選遮罩；已填的格子回傳 0。"""
        check_index(i)
        values = self.board.values
        if values[i]:
            return 0
        used = 0
        for p in PEERS[i]:
            v = values[p]
            if v:
                used |= bit(v)
        return 0x1FF & ~used

    # ---- 存檔 ----

    def to_dict(self) -> dict:
        if not self.in_progress:
            raise GameStateError("只有進行中或暫停中的遊戲需要存檔")
        return {
            "version": SAVE_VERSION,
            "difficulty": self.puzzle.difficulty.value,
            "seed": self.puzzle.seed,
            "puzzle": format_grid(self.puzzle.puzzle),
            "values": format_grid(self.board.values),
            "notes": list(self.board.notes),
            "lives": self.lives,
            "mistakes": self.mistakes,
            "hints": self.hints,
            "hinted": sorted(self.hinted),
            "penalty_seconds": self.penalty_seconds,
            "elapsed": round(self.elapsed(), 3),
        }

    @classmethod
    def from_dict(cls, data: object, clock: Callable[[], float] = time.monotonic) -> "Game":
        """讀回存檔，狀態一律是「暫停」。內容不完整或前後矛盾時丟出 ValueError。"""
        if not isinstance(data, dict):
            raise ValueError("存檔格式錯誤：最外層不是物件")
        if data.get("version") != SAVE_VERSION:
            raise ValueError(f"不支援的存檔版本：{data.get('version')!r}")
        try:
            difficulty = Difficulty(data["difficulty"])
            seed = _int_field(data, "seed", 0, MAX_SEED - 1)
            puzzle_grid = parse_grid(data["puzzle"])
            values = parse_grid(data["values"])
            notes = data["notes"]
            lives = _int_field(data, "lives", 1, MAX_LIVES)
            mistakes = _int_field(data, "mistakes", 0, MAX_LIVES - 1)
            hints = _int_field(data, "hints", 0, CELLS)
            penalty = _int_field(data, "penalty_seconds", 0, 10**6)
            hinted = data["hinted"]
            elapsed = data["elapsed"]
        except KeyError as e:
            raise ValueError(f"存檔缺少欄位 {e.args[0]!r}") from e

        if not (
            isinstance(notes, list)
            and len(notes) == CELLS
            and all(isinstance(n, int) and not isinstance(n, bool) and 0 <= n <= 0x1FF for n in notes)
        ):
            raise ValueError("存檔的筆記格式錯誤")
        if not (
            isinstance(hinted, list)
            and len(set(hinted)) == len(hinted) == hints
            and all(isinstance(i, int) and not isinstance(i, bool) and 0 <= i < CELLS for i in hinted)
        ):
            raise ValueError("存檔的提示紀錄格式錯誤")
        if (
            isinstance(elapsed, bool)
            or not isinstance(elapsed, (int, float))
            or not math.isfinite(elapsed)
            or elapsed < 0
        ):
            raise ValueError("存檔的遊玩時間格式錯誤")
        if lives != MAX_LIVES - mistakes:
            raise ValueError("存檔的命數和錯誤次數對不上")
        if penalty != mistakes * MISTAKE_PENALTY + hints * HINT_PENALTY:
            raise ValueError("存檔的罰時和錯誤、提示次數對不上")

        solution = solve_unique(puzzle_grid)  # 無解或多解會丟出 ValueError
        for i in range(CELLS):
            if puzzle_grid[i] and values[i] != puzzle_grid[i]:
                raise ValueError(f"存檔第 {i} 格和題目不符")
            if not puzzle_grid[i] and values[i] and values[i] != solution[i]:
                raise ValueError(f"存檔第 {i} 格和答案不符")
            if values[i] and notes[i]:
                raise ValueError(f"存檔第 {i} 格已有數字卻還有筆記")
        if any(puzzle_grid[i] or not values[i] for i in hinted):
            raise ValueError("存檔的提示格和盤面對不上")
        if 0 not in values:
            raise ValueError("存檔的盤面已經填滿，不是進行中的遊戲")

        puzzle = Puzzle(tuple(puzzle_grid), tuple(solution), difficulty, seed, grade(puzzle_grid).hardest)
        game = cls.__new__(cls)
        game.puzzle = puzzle
        game._clock = clock
        game.board = Board(values=values, given=[v != 0 for v in puzzle_grid], notes=list(notes))
        game.lives = lives
        game.mistakes = mistakes
        game.hints = hints
        game.hinted = set(hinted)
        game.penalty_seconds = penalty
        game._elapsed = float(elapsed)
        game._running_since = None
        game.status = Status.PAUSED
        return game


def _int_field(data: dict, name: str, low: int, high: int) -> int:
    value = data[name]
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"存檔欄位 {name} 必須是 {low}–{high} 的整數，收到 {value!r}")
    return value

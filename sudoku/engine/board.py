"""盤面常數、索引表與遊戲中的盤面資料。

格子編號 i = 列 * 9 + 行（0–80）。候選數字與筆記都用 9 位元遮罩表示：
數字 d 對應 1 << (d - 1)，例如 {1, 3} = 0b101。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Sequence

CELLS = 81
ALL_DIGITS = 0x1FF
DIGITS = tuple(range(1, 10))

ROW = tuple(i // 9 for i in range(CELLS))
COL = tuple(i % 9 for i in range(CELLS))
BOX = tuple((i // 27) * 3 + (i % 9) // 3 for i in range(CELLS))

ROWS = tuple(tuple(r * 9 + c for c in range(9)) for r in range(9))
COLS = tuple(tuple(r * 9 + c for r in range(9)) for c in range(9))
BOXES = tuple(tuple((b // 3) * 27 + (b % 3) * 3 + r * 9 + c for r in range(3) for c in range(3)) for b in range(9))
UNITS = ROWS + COLS + BOXES

# 每格的 20 個關聯格（同列、同行、同宮，不含自己）
PEERS = tuple(tuple(sorted(set(ROWS[ROW[i]] + COLS[COL[i]] + BOXES[BOX[i]]) - {i})) for i in range(CELLS))
PEER_SETS = tuple(frozenset(p) for p in PEERS)


def bit(d: int) -> int:
    """數字 d（1–9）對應的位元。"""
    return 1 << (d - 1)


def digits_of(mask: int) -> list[int]:
    """位元遮罩轉回數字清單，例如 0b101 → [1, 3]。"""
    return [d for d in DIGITS if mask >> (d - 1) & 1]


def check_index(i: object) -> int:
    if isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < CELLS:
        raise ValueError(f"格子編號必須是 0–80 的整數，收到 {i!r}")
    return i


def check_digit(d: object) -> int:
    if isinstance(d, bool) or not isinstance(d, int) or not 1 <= d <= 9:
        raise ValueError(f"數字必須是 1–9 的整數，收到 {d!r}")
    return d


def parse_grid(text: str) -> list[int]:
    """81 個字元（'.' 或 '0' 代表空格，可夾空白與換行）→ 81 個整數。"""
    if not isinstance(text, str):
        raise ValueError(f"盤面必須是字串，收到 {type(text).__name__}")
    chars = [ch for ch in text if not ch.isspace()]
    if len(chars) != CELLS:
        raise ValueError(f"盤面必須剛好 81 格，收到 {len(chars)} 格")
    grid: list[int] = []
    for ch in chars:
        if ch in ".0":
            grid.append(0)
        elif ch in "123456789":
            grid.append(int(ch))
        else:
            raise ValueError(f"盤面含有不合法的字元 {ch!r}")
    return grid


def format_grid(grid: Sequence[int]) -> str:
    """81 個整數 → 81 個字元，空格用 '.'。"""
    if len(grid) != CELLS:
        raise ValueError(f"盤面必須剛好 81 格，收到 {len(grid)} 格")
    return "".join(str(v) if v else "." for v in grid)


def has_conflict(grid: Sequence[int]) -> bool:
    """已填的數字是否在某列、某行或某宮重複。"""
    for unit in UNITS:
        seen = 0
        for i in unit:
            v = grid[i]
            if v:
                b = bit(v)
                if seen & b:
                    return True
                seen |= b
    return False


def is_solution(grid: Sequence[int]) -> bool:
    """是否為填滿且不違反規則的完整盤面。"""
    return len(grid) == CELLS and all(1 <= v <= 9 for v in grid) and not has_conflict(grid)


@dataclass
class Board:
    """遊戲進行中的盤面：數字、哪些是題目格、每格筆記。"""

    values: list[int]
    given: list[bool]
    notes: list[int] = field(default_factory=lambda: [0] * CELLS)

    @classmethod
    def from_puzzle(cls, puzzle: Sequence[int]) -> "Board":
        if len(puzzle) != CELLS:
            raise ValueError(f"題目必須剛好 81 格，收到 {len(puzzle)} 格")
        return cls(values=list(puzzle), given=[v != 0 for v in puzzle])

    def is_filled(self) -> bool:
        return 0 not in self.values

    def count(self, d: int) -> int:
        return self.values.count(d)

    def set_value(self, i: int, d: int) -> None:
        """填入數字：清掉這格的筆記，並刪掉同列、同行、同宮裡同一個數字的筆記。"""
        self.values[i] = d
        self.notes[i] = 0
        keep = ~bit(d)
        for p in PEERS[i]:
            self.notes[p] &= keep

"""模擬人類解法的邏輯解題器，用來判斷題目難度。

每一步都先試最簡單的技巧，用上了就回到最簡單的重新開始；所有允許的技巧都用不上
時就停（代表需要更難的技巧或用猜的）。每一步推論都有根據，所以能用它解完的題目
一定只有一組解。

技巧由易到難：
1. Naked Single：格子裡只剩一個候選數字
2. Hidden Single：某數字在一列、一行或一宮裡只剩一個位置
3. Pointing／Claiming：宮裡某數字的候選都在同一列（行）→ 刪掉該列（行）在宮外的；
   或列（行）裡某數字的候選都在同一宮 → 刪掉該宮其他位置的
4. Naked Pair：同一列、行或宮裡有兩格的候選恰好是同樣兩個數字 → 其他格刪掉這兩個數字
5. Hidden Pair：同一列、行或宮裡有兩個數字只出現在同樣兩格 → 這兩格刪掉其他候選
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum
from typing import Callable, Sequence

from .board import ALL_DIGITS, BOX, BOXES, CELLS, COL, COLS, DIGITS, PEERS, ROW, ROWS, UNITS, has_conflict


class Technique(IntEnum):
    NAKED_SINGLE = 1
    HIDDEN_SINGLE = 2
    LOCKED_CANDIDATES = 3
    NAKED_PAIR = 4
    HIDDEN_PAIR = 5

    @property
    def label(self) -> str:
        return _LABELS[self]


_LABELS = {
    Technique.NAKED_SINGLE: "Naked Single",
    Technique.HIDDEN_SINGLE: "Hidden Single",
    Technique.LOCKED_CANDIDATES: "Pointing/Claiming",
    Technique.NAKED_PAIR: "Naked Pair",
    Technique.HIDDEN_PAIR: "Hidden Pair",
}


@dataclass(frozen=True)
class GradeResult:
    solved: bool
    hardest: Technique | None  # 用到的最難技巧；一步都沒走時是 None
    counts: dict = field(default_factory=dict)  # Technique → 使用次數
    values: tuple[int, ...] = ()


def initial_candidates(grid: Sequence[int]) -> tuple[list[int], list[int]]:
    """依已填數字算出每個空格的候選遮罩。題目本身有重複數字時丟出 ValueError。"""
    if len(grid) != CELLS:
        raise ValueError(f"盤面必須剛好 81 格，收到 {len(grid)} 格")
    if any(isinstance(v, bool) or not isinstance(v, int) or not 0 <= v <= 9 for v in grid):
        raise ValueError("盤面的值必須是 0–9 的整數")
    if has_conflict(grid):
        raise ValueError("題目本身有重複的數字")
    values = list(grid)
    cands = [0] * CELLS
    for i in range(CELLS):
        if values[i] == 0:
            used = 0
            for p in PEERS[i]:
                v = values[p]
                if v:
                    used |= 1 << (v - 1)
            cands[i] = ALL_DIGITS & ~used
    return values, cands


def _place(values: list[int], cands: list[int], i: int, d: int) -> None:
    values[i] = d
    cands[i] = 0
    keep = ~(1 << (d - 1))
    for p in PEERS[i]:
        cands[p] &= keep


def naked_single(values: list[int], cands: list[int]) -> bool:
    for i in range(CELLS):
        m = cands[i]
        if m and not m & (m - 1):
            _place(values, cands, i, m.bit_length())
            return True
    return False


def hidden_single(values: list[int], cands: list[int]) -> bool:
    for unit in UNITS:
        once = twice = 0
        for i in unit:
            m = cands[i]
            twice |= once & m
            once |= m
        only = once & ~twice
        if only:
            b = only & -only
            for i in unit:
                if cands[i] & b:
                    _place(values, cands, i, b.bit_length())
                    return True
    return False


_LINES = tuple((unit, frozenset(unit)) for unit in ROWS + COLS)


def locked_candidates(values: list[int], cands: list[int]) -> bool:
    # Pointing：宮 → 列／行
    for bx, box in enumerate(BOXES):
        for d in DIGITS:
            b = 1 << (d - 1)
            cells = [i for i in box if cands[i] & b]
            if len(cells) < 2:
                continue
            for line_of, lines in ((ROW, ROWS), (COL, COLS)):
                line = line_of[cells[0]]
                if all(line_of[i] == line for i in cells):
                    changed = False
                    for j in lines[line]:
                        if BOX[j] != bx and cands[j] & b:
                            cands[j] &= ~b
                            changed = True
                    if changed:
                        return True
    # Claiming：列／行 → 宮
    for unit, unit_set in _LINES:
        for d in DIGITS:
            b = 1 << (d - 1)
            cells = [i for i in unit if cands[i] & b]
            if len(cells) < 2:
                continue
            bx = BOX[cells[0]]
            if all(BOX[i] == bx for i in cells):
                changed = False
                for j in BOXES[bx]:
                    if j not in unit_set and cands[j] & b:
                        cands[j] &= ~b
                        changed = True
                if changed:
                    return True
    return False


def naked_pair(values: list[int], cands: list[int]) -> bool:
    for unit in UNITS:
        seen: dict[int, int] = {}
        for i in unit:
            m = cands[i]
            if m and m.bit_count() == 2:
                if m in seen:
                    j = seen[m]
                    changed = False
                    for k in unit:
                        if k != i and k != j and cands[k] & m:
                            cands[k] &= ~m
                            changed = True
                    if changed:
                        return True
                else:
                    seen[m] = i
    return False


def hidden_pair(values: list[int], cands: list[int]) -> bool:
    for unit in UNITS:
        where: dict[tuple[int, ...], int] = {}
        for d in DIGITS:
            b = 1 << (d - 1)
            cells = tuple(i for i in unit if cands[i] & b)
            if len(cells) != 2:
                continue
            if cells in where:
                keep = b | where[cells]
                changed = False
                for i in cells:
                    if cands[i] & ~keep:
                        cands[i] &= keep
                        changed = True
                if changed:
                    return True
            else:
                where[cells] = b
    return False


_STEPS: tuple[tuple[Technique, Callable[[list[int], list[int]], bool]], ...] = (
    (Technique.NAKED_SINGLE, naked_single),
    (Technique.HIDDEN_SINGLE, hidden_single),
    (Technique.LOCKED_CANDIDATES, locked_candidates),
    (Technique.NAKED_PAIR, naked_pair),
    (Technique.HIDDEN_PAIR, hidden_pair),
)


def grade(grid: Sequence[int], max_level: Technique = Technique.HIDDEN_PAIR) -> GradeResult:
    """只用 max_level（含）以下的技巧解題，回傳能不能解完與用到的最難技巧。"""
    values, cands = initial_candidates(grid)
    counts: dict[Technique, int] = {}
    hardest: Technique | None = None
    while 0 in values:
        for level, step in _STEPS:
            if level > max_level:
                return GradeResult(False, hardest, counts, tuple(values))
            if step(values, cands):
                counts[level] = counts.get(level, 0) + 1
                if hardest is None or level > hardest:
                    hardest = level
                break
        else:
            return GradeResult(False, hardest, counts, tuple(values))
    return GradeResult(True, hardest, counts, tuple(values))

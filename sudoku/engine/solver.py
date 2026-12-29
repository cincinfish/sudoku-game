"""位元遮罩回溯解題器：每次挑候選數字最少的空格先試。

用途：產生隨機完整答案、數題目有幾組解、從題目算出唯一答案。
"""

from __future__ import annotations

import random
from typing import Sequence

from .board import ALL_DIGITS, BOX, CELLS, COL, ROW


class _Search:
    def __init__(self, grid: Sequence[int]):
        if len(grid) != CELLS:
            raise ValueError(f"盤面必須剛好 81 格，收到 {len(grid)} 格")
        self.cells = list(grid)
        self.rows = [0] * 9
        self.cols = [0] * 9
        self.boxes = [0] * 9
        self.consistent = True
        for i, v in enumerate(self.cells):
            if not v:
                continue
            if isinstance(v, bool) or not isinstance(v, int) or not 1 <= v <= 9:
                raise ValueError(f"第 {i} 格的值 {v!r} 不是 0–9 的整數")
            b = 1 << (v - 1)
            r, c, x = ROW[i], COL[i], BOX[i]
            if (self.rows[r] | self.cols[c] | self.boxes[x]) & b:
                self.consistent = False  # 題目本身就有重複數字 → 無解
            self.rows[r] |= b
            self.cols[c] |= b
            self.boxes[x] |= b
        self.empties = [i for i in range(CELLS) if not self.cells[i]]
        self.found = 0
        self.first: list[int] | None = None

    def run(self, limit: int, rng: random.Random | None) -> int:
        if self.consistent:
            self._search(len(self.empties), limit, rng)
        return self.found

    def _search(self, remaining: int, limit: int, rng: random.Random | None) -> bool:
        """回傳 True 代表已找到 limit 組解，可以停了。"""
        if remaining == 0:
            self.found += 1
            if self.first is None:
                self.first = self.cells.copy()
            return self.found >= limit
        cells, rows, cols, boxes = self.cells, self.rows, self.cols, self.boxes
        best, best_mask, best_n = -1, 0, 10
        for i in self.empties:
            if cells[i]:
                continue
            m = ALL_DIGITS & ~(rows[ROW[i]] | cols[COL[i]] | boxes[BOX[i]])
            n = m.bit_count()
            if n < best_n:
                best, best_mask, best_n = i, m, n
                if n <= 1:
                    break
        if best_n == 0:
            return False
        order = [1 << k for k in range(9) if best_mask >> k & 1]
        if rng is not None:
            rng.shuffle(order)
        r, c, x = ROW[best], COL[best], BOX[best]
        for b in order:
            cells[best] = b.bit_length()
            rows[r] |= b
            cols[c] |= b
            boxes[x] |= b
            if self._search(remaining - 1, limit, rng):
                return True
            rows[r] ^= b
            cols[c] ^= b
            boxes[x] ^= b
        cells[best] = 0
        return False


def count_solutions(grid: Sequence[int], limit: int = 2) -> int:
    """數解的數量，數到 limit 就停。預設 2，足以判斷是否唯一解。"""
    if limit < 1:
        raise ValueError("limit 必須 ≥ 1")
    return _Search(grid).run(limit, None)


def solve(grid: Sequence[int]) -> list[int] | None:
    """回傳任一組解；無解時回傳 None。"""
    search = _Search(grid)
    search.run(1, None)
    return search.first


def solve_unique(grid: Sequence[int]) -> list[int]:
    """回傳唯一解；無解或不只一組解都丟出 ValueError。"""
    search = _Search(grid)
    n = search.run(2, None)
    if n != 1 or search.first is None:
        raise ValueError("題目無解" if n == 0 else "題目不只一組解")
    return search.first


def random_solution(rng: random.Random) -> list[int]:
    """用指定的亂數產生器產生一組隨機完整答案（同一個種子結果相同）。"""
    search = _Search([0] * CELLS)
    search.run(1, rng)
    if search.first is None:  # 空盤一定有解；走到這裡代表程式有錯
        raise RuntimeError("空盤找不到解")
    return search.first

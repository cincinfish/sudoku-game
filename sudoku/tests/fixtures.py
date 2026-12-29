"""測試共用的題目與假時鐘。"""

from __future__ import annotations

from sudoku.engine.board import parse_grid
from sudoku.engine.generator import Difficulty, Puzzle

# 只靠 Naked Single 就能解完的題目與它的唯一解
PUZZLE_TEXT = "87..5....2..468....63....2.3...2...71..3.7..45...9...2.2....93....146..8....3..56"
SOLUTION_TEXT = "871253649259468713463719825386524197192387564547691382624875931935146278718932456"
PUZZLE = parse_grid(PUZZLE_TEXT)
SOLUTION = parse_grid(SOLUTION_TEXT)


def sample_puzzle() -> Puzzle:
    return Puzzle(tuple(PUZZLE), tuple(SOLUTION), Difficulty.NORMAL, seed=0)


class FakeClock:
    def __init__(self, start: float = 1000.0):
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds

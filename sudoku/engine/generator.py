"""出題：隨機完整答案 → 依難度挖空 → 確認難度。

挖空時以中心點對稱成對挖。每挖一對就用邏輯解題器確認「只用這個難度允許的技巧
仍然解得完」，解不完就放回去。能用邏輯解完代表只有一組解，所以同時保證唯一解。

同一個難度＋種子（題目編號）在同一版程式下一定產生同一題。
"""

from __future__ import annotations

import random
import re
import secrets
from dataclasses import dataclass
from enum import Enum

from .board import CELLS
from .grader import Technique, grade
from .solver import random_solution

MAX_SEED = 10**8  # 題目編號的數字部分：0–99999999


class Difficulty(Enum):
    EASY = "easy"
    NORMAL = "normal"
    HARD = "hard"

    @property
    def label(self) -> str:
        return _DIFFICULTY_LABELS[self]

    @property
    def letter(self) -> str:
        return _DIFFICULTY_LETTERS[self]

    @classmethod
    def from_letter(cls, letter: str) -> "Difficulty":
        for difficulty, value in _DIFFICULTY_LETTERS.items():
            if value == letter.upper():
                return difficulty
        raise ValueError(f"未知的難度代號 {letter!r}")


_DIFFICULTY_LABELS = {Difficulty.EASY: "簡單", Difficulty.NORMAL: "普通", Difficulty.HARD: "困難"}
_DIFFICULTY_LETTERS = {Difficulty.EASY: "E", Difficulty.NORMAL: "N", Difficulty.HARD: "H"}


@dataclass(frozen=True)
class DifficultySpec:
    min_clues: int
    max_clues: int
    dig_level: Technique  # 挖空時：只用到這個等級（含）以下的技巧要解得完
    min_level: Technique  # 成品：至少要用到這個等級的技巧


SPECS = {
    Difficulty.EASY: DifficultySpec(36, 40, Technique.NAKED_SINGLE, Technique.NAKED_SINGLE),
    Difficulty.NORMAL: DifficultySpec(30, 35, Technique.HIDDEN_SINGLE, Technique.HIDDEN_SINGLE),
    Difficulty.HARD: DifficultySpec(25, 29, Technique.HIDDEN_PAIR, Technique.LOCKED_CANDIDATES),
}


@dataclass(frozen=True)
class Puzzle:
    puzzle: tuple[int, ...]
    solution: tuple[int, ...]
    difficulty: Difficulty
    seed: int
    hardest: Technique | None = None
    attempts: int = 0  # 第幾次嘗試才產生成功（量測用）

    @property
    def clues(self) -> int:
        return CELLS - self.puzzle.count(0)

    @property
    def puzzle_id(self) -> str:
        return make_puzzle_id(self.difficulty, self.seed)


class GenerationError(RuntimeError):
    pass


_ID_PATTERN = re.compile(r"^\s*#?\s*([EeNnHh])\s*-\s*(\d{1,8})\s*$")


def make_puzzle_id(difficulty: Difficulty, seed: int) -> str:
    return f"{difficulty.letter}-{seed}"


def parse_puzzle_id(text: str) -> tuple[Difficulty, int]:
    """'N-12345' → (Difficulty.NORMAL, 12345)。格式錯誤丟出 ValueError。"""
    match = _ID_PATTERN.match(text)
    if not match:
        raise ValueError("題目編號格式是 E-123、N-123 或 H-123")
    return Difficulty.from_letter(match.group(1)), int(match.group(2))


def new_seed() -> int:
    return secrets.randbelow(MAX_SEED)


def _symmetric_pairs(rng: random.Random) -> list[tuple[int, ...]]:
    pairs = [(i, CELLS - 1 - i) if i != 40 else (40,) for i in range(41)]
    rng.shuffle(pairs)
    return pairs


def _dig(solution: list[int], spec: DifficultySpec, rng: random.Random) -> list[int] | None:
    puzzle = list(solution)
    clues = CELLS
    target = rng.randint(spec.min_clues, spec.max_clues)
    for cells in _symmetric_pairs(rng):
        if clues <= target:
            break
        if clues - len(cells) < spec.min_clues:
            continue
        for i in cells:
            puzzle[i] = 0
        if grade(puzzle, spec.dig_level).solved:
            clues -= len(cells)
        else:
            for i in cells:
                puzzle[i] = solution[i]
    return puzzle if clues <= spec.max_clues else None


def generate(difficulty: Difficulty, seed: int | None = None, max_attempts: int = 500) -> Puzzle:
    """產生一題。seed 不給就隨機選；給了就能重現同一題。"""
    if seed is None:
        seed = new_seed()
    if isinstance(seed, bool) or not isinstance(seed, int) or not 0 <= seed < MAX_SEED:
        raise ValueError(f"seed 必須是 0–{MAX_SEED - 1} 的整數，收到 {seed!r}")
    spec = SPECS[difficulty]
    rng = random.Random(f"sudoku:{difficulty.value}:{seed}")
    for attempt in range(1, max_attempts + 1):
        solution = random_solution(rng)
        puzzle = _dig(solution, spec, rng)
        if puzzle is None:
            continue
        result = grade(puzzle, spec.dig_level)
        if not result.solved or result.hardest is None or result.hardest < spec.min_level:
            continue
        return Puzzle(tuple(puzzle), tuple(solution), difficulty, seed, result.hardest, attempt)
    raise GenerationError(
        f"嘗試 {max_attempts} 次仍產生不出{difficulty.label}題目（編號 {make_puzzle_id(difficulty, seed)}）"
    )

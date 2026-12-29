import unittest

from sudoku.engine.board import ALL_DIGITS, BOXES, CELLS, COLS, ROWS, bit
from sudoku.engine.grader import (
    Technique,
    grade,
    hidden_pair,
    hidden_single,
    locked_candidates,
    naked_pair,
    naked_single,
)
from sudoku.engine.solver import count_solutions, solve_unique
from sudoku.tests.fixtures import PUZZLE, SOLUTION


def blank_state():
    """沒有任何數字、每格候選 1–9 的狀態，方便手動布置技巧情境。"""
    return [0] * CELLS, [ALL_DIGITS] * CELLS


class TechniqueTest(unittest.TestCase):
    def test_naked_single(self):
        values, cands = blank_state()
        cands[10] = bit(7)
        self.assertTrue(naked_single(values, cands))
        self.assertEqual(values[10], 7)
        self.assertEqual(cands[10], 0)
        for peer in (11, 19, 37, 9):  # 同列、同宮、同行
            self.assertFalse(cands[peer] & bit(7))

    def test_hidden_single(self):
        values, cands = blank_state()
        for i in ROWS[0][1:]:  # 第一列只有第 0 格能放 5
            cands[i] &= ~bit(5)
        self.assertTrue(hidden_single(values, cands))
        self.assertEqual(values[0], 5)

    def test_pointing(self):
        values, cands = blank_state()
        for i in BOXES[0]:
            if i not in ROWS[0]:  # 左上宮的 1 只在第一列
                cands[i] &= ~bit(1)
        self.assertTrue(locked_candidates(values, cands))
        for i in ROWS[0][3:]:
            self.assertFalse(cands[i] & bit(1), f"第 {i} 格應該刪掉 1")
        for i in ROWS[0][:3]:
            self.assertTrue(cands[i] & bit(1))

    def test_claiming(self):
        values, cands = blank_state()
        for i in ROWS[0][3:]:  # 第一列的 1 只在左上宮
            cands[i] &= ~bit(1)
        self.assertTrue(locked_candidates(values, cands))
        for i in BOXES[0]:
            if i in ROWS[0]:
                self.assertTrue(cands[i] & bit(1))
            else:
                self.assertFalse(cands[i] & bit(1), f"第 {i} 格應該刪掉 1")

    def test_naked_pair(self):
        values, cands = blank_state()
        pair = bit(1) | bit(2)
        cands[0] = cands[1] = pair
        self.assertTrue(naked_pair(values, cands))
        changed = [i for i in ROWS[0][2:] if not cands[i] & pair]
        self.assertTrue(changed, "同列其他格應該刪掉 1 和 2")
        self.assertEqual(cands[0], pair)
        self.assertEqual(cands[1], pair)

    def test_hidden_pair(self):
        values, cands = blank_state()
        for i in ROWS[0][2:]:  # 第一列的 1、2 只在第 0、1 格
            cands[i] &= ~(bit(1) | bit(2))
        self.assertTrue(hidden_pair(values, cands))
        self.assertEqual(cands[0], bit(1) | bit(2))
        self.assertEqual(cands[1], bit(1) | bit(2))

    def test_no_progress_returns_false(self):
        values, cands = blank_state()
        for step in (naked_single, hidden_single, locked_candidates, naked_pair, hidden_pair):
            self.assertFalse(step(values, cands), step.__name__)


class GradeTest(unittest.TestCase):
    def test_easy_puzzle_needs_only_naked_singles(self):
        result = grade(PUZZLE)
        self.assertTrue(result.solved)
        self.assertEqual(result.hardest, Technique.NAKED_SINGLE)
        self.assertEqual(list(result.values), SOLUTION)

    def test_max_level_limits_techniques(self):
        values = list(PUZZLE)
        result = grade(values, Technique.NAKED_SINGLE)
        self.assertTrue(result.solved)

    def test_stuck_when_techniques_not_enough(self):
        empty = [0] * CELLS
        result = grade(empty)
        self.assertFalse(result.solved)
        self.assertIsNone(result.hardest)

    def test_rejects_conflicting_puzzle(self):
        grid = [0] * CELLS
        grid[0] = grid[COLS[0][1]] = 4
        with self.assertRaises(ValueError):
            grade(grid)

    def test_solved_puzzles_have_unique_solution(self):
        result = grade(PUZZLE)
        self.assertEqual(count_solutions(PUZZLE), 1)
        self.assertEqual(list(result.values), solve_unique(PUZZLE))


if __name__ == "__main__":
    unittest.main()

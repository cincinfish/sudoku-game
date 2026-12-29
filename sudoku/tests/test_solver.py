import random
import unittest

from sudoku.engine.board import BOX, CELLS, PEERS, ROW, is_solution, parse_grid, format_grid
from sudoku.engine.solver import count_solutions, random_solution, solve, solve_unique
from sudoku.tests.fixtures import PUZZLE, SOLUTION


def find_unavoidable_rectangle(grid):
    """找 4 格：兩列（同一帶）× 兩行，跨兩個宮，數字呈 a b / b a 交錯。"""
    for r1 in range(9):
        for r2 in range(r1 + 1, (r1 // 3) * 3 + 3):
            for c1 in range(9):
                for c2 in range(c1 + 1, 9):
                    if c1 // 3 == c2 // 3:
                        continue
                    a, b = grid[r1 * 9 + c1], grid[r1 * 9 + c2]
                    if grid[r2 * 9 + c1] == b and grid[r2 * 9 + c2] == a:
                        return [r1 * 9 + c1, r1 * 9 + c2, r2 * 9 + c1, r2 * 9 + c2]
    return None


class SolverTest(unittest.TestCase):
    def test_solves_known_puzzle(self):
        self.assertEqual(solve_unique(PUZZLE), SOLUTION)
        self.assertTrue(is_solution(SOLUTION))

    def test_solution_keeps_givens(self):
        result = solve(PUZZLE)
        for i in range(CELLS):
            if PUZZLE[i]:
                self.assertEqual(result[i], PUZZLE[i])

    def test_empty_grid_has_multiple_solutions(self):
        self.assertEqual(count_solutions([0] * CELLS), 2)
        self.assertEqual(count_solutions([0] * CELLS, limit=5), 5)

    def test_conflicting_givens_have_no_solution(self):
        grid = [0] * CELLS
        grid[0] = grid[1] = 5
        self.assertEqual(count_solutions(grid), 0)
        self.assertIsNone(solve(grid))
        with self.assertRaises(ValueError):
            solve_unique(grid)

    def test_unavoidable_rectangle_gives_two_solutions(self):
        rng = random.Random(7)
        for _ in range(20):
            grid = random_solution(rng)
            cells = find_unavoidable_rectangle(grid)
            if cells:
                for i in cells:
                    grid[i] = 0
                self.assertEqual(count_solutions(grid), 2)
                with self.assertRaises(ValueError):
                    solve_unique(grid)
                return
        self.fail("20 組隨機答案裡都找不到可以造出兩組解的矩形")

    def test_random_solution_is_valid_and_reproducible(self):
        a = random_solution(random.Random(42))
        b = random_solution(random.Random(42))
        c = random_solution(random.Random(43))
        self.assertTrue(is_solution(a))
        self.assertEqual(a, b)
        self.assertNotEqual(a, c)

    def test_rejects_bad_input(self):
        with self.assertRaises(ValueError):
            count_solutions([0] * 80)
        with self.assertRaises(ValueError):
            count_solutions([10] + [0] * 80)
        with self.assertRaises(ValueError):
            count_solutions([0] * CELLS, limit=0)


class BoardHelpersTest(unittest.TestCase):
    def test_peers(self):
        self.assertTrue(all(len(p) == 20 for p in PEERS))
        self.assertIn(8, PEERS[0])  # 同列
        self.assertIn(72, PEERS[0])  # 同行
        self.assertIn(20, PEERS[0])  # 同宮
        self.assertNotIn(0, PEERS[0])
        self.assertEqual(BOX[80], 8)
        self.assertEqual(ROW[80], 8)

    def test_parse_and_format_roundtrip(self):
        text = format_grid(PUZZLE)
        self.assertEqual(parse_grid(text), PUZZLE)
        self.assertEqual(parse_grid(text.replace(".", "0")), PUZZLE)
        with self.assertRaises(ValueError):
            parse_grid(text[:-1])
        with self.assertRaises(ValueError):
            parse_grid(text[:-1] + "x")


if __name__ == "__main__":
    unittest.main()

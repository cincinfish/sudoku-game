import unittest

from sudoku.engine.board import CELLS, is_solution
from sudoku.engine.generator import (
    SPECS,
    Difficulty,
    generate,
    make_puzzle_id,
    parse_puzzle_id,
)
from sudoku.engine.grader import grade
from sudoku.engine.solver import count_solutions

SEEDS = range(8)


class GeneratorTest(unittest.TestCase):
    def test_puzzles_match_their_difficulty(self):
        for difficulty in Difficulty:
            spec = SPECS[difficulty]
            for seed in SEEDS:
                with self.subTest(difficulty=difficulty.value, seed=seed):
                    p = generate(difficulty, seed)
                    self.assertTrue(is_solution(p.solution))
                    for i in range(CELLS):
                        if p.puzzle[i]:
                            self.assertEqual(p.puzzle[i], p.solution[i])
                    self.assertEqual(count_solutions(p.puzzle), 1)
                    self.assertGreaterEqual(p.clues, spec.min_clues)
                    self.assertLessEqual(p.clues, spec.max_clues)
                    result = grade(p.puzzle)
                    self.assertTrue(result.solved)
                    self.assertGreaterEqual(result.hardest, spec.min_level)
                    self.assertLessEqual(result.hardest, spec.dig_level)

    def test_same_seed_same_puzzle(self):
        for difficulty in Difficulty:
            a = generate(difficulty, 12345)
            b = generate(difficulty, 12345)
            c = generate(difficulty, 12346)
            self.assertEqual(a.puzzle, b.puzzle)
            self.assertNotEqual(a.puzzle, c.puzzle)

    def test_difficulties_differ_for_same_seed(self):
        self.assertNotEqual(generate(Difficulty.EASY, 5).puzzle, generate(Difficulty.HARD, 5).puzzle)

    def test_puzzle_id_roundtrip(self):
        p = generate(Difficulty.HARD, 777)
        self.assertEqual(p.puzzle_id, "H-777")
        self.assertEqual(parse_puzzle_id("H-777"), (Difficulty.HARD, 777))
        self.assertEqual(parse_puzzle_id(" #n - 42 "), (Difficulty.NORMAL, 42))
        self.assertEqual(make_puzzle_id(Difficulty.EASY, 0), "E-0")
        for bad in ("", "X-1", "N-", "N-123456789", "N1", "N-1a"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_puzzle_id(bad)

    def test_rejects_bad_seed(self):
        for bad in (-1, 10**8, 1.5, True):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                generate(Difficulty.EASY, bad)


if __name__ == "__main__":
    unittest.main()

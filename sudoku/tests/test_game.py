import unittest

from sudoku.engine.board import CELLS, PEERS, bit
from sudoku.engine.game import (
    HINT_PENALTY,
    MAX_LIVES,
    MISTAKE_PENALTY,
    Game,
    GameStateError,
    PlaceResult,
    Status,
)
from sudoku.tests.fixtures import PUZZLE, SOLUTION, FakeClock, sample_puzzle

EMPTY = [i for i in range(CELLS) if not PUZZLE[i]]


def wrong_digit(i: int, game: Game) -> int:
    """這格的錯誤答案，而且不是已經填滿 9 個的數字。"""
    for d in range(1, 10):
        if d != SOLUTION[i] and game.remaining(d) > 0:
            return d
    raise AssertionError("找不到錯誤答案")


class GameTest(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.game = Game(sample_puzzle(), clock=self.clock)

    def test_wrong_costs_life_and_ten_seconds(self):
        i = EMPTY[0]
        result = self.game.place(i, wrong_digit(i, self.game))
        self.assertIs(result, PlaceResult.WRONG)
        self.assertEqual(self.game.lives, MAX_LIVES - 1)
        self.assertEqual(self.game.mistakes, 1)
        self.assertEqual(self.game.penalty_seconds, MISTAKE_PENALTY)
        self.assertEqual(self.game.board.values[i], 0, "錯誤的數字不能留在盤面")
        self.clock.advance(3.7)
        self.assertEqual(self.game.display_seconds(), 3 + MISTAKE_PENALTY)

    def test_wrong_keeps_notes(self):
        i = EMPTY[0]
        self.game.toggle_note(i, 4)
        self.game.place(i, wrong_digit(i, self.game))
        self.assertEqual(self.game.board.notes[i], bit(4))

    def test_five_mistakes_lose_and_stop_clock(self):
        i = EMPTY[0]
        for _ in range(MAX_LIVES):
            self.game.place(i, wrong_digit(i, self.game))
        self.assertIs(self.game.status, Status.LOST)
        self.assertEqual(self.game.lives, 0)
        frozen = self.game.display_seconds()
        self.clock.advance(60)
        self.assertEqual(self.game.display_seconds(), frozen)
        with self.assertRaises(GameStateError):
            self.game.place(i, SOLUTION[i])
        with self.assertRaises(GameStateError):
            self.game.toggle_note(i, 1)

    def test_correct_locks_cell_and_clears_peer_notes(self):
        i = EMPTY[0]
        d = SOLUTION[i]
        peer = next(p for p in PEERS[i] if not PUZZLE[p])
        other = next(x for x in range(1, 10) if x != d)
        self.game.toggle_note(i, other)
        self.game.toggle_note(peer, d)
        self.game.toggle_note(peer, other)
        self.assertIs(self.game.place(i, d), PlaceResult.CORRECT)
        self.assertEqual(self.game.board.values[i], d)
        self.assertEqual(self.game.board.notes[i], 0)
        self.assertEqual(self.game.board.notes[peer], bit(other), "只刪掉同一個數字的筆記")
        self.assertTrue(self.game.is_locked(i))
        self.assertIs(self.game.place(i, d), PlaceResult.IGNORED)
        self.assertEqual(self.game.lives, MAX_LIVES)

    def test_given_cell_is_ignored(self):
        given = next(i for i in range(CELLS) if PUZZLE[i])
        self.assertIs(self.game.place(given, 1), PlaceResult.IGNORED)
        self.assertFalse(self.game.toggle_note(given, 1))
        self.assertEqual(self.game.lives, MAX_LIVES)

    def test_notes_toggle(self):
        i = EMPTY[0]
        self.assertTrue(self.game.toggle_note(i, 3))
        self.assertTrue(self.game.toggle_note(i, 9))
        self.assertEqual(self.game.board.notes[i], bit(3) | bit(9))
        self.game.toggle_note(i, 3)
        self.assertEqual(self.game.board.notes[i], bit(9))
        self.assertTrue(self.game.clear_notes(i))
        self.assertEqual(self.game.board.notes[i], 0)
        self.assertFalse(self.game.clear_notes(i))

    def test_completed_digit_is_ignored_without_penalty(self):
        d = 1
        for i in EMPTY:
            if SOLUTION[i] == d:
                self.game.place(i, d)
        self.assertEqual(self.game.remaining(d), 0)
        target = next(i for i in EMPTY if not self.game.board.values[i])
        self.assertIs(self.game.place(target, d), PlaceResult.IGNORED)
        self.assertEqual(self.game.lives, MAX_LIVES)

    def test_filling_everything_wins_and_stops_clock(self):
        self.clock.advance(100)
        for i in EMPTY:
            self.game.place(i, SOLUTION[i])
        self.assertIs(self.game.status, Status.WON)
        self.assertEqual(self.game.display_seconds(), 100)
        self.clock.advance(50)
        self.assertEqual(self.game.display_seconds(), 100)
        self.assertFalse(self.game.in_progress)

    def test_pause_stops_clock(self):
        self.clock.advance(5)
        self.game.pause()
        self.clock.advance(100)
        self.assertEqual(self.game.play_seconds(), 5)
        with self.assertRaises(GameStateError):
            self.game.pause()
        with self.assertRaises(GameStateError):
            self.game.place(EMPTY[0], SOLUTION[EMPTY[0]])
        self.game.resume()
        self.clock.advance(2)
        self.assertEqual(self.game.play_seconds(), 7)
        with self.assertRaises(GameStateError):
            self.game.resume()

    def test_hint_reveals_preferred_empty_cell(self):
        i = EMPTY[5]
        self.assertEqual(self.game.hint(preferred=i), i)
        self.assertEqual(self.game.board.values[i], SOLUTION[i])
        self.assertEqual(self.game.hints, 1)
        self.assertEqual(self.game.penalty_seconds, HINT_PENALTY)
        self.assertIn(i, self.game.hinted)
        given = next(x for x in range(CELLS) if PUZZLE[x])
        j = self.game.hint(preferred=given)
        self.assertNotEqual(j, given)
        self.assertEqual(self.game.board.values[j], SOLUTION[j])
        self.assertEqual(self.game.penalty_seconds, 2 * HINT_PENALTY)

    def test_restart_resets_everything(self):
        i = EMPTY[0]
        self.game.place(i, wrong_digit(i, self.game))
        self.game.place(EMPTY[1], SOLUTION[EMPTY[1]])
        self.game.hint()
        self.clock.advance(30)
        self.game.restart()
        self.assertEqual(self.game.board.values, list(PUZZLE))
        self.assertEqual(self.game.lives, MAX_LIVES)
        self.assertEqual(self.game.penalty_seconds, 0)
        self.assertEqual(self.game.hints, 0)
        self.assertEqual(self.game.display_seconds(), 0)
        self.assertIs(self.game.status, Status.PLAYING)

    def test_input_validation(self):
        with self.assertRaises(ValueError):
            self.game.place(81, 1)
        with self.assertRaises(ValueError):
            self.game.place(0, 10)
        with self.assertRaises(ValueError):
            self.game.place(True, 1)


class SaveTest(unittest.TestCase):
    def make_played_game(self, clock):
        game = Game(sample_puzzle(), clock=clock)
        game.place(EMPTY[0], SOLUTION[EMPTY[0]])
        game.place(EMPTY[1], wrong_digit(EMPTY[1], game))
        game.toggle_note(EMPTY[2], 4)
        game.toggle_note(EMPTY[2], 6)
        game.hint(preferred=EMPTY[3])
        clock.advance(42.5)
        return game

    def test_roundtrip_restores_state_paused(self):
        clock = FakeClock()
        game = self.make_played_game(clock)
        data = game.to_dict()
        loaded = Game.from_dict(data, clock=clock)
        self.assertIs(loaded.status, Status.PAUSED)
        self.assertEqual(loaded.board.values, game.board.values)
        self.assertEqual(loaded.board.notes, game.board.notes)
        self.assertEqual(loaded.board.given, game.board.given)
        self.assertEqual(loaded.lives, game.lives)
        self.assertEqual(loaded.penalty_seconds, game.penalty_seconds)
        self.assertEqual(loaded.hinted, game.hinted)
        self.assertEqual(loaded.display_seconds(), game.display_seconds())
        self.assertEqual(loaded.puzzle.solution, tuple(SOLUTION))
        clock.advance(100)
        self.assertEqual(loaded.play_seconds(), 42, "讀檔後在按繼續前不計時")
        loaded.resume()
        clock.advance(8)
        self.assertEqual(loaded.play_seconds(), 50)

    def test_rejects_tampered_saves(self):
        clock = FakeClock()
        base = self.make_played_game(clock).to_dict()
        wrong_value = list(base["values"])
        wrong_value[EMPTY[4]] = str(wrong_digit(EMPTY[4], Game(sample_puzzle())))
        cases = {
            "命被改多": {**base, "lives": 5},
            "罰時被改少": {**base, "penalty_seconds": 0},
            "填了錯的數字": {**base, "values": "".join(wrong_value)},
            "版本不對": {**base, "version": 99},
            "缺欄位": {k: v for k, v in base.items() if k != "notes"},
            "時間是負的": {**base, "elapsed": -1},
            "筆記格數不對": {**base, "notes": [0] * 80},
        }
        for name, data in cases.items():
            with self.subTest(name), self.assertRaises(ValueError):
                Game.from_dict(data, clock=clock)

    def test_finished_game_cannot_be_saved(self):
        clock = FakeClock()
        game = Game(sample_puzzle(), clock=clock)
        for i in EMPTY:
            game.place(i, SOLUTION[i])
        with self.assertRaises(GameStateError):
            game.to_dict()


if __name__ == "__main__":
    unittest.main()

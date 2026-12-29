"""網頁版的 Python 橋接層（web/sudoku_web.py）與打包腳本（scripts/build_web.py）。

橋接層在瀏覽器裡跑在 Pyodide 上；這裡用一般的 Python 測同一份程式碼。
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


bridge = _load("sudoku_web", ROOT / "web" / "sudoku_web.py")
build_web = _load("build_web", ROOT / "scripts" / "build_web.py")


def call(name: str, *args):
    return json.loads(getattr(bridge, name)(*args))


class WebBridgeTest(unittest.TestCase):
    def test_same_puzzle_as_desktop(self):
        from sudoku.engine.generator import Difficulty, generate

        state = call("new_game", "normal", 2024)
        self.assertEqual(state["puzzle_id"], "N-2024")
        self.assertEqual(tuple(state["values"]), generate(Difficulty.NORMAL, 2024).puzzle)

    def test_place_wrong_then_right(self):
        from sudoku.engine.generator import Difficulty, generate

        solution = generate(Difficulty.EASY, 5).solution
        state = call("new_game", "easy", 5)
        i = state["values"].index(0)
        wrong = next(d for d in range(1, 10) if d != solution[i])
        state = call("place", i, wrong)
        self.assertEqual((state["result"], state["lives"], state["penalty"], state["values"][i]), ("wrong", 4, 10, 0))
        state = call("place", i, solution[i])
        self.assertEqual((state["result"], state["values"][i]), ("correct", solution[i]))

    def test_notes_hint_pause(self):
        state = call("new_game", "easy", 6)
        i = state["values"].index(0)
        state = call("toggle_note", i, 3)
        self.assertEqual((state["result"], state["notes"][i]), ("changed", 1 << 2))
        state = call("clear_notes", i)
        self.assertEqual(state["notes"][i], 0)
        state = call("hint", i)
        self.assertEqual((state["index"], state["hints"], state["penalty"]), (i, 1, 30))
        self.assertIn(i, state["hinted"])
        self.assertEqual(call("toggle_pause")["status"], "paused")
        self.assertEqual(call("toggle_pause")["status"], "playing")

    def test_save_round_trip(self):
        state = call("new_game", "hard", 7)
        state = call("pause")
        save = json.dumps(state["save"])
        summary = call("peek_save", save)
        self.assertEqual((summary["difficulty"], summary["lives"]), ("hard", 5))
        loaded = call("load", save)
        self.assertEqual((loaded["puzzle_id"], loaded["status"]), ("H-7", "paused"))
        with self.assertRaises(ValueError):
            bridge.peek_save(json.dumps({"version": 1}))

    def test_parse_id(self):
        self.assertEqual(call("parse_id", " h-12 "), {"difficulty": "hard", "seed": 12})
        with self.assertRaises(ValueError):
            bridge.parse_id("X-1")

    def test_info(self):
        info = call("info")
        self.assertEqual([d["value"] for d in info["difficulties"]], ["easy", "normal", "hard"])
        self.assertEqual((info["max_lives"], info["mistake_penalty"], info["hint_penalty"]), (5, 10, 30))


class BuildWebTest(unittest.TestCase):
    def test_build_contains_engine_and_bridge(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = build_web.DIST
            build_web.DIST = Path(tmp) / "dist"
            try:
                out = build_web.build()
            finally:
                build_web.DIST = original
            for name in build_web.WEB_FILES:
                self.assertTrue((out / name).is_file(), name)
            with zipfile.ZipFile(out / "py" / "sudoku.zip") as archive:
                names = set(archive.namelist())
            self.assertIn("sudoku_web.py", names)
            self.assertIn("sudoku/__init__.py", names)
            self.assertIn("sudoku/engine/game.py", names)
            self.assertFalse(any("ui/" in n or "tests/" in n for n in names), names)


if __name__ == "__main__":
    unittest.main()

"""畫面流程測試：會真的開視窗自動操作約 20 秒，預設跳過。

執行：SUDOKU_UI_TESTS=1 python -m unittest sudoku.tests.test_ui -v
（Windows PowerShell：$env:SUDOKU_UI_TESTS=1; python -m unittest sudoku.tests.test_ui -v）

紀錄與存檔寫在暫存資料夾，不會動到你真正的 ~/.sudoku。
"""

from __future__ import annotations

import os
import tempfile
import traceback
import unittest
from pathlib import Path

ENABLED = os.environ.get("SUDOKU_UI_TESTS") == "1"

try:
    import tkinter as tk
except ImportError:  # 沒有 Tk 的環境：只在要求跑畫面測試時才算失敗
    tk = None


@unittest.skipUnless(ENABLED, "設定 SUDOKU_UI_TESTS=1 才會跑畫面測試")
class UiFlowTest(unittest.TestCase):
    def setUp(self):
        if tk is None:
            self.fail("找不到 tkinter")
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_full_flow(self):
        first = self._run_phase(self._first_phase_steps, close_at_end=True)
        self.assertEqual(first, [], "第一段有錯誤")
        self.assertTrue((self.data_dir / "save.json").exists(), "關閉視窗時應該存檔")
        second = self._run_phase(self._second_phase_steps, close_at_end=False)
        self.assertEqual(second, [], "第二段有錯誤")

    # ---- 執行框架 ----

    def _run_phase(self, build_steps, close_at_end: bool) -> list[str]:
        from sudoku.ui.app import SudokuApp

        root = tk.Tk()
        errors: list[str] = []

        def report(*exc):
            errors.append("".join(traceback.format_exception(*exc)))

        root.report_callback_exception = report
        app = SudokuApp(root, data_dir=self.data_dir, auto_pause=False)
        steps = build_steps(root, app)

        def dialogs():
            return [
                w
                for w in root.winfo_children()
                if isinstance(w, tk.Toplevel) and w.winfo_exists() and w.winfo_ismapped()
            ]

        def run_next():
            if dialogs():
                root.after(200, run_next)
                return
            if not steps:
                root.after(300, app.close if close_at_end else root.destroy)
                return
            step = steps.pop(0)
            delay = 450
            try:
                delay = step() or 450
            except Exception:
                errors.append(f"[{step.__name__}]\n{traceback.format_exc()}")
            root.after(delay, run_next)

        root.after(500, run_next)
        root.after(60_000, root.destroy)  # 保險：最多 60 秒
        root.mainloop()
        return errors

    @staticmethod
    def _helpers(root, app):
        from sudoku.engine.board import CELLS
        from sudoku.ui.widgets import FlatButton

        def key(keysym):
            root.event_generate("<KeyPress>", keysym=keysym, when="now")

        def empty_cells():
            return [i for i in range(CELLS) if not app.game.board.values[i]]

        def wrong_digit(i):
            game = app.game
            return next(d for d in range(1, 10) if d != game.puzzle.solution[i] and game.remaining(d) > 0)

        def on_dialog(label, delay=300):
            def wait():
                found = [
                    w
                    for w in root.winfo_children()
                    if isinstance(w, tk.Toplevel) and w.winfo_exists() and w.winfo_ismapped()
                ]
                if not found:
                    root.after(100, wait)
                    return
                stack = [found[0]]
                while stack:
                    widget = stack.pop()
                    if isinstance(widget, FlatButton) and widget.cget("text") == label:
                        widget.invoke()
                        return
                    stack.extend(widget.winfo_children())
                found[0].destroy()
                raise AssertionError(f"對話框裡找不到「{label}」")

            root.after(delay, wait)

        return key, empty_cells, wrong_digit, on_dialog

    # ---- 第一段：開局、輸入、填錯、暫停、提示、取消開新局，最後關視窗 ----

    def _first_phase_steps(self, root, app):
        from sudoku.engine.game import MAX_LIVES, Status

        key, empty_cells, wrong_digit, on_dialog = self._helpers(root, app)
        memo = {}

        def start_by_id():
            app.start_from_id("X-1")
            assert app.menu.id_error.cget("text"), "編號格式錯誤要有提示"
            app.start_from_id("N-2024")
            assert app.game.puzzle.puzzle_id == "N-2024" and app.game.status is Status.PLAYING

        def keyboard_input():
            game = app.game
            cells = empty_cells()
            for i in cells[:5]:
                app.on_cell_click(i)
                key(str(game.puzzle.solution[i]))
            assert all(game.board.values[i] for i in cells[:5]), "鍵盤填數字"
            key("n")
            assert app.mode == "note", "N 切到筆記模式"
            app.on_cell_click(cells[6])
            key("3")
            key("7")
            assert game.board.notes[cells[6]] == (1 << 2) | (1 << 6), "筆記模式輸入"
            key("space")
            assert app.mode == "fill", "空白鍵切回填數字"
            start = app.selected
            key("Right")
            key("Left")
            assert app.selected == start, "方向鍵移動"

        def wrong_entry():
            game = app.game
            i = empty_cells()[0]
            app.on_cell_click(i)
            key(str(wrong_digit(i)))
            assert game.lives == MAX_LIVES - 1 and game.penalty_seconds == 10, "填錯扣命加時"
            assert game.board.values[i] == 0 and app.flash is not None, "錯的數字只閃一下"
            return 950

        def flash_gone():
            assert app.flash is None, "紅閃會消失"

        def pause():
            key("p")
            assert app.game.status is Status.PAUSED
            memo["t"] = app.game.play_seconds()
            return 1300

        def paused_time_frozen():
            assert app.game.play_seconds() == memo["t"], "暫停時不計時"
            app.on_cell_click(None)
            assert app.game.status is Status.PLAYING, "點盤面繼續"

        def hint():
            game = app.game
            i = empty_cells()[2]
            app.on_cell_click(i)
            app.use_hint()
            assert game.board.values[i] == game.puzzle.solution[i] and game.hints == 1, "提示"

        def keep_playing():
            on_dialog("繼續玩")
            app.request_new_game()
            assert app.game.status is Status.PLAYING, "取消開新局後繼續玩"

        return [start_by_id, keyboard_input, wrong_entry, flash_gone, pause, paused_time_frozen, hint, keep_playing]

    # ---- 第二段：重開程式、繼續上次、過關、紀錄、失敗後重玩、失焦暫停 ----

    def _second_phase_steps(self, root, app):
        from sudoku.engine.game import MAX_LIVES, Status
        from sudoku.engine.generator import Difficulty

        key, empty_cells, wrong_digit, on_dialog = self._helpers(root, app)

        def continue_saved():
            assert app.menu.continue_button.winfo_ismapped(), "選單要有「繼續上次的遊戲」"
            app.continue_saved()
            game = app.game
            assert game.status is Status.PAUSED, "讀檔後先暫停"
            assert game.lives == MAX_LIVES - 1 and game.hints == 1, "命和提示有保留"
            app.toggle_pause()

        def win():
            game = app.game
            on_dialog("新遊戲", delay=800)
            for i in empty_cells():
                app.on_cell_click(i)
                app.input_digit(game.puzzle.solution[i])
            assert game.status is Status.WON
            return 1500

        def records_updated():
            assert app.screen == "menu"
            assert not app.menu.continue_button.winfo_ismapped(), "過關後不留存檔"
            assert app.records.stats[Difficulty.NORMAL].won == 1, "紀錄更新"

        def lose_then_restart():
            app.start_new(Difficulty.HARD, 7)
            game = app.game
            on_dialog("重玩這題", delay=1300)
            i = empty_cells()[0]
            app.on_cell_click(i)
            for _ in range(MAX_LIVES):
                app.input_digit(wrong_digit(i))
            assert game.status is Status.LOST
            return 2200

        def restarted():
            game = app.game
            assert game.status is Status.PLAYING and game.lives == MAX_LIVES, "重玩全部歸零"
            assert game.display_seconds() <= 1

        def auto_pause_on_focus_loss():
            app.auto_pause = True
            original = root.focus_get
            root.focus_get = lambda: None
            try:
                app._check_focus()
            finally:
                root.focus_get = original
            assert app.game.status is Status.PAUSED, "切到別的程式時自動暫停"

        return [continue_saved, win, records_updated, lose_then_restart, restarted, auto_pause_on_focus_loss]


if __name__ == "__main__":
    unittest.main()

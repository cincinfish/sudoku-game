"""主控：畫面切換、鍵盤滑鼠輸入、計時刷新、自動存檔、紀錄。"""

from __future__ import annotations

import time
import tkinter as tk
from pathlib import Path
from typing import Callable

from ..engine.board import DIGITS
from ..engine.game import HINT_PENALTY, MAX_LIVES, MISTAKE_PENALTY, Game, PlaceResult, Status
from ..engine.generator import Difficulty, GenerationError, generate, parse_puzzle_id
from ..storage import (
    RECORDS_FILE,
    CorruptDataError,
    DifficultyStats,
    Records,
    data_dir,
    delete_save,
    quarantine_save,
    read_save,
    write_save,
)
from .board_view import BoardView
from .menu import MenuScreen
from .panel import FILL, NOTE, SidePanel, TopBar
from .theme import COLORS, Theme, format_time
from .widgets import ask_choice

FLASH_MS = 800  # 填錯紅閃多久
END_DIALOG_DELAY_MS = 350  # 結束後多久跳結算（填錯結束時改用 FLASH_MS）
AUTOSAVE_SECONDS = 10  # 進行中每隔幾秒自動存一次（每次操作也會存）
TICK_MS = 200  # 計時器刷新間隔
FOCUS_CHECK_MS = 150  # 失焦後多久確認是不是真的切到別的程式
WARNING_DELAY_MS = 150  # 警告對話框延後顯示，等主視窗排好版

MENU, PLAY = "menu", "play"

ARROWS = {
    "Up": (-1, 0),
    "Down": (1, 0),
    "Left": (0, -1),
    "Right": (0, 1),
    "KP_Up": (-1, 0),
    "KP_Down": (1, 0),
    "KP_Left": (0, -1),
    "KP_Right": (0, 1),
}
DIGIT_KEYSYMS = {str(d): d for d in DIGITS} | {f"KP_{d}": d for d in DIGITS}


def digit_from_event(event: tk.Event) -> int | None:
    digit = DIGIT_KEYSYMS.get(event.keysym)
    if digit is not None:
        return digit
    char = event.char
    if isinstance(char, str) and len(char) == 1 and char in "123456789":
        return int(char)
    return None


class SudokuApp:
    def __init__(
        self,
        root: tk.Tk,
        *,
        data_dir: Path | None = None,
        clock: Callable[[], float] = time.monotonic,
        auto_pause: bool = True,
    ):
        self.root = root
        self.data_dir = data_dir
        self.clock = clock
        self.auto_pause = auto_pause
        self.theme = Theme(root)

        self.game: Game | None = None
        self.selected: int | None = None
        self.mode = FILL
        self.flash: tuple[int, int] | None = None
        self.screen = MENU
        self._flash_job: str | None = None
        self._end_job: str | None = None
        self._tick_job: str | None = None
        self._last_save = float("-inf")
        self._save_error_shown = False
        self._busy = False
        self._closed = False
        self._pending_warnings: list[tuple[str, str]] = []
        self._showing_warning = False

        root.title("數獨")
        root.configure(bg=COLORS["window"])
        root.resizable(False, False)

        self.records = self._load_records()

        px = self.theme.px
        self.play = tk.Frame(root, bg=COLORS["window"], padx=px(20), pady=px(16))
        self.top = TopBar(self.play, self.theme)
        self.top.pack(fill="x", pady=(0, px(12)))
        body = tk.Frame(self.play, bg=COLORS["window"])
        body.pack(anchor="nw")
        self.board_view = BoardView(body, self.theme, self.on_cell_click)
        self.board_view.pack(side="left", anchor="n")
        self.side = SidePanel(
            body,
            self.theme,
            on_mode=self.set_mode,
            on_digit=self.input_digit,
            on_clear=self.clear_notes,
            on_hint=self.use_hint,
            on_pause=self.toggle_pause,
            on_new=self.request_new_game,
        )
        self.side.pack(side="left", anchor="n", padx=(px(20), 0))
        self.menu = MenuScreen(
            root, self.theme, on_start=self.start_new, on_continue=self.continue_saved, on_start_id=self.start_from_id
        )

        # 視窗大小固定成遊戲畫面需要的大小，切換畫面時不會跳動
        self.play.pack()
        root.update_idletasks()
        width, height = self.play.winfo_reqwidth(), self.play.winfo_reqheight()
        self.play.pack_forget()
        x = max(0, (root.winfo_screenwidth() - width) // 2)
        y = max(0, (root.winfo_screenheight() - height) // 3)
        root.geometry(f"{width}x{height}+{x}+{y}")

        root.bind("<KeyPress>", self._on_key)
        root.bind("<FocusOut>", self._on_focus_out)
        root.bind("<Unmap>", self._on_unmap)
        root.protocol("WM_DELETE_WINDOW", self.close)
        if root.tk.call("tk", "windowingsystem") == "aqua":
            root.createcommand("::tk::mac::Quit", self.close)  # macOS 的 ⌘Q 也要先存檔

        self.show_menu()
        self._tick()

    # ---- 畫面切換 ----

    def show_menu(self) -> None:
        self._cancel_jobs()
        self.play.pack_forget()
        self.screen = MENU
        saved = self._read_saved_game()
        self.menu.set_saved(
            None
            if saved is None
            else f"繼續上次的遊戲　{saved.puzzle.difficulty.label} · "
            f"{format_time(saved.display_seconds())} · 剩 {saved.lives} 條命"
        )
        self.menu.set_records(self.records)
        self.menu.set_status("")
        self.menu.pack(fill="both", expand=True)

    def _show_play(self) -> None:
        self.menu.pack_forget()
        self.play.pack(fill="both", expand=True)
        self.screen = PLAY
        self.root.focus_set()
        self.refresh()

    def refresh(self) -> None:
        game = self.game
        if self.screen != PLAY or game is None:
            return
        paused = game.status is Status.PAUSED
        self.board_view.render(game, self.selected, self.flash, paused)
        self.top.set_info(f"{game.puzzle.difficulty.label} · #{game.puzzle.puzzle_id}")
        self.top.set_time(game.display_seconds())
        self.top.set_lives(game.lives)
        self.side.set_mode(self.mode)
        self.side.set_pad([game.remaining(d) for d in DIGITS], game.status is Status.PLAYING)
        self.side.set_status(game.status)

    # ---- 開局 ----

    def start_new(self, difficulty: Difficulty, seed: int | None = None) -> None:
        if self._busy:
            return
        saved = self._read_saved_game()
        if saved is not None:
            choice = ask_choice(
                self.root,
                self.theme,
                "開新遊戲",
                "要放棄上次沒玩完的那一局嗎？",
                [("abandon", "放棄那一局", False), ("cancel", "取消", True)],
                detail=f"{saved.puzzle.difficulty.label} · {format_time(saved.display_seconds())}"
                f" · 剩 {saved.lives} 條命",
                cancel="cancel",
            )
            if self._closed or choice != "abandon":
                return
            self._abandon(saved)
            self.menu.set_saved(None)
        self._busy = True
        self.menu.set_id_error("")
        self.menu.set_status(f"產生{difficulty.label}題目中…")
        self.root.configure(cursor="watch")
        self.root.update_idletasks()
        try:
            puzzle = generate(difficulty, seed)
        except GenerationError as e:
            self.menu.set_status(str(e), error=True)
            return
        finally:
            self._busy = False
            self.root.configure(cursor="")
        self._begin(Game(puzzle, clock=self.clock))

    def start_from_id(self, text: str) -> None:
        try:
            difficulty, seed = parse_puzzle_id(text)
        except ValueError as e:
            self.menu.set_id_error(str(e))
            return
        self.start_new(difficulty, seed)

    def continue_saved(self) -> None:
        game = self._read_saved_game()
        if game is None:
            self.show_menu()
            return
        self._begin(game)

    def _begin(self, game: Game) -> None:
        self._cancel_jobs()
        self.game = game
        self.selected = 40
        self.mode = FILL
        self.flash = None
        self._save()
        self._show_play()

    # ---- 輸入 ----

    def _on_key(self, event: tk.Event) -> str | None:
        game = self.game
        if self.screen != PLAY or game is None or self._busy:
            return None
        key = event.keysym
        if key in ("p", "P", "Escape"):
            self.toggle_pause()
            return "break"
        if game.status is not Status.PLAYING:
            return None
        if key in ARROWS:
            self.move_selection(*ARROWS[key])
            return "break"
        digit = digit_from_event(event)
        if digit is not None:
            self.input_digit(digit)
            return "break"
        if key in ("n", "N", "space"):
            self.set_mode(NOTE if self.mode == FILL else FILL)
            return "break"
        if key in ("BackSpace", "Delete"):
            self.clear_notes()
            return "break"
        return None

    def on_cell_click(self, index: int | None) -> None:
        game = self.game
        if game is None:
            return
        if game.status is Status.PAUSED:
            self.toggle_pause()
            return
        if index is not None:
            self.selected = index
            self.refresh()

    def move_selection(self, d_row: int, d_col: int) -> None:
        row, col = divmod(self.selected if self.selected is not None else 40, 9)
        self.selected = (row + d_row) % 9 * 9 + (col + d_col) % 9
        self.refresh()

    def set_mode(self, mode: str) -> None:
        if self.game is not None and self.game.status is Status.PLAYING:
            self.mode = mode
            self.refresh()

    def input_digit(self, digit: int) -> None:
        game = self.game
        if game is None or game.status is not Status.PLAYING or self.selected is None:
            return
        if self.mode == NOTE:
            if game.toggle_note(self.selected, digit):
                self._after_change()
            return
        result = game.place(self.selected, digit)
        if result is PlaceResult.IGNORED:
            return
        if result is PlaceResult.WRONG:
            self._show_flash(self.selected, digit)
            self.top.flash_penalty(f"+{MISTAKE_PENALTY}s")
        self._after_change()
        if not game.in_progress:
            self._on_finished(FLASH_MS if result is PlaceResult.WRONG else END_DIALOG_DELAY_MS)

    def clear_notes(self) -> None:
        game = self.game
        if game is not None and game.status is Status.PLAYING and self.selected is not None:
            if game.clear_notes(self.selected):
                self._after_change()

    def use_hint(self) -> None:
        game = self.game
        if game is None or game.status is not Status.PLAYING:
            return
        self.selected = game.hint(preferred=self.selected)
        self.top.flash_penalty(f"+{HINT_PENALTY}s")
        self._after_change()
        if not game.in_progress:
            self._on_finished(END_DIALOG_DELAY_MS)

    def toggle_pause(self) -> None:
        game = self.game
        if game is None:
            return
        if game.status is Status.PLAYING:
            game.pause()
            self._save()
        elif game.status is Status.PAUSED:
            game.resume()
        self.refresh()

    def request_new_game(self) -> None:
        game = self.game
        if game is not None and game.in_progress:
            was_playing = game.status is Status.PLAYING
            if was_playing:
                game.pause()
                self.refresh()
            choice = ask_choice(
                self.root,
                self.theme,
                "開新遊戲",
                "要放棄這一局嗎？",
                [("abandon", "放棄這一局", False), ("keep", "繼續玩", True)],
                detail="這一局的進度不會保留。",
                cancel="keep",
            )
            if self._closed:
                return
            if choice != "abandon":
                if was_playing and game.status is Status.PAUSED:
                    game.resume()
                self.refresh()
                return
            self._abandon(game)
        self.game = None
        self.show_menu()

    # ---- 結束 ----

    def _on_finished(self, delay_ms: int) -> None:
        game = self.game
        if game is None:
            return
        won = game.status is Status.WON
        new_best = False
        try:
            new_best = self.records.record_finished(
                game.puzzle.difficulty, won, game.display_seconds(), game.play_seconds(), game.puzzle.puzzle_id
            )
        except OSError as e:
            self._warn("紀錄沒有存成功", f"{e}")
        self._delete_save()
        self.refresh()
        self._end_job = self.root.after(delay_ms, lambda: self._show_end_dialog(won, new_best))

    def _show_end_dialog(self, won: bool, new_best: bool) -> None:
        self._end_job = None
        game = self.game
        if game is None or self._closed:
            return
        penalties = []
        if game.mistakes:
            penalties.append(f"填錯 {game.mistakes} 次 +{game.mistakes * MISTAKE_PENALTY} 秒")
        if game.hints:
            penalties.append(f"提示 {game.hints} 次 +{game.hints * HINT_PENALTY} 秒")
        rows = [
            ("實際時間", format_time(game.play_seconds())),
            ("罰時", "、".join(penalties) if penalties else "無"),
            ("總時間", format_time(game.display_seconds())),
        ]
        if won:
            rows.append(("剩餘命", f"{game.lives}/{MAX_LIVES}"))
            title, message = "過關", "完成了！" + ("　新紀錄！" if new_best else "")
        else:
            title, message = "遊戲失敗", f"{MAX_LIVES} 條命都用完了"
        choice = ask_choice(
            self.root,
            self.theme,
            title,
            message,
            [("restart", "重玩這題", False), ("new", "新遊戲", True)],
            rows=rows,
            cancel=None,
        )
        if self._closed:
            return
        if choice == "restart":
            game.restart()
            self._begin(game)
        elif choice == "new":
            self.game = None
            self.show_menu()
        else:
            self.refresh()  # 關掉對話框：留在盤面看結果

    # ---- 計時、失焦、關閉 ----

    def _tick(self) -> None:
        if self._closed:
            return
        game = self.game
        if self.screen == PLAY and game is not None:
            self.top.set_time(game.display_seconds())
            if game.status is Status.PLAYING and self.clock() - self._last_save >= AUTOSAVE_SECONDS:
                self._save()
        self._tick_job = self.root.after(TICK_MS, self._tick)

    def _on_focus_out(self, _event: tk.Event) -> None:
        if self.auto_pause and not self._closed:
            self.root.after(FOCUS_CHECK_MS, self._check_focus)

    def _check_focus(self) -> None:
        game = self.game
        if self._closed or self.screen != PLAY or game is None or game.status is not Status.PLAYING:
            return
        try:
            focused = self.root.focus_get()
        except (KeyError, tk.TclError):
            focused = None
        if focused is None:  # 焦點已經不在這個程式的任何視窗
            self.toggle_pause()

    def _on_unmap(self, event: tk.Event) -> None:
        game = self.game
        if self.auto_pause and event.widget is self.root and game is not None and game.status is Status.PLAYING:
            self.toggle_pause()  # 視窗被縮小

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        game = self.game
        if game is not None and game.in_progress:
            if game.status is Status.PLAYING:
                game.pause()
            self._save()
        self._cancel_jobs()
        if self._tick_job is not None:
            self.root.after_cancel(self._tick_job)
        self.root.destroy()

    # ---- 存檔與紀錄 ----

    def _save(self) -> None:
        game = self.game
        if game is None or not game.in_progress:
            return
        self._last_save = self.clock()
        try:
            write_save(game.to_dict(), self.data_dir)
        except OSError as e:
            if not self._save_error_shown:
                self._save_error_shown = True
                self._warn("進度沒有存成功", f"{e}\n遊戲可以繼續玩，但關掉後這一局可能無法繼續。")

    def _delete_save(self) -> None:
        try:
            delete_save(self.data_dir)
        except OSError as e:
            self._warn("刪除存檔失敗", f"{e}")

    def _abandon(self, game: Game) -> None:
        try:
            self.records.record_abandoned(game.puzzle.difficulty, game.play_seconds())
        except OSError as e:
            self._warn("紀錄沒有存成功", f"{e}")
        self._delete_save()

    def _after_change(self) -> None:
        self._save()
        self.refresh()

    def _read_saved_game(self) -> Game | None:
        try:
            data = read_save(self.data_dir)
        except CorruptDataError as e:
            self._warn("存檔損毀", f"{e}\n舊檔保留在：{e.backup}")
            return None
        except OSError as e:
            self._warn("讀不到存檔", f"{e}")
            return None
        if data is None:
            return None
        try:
            return Game.from_dict(data, clock=self.clock)
        except ValueError as e:
            error = quarantine_save(str(e), self.data_dir)
            self._warn("存檔內容不正確", f"{error}\n舊檔保留在：{error.backup}")
            return None

    def _load_records(self) -> Records:
        try:
            return Records.load(self.data_dir)
        except CorruptDataError as e:
            self._warn("紀錄檔損毀", f"{e}\n已改用新的紀錄檔，舊檔保留在：{e.backup}")
            return Records.load(self.data_dir)  # 壞檔已移走，這次讀到的是空紀錄
        except OSError as e:
            self._warn("讀不到紀錄檔", f"{e}\n這次的紀錄可能存不起來。")
            directory = self.data_dir if self.data_dir is not None else data_dir()
            return Records(directory / RECORDS_FILE, {d: DifficultyStats() for d in Difficulty})

    # ---- 其他 ----

    def _show_flash(self, index: int, digit: int) -> None:
        self.flash = (index, digit)
        if self._flash_job is not None:
            self.root.after_cancel(self._flash_job)
        self._flash_job = self.root.after(FLASH_MS, self._clear_flash)

    def _clear_flash(self) -> None:
        self._flash_job = None
        self.flash = None
        self.refresh()

    def _cancel_jobs(self) -> None:
        for name in ("_flash_job", "_end_job"):
            job = getattr(self, name)
            if job is not None:
                self.root.after_cancel(job)
                setattr(self, name, None)
        self.flash = None

    def _warn(self, title: str, message: str) -> None:
        self._pending_warnings.append((title, message))
        # 用計時器而不是 after_idle：初始化時的 update_idletasks() 會提前觸發 idle 工作，
        # 對話框就會在主視窗排好版之前跳出來並卡住初始化
        self.root.after(WARNING_DELAY_MS, self._show_pending_warnings)

    def _show_pending_warnings(self) -> None:
        if self._showing_warning or self._closed:
            return
        self._showing_warning = True
        try:
            game = self.game
            if self._pending_warnings and game is not None and game.status is Status.PLAYING:
                self.toggle_pause()
            while self._pending_warnings and not self._closed:
                title, message = self._pending_warnings.pop(0)
                ask_choice(self.root, self.theme, title, title, [("ok", "知道了", True)], detail=message, cancel="ok")
        finally:
            self._showing_warning = False

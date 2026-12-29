"""網頁版和遊戲核心之間的橋接層：在瀏覽器的 Pyodide 裡執行。

網頁版的畫面（app.js）透過 Web Worker 呼叫這裡的函式，每個函式都回傳 JSON 字串。
遊戲規則、出題、存檔格式全部沿用 sudoku/engine，這裡不重寫任何規則。
"""

from __future__ import annotations

import json

from sudoku.engine.board import DIGITS
from sudoku.engine.game import HINT_PENALTY, MAX_LIVES, MISTAKE_PENALTY, Game, PlaceResult, Status
from sudoku.engine.generator import SPECS, Difficulty, generate, parse_puzzle_id

_game: Game | None = None


def _dump(data: object) -> str:
    return json.dumps(data, ensure_ascii=False)


def _require_game() -> Game:
    if _game is None:
        raise RuntimeError("目前沒有進行中的遊戲")
    return _game


def _state(result: str | None = None, index: int | None = None) -> str:
    game = _require_game()
    puzzle = game.puzzle
    board = game.board
    return _dump(
        {
            "puzzle_id": puzzle.puzzle_id,
            "difficulty": puzzle.difficulty.value,
            "label": puzzle.difficulty.label,
            "values": list(board.values),
            "given": list(board.given),
            "notes": list(board.notes),
            "hinted": sorted(game.hinted),
            "lives": game.lives,
            "mistakes": game.mistakes,
            "hints": game.hints,
            "penalty": game.penalty_seconds,
            "elapsed": game.elapsed(),
            "status": game.status.value,
            "remaining": [game.remaining(d) for d in DIGITS],
            "save": game.to_dict() if game.in_progress else None,
            "result": result,
            "index": index,
        }
    )


def info() -> str:
    return _dump(
        {
            "max_lives": MAX_LIVES,
            "mistake_penalty": MISTAKE_PENALTY,
            "hint_penalty": HINT_PENALTY,
            "difficulties": [
                {"value": d.value, "label": d.label, "min_clues": SPECS[d].min_clues, "max_clues": SPECS[d].max_clues}
                for d in Difficulty
            ],
        }
    )


def new_game(difficulty: str, seed: int | None = None) -> str:
    global _game
    _game = Game(generate(Difficulty(difficulty), seed))
    return _state()


def parse_id(text: str) -> str:
    """題目編號 → {"difficulty", "seed"}；格式錯誤丟出 ValueError（訊息給玩家看）。"""
    difficulty, seed = parse_puzzle_id(text)
    return _dump({"difficulty": difficulty.value, "seed": seed})


def peek_save(save_json: str) -> str:
    """檢查存檔並回傳摘要，不會變成目前的遊戲。存檔不正確丟出 ValueError。"""
    game = Game.from_dict(json.loads(save_json))
    return _dump(
        {
            "label": game.puzzle.difficulty.label,
            "difficulty": game.puzzle.difficulty.value,
            "display_seconds": game.display_seconds(),
            "play_seconds": game.play_seconds(),
            "lives": game.lives,
        }
    )


def load(save_json: str) -> str:
    global _game
    _game = Game.from_dict(json.loads(save_json))
    return _state()


def place(i: int, d: int) -> str:
    result = _require_game().place(i, d)
    return _state(result.value, i)


def toggle_note(i: int, d: int) -> str:
    changed = _require_game().toggle_note(i, d)
    return _state("changed" if changed else PlaceResult.IGNORED.value, i)


def clear_notes(i: int) -> str:
    changed = _require_game().clear_notes(i)
    return _state("changed" if changed else PlaceResult.IGNORED.value, i)


def hint(preferred: int | None = None) -> str:
    index = _require_game().hint(preferred)
    return _state("hint", index)


def toggle_pause() -> str:
    game = _require_game()
    if game.status is Status.PLAYING:
        game.pause()
    elif game.status is Status.PAUSED:
        game.resume()
    return _state()


def pause() -> str:
    game = _require_game()
    if game.status is Status.PLAYING:
        game.pause()
    return _state()


def restart() -> str:
    _require_game().restart()
    return _state()


def state() -> str:
    return _state()


def quit_game() -> str:
    global _game
    _game = None
    return _dump(None)

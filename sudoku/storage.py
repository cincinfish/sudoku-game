"""本機資料：最佳紀錄與統計（records.json）、進行中的存檔（save.json）。

- 寫檔一律先寫暫存檔、fsync，再用 os.replace 換上；寫到一半當掉也不會壞檔。
- 讀到壞檔時先改名備份（檔名加上 .corrupt-時間），再丟出 CorruptDataError，
  由畫面提示使用者，不會悄悄清空。
- 資料夾預設是 ~/.sudoku，可以用環境變數 SUDOKU_HOME 改位置。
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from dataclasses import asdict, dataclass
from pathlib import Path

from .engine.generator import Difficulty

RECORDS_FILE = "records.json"
SAVE_FILE = "save.json"
RECORDS_VERSION = 1


def data_dir() -> Path:
    override = os.environ.get("SUDOKU_HOME")
    return Path(override).expanduser() if override else Path.home() / ".sudoku"


class CorruptDataError(Exception):
    def __init__(self, path: Path, backup: Path, reason: str):
        super().__init__(f"{path.name} 內容損毀（{reason}），已備份為 {backup.name}")
        self.path = path
        self.backup = backup
        self.reason = reason


def atomic_write_json(path: Path, data: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except FileNotFoundError:
            pass
        raise


def quarantine(path: Path, reason: str) -> CorruptDataError:
    """把壞檔改名備份，回傳描述這件事的 CorruptDataError（由呼叫端 raise）。"""
    stamp = time.strftime("%Y%m%d-%H%M%S")
    backup = path.with_name(f"{path.name}.corrupt-{stamp}")
    n = 1
    while backup.exists():
        backup = path.with_name(f"{path.name}.corrupt-{stamp}-{n}")
        n += 1
    os.replace(path, backup)
    return CorruptDataError(path, backup, reason)


def read_json(path: Path) -> object | None:
    """讀 JSON；檔案不存在回傳 None；壞檔會備份並丟出 CorruptDataError。"""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    except UnicodeDecodeError as e:
        raise quarantine(path, "不是 UTF-8 文字檔") from e
    try:
        return json.loads(text)
    except json.JSONDecodeError as e:
        raise quarantine(path, f"JSON 格式錯誤：{e.msg}") from e


# ---- 最佳紀錄與統計 ----


@dataclass
class DifficultyStats:
    finished: int = 0  # 完成局數（過關＋失敗；中途放棄不算）
    won: int = 0
    best_seconds: int | None = None  # 最快過關時間（含罰時）
    best_puzzle_id: str | None = None
    total_play_seconds: int = 0  # 累計遊玩時間（不含罰時，含中途放棄的局）

    @property
    def win_rate(self) -> float | None:
        return self.won / self.finished if self.finished else None


def _parse_stats(raw: object) -> DifficultyStats:
    if not isinstance(raw, dict):
        raise ValueError("統計資料不是物件")
    stats = DifficultyStats()
    for name in ("finished", "won", "total_play_seconds"):
        value = raw.get(name, 0)
        if isinstance(value, bool) or not isinstance(value, int) or value < 0:
            raise ValueError(f"{name} 必須是非負整數，收到 {value!r}")
        setattr(stats, name, value)
    if stats.won > stats.finished:
        raise ValueError("過關局數大於完成局數")
    best = raw.get("best_seconds")
    if best is not None and (isinstance(best, bool) or not isinstance(best, int) or best < 0):
        raise ValueError(f"best_seconds 格式錯誤：{best!r}")
    best_id = raw.get("best_puzzle_id")
    if best_id is not None and not isinstance(best_id, str):
        raise ValueError(f"best_puzzle_id 格式錯誤：{best_id!r}")
    stats.best_seconds = best
    stats.best_puzzle_id = best_id
    return stats


class Records:
    def __init__(self, path: Path, stats: dict[Difficulty, DifficultyStats]):
        self.path = path
        self.stats = stats

    @classmethod
    def load(cls, directory: Path | None = None) -> "Records":
        path = (directory if directory is not None else data_dir()) / RECORDS_FILE
        stats = {d: DifficultyStats() for d in Difficulty}
        data = read_json(path)
        if data is None:
            return cls(path, stats)
        try:
            if not isinstance(data, dict):
                raise ValueError("最外層不是物件")
            if data.get("version") != RECORDS_VERSION:
                raise ValueError(f"不支援的版本 {data.get('version')!r}")
            per_difficulty = data.get("difficulties", {})
            if not isinstance(per_difficulty, dict):
                raise ValueError("difficulties 不是物件")
            for difficulty in Difficulty:
                if difficulty.value in per_difficulty:
                    stats[difficulty] = _parse_stats(per_difficulty[difficulty.value])
        except ValueError as e:
            raise quarantine(path, str(e)) from e
        return cls(path, stats)

    def save(self) -> None:
        atomic_write_json(
            self.path,
            {
                "version": RECORDS_VERSION,
                "difficulties": {d.value: asdict(s) for d, s in self.stats.items()},
            },
        )

    def record_finished(
        self, difficulty: Difficulty, won: bool, display_seconds: int, play_seconds: int, puzzle_id: str
    ) -> bool:
        """記錄一局過關或失敗。回傳是否刷新最佳紀錄。"""
        stats = self.stats[difficulty]
        stats.finished += 1
        stats.total_play_seconds += play_seconds
        new_best = False
        if won:
            stats.won += 1
            if stats.best_seconds is None or display_seconds < stats.best_seconds:
                stats.best_seconds = display_seconds
                stats.best_puzzle_id = puzzle_id
                new_best = True
        self.save()
        return new_best

    def record_abandoned(self, difficulty: Difficulty, play_seconds: int) -> None:
        """中途放棄：只把遊玩時間加進累計。"""
        self.stats[difficulty].total_play_seconds += play_seconds
        self.save()


# ---- 進行中的存檔 ----


def save_path(directory: Path | None = None) -> Path:
    return (directory if directory is not None else data_dir()) / SAVE_FILE


def write_save(data: dict, directory: Path | None = None) -> None:
    atomic_write_json(save_path(directory), data)


def read_save(directory: Path | None = None) -> dict | None:
    path = save_path(directory)
    data = read_json(path)
    if data is not None and not isinstance(data, dict):
        raise quarantine(path, "最外層不是物件")
    return data


def quarantine_save(reason: str, directory: Path | None = None) -> CorruptDataError:
    return quarantine(save_path(directory), reason)


def delete_save(directory: Path | None = None) -> None:
    try:
        save_path(directory).unlink()
    except FileNotFoundError:
        pass

import json
import tempfile
import unittest
from pathlib import Path

from sudoku.engine.generator import Difficulty
from sudoku.storage import (
    RECORDS_FILE,
    CorruptDataError,
    Records,
    delete_save,
    quarantine_save,
    read_save,
    save_path,
    write_save,
)


class RecordsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_fresh_records_are_empty(self):
        records = Records.load(self.dir)
        for stats in records.stats.values():
            self.assertEqual(stats.finished, 0)
            self.assertIsNone(stats.best_seconds)
            self.assertIsNone(stats.win_rate)

    def test_record_and_reload(self):
        records = Records.load(self.dir)
        self.assertTrue(records.record_finished(Difficulty.NORMAL, True, 300, 280, "N-1"))
        self.assertFalse(records.record_finished(Difficulty.NORMAL, True, 320, 300, "N-2"))
        self.assertTrue(records.record_finished(Difficulty.NORMAL, True, 250, 250, "N-3"))
        records.record_finished(Difficulty.NORMAL, False, 99, 90, "N-4")
        records.record_abandoned(Difficulty.NORMAL, 40)
        loaded = Records.load(self.dir).stats[Difficulty.NORMAL]
        self.assertEqual(loaded.finished, 4)
        self.assertEqual(loaded.won, 3)
        self.assertEqual(loaded.best_seconds, 250)
        self.assertEqual(loaded.best_puzzle_id, "N-3")
        self.assertEqual(loaded.total_play_seconds, 280 + 300 + 250 + 90 + 40)
        self.assertAlmostEqual(loaded.win_rate, 0.75)
        self.assertEqual(Records.load(self.dir).stats[Difficulty.EASY].finished, 0)

    def test_corrupt_json_is_backed_up_and_reported(self):
        path = self.dir / RECORDS_FILE
        path.write_text("{ not json", encoding="utf-8")
        with self.assertRaises(CorruptDataError) as ctx:
            Records.load(self.dir)
        backup = ctx.exception.backup
        self.assertFalse(path.exists())
        self.assertTrue(backup.exists())
        self.assertEqual(backup.read_text(encoding="utf-8"), "{ not json")
        self.assertEqual(Records.load(self.dir).stats[Difficulty.EASY].finished, 0)

    def test_invalid_schema_is_backed_up(self):
        path = self.dir / RECORDS_FILE
        path.write_text(json.dumps({"version": 1, "difficulties": {"easy": {"finished": -1}}}), encoding="utf-8")
        with self.assertRaises(CorruptDataError):
            Records.load(self.dir)
        self.assertFalse(path.exists())

    def test_atomic_write_leaves_no_temp_files(self):
        records = Records.load(self.dir)
        records.record_finished(Difficulty.EASY, True, 100, 100, "E-1")
        names = sorted(p.name for p in self.dir.iterdir())
        self.assertEqual(names, [RECORDS_FILE])


class SaveFileTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_roundtrip_and_delete(self):
        self.assertIsNone(read_save(self.dir))
        write_save({"version": 1, "x": "中文"}, self.dir)
        self.assertEqual(read_save(self.dir), {"version": 1, "x": "中文"})
        delete_save(self.dir)
        self.assertIsNone(read_save(self.dir))
        delete_save(self.dir)  # 不存在時不報錯

    def test_non_object_is_corrupt(self):
        save_path(self.dir).write_text("[1, 2]", encoding="utf-8")
        with self.assertRaises(CorruptDataError):
            read_save(self.dir)
        self.assertIsNone(read_save(self.dir))

    def test_quarantine_save(self):
        write_save({"version": 1}, self.dir)
        error = quarantine_save("測試", self.dir)
        self.assertTrue(error.backup.exists())
        self.assertIsNone(read_save(self.dir))


if __name__ == "__main__":
    unittest.main()

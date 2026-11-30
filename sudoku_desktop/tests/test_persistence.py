"""存檔與續玩的測試：Store 的原子寫入與備份回退、Game 存檔格式（v1/v2）、App 的存檔時機與計時。

執行：python -m unittest discover -s sudoku_desktop/tests -v
全部使用暫存資料夾，不碰真正的 data/ 或 %APPDATA%；App 視窗建立後立刻隱藏，不呼叫 mainloop。
"""
from __future__ import annotations

import json
import os
import random
import runpy
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent.parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import storage  # noqa: E402
from game import SAVE_VERSION, UNDO_LIMIT, Game  # noqa: E402
from puzzles import Supply  # noqa: E402
from storage import Store  # noqa: E402


class _NullStore:
    def load(self, name, default=None, convert=None):
        return default

    def save(self, *a, **kw):
        return True


def new_game(diff="easy", seed=1) -> Game:
    random.seed(seed)
    return Game.new("normal", Supply(_NullStore()).take(diff))


def play_moves(g: Game, n: int, seed=2):
    """隨機操作 n 次（筆記、填對、填錯、清除），每次都會產生一筆上一步紀錄。"""
    rng = random.Random(seed)
    empties = [i for i in range(81) if not g.puzzle[i]]
    done = 0
    while done < n:
        g.selected = rng.choice(empties)
        r = rng.random()
        if r < 0.4:
            g.notes_mode = True
            ok = g.input(rng.randint(1, 9)) is not None
            g.notes_mode = False
        elif r < 0.7:
            ok = g.input(rng.randint(1, 9)) is not None
        elif r < 0.85:
            ok = g.erase()
        else:
            ok = g.input(g.solution[g.selected]) is not None
        if g.done:
            break
        done += ok


def legacy_dict(g: Game) -> dict:
    """舊版 App 寫出的格式：dict(self.__dict__)，undo 是完整快照、沒有版本號。"""
    d = {k: v for k, v in g.__dict__.items() if not k.startswith("_")}
    d["undo"] = [[list(v), list(n), list(h), s] for v, n, h, s in g.undo]
    return json.loads(json.dumps(d))


class TempDirCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="sudoku_test_"))

    def tearDown(self):
        shutil.rmtree(self.dir, ignore_errors=True)


# ====================================================================== Store
class StoreTest(TempDirCase):
    def test_roundtrip_and_backup(self):
        s = Store(self.dir)
        self.assertTrue(s.save("x", {"a": 1}))
        self.assertTrue(s.save("x", {"a": 2}))
        self.assertEqual(s.load("x"), {"a": 2})
        self.assertEqual(json.loads((self.dir / "x.bak").read_text("utf-8")), {"a": 1})
        self.assertFalse((self.dir / "x.tmp").exists())

    def test_identical_content_not_rewritten(self):
        s = Store(self.dir)
        s.save("x", {"a": 1})
        s.save("x", {"a": 1})
        s.save("x", {"a": 1})
        self.assertEqual(s.writes, 1)
        (self.dir / "x.json").unlink()  # 檔案被外部刪掉時要重寫
        s.save("x", {"a": 1})
        self.assertEqual(s.writes, 2)

    def test_corrupt_main_falls_back_to_bak_and_is_quarantined(self):
        s = Store(self.dir)
        s.save("x", {"a": 1})
        s.save("x", {"a": 2})
        (self.dir / "x.json").write_text('{"a": 2', "utf-8")  # 寫到一半被中斷
        s2 = Store(self.dir)
        self.assertEqual(s2.load("x"), {"a": 1})
        self.assertIn("x", s2.recovered)
        self.assertTrue((self.dir / "x.corrupt").exists())
        # 下次存檔不能把壞檔轉成 .bak
        s2.save("x", {"a": 3})
        self.assertEqual(json.loads((self.dir / "x.bak").read_text("utf-8")), {"a": 1})
        self.assertEqual(Store(self.dir).load("x"), {"a": 3})

    def test_empty_main_file(self):
        s = Store(self.dir)
        s.save("x", [1])
        s.save("x", [2])
        (self.dir / "x.json").write_bytes(b"")  # 停電後 NTFS 常見的 0 位元組檔
        self.assertEqual(Store(self.dir).load("x", "d"), [1])

    def test_interrupted_between_renames_uses_tmp(self):
        s = Store(self.dir)
        s.save("x", {"a": 1})
        s.save("x", {"a": 2})
        # 模擬：.tmp 已寫好、正式檔已轉成 .bak，但還沒把 .tmp 換成正式檔就被中止
        os.replace(self.dir / "x.json", self.dir / "x.tmp")
        self.assertEqual(Store(self.dir).load("x"), {"a": 2})

    def test_partial_tmp_ignored(self):
        s = Store(self.dir)
        s.save("x", {"a": 1})
        (self.dir / "x.tmp").write_text('{"a": 9', "utf-8")
        self.assertEqual(Store(self.dir).load("x"), {"a": 1})

    def test_all_broken_returns_default(self):
        for ext in (".json", ".bak", ".tmp"):
            (self.dir / f"x{ext}").write_text("not json", "utf-8")
        self.assertEqual(Store(self.dir).load("x", {"d": 1}), {"d": 1})

    def test_convert_rejection_falls_back(self):
        s = Store(self.dir)
        s.save("x", {"ok": True})
        s.save("x", {"ok": False})
        conv = lambda o: o if o.get("ok") else None  # noqa: E731
        self.assertEqual(Store(self.dir).load("x", None, convert=conv), {"ok": True})

    def test_bom_tolerated(self):
        (self.dir / "x.json").write_bytes("﻿".encode("utf-8") + b'{"a": 1}')
        self.assertEqual(Store(self.dir).load("x"), {"a": 1})

    def test_delete_removes_backup(self):
        s = Store(self.dir)
        s.save("x", 1)
        s.save("x", 2)
        s.delete("x")
        self.assertIsNone(Store(self.dir).load("x"))  # 不能從 .bak 復活
        self.assertFalse(any(self.dir.glob("x.*")))

    def test_unserializable_returns_false(self):
        s = Store(self.dir)
        self.assertFalse(s.save("x", {"a": float("nan")}))
        self.assertFalse(s.save("x", {"a": object()}))
        self.assertFalse((self.dir / "x.json").exists())

    def test_frozen_data_dir_is_appdata(self):
        """PyInstaller exe：存檔放 %APPDATA%\\SudokuTW；原始碼版放 sudoku_desktop/data。"""
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.dict(os.environ, {"APPDATA": str(self.dir)}):
            ns = runpy.run_path(storage.__file__)
        self.assertEqual(ns["DATA_DIR"], self.dir / "SudokuTW")
        self.assertEqual(storage.DATA_DIR, HERE / "data")


# ====================================================================== Game 存檔格式
class GameFormatTest(unittest.TestCase):
    def test_v2_roundtrip_with_full_undo(self):
        g = new_game("hard")
        play_moves(g, 260)
        self.assertEqual(len(g.undo), UNDO_LIMIT)
        g.elapsed = 123.4567
        d = json.loads(json.dumps(g.to_dict()))
        self.assertEqual(d["v"], SAVE_VERSION)
        g2 = Game.from_dict(d)
        self.assertIsNotNone(g2)
        self.assertEqual(g2.undo, g.undo)
        for k in ("values", "notes", "hinted", "selected", "notes_mode", "mistakes", "hints", "moves", "puzzle"):
            self.assertEqual(getattr(g2, k), getattr(g, k), k)
        self.assertAlmostEqual(g2.elapsed, g.elapsed, places=3)
        # 讀回後一路上一步到底，結果與原局完全相同
        while g.undo:
            self.assertTrue(g.undo_last())
            self.assertTrue(g2.undo_last())
            self.assertEqual((g2.values, g2.notes, g2.hinted, g2.selected), (g.values, g.notes, g.hinted, g.selected))

    def test_to_dict_is_a_copy(self):
        g = new_game()
        d = g.to_dict()
        g.selected = next(i for i in range(81) if not g.puzzle[i])
        g.input(g.solution[g.selected])
        self.assertNotEqual(d["values"], g.values)
        self.assertNotIn("_undo_cache", d)

    def test_undo_cache_consistent_after_changes(self):
        g = new_game()
        play_moves(g, 30)
        g.to_dict()
        play_moves(g, 5, seed=9)
        g.undo_last()
        g.undo_last()
        cached = g.to_dict()["undo"]
        g._undo_cache = {}
        self.assertEqual(cached, g.to_dict()["undo"])

    def test_v2_much_smaller_than_v1(self):
        g = new_game("expert")
        play_moves(g, 260)
        v1 = len(json.dumps(legacy_dict(g), separators=(",", ":")))
        v2 = len(json.dumps(g.to_dict(), separators=(",", ":")))
        self.assertLess(v2 * 4, v1)

    def test_legacy_v1_loads_and_continues(self):
        g = new_game("medium")
        play_moves(g, 40)
        old = legacy_dict(g)
        self.assertNotIn("v", old)
        g2 = Game.from_dict(old)
        self.assertIsNotNone(g2)
        self.assertEqual(g2._from_version, 1)
        self.assertEqual(g2.undo, g.undo)
        self.assertEqual(g2.values, g.values)
        self.assertTrue(g2.undo_last())
        g3 = Game.from_dict(json.loads(json.dumps(g2.to_dict())))
        self.assertEqual(g3.undo, g2.undo)

    def test_legacy_missing_optional_fields(self):
        g = new_game()
        old = legacy_dict(g)
        for k in ("notes_mode", "hinted", "grade", "started_at", "saved_at", "undo", "date", "id"):
            old.pop(k)
        g2 = Game.from_dict(old)
        self.assertIsNotNone(g2)
        self.assertEqual((g2.notes_mode, g2.hinted, g2.undo), (False, [], []))

    def test_invalid_data_rejected(self):
        base = new_game().to_dict()
        sol = base["solution"]
        given = next(i for i in range(81) if base["puzzle"][i])

        def bad(**kw):
            d = json.loads(json.dumps(base))
            d.update(kw)
            return d

        cases = [
            None, [], "x", 5, {},
            bad(values=[0] * 80),
            bad(values=base["values"][:80] + ["7"]),
            bad(notes=[2048] * 81),
            bad(solution=[0] * 81),
            bad(diff="impossible"),
            bad(mode="weird"),
            bad(elapsed="12"),
            bad(elapsed=-1),
            bad(selected=81),
            bad(paused="no"),
            bad(mistakes=-3),
            bad(v="2"),
            bad(values=[(sol[i] % 9) + 1 if i == given else v for i, v in enumerate(base["values"])]),
        ]
        for c in cases:
            self.assertIsNone(Game.from_dict(c), c if not isinstance(c, dict) else {k: c.get(k) for k in ("v",)})
        d = json.loads(json.dumps(base))
        d["elapsed"] = float("nan")
        self.assertIsNone(Game.from_dict(d))

    def test_broken_undo_dropped_but_game_kept(self):
        g = new_game()
        play_moves(g, 10)
        d = json.loads(json.dumps(g.to_dict()))
        d["undo"][3][1] = [999, 5]
        g2 = Game.from_dict(d)
        self.assertIsNotNone(g2)
        self.assertEqual(g2.undo, [])
        self.assertEqual(g2.values, g.values)

    def test_bad_timestamps_replaced(self):
        d = new_game().to_dict()
        d["saved_at"] = 1e300
        g = Game.from_dict(d)
        self.assertLess(g.saved_at, 1e11)


# ====================================================================== App
class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t


class AppCase(TempDirCase):
    def make_app(self):
        try:
            import tkinter as tk
            from app import App
            app = App(data_dir=self.dir, background_generation=False)
        except tk.TclError as e:  # 沒有圖形環境
            self.skipTest(f"Tk 無法使用：{e}")
        app.root.withdraw()
        self.addCleanup(self._close, app)
        self.clock = FakeClock()
        app.clock = self.clock
        app._last = self.clock()
        return app

    @staticmethod
    def _close(app):
        if getattr(app, "_closed_by_test", False):
            return
        try:
            app.close()
        except Exception:  # noqa: BLE001
            pass

    def close(self, app):
        app.close()
        app._closed_by_test = True

    def pump(self, app, n=3):
        for _ in range(n):
            app.root.update()

    def tick(self, app, seconds=0.2):
        self.clock.t += seconds
        app._tick()

    def file_game(self, mode="normal"):
        return json.loads((self.dir / f"game_{mode}.json").read_text("utf-8"))

    def spy_writes(self, app):
        """記錄每一次實際寫入遊戲存檔的內容。"""
        writes = []
        orig = app.store.save

        def save(name, obj, durable=None):
            before = app.store.writes
            ok = orig(name, obj, durable=durable)
            if name.startswith("game_") and app.store.writes > before:
                writes.append(json.loads(json.dumps(obj)))
            return ok

        app.store.save = save
        return writes

    def start(self, app, diff="easy"):
        random.seed(3)
        app.start_normal(diff)
        self.pump(app)
        g = app.game
        g.selected = next(i for i in range(81) if not g.puzzle[i])
        app.save_game()
        return g


class AppSaveTriggerTest(AppCase):
    def test_every_action_saves(self):
        app = self.make_app()
        g = self.start(app)
        writes = self.spy_writes(app)
        empties = [i for i in range(81) if not g.puzzle[i]]

        def check(label):
            self.assertEqual(len(writes), 1, label)
            f = self.file_game()
            self.assertEqual(f["values"], g.values, label)
            self.assertEqual(f["notes"], g.notes, label)
            self.assertEqual(f["selected"], g.selected, label)
            self.assertEqual(f["notes_mode"], g.notes_mode, label)
            writes.clear()

        g.selected = empties[0]
        app.input(g.solution[empties[0]])
        check("填對")
        g.selected = empties[1]
        app.input(g.solution[empties[1]] % 9 + 1)
        check("填錯")
        self.assertEqual(self.file_game()["mistakes"], 1)
        app.erase()
        check("清除")
        app.toggle_notes()
        check("切換筆記模式")
        app.input(5)
        check("筆記")
        app.undo()
        check("上一步")
        app.hint()
        check("提示")
        self.assertEqual(self.file_game()["hints"], 1)
        app.toggle_pause()
        check("暫停")
        self.assertTrue(self.file_game()["paused"])
        app.toggle_pause()
        check("繼續")

    def test_noop_actions_do_not_write(self):
        app = self.make_app()
        g = self.start(app)
        writes = self.spy_writes(app)
        writes_before = app.store.writes
        app.erase()                      # 空格清除
        given = next(i for i in range(81) if g.puzzle[i])
        g.selected = given
        app.input(5)                     # 題目給的格子
        g.selected = next(i for i in range(81) if not g.puzzle[i])
        app.undo()                       # 沒有上一步
        app.resume_normal()              # 沒有變化的「繼續」
        app.save_game()
        self.assertEqual(writes, [])
        self.assertEqual(app.store.writes, writes_before)  # 設定也沒重寫

    def test_tick_saves_every_second_and_bounds_loss(self):
        app = self.make_app()
        g = self.start(app)
        writes = self.spy_writes(app)
        for _ in range(100):  # 20 秒
            self.tick(app)
            # 強制結束時最多遺失 1 秒內的時間
            self.assertLess(g.elapsed - self.file_game()["elapsed"], 1.0)
        self.assertAlmostEqual(g.elapsed, 20.0, places=6)
        self.assertGreaterEqual(len(writes), 20)
        self.assertLessEqual(len(writes), 25)

    def test_selection_change_saved_on_next_tick(self):
        app = self.make_app()
        g = self.start(app)
        app.save_game()
        empties = [i for i in range(81) if not g.puzzle[i]]
        g.select(empties[5])  # 畫面直接改選取格，不經過 App
        self.tick(app, 0.01)
        self.assertEqual(self.file_game()["selected"], empties[5])

    def test_paused_and_home_ticks_do_not_write(self):
        app = self.make_app()
        self.start(app)
        app.toggle_pause()
        writes = self.spy_writes(app)
        for _ in range(20):
            self.tick(app)
        app.go_home()
        for _ in range(20):
            self.tick(app)
        self.assertEqual(len(writes), 0)
        self.assertEqual(app.game.elapsed, 0)


class AppClockTest(AppCase):
    def test_sleep_wake_not_counted(self):
        app = self.make_app()
        g = self.start(app)
        for _ in range(10):
            self.tick(app)
        self.tick(app, 3600)  # 電腦睡了一小時
        for _ in range(5):
            self.tick(app)
        self.assertAlmostEqual(g.elapsed, 3.0, places=6)

    def test_pause_time_not_counted_and_action_credits_time(self):
        app = self.make_app()
        g = self.start(app)
        self.tick(app, 0.5)
        self.clock.t += 0.15
        app.toggle_pause()  # 暫停前的 0.15 秒也要算
        self.assertAlmostEqual(g.elapsed, 0.65, places=6)
        self.clock.t += 1.5
        self.tick(app)
        app.toggle_pause()
        self.assertAlmostEqual(g.elapsed, 0.65, places=6)
        self.clock.t += 0.1
        app.input(g.solution[g.selected])
        self.assertAlmostEqual(self.file_game()["elapsed"], 0.75, places=3)


class AppResumeTest(AppCase):
    def test_reopen_restores_everything(self):
        app = self.make_app()
        g = self.start(app, "medium")
        empties = [i for i in range(81) if not g.puzzle[i]]
        for i in empties[:3]:
            g.selected = i
            app.input(g.solution[i])
        for _ in range(37):
            self.tick(app)
        app.toggle_notes()
        g.select(empties[10])
        self.clock.t += 0.13
        app.input(4)
        snapshot = {k: getattr(g, k) for k in ("values", "notes", "selected", "notes_mode", "moves", "id")}
        undo = list(g.undo)
        elapsed = g.elapsed
        self.close(app)

        app2 = self.make_app()
        g2 = app2.game
        self.assertEqual(app2.screen_name, "game")
        self.assertTrue(g2.paused)
        self.assertAlmostEqual(g2.elapsed, elapsed, places=3)
        for k, v in snapshot.items():
            self.assertEqual(getattr(g2, k), v, k)
        self.assertEqual(g2.undo, undo)
        # 關閉期間不計入；繼續後從存檔的時間往上加
        self.clock.t += 500
        self.tick(app2)
        self.assertAlmostEqual(g2.elapsed, elapsed, places=3)
        app2.toggle_pause()
        for _ in range(10):
            self.tick(app2)
        self.assertAlmostEqual(g2.elapsed, elapsed + 2.0, places=3)

    def test_kill_without_close_loses_under_one_second(self):
        app = self.make_app()
        g = self.start(app)
        empties = [i for i in range(81) if not g.puzzle[i]]
        for _ in range(23):
            self.tick(app)
        g.select(empties[7])
        self.tick(app)
        app.input(g.solution[empties[7]])
        for _ in range(4):
            self.tick(app)
        # 不呼叫 close：直接看磁碟上的存檔（等同被工作管理員結束）
        saved = Game.from_dict(Store(self.dir).load("game_normal"))
        self.assertEqual(saved.values, g.values)
        self.assertEqual(saved.selected, g.selected)
        self.assertLess(g.elapsed - saved.elapsed, 1.0)

    def test_win_state_persists(self):
        app = self.make_app()
        g = self.start(app)
        last = next(i for i in range(81) if not g.puzzle[i])
        g.values = [g.solution[i] if i != last else 0 for i in range(81)]
        g.selected = last
        for _ in range(15):
            self.tick(app)
        app.input(g.solution[last])
        self.assertTrue(g.done)
        elapsed = g.elapsed
        for _ in range(10):  # 勝利後不再計時
            self.tick(app)
        self.assertEqual(g.elapsed, elapsed)
        self.close(app)

        app2 = self.make_app()
        g2 = app2.games["normal"]
        self.assertTrue(g2.done)
        self.assertEqual(g2.values, g2.solution)
        self.assertEqual(g2.selected, -1)
        self.assertAlmostEqual(g2.elapsed, elapsed, places=3)
        self.assertEqual(app2.screen_name, "home")  # 已完成的局不會自動打開
        self.assertEqual(app2.records.items[0]["result"], "win")


class AppRobustnessTest(AppCase):
    def test_corrupt_game_recovers_from_backup(self):
        app = self.make_app()
        g = self.start(app)
        g.selected = next(i for i in range(81) if not g.puzzle[i])
        app.input(g.solution[g.selected])
        values_before_last = list(g.values)
        app.input(g.solution[g.selected] % 9 + 1)  # 再存一次，前一份變成 .bak
        self.close(app)
        (self.dir / "game_normal.json").write_text('{"puzzle": [1, 2', "utf-8")
        app2 = self.make_app()
        self.assertIsNotNone(app2.game)
        self.assertEqual(app2.game.values, values_before_last)

    def test_garbage_everywhere_does_not_crash(self):
        (self.dir / "settings.json").write_text('{"theme": 123, "active": "zzz", "screen": "game"}', "utf-8")
        (self.dir / "game_normal.json").write_text('{"puzzle": "oops"}', "utf-8")
        (self.dir / "game_daily.json").write_text("[1, 2, 3]", "utf-8")
        app = self.make_app()
        self.assertIsNone(app.games["normal"])
        self.assertIsNone(app.games["daily"])
        self.assertEqual(app.active, "normal")
        self.assertEqual(app.screen_name, "home")
        self.tick(app)
        app.start_normal("easy")
        self.assertIsNotNone(app.game)

    def test_settings_not_a_dict(self):
        (self.dir / "settings.json").write_text('"hello"', "utf-8")
        app = self.make_app()
        self.assertIsInstance(app.settings, dict)

    def test_legacy_file_migrated_on_start(self):
        g = new_game("medium")
        play_moves(g, 50)
        g.elapsed = 77.25
        (self.dir / "game_normal.json").write_text(json.dumps(legacy_dict(g)), "utf-8")
        (self.dir / "settings.json").write_text('{"active": "normal", "screen": "game"}', "utf-8")
        app = self.make_app()
        g2 = app.game
        self.assertEqual(g2.undo, g.undo)
        self.assertEqual(g2.values, g.values)
        self.assertAlmostEqual(g2.elapsed, 77.25)
        self.assertTrue(g2.paused)
        f = self.file_game()
        self.assertEqual(f["v"], SAVE_VERSION)
        self.assertNotIn("v", json.loads((self.dir / "game_normal.bak").read_text("utf-8")))  # 舊檔留作備份
        self.assertLess(len(json.dumps(f)), len(json.dumps(legacy_dict(g))))

    def test_tick_exception_keeps_timer_alive(self):
        app = self.make_app()
        self.start(app)
        with mock.patch.object(app, "_tick_once", side_effect=RuntimeError("boom")):
            with self.assertRaises(RuntimeError):
                app._tick()
        self.assertIn("tick", app._jobs)
        self.assertTrue(app.root.tk.call("after", "info"))  # 下一輪已排好


if __name__ == "__main__":
    unittest.main()

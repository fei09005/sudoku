"""紀錄、生涯統計與每日挑戰的測試（不開任何視窗）。

執行：python -m unittest discover -s sudoku_desktop/tests -v
"""
from __future__ import annotations

import datetime as dt
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import daily  # noqa: E402
import puzzles  # noqa: E402
import records as R  # noqa: E402
from bank import BANK  # noqa: E402
from records import Records, compute_streaks  # noqa: E402
from storage import Store  # noqa: E402

D = dt.date


def ts(day: dt.date, hour: int = 12) -> float:
    """本地日期某個鐘點的 unix 秒。"""
    return dt.datetime(day.year, day.month, day.day, hour).timestamp()


_n = 0


def game(diff="easy", mode="normal", date=None, elapsed=100.0, mistakes=0, hints=0, gid=None, filled=81):
    """假的 Game 物件：只要 add() 會讀的屬性。"""
    global _n
    _n += 1
    return SimpleNamespace(id=gid or f"g{_n}", mode=mode, date=date, diff=diff, elapsed=elapsed,
                           mistakes=mistakes, hints=hints, filled=lambda: filled)


class MemStore:
    """記憶體版 Store（沒有 _path，用來測試沒有實體檔案的情況）。"""

    def __init__(self, data=None):
        self.data = dict(data or {})
        self.saves = 0

    def load(self, name, default=None):
        return self.data.get(name, default)

    def save(self, name, obj):
        self.saves += 1
        self.data[name] = json.loads(json.dumps(obj))
        return True


class FastStore(MemStore):
    """不做 JSON 來回轉換的 Store，給大量寫入的測試用。"""

    def save(self, name, obj):
        self.saves += 1
        self.data[name] = list(obj)
        return True


class TempStoreCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)
        self.store = Store(self.dir)

    def tearDown(self):
        self._tmp.cleanup()

    def write_history(self, obj):
        (self.dir / "history.json").write_text(json.dumps(obj), encoding="utf-8")


# ====================================================================== 每日挑戰
class DailyModuleTest(unittest.TestCase):
    def test_same_puzzle_as_puzzles_module(self):
        """至少 400 個日期與現行 puzzles.daily_puzzle 完全一致（含跨年、閏年 2/29）。"""
        days = [D(2023, 12, 1) + dt.timedelta(days=i) for i in range(430)]  # 2023-12 ~ 2025-02，跨兩次年
        days += [D(2020, 2, 28), D(2020, 2, 29), D(2020, 3, 1), D(2028, 2, 29), D(2000, 2, 29),
                 D(1999, 12, 31), D(2000, 1, 1), D(2099, 12, 31), D(2100, 3, 1)]
        keys = [d.isoformat() for d in days]
        self.assertIn("2024-02-29", keys)
        self.assertIn("2024-12-31", keys)
        self.assertIn("2025-01-01", keys)
        self.assertGreaterEqual(len(set(keys)), 400)
        for k in keys:
            with self.subTest(key=k):
                self.assertEqual(daily.daily_puzzle(k), puzzles.daily_puzzle(k))

    def test_date_object_and_string_equivalent(self):
        self.assertEqual(daily.daily_puzzle(D(2024, 2, 29)), daily.daily_puzzle("2024-02-29"))
        self.assertEqual(daily.daily_puzzle(dt.datetime(2024, 2, 29, 23, 59)), daily.daily_puzzle("2024-02-29"))

    def test_deterministic_and_valid(self):
        a, b = daily.daily_puzzle("2026-11-30"), daily.daily_puzzle("2026-11-30")
        self.assertEqual(a, b)
        self.assertEqual(len(a["puzzle"]), 81)
        self.assertEqual(len(a["solution"]), 81)
        for i, v in enumerate(a["puzzle"]):
            if v:
                self.assertEqual(v, a["solution"][i])
        self.assertNotEqual(daily.daily_puzzle("2026-11-30")["puzzle"], daily.daily_puzzle("2026-12-01")["puzzle"])

    def test_difficulty_by_weekday(self):
        self.assertEqual(daily.DAILY_DIFF, puzzles.DAILY_DIFF)
        # 2024-01-01 是週一
        for i, diff in enumerate(daily.DAILY_DIFF):
            d = D(2024, 1, 1) + dt.timedelta(days=i)
            self.assertEqual(daily.difficulty_for(d), diff)
            self.assertEqual(daily.daily_puzzle(d)["diff"], diff)
        self.assertEqual(daily.difficulty_for("2024-02-29"), "hard")  # 週四

    def test_seed_for_matches_bank(self):
        k = "2025-01-01"
        seed = daily.seed_for(k)
        self.assertIn(seed, BANK[daily.difficulty_for(k)])
        rng = daily.rng_for(k)
        self.assertEqual(rng.choice(BANK[daily.difficulty_for(k)]), seed)

    def test_today_key_and_validation(self):
        self.assertEqual(daily.today_key(D(2024, 2, 29)), "2024-02-29")
        self.assertEqual(daily.today_key(), dt.date.today().isoformat())
        self.assertEqual(daily.today_key(), puzzles.today_key())
        self.assertTrue(daily.is_valid_key("2024-02-29"))
        for bad in ("2023-02-29", "2024-13-01", "20240101", "", None, 20240101, "2024-1-01"):
            self.assertFalse(daily.is_valid_key(bad), bad)
        with self.assertRaises(ValueError):
            daily.difficulty_for("2023-02-29")

    def test_week_schedule(self):
        sch = daily.week_schedule("2024-12-30", 7)
        self.assertEqual(len(sch), 7)
        self.assertEqual(sch[0], ("2024-12-30", "easy"))
        self.assertEqual(sch[2][0], "2025-01-01")
        self.assertEqual([d for _, d in sch], daily.DAILY_DIFF)


# ====================================================================== 連續天數
def days(*items):
    return [d.isoformat() if isinstance(d, dt.date) else d for d in items]


class StreakTest(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(compute_streaks([], D(2024, 5, 1)), (0, 0))

    def test_today_not_done_does_not_break(self):
        t = D(2024, 5, 10)
        self.assertEqual(compute_streaks(days(D(2024, 5, 8), D(2024, 5, 9)), t), (2, 2))
        self.assertEqual(compute_streaks(days(D(2024, 5, 8), D(2024, 5, 9), t), t), (3, 3))

    def test_missed_yesterday_resets(self):
        t = D(2024, 5, 10)
        self.assertEqual(compute_streaks(days(D(2024, 5, 7), D(2024, 5, 8)), t), (0, 2))
        # 今天做了，但昨天沒做：只算今天
        self.assertEqual(compute_streaks(days(D(2024, 5, 7), D(2024, 5, 8), t), t), (1, 2))

    def test_duplicates_count_once(self):
        t = D(2024, 5, 10)
        self.assertEqual(compute_streaks(["2024-05-09", "2024-05-09", D(2024, 5, 9), "2024-05-10"], t), (2, 2))

    def test_cross_month_year_and_leap(self):
        self.assertEqual(compute_streaks(days("2024-02-28", "2024-02-29", "2024-03-01"), D(2024, 3, 1)), (3, 3))
        # 平年沒有 2/29，2/28 → 3/1 就是連續
        self.assertEqual(compute_streaks(days("2023-02-27", "2023-02-28", "2023-03-01"), D(2023, 3, 2)), (3, 3))
        self.assertEqual(compute_streaks(days("2024-12-30", "2024-12-31", "2025-01-01"), D(2025, 1, 1)), (3, 3))
        self.assertEqual(compute_streaks(days("2024-04-30", "2024-05-01"), D(2024, 5, 2)), (2, 2))

    def test_longest_separate_from_current(self):
        ds = [D(2024, 1, 1) + dt.timedelta(days=i) for i in range(40)]   # 40 天
        ds += [D(2024, 6, 1), D(2024, 6, 2)]
        self.assertEqual(compute_streaks(days(*ds), D(2024, 6, 3)), (2, 40))
        self.assertEqual(compute_streaks(days(*ds), D(2024, 6, 5)), (0, 40))

    def test_clock_rolled_back(self):
        """系統時間往回調：「今天」之後的完成不計入目前連續，但仍算在最長連續裡。"""
        ds = days("2024-05-08", "2024-05-09", "2024-05-10")
        self.assertEqual(compute_streaks(ds, D(2024, 5, 5)), (0, 3))
        self.assertEqual(compute_streaks(ds, D(2024, 5, 9)), (2, 3))
        self.assertEqual(compute_streaks(ds, "2024-05-11"), (3, 3))

    def test_invalid_dates_ignored(self):
        ds = ["2024-05-09", "bad", None, "2023-02-29", 5, "2024-05-10"]
        self.assertEqual(compute_streaks(ds, D(2024, 5, 10)), (2, 2))
        with self.assertRaises(ValueError):
            compute_streaks([], "nope")

    def test_records_streaks_inject_today(self):
        r = Records(MemStore())
        for k in ("2024-12-30", "2024-12-31", "2025-01-01"):
            r.add(game(mode="daily", date=k), "win", at=ts(D.fromisoformat(k)))
        r.add(game(mode="daily", date="2025-01-02"), "quit", at=ts(D(2025, 1, 2)))
        self.assertEqual(r.streaks(D(2025, 1, 2)), (3, 3))
        self.assertEqual(r.streaks("2025-01-03"), (0, 3))
        self.assertEqual(r.career(D(2025, 1, 2))["streak"], 3)
        self.assertEqual(r.career(D(2025, 1, 2))["longest"], 3)
        self.assertIsInstance(r.streaks(), tuple)  # 不給 today 時用系統今天，介面不變


# ====================================================================== 資料品質
class LoadQualityTest(TempStoreCase):
    def test_missing_file(self):
        r = Records(self.store)
        self.assertEqual(r.items, [])
        self.assertFalse(r.load_report["corrupt"])

    def test_corrupt_json_backed_up(self):
        (self.dir / "history.json").write_text("{not json", encoding="utf-8")
        r = Records(self.store)
        self.assertEqual(r.items, [])
        self.assertTrue(r.load_report["corrupt"])
        backups = list(self.dir.glob("history.corrupt-*.json"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_text(encoding="utf-8"), "{not json")
        r.add(game(), "win")  # 之後還能正常寫入
        self.assertEqual(len(Records(self.store).items), 1)

    def test_wrong_top_level_type(self):
        self.write_history(42)
        r = Records(self.store)
        self.assertEqual(r.items, [])
        self.assertTrue(r.load_report["corrupt"])

    def test_old_format_file_still_readable(self):
        """舊版 history.json（沒有 v 欄位）照常讀取，欄位不變。"""
        old = [
            {"id": "a1", "at": ts(D(2024, 5, 2)), "mode": "daily", "date": "2024-05-02", "diff": "medium",
             "result": "win", "time": 300, "mistakes": 0, "hints": 1, "filled": 81},
            {"id": "a0", "at": ts(D(2024, 5, 1)), "mode": "normal", "date": None, "diff": "easy",
             "result": "quit", "time": 50, "mistakes": 2, "hints": 0, "filled": 40},
        ]
        self.write_history(old)
        r = Records(self.store)
        self.assertEqual(len(r.items), 2)
        for got, want in zip(r.items, old):
            self.assertEqual({k: got[k] for k in want}, want)
            self.assertEqual(got["v"], R.RECORD_VERSION)
        self.assertEqual(r.daily_wins(), {"2024-05-02"})

    def test_versioned_wrapper_format(self):
        self.write_history({"version": 2, "items": [
            {"id": "x", "at": 1700000000, "mode": "normal", "date": None, "diff": "hard", "result": "win",
             "time": 10, "mistakes": 0, "hints": 0, "filled": 81}]})
        self.assertEqual(len(Records(self.store).items), 1)

    def test_bad_records_skipped_and_defaults_filled(self):
        good = {"id": "ok", "at": 1700000000, "mode": "normal", "date": None, "diff": "easy",
                "result": "win", "time": 99, "mistakes": 1, "hints": 0, "filled": 81}
        self.write_history([
            good,
            "garbage", None, 5, [],
            {"id": "nodiff", "at": 1700000000, "result": "win"},
            {"id": "baddiff", "at": 1700000000, "diff": "insane", "result": "win"},
            {"id": "badres", "at": 1700000000, "diff": "easy", "result": "draw"},
            {"id": "noat", "diff": "easy", "result": "win"},
            {"id": "negat", "at": -5, "diff": "easy", "result": "win"},
            {"id": "hugeat", "at": 1e300, "diff": "easy", "result": "win"},
            {"id": "boolat", "at": True, "diff": "easy", "result": "win"},
            # 缺漏欄位但可以修補
            {"id": "partial", "at": 1700000001, "diff": "medium", "result": "quit",
             "time": "abc", "mistakes": -3, "hints": 2.6, "extra": "keep"},
            {"at": 1700000002, "diff": "expert", "result": "win", "mode": "daily", "date": "2023-02-29"},
            {"id": 7, "at": 1700000003, "diff": "hard", "result": "win", "date": "2023-11-14"},
        ])
        r = Records(self.store)
        ids = [x["id"] for x in r.items]
        self.assertEqual(ids, ["ok", "partial", None, "7"])
        self.assertEqual(r.load_report["bad"], 11)
        p = r.items[1]
        self.assertEqual((p["mode"], p["date"], p["time"], p["mistakes"], p["hints"], p["filled"]),
                         ("normal", None, 0, 0, 3, 0))
        self.assertEqual(p["extra"], "keep")
        self.assertIsNone(r.items[2]["date"])        # 不合法日期清成 None
        self.assertEqual(r.items[2]["mode"], "daily")
        self.assertEqual(r.items[3]["mode"], "daily")  # 有合法日期但缺 mode → 推定為每日挑戰
        # 所有統計函式在修補後的資料上都能跑
        r.career(); r.streaks(); r.filtered(); r.best_time("easy")
        self.assertEqual(r.daily_wins(), {"2023-11-14"})

    def test_dedupe_on_load(self):
        base = {"mode": "normal", "date": None, "diff": "easy", "time": 10, "mistakes": 0, "hints": 0, "filled": 81}
        self.write_history([
            dict(base, id="g", at=300, result="quit"),
            dict(base, id="g", at=200, result="win", time=77),   # 同一局：完成優先
            dict(base, id="g", at=100, result="win", time=88),
            dict(base, id="h", at=90, result="quit"),
            dict(base, id="h", at=80, result="quit"),
            dict(base, id=None, at=70, result="quit"),
            dict(base, id=None, at=60, result="quit"),            # 沒有 id 不去重
        ])
        r = Records(self.store)
        self.assertEqual([(x["id"], x["result"]) for x in r.items],
                         [("g", "win"), ("h", "quit"), (None, "quit"), (None, "quit")])
        self.assertEqual(r.items[0]["time"], 77)
        self.assertEqual(r.load_report["dup"], 3)

    def test_daily_one_win_per_day_on_load(self):
        mk = lambda gid, at, t, res="win": {"id": gid, "at": at, "mode": "daily", "date": "2024-05-02",
                                            "diff": "hard", "result": res, "time": t, "mistakes": 0,
                                            "hints": 0, "filled": 81}
        self.write_history([mk("c", 300, 30), mk("q", 250, 99, "quit"), mk("b", 200, 20), mk("a", 250, 25)])
        r = Records(self.store)
        wins = r.wins()
        self.assertEqual(len(wins), 1)
        self.assertEqual(wins[0]["id"], "b")          # 保留最早完成（at 最小）的那筆
        self.assertEqual(r.best_time("hard"), 20)
        self.assertEqual(len(r.items), 2)             # 同日的放棄紀錄仍保留
        self.assertEqual(r.career(D(2024, 5, 2))["daily_days"], 1)


class AddTest(TempStoreCase):
    def test_add_persists_with_version(self):
        r = Records(self.store)
        self.assertTrue(r.add(game("hard", elapsed=123.6, mistakes=2, hints=1, filled=81), "win"))
        data = json.loads((self.dir / "history.json").read_text(encoding="utf-8"))
        self.assertIsInstance(data, list)  # 外層仍是 list，舊版程式也讀得懂
        rec = data[0]
        self.assertEqual(rec["v"], R.RECORD_VERSION)
        self.assertEqual((rec["diff"], rec["result"], rec["time"], rec["mistakes"], rec["hints"], rec["filled"]),
                         ("hard", "win", 124, 2, 1, 81))
        for k in ("id", "at", "mode", "date"):
            self.assertIn(k, rec)
        self.assertEqual(Records(self.store).items, r.items)

    def test_same_game_not_recorded_twice(self):
        r = Records(self.store)
        g = game()
        self.assertTrue(r.add(g, "win"))
        self.assertFalse(r.add(g, "win"))
        self.assertFalse(r.add(g, "quit"))   # 已完成的局不會被改成放棄
        self.assertEqual(len(r.items), 1)
        self.assertEqual(r.items[0]["result"], "win")

    def test_quit_then_win_replaces(self):
        r = Records(self.store)
        r.add(game(), "quit")
        g = game(elapsed=50)
        r.add(g, "quit")
        g.elapsed = 80
        self.assertTrue(r.add(g, "win"))
        self.assertEqual(len(r.items), 2)
        self.assertEqual((r.items[0]["id"], r.items[0]["result"], r.items[0]["time"]), (g.id, "win", 80))

    def test_daily_second_win_same_day_ignored(self):
        r = Records(self.store)
        self.assertTrue(r.add(game("expert", "daily", "2024-05-05", elapsed=500), "win", at=ts(D(2024, 5, 5))))
        self.assertFalse(r.add(game("expert", "daily", "2024-05-05", elapsed=100), "win", at=ts(D(2024, 5, 5), 13)))
        self.assertTrue(r.add(game("expert", "daily", "2024-05-05"), "quit", at=ts(D(2024, 5, 5), 14)))
        self.assertEqual(len(r.wins()), 1)
        self.assertEqual(r.best_time("expert"), 500)
        self.assertEqual(r.career(D(2024, 5, 5))["daily_days"], 1)

    def test_invalid_game_ignored(self):
        r = Records(self.store)
        self.assertFalse(r.add(game("weird"), "win"))
        self.assertFalse(r.add(game(), "draw"))
        self.assertEqual(r.items, [])

    def test_limit_keeps_daily_wins(self):
        r = Records(FastStore())
        base = D(2020, 1, 1)
        for i in range(5):
            k = (base + dt.timedelta(days=i)).isoformat()
            r.add(game(mode="daily", date=k), "win", at=ts(base + dt.timedelta(days=i)))
        r.add(game(mode="daily", date="2019-12-31"), "quit", at=ts(D(2019, 12, 31)))
        for i in range(R.HISTORY_LIMIT + 20):
            r.add(game(), "quit", at=ts(D(2021, 1, 1)) + i)
        self.assertEqual(len(r.items), R.HISTORY_LIMIT + 5)
        self.assertEqual(len(r.daily_wins()), 5)
        self.assertEqual(r.streaks(D(2020, 1, 5)), (5, 5))
        self.assertEqual(sum(1 for x in r.items if x["result"] == "quit"), R.HISTORY_LIMIT)

    def test_clear(self):
        r = Records(self.store)
        r.add(game(mode="daily", date="2024-01-01"), "win")
        r.clear()
        self.assertEqual(r.items, [])
        self.assertEqual(Records(self.store).items, [])
        self.assertEqual(r.streaks(D(2024, 1, 1)), (0, 0))

    def test_daily_record(self):
        r = Records(MemStore())
        r.add(game(mode="daily", date="2024-01-01", elapsed=42), "win")
        self.assertEqual(r.daily_record("2024-01-01")["time"], 42)
        self.assertIsNone(r.daily_record("2024-01-02"))


# ====================================================================== 生涯總覽
class CareerTest(unittest.TestCase):
    OLD_KEYS = {"total", "wins", "rate", "time", "zero", "streak", "longest", "per"}
    OLD_PER = {"played", "wins", "best", "avg", "zero"}

    def test_empty(self):
        c = Records(MemStore()).career(D(2024, 1, 1))
        self.assertTrue(self.OLD_KEYS <= set(c))
        self.assertEqual((c["total"], c["wins"], c["rate"], c["time"], c["zero"]), (0, 0, None, 0, 0))
        self.assertEqual((c["recent7"], c["recent30"], c["trend"], c["trend_pct"]), (0, 0, [], None))
        self.assertEqual((c["daily_days"], c["daily_rate"], c["last_daily"], c["avg_mistakes"]), (0, None, None, None))
        for d in R.DIFF_KEYS:
            self.assertTrue(self.OLD_PER <= set(c["per"][d]))
            self.assertEqual(c["per"][d]["best"], None)
            self.assertEqual(c["per"][d]["rate"], None)

    def test_per_difficulty(self):
        r = Records(MemStore())
        t = D(2024, 6, 30)
        r.add(game("easy", elapsed=200, mistakes=0), "win", at=ts(t))
        r.add(game("easy", elapsed=100, mistakes=3), "win", at=ts(t))
        r.add(game("easy", elapsed=50, mistakes=0), "quit", at=ts(t))     # 放棄的不算最佳、不算零錯誤
        r.add(game("easy", elapsed=300, mistakes=0, hints=2), "win", at=ts(t))
        r.add(game("hard", elapsed=900, mistakes=1), "quit", at=ts(t))
        c = r.career(t)
        e = c["per"]["easy"]
        self.assertEqual((e["played"], e["wins"], e["best"], e["zero"], e["quits"]), (4, 3, 100, 2, 1))
        self.assertAlmostEqual(e["avg"], 200)
        self.assertAlmostEqual(e["rate"], 0.75)
        self.assertAlmostEqual(e["avg_mistakes"], 1.0)
        self.assertEqual(e["perfect"], 1)
        h = c["per"]["hard"]
        self.assertEqual((h["played"], h["wins"], h["best"], h["zero"], h["avg_mistakes"]), (1, 0, None, 0, None))
        self.assertEqual(c["per"]["medium"]["played"], 0)
        self.assertEqual((c["total"], c["wins"], c["quits"], c["zero"], c["perfect"], c["hints"]), (5, 3, 2, 2, 1, 2))
        self.assertAlmostEqual(c["rate"], 0.6)
        self.assertEqual(c["time"], 200 + 100 + 50 + 300 + 900)
        self.assertAlmostEqual(c["avg_mistakes"], 1.0)
        self.assertEqual(r.best_time("easy"), 100)

    def test_recent_windows(self):
        r = Records(MemStore())
        t = D(2024, 3, 10)
        for back in (0, 6, 7, 29, 30, 100):
            r.add(game(), "win", at=ts(t - dt.timedelta(days=back)))
        r.add(game(), "quit", at=ts(t))                                   # 放棄不算完成
        r.add(game(), "win", at=ts(t + dt.timedelta(days=1)))            # 未來（時間往回調）不算
        c = r.career(t)
        self.assertEqual(c["recent7"], 2)    # 今天、6 天前
        self.assertEqual(c["recent30"], 4)   # 再加 7、29 天前
        # 邊界：本地時間 00:00 與 23:59
        r2 = Records(MemStore())
        r2.add(game(), "win", at=dt.datetime(2024, 3, 4, 0, 0, 1).timestamp())
        r2.add(game(), "win", at=dt.datetime(2024, 3, 3, 23, 59, 59).timestamp())
        self.assertEqual(r2.career(t)["recent7"], 1)

    def test_trend(self):
        r = Records(MemStore())
        t = D(2024, 3, 10)
        # 先 4 局慢的、再 12 局逐漸變快：取最近 10 局，舊到新
        times = [500, 500, 500, 500] + [400 - 20 * i for i in range(12)]
        for i, x in enumerate(times):
            r.add(game("medium", elapsed=x), "win", at=ts(t) + i)
        r.add(game("medium", elapsed=1), "quit", at=ts(t) + 99)   # 放棄不進趨勢
        c = r.career(t)
        self.assertEqual([x["time"] for x in c["trend"]], times[-10:])
        self.assertLess(c["trend_pct"], 0)   # 變快 → 負值
        # 不同難度要先正規化：簡單題變慢也要被看出來
        r2 = Records(MemStore())
        for i, (d, x) in enumerate([("expert", 1000), ("easy", 100), ("expert", 1000), ("easy", 200)]):
            r2.add(game(d, elapsed=x), "win", at=ts(t) + i)
        self.assertGreater(r2.career(t)["trend_pct"], 0)
        r3 = Records(MemStore())
        r3.add(game(elapsed=10), "win", at=ts(t))
        self.assertIsNone(r3.career(t)["trend_pct"])

    def test_daily_stats(self):
        r = Records(MemStore())
        for k, res in (("2024-02-28", "win"), ("2024-02-29", "win"), ("2024-03-01", "quit"), ("2024-03-02", "win")):
            r.add(game("hard", "daily", k), res, at=ts(D.fromisoformat(k)))
        r.add(game("easy"), "win", at=ts(D(2024, 3, 2)))
        c = r.career(D(2024, 3, 2))
        self.assertEqual(c["daily_days"], 3)
        self.assertEqual(c["daily_played"], 4)
        self.assertAlmostEqual(c["daily_rate"], 0.75)
        self.assertEqual(c["last_daily"], "2024-03-02")
        self.assertEqual((c["streak"], c["longest"]), (1, 2))

    def test_json_serializable(self):
        r = Records(MemStore())
        r.add(game(), "win")
        json.dumps(r.career())


# ====================================================================== 篩選
class FilterTest(unittest.TestCase):
    def setUp(self):
        self.r = Records(MemStore())
        add = self.r.add
        add(game("easy", elapsed=300, mistakes=2), "win", at=ts(D(2024, 1, 1)))
        add(game("hard", "daily", "2024-01-05", elapsed=100, mistakes=0), "win", at=ts(D(2024, 1, 5)))
        add(game("easy", elapsed=200, mistakes=1), "quit", at=ts(D(2024, 1, 10)))
        add(game("easy", elapsed=50, mistakes=5), "win", at=ts(D(2024, 1, 31), 23))

    def test_old_signature_unchanged(self):
        r = self.r
        self.assertEqual(r.filtered(), r.items)
        self.assertEqual(len(r.filtered("easy")), 3)
        self.assertEqual(len(r.filtered("easy", "win")), 2)
        self.assertEqual(len(r.filtered("all", "all", "daily")), 1)
        self.assertEqual(len(r.filtered(diff="all", result="quit", mode="normal")), 1)

    def test_date_range(self):
        r = self.r
        self.assertEqual([x["time"] for x in r.filtered(start="2024-01-05", end="2024-01-10")], [200, 100])
        self.assertEqual(len(r.filtered(start=D(2024, 1, 31))), 1)        # 含當天 23 點
        self.assertEqual(len(r.filtered(end="2024-01-01")), 1)
        self.assertEqual(len(r.filtered("easy", "win", start="2024-01-02")), 1)
        self.assertEqual(r.filtered(start="2024-02-01"), [])
        with self.assertRaises(ValueError):
            r.filtered(start="2024/01/01")

    def test_sort(self):
        r = self.r
        self.assertEqual([x["time"] for x in r.filtered(sort="old")], [300, 100, 200, 50])
        self.assertEqual([x["time"] for x in r.filtered(sort="new")], [50, 200, 100, 300])
        self.assertEqual([x["time"] for x in r.filtered(sort="fast")], [50, 100, 200, 300])
        self.assertEqual([x["time"] for x in r.filtered(sort="slow")], [300, 200, 100, 50])
        self.assertEqual([x["mistakes"] for x in r.filtered(sort="mistakes")], [0, 1, 2, 5])
        self.assertEqual([x["time"] for x in r.filtered("easy", "win", sort="fast")], [50, 300])
        with self.assertRaises(ValueError):
            r.filtered(sort="random")
        self.assertEqual([x["time"] for x in r.items], [50, 200, 100, 300])  # 排序不改動原清單


if __name__ == "__main__":
    unittest.main()

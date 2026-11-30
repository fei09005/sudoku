"""遊玩紀錄與生涯統計。

history.json 的格式：紀錄清單（新到舊），每筆是
    {v, id, at, mode, date, diff, result, time, mistakes, hints, filled}
- v：紀錄格式版本（RECORD_VERSION）；舊檔沒有這個欄位，讀入時視為第 1 版並補齊。
- 檔案外層仍是 list，舊版程式也讀得懂；讀取時另外接受 {"version": n, "items": [...]} 外層格式。
- 讀到損毀的檔案不會當掉：整檔壞掉時先備份成 history.corrupt-時間.json；單筆壞掉的紀錄略過。

資料規則：
- 同一局（game id）只保留一筆紀錄；完成（win）優先於放棄（quit），其餘以最新的為準。
- 每日挑戰同一天只保留一筆完成紀錄（最早完成的那筆），連續天數與統計才不會重複計算。
- 一般紀錄最多 HISTORY_LIMIT 筆；每日挑戰的完成紀錄（每天最多一筆）不受裁切，連續天數才不會因為紀錄太多而斷掉。
- 「今天」一律用本地日期；統計函式都可注入 today 方便測試。
"""
from __future__ import annotations

import datetime as dt
import math
import shutil
import time
from collections.abc import Iterable

from engine import DIFF_KEYS

HISTORY_LIMIT = 1000
RECORD_VERSION = 2
RESULTS = ("win", "quit")
MODES = ("normal", "daily")
TREND_SIZE = 10  # 生涯總覽「最近 N 局用時趨勢」
SORTS = ("new", "old", "fast", "slow", "mistakes")

_MISSING = object()


# ------------------------------------------------------------ 小工具（純函式）
def _date(value) -> dt.date | None:
    """把 date／datetime／YYYY-MM-DD 字串轉成 date；不合法回傳 None。"""
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, str) and len(value) == 10:
        try:
            d = dt.date.fromisoformat(value)
        except ValueError:
            return None
        return d if d.isoformat() == value else None
    return None


def local_date(ts: float) -> dt.date:
    """unix 秒 → 本地日期。"""
    return dt.datetime.fromtimestamp(ts).date()


def _count(value, default=0) -> int:
    """非負整數欄位；不是數字（含 bool）、NaN、負數一律用預設值。"""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return default
    if isinstance(value, float):
        if not math.isfinite(value):
            return default
        value = round(value)
    return value if value >= 0 else default


def normalize_record(raw) -> dict | None:
    """把一筆讀進來的紀錄整理成目前格式；缺少關鍵欄位或無法修補時回傳 None（略過）。

    關鍵欄位：diff（四種難度之一）、result（win/quit）、at（可轉成本地時間的 unix 秒）。
    其他欄位缺漏或型別錯誤時補成合理預設值；不認得的額外欄位原樣保留。
    """
    if not isinstance(raw, dict):
        return None
    if raw.get("diff") not in DIFF_KEYS or raw.get("result") not in RESULTS:
        return None
    at = raw.get("at")
    if isinstance(at, bool) or not isinstance(at, (int, float)) or not math.isfinite(at) or at < 0:
        return None
    try:
        local_date(at)  # 太大的時間在 Windows 上會 OverflowError／OSError，畫面也無法顯示
    except (OverflowError, OSError, ValueError):
        return None
    rec = dict(raw)
    date = raw.get("date")
    rec["date"] = date if _date(date) is not None else None
    mode = raw.get("mode")
    rec["mode"] = mode if mode in MODES else ("daily" if rec["date"] else "normal")
    rid = raw.get("id")
    rec["id"] = str(rid) if isinstance(rid, (str, int)) and not isinstance(rid, bool) and str(rid) else None
    for k in ("time", "mistakes", "hints", "filled"):
        rec[k] = _count(raw.get(k))
    rec["v"] = RECORD_VERSION
    return rec


def _is_daily_win(r: dict) -> bool:
    return r["mode"] == "daily" and r["result"] == "win" and r["date"] is not None


def dedupe(items: Iterable[dict]) -> list[dict]:
    """清單（新到舊）去重：
    - 同一個 id：完成優先於放棄；同結果時保留較新（清單前面）的那筆，位置在較新那筆的位置。
    - 每日挑戰同一日期的完成紀錄：只保留最早完成（at 最小）的那筆。
    沒有 id 的舊紀錄不做 id 去重。
    """
    out: list[dict | None] = []
    by_id: dict[str, int] = {}
    for r in items:
        rid = r.get("id")
        if rid is not None and rid in by_id:
            j = by_id[rid]
            if out[j]["result"] != "win" and r["result"] == "win":
                out[j] = r
            continue
        if rid is not None:
            by_id[rid] = len(out)
        out.append(r)
    first_win: dict[str, int] = {}
    for j, r in enumerate(out):
        if _is_daily_win(r):
            k = first_win.get(r["date"])
            if k is None:
                first_win[r["date"]] = j
            elif r["at"] < out[k]["at"]:
                out[k] = None
                first_win[r["date"]] = j
            else:
                out[j] = None
    return [r for r in out if r is not None]


def trim(items: list[dict], limit: int = HISTORY_LIMIT) -> list[dict]:
    """保留最新的 limit 筆；更舊的只留每日挑戰完成紀錄（連續天數要用）。"""
    return items[:limit] + [r for r in items[limit:] if _is_daily_win(r)]


def compute_streaks(dates: Iterable, today: dt.date | str) -> tuple[int, int]:
    """每日挑戰連續天數（純函式）。回傳（目前連續天數, 最長連續天數）。

    - dates：已完成的每日挑戰日期（YYYY-MM-DD 字串或 date），重複、不合法的會被忽略。
    - 今天還沒完成不算中斷：從昨天往回數；昨天也沒做就是 0。
    - 系統時間往回調時，「今天」之後的日期不計入目前連續，但仍計入最長連續（那些確實完成過）。
    """
    day = _date(today)
    if day is None:
        raise ValueError(f"today 不是日期：{today!r}")
    ds = {d for d in (_date(x) for x in dates) if d is not None}
    one = dt.timedelta(days=1)
    if day not in ds:
        day -= one
    current = 0
    while day in ds:
        current += 1
        day -= one
    longest = run = 0
    prev = None
    for d in sorted(ds):
        run = run + 1 if prev is not None and d - prev == one else 1
        longest = max(longest, run)
        prev = d
    return current, longest


def _mean(xs: list) -> float | None:
    return sum(xs) / len(xs) if xs else None


# ------------------------------------------------------------ 紀錄
class Records:
    def __init__(self, store):
        self.store = store
        # 讀檔報告：corrupt＝整檔損毀（已備份）、bad＝略過的壞紀錄數、dup＝去掉的重複紀錄數
        self.load_report = {"corrupt": False, "backup": None, "bad": 0, "dup": 0}
        self.items: list[dict] = self._load()

    def _load(self) -> list[dict]:
        raw = self.store.load("history", _MISSING)
        if isinstance(raw, dict):  # 外層含版本號的格式
            raw = raw.get("items", _MISSING)
        if raw is _MISSING or raw is None:
            if raw is _MISSING:
                self._backup_corrupt()
            return []
        if not isinstance(raw, list):
            self._backup_corrupt()
            return []
        items = [r for r in map(normalize_record, raw) if r is not None]
        self.load_report["bad"] = len(raw) - len(items)
        clean = dedupe(items)
        self.load_report["dup"] = len(items) - len(clean)
        return clean

    def _backup_corrupt(self):
        """history.json 存在卻讀不出來：先另存備份，避免下一次存檔把它覆蓋掉。"""
        path_of = getattr(self.store, "_path", None)
        if not callable(path_of):
            return
        try:
            path = path_of("history")
            quarantined = not path.exists()
            if quarantined:
                # 新版 Store 讀到損毀的正式檔時，會先把它移到 history.corrupt；
                # 把它「搬」成帶時間的備份：下次損毀不會覆蓋它，之後啟動也不會重複回報
                path = path.with_suffix(".corrupt")
            if not path.exists() or path.stat().st_size == 0:
                return
            stamp = time.strftime("%Y%m%d-%H%M%S")
            dst = path.with_name(f"history.corrupt-{stamp}.json")
            n = 1
            while dst.exists():
                dst = path.with_name(f"history.corrupt-{stamp}-{n}.json")
                n += 1
            (shutil.move if quarantined else shutil.copyfile)(path, dst)
            self.load_report.update(corrupt=True, backup=str(dst))
        except OSError:
            pass

    def _save(self):
        self.store.save("history", self.items)

    # ------------------------------------------------------------ 寫入
    def add(self, game, result: str, at: float | None = None) -> bool:
        """記錄一局。回傳是否真的寫入（重複記錄、資料不合法時回傳 False）。

        - 同一局已記錄為完成 → 忽略；已記錄為放棄 → 以新的紀錄取代。
        - 每日挑戰同一天已有完成紀錄 → 不再新增第二筆完成。
        """
        filled = getattr(game, "filled", 0)
        rec = normalize_record({
            "id": getattr(game, "id", None), "at": time.time() if at is None else at,
            "mode": getattr(game, "mode", "normal"), "date": getattr(game, "date", None),
            "diff": getattr(game, "diff", None), "result": result,
            "time": round(getattr(game, "elapsed", 0) or 0), "mistakes": getattr(game, "mistakes", 0),
            "hints": getattr(game, "hints", 0), "filled": filled() if callable(filled) else filled,
        })
        if rec is None:
            return False
        if rec["id"] is not None:
            old = next((r for r in self.items if r["id"] == rec["id"]), None)
            if old is not None:
                if old["result"] == "win":
                    return False
                self.items.remove(old)
        if _is_daily_win(rec) and rec["date"] in self.daily_wins():
            return False
        self.items.insert(0, rec)
        self.items = trim(self.items)
        self._save()
        return True

    def clear(self):
        self.items = []
        self._save()

    # ------------------------------------------------------------ 查詢
    def wins(self, diff: str | None = None) -> list[dict]:
        return [r for r in self.items if r["result"] == "win" and (diff is None or r["diff"] == diff)]

    def best_time(self, diff: str) -> int | None:
        ws = self.wins(diff)
        return min(r["time"] for r in ws) if ws else None

    def filtered(self, diff="all", result="all", mode="all", start=None, end=None, sort=None) -> list[dict]:
        """篩選紀錄。前三個參數與舊版相同；新增（皆可省略）：
        - start／end：遊玩日期區間（本地日期，含頭尾），可給 date 或 YYYY-MM-DD。
        - sort：None／"new"（新到舊，預設）、"old"（舊到新）、"fast"（用時短到長）、
          "slow"（用時長到短）、"mistakes"（錯誤少到多）；同分時保持新到舊。
        """
        lo, hi = _date(start) if start is not None else None, _date(end) if end is not None else None
        if (start is not None and lo is None) or (end is not None and hi is None):
            raise ValueError("start／end 必須是日期或 YYYY-MM-DD")
        rows = [r for r in self.items
                if (diff == "all" or r["diff"] == diff)
                and (result == "all" or r["result"] == result)
                and (mode == "all" or r["mode"] == mode)]
        if lo is not None or hi is not None:
            rows = [r for r in rows
                    if (lo is None or local_date(r["at"]) >= lo) and (hi is None or local_date(r["at"]) <= hi)]
        if sort in (None, "new"):
            return rows
        if sort == "old":
            return rows[::-1]
        if sort == "fast":
            return sorted(rows, key=lambda r: r["time"])
        if sort == "slow":
            return sorted(rows, key=lambda r: -r["time"])
        if sort == "mistakes":
            return sorted(rows, key=lambda r: r["mistakes"])
        raise ValueError(f"不支援的排序：{sort!r}（可用 {', '.join(SORTS)}）")

    def daily_wins(self) -> set[str]:
        return {r["date"] for r in self.items if _is_daily_win(r)}

    def daily_record(self, key: str) -> dict | None:
        """某一天的每日挑戰完成紀錄（沒有就是 None），給日曆／分享用。"""
        return next((r for r in self.items if _is_daily_win(r) and r["date"] == key), None)

    def streaks(self, today: dt.date | str | None = None) -> tuple[int, int]:
        """回傳（目前連續天數, 最長連續天數）。今天還沒做也不會中斷連續。"""
        return compute_streaks(self.daily_wins(), today if today is not None else dt.date.today())

    def career(self, today: dt.date | str | None = None) -> dict:
        """生涯總覽。舊欄位不變，新增欄位見下方註解。"""
        day = _date(today) if today is not None else dt.date.today()
        if day is None:
            raise ValueError(f"today 不是日期：{today!r}")
        wins = self.wins()
        per = {}
        for d in DIFF_KEYS:
            ws = self.wins(d)
            played = sum(1 for r in self.items if r["diff"] == d)
            per[d] = {
                "played": played,
                "wins": len(ws),
                "best": min((r["time"] for r in ws), default=None),
                "avg": _mean([r["time"] for r in ws]),
                "zero": sum(1 for r in ws if r["mistakes"] == 0),
                # ---- 新增 ----
                "quits": played - len(ws),
                "rate": len(ws) / played if played else None,
                "avg_mistakes": _mean([r["mistakes"] for r in ws]),   # 完成局的平均錯誤
                "perfect": sum(1 for r in ws if r["mistakes"] == 0 and r["hints"] == 0),
            }
        cur, longest = self.streaks(day)

        # 最近 7／30 天（含今天）的完成局數，以本地日期計
        def recent(n):
            lo = day - dt.timedelta(days=n - 1)
            return sum(1 for r in wins if lo <= local_date(r["at"]) <= day)

        # 最近 N 局完成的用時趨勢（舊到新）；不同難度用時差很多，所以先除以該難度平均再比較
        last = wins[:TREND_SIZE][::-1]
        trend = [{"time": r["time"], "diff": r["diff"], "at": r["at"], "mistakes": r["mistakes"]} for r in last]
        ratios = [r["time"] / per[r["diff"]]["avg"] for r in last if per[r["diff"]]["avg"]]
        trend_pct = None
        if len(ratios) >= 2:
            half = len(ratios) // 2
            older, newer = _mean(ratios[:half]), _mean(ratios[half:])
            if older:
                trend_pct = newer / older - 1

        daily = [r for r in self.items if r["mode"] == "daily" and r["date"]]
        daily_days = self.daily_wins()
        played_days = {r["date"] for r in daily}
        return {
            "total": len(self.items), "wins": len(wins),
            "rate": len(wins) / len(self.items) if self.items else None,
            "time": sum(r["time"] for r in self.items),
            "zero": sum(1 for r in wins if r["mistakes"] == 0),
            "streak": cur, "longest": longest, "per": per,
            # ---- 新增 ----
            "quits": len(self.items) - len(wins),
            "hints": sum(r["hints"] for r in self.items),
            "perfect": sum(1 for r in wins if r["mistakes"] == 0 and r["hints"] == 0),
            "avg_mistakes": _mean([r["mistakes"] for r in wins]),
            "recent7": recent(7), "recent30": recent(30),
            "trend": trend, "trend_pct": trend_pct,
            "daily_days": len(daily_days),
            "daily_played": len(played_days),
            "daily_rate": len(daily_days) / len(played_days) if played_days else None,
            "last_daily": max(daily_days) if daily_days else None,
        }

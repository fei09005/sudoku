"""遊玩紀錄與生涯統計。"""
from __future__ import annotations

import datetime as dt
import time

from engine import DIFF_KEYS

HISTORY_LIMIT = 1000


class Records:
    def __init__(self, store):
        self.store = store
        self.items: list[dict] = store.load("history", [])

    def add(self, game, result: str):
        self.items.insert(0, {
            "id": game.id, "at": time.time(), "mode": game.mode, "date": game.date, "diff": game.diff,
            "result": result, "time": round(game.elapsed), "mistakes": game.mistakes,
            "hints": game.hints, "filled": game.filled(),
        })
        del self.items[HISTORY_LIMIT:]
        self.store.save("history", self.items)

    def clear(self):
        self.items = []
        self.store.save("history", self.items)

    # ------------------------------------------------------------ 查詢
    def wins(self, diff: str | None = None) -> list[dict]:
        return [r for r in self.items if r["result"] == "win" and (diff is None or r["diff"] == diff)]

    def best_time(self, diff: str) -> int | None:
        ws = self.wins(diff)
        return min(r["time"] for r in ws) if ws else None

    def filtered(self, diff="all", result="all", mode="all") -> list[dict]:
        return [r for r in self.items
                if (diff == "all" or r["diff"] == diff)
                and (result == "all" or r["result"] == result)
                and (mode == "all" or r["mode"] == mode)]

    def daily_wins(self) -> set[str]:
        return {r["date"] for r in self.items if r["mode"] == "daily" and r["result"] == "win" and r["date"]}

    def streaks(self) -> tuple[int, int]:
        """回傳（目前連續天數, 最長連續天數）。今天還沒做也不會中斷連續。"""
        wins = self.daily_wins()
        day = dt.date.today()
        if day.isoformat() not in wins:
            day -= dt.timedelta(days=1)
        current = 0
        while day.isoformat() in wins:
            current += 1
            day -= dt.timedelta(days=1)
        longest = run = 0
        prev = None
        for key in sorted(wins):
            d = dt.date.fromisoformat(key)
            run = run + 1 if prev and d - prev == dt.timedelta(days=1) else 1
            longest = max(longest, run)
            prev = d
        return current, longest

    def career(self) -> dict:
        wins = self.wins()
        per = {}
        for d in DIFF_KEYS:
            ws = self.wins(d)
            per[d] = {
                "played": sum(1 for r in self.items if r["diff"] == d),
                "wins": len(ws),
                "best": min((r["time"] for r in ws), default=None),
                "avg": sum(r["time"] for r in ws) / len(ws) if ws else None,
                "zero": sum(1 for r in ws if r["mistakes"] == 0),
            }
        cur, longest = self.streaks()
        return {
            "total": len(self.items), "wins": len(wins),
            "rate": len(wins) / len(self.items) if self.items else None,
            "time": sum(r["time"] for r in self.items),
            "zero": sum(1 for r in wins if r["mistakes"] == 0),
            "streak": cur, "longest": longest, "per": per,
        }

"""題目來源：每日挑戰、題目池（背景行程產生的新題）、內建題庫加等價變換。"""
from __future__ import annotations

import datetime as dt
import multiprocessing as mp
import queue
import random

import engine as E
from bank import BANK

POOL_SIZE = 2
# 週一..週日 的每日挑戰難度
DAILY_DIFF = ["easy", "medium", "medium", "hard", "medium", "hard", "expert"]


def today_key(d: dt.date | None = None) -> str:
    return (d or dt.date.today()).isoformat()


def from_seed(seed: str, rng: random.Random) -> dict:
    p = E.from_str(seed)
    s = E.solve(p)
    g = E.grade(p)
    tp, ts = E.transform(p, s, rng)
    return {"puzzle": tp, "solution": ts, "grade": E.slim(g)}


def daily_puzzle(key: str) -> dict:
    """以日期當亂數種子：同一天永遠得到同一題。"""
    diff = DAILY_DIFF[dt.date.fromisoformat(key).weekday()]
    rng = random.Random(f"sudoku-daily:{key}")
    seed = rng.choice(BANK[diff])
    return dict(from_seed(seed, rng), diff=diff)


def _worker_loop(requests, results):
    """背景行程：收到難度就用 MRV + 回溯挖洞法產生一題新題目。"""
    while True:
        diff = requests.get()
        if diff is None:
            return
        try:
            results.put(E.generate_payload(diff, max_tries=3000))
        except Exception:  # noqa: BLE001 - 背景出題失敗時改用題庫，不影響遊戲
            results.put(None)


class Supply:
    def __init__(self, store):
        self.store = store
        pool = store.load("pool", {})
        self.pool = {d: list(pool.get(d, [])) for d in E.DIFF_KEYS}
        self.proc = None
        self.busy = False

    def start(self):
        try:
            self.requests, self.results = mp.Queue(), mp.Queue()
            self.proc = mp.Process(target=_worker_loop, args=(self.requests, self.results), daemon=True)
            self.proc.start()
        except Exception:  # noqa: BLE001
            self.proc = None
        self.refill()

    def stop(self):
        if self.proc and self.proc.is_alive():
            self.proc.terminate()
            self.proc.join(timeout=1)

    def refill(self):
        if not self.proc or self.busy:
            return
        need = next((d for d in E.DIFF_KEYS if len(self.pool[d]) < POOL_SIZE), None)
        if need:
            self.busy = True
            self.requests.put(need)

    def poll(self):
        """由畫面迴圈定時呼叫，收下背景行程做好的題目。"""
        if not self.proc:
            return
        try:
            item = self.results.get_nowait()
        except queue.Empty:
            return
        self.busy = False
        if item:
            self.pool[item["diff"]].append(item)
            self.store.save("pool", self.pool)
        self.refill()

    def pool_sizes(self) -> dict:
        return {d: len(v) for d, v in self.pool.items()}

    def take(self, diff: str) -> dict:
        """優先拿題目池的新題；池子空了就用題庫母題做隨機變換（立即完成）。"""
        if self.pool[diff]:
            item = self.pool[diff].pop(0)
            self.store.save("pool", self.pool)
            self.refill()
            return {"diff": diff, "puzzle": E.from_str(item["p"]), "solution": E.from_str(item["s"]),
                    "grade": item["g"], "source": "fresh"}
        self.refill()
        rng = random.Random()
        return dict(from_seed(rng.choice(BANK[diff]), rng), diff=diff, source="bank")

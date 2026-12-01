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


_DIGITS = set("0123456789")


def _valid_item(item, diff=None) -> bool:
    """檢查題目池裡的一題是否完整可用（存檔可能損毀、背景行程可能回傳怪東西）。"""
    try:
        if not isinstance(item, dict) or item.get("diff") not in E.DIFF_KEYS:
            return False
        if diff is not None and item["diff"] != diff:
            return False
        p, s = item["p"], item["s"]
        if not (isinstance(p, str) and isinstance(s, str) and len(p) == 81 and len(s) == 81):
            return False
        if not (set(p) <= _DIGITS and set(s) <= _DIGITS) or "0" in s:
            return False
        if any(a != "0" and a != b for a, b in zip(p, s)):
            return False  # 提示數必須與解答一致
        if not isinstance(item.get("g"), dict):
            return False
        sol = E.from_str(s)
        return all(len(set(sol[i] for i in u)) == 9 for u in E.UNITS)  # 解答本身合法
    except (KeyError, TypeError, ValueError):
        return False


def _parent_alive() -> bool:
    parent = mp.parent_process()
    return parent is None or parent.is_alive()


def _worker_loop(requests, results):
    """背景行程：收到難度就用 MRV + 回溯挖洞法產生一題新題目。

    收到 None 就結束；主程式意外關閉（沒來得及 stop）時，最多約 1 秒後也會自行結束，不會留下孤兒行程。
    """
    while True:
        try:
            diff = requests.get(timeout=1)
        except queue.Empty:
            if not _parent_alive():
                return
            continue
        except (EOFError, OSError):  # 與主程式的管線斷了
            return
        if diff is None:
            return
        try:
            item = E.generate_payload(diff, max_tries=3000)
        except Exception:  # noqa: BLE001 - 背景出題失敗時改用題庫，不影響遊戲
            item = None
        try:
            results.put(item)
        except (EOFError, OSError, ValueError):
            return


MAX_RESTARTS = 3   # 背景行程意外結束時，最多自動重啟幾次
MAX_FAILS = 3      # 同一難度連續出題失敗幾次後，本次執行就不再請背景行程出這個難度


class Supply:
    """題目來源。背景行程的任何異常（啟動失敗、當掉、回傳壞資料）都只會讓它退回題庫出題，
    不會讓呼叫端（畫面迴圈）卡住或丟出例外。"""

    def __init__(self, store):
        self.store = store
        pool = store.load("pool", {})
        if not isinstance(pool, dict):
            pool = {}
        self.pool = {}
        for d in E.DIFF_KEYS:
            items = pool.get(d)
            self.pool[d] = [x for x in items if _valid_item(x, d)] if isinstance(items, list) else []
        self.proc = None
        self.requests = self.results = None
        self.busy = False
        self.pending = None  # 目前請背景行程出的難度
        self.restarts = 0
        self.fails = {d: 0 for d in E.DIFF_KEYS}

    # ------------------------------------------------------------ 背景行程
    def start(self):
        if self.proc is not None and self.proc.is_alive():
            return
        try:
            self.requests, self.results = mp.Queue(), mp.Queue()
            self.proc = mp.Process(target=_worker_loop, args=(self.requests, self.results), daemon=True)
            self.proc.start()
        except Exception:  # noqa: BLE001 - 開不了背景行程就只用題庫
            self._close_queues()
            self.proc = None
        self.busy = False
        self.refill()

    def stop(self):
        """結束背景行程：先請它自己結束，再 terminate，最後 kill；可重複呼叫。"""
        proc, self.proc = self.proc, None
        self.busy = False
        if proc is not None:
            try:
                if proc.is_alive():
                    try:
                        self.requests.put_nowait(None)
                    except Exception:  # noqa: BLE001
                        pass
                    proc.join(timeout=0.2)
                if proc.is_alive():
                    proc.terminate()
                    proc.join(timeout=1)
                if proc.is_alive():
                    proc.kill()
                    proc.join(timeout=1)
            except Exception:  # noqa: BLE001 - 關閉時不讓例外影響 App 結束
                pass
        self._close_queues()

    def _close_queues(self):
        for q in (self.requests, self.results):
            if q is None:
                continue
            try:
                q.cancel_join_thread()  # 不等待佇列裡沒送完的資料，避免結束時卡住
                q.close()
            except Exception:  # noqa: BLE001
                pass
        self.requests = self.results = None

    def _crashed(self):
        """背景行程意外結束：清理後有限次數重啟，超過就放棄（之後只用題庫）。"""
        self.stop()
        if self.restarts < MAX_RESTARTS:
            self.restarts += 1
            self.start()

    @property
    def alive(self) -> bool:
        return self.proc is not None and self.proc.is_alive()

    def refill(self):
        if not self.proc or self.busy:
            return
        need = next((d for d in E.DIFF_KEYS if len(self.pool[d]) < POOL_SIZE and self.fails[d] < MAX_FAILS), None)
        if need:
            try:
                self.requests.put(need)
                self.busy, self.pending = True, need
            except Exception:  # noqa: BLE001
                self._crashed()

    def poll(self):
        """由畫面迴圈定時呼叫，收下背景行程做好的題目（不會阻塞）。"""
        if not self.proc:
            return
        try:
            item = self.results.get_nowait()
        except queue.Empty:
            if not self.proc.is_alive():
                self._crashed()
            return
        except Exception:  # noqa: BLE001 - 管線損毀或資料無法解讀
            self._crashed()
            return
        self.busy = False
        if _valid_item(item):
            self.fails[item["diff"]] = 0
            self.pool[item["diff"]].append(item)
            self.store.save("pool", self.pool)
        elif self.pending in self.fails:
            self.fails[self.pending] += 1
        self.refill()

    # ------------------------------------------------------------ 取題
    def pool_sizes(self) -> dict:
        return {d: len(v) for d, v in self.pool.items()}

    def take(self, diff: str) -> dict:
        """優先拿題目池的新題；池子空了就用題庫母題做隨機變換（立即完成）。"""
        while self.pool[diff]:
            item = self.pool[diff].pop(0)
            self.store.save("pool", self.pool)
            if not _valid_item(item, diff):
                continue
            self.refill()
            return {"diff": diff, "puzzle": E.from_str(item["p"]), "solution": E.from_str(item["s"]),
                    "grade": item["g"], "source": "fresh"}
        self.refill()
        rng = random.Random()
        return dict(from_seed(rng.choice(BANK[diff]), rng), diff=diff, source="bank")

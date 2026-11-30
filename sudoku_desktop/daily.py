"""每日挑戰：日期 → 亂數種子 → 難度 → 題目，全部集中在這裡。

演算法必須與 puzzles.daily_puzzle 完全一致（同一天每個人、每個版本都拿到同一題）：
    rng  = random.Random("sudoku-daily:" + 日期)
    seed = rng.choice(BANK[難度])
    題目 = from_seed(seed, rng)   # 解題、評級後，用「同一個」rng 做等價變換
這裡的任何改動都會讓既有的每日挑戰題目改變，請先跑 tests/test_records_daily.py 的一致性測試。
"""
from __future__ import annotations

import datetime as dt
import random

from bank import BANK
from puzzles import from_seed

# 週一..週日 的每日挑戰難度（date.weekday() 的 0..6）
DAILY_DIFF = ["easy", "medium", "medium", "hard", "medium", "hard", "expert"]
# 亂數種子字串的前綴；改了就會換掉所有日期的題目
SEED_PREFIX = "sudoku-daily:"


def today_key(d: dt.date | None = None) -> str:
    """本地日期的 YYYY-MM-DD 字串；可傳入日期方便測試。"""
    return (d or dt.date.today()).isoformat()


def to_date(key: str | dt.date) -> dt.date:
    """把 YYYY-MM-DD 字串或 date（datetime 取其日期）轉成 date；格式錯誤丟 ValueError。"""
    if isinstance(key, dt.datetime):
        return key.date()
    if isinstance(key, dt.date):
        return key
    if not isinstance(key, str):
        raise ValueError(f"不是日期：{key!r}")
    return dt.date.fromisoformat(key)


def to_key(key: str | dt.date) -> str:
    """統一成標準的 YYYY-MM-DD 字串。"""
    return to_date(key).isoformat()


def is_valid_key(key) -> bool:
    """是否為合法且標準格式的 YYYY-MM-DD 日期字串。"""
    if not isinstance(key, str) or len(key) != 10:
        return False
    try:
        return dt.date.fromisoformat(key).isoformat() == key
    except ValueError:
        return False


def difficulty_for(key: str | dt.date) -> str:
    """該日期的每日挑戰難度（依星期幾決定）。"""
    return DAILY_DIFF[to_date(key).weekday()]


def rng_for(key: str | dt.date) -> random.Random:
    """該日期專屬、可重現的亂數產生器（每次呼叫都是全新狀態）。"""
    return random.Random(f"{SEED_PREFIX}{to_key(key)}")


def seed_for(key: str | dt.date) -> str:
    """該日期選中的題庫母題（81 字元字串，變換之前）。"""
    return rng_for(key).choice(BANK[difficulty_for(key)])


def daily_puzzle(key: str | dt.date) -> dict:
    """以日期當亂數種子：同一天永遠得到同一題。回傳 {puzzle, solution, grade, diff}。"""
    k = to_key(key)
    diff = difficulty_for(k)
    rng = rng_for(k)
    seed = rng.choice(BANK[diff])
    return dict(from_seed(seed, rng), diff=diff)


def week_schedule(start: str | dt.date | None = None, days: int = 7) -> list[tuple[str, str]]:
    """從 start（預設今天）起 days 天的 [(日期, 難度)]，給畫面預告用，不會實際出題。"""
    d0 = to_date(start) if start is not None else dt.date.today()
    out = []
    for i in range(days):
        d = d0 + dt.timedelta(days=i)
        out.append((d.isoformat(), difficulty_for(d)))
    return out

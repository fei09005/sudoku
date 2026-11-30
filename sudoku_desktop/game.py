"""一局遊戲的狀態與規則（不含畫面），可存成 JSON。

存檔格式（to_dict 的輸出）：
- v1（舊版，沒有 "v" 欄位）：undo 是完整快照的串列，每筆 [values, notes, hinted, selected]。
- v2（目前）："v": 2；undo 改存差異：第一筆是完整快照 [selected, values, notes, hinted]，
  之後每筆只記與前一筆不同的地方 [selected, 值差異, 筆記差異, hinted 或 null]，
  差異是攤平的 [格號, 新值, 格號, 新值, ...]，hinted 沒變時存 null。
from_dict 兩種格式都讀得進來；讀進來後記憶體內的 undo 一律是完整快照（tuple），
其他程式（畫面、上一步）不需要知道存檔格式。
"""
from __future__ import annotations

import math
import random
import time
import uuid

from engine import BOX, COL, DIFF_KEYS, PEERS, ROW

HINT_LIMIT = 3
UNDO_LIMIT = 200
SAVE_VERSION = 2
MODES = ("normal", "daily")
NOTE_MAX = (1 << 10) - 1  # 筆記用第 1..9 位元，保守允許到第 0..9 位元


# ------------------------------------------------------------------ 驗證小工具
def _is_int(x) -> bool:
    # JSON 的 true/false 在 Python 是 bool（int 的子類別），不能當成數字
    return type(x) is int


def _is_num(x) -> bool:
    return (type(x) is int or type(x) is float) and math.isfinite(x)


def _cells(seq, hi: int, lo: int = 0) -> list[int]:
    """檢查 81 格的串列，每格是 lo..hi 的整數；不合法就丟 ValueError。"""
    if not isinstance(seq, (list, tuple)) or len(seq) != 81:
        raise ValueError("格子數量不對")
    out = list(seq)
    for x in out:
        if not _is_int(x) or not lo <= x <= hi:
            raise ValueError("格子內容不合法")
    return out


def _index_list(seq) -> list[int]:
    if not isinstance(seq, (list, tuple)):
        raise ValueError("hinted 不是串列")
    out = []
    for x in seq:
        if not _is_int(x) or not 0 <= x < 81:
            raise ValueError("hinted 格號不合法")
        if x not in out:
            out.append(x)
    return out


def _selected(x) -> int:
    if not _is_int(x) or not -1 <= x < 81:
        raise ValueError("selected 不合法")
    return x


# ------------------------------------------------------------------ undo 差異編碼
def _diff(a, b) -> list[int]:
    """b 相對於 a 改了哪些格：攤平成 [格號, 新值, ...]。"""
    out = []
    for i, (x, y) in enumerate(zip(a, b)):
        if x != y:
            out += (i, y)
    return out


def _apply(base: list[int], flat, hi: int) -> list[int]:
    if not isinstance(flat, (list, tuple)) or len(flat) % 2:
        raise ValueError("差異格式不對")
    out = list(base)
    for k in range(0, len(flat), 2):
        i, v = flat[k], flat[k + 1]
        if not _is_int(i) or not 0 <= i < 81 or not _is_int(v) or not 0 <= v <= hi:
            raise ValueError("差異內容不合法")
        out[i] = v
    return out


def _encode_step(prev, snap) -> list:
    values, notes, hinted, sel = snap
    if prev is None:
        return [sel, list(values), list(notes), list(hinted)]
    pv, pn, ph, _ = prev
    return [sel, _diff(pv, values), _diff(pn, notes), None if list(hinted) == list(ph) else list(hinted)]


def _decode_undo_v2(items) -> list[tuple]:
    if not isinstance(items, list):
        raise ValueError("undo 不是串列")
    out, prev = [], None
    for it in items:
        if not isinstance(it, list) or len(it) != 4:
            raise ValueError("undo 項目格式不對")
        sel, a, b, h = it
        if prev is None:
            values, notes, hinted = _cells(a, 9), _cells(b, NOTE_MAX), _index_list(h)
        else:
            values, notes = _apply(prev[0], a, 9), _apply(prev[1], b, NOTE_MAX)
            hinted = list(prev[2]) if h is None else _index_list(h)
        prev = (values, notes, hinted, _selected(sel))
        out.append(prev)
    return out[-UNDO_LIMIT:]


def _decode_undo_v1(items) -> list[tuple]:
    if not isinstance(items, list):
        raise ValueError("undo 不是串列")
    out = []
    for it in items:
        if not isinstance(it, (list, tuple)) or len(it) != 4:
            raise ValueError("undo 項目格式不對")
        values, notes, hinted, sel = it
        out.append((_cells(values, 9), _cells(notes, NOTE_MAX), _index_list(hinted), _selected(sel)))
    return out[-UNDO_LIMIT:]


class Game:
    def __init__(self, data: dict):
        self.__dict__.update(data)

    # ---------------------------------------------------------- 建立與存取
    @classmethod
    def new(cls, mode: str, src: dict, date: str | None = None) -> "Game":
        now = time.time()
        return cls({
            "id": uuid.uuid4().hex[:10], "mode": mode, "date": date, "diff": src["diff"],
            "puzzle": list(src["puzzle"]), "solution": list(src["solution"]), "grade": src.get("grade"),
            "values": list(src["puzzle"]), "notes": [0] * 81, "hinted": [],
            "selected": src["puzzle"].index(0), "notes_mode": False,
            "mistakes": 0, "hints": 0, "moves": 0, "elapsed": 0.0,
            "paused": False, "done": False, "undo": [],
            "started_at": now, "saved_at": now,
        })

    @classmethod
    def from_dict(cls, data) -> "Game | None":
        """從存檔還原（v1 舊格式或 v2）；資料不合法時回傳 None，不會丟例外。"""
        try:
            return cls._from_dict(data)
        except (KeyError, TypeError, ValueError, IndexError, AttributeError, OverflowError):
            return None

    @classmethod
    def _from_dict(cls, data) -> "Game | None":
        if not isinstance(data, dict):
            return None
        d = {k: v for k, v in data.items() if isinstance(k, str) and not k.startswith("_")}
        ver = d.pop("v", 1)
        if not _is_int(ver) or ver < 1:
            return None

        # 盤面：一定要有，而且彼此一致（題目的提示數字不能被改掉）
        puzzle = _cells(d["puzzle"], 9)
        solution = _cells(d["solution"], 9, lo=1)
        values = _cells(d["values"], 9)
        notes = _cells(d["notes"], NOTE_MAX)
        for i in range(81):
            if puzzle[i] and (solution[i] != puzzle[i] or values[i] != puzzle[i]):
                return None
        if d.get("diff") not in DIFF_KEYS:
            return None  # 畫面用 DIFFS[g.diff] 查表，難度不對會讓畫面當掉
        mode = d.get("mode", "normal")
        if mode not in MODES:
            return None

        now = time.time()
        d.update(puzzle=puzzle, solution=solution, values=values, notes=notes, mode=mode)
        d["id"] = d["id"] if isinstance(d.get("id"), str) and d["id"] else uuid.uuid4().hex[:10]
        d["date"] = d["date"] if isinstance(d.get("date"), str) else None
        d["grade"] = d["grade"] if isinstance(d.get("grade"), dict) else None
        d["hinted"] = _index_list(d.get("hinted", []))
        d["selected"] = _selected(d.get("selected", -1))
        for k in ("notes_mode", "paused", "done"):
            v = d.get(k, False)
            if not isinstance(v, bool):
                raise ValueError(f"{k} 不是布林值")
            d[k] = v
        for k in ("mistakes", "hints", "moves"):
            v = d.get(k, 0)
            if not _is_int(v) or v < 0:
                raise ValueError(f"{k} 不合法")
        d["hints"] = min(d.get("hints", 0), HINT_LIMIT)
        d.setdefault("mistakes", 0)
        d.setdefault("moves", 0)
        el = d.get("elapsed", 0.0)
        if not _is_num(el) or el < 0:
            raise ValueError("elapsed 不合法")
        d["elapsed"] = float(el)
        for k in ("started_at", "saved_at"):
            v = d.get(k)
            # 畫面會用 datetime.fromtimestamp 顯示存檔時間，超出範圍的值改成現在
            d[k] = float(v) if _is_num(v) and 0 < v < 1e11 else now

        # 上一步紀錄壞掉不影響繼續玩：丟掉紀錄就好
        try:
            raw = d.get("undo", [])
            d["undo"] = _decode_undo_v1(raw) if ver == 1 else _decode_undo_v2(raw)
        except (TypeError, ValueError, IndexError):
            d["undo"] = []

        g = cls(d)
        g._from_version = ver  # 讓 App 知道要不要立刻改寫成新格式
        return g

    def to_dict(self) -> dict:
        """輸出可以直接 json.dump 的 dict（v2 格式）。各串列都是複本，事後改動遊戲不影響它。"""
        d = {k: v for k, v in self.__dict__.items() if not k.startswith("_")}
        d["v"] = SAVE_VERSION
        d["values"] = list(self.values)
        d["notes"] = list(self.notes)
        d["hinted"] = list(self.hinted)
        d["elapsed"] = round(float(self.elapsed), 3)
        d["undo"] = self._encode_undo()
        return d

    def _encode_undo(self) -> list:
        """undo 差異編碼。快照建立後不會再被修改，所以每筆的編碼結果可以快取：
        每秒存檔時只需重新編碼新增的快照（通常 0 筆），不必每次比對 200 筆。"""
        cache = self.__dict__.get("_undo_cache") or {}
        fresh, out, prev = {}, [], None
        for snap in self.undo:
            hit = cache.get(id(snap))
            # 用 is 比對同一個物件（快取同時持有參照，id 不會被重複使用）
            if hit is not None and hit[0] is snap and hit[1] is prev:
                enc = hit[2]
            else:
                enc = _encode_step(prev, snap)
            fresh[id(snap)] = (snap, prev, enc)
            out.append(enc)
            prev = snap
        self._undo_cache = fresh
        return out

    # ---------------------------------------------------------- 查詢
    @property
    def hints_left(self) -> int:
        return HINT_LIMIT - self.hints

    def filled(self) -> int:
        return sum(1 for v in self.values if v)

    def digit_counts(self) -> list[int]:
        c = [0] * 10
        for v in self.values:
            c[v] += 1
        return c

    def is_given(self, i: int) -> bool:
        return self.puzzle[i] != 0

    def is_wrong(self, i: int) -> bool:
        return self.values[i] != 0 and self.values[i] != self.solution[i]

    def is_peer(self, i: int, j: int) -> bool:
        return ROW[i] == ROW[j] or COL[i] == COL[j] or BOX[i] == BOX[j]

    def solved(self) -> bool:
        return self.values == self.solution

    @property
    def playable(self) -> bool:
        return not self.done and not self.paused

    # ---------------------------------------------------------- 操作
    def _snapshot(self):
        self.undo.append((self.values[:], self.notes[:], self.hinted[:], self.selected))
        if len(self.undo) > UNDO_LIMIT:
            self.undo.pop(0)

    def _clear_peer_notes(self, i: int, d: int):
        bit = ~(1 << d)
        for p in PEERS[i]:
            self.notes[p] &= bit

    def select(self, i: int):
        if self.playable:
            self.selected = i

    def move(self, dr: int, dc: int):
        if not self.playable:
            return
        i = max(0, self.selected)
        self.selected = (ROW[i] + dr) % 9 * 9 + (COL[i] + dc) % 9

    def toggle_notes(self):
        if self.playable:
            self.notes_mode = not self.notes_mode

    def input(self, d: int, as_note: bool | None = None) -> str | None:
        """填入數字。回傳 'note'、'ok'、'wrong'、'win' 或 None（無效操作）。
        as_note：None 依目前的筆記模式；True／False 強制寫筆記或填數字，不改變筆記模式。"""
        i = self.selected
        if not self.playable or i < 0 or self.is_given(i):
            return None
        if self.notes_mode if as_note is None else as_note:
            if self.values[i]:
                return None
            self._snapshot()
            self.notes[i] ^= 1 << d
            self.moves += 1
            return "note"
        if self.values[i] == d:
            return None
        self._snapshot()
        self.values[i] = d
        self.notes[i] = 0
        self.moves += 1
        if d != self.solution[i]:
            self.mistakes += 1
            return "wrong"
        self._clear_peer_notes(i, d)
        return self._check_win("ok")

    def erase(self) -> bool:
        i = self.selected
        if not self.playable or i < 0 or self.is_given(i) or (not self.values[i] and not self.notes[i]):
            return False
        self._snapshot()
        self.values[i] = 0
        self.notes[i] = 0
        if i in self.hinted:
            self.hinted.remove(i)
        self.moves += 1
        return True

    def undo_last(self) -> bool:
        if not self.playable or not self.undo:
            return False
        self.values, self.notes, self.hinted, sel = self.undo.pop()
        self.values, self.notes, self.hinted = list(self.values), list(self.notes), list(self.hinted)
        if sel >= 0:
            self.selected = sel
        self.moves += 1
        return True

    def hint(self, rng: random.Random | None = None) -> str | None:
        """隨機挑一個空白或填錯的格子填入正確答案；每局最多 3 次。"""
        if not self.playable or self.hints_left <= 0:
            return None
        targets = [i for i in range(81) if self.values[i] != self.solution[i]]
        if not targets:
            return None
        i = (rng or random).choice(targets)
        self._snapshot()
        self.values[i] = self.solution[i]
        self.notes[i] = 0
        self._clear_peer_notes(i, self.solution[i])
        if i not in self.hinted:
            self.hinted.append(i)
        self.hints += 1
        self.moves += 1
        self.selected = i
        return self._check_win("ok")

    def _check_win(self, result: str) -> str:
        if self.solved():
            self.done = True
            self.selected = -1
            return "win"
        return result

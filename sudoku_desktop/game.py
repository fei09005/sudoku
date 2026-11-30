"""一局遊戲的狀態與規則（不含畫面），可存成 JSON。"""
from __future__ import annotations

import random
import time
import uuid

from engine import BOX, COL, PEERS, ROW

HINT_LIMIT = 3
UNDO_LIMIT = 200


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
        try:
            if all(len(data[k]) == 81 for k in ("puzzle", "solution", "values", "notes")):
                g = cls(data)
                g.undo = [tuple(u) for u in g.undo]
                return g
        except (KeyError, TypeError):
            pass
        return None

    def to_dict(self) -> dict:
        return dict(self.__dict__)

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

    def input(self, d: int) -> str | None:
        """填入數字。回傳 'note'、'ok'、'wrong'、'win' 或 None（無效操作）。"""
        i = self.selected
        if not self.playable or i < 0 or self.is_given(i):
            return None
        if self.notes_mode:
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

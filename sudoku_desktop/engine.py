"""數獨引擎。

- 暴力解：位元遮罩 + 最小剩餘值（MRV）啟發法 + 回溯搜尋，用來檢查唯一解與產生終盤。
- 人類技巧解題器：由易到難套用技巧，記錄每種技巧用了幾次，作為難度分級依據。
- 出題：挖洞法，每挖一格都要求「唯一解」且「用該難度允許的技巧解得開」。
- 等價變換：數字換名、帶內換列、帶與帶互換、轉置，盤面不同但難度不變。
"""
from __future__ import annotations

import random
from itertools import combinations

ALL = 0x3FE  # 位元 1..9 代表數字 1..9

ROW = [i // 9 for i in range(81)]
COL = [i % 9 for i in range(81)]
BOX = [(i // 27) * 3 + (i % 9) // 3 for i in range(81)]

UNITS: list[list[int]] = (
    [[r * 9 + c for c in range(9)] for r in range(9)]
    + [[r * 9 + c for r in range(9)] for c in range(9)]
    + [[(b // 3 * 3 + k // 3) * 9 + b % 3 * 3 + k % 3 for k in range(9)] for b in range(9)]
)
PEERS: list[tuple[int, ...]] = [
    tuple(j for j in range(81) if j != i and (ROW[j] == ROW[i] or COL[j] == COL[i] or BOX[j] == BOX[i]))
    for i in range(81)
]
SEES: list[frozenset[int]] = [frozenset(p) for p in PEERS]
PC = [bin(m).count("1") for m in range(1024)]


# ---------------------------------------------------------------- 暴力解
def _search(grid, limit, rng=None):
    g = list(grid)
    rows, cols, boxes = [0] * 9, [0] * 9, [0] * 9
    for i, v in enumerate(g):
        if v:
            b = 1 << v
            if (rows[ROW[i]] | cols[COL[i]] | boxes[BOX[i]]) & b:
                return 0, None
            rows[ROW[i]] |= b
            cols[COL[i]] |= b
            boxes[BOX[i]] |= b
    empties = [i for i in range(81) if not g[i]]
    count = 0
    solution = None

    def rec():
        nonlocal count, solution
        best, best_mask, best_n = -1, 0, 10
        for i in empties:  # MRV：挑候選數最少的空格
            if g[i]:
                continue
            m = ~(rows[ROW[i]] | cols[COL[i]] | boxes[BOX[i]]) & ALL
            n = PC[m]
            if n == 0:
                return False
            if n < best_n:
                best, best_mask, best_n = i, m, n
                if n == 1:
                    break
        if best < 0:
            count += 1
            if solution is None:
                solution = g[:]
            return count >= limit
        r, c, bx = ROW[best], COL[best], BOX[best]
        digits = [d for d in range(1, 10) if best_mask >> d & 1]
        if rng is not None:
            rng.shuffle(digits)
        for d in digits:  # 回溯
            b = 1 << d
            g[best] = d
            rows[r] |= b
            cols[c] |= b
            boxes[bx] |= b
            if rec():
                return True
            rows[r] ^= b
            cols[c] ^= b
            boxes[bx] ^= b
        g[best] = 0
        return False

    rec()
    return count, solution


def count_solutions(grid, limit=2) -> int:
    return _search(grid, limit)[0]


def solve(grid):
    return _search(grid, 1)[1]


def random_solution(rng: random.Random):
    return _search([0] * 81, 1, rng)[1]


# ---------------------------------------------------------------- 人類技巧
# (id, 中文名稱, 等級, 權重)；等級 1 基本、2 中階、3 進階、4 魚形高階
TECHS = [
    ("hiddenSingle", "隱性唯一", 1, 1),
    ("nakedSingle", "唯一候選數", 1, 2),
    ("pointing", "區塊摒除（宮→線）", 2, 8),
    ("claiming", "區塊摒除（線→宮）", 2, 10),
    ("nakedPair", "顯性數對", 2, 12),
    ("hiddenPair", "隱性數對", 2, 16),
    ("nakedTriple", "顯性三數組", 2, 20),
    ("hiddenTriple", "隱性三數組", 2, 26),
    ("xWing", "X-Wing", 3, 40),
    ("xyWing", "XY-Wing", 3, 45),
    ("nakedQuad", "顯性四數組", 3, 50),
    ("hiddenQuad", "隱性四數組", 3, 55),
    ("swordfish", "Swordfish", 4, 80),
    ("jellyfish", "Jellyfish", 4, 100),
]
TECH = {t[0]: {"name": t[1], "level": t[2], "weight": t[3]} for t in TECHS}


class _Grader:
    def __init__(self, puzzle):
        self.val = list(puzzle)
        self.cand = [0] * 81
        self.empty = 0
        self.broken = False
        for i in range(81):
            if self.val[i]:
                continue
            self.empty += 1
            m = ALL
            for p in PEERS[i]:
                if self.val[p]:
                    m &= ~(1 << self.val[p])
            self.cand[i] = m

    # -- 基本操作
    def place(self, i, d):
        val, cand = self.val, self.cand
        val[i] = d
        cand[i] = 0
        self.empty -= 1
        nb = ~(1 << d)
        for p in PEERS[i]:
            if not val[p]:
                cand[p] &= nb
                if not cand[p]:
                    self.broken = True

    def elim(self, i, bits):
        if self.val[i] or not (self.cand[i] & bits):
            return False
        self.cand[i] &= ~bits
        if not self.cand[i]:
            self.broken = True
        return True

    # -- 等級 1
    def hidden_single(self):
        cand = self.cand
        for u in UNITS:
            for d in range(1, 10):
                b = 1 << d
                pos = [i for i in u if cand[i] & b]
                if len(pos) == 1:
                    self.place(pos[0], d)
                    return True
        return False

    def naked_single(self):
        for i in range(81):
            m = self.cand[i]
            if not self.val[i] and PC[m] == 1:
                self.place(i, m.bit_length() - 1)
                return True
        return False

    # -- 等級 2
    def pointing(self):
        cand = self.cand
        for bx in range(9):
            u = UNITS[18 + bx]
            for d in range(1, 10):
                b = 1 << d
                pos = [i for i in u if cand[i] & b]
                if len(pos) < 2:
                    continue
                hit = False
                if len({ROW[i] for i in pos}) == 1:
                    for i in UNITS[ROW[pos[0]]]:
                        if BOX[i] != bx and self.elim(i, b):
                            hit = True
                if len({COL[i] for i in pos}) == 1:
                    for i in UNITS[9 + COL[pos[0]]]:
                        if BOX[i] != bx and self.elim(i, b):
                            hit = True
                if hit:
                    return True
        return False

    def claiming(self):
        cand = self.cand
        for li in range(18):
            line = set(UNITS[li])
            for d in range(1, 10):
                b = 1 << d
                pos = [i for i in UNITS[li] if cand[i] & b]
                if len(pos) < 2 or len({BOX[i] for i in pos}) != 1:
                    continue
                hit = False
                for i in UNITS[18 + BOX[pos[0]]]:
                    if i not in line and self.elim(i, b):
                        hit = True
                if hit:
                    return True
        return False

    def naked_subset(self, n):
        cand, val = self.cand, self.val
        for u in UNITS:
            cells = [i for i in u if not val[i] and 2 <= PC[cand[i]] <= n]
            if len(cells) < n:
                continue
            for combo in combinations(cells, n):
                union = 0
                for i in combo:
                    union |= cand[i]
                if PC[union] != n:
                    continue
                hit = False
                for i in u:
                    if i not in combo and self.elim(i, union):
                        hit = True
                if hit:
                    return True
        return False

    def hidden_subset(self, n):
        cand, val = self.cand, self.val
        for u in UNITS:
            if sum(1 for i in u if not val[i]) <= n:
                continue
            digs = []
            for d in range(1, 10):
                pm = 0
                for k in range(9):
                    if cand[u[k]] >> d & 1:
                        pm |= 1 << k
                if 2 <= PC[pm] <= n:
                    digs.append((d, pm))
            if len(digs) < n:
                continue
            for combo in combinations(digs, n):
                pos = dm = 0
                for d, pm in combo:
                    pos |= pm
                    dm |= 1 << d
                if PC[pos] != n:
                    continue
                hit = False
                for k in range(9):
                    if pos >> k & 1 and self.elim(u[k], ALL & ~dm):
                        hit = True
                if hit:
                    return True
        return False

    # -- 等級 3、4：魚形（2=X-Wing、3=Swordfish、4=Jellyfish）
    def fish(self, n):
        cand = self.cand
        for d in range(1, 10):
            b = 1 << d
            for orient in (0, 1):
                base = []
                for L in range(9):
                    u = UNITS[orient * 9 + L]
                    m = 0
                    for k in range(9):
                        if cand[u[k]] & b:
                            m |= 1 << k
                    if 2 <= PC[m] <= n:
                        base.append((L, m))
                if len(base) < n:
                    continue
                for combo in combinations(base, n):
                    cover = base_set = 0
                    for L, m in combo:
                        cover |= m
                        base_set |= 1 << L
                    if PC[cover] != n:
                        continue
                    hit = False
                    for k in range(9):
                        if not cover >> k & 1:
                            continue
                        cu = UNITS[(1 - orient) * 9 + k]
                        for j in range(9):
                            if not base_set >> j & 1 and self.elim(cu[j], b):
                                hit = True
                    if hit:
                        return True
        return False

    def xy_wing(self):
        cand, val = self.cand, self.val
        for p in range(81):
            xy = cand[p]
            if val[p] or PC[xy] != 2:
                continue
            wings = [i for i in PEERS[p] if not val[i] and PC[cand[i]] == 2 and PC[cand[i] & xy] == 1]
            for a, c in combinations(wings, 2):
                ma, mb = cand[a], cand[c]
                if ma & xy == mb & xy:
                    continue
                z = ma & ~xy
                if z != mb & ~xy:
                    continue
                hit = False
                for i in PEERS[a]:
                    if i != c and i != p and i in SEES[c] and self.elim(i, z):
                        hit = True
                if hit:
                    return True
        return False


def grade(puzzle, max_level=4) -> dict:
    """用人類技巧解題，回傳 solved、最高等級 level、各技巧次數 counts、分數 score。"""
    g = _Grader(puzzle)
    steps = [
        ("hiddenSingle", g.hidden_single), ("nakedSingle", g.naked_single),
        ("pointing", g.pointing), ("claiming", g.claiming),
        ("nakedPair", lambda: g.naked_subset(2)), ("hiddenPair", lambda: g.hidden_subset(2)),
        ("nakedTriple", lambda: g.naked_subset(3)), ("hiddenTriple", lambda: g.hidden_subset(3)),
        ("xWing", lambda: g.fish(2)), ("xyWing", g.xy_wing),
        ("nakedQuad", lambda: g.naked_subset(4)), ("hiddenQuad", lambda: g.hidden_subset(4)),
        ("swordfish", lambda: g.fish(3)), ("jellyfish", lambda: g.fish(4)),
    ]
    steps = [s for s in steps if TECH[s[0]]["level"] <= max_level]
    counts: dict[str, int] = {}
    level = 0
    while g.empty > 0 and not g.broken:
        for tid, fn in steps:
            if fn():
                counts[tid] = counts.get(tid, 0) + 1
                level = max(level, TECH[tid]["level"])
                break
        else:
            break  # 卡住：需要更高階的技巧
    solved = g.empty == 0 and not g.broken
    score = sum(TECH[t]["weight"] * n for t, n in counts.items())
    return {"solved": solved, "level": level, "counts": counts, "score": score, "values": g.val}


# ---------------------------------------------------------------- 分級
DIFF_KEYS = ["easy", "medium", "hard", "expert"]
DIFFS = {
    "easy": {"label": "簡單", "max_level": 1, "min_clues": 36,
             "rule": "只靠排除法（唯一候選數、隱性唯一）就能解完"},
    "medium": {"label": "中等", "max_level": 2, "min_clues": 28,
               "rule": "需要區塊摒除、數對或三數組"},
    "hard": {"label": "困難", "max_level": 3, "min_clues": 22,
             "rule": "需要 X-Wing、XY-Wing 或四數組，用 1–2 次"},
    "expert": {"label": "專家", "max_level": 4, "min_clues": 17,
               "rule": "需要 Swordfish／Jellyfish，或 X-Wing 級技巧用 3 次以上"},
}


def clue_count(p) -> int:
    return sum(1 for v in p if v)


def classify(puzzle, g=None):
    """依技巧等級、進階技巧使用頻率與提示數決定難度；解不開回傳 None。"""
    g = g or grade(puzzle)
    if not g["solved"]:
        return None
    n3 = sum(n for t, n in g["counts"].items() if TECH[t]["level"] == 3)
    n4 = sum(n for t, n in g["counts"].items() if TECH[t]["level"] == 4)
    clues = clue_count(puzzle)
    if n4 > 0 or n3 >= 3:
        return "expert"
    if g["level"] == 3:
        return "hard"
    if g["level"] == 2:
        return "medium" if clues <= 35 else None
    return "easy" if clues >= 36 else None


def _dig_once(diff, rng):
    spec = DIFFS[diff]
    solution = random_solution(rng)
    puzzle = solution[:]
    floor = spec["min_clues"] + (rng.randrange(5) if diff == "easy" else rng.randrange(4) if diff == "medium" else 0)
    clues = 81
    order = list(range(81))
    rng.shuffle(order)
    for i in order:
        if clues <= floor:
            break
        v = puzzle[i]
        puzzle[i] = 0
        if count_solutions(puzzle, 2) != 1 or not grade(puzzle, spec["max_level"])["solved"]:
            puzzle[i] = v
            continue
        clues -= 1
    return puzzle, solution


def generate(diff, rng=None, max_tries=300):
    """產生指定難度的新題目；回傳 dict(puzzle, solution, grade) 或 None。"""
    rng = rng or random.Random()
    for _ in range(max_tries):
        puzzle, solution = _dig_once(diff, rng)
        g = grade(puzzle)
        if classify(puzzle, g) == diff:
            return {"puzzle": puzzle, "solution": solution, "grade": slim(g)}
    return None


def slim(g):
    return {"counts": g["counts"], "level": g["level"], "score": g["score"]}


def generate_payload(diff, max_tries=300):
    """給背景行程呼叫：產生一題並轉成可存 JSON 的格式。"""
    r = generate(diff, max_tries=max_tries)
    if not r:
        return None
    return {"diff": diff, "p": to_str(r["puzzle"]), "s": to_str(r["solution"]), "g": r["grade"]}


# ---------------------------------------------------------------- 等價變換
def transform(puzzle, solution, rng: random.Random):
    digit = list(range(1, 10))
    rng.shuffle(digit)
    digit = [0] + digit

    def lines():
        bands = [0, 1, 2]
        rng.shuffle(bands)
        out = []
        for b in bands:
            ks = [0, 1, 2]
            rng.shuffle(ks)
            out += [b * 3 + k for k in ks]
        return out

    rows, cols, flip = lines(), lines(), rng.random() < 0.5
    p, s = [0] * 81, [0] * 81
    for r in range(9):
        for c in range(9):
            src = cols[c] * 9 + rows[r] if flip else rows[r] * 9 + cols[c]
            p[r * 9 + c] = digit[puzzle[src]]
            s[r * 9 + c] = digit[solution[src]]
    return p, s


def to_str(a) -> str:
    return "".join(str(v) for v in a)


def from_str(s: str) -> list[int]:
    return [0 if ch == "." else int(ch) for ch in s]

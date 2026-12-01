"""數獨引擎。

- 暴力解：位元遮罩 + 最小剩餘值（MRV）啟發法 + 回溯搜尋，用來檢查唯一解與產生終盤。
- 人類技巧解題器：由易到難套用技巧，記錄每種技巧用了幾次，作為難度分級依據。
  grade() 逐步計數（題庫、每日挑戰以它為準）；grade_stable() 以「輪」計數，與掃描順序、等價變換無關。
- 出題：挖洞法，每挖一格都要求「唯一解」且「用該難度允許的技巧解得開」；
  檢查順序由便宜到昂貴（單一數字傳播 → 唯一解回溯 → 完整評級），並記住過程中符合難度的盤面。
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
    """人類技巧解題器。

    兩種模式：
    - 逐步模式（batch=None，grade() 使用）：每種技巧找到「掃描順序上第一個有效果的實例」就套用並回報。
    - 批次模式（batch 為 dict，grade_stable() 使用）：在同一個盤面快照上收集該技巧「所有」實例的
      刪除／填入，不立即修改盤面，之後由 commit() 一次套用。結果與掃描順序無關。
    """

    def __init__(self, puzzle):
        self.val = list(puzzle)
        self.cand = [0] * 81
        self.empty = 0
        self.broken = False
        self.batch = None   # 批次模式：{格: 要刪的候選位元}
        self.places = None  # 批次模式：[(格, 數字)]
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
        if self.places is not None:  # 批次模式：先記下，commit() 再填
            self.places.append((i, d))
            return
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
        if self.batch is not None:  # 批次模式：只記錄，盤面快照維持不變
            self.batch[i] = self.batch.get(i, 0) | (self.cand[i] & bits)
            return True
        self.cand[i] &= ~bits
        if not self.cand[i]:
            self.broken = True
        return True

    def _done(self):
        """技巧掃描結束時的回傳值：逐步模式代表「沒找到」，批次模式代表「有沒有收集到東西」。"""
        return bool(self.batch or self.places)

    def commit(self):
        """批次模式：把收集到的刪除與填入一次套用到盤面。"""
        batch, places = self.batch, self.places
        self.batch = self.places = None
        cand, val = self.cand, self.val
        for i, bits in batch.items():
            if not val[i]:
                cand[i] &= ~bits
                if not cand[i]:
                    self.broken = True
        for i, d in places:
            if val[i]:
                if val[i] != d:
                    self.broken = True  # 同一格被要求填兩種數字：題目本身矛盾
                continue
            if not cand[i] >> d & 1:
                self.broken = True  # 同一單位兩格都被要求填同一數字：題目本身矛盾
                continue
            self.place(i, d)

    # -- 等級 1
    def hidden_single(self):
        # 位元累加：ones＝出現過的數字，twos＝出現兩次以上的數字；ones & ~twos 即只出現一次的數字。
        # 與「逐單位、逐數字、逐格」的掃描順序完全相同，只是每個單位只走一次 9 格。
        cand = self.cand
        for u in UNITS:
            ones = twos = 0
            for i in u:
                m = cand[i]
                twos |= ones & m
                ones |= m
            s = ones & ~twos
            while s:
                b = s & -s
                d = b.bit_length() - 1
                for i in u:
                    if cand[i] & b:
                        self.place(i, d)
                        break
                if self.places is None:
                    return True
                s ^= b
        return self._done()

    def naked_single(self):
        for i in range(81):
            m = self.cand[i]
            if not self.val[i] and PC[m] == 1:
                self.place(i, m.bit_length() - 1)
                if self.places is None:
                    return True
        return self._done()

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
                if hit and self.batch is None:
                    return True
        return self._done()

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
                if hit and self.batch is None:
                    return True
        return self._done()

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
                if hit and self.batch is None:
                    return True
        return self._done()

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
                if hit and self.batch is None:
                    return True
        return self._done()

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
                    if hit and self.batch is None:
                        return True
        return self._done()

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
                if hit and self.batch is None:
                    return True
        return self._done()


def _steps(g, max_level):
    steps = [
        ("hiddenSingle", g.hidden_single), ("nakedSingle", g.naked_single),
        ("pointing", g.pointing), ("claiming", g.claiming),
        ("nakedPair", lambda: g.naked_subset(2)), ("hiddenPair", lambda: g.hidden_subset(2)),
        ("nakedTriple", lambda: g.naked_subset(3)), ("hiddenTriple", lambda: g.hidden_subset(3)),
        ("xWing", lambda: g.fish(2)), ("xyWing", g.xy_wing),
        ("nakedQuad", lambda: g.naked_subset(4)), ("hiddenQuad", lambda: g.hidden_subset(4)),
        ("swordfish", lambda: g.fish(3)), ("jellyfish", lambda: g.fish(4)),
    ]
    return [s for s in steps if TECH[s[0]]["level"] <= max_level]


def _run(g, max_level, batch):
    steps = _steps(g, max_level)
    counts: dict[str, int] = {}
    level = 0
    while g.empty > 0 and not g.broken:
        for tid, fn in steps:
            if batch:
                g.batch, g.places = {}, []
                found = fn()
                if found:
                    g.commit()
                else:
                    g.batch = g.places = None
            else:
                found = fn()
            if found:
                counts[tid] = counts.get(tid, 0) + 1
                level = max(level, TECH[tid]["level"])
                break
        else:
            break  # 卡住：需要更高階的技巧
    solved = g.empty == 0 and not g.broken
    score = sum(TECH[t]["weight"] * n for t, n in counts.items())
    return {"solved": solved, "level": level, "counts": counts, "score": score, "values": g.val}


def grade(puzzle, max_level=4) -> dict:
    """用人類技巧解題，回傳 solved、最高等級 level、各技巧次數 counts、分數 score。

    逐步模式：每一步只套用「掃描順序上第一個」有效果的技巧實例，counts 是步數。
    題庫母題與每日挑戰的評級都以這個函式為準（行為不可改動）。
    counts 會因盤面掃描順序而略有不同；要與方向無關的次數請用 grade_stable()。

    另外：只要 solved 為真，題目必定唯一解（每一步都是對「所有解」都成立的推論）。
    """
    return _run(_Grader(puzzle), max_level, False)


def grade_stable(puzzle, max_level=4) -> dict:
    """與掃描順序無關的評級（回傳格式同 grade()）。

    以「輪」計數：每一輪找出目前可用的最簡單技巧，在同一盤面快照上收集它的「所有」實例一次套用，
    該技巧記 1 次。因為每種技巧都對列／行、各單位、各數字一視同仁，等價變換（數字換名、
    列行重排、轉置）後每一輪的盤面也只是跟著變換，所以 counts、level、score 完全不變。
    counts 的意義是「卡關後需要動用該技巧的輪數」，數字會比 grade() 的步數小。
    """
    return _run(_Grader(puzzle), max_level, True)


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


def _singles_fill(puzzle):
    """只用唯一候選數＋隱性唯一一直填到卡住（批次傳播，比 grade(p, 1) 快數倍）。

    回傳填過的盤面（可能還有空格）；發現矛盾回傳 None。
    單一數字的填入一定正確（對所有解都成立），填了之後其他「唯一」只會更多不會消失，
    所以不論順序結果都一樣：填得滿 ⇔ grade(p, 1) 解得開 ⇒ 任何 max_level 都解得開，而且等級只有 1。
    填過的盤面與原題的解完全相同，所以可以拿它去做唯一解檢查，回溯會快很多。
    """
    val = list(puzzle)
    cand = [0] * 81
    empty = 0
    for i in range(81):
        if val[i]:
            continue
        empty += 1
        m = ALL
        for p in PEERS[i]:
            if val[p]:
                m &= ~(1 << val[p])
        if not m:
            return None
        cand[i] = m
    while empty:
        todo = {}
        for i in range(81):
            m = cand[i]
            if m and not m & (m - 1):
                todo[i] = m
        for u in UNITS:
            ones = twos = 0
            for i in u:
                m = cand[i]
                twos |= ones & m
                ones |= m
            s = ones & ~twos
            while s:
                b = s & -s
                s ^= b
                for i in u:
                    if cand[i] & b:
                        if todo.get(i, b) != b:
                            return None
                        todo[i] = b
                        break
        if not todo:
            break  # 卡住：需要更進階的技巧
        for i, b in todo.items():
            if not cand[i] & b:
                return None
            val[i] = b.bit_length() - 1
            cand[i] = 0
            empty -= 1
            nb = ~b
            for p in PEERS[i]:
                if not val[p]:
                    m = cand[p] & nb
                    if not m:
                        return None
                    cand[p] = m
    return val


def _singles_solve(puzzle) -> bool:
    """只靠唯一候選數＋隱性唯一能否解完。"""
    r = _singles_fill(puzzle)
    return r is not None and all(r)


def _dig(diff, rng, stable=False):
    """挖洞一輪。回傳 (最終盤面, 終盤, 過程中最後一個符合 diff 的 (盤面, grade) 或 None)。

    每挖一格的判斷與舊版等價（同一個 rng 挖出的最終盤面完全相同），只是檢查順序由便宜到昂貴：
    1. 先跑 _singles_fill()：只靠單一數字就解得開 ⇒ 一定唯一解、grade 一定解得開，直接接受。
       挖洞前半段幾乎都在這一關結束，不必跑回溯也不必跑完整評級。
    2. 單一數字卡住時：中等以上先用 count_solutions()（MRV 回溯）擋掉多解盤面——而且是對
       「單一數字已填好」的盤面做回溯（解集合相同、空格少很多，快數倍）——因為解不開的盤面
       要把進階技巧全試一遍才會放棄；通過後再用 grade(max_level) 判斷解不解得開。
       （題目永遠是某個終盤的子集，至少一解；grade 的每一步都是對「所有解」成立的推論，
       所以 grade 解得開 ⇒ 必定唯一解；唯一解檢查只是便宜的前置過濾，不改變結果。）
    3. 挖洞時順便記錄中間盤面的分級（max_level 內解得開時，完整 grade 與受限 grade 相同），
       最後的盤面若不符難度、但中途曾經符合，就用最後一個符合的中途盤面，不必整輪重來。
    """
    spec = DIFFS[diff]
    max_level = spec["max_level"]
    solution = random_solution(rng)
    puzzle = solution[:]
    floor = spec["min_clues"] + (rng.randrange(5) if diff == "easy" else rng.randrange(4) if diff == "medium" else 0)
    clues = 81
    order = list(range(81))
    rng.shuffle(order)
    best = None
    easy_now = True  # 目前盤面是否只靠單一數字就解得開（剛開始是完整終盤）
    for i in order:
        if clues <= floor:
            break
        v = puzzle[i]
        puzzle[i] = 0
        if easy_now:
            # 目前盤面只靠單一數字就解得開，而挖掉的格子光看同行列宮的提示就只剩一個可能：
            # 先填回它就回到原盤面，所以新盤面也只靠單一數字就解得開，不必再跑傳播。
            seen = 0
            for q in PEERS[i]:
                seen |= 1 << puzzle[q]
            if PC[seen & ALL] == 8:
                clues -= 1
                if diff == "easy" and clues >= 36:
                    best = (puzzle[:], None)
                continue
        filled = _singles_fill(puzzle)
        if filled is not None and all(filled):
            clues -= 1
            # 等級 1：只可能是「簡單」（提示數 ≥ 36）；評級等最後再算一次
            if diff == "easy" and clues >= 36:
                best = (puzzle[:], None)
            continue
        if (max_level == 1 or filled is None
                or (max_level >= 2 and count_solutions(filled, 2) != 1)
                or not (g := grade(puzzle, max_level))["solved"]):
            puzzle[i] = v
            continue
        clues -= 1
        easy_now = False
        if classify(puzzle, g) == diff and (not stable or classify(puzzle, grade_stable(puzzle)) == diff):
            best = (puzzle[:], g)
    if best and best[1] is None:
        best = (best[0], grade(best[0]))
    return puzzle, solution, best


def _dig_once(diff, rng):
    """舊介面：只回傳挖到底的盤面與終盤。"""
    puzzle, solution, _best = _dig(diff, rng)
    return puzzle, solution


def generate(diff, rng=None, max_tries=300, stable=True):
    """產生指定難度的新題目；回傳 dict(puzzle, solution, grade) 或 None。

    stable=True（預設）時，題目還必須在 grade_stable() 下也分到同一難度，
    也就是「不論盤面怎麼等價變換、技巧從哪裡開始掃，都算同一難度」，避免困難／專家邊界的題目
    換個方向看就變成另一級。grade 欄位仍是 grade() 的結果（與題庫、畫面顯示一致）。
    """
    rng = rng or random.Random()
    for _ in range(max_tries):
        _puzzle, solution, best = _dig(diff, rng, stable)
        if best and count_solutions(best[0], 2) == 1:  # 最後再保險確認一次唯一解（約 1ms）
            puzzle, g = best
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

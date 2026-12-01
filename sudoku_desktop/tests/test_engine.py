"""引擎、題庫與出題來源的測試（只用標準函式庫，不開任何視窗）。

執行：python -m unittest discover -s sudoku_desktop/tests -v
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import multiprocessing as mp
import os
import random
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import engine as E  # noqa: E402
import puzzles as P  # noqa: E402
from bank import BANK  # noqa: E402
from storage import Store  # noqa: E402

# ------------------------------------------------------------------ 黃金資料
# 以下皆由「修改前」的引擎產生，用來保證行為完全沒變。
# 每日挑戰：日期 -> (難度, 題目, 解答, 技巧次數, 等級, 分數)
DAILY_EXPECTED = {
    "2026-11-01": ("expert", "010000058000004000870100006001030004020900107900080000000000370030000500092700060",
                   "214369758569874213873125496681537924325946187947281635156498372738612549492753861",
                   {"hiddenSingle": 52, "nakedPair": 1, "nakedSingle": 4, "pointing": 3, "xWing": 1, "xyWing": 2}, 3, 226),
    "2026-11-02": ("easy", "052004803060070025080000097000960300023010970890027000048700030130280760200040080",
                   "752694813369871425481532697517968342623415978894327156948756231135289764276143589",
                   {"hiddenSingle": 44}, 1, 44),
    "2026-11-03": ("medium", "083006750760028000090004006000009060800070510071600230030400000010800000600090000",
                   "283916754764528391195734826352189467846273519971645238537461982419852673628397145",
                   {"hiddenSingle": 50, "nakedSingle": 2, "pointing": 1}, 2, 62),
    "2026-11-04": ("medium", "007300050900086403300005267009100500030009074600800000100632000000000000850000000",
                   "467321958925786413318495267789143526531269874642857391194632785273518649856974132",
                   {"hiddenSingle": 50, "nakedPair": 1, "nakedSingle": 3}, 2, 68),
    "2026-11-05": ("hard", "300010075400009600001070890004003006000502007506000300003400002000000000840600130",
                   "369814275487259613251376894724193586138562947596748321913485762672931458845627139",
                   {"hiddenPair": 2, "hiddenSingle": 49, "nakedPair": 1, "nakedSingle": 4, "pointing": 1, "xyWing": 2}, 3, 199),
    "2026-11-06": ("medium", "010000600002070009090601247009040005400000732070302000761000800000000070058000900",
                   "517924683642873519893651247239748165486195732175362498761239854924586371358417926",
                   {"hiddenSingle": 50, "nakedSingle": 2, "pointing": 1}, 2, 62),
    "2026-11-07": ("hard", "460090003000240500005106800350002000900000607000480000076800005000000700009057100",
                   "468795213713248596295136874351672489984513627627489351176824935532961748849357162",
                   {"hiddenPair": 2, "hiddenSingle": 49, "nakedPair": 1, "nakedSingle": 4, "pointing": 1, "xyWing": 2}, 3, 199),
    "2026-11-08": ("expert", "000500070000130090900002308100320000245000000003014000300090000400000007008000405",
                   "832549671567138294914672358179325846245986713683714529356497182421853967798261435",
                   {"hiddenSingle": 54, "nakedPair": 1, "nakedSingle": 2, "pointing": 5, "swordfish": 1, "xyWing": 5}, 4, 415),
    "2026-11-09": ("easy", "590010000000005600026479050050180200872500091000000835680901372200800900049002000",
                   "594618723718325649326479158953184267872563491461297835685941372237856914149732586",
                   {"hiddenSingle": 44}, 1, 44),
    "2026-11-10": ("medium", "000520003640090002000740600076039405980000300000270060700460030060000070500910000",
                   "891526743647193852325748691176839425982654317453271968718462539269385174534917286",
                   {"hiddenSingle": 49, "nakedSingle": 1, "pointing": 1}, 2, 59),
    "2026-11-11": ("medium", "001290070000430000000000000080907500090000047700502896006009000507000002420700068",
                   "361298475978435621254671389682947513195386247743512896836129754517864932429753168",
                   {"hiddenSingle": 51, "nakedSingle": 1, "pointing": 2}, 2, 69),
    "2026-11-12": ("hard", "004003080000000001209000030900500000050301802040000010006984070000700300000000006",
                   "564213789783496251219857634931528467657341892842679513326984175195762348478135926",
                   {"hiddenSingle": 52, "nakedPair": 1, "nakedSingle": 5, "pointing": 2, "xyWing": 1}, 3, 135),
    "2026-11-13": ("medium", "801049000050008042070150000008002070690400020007900000705800030900700006006001007",
                   "861249753359678142274153698548362971693417825127985364715826439982734516436591287",
                   {"hiddenSingle": 47, "nakedSingle": 4, "pointing": 2}, 2, 71),
    "2026-11-14": ("hard", "004000000900400268070000900500006000083001750000020100800600070700230000005000000",
                   "324869517951473268678152934517386429283941756469527183892614375746235891135798642",
                   {"hiddenSingle": 52, "nakedPair": 1, "nakedSingle": 5, "pointing": 2, "xyWing": 1}, 3, 135),
    "2026-11-15": ("expert", "604051080010000000903007060000070450000000030805000970050040000008600000270500008",
                   "624951783517386294983427165169873452742195836835264971351748629498632517276519348",
                   {"hiddenSingle": 53, "nakedPair": 1, "nakedSingle": 2, "pointing": 8, "xWing": 1, "xyWing": 2}, 3, 263),
    "2026-11-16": ("easy", "070000008309840567000710000000004076780200490054087130000103600003000081007098320",
                   "475369218319842567628715943231954876786231495954687132842173659593426781167598324",
                   {"hiddenSingle": 45}, 1, 45),
    "2026-11-17": ("medium", "000950410071004980000810057002001570000040008700600000100500000004080000609070030",
                   "238957416571264983496813257862391574913745628745628391127536849354189762689472135",
                   {"hiddenSingle": 51, "nakedSingle": 1, "pointing": 1}, 2, 61),
    "2026-11-18": ("medium", "900052000060700209300000000480000300095304070000000194800000006040630510510470000",
                   "974852631168743259352961487481297365695314872723586194839125746247639518516478923",
                   {"hiddenSingle": 49, "nakedSingle": 2, "pointing": 3}, 2, 77),
    "2026-11-19": ("hard", "010020067020000019600000005300806400009005700040090080008400000000259100000007000",
                   "914523867825764319673918245352876491189345726746192583598431672467259138231687954",
                   {"hiddenSingle": 54, "nakedSingle": 1, "pointing": 4, "xyWing": 1}, 3, 133),
    "2026-11-20": ("medium", "003740900000009300040000105020000503036908012009000000060520709000403050050007030",
                   "183745926675219348942836175728164593536978412419352867364521789297483651851697234",
                   {"hiddenSingle": 49, "nakedSingle": 2, "pointing": 3}, 2, 77),
    "2026-11-21": ("hard", "900314000000000000030008002000000000340070590100850060010600300000700050070042900",
                   "928314675461527839735968412857496123346271598192853764219685347684739251573142986",
                   {"hiddenSingle": 55, "nakedPair": 1, "nakedSingle": 1, "pointing": 1, "xWing": 1, "xyWing": 1}, 3, 162),
    "2026-11-22": ("expert", "293400070001007600006050400000009000070500000800000104008200503000000020050304000",
                   "293461875541837692786952431125649387374518269869723154918276543437185926652394718",
                   {"claiming": 1, "hiddenSingle": 51, "nakedPair": 1, "nakedSingle": 5, "pointing": 4, "swordfish": 1, "xyWing": 1}, 4, 240),
    "2026-11-23": ("easy", "009680400083007005100009738006702503502418970800000102070951000001030050000070309",
                   "759683421283147695164529738416792583532418976897365142378951264941236857625874319",
                   {"hiddenSingle": 43}, 1, 43),
    "2026-11-24": ("medium", "029030500007619200800027603000040700035000006000060000900054000104096000063070900",
                   "629438571357619284841527693296143758735982416418765329982354167174296835563871942",
                   {"hiddenSingle": 49, "nakedSingle": 1, "pointing": 1}, 2, 59),
    "2026-11-25": ("medium", "130000087005708004008000092010460870806500200004017006050109020000080000001000005",
                   "132946587965728134748351692513462879876593241294817356657139428429685713381274965",
                   {"hiddenSingle": 49, "nakedSingle": 1, "pointing": 2}, 2, 67),
    "2026-11-26": ("hard", "084000005053810042000090830460320000090040050030000060041000000000007000000481000",
                   "984732615753816942612594837468325791197648253235179468841263579326957184579481326",
                   {"hiddenSingle": 51, "nakedSingle": 3, "nakedTriple": 1, "pointing": 1, "xyWing": 1}, 3, 130),
    "2026-11-27": ("medium", "003902406400500010052460000800206005300050908000080060000000000007045600600090543",
                   "183972456469538217752461839894216375316754928275389164548623791937145682621897543",
                   {"hiddenSingle": 50, "pointing": 1}, 2, 58),
    "2026-11-28": ("hard", "004900000008267000500100000201800090350070000007000005020000530100700960000000014",
                   "714935286938267451562184379241856793356479128897321645429618537185743962673592814",
                   {"claiming": 1, "hiddenPair": 1, "hiddenSingle": 54, "nakedSingle": 1, "nakedTriple": 1, "pointing": 1, "xWing": 1}, 3, 150),
    "2026-11-29": ("expert", "030420050090000040001006000000001080080259000300007006910004003000300000400060700",
                   "637428951892513647541976832274631589186259374359847126915784263768392415423165798",
                   {"claiming": 1, "hiddenSingle": 51, "nakedPair": 1, "nakedSingle": 5, "pointing": 4, "swordfish": 1, "xyWing": 1}, 4, 240),
    "2026-11-30": ("easy", "678042130400100587030790040082931405004856003000000000045079308000000004800010250",
                   "678542139429163587531798642782931465914856723356427891245679318163285974897314256",
                   {"hiddenSingle": 42}, 1, 42),
}

# 題庫內容與順序（不可改動）
BANK_SHA256 = '6166613539727d9f347461009b3c014da9621944959f86456234cc9656de285b'
# 題庫 96 題＋各 2 個變換、max_level 2 與 4 的 grade() 完整結果
GRADE_SHA256 = '65d7fc5c3be6aaee4e957ae12a692043a28a88d1e36ed3de69f9b8f57085cc5e'
# 固定種子挖洞到底的盤面
DIG_EXPECTED = {
    ("easy", 0): "180020053540308271070000000000816532000030009300095004050083027807902140000104005",
    ("easy", 1): "938500604470060028600800000210400005090000060045070290020100037007385002004090050",
    ("medium", 0): "080604950009008000005000043450002001020000038108096502000060000010000069060710005",
    ("medium", 1): "004000100000900008100020936009008060000507004030100009600200803000009000043071050",
    ("hard", 0): "000090000890006300000450000000504000000300902340010008180000090000100200020009075",
    ("hard", 1): "005009060000062400000830070802007000000400003007900845000005906026000000900000004",
}


# ------------------------------------------------------------------ 共用工具
def _random_partial(rng, holes_lo=40, holes_hi=62):
    """隨機終盤挖掉若干格（不保證唯一解），回傳 (題目, 這個終盤)。"""
    sol = E.random_solution(rng)
    p = sol[:]
    order = list(range(81))
    rng.shuffle(order)
    for i in order[:rng.randrange(holes_lo, holes_hi)]:
        p[i] = 0
    return p, sol


def _valid_solution(s):
    return all(v for v in s) and all(len({s[i] for i in u}) == 9 for u in E.UNITS)


class _CheckedGrader(E._Grader):
    """每次填入／刪除候選數時，確認沒有違反已知的某一個解。"""

    def __init__(self, puzzle, solution, case):
        super().__init__(puzzle)
        self.solution = solution
        self.case = case
        self.n_place = self.n_elim = 0

    def place(self, i, d):
        if self.solution[i] != d:
            self.case.fail(f"填入錯誤：格 {i} 填 {d}，正解 {self.solution[i]}")
        self.n_place += 1
        super().place(i, d)

    def elim(self, i, bits):
        if not self.val[i] and self.cand[i] & bits & (1 << self.solution[i]):
            self.case.fail(f"刪除錯誤：格 {i} 刪掉了正解 {self.solution[i]}")
        hit = super().elim(i, bits)
        self.n_elim += hit
        return hit

    def commit(self):
        super().commit()
        for i in range(81):
            if not self.val[i] and not self.cand[i] >> self.solution[i] & 1:
                self.case.fail(f"批次套用後格 {i} 失去正解 {self.solution[i]}")


def _bank_cases(transforms=2, seed=7):
    rng = random.Random(seed)
    out = []
    for diff in E.DIFF_KEYS:
        for k, s in enumerate(BANK[diff]):
            p = E.from_str(s)
            sol = E.solve(p)
            out.append((diff, k, p, sol))
            for _ in range(transforms):
                tp, ts = E.transform(p, sol, rng)
                out.append((diff, k, tp, ts))
    return out


# ------------------------------------------------------------------ 相容性：每日挑戰與題庫不可變
class TestCompatibility(unittest.TestCase):
    def test_daily_puzzle_unchanged_for_30_days(self):
        for key, (diff, p, s, counts, level, score) in DAILY_EXPECTED.items():
            with self.subTest(day=key):
                r = P.daily_puzzle(key)
                self.assertEqual(r["diff"], diff)
                self.assertEqual(E.to_str(r["puzzle"]), p)
                self.assertEqual(E.to_str(r["solution"]), s)
                self.assertEqual(r["grade"], {"counts": counts, "level": level, "score": score})

    def test_daily_same_key_same_puzzle(self):
        key = P.today_key(dt.date(2027, 3, 14))
        self.assertEqual(P.daily_puzzle(key), P.daily_puzzle(key))
        self.assertEqual(P.DAILY_DIFF[dt.date(2027, 3, 14).weekday()], P.daily_puzzle(key)["diff"])

    def test_bank_content_and_order_unchanged(self):
        digest = hashlib.sha256(json.dumps(BANK, sort_keys=True).encode()).hexdigest()
        self.assertEqual(digest, BANK_SHA256)
        self.assertEqual({d: len(v) for d, v in BANK.items()}, {d: 24 for d in E.DIFF_KEYS})

    def test_grade_bitwise_identical_to_before(self):
        """grade() 加速後，每一步的選擇與結果都必須和修改前一模一樣。"""
        h = hashlib.sha256()
        rng = random.Random(2024)
        for diff in E.DIFF_KEYS:
            for s in BANK[diff]:
                p = E.from_str(s)
                sol = E.solve(p)
                for q in [p] + [E.transform(p, sol, rng)[0] for _ in range(2)]:
                    for ml in (2, 4):
                        g = E.grade(q, ml)
                        h.update(json.dumps([g["solved"], g["level"], sorted(g["counts"].items()),
                                             g["score"], g["values"]]).encode())
        self.assertEqual(h.hexdigest(), GRADE_SHA256)

    def test_dig_same_as_before(self):
        """挖洞加速後，同一個亂數種子挖出的盤面和修改前完全相同。"""
        for (diff, s), expected in DIG_EXPECTED.items():
            with self.subTest(diff=diff, seed=s):
                p, _sol = E._dig_once(diff, random.Random(f"dig-{diff}-{s}"))
                self.assertEqual(E.to_str(p), expected)

    def test_transform_and_from_seed_rng_usage(self):
        """transform()／from_seed() 對 rng 的消耗必須固定（每日挑戰依賴這點）。"""
        seed = BANK["hard"][0]
        a, b = random.Random("x"), random.Random("x")
        r = P.from_seed(seed, a)
        p = E.from_str(seed)
        tp, ts = E.transform(p, E.solve(p), b)
        self.assertEqual((r["puzzle"], r["solution"]), (tp, ts))
        self.assertEqual(a.random(), b.random())

    def test_public_api_present(self):
        for name in ("ROW", "COL", "BOX", "PEERS", "TECHS", "TECH", "DIFFS", "DIFF_KEYS", "grade", "classify",
                     "generate", "generate_payload", "slim", "transform", "solve", "count_solutions",
                     "random_solution", "clue_count", "to_str", "from_str", "grade_stable"):
            self.assertTrue(hasattr(E, name), name)
        for d in E.DIFF_KEYS:
            self.assertIn("label", E.DIFFS[d])
            self.assertIn("rule", E.DIFFS[d])
        for name in ("today_key", "DAILY_DIFF", "daily_puzzle", "from_seed", "Supply"):
            self.assertTrue(hasattr(P, name), name)


# ------------------------------------------------------------------ 解題驗證正確性
class TestSolverSoundness(unittest.TestCase):
    def _run_checked(self, puzzle, solution, batch):
        g = _CheckedGrader(puzzle, solution, self)
        r = E._run(g, 4, batch)
        return g, r

    def test_bank_every_step_respects_solution(self):
        used = set()
        for diff, k, p, sol in _bank_cases(transforms=2):
            for batch in (False, True):
                g, r = self._run_checked(p, sol, batch)
                self.assertTrue(r["solved"], (diff, k, batch))
                self.assertEqual(r["values"], sol)
                used |= set(r["counts"])
        # 測試資料確實涵蓋了各等級的技巧
        for tid in ("hiddenSingle", "nakedSingle", "pointing", "claiming", "nakedPair", "hiddenPair",
                    "xWing", "xyWing", "swordfish"):
            self.assertIn(tid, used)

    def test_random_partial_grids_every_step_respects_solution(self):
        """多解、無法解完的盤面也一樣：每個推論都必須對所有解成立，所以不能刪掉任何一個解的數字。"""
        rng = random.Random(123)
        for _ in range(300):
            p, sol = _random_partial(rng)
            for batch in (False, True):
                self._run_checked(p, sol, batch)

    def test_grade_solved_implies_unique(self):
        """挖洞加速的前提：grade 解得開 ⇒ 唯一解。"""
        rng = random.Random(5)
        solved = 0
        for _ in range(300):
            p, sol = _random_partial(rng, 40, 58)
            g = E.grade(p)
            if g["solved"]:
                solved += 1
                self.assertEqual(E.count_solutions(p, 2), 1)
                self.assertEqual(g["values"], sol)
        self.assertGreater(solved, 20)

    def test_singles_fill_matches_grade_level1(self):
        rng = random.Random(9)
        for _ in range(300):
            p, sol = _random_partial(rng, 35, 60)
            filled = E._singles_fill(p)
            self.assertIsNotNone(filled)
            self.assertEqual(E._singles_solve(p), E.grade(p, 1)["solved"])
            for a, b in zip(filled, sol):  # 填進去的一定是正解
                self.assertIn(a, (0, b))
            if all(filled):
                self.assertEqual(E.count_solutions(p, 2), 1)
            else:  # 單一數字填過的盤面和原題有相同的解數
                self.assertEqual(E.count_solutions(filled, 3), E.count_solutions(p, 3))

    def test_count_solutions(self):
        sol = E.from_str(DAILY_EXPECTED["2026-11-01"][2])
        self.assertEqual(E.count_solutions(sol), 1)
        self.assertEqual(E.count_solutions([0] * 81, 2), 2)
        self.assertEqual(E.count_solutions([0] * 81, 5), 5)
        bad = sol[:]
        bad[1] = bad[0]  # 同列重複
        self.assertEqual(E.count_solutions(bad), 0)
        # 找一個「可互換的矩形」：挖掉四格後恰有兩解
        found = False
        for r1 in range(9):
            for r2 in range(r1 + 1, 9):
                if r1 // 3 == r2 // 3:
                    continue
                for c1 in range(9):
                    for c2 in range(c1 + 1, 9):
                        if c1 // 3 != c2 // 3:
                            continue
                        a, b = sol[r1 * 9 + c1], sol[r1 * 9 + c2]
                        if sol[r2 * 9 + c1] == b and sol[r2 * 9 + c2] == a:
                            q = sol[:]
                            for i in (r1 * 9 + c1, r1 * 9 + c2, r2 * 9 + c1, r2 * 9 + c2):
                                q[i] = 0
                            self.assertEqual(E.count_solutions(q, 5), 2)
                            found = True
        self.assertTrue(found)
        # 隨機題：count_solutions 的唯一解判定與 solve 一致
        rng = random.Random(77)
        for _ in range(60):
            p, s = _random_partial(rng, 45, 64)
            n = E.count_solutions(p, 2)
            self.assertIn(n, (1, 2))
            if n == 1:
                self.assertEqual(E.solve(p), s)

    def test_bank_unique_and_classified_as_key(self):
        for diff in E.DIFF_KEYS:
            for k, s in enumerate(BANK[diff]):
                with self.subTest(diff=diff, k=k):
                    p = E.from_str(s)
                    self.assertEqual(E.count_solutions(p, 2), 1)
                    self.assertEqual(E.classify(p), diff)


# ------------------------------------------------------------------ 分級穩定性
class TestStableGrading(unittest.TestCase):
    def test_grade_stable_invariant_under_transform(self):
        rng = random.Random(31)
        for diff in E.DIFF_KEYS:
            for k, s in enumerate(BANK[diff]):
                p = E.from_str(s)
                sol = E.solve(p)
                g0 = E.grade_stable(p)
                self.assertTrue(g0["solved"])
                for _ in range(3):
                    tp, ts = E.transform(p, sol, rng)
                    g = E.grade_stable(tp)
                    with self.subTest(diff=diff, k=k):
                        self.assertEqual((g["counts"], g["level"], g["score"]),
                                         (g0["counts"], g0["level"], g0["score"]))
                        self.assertEqual(g["values"], ts)

    def test_grade_stable_same_level_and_solvability_as_grade(self):
        """兩種計數方式對「解不解得開」與最後填出的答案應一致（只有次數不同）。"""
        rng = random.Random(8)
        for _ in range(150):
            p, _sol = _random_partial(rng, 45, 58)
            a, b = E.grade(p), E.grade_stable(p)
            self.assertEqual(a["solved"], b["solved"])
            if a["solved"]:
                self.assertEqual(a["values"], b["values"])
        for diff in E.DIFF_KEYS:
            for s in BANK[diff]:
                p = E.from_str(s)
                self.assertTrue(E.grade_stable(p)["solved"])


# ------------------------------------------------------------------ 出題
class TestGenerate(unittest.TestCase):
    def _check(self, diff, r):
        self.assertIsNotNone(r)
        p, s = r["puzzle"], r["solution"]
        self.assertTrue(_valid_solution(s))
        self.assertTrue(all(a in (0, b) for a, b in zip(p, s)))
        self.assertEqual(E.count_solutions(p, 2), 1)
        g = E.grade(p)
        self.assertEqual(E.classify(p, g), diff)
        self.assertEqual(E.classify(p, E.grade_stable(p)), diff)
        self.assertEqual(r["grade"], E.slim(g))

    def test_generate_each_difficulty(self):
        seeds = {"easy": 1, "medium": 2, "hard": 3000, "expert": 4004}
        for diff, seed in seeds.items():
            with self.subTest(diff=diff):
                t = time.perf_counter()
                r = E.generate(diff, random.Random(seed), max_tries=600)
                self._check(diff, r)
                self.assertLess(time.perf_counter() - t, 60)

    def test_generate_rule_clues(self):
        for s in range(3):
            r = E.generate("easy", random.Random(s))
            self.assertGreaterEqual(E.clue_count(r["puzzle"]), 36)
            r = E.generate("medium", random.Random(s))
            self.assertLessEqual(E.clue_count(r["puzzle"]), 35)

    def test_generate_payload_json(self):
        item = E.generate_payload("easy")
        json.dumps(item)
        self.assertTrue(P._valid_item(item, "easy"))

    def test_generate_returns_none_when_out_of_tries(self):
        self.assertIsNone(E.generate("expert", random.Random(0), max_tries=0))


# ------------------------------------------------------------------ 背景出題
class TestSupply(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(self.tmp.name)
        self.supplies = []

    def tearDown(self):
        for s in self.supplies:
            s.stop()
        self.tmp.cleanup()

    def make(self):
        s = P.Supply(self.store)
        self.supplies.append(s)
        return s

    def _wait(self, cond, sup, timeout=90):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            sup.poll()
            if cond():
                return True
            time.sleep(0.05)
        return False

    def _assert_take_ok(self, sup, diff):
        r = sup.take(diff)
        self.assertEqual(r["diff"], diff)
        self.assertTrue(_valid_solution(r["solution"]))
        self.assertTrue(all(a in (0, b) for a, b in zip(r["puzzle"], r["solution"])))
        return r

    def test_take_without_process_uses_bank(self):
        sup = self.make()
        for d in E.DIFF_KEYS:
            self.assertEqual(self._assert_take_ok(sup, d)["source"], "bank")
        sup.poll()
        sup.refill()
        sup.stop()
        sup.stop()  # 可重複呼叫

    def test_corrupted_pool_is_ignored(self):
        good = E.generate_payload("easy")
        self.store.save("pool", {
            "easy": [{"diff": "easy", "p": "x" * 81, "s": "1" * 81, "g": {}}, None, good,
                     {"diff": "easy", "p": good["p"], "s": good["s"][::-1], "g": {}}],
            "medium": "壞掉", "hard": [123], "nope": [good],
        })
        sup = self.make()
        self.assertEqual(sup.pool_sizes(), {"easy": 1, "medium": 0, "hard": 0, "expert": 0})
        r = self._assert_take_ok(sup, "easy")
        self.assertEqual(r["source"], "fresh")
        self.assertEqual(E.to_str(r["puzzle"]), good["p"])
        self.store.save("pool", ["不是字典"])
        self.assertEqual(self.make().pool_sizes(), {d: 0 for d in E.DIFF_KEYS})

    def test_start_failure_does_not_raise(self):
        with mock.patch.object(P.mp, "Process", side_effect=OSError("無法建立行程")):
            sup = self.make()
            sup.start()
        self.assertIsNone(sup.proc)
        self._assert_take_ok(sup, "hard")
        sup.poll()
        sup.stop()

    def test_background_fill_and_stop(self):
        sup = self.make()
        sup.start()
        self.assertTrue(sup.alive)
        ok = self._wait(lambda: sup.pool_sizes()["easy"] >= 1, sup)
        self.assertTrue(ok, "背景行程沒有在時限內產生題目")
        self.assertEqual(len(self.store.load("pool")["easy"]), sup.pool_sizes()["easy"])
        r = self._assert_take_ok(sup, "easy")
        self.assertEqual(r["source"], "fresh")
        proc = sup.proc
        t = time.perf_counter()
        sup.stop()
        self.assertLess(time.perf_counter() - t, 5)
        self.assertFalse(proc.is_alive())
        self.assertIsNone(sup.proc)
        sup.poll()  # 停止後呼叫不會出錯
        self._assert_take_ok(sup, "medium")

    def test_crashed_worker_restarts_then_gives_up(self):
        sup = self.make()
        sup.start()
        for n in range(P.MAX_RESTARTS + 1):
            proc = sup.proc
            self.assertIsNotNone(proc)
            proc.kill()
            proc.join(5)
            self.assertFalse(proc.is_alive())
            # 發現行程死掉：poll 不丟例外、不阻塞，並換掉（或放棄）這個行程
            self.assertTrue(self._wait(lambda: sup.proc is not proc, sup, 30))
        self.assertEqual(sup.restarts, P.MAX_RESTARTS)
        self.assertIsNone(sup.proc)  # 超過重啟次數就放棄，只用題庫
        self.assertFalse(sup.busy)
        self._assert_take_ok(sup, "expert")
        sup.poll()
        sup.refill()

    def test_bad_results_are_dropped(self):
        sup = self.make()
        sup.proc = mock.Mock()
        sup.proc.is_alive.return_value = True
        sup.requests = mock.Mock()
        sup.results = mock.Mock()
        sup.results.get_nowait.side_effect = [None, {"diff": "hard", "p": "1"}, {"diff": "??"}]
        sup.busy, sup.pending = True, "easy"
        for _ in range(3):
            sup.poll()
        self.assertEqual(sup.pool_sizes(), {d: 0 for d in E.DIFF_KEYS})
        self.assertEqual(sup.fails["easy"], P.MAX_FAILS)
        # 連續失敗的難度不再請背景行程出題，改請下一個需要的難度
        self.assertEqual(sup.requests.put.call_args[0][0], "medium")
        sup.proc = None


if __name__ == "__main__":
    mp.freeze_support()
    unittest.main()

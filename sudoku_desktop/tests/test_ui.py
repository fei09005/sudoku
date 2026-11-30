"""介面邏輯測試：點擊座標換算、鍵盤操作、局部重畫、按鈕綁定不累積、版面不超出畫布、主題對比。

不截圖、不開可見視窗：App 建好後立刻 withdraw，只用 update_idletasks 推進。
執行：python -m unittest discover -s sudoku_desktop/tests -v
"""
import os
import sys
import tempfile
import unittest
from types import SimpleNamespace as NS

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from engine import DIFF_KEYS  # noqa: E402
from screens import key_digit, next_empty  # noqa: E402
from themes import THEMES  # noqa: E402
from ui import tile_coverage  # noqa: E402


def lum(c):
    r = []
    for i in (1, 3, 5):
        v = int(c[i:i + 2], 16) / 255
        r.append(v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * r[0] + 0.7152 * r[1] + 0.0722 * r[2]


def contrast(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def ev(keysym, char="", state=0, keycode=0):
    return NS(keysym=keysym, char=char, state=state, keycode=keycode)


class PureLogic(unittest.TestCase):
    def test_key_digit(self):
        self.assertEqual(key_digit(ev("5", "5")), (5, False))
        self.assertEqual(key_digit(ev("KP_7")), (7, False))
        self.assertEqual(key_digit(ev("exclam", "!", 1)), (1, True))
        self.assertEqual(key_digit(ev("parenleft", "(", 1)), (9, True))
        self.assertEqual(key_digit(ev("x", "", 1, keycode=52)), (4, True))  # Windows：Shift+4 的 keycode
        self.assertEqual(key_digit(ev("KP_0")), (None, False))
        self.assertEqual(key_digit(ev("n", "n")), (None, False))
        self.assertEqual(key_digit(ev("Shift_L", "")), (None, False))  # 空字元不能被當成數字

    def test_next_empty(self):
        vals = [1] * 81
        vals[10] = vals[70] = 0
        self.assertEqual(next_empty(vals, 0), 10)
        self.assertEqual(next_empty(vals, 10), 70)
        self.assertEqual(next_empty(vals, 70), 10)  # 繞一圈
        self.assertEqual(next_empty(vals, 10, -1), 70)
        self.assertIsNone(next_empty([1] * 81, 0))

    def test_tiles_are_seamless_patterns(self):
        for pat, n in (("grid", 35), ("dots", 28), ("diag", 25)):
            cov = tile_coverage(pat, n, 1.25)
            self.assertEqual((len(cov), len(cov[0])), (n, n))
            flat = [v for row in cov for v in row]
            self.assertTrue(0 < sum(flat) < n * n * 0.3, pat)  # 有花紋、但不會蓋滿
            self.assertTrue(all(0 <= v <= 1 for v in flat))
        dots = tile_coverage("dots", 28, 1.25)
        self.assertGreater(dots[14][14], 0.5)
        self.assertEqual(dots[0][0], 0)

    def test_theme_contrast(self):
        keys = set(THEMES[0])
        for t in THEMES:
            self.assertEqual(set(t), keys, t["id"])  # 每個主題的鍵都一樣
            name = t["name"]
            # 選取格上的數字（題目數字與自己填的）都要清楚
            self.assertGreaterEqual(contrast(t["ink"], t["mark"]), 4.5, name)
            self.assertGreaterEqual(contrast(t["sel_ink"], t["mark"]), 4.5, name)
            # 錯誤、提示、相同數字格上的大數字（大字標準 3.0）
            self.assertGreaterEqual(contrast(t["error"], t["error_soft"]), 3.0, name)
            self.assertGreaterEqual(contrast(t["hint"], t["hint_soft"]), 3.0, name)
            self.assertGreaterEqual(contrast(t["accent"], t["same"]), 3.0, name)
            self.assertGreaterEqual(contrast(t["muted"], t["peer"]), 4.0, name)
            # 高亮層次：同行列宮看得出來，相同數字又比同行列宮更明顯
            self.assertGreaterEqual(contrast(t["peer"], t["surface"]), 1.2 if t["dark"] else 1.06, name)
            self.assertGreaterEqual(contrast(t["same"], t["peer"]), 1.15, name)


class WithApp(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from app import App
        cls.tmp = tempfile.mkdtemp()
        cls.app = App(data_dir=cls.tmp, background_generation=False)
        cls.app.root.withdraw()  # 測試不顯示視窗
        cls.app.root.update_idletasks()

    @classmethod
    def tearDownClass(cls):
        cls.app.close()

    def setUp(self):
        self.app.set_theme("sky")
        self.app.size = (1180, 820)

    def start(self, diff="medium"):
        a = self.app
        a.start_normal(diff)
        a.root.update_idletasks()
        return a.game, a.screens["game"]

    def count_redraws(self):
        a = self.app
        calls = []
        orig = a.redraw

        def spy(*args, **kw):
            calls.append(1)
            return orig(*args, **kw)

        a.redraw = spy
        self.addCleanup(lambda: a.__dict__.pop("redraw", None))
        return calls

    # ---- 滑鼠
    def test_cell_at_round_trip(self):
        g, gs = self.start()
        for i in range(81):
            x, y, C = gs.cell_rect(i)
            self.assertEqual(gs.cell_at(x + C / 2, y + C / 2), i)
        gx, gy, B, C, gp = gs.geo
        self.assertEqual(gs.cell_at(gx + B + gp / 2, gy + 5), -1)  # 宮與宮的間隙
        self.assertEqual(gs.cell_at(gx - 5, gy + 5), -1)

    def test_click_selected_cell_does_nothing(self):
        g, gs = self.start()
        calls = self.count_redraws()
        x, y, C = gs.cell_rect(g.selected)
        before = len(self.app.cv.find_withtag("ui"))
        gs.on_click(x + C / 2, y + C / 2)
        self.assertEqual(calls, [])
        self.assertEqual(len(self.app.cv.find_withtag("ui")), before)

    def test_click_other_cell_is_partial_update(self):
        g, gs = self.start()
        calls = self.count_redraws()
        target = 80 if g.selected != 80 else 0
        x, y, C = gs.cell_rect(target)
        gs.on_click(x + C / 2, y + C / 2)
        self.assertEqual(g.selected, target)
        self.assertEqual(calls, [])  # 只換選取格：不整個重畫
        self.assert_cells_match_state(gs, g)

    def test_alt_click_toggles_notes_mode(self):
        g, gs = self.start()
        i = next(j for j in range(81) if not g.puzzle[j] and j != g.selected)
        x, y, C = gs.cell_rect(i)
        gs.on_alt_click(x + C / 2, y + C / 2)
        self.assertEqual(g.selected, i)
        self.assertTrue(g.notes_mode)
        gs.on_alt_click(x + C / 2, y + C / 2)
        self.assertFalse(g.notes_mode)

    def test_pad_alt_writes_note_without_switching_mode(self):
        g, gs = self.start()
        i = g.selected
        self.assertFalse(g.values[i])
        gs.alt_input(4)
        self.assertTrue(g.notes[i] >> 4 & 1)
        self.assertEqual(g.values[i], 0)
        self.assertFalse(g.notes_mode)
        # 筆記模式下的替代動作＝直接填數字
        self.app.toggle_notes()
        gs.alt_input(g.solution[i])
        self.assertEqual(g.values[i], g.solution[i])
        self.assertTrue(g.notes_mode)
        self.app.toggle_notes()

    # ---- 鍵盤
    def test_keyboard(self):
        a = self.app
        g, gs = self.start()
        start = g.selected
        a.screen.on_key(ev("Right"))
        self.assertEqual(g.selected, start // 9 * 9 + (start % 9 + 1) % 9)
        r = a.screen.on_key(ev("Tab"))
        self.assertEqual(r, "break")  # 不讓 Tab 跑去切換焦點
        self.assertEqual(g.values[g.selected], 0)
        self.assertEqual(g.selected, next_empty(g.values, start // 9 * 9 + (start % 9 + 1) % 9))
        a.screen.on_key(ev("End"))
        self.assertEqual(g.selected % 9, 8)
        a.screen.on_key(ev("Home"))
        self.assertEqual(g.selected % 9, 0)
        i = next_empty(g.values, 0)
        g.select(i)
        a.screen.on_key(ev("exclam", "!", 1))  # Shift+1：寫筆記
        self.assertTrue(g.notes[i] >> 1 & 1)
        self.assertFalse(g.notes_mode)
        a.screen.on_key(ev("0", "0"))  # 0：清除
        self.assertEqual(g.notes[i], 0)
        a.screen.on_key(ev("n", "n"))
        self.assertTrue(g.notes_mode)
        a.screen.on_key(ev("N", "N"))
        self.assertFalse(g.notes_mode)

    def test_partial_update_matches_full_redraw(self):
        """連按方向鍵（局部更新）之後，畫面上每格的顏色要和整個重畫的結果一樣。"""
        a = self.app
        g, gs = self.start()
        for i in [j for j in range(81) if not g.puzzle[j]][:8]:
            g.notes[i] = 0b1111111110
        a.redraw()
        for ks in ["Right"] * 5 + ["Down"] * 4 + ["Tab"] * 3 + ["Left"]:
            a.screen.on_key(ev(ks))
            self.assert_cells_match_state(gs, g)

    def assert_cells_match_state(self, gs, g):
        cv = self.app.cv
        sel = g.selected
        sel_val = g.values[sel] if sel >= 0 else 0
        hinted = set(g.hinted)
        for i in range(81):
            fill, is_sel, col = gs.cell_style(i, sel, sel_val, hinted)
            item, f2, s2 = gs.cell_items["rects"][i]
            self.assertEqual((fill, is_sel), (f2, s2), i)
            if fill:
                self.assertEqual(cv.itemcget(item, "fill"), fill)
            else:
                self.assertIsNone(item)
            if i in gs.cell_items["texts"]:
                self.assertEqual(cv.itemcget(gs.cell_items["texts"][i][0], "fill"), col)

    def test_button_bindings_do_not_accumulate(self):
        """以前每次重畫都 tag_bind，Tcl 指令會一直增加；現在重畫 50 次也不變。"""
        a = self.app
        self.start()
        a.redraw()
        before = len(a.cv._tclCommands or [])
        for _ in range(50):
            a.redraw()
        self.assertEqual(len(a.cv._tclCommands or []), before)
        self.assertLess(len(a.p._btns), 60)  # 只留目前畫面上的按鈕

    def test_home_keys(self):
        a = self.app
        a.games["normal"] = None
        a.show("home")
        a.screen.on_key(ev("t", "t"))
        self.assertEqual(a.screen.overlay, "theme")
        a.screen.on_key(ev("2", "2"))
        self.assertEqual(a.p.t["id"], THEMES[1]["id"])
        a.screen.on_key(ev("Right"))
        self.assertEqual(a.p.t["id"], THEMES[2]["id"])
        a.screen.on_key(ev("Return"))
        self.assertIsNone(a.screen.overlay)
        a.screen.on_key(ev("3", "3"))
        self.assertEqual(a.screen_name, "game")
        self.assertEqual(a.game.diff, DIFF_KEYS[2])
        a.go_home()
        a.screen.on_key(ev("Return"))
        self.assertEqual((a.screen_name, a.active), ("game", "daily"))
        a.go_home()
        a.screen.on_key(ev("r", "r"))
        self.assertEqual(a.screen_name, "records")
        tab = a.screen.tab
        self.assertEqual(a.screen.on_key(ev("Tab")), "break")
        self.assertNotEqual(a.screen.tab, tab)
        a.screen.on_key(ev("Escape"))
        self.assertEqual(a.screen_name, "home")

    # ---- 版面
    def assert_fits(self, label):
        a = self.app
        a.root.update_idletasks()
        W, H = a.size
        k = a.k
        bx = a.cv.bbox("ui")
        self.assertIsNotNone(bx, label)
        self.assertGreaterEqual(bx[0], -2, label)
        self.assertGreaterEqual(bx[1], -2, label)
        self.assertLessEqual(bx[2], W * k + 2, f"{label} 右邊超出：{bx} > {W * k}")
        self.assertLessEqual(bx[3], H * k + 2, f"{label} 下面超出：{bx} > {H * k}")

    def test_layout_fits_min_and_large(self):
        a = self.app
        for size in ((1000, 700), (1600, 1000), (1000, 1000), (1600, 700)):
            a.size = size
            for th in ("sky", "night"):
                a.set_theme(th)
                a.show("home")
                self.assert_fits(f"home {size}")
                a.screens["home"].set_overlay("theme")
                self.assert_fits(f"theme {size}")
                a.screens["home"].set_overlay(None)
                g, gs = self.start("hard")
                self.assert_fits(f"game {size}")
                a.toggle_pause()
                self.assert_fits(f"pause {size}")
                a.toggle_pause()
                a.screen.on_key(ev("Right"))
                a.input(g.solution[g.selected] if not g.puzzle[g.selected] else 1)
                a.go_home()
                a.request_new("easy")
                self.assert_fits(f"confirm {size}")
                a.screens["home"].set_overlay(None)
                a.show("records", tab="history")
                self.assert_fits(f"history {size}")
                a.screens["records"].set_tab("career")
                self.assert_fits(f"career {size}")

    def test_win_screen_fits_min_window(self):
        a = self.app
        a.size = (1000, 700)
        g, gs = self.start("expert")
        for i in range(81):
            if g.values[i] != g.solution[i]:
                g.select(i)
                a.input(g.solution[i])
        self.assertTrue(g.done)
        self.assert_fits("win")
        a.screen.on_key(ev("Escape"))  # 檢視盤面
        self.assertTrue(gs.win_info["hidden"])
        self.assert_fits("board after win")


if __name__ == "__main__":
    unittest.main()

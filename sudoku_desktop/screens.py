"""三個畫面：首頁、遊戲、紀錄（遊玩紀錄＋生涯總覽）。"""
from __future__ import annotations

import datetime as dt
import random

from bank import BANK
from engine import DIFF_KEYS, DIFFS, TECH, TECHS, clue_count, from_str
from game import HINT_LIMIT
from puzzles import DAILY_DIFF, today_key
from themes import THEMES
from ui import fmt_long, fmt_time, mix

WEEK = "一二三四五六日"
LEVEL = {"easy": 1, "medium": 2, "hard": 3, "expert": 4}
HOLES = {}  # 各難度題庫的挖空格數範圍
for _d in DIFF_KEYS:
    _n = [81 - clue_count(from_str(s)) for s in BANK[_d]]
    HOLES[_d] = (min(_n), max(_n))


def analysis(g) -> dict:
    """題目分析：挖空格數，以及各等級技巧的使用次數（分級依據）。"""
    counts = (g.grade or {}).get("counts", {})
    by_level = {1: 0, 2: 0, 3: 0, 4: 0}
    for tid, n in counts.items():
        by_level[TECH[tid]["level"]] += n
    return {"holes": 81 - clue_count(g.puzzle), "basic": by_level[1], "mid": by_level[2],
            "adv": by_level[3] + by_level[4], "counts": counts}


class Screen:
    def __init__(self, app):
        self.app = app

    @property
    def p(self):
        return self.app.p

    @property
    def t(self):
        return self.app.p.t

    def enter(self, **kw):
        pass

    def render(self):
        pass

    def on_key(self, e):
        pass

    def on_click(self, x, y):
        pass

    def on_wheel(self, delta):
        pass

    def level_bars(self, x, y, diff, tags="ui"):
        for n in range(4):
            self.p.rrect(x + n * 26, y, x + n * 26 + 22, y + 6, 3,
                         self.t["accent"] if n < LEVEL[diff] else self.t["line"], tags=tags)

    def scrim(self):
        W, H = self.app.size
        self.p.rect(0, 0, W, H, self.t["scrim"])

    def back_button(self, x0, cmd):
        self.p.button(x0, 28, 96, 42, "← 首頁", cmd, size=14.5)

    def keycap(self, x, y, label, tags="ui", anchor="w"):
        """鍵盤快捷鍵的小鍵帽（例如 1、Enter、Tab），回傳寬度。y 是垂直中心。"""
        p, t = self.p, self.t
        w = max(20, p.measure(label, 11, "bold", "num") + 12)
        if anchor == "e":
            x -= w
        p.rrect(x, y - 10, x + w, y + 10, 6, t["peer"], t["edge"], 1, tags=tags)
        p.text(x + w / 2, y, label, 11, t["muted"], "bold", family="num", anchor="center", tags=tags)
        return w


# ====================================================================== 首頁
class HomeScreen(Screen):
    def enter(self, **kw):
        self.overlay = kw.get("overlay")  # None / "theme" / ("confirm", diff)

    def render(self):
        a, p, t = self.app, self.p, self.t
        p.begin()
        W, H = a.size
        CW = min(W - 80, 1120)
        x0 = (W - CW) / 2
        y = 30

        # ---- 標題列：🎨 背景主題放在右上角，用主色實心按鈕讓它最顯眼
        p.text(x0, y, "數獨", 40, weight="bold")
        tw = p.measure("數獨", 40, "bold")
        p.text(x0 + tw + 16, y + 26, "九宮格・每行、每列、每宮填入 1–9", 14, t["muted"])

        def theme_btn(tag, x, yy, w, h, color):
            p.text(x + 30, yy + h / 2, "🎨", 18, color, family="sym", anchor="center", tags=("ui", tag))
            p.text(x + 50, yy + h / 2, "背景主題", 15, color, "bold", anchor="w", tags=("ui", tag))

        p.button(x0 + CW - 168, y + 2, 168, 48, cmd=lambda: self.set_overlay("theme"), kind="primary",
                 content=theme_btn)
        p.button(x0 + CW - 168 - 12 - 104, y + 2, 104, 48, "紀錄", cmd=lambda: a.show("records"), size=15)

        # ---- 每日挑戰
        y1, ch = 106, 206
        dw = CW * 0.58
        p.card(x0, y1, x0 + dw, y1 + ch, 22)
        today = dt.date.today()
        key = today_key()
        diff = DAILY_DIFF[today.weekday()]
        gx, gy, s = x0 + dw - 152, y1 + 28, 34
        for k in range(9):  # 右側裝飾：一個 3×3 宮
            cx, cy = gx + k % 3 * (s + 6), gy + k // 3 * (s + 6)
            p.rrect(cx, cy, cx + s, cy + s, 10, t["accent_soft"] if k == 4 else t["peer"])
        p.text(gx + (s + 6) + s / 2, gy + (s + 6) + s / 2, "★", 16, t["accent"], family="sym", anchor="center")

        day = str(today.day)
        p.text(x0 + 28, y1 + 14, day, 76, t["accent"], family="num")
        lx = x0 + 28 + p.measure(day, 76, family="num") + 22
        p.text(lx, y1 + 30, f"{today.month} 月・星期{WEEK[today.weekday()]}", 14, t["muted"])
        p.text(lx, y1 + 52, "每日挑戰", 26, weight="bold")
        cw_ = p.chip(lx + p.measure("每日挑戰", 26, "bold") + 12, y1 + 60, DIFFS[diff]["label"])
        if not (a.games.get("daily") and a.games["daily"].date == key and a.games["daily"].done):
            self.keycap(lx + p.measure("每日挑戰", 26, "bold") + 12 + cw_ + 8, y1 + 72, "Enter")

        g = a.games.get("daily")
        g = g if g and g.date == key else None
        by = y1 + ch - 66
        if g and g.done:
            p.button(x0 + 28, by, 150, 46, "今日已完成", enabled=False)
            status = f"用時 {fmt_time(g.elapsed)}・錯誤 {g.mistakes}"
        elif g:
            p.button(x0 + 28, by, 150, 46, "繼續挑戰", a.start_daily, "primary", weight="bold", under=t["surface"])
            status = f"已填 {g.filled()}/81・{fmt_time(g.elapsed)}"
        else:
            p.button(x0 + 28, by, 150, 46, "開始挑戰", a.start_daily, "primary", weight="bold", under=t["surface"])
            status = "以日期為種子，今天每個人都是同一題"
        p.text(x0 + 196, by + 23, status, 13.5, t["muted"], anchor="w")
        cur, _ = a.records.streaks()
        p.text(x0 + dw - 28, by + 23, f"連續 {cur} 天", 15, t["accent"], "bold", anchor="e")

        # ---- 繼續上一局
        cx0 = x0 + dw + 20
        p.card(cx0, y1, x0 + CW, y1 + ch, 22)
        p.text(cx0 + 24, y1 + 22, "繼續上一局", 17, weight="bold")
        n = a.games.get("normal")
        if n and not n.done:
            self.keycap(x0 + CW - 24, y1 + 33, "C", anchor="e")
            w = p.chip(cx0 + 24, y1 + 62, DIFFS[n.diff]["label"])
            p.text(cx0 + 24 + w + 12, y1 + 74, f"已填 {n.filled()}/81・{fmt_time(n.elapsed)}・錯誤 {n.mistakes}",
                   13.5, t["muted"], anchor="w")
            bw = x0 + CW - cx0 - 48
            p.rrect(cx0 + 24, y1 + 108, cx0 + 24 + bw, y1 + 116, 4, t["peer"])
            p.rrect(cx0 + 24, y1 + 108, cx0 + 24 + max(8, bw * n.filled() / 81), y1 + 116, 4, t["accent"])
            p.button(cx0 + 24, by, 120, 46, "繼續", a.resume_normal, "primary", weight="bold", under=t["surface"])
        else:
            p.text(cx0 + 24, y1 + 62, "目前沒有進行中的對局。從下方選一個難度開始，每一步和計時都會自動存檔。",
                   14, t["muted"], width=x0 + CW - cx0 - 48)

        # ---- 難度選擇
        y2 = y1 + ch + 30
        p.text(x0, y2, "選擇難度", 15, t["muted"], "bold")
        p.text(x0 + CW, y2 + 2, "分級依據：需要的最高技巧、X-Wing／Swordfish 等高級技巧的使用次數、挖空格數",
               12.5, t["muted"], anchor="ne")
        cw4 = (CW - 48) / 4
        for k, d in enumerate(DIFF_KEYS):
            self.diff_card(x0 + k * (cw4 + 16), y2 + 30, cw4, 172, d, str(k + 1))

        # ---- 紀錄入口與背景主題
        y3 = y2 + 30 + 172 + 22
        c = a.records.career()
        third = (CW - 32) / 3
        self.entry_card(x0, y3, third, "遊玩紀錄", f"共 {c['total']} 筆，可依難度、結果、類型篩選",
                        lambda: a.show("records", tab="history"), "R")
        self.entry_card(x0 + third + 16, y3, third, "生涯總覽",
                        f"完成 {c['wins']} 局・零錯誤 {c['zero']} 次・最長連續 {c['longest']} 天",
                        lambda: a.show("records", tab="career"))
        self.theme_card(x0 + 2 * (third + 16), y3, third)

        if self.overlay == "theme":
            self.render_theme_picker()
        elif isinstance(self.overlay, tuple):
            self.render_confirm(self.overlay[1])

    def diff_card(self, x, y, w, h, d, hotkey=""):
        p, t = self.p, self.t
        best = self.app.records.best_time(d)

        def content(tag, x, y, w, h, color):
            tg = ("ui", tag)
            p.text(x + 20, y + 16, DIFFS[d]["label"], 24, weight="bold", tags=tg)
            if hotkey:
                self.keycap(x + w - 18, y + 32, hotkey, tags=tg, anchor="e")
            self.level_bars(x + 20, y + 58, d, tags=tg)
            p.text(x + 20, y + 76, DIFFS[d]["rule"], 13, t["muted"], width=w - 40, tags=tg)
            lo, hi = HOLES[d]
            p.text(x + 20, y + h - 30, f"挖空 {lo}–{hi} 格　最佳 {fmt_time(best) if best is not None else '—'}",
                   12.5, t["muted"], tags=tg)

        p.button(x, y, w, h, cmd=lambda: self.app.request_new(d), kind="card", r=20, content=content)

    def entry_card(self, x, y, w, title, desc, cmd, hotkey=""):
        p, t = self.p, self.t

        def content(tag, x, y, w, h, color):
            tg = ("ui", tag)
            p.text(x + 24, y + 18, title, 18, weight="bold", tags=tg)
            if hotkey:
                self.keycap(x + 24 + p.measure(title, 18, "bold") + 10, y + 30, hotkey, tags=tg)
            p.text(x + 24, y + 50, desc, 13, t["muted"], width=w - 70, tags=tg)
            p.text(x + w - 24, y + 30, "→", 20, t["accent"], anchor="e", tags=tg)

        p.button(x, y, w, 90, cmd=cmd, kind="card", r=20, content=content)

    def theme_card(self, x, y, w):
        p, t = self.p, self.t

        def content(tag, x, y, w, h, color):
            tg = ("ui", tag)
            p.text(x + 24, y + 18, "🎨", 17, t["accent"], family="sym", tags=tg)
            p.text(x + 52, y + 18, "背景主題", 18, weight="bold", tags=tg)
            self.keycap(x + 52 + p.measure("背景主題", 18, "bold") + 10, y + 30, "T", tags=tg)
            p.text(x + 24, y + 52, f"目前：{t['name']}", 13, t["muted"], tags=tg)
            dx = x + w - 24 - 6 * 22
            for k, th in enumerate(THEMES):
                cx = dx + k * 22 + 8
                if th["id"] == t["id"]:
                    p.oval(cx - 10, y + 60 - 10, cx + 10, y + 60 + 10, "", t["accent"], 2, tags=tg)
                p.oval(cx - 7, y + 60 - 7, cx + 7, y + 60 + 7, th["bg"] if th["dark"] else th["accent"],
                       th["edge"], 1, tags=tg)
            p.text(x + w - 24, y + 30, "→", 20, t["accent"], anchor="e", tags=tg)

        p.button(x, y, w, 90, cmd=lambda: self.set_overlay("theme"), kind="card", r=20, content=content)

    def set_overlay(self, ov):
        self.overlay = ov
        self.app.redraw()

    # ---- 背景主題選擇
    def render_theme_picker(self):
        a, p, t = self.app, self.p, self.t
        W, H = a.size
        self.scrim()
        cw, chh = 680, 540
        x, y = (W - cw) / 2, (H - chh) / 2
        p.card(x, y, x + cw, y + chh, 26)
        p.text(x + 32, y + 28, "🎨", 20, t["accent"], family="sym")
        p.text(x + 66, y + 26, "背景主題", 24, weight="bold")
        p.text(x + 32, y + 72, "點一下就會套用，下次開啟也會記住。鍵盤：1–6 或方向鍵選擇，Enter／Esc 關閉。",
               14, t["muted"], width=cw - 64)
        sw, sh = (cw - 64 - 32) / 3, 150
        for k, th in enumerate(THEMES):
            sx, sy = x + 32 + k % 3 * (sw + 16), y + 108 + k // 3 * (sh + 18)
            p.button(sx, sy, sw, sh, cmd=lambda tid=th["id"]: a.set_theme(tid), kind="card", r=18,
                     selected=th["id"] == t["id"],
                     content=lambda tag, bx, by, bw, bh, c, th=th: self.swatch(tag, bx, by, bw, bh, th))
        p.button(x + cw - 32 - 110, y + chh - 66, 110, 44, "完成", lambda: self.set_overlay(None), "primary", weight="bold", under=t["surface"])
        p.text(x + 32, y + chh - 44, "深色主題（夜墨、石墨）的九宮格線與高亮會加亮。", 12.5, t["muted"], anchor="w")

    def swatch(self, tag, x, y, w, h, th):
        p = self.p
        tg = ("ui", tag)
        ix, iy, iw, ih = x + 10, y + 10, w - 20, h - 46
        p.rrect(ix, iy, ix + iw, iy + ih, 12, th["bg"], tags=tg)
        for k in range(1, 6):  # 花紋示意
            if th["pattern"] in ("grid", "wood"):
                p.line(ix + 6, iy + k * ih / 6, ix + iw - 6, iy + k * ih / 6, fill=th["pat"], width=1.4, tags=tg)
            else:
                for j in range(1, 9):
                    p.oval(ix + j * iw / 9 - 1.6, iy + k * ih / 6 - 1.6, ix + j * iw / 9 + 1.6,
                           iy + k * ih / 6 + 1.6, th["pat"], tags=tg)
        s = 22
        bx, by = ix + iw / 2 - (s * 3 + 8) / 2 - 4, iy + ih / 2 - (s * 3 + 8) / 2 - 4
        p.rrect(bx, by, bx + s * 3 + 16, by + s * 3 + 16, 9, th["board"], tags=tg)
        cells = [("5", "ink", None), ("3", "accent", None), ("", None, None),
                 ("", None, "peer"), ("7", "accent", "mark"), ("1", "ink", None),
                 ("9", "ink", None), ("4", "error", "error_soft"), ("2", "hint", "hint_soft")]
        for k, (txt, col, fill) in enumerate(cells):
            cx, cy = bx + 4 + k % 3 * (s + 4), by + 4 + k // 3 * (s + 4)
            p.rrect(cx, cy, cx + s, cy + s, 6, th[fill] if fill else th["surface"], tags=tg)
            if txt:
                p.text(cx + s / 2, cy + s / 2, txt, 12, th[col], family="num", anchor="center", tags=tg)
        p.text(x + w / 2, y + h - 18, th["name"], 14, anchor="center", tags=tg)

    def render_confirm(self, diff):
        a, p, t = self.app, self.p, self.t
        W, H = a.size
        self.scrim()
        cw, chh = 460, 214
        x, y = (W - cw) / 2, (H - chh) / 2
        p.card(x, y, x + cw, y + chh, 24)
        p.text(x + 28, y + 26, f"開始新的{DIFFS[diff]['label']}局？", 22, weight="bold")
        n = a.games["normal"]
        p.text(x + 28, y + 70, f"目前的{DIFFS[n.diff]['label']}對局還沒完成（已填 {n.filled()}/81），開新局後會記為放棄。",
               14, t["muted"], width=cw - 56)
        p.button(x + cw - 28 - 120, y + chh - 66, 120, 44, "開新局", lambda: a.start_normal(diff), "primary", weight="bold", under=t["surface"])
        p.button(x + cw - 28 - 120 - 12 - 96, y + chh - 66, 96, 44, "取消", lambda: self.set_overlay(None), under=t["surface"])
        p.text(x + 28, y + chh - 44, "Enter 開新局・Esc 取消", 12, t["muted"], anchor="w")

    def on_key(self, e):
        """首頁鍵盤：1–4 選難度、Enter 每日挑戰、C 繼續上一局、R 紀錄、T 背景主題。"""
        a, ks = self.app, e.keysym
        if e.state & 0x4:  # Ctrl 組合鍵不處理
            return
        enter = ks in ("Return", "KP_Enter")
        if self.overlay == "theme":
            ids = [th["id"] for th in THEMES]
            cur = ids.index(self.t["id"]) if self.t["id"] in ids else 0
            step = {"Left": -1, "Right": 1, "Up": -3, "Down": 3}.get(ks)
            if ks == "Escape" or enter:
                self.set_overlay(None)
            elif step:
                a.set_theme(ids[(cur + step) % len(ids)])
            elif len(ks) == 1 and ks in "123456"[:len(ids)]:
                a.set_theme(ids[int(ks) - 1])
            return
        if isinstance(self.overlay, tuple):  # 開新局確認
            if enter:
                a.start_normal(self.overlay[1])
            elif ks == "Escape":
                self.set_overlay(None)
            return
        if len(ks) == 1 and ks in "1234":
            a.request_new(DIFF_KEYS[int(ks) - 1])
        elif ks.startswith("KP_") and ks[3:] in ("1", "2", "3", "4"):
            a.request_new(DIFF_KEYS[int(ks[3:]) - 1])
        elif enter:
            d = a.games.get("daily")
            if not (d and d.date == today_key() and d.done):
                a.start_daily()
        elif ks in ("c", "C"):
            n = a.games.get("normal")
            if n and not n.done:
                a.resume_normal()
        elif ks in ("t", "T"):
            self.set_overlay("theme")
        elif ks in ("r", "R"):
            a.show("records")


# ====================================================================== 遊戲
CELLS = ("ui", "cells")  # 盤面格子層：只換選取格時單獨重畫
SHIFT_DIGITS = {"exclam": 1, "at": 2, "numbersign": 3, "dollar": 4, "percent": 5,
                "asciicircum": 6, "ampersand": 7, "asterisk": 8, "parenleft": 9}
HELP_LINES = (  # 遊戲畫面右下角的簡短操作說明
    "Shift+數字 寫筆記・Tab 下一個空格・0 清除",
    "N 筆記模式・Ctrl+Z 上一步・Esc 暫停",
    "右鍵或 Shift+點格子：切換筆記模式",
    "右鍵點數字鍵：寫成筆記（不切換模式）",
)


def key_digit(e):
    """把按鍵換成 (數字, 是否按著 Shift)；不是數字鍵就回傳 (None, False)。"""
    ks = e.keysym
    if ks in SHIFT_DIGITS:
        return SHIFT_DIGITS[ks], True
    shift = bool(e.state & 0x1)
    if ks.startswith("KP_") and ks[3:].isdigit() and ks[3:] != "0":
        return int(ks[3:]), shift
    if len(ks) == 1 and ks in "123456789":
        return int(ks), shift
    if e.char and e.char in "123456789":
        return int(e.char), shift
    code = getattr(e, "keycode", 0)
    if shift and 49 <= code <= 57:  # Windows：Shift+上排數字鍵的 keycode 仍是 '1'..'9'
        return code - 48, True
    return None, False


def next_empty(values, start, step=1):
    """從 start 往後（step=-1 往前）找下一個空格，繞一圈；沒有空格回傳 None。"""
    for k in range(1, 82):
        i = (start + step * k) % 81
        if not values[i]:
            return i
    return None


class GameScreen(Screen):
    def __init__(self, app):
        super().__init__(app)
        self.geo = None
        self.pad_geo = None
        self.pad_sig = None
        self.cell_items = None
        self.note_items = {}
        self.cells_sel_val = 0
        self.hover = -1
        cv = app.cv
        k = app.k

        def call(name, *args):
            fn = getattr(app.screen, name, None)
            return fn(*args) if fn else None

        # app.py 只轉送左鍵與滾輪；右鍵、Shift+點擊與游標移動在這裡直接綁在畫布上
        cv.bind("<Button-3>", lambda e: call("on_alt_click", e.x / k, e.y / k), add="+")
        cv.bind("<Shift-Button-1>", lambda e: call("on_alt_click", e.x / k, e.y / k), add="+")
        cv.bind("<Motion>", lambda e: call("on_motion", e.x / k, e.y / k), add="+")
        cv.bind("<Leave>", lambda e: call("on_motion", -1, -1), add="+")

    def enter(self, **kw):
        self.win_info = None
        self.geo = None
        self.pad_geo = None
        self.cell_items = None
        self.hover = -1

    def render(self):
        a, p, t = self.app, self.p, self.t
        p.begin()
        g = a.game
        W, H = a.size
        PW, gap, by = 320, 32, 92
        S = max(380, min(H - by - 30, W - 64 - PW - gap))
        x0 = max(32, (W - (S + gap + PW)) / 2)
        px = x0 + S + gap

        # ---- 頂列
        self.back_button(x0, a.go_home)
        tx = x0 + 112
        if g.mode == "daily":
            d = dt.date.fromisoformat(g.date)
            p.text(tx, 49, "每日挑戰", 19, weight="bold", anchor="w")
            tx += p.measure("每日挑戰", 19, "bold") + 12
            label = f"★ 本日題目・{d.month}月{d.day}日" if g.date == today_key() else f"{d.month}月{d.day}日的題目"
            tx += p.chip(tx, 35, label, t["accent_ink"], t["accent"], size=13, h=28, pad=12) + 8
        else:
            p.text(tx, 49, "自由對局", 19, weight="bold", anchor="w")
            tx += p.measure("自由對局", 19, "bold") + 12
        tx += p.chip(tx, 37, DIFFS[g.diff]["label"]) + 16
        p.oval(tx, 45, tx + 8, 53, t["hint"])
        p.text(tx + 14, 49, self.saved_text(), 12.5, t["muted"], anchor="w", tags=("ui", "saved"))
        if g.done:
            p.button(px + PW - 96, 27, 96, 44, "結算畫面", self.show_win, "primary", size=13.5, weight="bold")
            p.text(px + PW - 108, 49, fmt_time(g.elapsed), 30, family="num", anchor="e", tags=("ui", "timer"))
        else:
            p.text(px + PW - 58, 49, fmt_time(g.elapsed), 30, family="num", anchor="e", tags=("ui", "timer"))
            p.button(px + PW - 46, 26, 46, 46, "▶" if g.paused else "⏸", a.toggle_pause, family="glyph", size=17)

        # ---- 盤面
        self.draw_board(x0, by, S)
        if g.paused:
            self.draw_pause(x0, by, S)

        # ---- 右側面板
        self.draw_panel(px, by, PW, S)

        if self.win_info and not self.win_info.get("hidden"):
            self.draw_win()
        elif self.hover >= 0:  # 整個重畫後補回游標所在格的外框
            self.draw_hover()
            if g.playable:
                a.cv.configure(cursor="hand2")

    def draw_panel(self, px, by, PW, S):
        a, p, t, g = self.app, self.p, self.t, self.app.game
        y = by
        tw = (PW - 16) / 3
        stats = [("錯誤", str(g.mistakes), t["error"] if g.mistakes else t["ink"]),
                 ("剩餘提示", f"{g.hints_left}/{HINT_LIMIT}", t["hint"] if g.hints_left else t["muted"]),
                 ("已填", f"{g.filled()}/81", t["ink"])]
        for k, (lab, val, col) in enumerate(stats):
            sx = px + k * (tw + 8)
            p.card(sx, y, sx + tw, y + 72, 18)
            p.text(sx + 14, y + 12, lab, 12.5, t["muted"])
            p.text(sx + 14, y + 32, val, 23, col, family="num")
        y += 72 + 14

        bw = (PW - 24) / 4
        tools = [("↩", "上一步", a.undo, bool(g.undo) and g.playable, False),
                 ("⌫", "清除", a.erase, g.playable, False),
                 ("✎", f"筆記 {'開' if g.notes_mode else '關'}", a.toggle_notes, g.playable, g.notes_mode),
                 ("✦", f"提示 {g.hints_left}", a.hint, g.playable and g.hints_left > 0, False)]
        for k, (glyph, lab, cmd, en, sel) in enumerate(tools):
            def content(tag, x, yy, w, h, color, glyph=glyph, lab=lab):
                p.text(x + w / 2, yy + 27, glyph, 20, color, family="glyph", anchor="center", tags=("ui", tag))
                p.text(x + w / 2, yy + 56, lab, 12.5, color, anchor="center", tags=("ui", tag))
            p.button(px + k * (bw + 8), y, bw, 76, cmd=cmd, r=18, enabled=en, selected=sel, content=content)
        y += 76 + 14

        # 數字鍵高度：先扣掉下方說明文字至少要的空間
        nw = (PW - 16) / 3
        nh = max(52, min(84, (by + S - y - 16 - 34 - 104) / 3))
        self.pad_geo = (px, y, nw, nh, PW)
        self.draw_pad()
        y += 3 * nh + 16 + 34

        # 題目分析與操作說明：依實際文字高度往下排，放不下的就省略，不會超出視窗
        info = analysis(g)
        limit = self.app.size[1] - 12
        blocks = [(f"本題：挖空 {info['holes']} 格・中階技巧 {info['mid']} 次・高級技巧 {info['adv']} 次", t["ink"], 8),
                  *[(line, t["muted"], 2 if n < 3 else 8) for n, line in enumerate(HELP_LINES)],
                  (f"{DIFFS[g.diff]['label']}的分級依據：{DIFFS[g.diff]['rule']}", t["muted"], 0)]
        for text, col, after in blocks:
            item = p.text(px, y, text, 12 if col == t["muted"] else 12.5, col, width=PW)
            bottom = self.app.cv.bbox(item)[3] / p.k
            if bottom > limit:
                self.app.cv.delete(item)
                break
            y = bottom + after

    def pad_state(self):
        """數字鍵外觀取決於這些狀態；沒變就不用重畫。"""
        g = self.app.game
        sel = g.selected
        return (g.playable, g.notes_mode, sel >= 0 and g.is_given(sel), sel >= 0 and g.is_wrong(sel),
                g.values[sel] if sel >= 0 else 0, g.notes[sel] if sel >= 0 else 0, tuple(g.digit_counts()))

    def draw_pad(self):
        """數字鍵與下方的狀態提示（圖層 "pad"，換選取格時單獨重畫）。"""
        a, p, t, g = self.app, self.p, self.t, self.app.game
        px, y, nw, nh, PW = self.pad_geo
        self.pad_sig = self.pad_state()
        counts = g.digit_counts()
        sel = g.selected
        cell_val = g.values[sel] if sel >= 0 else 0
        cell_notes = g.notes[sel] if sel >= 0 else 0
        given = sel >= 0 and g.is_given(sel)
        # 這格能不能用數字鍵：題目數字不行；筆記模式下已填數字的格子也不行
        editable = g.playable and sel >= 0 and not given
        for k in range(9):
            d = k + 1
            left = max(0, 9 - counts[d])
            done = left == 0
            en = editable and not done and not (g.notes_mode and cell_val)
            on = editable and (cell_notes >> d & 1 if g.notes_mode else cell_val == d)

            def content(tag, x, yy, w, h, color, d=d, left=left, done=done):
                tg = ("ui", tag)
                c = color if not g.notes_mode or on else t["muted"]
                p.text(x + w / 2, yy + h / 2 - 7, str(d), nh * (0.32 if g.notes_mode else 0.42), c, family="num",
                       anchor="center", tags=tg)
                if done:
                    p.text(x + w / 2, yy + h - 14, "✓ 完成", 11.5, t["hint"], "bold", anchor="center", tags=tg)
                else:
                    p.text(x + w / 2, yy + h - 14, f"剩 {left}", 11.5, t["muted"], anchor="center", tags=tg)

            p.button(px + k % 3 * (nw + 8), y + k // 3 * (nh + 8), nw, nh, cmd=lambda d=d: a.input(d), r=18,
                     enabled=en, selected=bool(on) and en, content=content, kind="secondary",
                     alt=lambda d=d: self.alt_input(d), layer="pad")
        # 狀態提示：告訴玩家目前按數字鍵會發生什麼事
        msg, col = "", t["muted"]
        if g.playable:
            if given:
                msg = "這格是題目給的數字，不能修改；請選一個空格"
            elif sel >= 0 and g.is_wrong(sel):
                msg, col = "這格填錯了：按 Delete 清除，或直接改填其他數字", t["error"]
            elif g.notes_mode:
                msg, col = ("筆記模式：已填數字的格子不能寫筆記" if cell_val else
                            "筆記模式：數字鍵會寫成小字候選數，再按一次擦掉"), t["accent"]
        if msg:
            p.text(px, y + 3 * nh + 16 + 10, msg, 12, col, width=PW, tags=("ui", "pad"))

    def saved_text(self):
        g = self.app.game
        return "已自動存檔 " + dt.datetime.fromtimestamp(g.saved_at).strftime("%H:%M:%S")

    def update_timer(self):
        g = self.app.game
        cv = self.app.cv
        cv.itemconfigure("timer", text=fmt_time(g.elapsed))
        cv.itemconfigure("pausetime", text=fmt_time(g.elapsed))
        cv.itemconfigure("saved", text=self.saved_text())

    def cell_rect(self, i):
        gx, gy, B, C, gp = self.geo
        r, c = divmod(i, 9)
        return gx + c // 3 * (B + gp) + c % 3 * C, gy + r // 3 * (B + gp) + r % 3 * C, C

    def draw_board(self, x0, y0, S):
        p, t, g = self.p, self.t, self.app.game
        p.shadow(x0, y0, x0 + S, y0 + S, 24, 1.1)
        p.rrect(x0, y0, x0 + S, y0 + S, 24, t["board"])
        pad, gp = 8, 7
        B = (S - 2 * pad - 2 * gp) / 3
        C = B / 3
        self.geo = (x0 + pad, y0 + pad, B, C, gp)
        self.cell_items = None  # 暫停時不畫格子，局部更新要退回整個重畫
        grid_w = 1.6 if t["dark"] else 1.2
        for b in range(9):
            bx, by = x0 + pad + b % 3 * (B + gp), y0 + pad + b // 3 * (B + gp)
            if g.paused:  # 暫停：九宮只剩霧面色塊，不畫任何數字
                p.rrect(bx, by, bx + B, by + B, 16, mix(t["surface"], t["board"], 0.35))
                continue
            p.rrect(bx, by, bx + B, by + B, 16, t["surface"])
            for k in (1, 2):
                p.line(bx + k * C, by + 7, bx + k * C, by + B - 7, fill=t["grid"], width=grid_w)
                p.line(bx + 7, by + k * C, bx + B - 7, by + k * C, fill=t["grid"], width=grid_w)
        if not g.paused:
            self.draw_cells()

    def cell_style(self, i, sel, sel_val, hinted):
        """格子的高亮層次（由強到弱）：
        選取格（標記色＋主色外框）＞填錯（淡紅）＞相同數字＞提示格（淡綠）＞同行／列／宮（淡底）。
        回傳 (底色或 None, 是否選取格, 數字顏色或 None)。"""
        t, g = self.t, self.app.game
        v = g.values[i]
        wrong = g.is_wrong(i)
        if i == sel:
            fill = t["mark"]
        elif wrong:
            fill = t["error_soft"]
        elif sel_val and v == sel_val:
            fill = t["same"]
        elif i in hinted:
            fill = t["hint_soft"]
        elif sel >= 0 and g.is_peer(i, sel):
            fill = t["peer"]
        else:
            fill = None
        col = None
        if v:
            col = t["error"] if wrong else t["hint"] if i in hinted else t["ink"] if g.is_given(i) else t["accent"]
            if i == sel and col == t["accent"]:
                col = t.get("sel_ink", col)  # 選取格上自己填的數字：用對比更高的顏色
        return fill, i == sel, col

    def make_cell_rect(self, i, fill, is_sel):
        x, y, C = self.cell_rect(i)
        item = self.p.rrect(x + 3.5, y + 3.5, x + C - 3.5, y + C - 3.5, min(12, C * 0.24), fill,
                            self.t["accent"] if is_sel else "", 2 if is_sel else 1, tags=CELLS)
        if self.app.cv.find_withtag("celltext"):
            self.app.cv.tag_lower(item, "celltext")  # 高亮底色要在數字下面
        return item

    def note_font(self, hit):
        return self.p.font(self.geo[3] * 0.22, "bold" if hit else "normal", "num")

    def draw_hits(self, sel_val):
        """筆記裡和選取格相同的數字：小圓底＋粗體主色。"""
        p, t, cv = self.p, self.t, self.app.cv
        cv.delete("notehit")
        if not sel_val:
            return
        for i, notes in self.note_items.items():
            if sel_val in notes:
                x, y, C = self.cell_rect(i)
                q = C / 3
                nx = x + ((sel_val - 1) % 3 + 0.5) * q
                ny = y + ((sel_val - 1) // 3 + 0.5) * q
                rr = q * 0.42
                o = p.oval(nx - rr, ny - rr, nx + rr, ny + rr, t["same"], tags=("ui", "cells", "notehit"))
                cv.tag_lower(o, notes[sel_val])

    def draw_cells(self):
        """畫全部格子，並記下每格的物件；之後換選取格只改顏色（見 update_cells）。"""
        p, t, g = self.p, self.t, self.app.game
        C = self.geo[3]
        sel = g.selected
        sel_val = g.values[sel] if sel >= 0 else 0
        hinted = set(g.hinted)
        rects, texts = {}, {}
        self.note_items = {}
        styles = [self.cell_style(i, sel, sel_val, hinted) for i in range(81)]
        for i, (fill, is_sel, _) in enumerate(styles):  # 先畫全部底色，再畫數字
            rects[i] = (self.make_cell_rect(i, fill, is_sel) if fill else None, fill, is_sel)
        for i in range(81):
            x, y, _ = self.cell_rect(i)
            v = g.values[i]
            col = styles[i][2]
            if v:
                texts[i] = (p.text(x + C / 2, y + C / 2 + 1, str(v), C * 0.5, col,
                                   "bold" if g.is_given(i) else "normal", family="num", anchor="center",
                                   tags=("ui", "cells", "celltext")), col)
            elif g.notes[i]:
                q = C / 3
                notes = {}
                for d in range(1, 10):
                    if g.notes[i] >> d & 1:
                        nx = x + ((d - 1) % 3 + 0.5) * q
                        ny = y + ((d - 1) // 3 + 0.5) * q
                        hit = d == sel_val
                        notes[d] = p.text(nx, ny, str(d), C * 0.22, t["accent"] if hit else t["muted"],
                                          "bold" if hit else "normal", family="num", anchor="center",
                                          tags=("ui", "cells", "celltext"))
                self.note_items[i] = notes
        self.cell_items = {"rects": rects, "texts": texts}
        self.cells_sel_val = sel_val
        self.draw_hits(sel_val)

    def update_cells(self):
        """選取格改變時：只改有變的高亮底色與數字顏色，不重建整個盤面。"""
        t, g, cv, k = self.t, self.app.game, self.app.cv, self.p.k
        sel = g.selected
        sel_val = g.values[sel] if sel >= 0 else 0
        hinted = set(g.hinted)
        rects, texts = self.cell_items["rects"], self.cell_items["texts"]
        for i in range(81):
            fill, is_sel, col = self.cell_style(i, sel, sel_val, hinted)
            item, old_fill, old_sel = rects[i]
            if (fill, is_sel) != (old_fill, old_sel):
                if item and fill:
                    cv.itemconfigure(item, fill=fill, outline=t["accent"] if is_sel else "",
                                     width=2 * k if is_sel else 0)
                elif item:
                    cv.delete(item)
                    item = None
                else:
                    item = self.make_cell_rect(i, fill, is_sel)
                rects[i] = (item, fill, is_sel)
            if i in texts and texts[i][1] != col:
                cv.itemconfigure(texts[i][0], fill=col)
                texts[i] = (texts[i][0], col)
        old = self.cells_sel_val
        if old != sel_val:
            for notes in self.note_items.values():
                if old in notes:
                    cv.itemconfigure(notes[old], fill=t["muted"], font=self.note_font(False))
                if sel_val in notes:
                    cv.itemconfigure(notes[sel_val], fill=t["accent"], font=self.note_font(True))
            self.cells_sel_val = sel_val
            self.draw_hits(sel_val)

    def draw_hover(self):
        """游標停在格子上：細外框提示（只畫外框，不蓋住數字）。"""
        cv = self.app.cv
        cv.delete("hover")
        g = self.app.game
        i = self.hover
        if i < 0 or not self.geo or not g or not g.playable or i == g.selected or self.blocked():
            return
        x, y, C = self.cell_rect(i)
        self.p.rrect(x + 3.5, y + 3.5, x + C - 3.5, y + C - 3.5, min(12, C * 0.24), "",
                     mix(self.t["accent"], self.t["surface"], 0.45), 1.5, tags=("ui", "hover"))

    def refresh_selection(self):
        """只換選取格時的局部更新（方向鍵連按更順）：
        盤面只改顏色；數字鍵狀態沒變就完全不動，有變才重畫數字鍵層。"""
        g = self.app.game
        if not self.geo or not self.pad_geo or g.paused or not self.cell_items:
            self.app.redraw()
            return
        self.update_cells()
        if self.pad_state() != self.pad_sig:
            self.app.cv.delete("pad")
            self.p.prune()
            self.draw_pad()
        self.draw_hover()

    def blocked(self):
        """有東西蓋在盤面上（勝利畫面）時，不接受盤面的滑鼠操作。"""
        return bool(self.win_info and not self.win_info.get("hidden"))

    def draw_pause(self, x0, y0, S):
        p, t, g = self.p, self.t, self.app.game
        cw, chh = min(340, S - 60), 250
        x, y = x0 + (S - cw) / 2, y0 + (S - chh) / 2
        p.card(x, y, x + cw, y + chh, 24)
        cx = x + cw / 2
        p.text(cx, y + 40, "⏸ 已暫停", 20, weight="bold", anchor="center")
        p.text(cx, y + 96, fmt_time(g.elapsed), 44, family="num", anchor="center", tags=("ui", "pausetime"))
        p.button(cx - 72, y + 140, 144, 46, "▶ 繼續", self.app.toggle_pause, "primary", weight="bold", under=t["surface"])
        p.text(cx, y + 216, "題目已遮住；按 Esc 也能繼續", 12.5, t["muted"], anchor="center")

    # ---- 勝利畫面：蓋住整個視窗，高度依內容計算，按鈕固定在卡片底部
    def show_win(self):
        if self.win_info:
            self.win_info["hidden"] = False
            self.app.redraw()

    def hide_win(self):
        if self.win_info:
            self.win_info["hidden"] = True
            self.app.redraw()

    def draw_win(self):
        a, p, t, g = self.app, self.p, self.t, self.app.game
        W, H = a.size
        info = self.win_info
        self.scrim()
        cw = min(580, W - 80)
        inner = cw - 64

        # 先排好技巧標籤，算出需要幾列
        chips, row_w, rows = [], 0, 1
        for tid, name, level, _ in TECHS:
            n = info["analysis"]["counts"].get(tid)
            if not n:
                continue
            label = f"{name} ×{n}"
            w = p.measure(label, 12.5, "bold") + 20
            if row_w and row_w + w > inner:
                rows += 1
                row_w = 0
            chips.append((label, w, level, rows - 1, row_w))
            row_w += w + 6
        # 視窗太矮時壓縮彩帶區，卡片一定完整放得下
        band = 128
        body = 28 + 80 + 44 + 78 + 34 + rows * 32 + 30 + 28 + 48 + 30
        band = max(96, min(band, H - 32 - body))
        chh = band + body
        x = (W - cw) / 2
        y = max(16, (H - chh) / 2)

        p.card(x, y, x + cw, y + chh, 26, lift=1.4)
        p.rrect(x, y, x + cw, y + band, 26, t["accent"])
        p.rect(x, y + band - 26, x + cw, y + band, t["accent"])
        rng = random.Random(g.id)  # 彩帶：每局固定的隨機點點
        for _ in range(26):
            cx, cy, s = rng.uniform(x + cw * 0.5, x + cw - 18), rng.uniform(y + 14, y + band - 14), rng.uniform(4, 9)
            col = rng.choice([t["mark"], t["accent_ink"], t["hint_soft"], mix(t["accent"], t["accent_ink"], 0.45)])
            p.rrect(cx, cy, cx + s, cy + s * rng.uniform(0.5, 1), 2, col)
        p.text(x + 32, y + 26 * band / 128, "完成！", 34, t["accent_ink"], "bold")
        if g.mode == "daily":
            d = dt.date.fromisoformat(g.date)
            sub = f"★ 本日題目・{d.month}月{d.day}日・{DIFFS[g.diff]['label']}"
        else:
            sub = f"自由對局・{DIFFS[g.diff]['label']}"
        p.text(x + 32, y + band - 46, sub, 15, mix(t["accent_ink"], t["accent"], 0.15))

        yy = y + band + 28
        p.text(x + 32, yy, "用時", 13, t["muted"])
        p.text(x + 32, yy + 18, fmt_time(g.elapsed), 44, family="num")
        yy += 80
        p.text(x + 32, yy, info["note"], 14.5, t["accent"] if info["record"] else t["muted"], "bold" if info["record"] else "normal",
               width=inner)
        yy += 44
        tw = (inner - 20) / 3
        tiles = [("錯誤", str(g.mistakes), t["error"] if g.mistakes else t["ink"]),
                 ("使用提示", f"{g.hints}/{HINT_LIMIT}", t["ink"]),
                 ("挖空格數", str(info["analysis"]["holes"]), t["ink"])]
        for k, (lab, val, col) in enumerate(tiles):
            sx = x + 32 + k * (tw + 10)
            p.rrect(sx, yy, sx + tw, yy + 64, 16, t["peer"])
            p.text(sx + 14, yy + 10, lab, 12, t["muted"])
            p.text(sx + 14, yy + 28, val, 21, col, family="num")
        yy += 78
        p.text(x + 32, yy, "解法用到的技巧（分級依據）", 13, t["muted"])
        yy += 26
        for label, w, level, row, off in chips:
            adv = level >= 3
            p.chip(x + 32 + off, yy + row * 32, label, t["accent"] if adv else t["muted"],
                   t["accent_soft"] if adv else t["peer"])
        yy += rows * 32 + 6
        an = info["analysis"]
        p.text(x + 32, yy, f"中階技巧 {an['mid']} 次・高級技巧 {an['adv']} 次", 12.5, t["muted"])

        # 按鈕列：永遠在卡片底部，不會被其他內容擋到
        byy = y + chh - 30 - 48
        p.button(x + 32, byy, 112, 48, "檢視盤面", self.hide_win, size=14, under=t["surface"])
        right = x + cw - 32
        if g.mode == "daily":
            p.button(right - 136, byy, 136, 48, "查看紀錄", lambda: a.show("records", tab="career"), "primary", weight="bold", under=t["surface"])
        else:
            p.button(right - 136, byy, 136, 48, "再來一局", lambda: a.start_normal(g.diff), "primary", weight="bold", under=t["surface"])
        p.button(right - 136 - 12 - 112, byy, 112, 48, "回首頁", a.go_home, size=14, under=t["surface"])
        p.text(x + 32, byy - 22, "Esc 檢視盤面", 11.5, t["muted"])

    # ---- 滑鼠
    def cell_at(self, x, y):
        """設計像素座標 → 格子編號；不在格子上（含宮與宮的間隙）回傳 -1。"""
        if not self.geo:
            return -1
        gx, gy, B, C, gp = self.geo

        def idx(v):
            if v < 0:
                return None
            b = int(v // (B + gp))
            within = v - b * (B + gp)
            if b > 2 or within > B:
                return None
            return b * 3 + min(2, int(within // C))

        c, r = idx(x - gx), idx(y - gy)
        return -1 if c is None or r is None else r * 9 + c

    def on_click(self, x, y):
        g = self.app.game
        if not g.playable or self.blocked():
            return
        i = self.cell_at(x, y)
        if i >= 0 and i != g.selected:  # 點已選取的格子：什麼都不變，不閃動
            g.select(i)
            self.refresh_selection()

    def on_alt_click(self, x, y):
        """右鍵或 Shift+點擊格子：選取那一格並切換筆記模式。"""
        g = self.app.game
        if not g or not g.playable or self.blocked():
            return
        i = self.cell_at(x, y)
        if i >= 0:
            g.select(i)
            self.app.toggle_notes()

    def on_motion(self, x, y):
        i = self.cell_at(x, y) if x >= 0 else -1
        if i != self.hover:
            self.hover = i
            self.draw_hover()
            g = self.app.game
            if i >= 0 and g and g.playable and not self.blocked():
                self.app.cv.configure(cursor="hand2")
            elif not self.p._hot:
                self.app.cv.configure(cursor="")

    def alt_input(self, d):
        """用「另一種模式」輸入：一般模式下寫筆記，筆記模式下直接填數字。"""
        a, g = self.app, self.app.game
        if not g.playable:
            return
        if not g.notes_mode:
            g.notes_mode = True
            changed = g.input(d)
            g.notes_mode = False
            if changed and hasattr(a, "save_game"):
                a.save_game()
            a.redraw()
        else:
            g.notes_mode = False
            try:
                a.input(d)
            finally:
                g.notes_mode = True
            if hasattr(a, "save_game"):
                a.save_game()
            a.redraw()

    # ---- 鍵盤
    def jump(self, i):
        g = self.app.game
        if i is not None and g.playable and i != g.selected:
            g.select(i)
            self.refresh_selection()

    def on_key(self, e):
        a = self.app
        g = a.game
        ks = e.keysym
        ctrl = bool(e.state & 0x4)
        if g.done:
            if ks == "Escape" and self.win_info:
                (self.show_win if self.win_info.get("hidden") else self.hide_win)()
            return
        if ks == "Escape":
            a.toggle_pause()
            return
        if ctrl:
            if ks.lower() == "z":
                a.undo()
            return
        if ks in ("Up", "Down", "Left", "Right"):
            if g.playable:
                g.move(*{"Up": (-1, 0), "Down": (1, 0), "Left": (0, -1), "Right": (0, 1)}[ks])
                self.refresh_selection()
            return
        if ks in ("Tab", "ISO_Left_Tab"):  # Tab／Shift+Tab：下一個／上一個空格
            back = ks == "ISO_Left_Tab" or bool(e.state & 0x1)
            self.jump(next_empty(g.values, max(0, g.selected), -1 if back else 1))
            return "break"
        if ks in ("Home", "End"):  # 跳到這一列的第一格／最後一格
            r = max(0, g.selected) // 9
            self.jump(r * 9 + (0 if ks == "Home" else 8))
            return
        d, shift = key_digit(e)
        if d:
            if shift:
                self.alt_input(d)
            else:
                a.input(d)
        elif ks in ("Delete", "BackSpace", "KP_Delete", "0", "KP_0", "KP_Insert"):
            a.erase()
        elif ks in ("n", "N"):
            a.toggle_notes()


# ====================================================================== 紀錄
class RecordsScreen(Screen):
    ROW_H = 48

    def enter(self, tab=None, **kw):
        if tab:
            self.tab = tab
        if not hasattr(self, "tab"):
            self.tab = "history"
        self.f = getattr(self, "f", {"diff": "all", "result": "all", "mode": "all"})
        self.offset = 0
        self.confirm_clear = False

    def render(self):
        a, p, t = self.app, self.p, self.t
        p.begin()
        W, H = a.size
        CW = min(W - 80, 1120)
        x0 = (W - CW) / 2
        self.back_button(x0, lambda: a.show("home"))
        p.text(x0 + 112, 49, "紀錄", 24, weight="bold", anchor="w")
        sx = x0 + CW - 252
        self.keycap(sx - 12 - p.measure("切換", 12.5), 49, "Tab", anchor="e")
        p.text(sx - 10, 49, "切換", 12.5, t["muted"], anchor="e")
        p.rrect(sx, 26, sx + 252, 72, 23, t["peer"], t["edge"])
        for k, (tab, lab) in enumerate((("history", "遊玩紀錄"), ("career", "生涯總覽"))):
            on = self.tab == tab
            p.button(sx + 5 + k * 121, 30, 121, 38, lab, lambda tab=tab: self.set_tab(tab),
                     "primary" if on else "ghost", under=t["peer"], size=14, weight="bold" if on else "normal",
                     shadow=False)
        if self.tab == "history":
            self.render_history(x0, CW, W, H)
        else:
            self.render_career(x0, CW, W, H)

    def set_tab(self, tab):
        self.tab = tab
        self.offset = 0
        self.app.redraw()

    def set_filter(self, key, val):
        self.f[key] = val
        self.offset = 0
        self.app.redraw()

    # ---- 遊玩紀錄
    def chip_row(self, x, y, label, key, options):
        p, t = self.p, self.t
        p.text(x, y + 17, label, 13.5, t["muted"], anchor="w")
        cx = x + 44
        for val, lab in options:
            w = p.measure(lab, 13.5) + 30
            p.button(cx, y, w, 34, lab, lambda v=val: self.set_filter(key, v), "chip", size=13.5,
                     selected=self.f[key] == val)
            cx += w + 8
        return cx

    def render_history(self, x0, CW, W, H):
        a, p, t = self.app, self.p, self.t
        y = 94
        self.chip_row(x0, y, "難度", "diff", [("all", "全部")] + [(d, DIFFS[d]["label"]) for d in DIFF_KEYS])
        ex = self.chip_row(x0, y + 44, "結果", "result", [("all", "全部"), ("win", "完成"), ("quit", "放棄")])
        self.chip_row(ex + 24, y + 44, "類型", "mode", [("all", "全部"), ("normal", "自由對局"), ("daily", "每日挑戰")])
        rows = a.records.filtered(self.f["diff"], self.f["result"], self.f["mode"])

        if a.records.items:  # 清除紀錄需要再確認一次
            if self.confirm_clear:
                p.button(x0 + CW - 92, y, 92, 34, "取消", self.toggle_clear, size=13.5)
                p.button(x0 + CW - 92 - 8 - 92, y, 92, 34, "清除", self.do_clear, "danger", size=13.5, weight="bold")
                p.text(x0 + CW - 200, y + 17, "確定清除全部紀錄？無法復原", 13, t["error"], anchor="e")
            else:
                p.button(x0 + CW - 120, y, 120, 34, "清除全部紀錄", self.toggle_clear, "ghost", size=13)
        p.text(x0 + CW, y + 61, f"共 {len(rows)} 筆", 13.5, t["muted"], anchor="e")

        top, bottom = y + 96, H - 32
        p.card(x0, top, x0 + CW, bottom, 22)
        cols = [(24, "時間", "w"), (150, "類型", "w"), (264, "難度", "w"), (354, "結果", "w"),
                (CW - 230, "用時", "e"), (CW - 130, "錯誤", "e"), (CW - 40, "提示", "e")]
        for cx, lab, anc in cols:
            p.text(x0 + cx, top + 26, lab, 12.5, t["muted"], anchor=anc)
        p.line(x0 + 16, top + 46, x0 + CW - 16, top + 46, fill=t["line"])
        start = top + 50
        self.visible = max(1, int((bottom - 12 - start) // self.ROW_H))
        self.total_rows = len(rows)
        self.offset = max(0, min(self.offset, len(rows) - self.visible))
        if not rows:
            msg = "還沒有紀錄。完成或放棄一局之後會出現在這裡。" if not a.records.items else "沒有符合篩選條件的紀錄。"
            p.text(x0 + CW / 2, (start + bottom) / 2, msg, 14.5, t["muted"], anchor="center")
            return
        for k, r in enumerate(rows[self.offset:self.offset + self.visible]):
            ry = start + k * self.ROW_H
            cy = ry + self.ROW_H / 2
            if k:
                p.line(x0 + 24, ry, x0 + CW - 24, ry, fill=t["line"])
            when = dt.datetime.fromtimestamp(r["at"])
            p.text(x0 + 24, cy, when.strftime("%m/%d %H:%M"), 14, family="num", anchor="w")
            p.text(x0 + 150, cy, "每日挑戰" if r["mode"] == "daily" else "自由對局", 14, anchor="w")
            p.text(x0 + 264, cy, DIFFS[r["diff"]]["label"], 14, anchor="w")
            if r["result"] == "win":
                p.chip(x0 + 354, cy - 12, "完成")
            else:
                p.chip(x0 + 354, cy - 12, f"放棄・{r['filled']}/81", t["muted"], t["peer"])
            p.text(x0 + CW - 230, cy, fmt_time(r["time"]), 14.5, family="num", anchor="e")
            p.text(x0 + CW - 130, cy, str(r["mistakes"]), 14.5, t["error"] if r["mistakes"] else t["ink"],
                   family="num", anchor="e")
            p.text(x0 + CW - 40, cy, str(r["hints"]), 14.5, family="num", anchor="e")
        if len(rows) > self.visible:  # 捲軸
            track = bottom - 16 - start
            th = max(30, track * self.visible / len(rows))
            ty = start + (track - th) * self.offset / (len(rows) - self.visible)
            p.rrect(x0 + CW - 14, start, x0 + CW - 8, start + track, 3, t["peer"])
            p.rrect(x0 + CW - 14, ty, x0 + CW - 8, ty + th, 3, t["muted"])

    def toggle_clear(self):
        self.confirm_clear = not self.confirm_clear
        self.app.redraw()

    def do_clear(self):
        self.app.records.clear()
        self.confirm_clear = False
        self.app.redraw()

    def on_wheel(self, delta):
        if self.tab != "history":
            return
        step = -3 if delta > 0 else 3
        new = max(0, min(self.offset + step, getattr(self, "total_rows", 0) - getattr(self, "visible", 1)))
        if new != self.offset:
            self.offset = new
            self.app.redraw()

    def on_key(self, e):
        """紀錄頁鍵盤：Tab／←→ 切換分頁、↑↓ PageUp/PageDown 捲動、Home/End 到頂／底、Esc 回首頁。"""
        ks = e.keysym
        if ks == "Escape":
            self.app.show("home")
        elif ks in ("Tab", "ISO_Left_Tab", "Left", "Right"):
            self.set_tab("career" if self.tab == "history" else "history")
            return "break"
        elif ks in ("Down", "Next"):
            self.on_wheel(-1)
        elif ks in ("Up", "Prior"):
            self.on_wheel(1)
        elif ks in ("Home", "End") and self.tab == "history":
            new = 0 if ks == "Home" else max(0, getattr(self, "total_rows", 0) - getattr(self, "visible", 1))
            if new != self.offset:
                self.offset = new
                self.app.redraw()

    # ---- 生涯總覽
    def render_career(self, x0, CW, W, H):
        a, p, t = self.app, self.p, self.t
        c = a.records.career()
        y = 94
        tiles = [("完成局數", str(c["wins"]), f"共 {c['total']} 局"),
                 ("完成率", f"{c['rate'] * 100:.0f}%" if c["rate"] is not None else "—", "放棄的對局也算在內"),
                 ("總遊玩時間", fmt_long(c["time"]), "含未完成的對局"),
                 ("零錯誤通關", str(c["zero"]), "完成且沒有填錯"),
                 ("每日挑戰連續", f"{c['streak']} 天", f"最長 {c['longest']} 天")]
        tw = (CW - 4 * 14) / 5
        for k, (lab, val, sub) in enumerate(tiles):
            sx = x0 + k * (tw + 14)
            p.card(sx, y, sx + tw, y + 112, 20)
            p.text(sx + 18, y + 16, lab, 13, t["muted"])
            p.text(sx + 18, y + 38, val, 28, family="num" if "分" not in val else "ui")
            p.text(sx + 18, y + 82, sub, 12, t["muted"])

        y2 = y + 112 + 20
        lw = CW * 0.6 - 9
        bottom = min(H - 32, y2 + 380)
        p.card(x0, y2, x0 + lw, bottom, 22)
        p.text(x0 + 24, y2 + 20, "各難度成績", 16, weight="bold")
        cols = [(24, "難度", "w"), (lw * 0.38, "已玩", "e"), (lw * 0.5, "完成", "e"), (lw * 0.68, "最佳時間", "e"),
                (lw * 0.85, "平均時間", "e"), (lw - 24, "零錯誤", "e")]
        hy = y2 + 64
        for cx, lab, anc in cols:
            p.text(x0 + cx, hy, lab, 12.5, t["muted"], anchor=anc)
        p.line(x0 + 16, hy + 18, x0 + lw - 16, hy + 18, fill=t["line"])
        rh = (bottom - hy - 30) / 4
        for k, d in enumerate(DIFF_KEYS):
            s = c["per"][d]
            ry = hy + 22 + k * rh
            cy = ry + rh / 2
            if k:
                p.line(x0 + 24, ry, x0 + lw - 24, ry, fill=t["line"])
            p.text(x0 + 24, cy - 9, DIFFS[d]["label"], 16, weight="bold", anchor="w")
            self.level_bars(x0 + 24, cy + 9, d)
            vals = [str(s["played"]), str(s["wins"]),
                    fmt_time(s["best"]) if s["best"] is not None else "—",
                    fmt_time(s["avg"]) if s["avg"] is not None else "—", str(s["zero"])]
            for (cx, _, _), v in zip(cols[1:], vals):
                p.text(x0 + cx, cy, v, 16, family="num", anchor="e")

        rx = x0 + lw + 18
        rw = CW - lw - 18
        p.card(rx, y2, rx + rw, bottom, 22)
        p.text(rx + 24, y2 + 20, "每日挑戰（近五週）", 16, weight="bold")
        wins = a.records.daily_wins()
        today = dt.date.today()
        start = today - dt.timedelta(days=today.weekday() + 28)
        cell = min((rw - 48 - 6 * 6) / 7, (bottom - y2 - 140) / 6)
        gx = rx + (rw - (cell * 7 + 36)) / 2
        gy = y2 + 62
        for k, w in enumerate(WEEK):
            p.text(gx + k * (cell + 6) + cell / 2, gy, w, 12, t["muted"], anchor="center")
        for k in range(35):
            d = start + dt.timedelta(days=k)
            cx, cy = gx + k % 7 * (cell + 6), gy + 16 + k // 7 * (cell + 6)
            won = d.isoformat() in wins
            fill = t["accent"] if won else t["peer"]
            if d == today:
                p.rrect(cx - 3, cy - 3, cx + cell + 3, cy + cell + 3, 11, t["ink"])
                p.rrect(cx - 1, cy - 1, cx + cell + 1, cy + cell + 1, 9, t["surface"])
            p.rrect(cx, cy, cx + cell, cy + cell, 8, fill if d <= today else t["surface"],
                    "" if d <= today else t["line"])
            p.text(cx + cell / 2, cy + cell / 2, str(d.day), 11.5,
                   t["accent_ink"] if won else t["muted"], family="num", anchor="center")
        ly = gy + 16 + 5 * (cell + 6) + 10
        p.rrect(gx, ly, gx + 12, ly + 12, 3, t["accent"])
        p.text(gx + 18, ly + 6, "已完成", 12, t["muted"], anchor="w")
        p.rrect(gx + 80, ly, gx + 92, ly + 12, 3, t["peer"])
        p.text(gx + 98, ly + 6, "未完成", 12, t["muted"], anchor="w")

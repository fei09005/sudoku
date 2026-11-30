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


# ====================================================================== 首頁
class HomeScreen(Screen):
    def enter(self, **kw):
        self.overlay = kw.get("overlay")  # None / "theme" / ("confirm", diff)

    def render(self):
        a, p, t = self.app, self.p, self.t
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
        p.chip(lx + p.measure("每日挑戰", 26, "bold") + 12, y1 + 60, DIFFS[diff]["label"])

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
            self.diff_card(x0 + k * (cw4 + 16), y2 + 30, cw4, 172, d)

        # ---- 紀錄入口與背景主題
        y3 = y2 + 30 + 172 + 22
        c = a.records.career()
        third = (CW - 32) / 3
        self.entry_card(x0, y3, third, "遊玩紀錄", f"共 {c['total']} 筆，可依難度、結果、類型篩選",
                        lambda: a.show("records", tab="history"))
        self.entry_card(x0 + third + 16, y3, third, "生涯總覽",
                        f"完成 {c['wins']} 局・零錯誤 {c['zero']} 次・最長連續 {c['longest']} 天",
                        lambda: a.show("records", tab="career"))
        self.theme_card(x0 + 2 * (third + 16), y3, third)

        if self.overlay == "theme":
            self.render_theme_picker()
        elif isinstance(self.overlay, tuple):
            self.render_confirm(self.overlay[1])

    def diff_card(self, x, y, w, h, d):
        p, t = self.p, self.t
        best = self.app.records.best_time(d)

        def content(tag, x, y, w, h, color):
            tg = ("ui", tag)
            p.text(x + 20, y + 16, DIFFS[d]["label"], 24, weight="bold", tags=tg)
            self.level_bars(x + 20, y + 58, d, tags=tg)
            p.text(x + 20, y + 76, DIFFS[d]["rule"], 13, t["muted"], width=w - 40, tags=tg)
            lo, hi = HOLES[d]
            p.text(x + 20, y + h - 30, f"挖空 {lo}–{hi} 格　最佳 {fmt_time(best) if best is not None else '—'}",
                   12.5, t["muted"], tags=tg)

        p.button(x, y, w, h, cmd=lambda: self.app.request_new(d), kind="card", r=20, content=content)

    def entry_card(self, x, y, w, title, desc, cmd):
        p, t = self.p, self.t

        def content(tag, x, y, w, h, color):
            tg = ("ui", tag)
            p.text(x + 24, y + 18, title, 18, weight="bold", tags=tg)
            p.text(x + 24, y + 50, desc, 13, t["muted"], width=w - 70, tags=tg)
            p.text(x + w - 24, y + 30, "→", 20, t["accent"], anchor="e", tags=tg)

        p.button(x, y, w, 90, cmd=cmd, kind="card", r=20, content=content)

    def theme_card(self, x, y, w):
        p, t = self.p, self.t

        def content(tag, x, y, w, h, color):
            tg = ("ui", tag)
            p.text(x + 24, y + 18, "🎨", 17, t["accent"], family="sym", tags=tg)
            p.text(x + 52, y + 18, "背景主題", 18, weight="bold", tags=tg)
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
        p.text(x + 32, y + 72, "點一下就會套用，下次開啟也會記住。深色主題的九宮格線會加亮。", 14, t["muted"])
        sw, sh = (cw - 64 - 32) / 3, 150
        for k, th in enumerate(THEMES):
            sx, sy = x + 32 + k % 3 * (sw + 16), y + 108 + k // 3 * (sh + 18)
            p.button(sx, sy, sw, sh, cmd=lambda tid=th["id"]: a.set_theme(tid), kind="card", r=18,
                     selected=th["id"] == t["id"],
                     content=lambda tag, bx, by, bw, bh, c, th=th: self.swatch(tag, bx, by, bw, bh, th))
        p.button(x + cw - 32 - 110, y + chh - 66, 110, 44, "完成", lambda: self.set_overlay(None), "primary", weight="bold", under=t["surface"])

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

    def on_key(self, e):
        if e.keysym == "Escape" and self.overlay:
            self.set_overlay(None)


# ====================================================================== 遊戲
class GameScreen(Screen):
    def enter(self, **kw):
        self.win_info = None
        self.geo = None

    def render(self):
        a, p, t = self.app, self.p, self.t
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
            p.button(px + PW - 46, 26, 46, 46, "▶" if g.paused else "⏸", a.toggle_pause, family="sym", size=17)

        # ---- 盤面
        self.draw_board(x0, by, S)
        if g.paused:
            self.draw_pause(x0, by, S)

        # ---- 右側面板
        self.draw_panel(px, by, PW, S)

        if self.win_info and not self.win_info.get("hidden"):
            self.draw_win()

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
        y += 72 + 16

        bw = (PW - 24) / 4
        tools = [("↩", "上一步", a.undo, bool(g.undo) and g.playable, False),
                 ("⌫", "清除", a.erase, g.playable, False),
                 ("✎", f"筆記 {'開' if g.notes_mode else '關'}", a.toggle_notes, g.playable, g.notes_mode),
                 ("✦", f"提示 {g.hints_left}", a.hint, g.playable and g.hints_left > 0, False)]
        for k, (glyph, lab, cmd, en, sel) in enumerate(tools):
            def content(tag, x, yy, w, h, color, glyph=glyph, lab=lab):
                p.text(x + w / 2, yy + 27, glyph, 20, color, family="sym", anchor="center", tags=("ui", tag))
                p.text(x + w / 2, yy + 56, lab, 12.5, color, anchor="center", tags=("ui", tag))
            p.button(px + k * (bw + 8), y, bw, 76, cmd=cmd, r=18, enabled=en, selected=sel, content=content)
        y += 76 + 16

        counts = g.digit_counts()
        nw = (PW - 16) / 3
        nh = max(56, min(86, (by + S - y - 110 - 16) / 3))
        for k in range(9):
            d = k + 1
            left = max(0, 9 - counts[d])

            def content(tag, x, yy, w, h, color, d=d, left=left):
                tg = ("ui", tag)
                c = color if not g.notes_mode else t["muted"]
                p.text(x + w / 2, yy + h / 2 - 7, str(d), nh * (0.32 if g.notes_mode else 0.42), c, family="num",
                       anchor="center", tags=tg)
                p.text(x + w / 2, yy + h - 14, f"剩 {left}" if left else "完成", 11.5, t["muted"], anchor="center", tags=tg)

            p.button(px + k % 3 * (nw + 8), y + k // 3 * (nh + 8), nw, nh, cmd=lambda d=d: a.input(d), r=18,
                     enabled=g.playable and left > 0, content=content, kind="secondary")
        y += 3 * nh + 16 + 20
        info = analysis(g)
        p.text(px, y, f"本題：挖空 {info['holes']} 格・中階技巧 {info['mid']} 次・高級技巧 {info['adv']} 次",
               12.5, t["ink"], width=PW)
        p.text(px, y + 22, f"{DIFFS[g.diff]['label']}的分級依據：{DIFFS[g.diff]['rule']}", 12.5, t["muted"], width=PW)
        p.text(px, y + 64, "方向鍵移動・1–9 填入・Delete 清除・N 筆記・Ctrl+Z 上一步・Esc 暫停", 12, t["muted"], width=PW)

    def saved_text(self):
        g = self.app.game
        return "已自動存檔 " + dt.datetime.fromtimestamp(g.saved_at).strftime("%H:%M:%S")

    def update_timer(self):
        g = self.app.game
        cv = self.app.cv
        cv.itemconfigure("timer", text=fmt_time(g.elapsed))
        cv.itemconfigure("pausetime", text=fmt_time(g.elapsed))
        cv.itemconfigure("saved", text=self.saved_text())

    def draw_board(self, x0, y0, S):
        p, t, g = self.p, self.t, self.app.game
        p.shadow(x0, y0, x0 + S, y0 + S, 24, 1.1)
        p.rrect(x0, y0, x0 + S, y0 + S, 24, t["board"])
        pad, gp = 8, 7
        B = (S - 2 * pad - 2 * gp) / 3
        C = B / 3
        self.geo = (x0 + pad, y0 + pad, B, C, gp)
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
        if g.paused:
            return
        sel = g.selected
        sel_val = g.values[sel] if sel >= 0 else 0
        hinted = set(g.hinted)
        for i in range(81):
            r, c = divmod(i, 9)
            x = x0 + pad + c // 3 * (B + gp) + c % 3 * C
            y = y0 + pad + r // 3 * (B + gp) + r % 3 * C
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
            if fill:
                p.rrect(x + 3.5, y + 3.5, x + C - 3.5, y + C - 3.5, min(12, C * 0.24), fill)
            if v:
                col = t["error"] if wrong else t["hint"] if i in hinted else t["ink"] if g.is_given(i) else t["accent"]
                p.text(x + C / 2, y + C / 2 + 1, str(v), C * 0.5, col, "bold" if g.is_given(i) else "normal",
                       family="num", anchor="center")
            elif g.notes[i]:
                for d in range(1, 10):
                    if g.notes[i] >> d & 1:
                        nx = x + ((d - 1) % 3 + 0.5) * C / 3
                        ny = y + ((d - 1) // 3 + 0.5) * C / 3
                        p.text(nx, ny, str(d), C * 0.22, t["accent"] if d == sel_val else t["muted"],
                               "bold" if d == sel_val else "normal", family="num", anchor="center")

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
        band = 128
        chh = band + 28 + 80 + 44 + 78 + 34 + rows * 32 + 30 + 28 + 48 + 30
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
        p.text(x + 32, y + 26, "完成！", 34, t["accent_ink"], "bold")
        if g.mode == "daily":
            d = dt.date.fromisoformat(g.date)
            sub = f"★ 本日題目・{d.month}月{d.day}日・{DIFFS[g.diff]['label']}"
        else:
            sub = f"自由對局・{DIFFS[g.diff]['label']}"
        p.text(x + 32, y + 82, sub, 15, mix(t["accent_ink"], t["accent"], 0.15))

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

    # ---- 輸入
    def on_click(self, x, y):
        g = self.app.game
        if not self.geo or not g.playable:
            return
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
        if c is not None and r is not None:
            g.select(r * 9 + c)
            self.app.redraw()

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
        elif ctrl and ks.lower() == "z":
            a.undo()
        elif ks in ("Up", "Down", "Left", "Right"):
            if g.playable:
                g.move(*{"Up": (-1, 0), "Down": (1, 0), "Left": (0, -1), "Right": (0, 1)}[ks])
                a.redraw()
        elif e.char and e.char in "123456789" and not ctrl:
            a.input(int(e.char))
        elif ks.startswith("KP_") and ks[3:].isdigit() and ks[3:] != "0":
            a.input(int(ks[3:]))
        elif ks in ("Delete", "BackSpace", "KP_Delete"):
            a.erase()
        elif ks in ("n", "N") and not ctrl:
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
        W, H = a.size
        CW = min(W - 80, 1120)
        x0 = (W - CW) / 2
        self.back_button(x0, lambda: a.show("home"))
        p.text(x0 + 112, 49, "紀錄", 24, weight="bold", anchor="w")
        sx = x0 + CW - 252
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
        if e.keysym == "Escape":
            self.app.show("home")
        elif e.keysym in ("Down", "Next"):
            self.on_wheel(-1)
        elif e.keysym in ("Up", "Prior"):
            self.on_wheel(1)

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

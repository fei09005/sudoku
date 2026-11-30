"""在 Canvas 上畫扁平風格元件：圓角矩形、圓角按鈕、標籤、背景花紋。

所有座標都用「設計像素」（以 96 DPI 為準），由 Painter 乘上縮放倍率 k，
所以在 125%、150% 縮放的螢幕上也一樣清楚、比例一樣。
"""
from __future__ import annotations

import math
import random
import tkinter.font as tkfont

FAMILIES = {
    "ui": ("Microsoft JhengHei UI", "Microsoft JhengHei", "PingFang TC", "Noto Sans TC", "Arial"),
    "num": ("Bahnschrift", "Segoe UI", "Arial"),
    "sym": ("Segoe UI Emoji", "Segoe UI Symbol", "Arial"),
}


def mix(c1: str, c2: str, t: float) -> str:
    """把顏色 c1 往 c2 混 t（0..1）。"""
    a = [int(c1[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(c2[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * t):02x}" for x, y in zip(a, b))


def fmt_time(sec) -> str:
    sec = int(sec)
    h, m, s = sec // 3600, sec // 60 % 60, sec % 60
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"


def fmt_long(sec) -> str:
    sec = int(sec)
    h, m = sec // 3600, sec // 60 % 60
    return f"{h} 小時 {m} 分" if h else f"{m} 分"


class Painter:
    def __init__(self, canvas, k: float):
        self.cv = canvas
        self.k = k
        self.t: dict = {}
        self._fonts: dict = {}
        self._families: dict = {}
        self._n = 0
        avail = set(tkfont.families(canvas))
        for key, names in FAMILIES.items():
            self._families[key] = next((n for n in names if n in avail), names[-1])

    # ------------------------------------------------------------ 基本
    def font(self, size: float, weight: str = "normal", family: str = "ui"):
        key = (family, size, weight)
        if key not in self._fonts:
            self._fonts[key] = tkfont.Font(family=self._families[family], size=-max(1, round(size * self.k)), weight=weight)
        return self._fonts[key]

    def measure(self, text: str, size: float, weight="normal", family="ui") -> float:
        return self.font(size, weight, family).measure(text) / self.k

    def _xy(self, *v):
        return [x * self.k for x in v]

    def new_tag(self) -> str:
        self._n += 1
        return f"w{self._n}"

    def rrect(self, x1, y1, x2, y2, r, fill, outline="", width=1, tags="ui"):
        r = max(0, min(r, (x2 - x1) / 2, (y2 - y1) / 2))
        if r < 1:
            return self.cv.create_rectangle(*self._xy(x1, y1, x2, y2), fill=fill, outline=outline,
                                            width=width * self.k if outline else 0, tags=tags)
        pts = [x1 + r, y1, x1 + r, y1, x2 - r, y1, x2 - r, y1, x2, y1, x2, y1 + r, x2, y1 + r,
               x2, y2 - r, x2, y2 - r, x2, y2, x2 - r, y2, x2 - r, y2, x1 + r, y2, x1 + r, y2,
               x1, y2, x1, y2 - r, x1, y2 - r, x1, y1 + r, x1, y1 + r, x1, y1]
        return self.cv.create_polygon(*self._xy(*pts), smooth=True, fill=fill, outline=outline,
                                      width=width * self.k if outline else 0, tags=tags)

    def rect(self, x1, y1, x2, y2, fill, tags="ui"):
        return self.cv.create_rectangle(*self._xy(x1, y1, x2, y2), fill=fill, width=0, tags=tags)

    def oval(self, x1, y1, x2, y2, fill, outline="", width=1, tags="ui"):
        return self.cv.create_oval(*self._xy(x1, y1, x2, y2), fill=fill, outline=outline,
                                   width=width * self.k if outline else 0, tags=tags)

    def line(self, *pts, fill, width=1, tags="ui", smooth=False):
        return self.cv.create_line(*self._xy(*pts), fill=fill, width=width * self.k, tags=tags,
                                   smooth=smooth, capstyle="round")

    def text(self, x, y, text, size=14, color=None, weight="normal", family="ui", anchor="nw",
             width=None, tags="ui", justify="left"):
        return self.cv.create_text(*self._xy(x, y), text=text, fill=color or self.t["ink"],
                                   font=self.font(size, weight, family), anchor=anchor,
                                   width=width * self.k if width else 0, tags=tags, justify=justify)

    # ------------------------------------------------------------ 卡片與陰影
    def shadow(self, x1, y1, x2, y2, r, lift=1.0, tags="ui", base=None):
        """用三層由淡到深的圓角矩形疊出柔和的落影（Tk 沒有模糊效果）。
        base 是陰影底下的顏色：畫在卡片裡的按鈕要傳卡片色，陰影才不會變成色塊。"""
        t = self.t
        base = base or t["bg"]
        for spread, dy, a in ((3.5, 4.5, 0.22), (2, 3, 0.42), (0.8, 1.6, 0.7)):
            self.rrect(x1 - spread, y1 - spread + dy, x2 + spread, y2 + spread + dy, r + spread,
                       mix(base, t["shadow"], min(1, a * lift)), tags=tags)

    def card(self, x1, y1, x2, y2, r=20, fill=None, lift=1.0, tags="ui"):
        t = self.t
        self.shadow(x1, y1, x2, y2, r, lift, tags=tags)
        return self.rrect(x1, y1, x2, y2, r, fill or t["surface"], t["edge"], 1, tags=tags)

    # ------------------------------------------------------------ 按鈕
    def button(self, x, y, w, h, text="", cmd=None, kind="secondary", r=None, size=15, weight="normal",
               family="ui", enabled=True, under=None, content=None, selected=False, shadow=None):
        """畫一個圓角按鈕。kind：primary / secondary / ghost / chip / danger / card。
        content(tag, x, y, w, h) 可以自己畫按鈕內容；整顆按鈕一起 hover、一起點擊。"""
        t = self.t
        tag = self.new_tag()
        r = h / 2 if r is None else r
        styles = {
            "primary": (t["accent"], mix(t["accent"], t["surface"], 0.14), "", t["accent_ink"]),
            "secondary": (t["surface"], t["hover"], t["edge"], t["ink"]),
            "ghost": (under or t["bg"], t["hover"], "", t["ink"]),
            "chip": (t["surface"], t["hover"], t["edge"], t["muted"]),
            "danger": (t["error"], mix(t["error"], t["surface"], 0.14), "", "#ffffff"),
            "card": (t["surface"], t["hover"], t["edge"], t["ink"]),
        }
        fill, hover, outline, color = styles[kind]
        if shadow is None:
            shadow = kind in ("primary", "secondary", "card", "danger")
        if selected:
            fill, hover, outline, color = t["accent_soft"], t["accent_soft"], t["accent"], t["accent"]
            shadow = False
        if not enabled:
            fill, hover, outline, color = (t["peer"], t["peer"], "", t["muted"])
            shadow = False
        if shadow:
            self.shadow(x, y, x + w, y + h, r, 0.5 if kind != "card" else 1.0, tags=("ui", tag), base=under)
        bg = self.rrect(x, y, x + w, y + h, r, fill, outline, 1.5 if selected else 1, tags=("ui", tag))
        if content:
            content(tag, x, y, w, h, color)
        elif text:
            self.text(x + w / 2, y + h / 2, text, size, color, weight, family, anchor="center", tags=("ui", tag))
        if enabled and cmd:
            cv = self.cv
            cv.tag_bind(tag, "<Enter>", lambda e: (cv.itemconfigure(bg, fill=hover), cv.configure(cursor="hand2")))
            cv.tag_bind(tag, "<Leave>", lambda e: (cv.itemconfigure(bg, fill=fill), cv.configure(cursor="")))
            cv.tag_bind(tag, "<ButtonRelease-1>", lambda e: cmd())
        return tag

    def chip(self, x, y, text, fg=None, bg=None, size=12.5, pad=10, h=24):
        w = self.measure(text, size, "bold") + pad * 2
        self.rrect(x, y, x + w, y + h, h / 2, bg or self.t["accent_soft"])
        self.text(x + w / 2, y + h / 2, text, size, fg or self.t["accent"], "bold", anchor="center")
        return w

    def palette_icon(self, cx, cy, s, color, tags="ui"):
        """調色盤圖示（🎨 的扁平版）。"""
        self.oval(cx - s, cy - s, cx + s, cy + s, "", color, 1.6, tags=tags)
        for ang in (200, 260, 320):
            a = math.radians(ang)
            px, py = cx + math.cos(a) * s * 0.5, cy + math.sin(a) * s * 0.5
            self.oval(px - s * 0.17, py - s * 0.17, px + s * 0.17, py + s * 0.17, color, tags=tags)
        self.oval(cx + s * 0.25, cy + s * 0.25, cx + s * 0.6, cy + s * 0.6, color, tags=tags)

    # ------------------------------------------------------------ 背景花紋
    def background(self, W, H, theme=None, x0=0, y0=0, tags="bg"):
        t = theme or self.t
        self.rect(x0, y0, x0 + W, y0 + H, t["bg"], tags=tags)
        col, pat = t["pat"], t["pattern"]
        if pat == "grid":
            step = 28
            for x in range(0, int(W) + 1, step):
                self.line(x0 + x, y0, x0 + x, y0 + H, fill=col, tags=tags)
            for y in range(0, int(H) + 1, step):
                self.line(x0, y0 + y, x0 + W, y0 + y, fill=col, tags=tags)
        elif pat == "dots":
            step = 22
            for x in range(step // 2, int(W), step):
                for y in range(step // 2, int(H), step):
                    self.oval(x0 + x - 1.4, y0 + y - 1.4, x0 + x + 1.4, y0 + y + 1.4, col, tags=tags)
        elif pat == "diag":
            step = 20
            for s in range(-int(H), int(W), step):
                self.line(x0 + max(s, 0), y0 + max(-s, 0), x0 + min(s + H, W), y0 + min(H, W - s),
                          fill=col, width=1.4, tags=tags)
        elif pat == "petals":
            rng = random.Random(7)
            for _ in range(int(W * H / 5200)):
                x, y = rng.uniform(0, W - 10), rng.uniform(0, H - 8)
                w, h = rng.uniform(6, 11), rng.uniform(4, 7)
                self.oval(x0 + x, y0 + y, x0 + x + w, y0 + y + h, col, tags=tags)
        elif pat == "wood":
            rng = random.Random(3)
            for y in range(6, int(H), 16):
                phase, amp = rng.uniform(0, 6.28), rng.uniform(1.5, 4)
                pts = []
                for x in range(0, int(W) + 60, 60):
                    pts += [x0 + min(x, W), y0 + y + math.sin(x / 140 + phase) * amp]
                self.line(*pts, fill=col, width=1.6, smooth=True, tags=tags)

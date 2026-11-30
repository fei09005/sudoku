"""在 Canvas 上畫扁平風格元件：圓角矩形、圓角按鈕、標籤、背景花紋。

所有座標都用「設計像素」（以 96 DPI 為準），由 Painter 乘上縮放倍率 k，
所以在 125%、150% 縮放的螢幕上也一樣清楚、比例一樣。
"""
from __future__ import annotations

import math
import random
import tkinter as tk
import tkinter.font as tkfont

FAMILIES = {
    "ui": ("Microsoft JhengHei UI", "Microsoft JhengHei", "PingFang TC", "Noto Sans TC", "Arial"),
    "num": ("Bahnschrift", "Segoe UI", "Arial"),
    "sym": ("Segoe UI Emoji", "Segoe UI Symbol", "Arial"),
    # 單色符號（↩ ⌫ ✎ ✦ ⏸ ▶）：Segoe UI Symbol 直接有這些字，
    # 用 Emoji 字型會走字型替代，「⌫」一個字就要 3 ms 以上
    "glyph": ("Segoe UI Symbol", "Segoe UI", "Arial"),
}
TILED = ("grid", "dots", "diag")  # 用平鋪圖片畫的背景花紋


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
        # 按鈕：只在共用標籤 "btn" 上綁一次事件，再用 tag → 按鈕資料 對照表分派。
        # （以前每顆按鈕每次重畫都 tag_bind 一次，Tcl 指令與綁定會一直累積。）
        self._btns: dict = {}
        self._hot = None  # 滑鼠目前停在哪顆按鈕上
        for seq, fn in (("<Enter>", self._on_enter), ("<Leave>", self._on_leave),
                        ("<ButtonRelease-1>", self._on_release), ("<ButtonRelease-3>", self._on_alt_release)):
            canvas.tag_bind("btn", seq, fn)
        self._tiles: dict = {}  # (主題, 倍率) → 背景花紋的小圖塊
        self._bg_images: dict = {}  # tags → 目前背景用的大圖（要留參考，否則圖會被回收）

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
        if len(self._btns) > 400:  # 保險：清掉已經不在畫布上的按鈕
            self.prune()
        return f"w{self._n}"

    def begin(self):
        """每次整個重畫前呼叫：清掉舊按鈕的對照資料、還原游標。"""
        self._hot = None
        self.cv.configure(cursor="")
        self.prune()

    def prune(self):
        cv = self.cv
        for tag in [t for t in self._btns if not cv.find_withtag(t)]:
            del self._btns[tag]
        if self._hot not in self._btns:
            self._hot = None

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
               family="ui", enabled=True, under=None, content=None, selected=False, shadow=None,
               alt=None, layer=None):
        """畫一個圓角按鈕。kind：primary / secondary / ghost / chip / danger / card。
        content(tag, x, y, w, h, color) 可以自己畫按鈕內容；整顆按鈕一起 hover、一起點擊。
        alt：右鍵或 Shift+點擊時執行的替代動作（例如數字鍵改寫筆記）。
        layer：額外的標籤，讓畫面可以只刪掉、重畫某一層（局部重畫）。"""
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
        tags = ("ui", tag) if not layer else ("ui", layer, tag)
        if shadow:
            self.shadow(x, y, x + w, y + h, r, 0.5 if kind != "card" else 1.0, tags=tags, base=under)
        bg = self.rrect(x, y, x + w, y + h, r, fill, outline, 1.5 if selected else 1, tags=tags)
        if content:
            content(tag, x, y, w, h, color)
        elif text:
            self.text(x + w / 2, y + h / 2, text, size, color, weight, family, anchor="center", tags=tags)
        if layer:  # content 回呼畫的東西也要加上圖層標籤
            self.cv.addtag_withtag(layer, tag)
        if enabled and (cmd or alt):
            self._btns[tag] = (bg, fill, hover, cmd, alt)
            self.cv.addtag_withtag("btn", tag)
        return tag

    # ---- 共用的按鈕事件
    def _current_button(self):
        cur = self.cv.find_withtag("current")
        if cur:
            for tg in self.cv.gettags(cur[0]):
                if tg in self._btns:
                    return tg
        return None

    def _pointer_on(self, tag, e) -> bool:
        """放開滑鼠時游標還在這顆按鈕上才算點擊（按下後拖出按鈕外放開＝取消）。"""
        cv = self.cv
        x, y = cv.canvasx(e.x), cv.canvasy(e.y)
        return any(tag in cv.gettags(i) for i in cv.find_overlapping(x, y, x, y))

    def _on_enter(self, e):
        tag = self._current_button()
        if tag:
            self._hot = tag
            self.cv.itemconfigure(self._btns[tag][0], fill=self._btns[tag][2])
            self.cv.configure(cursor="hand2")

    def _on_leave(self, e):
        tag, self._hot = self._hot, None
        if tag in self._btns:
            self.cv.itemconfigure(self._btns[tag][0], fill=self._btns[tag][1])
        self.cv.configure(cursor="")

    def _on_release(self, e):
        tag = self._current_button()
        if not tag or not self._pointer_on(tag, e):
            return
        _, _, _, cmd, alt = self._btns[tag]
        fn = alt if (e.state & 0x1) and alt else cmd  # Shift+點擊＝替代動作
        if fn:
            fn()

    def _on_alt_release(self, e):
        tag = self._current_button()
        if tag and self._pointer_on(tag, e) and self._btns[tag][4]:
            self._btns[tag][4]()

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
        if pat in TILED:
            # 規則花紋：先算一小塊圖，再讓 Tk 平鋪成整張圖，畫布上只有一個圖片物件。
            # 以前「點點」有兩千多個圓形，每次整個重畫都要重繪它們（多花 30–50 ms）。
            tile = self.tile(t)
            w, h = math.ceil(W * self.k), math.ceil(H * self.k)
            img = tk.PhotoImage(master=self.cv, width=w, height=h)
            img.tk.call(img, "copy", tile, "-to", 0, 0, w, h)
            self._bg_images[tags] = img
            self.cv.create_image(x0 * self.k, y0 * self.k, image=img, anchor="nw", tags=tags)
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

    def tile(self, t):
        """回傳一塊可無縫平鋪的花紋圖（實際像素，含抗鋸齒），依主題與倍率快取。"""
        key = (t["id"], t["pattern"], t["bg"], t["pat"], self.k)
        if key in self._tiles:
            return self._tiles[key]
        step = {"grid": 28, "dots": 22, "diag": 20}[t["pattern"]]
        n = max(4, round(step * self.k))
        cov = tile_coverage(t["pattern"], n, self.k)
        cols = {}
        rows = []
        for j in range(n):
            row = []
            for i in range(n):
                c = round(cov[j][i] * 32)  # 32 階就夠細，也減少混色次數
                if c not in cols:
                    cols[c] = mix(t["bg"], t["pat"], c / 32)
                row.append(cols[c])
            rows.append("{" + " ".join(row) + "}")
        img = tk.PhotoImage(master=self.cv, width=n, height=n)
        img.put(" ".join(rows), to=(0, 0))
        self._tiles[key] = img
        return img


def tile_coverage(pat: str, n: int, k: float) -> list:
    """花紋在 n×n 像素圖塊裡每個像素的覆蓋率（0..1）。
    grid：左、上邊各一條細線；dots：中央一個小圓點；diag：一條 45° 斜線。"""
    if pat == "grid":
        lw = max(1, round(k))
        return [[1.0 if (i < lw or j < lw) else 0.0 for i in range(n)] for j in range(n)]
    ss = 4  # 每個像素取 4×4 個樣本做抗鋸齒
    offs = [(a + 0.5) / ss for a in range(ss)]
    r2 = (1.4 * k) ** 2
    half = 0.7 * k * math.sqrt(2)  # 斜線半寬換算成 x − y 方向的距離
    out = []
    for j in range(n):
        row = []
        for i in range(n):
            hit = 0
            for oy in offs:
                for ox in offs:
                    x, y = i + ox, j + oy
                    if pat == "dots":
                        hit += (x - n / 2) ** 2 + (y - n / 2) ** 2 <= r2
                    else:
                        d = (x - y) % n
                        hit += min(d, n - d) <= half
            row.append(hit / (ss * ss))
        out.append(row)
    return out

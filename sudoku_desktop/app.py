"""主視窗：切換畫面、計時、自動存檔、處理遊戲操作。"""
from __future__ import annotations

import time
import tkinter as tk

from engine import DIFFS
from game import Game
from puzzles import Supply, daily_puzzle, today_key
from records import Records
from screens import GameScreen, HomeScreen, RecordsScreen, analysis
from storage import DATA_DIR, RESOURCE_DIR, Store
from themes import DEFAULT_THEME, THEME_BY_ID
from ui import Painter, fmt_time

MODES = ("normal", "daily")


class App:
    def __init__(self, data_dir=DATA_DIR, background_generation=True):
        self.root = tk.Tk()
        self.root.title("數獨")
        try:
            self.root.iconbitmap(default=str(RESOURCE_DIR / "assets" / "sudoku.ico"))
        except tk.TclError:
            pass
        self.k = max(1.0, self.root.winfo_fpixels("1i") / 96)
        k = self.k
        self.root.minsize(int(1000 * k), int(700 * k))
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        w, h = min(int(1180 * k), sw - 60), min(int(820 * k), sh - 90)
        self.root.geometry(f"{w}x{h}+{(sw - w) // 2}+{max(0, (sh - h) // 2 - 20)}")
        self.cv = tk.Canvas(self.root, highlightthickness=0, bd=0)
        self.cv.pack(fill="both", expand=True)
        self.p = Painter(self.cv, k)
        self.size = (w / k, h / k)

        self.store = Store(data_dir)
        self.settings = self.store.load("settings", {}) or {}
        self.records = Records(self.store)
        self.supply = Supply(self.store)
        self.games = {m: Game.from_dict(self.store.load(f"game_{m}")) if self.store.load(f"game_{m}") else None
                      for m in MODES}
        self.active = self.settings.get("active", "normal")
        self.p.t = THEME_BY_ID.get(self.settings.get("theme"), THEME_BY_ID[DEFAULT_THEME])
        self.cv.configure(bg=self.p.t["bg"])

        self.screens = {"home": HomeScreen(self), "game": GameScreen(self), "records": RecordsScreen(self)}
        self.screen = None
        self.screen_name = ""
        self._redraw_job = None

        self.cv.bind("<Configure>", self._on_resize)
        self.cv.bind("<Button-1>", lambda e: self.screen.on_click(e.x / k, e.y / k))
        self.root.bind("<Key>", lambda e: self.screen.on_key(e))
        self.root.bind("<MouseWheel>", lambda e: self.screen.on_wheel(e.delta))
        self.root.protocol("WM_DELETE_WINDOW", self.close)

        self.retire_stale_daily()
        # 上次關閉時停在對局畫面：直接回到那一局（先暫停，按繼續才開始計時）
        g = self.game
        if self.settings.get("screen") == "game" and g and not g.done:
            g.paused = True
            self.show("game")
        else:
            self.show("home")
        self._last = time.monotonic()
        self._jobs = {"tick": self.root.after(200, self._tick), "poll": self.root.after(1000, self._poll)}
        if background_generation:
            self.supply.start()

    def run(self):
        self.root.mainloop()

    # ------------------------------------------------------------ 畫面
    @property
    def game(self) -> Game | None:
        return self.games.get(self.active)

    def show(self, name, **kw):
        if self.screen_name == "game" and name != "game" and self.game:
            self.save_game()
        if name == "game" and not self.game:
            name = "home"
        if name == "home":
            self.retire_stale_daily()
        self.screen_name = name
        self.settings["screen"] = name
        self.store.save("settings", self.settings)
        self.screen = self.screens[name]
        self.screen.enter(**kw)
        self.cv.configure(cursor="")
        self.redraw()

    def redraw(self, background=False):
        cv = self.cv
        if background or not cv.find_withtag("bg"):
            cv.delete("bg")
            self.p.background(*self.size)
        cv.delete("ui")
        self.screen.render()

    def _on_resize(self, e):
        size = (e.width / self.k, e.height / self.k)
        if size == self.size and self.cv.find_withtag("bg"):
            return
        self.size = size
        if self._redraw_job:
            self.root.after_cancel(self._redraw_job)
        self._redraw_job = self.root.after(40, lambda: self.redraw(background=True))

    def set_theme(self, tid):
        self.p.t = THEME_BY_ID[tid]
        self.settings["theme"] = tid
        self.store.save("settings", self.settings)
        self.cv.configure(bg=self.p.t["bg"])
        self.redraw(background=True)

    # ------------------------------------------------------------ 存檔
    def save_game(self, mode=None):
        mode = mode or self.active
        g = self.games.get(mode)
        if g is None:
            self.store.delete(f"game_{mode}")
            return
        g.saved_at = time.time()
        self.store.save(f"game_{mode}", g.to_dict())
        self.settings["active"] = self.active
        self.store.save("settings", self.settings)

    def retire_stale_daily(self):
        """過了日期還沒完成的每日挑戰：記為放棄並清掉。"""
        d = self.games.get("daily")
        if d and d.date != today_key():
            if not d.done and d.moves > 0:
                self.records.add(d, "quit")
            self.games["daily"] = None
            self.save_game("daily")

    # ------------------------------------------------------------ 開局
    def request_new(self, diff):
        n = self.games.get("normal")
        if n and not n.done and n.moves > 0:
            self.screens["home"].set_overlay(("confirm", diff))
        else:
            self.start_normal(diff)

    def start_normal(self, diff):
        old = self.games.get("normal")
        if old and not old.done and old.moves > 0:
            self.records.add(old, "quit")
        self.games["normal"] = Game.new("normal", self.supply.take(diff))
        self.active = "normal"
        self.save_game()
        self.show("game")

    def resume_normal(self):
        self.active = "normal"
        self.save_game()
        self.show("game")

    def start_daily(self):
        key = today_key()
        d = self.games.get("daily")
        if not d or d.date != key:
            self.games["daily"] = Game.new("daily", daily_puzzle(key), key)
        self.active = "daily"
        self.save_game()
        self.show("game")

    def go_home(self):
        self.show("home")

    # ------------------------------------------------------------ 遊戲操作
    def _after(self, changed):
        if changed:
            self.save_game()
        self.redraw()

    def input(self, d):
        g = self.game
        result = g.input(d)
        if result == "win":
            self.on_win()
        self._after(result is not None)

    def erase(self):
        self._after(self.game.erase())

    def undo(self):
        self._after(self.game.undo_last())

    def hint(self):
        result = self.game.hint()
        if result == "win":
            self.on_win()
        self._after(result is not None)

    def toggle_notes(self):
        g = self.game
        if g.playable:
            g.toggle_notes()
            self._after(True)

    def toggle_pause(self):
        g = self.game
        if self.screen_name != "game" or not g or g.done:
            return
        g.paused = not g.paused
        self._after(True)

    def on_win(self):
        g = self.game
        prev = self.records.best_time(g.diff)
        self.records.add(g, "win")
        record = prev is None or round(g.elapsed) < prev
        label = DIFFS[g.diff]["label"]
        if g.mode == "daily":
            cur, _ = self.records.streaks()
            note = f"完成今天的每日挑戰，已連續 {cur} 天。"
        else:
            note = ""
        if record:
            note += f"{'刷新' if prev is not None else '寫下'}「{label}」的最佳紀錄！"
        else:
            note += f"「{label}」最佳紀錄是 {fmt_time(prev)}。"
        self.screens["game"].win_info = {"note": note, "record": record, "analysis": analysis(g), "hidden": False}

    # ------------------------------------------------------------ 計時與背景工作
    def _tick(self):
        now = time.monotonic()
        dt = min(now - self._last, 1.0)
        self._last = now
        g = self.game
        if self.screen_name == "game" and g and g.playable:
            if self.root.state() == "iconic":  # 視窗縮小時自動暫停
                g.paused = True
                self._after(True)
            else:
                before = int(g.elapsed)
                g.elapsed += dt
                if int(g.elapsed) != before:  # 每秒存檔一次
                    self.save_game()
                    self.screens["game"].update_timer()
        self._jobs["tick"] = self.root.after(200, self._tick)

    def _poll(self):
        self.supply.poll()
        self._jobs["poll"] = self.root.after(1000, self._poll)

    def close(self):
        if self.game:
            self.save_game()
        self.supply.stop()
        for job in self._jobs.values():
            self.root.after_cancel(job)
        self.root.destroy()

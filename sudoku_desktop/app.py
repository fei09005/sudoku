"""主視窗：切換畫面、計時、自動存檔、處理遊戲操作。"""
from __future__ import annotations

import time
import tkinter as tk

from engine import DIFFS
from game import SAVE_VERSION, Game
from daily import daily_puzzle, today_key
from puzzles import Supply
from records import Records
from screens import GameScreen, HomeScreen, RecordsScreen, analysis
from storage import DATA_DIR, RESOURCE_DIR, Store
from themes import DEFAULT_THEME, THEME_BY_ID
from ui import Painter, fmt_time

MODES = ("normal", "daily")
TICK_MS = 200         # 計時器每 200ms 檢查一次
MAX_TICK_GAP = 2.0    # 兩次檢查相隔超過這麼久（電腦睡眠、休眠喚醒）就當作沒在玩，不計入時間
SAVE_INTERVAL = 0.8   # 計時存檔間隔（秒）；加上一次檢查的延遲，強制結束最多遺失 1 秒內的時間


def _settings_dict(obj):
    return obj if isinstance(obj, dict) else None


class App:
    # 計時用的時鐘；測試可以換成假時鐘
    clock = staticmethod(time.monotonic)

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
        self.settings = self.store.load("settings", {}, convert=_settings_dict) or {}
        self.records = Records(self.store)
        self.supply = Supply(self.store)
        self._saved = {}  # 每個存檔槽最後寫入的內容（不含 saved_at），用來避免沒變化時重複寫檔
        self.games = {m: self._load_game(m) for m in MODES}
        active = self.settings.get("active")
        self.active = active if active in MODES else "normal"
        theme = self.settings.get("theme")
        self.p.t = THEME_BY_ID.get(theme if isinstance(theme, str) else None, THEME_BY_ID[DEFAULT_THEME])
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

        self._last = self.clock()
        self._jobs = {}
        self.retire_stale_daily()
        # 舊格式（v1）的存檔：讀進來後立刻用新格式寫回去
        for m, g in self.games.items():
            if g is not None and getattr(g, "_from_version", SAVE_VERSION) < SAVE_VERSION:
                self.save_game(m, force=True)
        # 上次關閉時停在對局畫面：直接回到那一局（先暫停，按繼續才開始計時）
        g = self.game
        if self.settings.get("screen") == "game" and g and not g.done:
            g.paused = True
            self.show("game")
        else:
            self.show("home")
        self._last = self.clock()
        self._jobs = {"tick": self.root.after(TICK_MS, self._tick), "poll": self.root.after(1000, self._poll)}
        if background_generation:
            self.supply.start()

    def run(self):
        self.root.mainloop()

    # ------------------------------------------------------------ 畫面
    @property
    def game(self) -> Game | None:
        return self.games.get(self.active)

    def show(self, name, **kw):
        # 先把到現在為止的時間記上（離開對局時），或重設計時起點（進入對局時）
        self._advance_clock()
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
    def _load_game(self, mode):
        """讀取存檔槽；檔案損毀或內容不合法時由 Store 改讀備份，全都不行就當作沒有這一局。"""
        g = self.store.load(f"game_{mode}", None, convert=Game.from_dict)
        if g is not None:
            d = g.to_dict()
            d.pop("saved_at", None)
            self._saved[mode] = d
        return g

    def save_game(self, mode=None, force=False, durable=None) -> bool:
        """存檔；內容（不含 saved_at）跟上次寫入的一樣就不寫。回傳是否真的寫入了遊戲存檔。"""
        mode = mode or self.active
        g = self.games.get(mode)
        if g is None:
            self.store.delete(f"game_{mode}")
            self._saved.pop(mode, None)
            return False
        d = g.to_dict()
        d.pop("saved_at", None)
        wrote = False
        if force or d != self._saved.get(mode):
            now = time.time()
            if self.store.save(f"game_{mode}", dict(d, saved_at=now), durable=durable):
                g.saved_at = now
                self._saved[mode] = d
                wrote = True
        self.settings["active"] = self.active
        self.store.save("settings", self.settings)  # 設定沒變時 Store 不會重寫
        return wrote

    def _dirty(self, mode=None) -> bool:
        """跟最後一次存檔相比，有沒有不經過 App 操作的變化（例如方向鍵或滑鼠改了選取格）。"""
        mode = mode or self.active
        g, s = self.games.get(mode), self._saved.get(mode)
        if g is None:
            return False
        if s is None:
            return True
        return ((g.selected, g.notes_mode, g.paused, g.done)
                != (s.get("selected"), s.get("notes_mode"), s.get("paused"), s.get("done")))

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
    def _before(self):
        """每個操作前先把計時補到這一刻，讓存檔與勝利紀錄的時間精確。"""
        self._advance_clock()

    def _after(self, changed):
        if changed:
            self.save_game()
        self.redraw()

    def input(self, d, as_note=None):
        """填入數字；as_note=True／False 可不切換筆記模式直接寫筆記或填數字。"""
        self._before()
        g = self.game
        result = g.input(d, as_note)
        if result == "win":
            self.on_win()
        self._after(result is not None)

    def erase(self):
        self._before()
        self._after(self.game.erase())

    def undo(self):
        self._before()
        self._after(self.game.undo_last())

    def hint(self):
        self._before()
        result = self.game.hint()
        if result == "win":
            self.on_win()
        self._after(result is not None)

    def toggle_notes(self):
        self._before()
        g = self.game
        if g.playable:
            g.toggle_notes()
            self._after(True)

    def toggle_pause(self):
        g = self.game
        if self.screen_name != "game" or not g or g.done:
            return
        # 暫停前把時間記到這一刻；繼續時重設起點，暫停期間不計時
        self._advance_clock()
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
    def _playing(self) -> bool:
        g = self.game
        return self.screen_name == "game" and g is not None and g.playable

    def _advance_clock(self) -> float:
        """把上次檢查到現在的時間加進 elapsed（只在對局畫面且可操作時）；回傳加了幾秒。

        相隔超過 MAX_TICK_GAP 視為電腦睡眠喚醒或程式被卡住，這段時間不計入；
        時鐘倒退（理論上 monotonic 不會）也不計入。不論有沒有計入都會重設起點。
        """
        now = self.clock()
        dt = now - self._last
        self._last = now
        if not self._playing() or not 0 < dt <= MAX_TICK_GAP:
            return 0.0
        self.game.elapsed += dt
        return dt

    def _tick(self):
        try:
            self._tick_once()
        finally:
            # 就算這一輪出錯也要排下一輪，不然計時與自動存檔會整個停掉
            job = self._jobs.get("tick")
            if job:
                self.root.after_cancel(job)
            self._jobs["tick"] = self.root.after(TICK_MS, self._tick)

    def _tick_once(self):
        g = self.game
        if not self._playing():
            self._advance_clock()  # 不計時，只重設起點
            return
        if self.root.state() == "iconic":  # 視窗縮小時自動暫停（縮小的這一段不計時）
            self._last = self.clock()
            g.paused = True
            self._after(True)
            return
        before = int(g.elapsed)
        self._advance_clock()
        saved = self._saved.get(self.active) or {}
        # 距離上次寫入的遊戲時間超過 SAVE_INTERVAL，或選取格等狀態變了，就存檔
        if g.elapsed - saved.get("elapsed", float("-inf")) >= SAVE_INTERVAL or self._dirty():
            self.save_game()
        if int(g.elapsed) != before:  # 跨過整數秒才更新畫面上的計時
            self.screens["game"].update_timer()

    def _poll(self):
        self.supply.poll()
        self._jobs["poll"] = self.root.after(1000, self._poll)

    def close(self):
        self._advance_clock()
        if self.game:
            self.save_game(durable=True)  # 正常關閉時確實寫到磁碟（fsync）
        self.supply.stop()
        for job in self._jobs.values():
            self.root.after_cancel(job)
        self.root.destroy()

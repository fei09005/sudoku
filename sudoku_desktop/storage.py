"""JSON 存檔：寫入暫存檔再整檔替換，避免每秒存檔時遇到關機而寫壞檔案。

每個名稱最多對應四個檔案（以 game_normal 為例）：
- game_normal.json     目前的存檔
- game_normal.tmp      寫入中的暫存檔；寫完才換成正式檔
- game_normal.bak      上一份成功寫入的存檔（正式檔讀不了時回退用）
- game_normal.corrupt  讀取失敗的正式檔會被移到這裡保留，免得下次存檔把它轉成 .bak
讀取順序：.json → .tmp（替換到一半被中斷時它才是最新的完整檔）→ .bak。
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

if getattr(sys, "frozen", False):
    # 打包成 exe 時，程式檔解壓在暫存資料夾，存檔改放使用者的 AppData，關掉再開也留得住
    DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "SudokuTW"
else:
    DATA_DIR = Path(__file__).resolve().parent / "data"

# 圖示等隨程式附帶的檔案：exe 執行時在 PyInstaller 的解壓目錄（sys._MEIPASS）
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))

_REPLACE_TRIES = 3  # Windows 上防毒或索引服務偶爾短暫鎖住檔案，替換失敗時稍等重試


def _replace(src: Path, dst: Path):
    for k in range(_REPLACE_TRIES):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if k == _REPLACE_TRIES - 1:
                raise
            time.sleep(0.01)


class Store:
    def __init__(self, folder: Path = DATA_DIR, durable: bool = False):
        self.folder = Path(folder)
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass  # 資料夾建不起來時照樣能玩，只是存不了檔（save 會回傳 False）
        # durable=True 時每次寫入都 fsync（防停電）；強制結束行程不需要它，資料已在系統快取裡
        self.durable = durable
        self._written: dict[str, str] = {}  # 每個名稱最後一次寫入的內容，內容沒變就不重寫
        self.writes = 0                     # 實際寫入磁碟的次數（測試與量測用）
        self.recovered: list[str] = []      # 本次執行中從 .tmp/.bak 救回的名稱

    def _path(self, name: str, ext: str = ".json") -> Path:
        return self.folder / f"{name}{ext}"

    def load(self, name: str, default=None, convert=None):
        """讀取存檔。正式檔不存在、JSON 損毀，或 convert 判定內容不合法時，依序改讀 .tmp、.bak。

        convert(obj) 會把讀到的 JSON 轉成需要的物件；回傳 None 或丟例外都視為不合法。
        有給 convert 時回傳 convert 的結果，否則回傳 JSON 物件本身。
        """
        main = self._path(name)
        main_bad = False
        for ext in (".json", ".tmp", ".bak"):
            path = self._path(name, ext)
            try:
                # utf-8-sig：使用者用記事本另存過的檔案開頭會有 BOM
                with open(path, encoding="utf-8-sig") as f:
                    obj = json.load(f)
                if convert is not None:
                    obj = convert(obj)
                    if obj is None:
                        raise ValueError("內容不合法")
            except FileNotFoundError:
                continue
            except (OSError, ValueError, TypeError, KeyError, IndexError, AttributeError, RecursionError):
                if ext == ".json":
                    main_bad = True
                continue
            if main_bad:
                self._quarantine(main)
            if ext != ".json":
                self.recovered.append(name)
            return obj
        if main_bad:
            self._quarantine(main)
        return default

    def _quarantine(self, path: Path):
        """把讀不了的正式檔移開保留；否則下次存檔會把它轉成 .bak，蓋掉還能用的備份。"""
        try:
            _replace(path, path.with_suffix(".corrupt"))
        except OSError:
            pass

    def save(self, name: str, obj, durable: bool | None = None) -> bool:
        try:
            text = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        except (TypeError, ValueError):
            return False
        path = self._path(name)
        if self._written.get(name) == text and path.exists():
            return True  # 內容跟上次寫的一樣：不必再寫一次
        tmp, bak = path.with_suffix(".tmp"), path.with_suffix(".bak")
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                f.write(text)
                if self.durable if durable is None else durable:
                    f.flush()
                    os.fsync(f.fileno())
            if path.exists():
                try:
                    _replace(path, bak)  # 舊的正式檔變成備份
                except OSError:
                    pass  # 備份失敗也要把新資料寫進去
            _replace(tmp, path)
        except OSError:
            return False
        self._written[name] = text
        self.writes += 1
        return True

    def delete(self, name: str):
        # 備份也要刪，不然讀取時會從 .bak 把刪掉的存檔救回來
        for ext in (".json", ".tmp", ".bak"):
            try:
                self._path(name, ext).unlink()
            except OSError:
                pass
        self._written.pop(name, None)

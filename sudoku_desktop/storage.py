"""JSON 存檔：寫入暫存檔再整檔替換，避免每秒存檔時遇到關機而寫壞檔案。"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

if getattr(sys, "frozen", False):
    # 打包成 exe 時，程式檔解壓在暫存資料夾，存檔改放使用者的 AppData，關掉再開也留得住
    DATA_DIR = Path(os.environ.get("APPDATA") or Path.home()) / "SudokuTW"
else:
    DATA_DIR = Path(__file__).resolve().parent / "data"

# 圖示等隨程式附帶的檔案：exe 執行時在 PyInstaller 的解壓目錄（sys._MEIPASS）
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))


class Store:
    def __init__(self, folder: Path = DATA_DIR):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

    def _path(self, name: str) -> Path:
        return self.folder / f"{name}.json"

    def load(self, name: str, default=None):
        try:
            with open(self._path(name), encoding="utf-8") as f:
                return json.load(f)
        except (OSError, ValueError):
            return default

    def save(self, name: str, obj) -> bool:
        path = self._path(name)
        tmp = path.with_suffix(".tmp")
        try:
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
            os.replace(tmp, path)
            return True
        except OSError:
            return False

    def delete(self, name: str):
        try:
            self._path(name).unlink()
        except OSError:
            pass

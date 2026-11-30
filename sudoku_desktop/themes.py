"""背景主題。每個主題是一組顏色，加上背景花紋樣式（pattern）。

board：宮與宮之間的間隙色（等於粗框線）；grid：宮內細格線；
shadow：卡片陰影色；edge：卡片的柔和邊框。
深色主題的 board / grid 刻意調亮，讓九宮格線在暗底上也清楚。
高亮層次：mark（選取格）＞ same（相同數字）＞ peer（同行／列／宮），
每一層與下一層都要看得出差別；sel_ink 是選取格上玩家自己填的數字顏色（對 mark 的對比 ≥ 4.5）。
"""

THEMES = [
    {
        "id": "sky", "name": "晴空", "pattern": "grid", "dark": False,
        "bg": "#eef2f8", "pat": "#e2e8f2", "scrim": "#e3e8f1",
        "surface": "#ffffff", "board": "#dde4f0", "grid": "#e7ebf3", "edge": "#e6eaf2", "shadow": "#c5cee2",
        "ink": "#1b2340", "muted": "#6b7393", "line": "#e6eaf2",
        "accent": "#4263eb", "accent_ink": "#ffffff", "accent_soft": "#e7ecff", "hover": "#f5f7fc",
        "peer": "#edf1f9", "same": "#d3ddff", "mark": "#ffe7a0",
        "sel_ink": "#2a47c0",
        "error": "#e03131", "error_soft": "#ffe8e8", "hint": "#2b8a3e", "hint_soft": "#dcf7e1",
    },
    {
        "id": "night", "name": "夜墨", "pattern": "dots", "dark": True,
        "bg": "#10131c", "pat": "#20263a", "scrim": "#0c0f16",
        "surface": "#1a1f2d", "board": "#46527a", "grid": "#39425e", "edge": "#272d3f", "shadow": "#030407",
        "ink": "#e9ecf5", "muted": "#939bb6", "line": "#2a3043",
        "accent": "#86a2ff", "accent_ink": "#0e1220", "accent_soft": "#26305a", "hover": "#222839",
        "peer": "#283048", "same": "#36457f", "mark": "#4d4014",
        "sel_ink": "#c3d0ff",
        "error": "#ff7676", "error_soft": "#43222b", "hint": "#63d98a", "hint_soft": "#1d3d29",
    },
    {
        "id": "matcha", "name": "抹茶", "pattern": "diag", "dark": False,
        "bg": "#edf2e7", "pat": "#dfe8d4", "scrim": "#e3eada",
        "surface": "#fcfdf9", "board": "#d6e0ca", "grid": "#e6ecdf", "edge": "#e4ebdc", "shadow": "#c3d0b5",
        "ink": "#1f2a1c", "muted": "#66735f", "line": "#e4ebdc",
        "accent": "#8a5a2b", "accent_ink": "#ffffff", "accent_soft": "#f3eadf", "hover": "#f4f7ef",
        "peer": "#f1f5ec", "same": "#efe1cd", "mark": "#f6e8a0",
        "sel_ink": "#6b4421",
        "error": "#c92a2a", "error_soft": "#ffe8e8", "hint": "#2b8a3e", "hint_soft": "#daf5de",
    },
    {
        "id": "sakura", "name": "櫻花", "pattern": "petals", "dark": False,
        "bg": "#fcf1f4", "pat": "#f6dce5", "scrim": "#f6e6eb",
        "surface": "#fffbfc", "board": "#f1d8e1", "grid": "#f6e7ec", "edge": "#f5e4ea", "shadow": "#e9c8d4",
        "ink": "#3b1f2b", "muted": "#8c6574", "line": "#f5e4ea",
        "accent": "#9c36b5", "accent_ink": "#ffffff", "accent_soft": "#f5e6f9", "hover": "#fdf5f8",
        "peer": "#fcf2f6", "same": "#f1dcf6", "mark": "#ffeab0",
        "sel_ink": "#7a2391",
        "error": "#d6336c", "error_soft": "#ffe5ec", "hint": "#2b8a3e", "hint_soft": "#dcf7e1",
    },
    {
        "id": "wood", "name": "原木", "pattern": "wood", "dark": False,
        "bg": "#ece1cf", "pat": "#e1d2ba", "scrim": "#e3d7c4",
        "surface": "#fbf7f0", "board": "#d9c7aa", "grid": "#efe6d8", "edge": "#ede3d4", "shadow": "#cbb796",
        "ink": "#33261a", "muted": "#7a6650", "line": "#ede3d4",
        "accent": "#1c6e8c", "accent_ink": "#ffffff", "accent_soft": "#dceef4", "hover": "#f6f0e6",
        "peer": "#f5eee3", "same": "#c9e3ee", "mark": "#f7df85",
        "sel_ink": "#13566e",
        "error": "#c0392b", "error_soft": "#f9e1dc", "hint": "#2e8b57", "hint_soft": "#dcf3e4",
    },
    {
        "id": "graphite", "name": "石墨", "pattern": "grid", "dark": True,
        "bg": "#1b1d21", "pat": "#25282e", "scrim": "#151619",
        "surface": "#26292f", "board": "#555b67", "grid": "#434852", "edge": "#32363d", "shadow": "#050506",
        "ink": "#eef0f3", "muted": "#9ea4ae", "line": "#353940",
        "accent": "#f2a93b", "accent_ink": "#1b1d21", "accent_soft": "#40362a", "hover": "#2e3138",
        "peer": "#343843", "same": "#5c4a23", "mark": "#294f7e",
        "sel_ink": "#ffd28f",
        "error": "#ff7676", "error_soft": "#46282c", "hint": "#6fdc85", "hint_soft": "#223f2a",
    },
]
THEME_BY_ID = {t["id"]: t for t in THEMES}
DEFAULT_THEME = "sky"

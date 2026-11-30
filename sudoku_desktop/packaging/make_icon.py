"""產生程式圖示 assets/sudoku.ico（打包前執行；需要 Pillow）。"""
from pathlib import Path

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parent.parent
S = 1024  # 先畫大圖再縮小，邊緣比較平滑

img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
d = ImageDraw.Draw(img)
d.rounded_rectangle((40, 40, S - 40, S - 40), radius=220, fill="#4263eb")
pad, gap = 150, 34
cell = (S - 2 * pad - 2 * gap) / 3
for k in range(9):
    x = pad + k % 3 * (cell + gap)
    y = pad + k // 3 * (cell + gap)
    fill = "#ffe7a0" if k == 4 else "#ffffff"
    d.rounded_rectangle((x, y, x + cell, y + cell), radius=48, fill=fill)
    if k in (0, 4, 8):  # 斜對角放幾個點，像填好的數字
        r = cell * 0.17
        cx, cy = x + cell / 2, y + cell / 2
        d.ellipse((cx - r, cy - r, cx + r, cy + r), fill="#1b2340" if k != 4 else "#4263eb")

out = ROOT / "assets" / "sudoku.ico"
out.parent.mkdir(exist_ok=True)
img.save(out, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
img.resize((256, 256), Image.LANCZOS).save(ROOT / "assets" / "sudoku.png")
print("圖示已產生：", out)

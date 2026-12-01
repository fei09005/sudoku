# 數獨

用人類解題技巧分級的數獨遊戲，有兩個版本：

- **桌面版**（`sudoku_desktop/`）：Python + tkinter，現代扁平風格，可打包成 Windows 執行檔。
- **網頁版**（`index.html`）：單一 HTML 檔。**線上玩：https://fei09005.github.io/sudoku/**

![首頁](docs/home.png)

## 下載與執行

**直接玩（Windows）**：到 [Releases](https://github.com/fei09005/sudoku/releases) 下載 `Sudoku.exe`，雙擊執行，不需要安裝 Python。
第一次執行若出現 SmartScreen 提示，點「其他資訊 → 仍要執行」。

**從原始碼執行**：需要 Python 3.10 以上，只用標準函式庫。

```powershell
cd sudoku_desktop
python main.py
```

**網頁版**：直接開 https://fei09005.github.io/sudoku/ ，或用瀏覽器開啟本機的 `index.html`。手機也能玩。

## 功能

| 功能 | 說明 |
|---|---|
| 難度分級 | 簡單／中等／困難／專家，依解題需要的技巧與高級技巧使用頻率、挖空格數分級（見下方） |
| 計時器 | 開局自動計時，完成後停止；視窗縮小時自動暫停 |
| 提示 | 每局 3 次，隨機填入一格正確答案，以綠色標示 |
| 錯誤標示 | 填錯立即變紅並累計錯誤次數 |
| 筆記模式 | 「筆記」按鈕或 N 鍵切換，可在格內記錄候選數字；右鍵或 Shift+點格子也能切換，Shift+數字或右鍵點數字鍵可直接寫筆記 |
| 高亮顯示 | 選取格的同行、同列、同宮，以及相同數字 |
| 鍵盤操作 | 方向鍵移動、1–9 輸入、Delete／Backspace／0 清除、Tab 跳到下一個空格、Ctrl+Z 上一步、Esc 暫停；首頁 1–4 選難度、Enter 每日挑戰 |
| 暫停 | ⏸ 按鈕或 Esc，暫停時盤面完全遮住 |
| 自動存檔 | 每次填入與每秒計時都存檔，重開後回到原本那一局；保留 .bak 備份，檔案損毀時自動復原 |
| 背景主題 | 晴空、夜墨、抹茶、櫻花、原木、石墨；深色主題的九宮格線特別加亮 |
| 每日挑戰 | 以日期為亂數種子，同一天固定同一題，記錄連續天數 |
| 遊玩紀錄 | 可依難度、結果（完成／放棄）、類型（自由／每日）篩選 |
| 生涯總覽 | 各難度最佳與平均時間、零錯誤次數、完成率、每日挑戰月曆 |

| 遊玩 | 深色主題 | 過關 |
|---|---|---|
| ![遊玩畫面](docs/game.png) | ![夜墨主題](docs/game-night.png) | ![過關畫面](docs/win.png) |

## 難度怎麼分

程式內建一個模仿人類的解題器，由易到難依序套用技巧，記下每種技巧用了幾次：

| 等級 | 技巧 |
|---|---|
| 1 基本 | 隱性唯一、唯一候選數 |
| 2 中階 | 區塊摒除、顯性／隱性數對、三數組 |
| 3 高級 | X-Wing、XY-Wing、四數組 |
| 4 魚形 | Swordfish、Jellyfish |

| 難度 | 條件 | 挖空格數 |
|---|---|---|
| 簡單 | 只用等級 1 就能解完 | 41–45 |
| 中等 | 需要等級 2 | 50–53 |
| 困難 | 需要等級 3 技巧 1–2 次 | 53–58 |
| 專家 | 需要等級 4，或等級 3 技巧用 3 次以上 | 53–58 |

- **X-Wing**：某數字在兩列中各只剩兩個候選位置，而且落在同樣的兩行，這兩行其他格的該數字可以刪掉。
- **Swordfish**：同樣的道理擴大到三列三行。

## 出題方式

1. **終盤**：用位元遮罩 + 最小剩餘值（MRV）啟發法 + 回溯搜尋產生完整解。
2. **挖洞**：每挖一格都檢查「仍是唯一解」且「用該難度允許的技巧解得開」。
3. **立即開局**：內建題庫的母題加上等價變換（數字換名、列行重排、轉置），盤面每局不同、難度不變。
4. **背景補題**：另開一個行程持續產生全新題目放進題目池，不會讓畫面卡住。

挖洞時的檢查由便宜到昂貴：先只用唯一數字往下填，填不完才做 MRV 回溯唯一解檢查，最後才做完整評級。
新題目還要通過「與掃描順序無關」的評級（`grade_stable()`），等價變換後也是同一難度。

## 測試

```powershell
python -m unittest discover -s sudoku_desktop/tests
```

## 專案結構

```
index.html                網頁版
tools/gen-bank.js         重新產生網頁版題庫
sudoku_desktop/
  main.py                 程式入口
  app.py                  主視窗、計時、存檔
  screens.py              首頁／遊戲／紀錄畫面
  ui.py                   圓角元件與背景花紋
  themes.py               背景主題色彩
  engine.py               解題器、評級、出題、等價變換
  bank.py                 內建題庫
  puzzles.py              題目池與背景出題
  daily.py                每日挑戰（日期種子、每週難度）
  game.py                 單局規則
  records.py              遊玩紀錄與生涯統計
  storage.py              JSON 存檔
  packaging/build.ps1     打包成 exe
```

## 打包成 exe

```powershell
cd sudoku_desktop
python -m pip install pyinstaller pillow
powershell -ExecutionPolicy Bypass -File packaging\build.ps1
```

產出 `sudoku_desktop/dist/Sudoku.exe`。exe 版的存檔放在 `%APPDATA%\SudokuTW`。

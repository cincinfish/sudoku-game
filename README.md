# 數獨（Python + Tkinter／網頁版）

**直接玩：<https://cincinfish.github.io/sudoku-game/>**

有兩種玩法：桌面版（Tkinter 視窗）和網頁版（瀏覽器直接玩，部署在 GitHub Pages）。兩者共用同一份遊戲核心 `sudoku/engine/`，同一個題目編號在兩邊是同一題。

桌面版不用另外安裝任何套件。需要 Python 3.10 以上，以及 Tk 8.6 或 9.0（大多數 Python 安裝都有附）。

## 執行

在這個資料夾（裡面有 `sudoku/` 的那一層）執行：

```bash
python3 -m sudoku
# 用 uv 的話
uv run --python 3.12 python -m sudoku
```

先確認 Python 有沒有附 Tk：`python3 -m tkinter`（用 uv 的話是 `uv run --python 3.12 python -m tkinter`），會跳出一個小視窗並顯示版本號。

如果找不到 tkinter：

- macOS + Homebrew：`brew install python-tk`
- Ubuntu／Debian：`sudo apt install python3-tk`

Linux 特別注意：uv 下載的 Python 在 Linux 上附的 Tk 只能用 X11 內建點陣字型，中文會變成空白，請改用系統 Python 加上 `python3-tk`。這是我在 Linux 上實際遇到的；macOS 實測沒有這個問題（2026-12-09，字型抓到 PingFang TC）；Windows 的 Tk 也是用系統字型繪製，應該不會有這個問題，但沒有實機測過。

## 網頁版

網頁版用 [Pyodide](https://pyodide.org/) 在瀏覽器裡執行原本的 Python 遊戲核心，畫面改用 HTML／CSS／JavaScript 重寫（`web/`）。不需要伺服器，任何靜態網站空間都能放。

- 第一次開啟要從 jsDelivr CDN 下載 Pyodide（約 6–10 MB），要等幾秒；之後瀏覽器會快取。
- 出題在 Web Worker 裡跑，困難題出題時畫面不會卡住。
- 紀錄和存檔放在瀏覽器的 localStorage（鍵名 `sudoku.records`、`sudoku.save`，格式和桌面版的 `records.json`、`save.json` 相同），只存在那台裝置的那個瀏覽器裡，無痕模式關掉就會消失。壞掉的資料會備份成 `原鍵名.corrupt-日期時間` 再提示。
- 手機和直立的平板（寬度 860px 以下）會把數字鍵排成一列放在盤面下方；有深色模式。
- 切換分頁或切到別的程式時會自動暫停；關閉分頁前會存檔。出題那一瞬間（困難題最慢約 0.3 秒）切到別的程式、但瀏覽器視窗還看得到時，不會自動暫停。
- 所有分頁共用一份存檔：在另一個分頁開始玩時，原本分頁的那一局會停止並回到選單。
- 按住數字鍵不放只算一下，不會連續扣命。
- 開著注音等輸入法時，數字鍵改用實體按鍵位置判斷，一樣填得進去。

本機試玩：

```bash
python3 scripts/build_web.py              # 把 web/ 和 sudoku/engine 打包到 dist/
python3 -m http.server -d dist 8000       # 再開 http://localhost:8000
```

不能直接雙擊 `index.html` 開啟：瀏覽器不允許 `file://` 網址啟動 Web Worker。

### 部署到 GitHub Pages

`.github/workflows/pages.yml` 會在每次 push 到 `main` 時跑單元測試、執行 `scripts/build_web.py`，再把 `dist/` 發佈到 GitHub Pages。這個 repo 已在 2026-12-30 啟用；fork 到自己的帳號時，第一次要在 repo 的 Settings → Pages 把 Source 設成「GitHub Actions」。免費帳號只有 public repo 能開 GitHub Pages。

## 操作

| 操作 | 按鍵／滑鼠 |
|---|---|
| 選格子 | 點格子、方向鍵（會從邊緣繞到另一邊） |
| 填數字或寫筆記 | 1–9（含右邊的數字鍵區），或點右側數字鍵 |
| 切換填數字／筆記模式 | N 或空白鍵，或點「填數字」「筆記」 |
| 清除這格的筆記 | Backspace、Delete，或點「清除筆記」 |
| 暫停／繼續 | P、Esc，或點「暫停」；暫停中點盤面也會繼續 |
| 提示 | 點「提示 +30秒」 |

## 規則

- 填錯：命 −1、時間 +10 秒；錯的數字紅色閃 0.8 秒後清空，這格原本的筆記會保留。
- 填對：數字鎖住，同一列、同一行、同一宮裡同一個數字的筆記會自動刪掉。
- 筆記：不檢查對錯、不扣命。
- 某個數字 9 個都填完：那個數字鍵變灰，按了也不會扣命。
- 提示：揭示目前選取的空格；如果選的不是空格，就揭示候選數字最少的那一格。時間 +30 秒，揭示的數字是紫色。
- 5 條命用完就失敗，可以選「重玩這題」（盤面、命、時間全部歸零）或「新遊戲」，不能接關。
- 暫停時盤面會遮住。切到別的程式或把視窗縮小，也會自動暫停。
- 畫面上的時間 = 實際遊玩時間 + 罰時；過關或失敗時會分開列出。

## 難度

| 難度 | 題目給的數字 | 需要的技巧 |
|---|---|---|
| 簡單 | 36–40 個 | 只要找「格子裡只剩一個可能數字」（Naked Single） |
| 普通 | 30–35 個 | 需要找「某數字在一列、一行或一宮裡只剩一個位置」（Hidden Single） |
| 困難 | 25–29 個 | 至少要用一次 Pointing／Claiming、Naked Pair 或 Hidden Pair |

每一題都只有一組解，而且不用猜就能一步步推出來。

## 題目編號

每一題都有編號，例如 `N-2024`（E＝簡單、N＝普通、H＝困難），顯示在遊戲畫面左上角。在選單輸入編號就能重玩同一題；同一版程式下，同一個編號一定是同一題。

## 紀錄與存檔

- 資料放在 `~/.sudoku/`：`records.json` 是紀錄與統計，`save.json` 是還沒玩完的那一局。可以用環境變數 `SUDOKU_HOME` 改位置。
- 每次操作和每 10 秒自動存檔，關閉視窗（包括 macOS 的 ⌘Q）時也會存。下次開啟時，從選單的「繼續上次的遊戲」接著玩；命和罰時都會一起保留，所以不能靠關掉重開把命補回來。
- 統計：每種難度的最佳時間（含罰時）、過關／完成局數、勝率、累計遊玩時間（中途放棄的局也算進累計時間）。
- 檔案損毀時，會改名備份成 `*.corrupt-日期時間` 並跳出提示，不會默默清空。

## 畫面大小

預設依螢幕 DPI 自動調整。想放大或縮小可以指定倍率：

```bash
SUDOKU_SCALE=1.25 python3 -m sudoku
```

## 驗證

```bash
python3 -m unittest                          # 單元測試，約 2 秒（畫面測試預設跳過；含網頁版橋接層與打包腳本）
SUDOKU_UI_TESTS=1 python3 -m unittest sudoku.tests.test_ui -v   # 畫面流程測試：會開視窗自動操作約 15 秒
python3 -m sudoku.bench                      # 量出題速度，最後一行會印出建議的出題方式
```

畫面測試把紀錄和存檔寫在暫存資料夾，不會動到你的 `~/.sudoku/`。

## 我沒辦法替你確認、需要你自己看一下的

### 桌面版

我在 Linux 上用 Tk 8.6 和 9.0 測過全部流程。2026-12-09 在 macOS（uv 的 Python 3.12 + Tk 9.0.3）跑過單元測試和畫面流程測試，全部通過，中文字型抓到 PingFang TC；Windows 沒有實機測過。下面幾點還是需要真人操作確認：

1. 開著注音等中文輸入法時，數字鍵可能被輸入法攔下，填不進去。遇到的話請切成英文輸入，或改點右側的數字鍵。
2. 切到別的程式時，遊戲有沒有自動暫停。
3. 用 ⌘Q 關掉再打開時，選單有沒有出現「繼續上次的遊戲」。

上面的畫面流程測試可以在你的電腦上自動跑過大部分流程；第 1、2 點需要你自己操作看看。

### 網頁版

2026-12-30 在桌面瀏覽器測過（本機打包的版本和線上版是同一份程式，線上版另外玩過一局到過關）開局、填錯、筆記、提示、暫停、存檔後重新整理接著玩、過關、失敗、重玩、紀錄、壞掉的存檔、多分頁、按住按鍵，全部正常。「出題時切走分頁會暫停」和「瀏覽器不能存檔時，警告開著會停止計時」是用程式模擬隱藏分頁和存檔失敗測的。手機和平板只用瀏覽器模擬過畫面尺寸，下面幾點需要用真的手機確認：

1. 字的大小、數字鍵好不好按。
2. 切到別的 App 再回來時，遊戲有沒有暫停。
3. 關掉瀏覽器再打開，選單有沒有出現「繼續上次的遊戲」。

## 檔案結構

```
sudoku/
├── __main__.py        # python -m sudoku
├── engine/            # 遊戲核心，不 import 任何畫面套件
│   ├── board.py       # 盤面、索引表、筆記（位元遮罩）
│   ├── solver.py      # 回溯解題器：產生答案、數解的數量
│   ├── grader.py      # 模擬人類解法，判斷難度
│   ├── generator.py   # 出題、難度設定、題目編號
│   └── game.py        # 規則：命、罰時、計時、狀態、提示、存檔格式
├── ui/                # Tkinter 畫面
│   ├── app.py         # 主控：畫面切換、輸入、計時、存檔、紀錄
│   ├── board_view.py  # 盤面繪製
│   ├── panel.py       # 上方計時列、右側面板
│   ├── menu.py        # 開始畫面
│   ├── widgets.py     # 按鈕、數字鍵、對話框
│   └── theme.py       # 顏色、字型、尺寸
├── storage.py         # 紀錄與存檔（原子寫入、壞檔備份）
├── bench.py           # 出題速度量測
└── tests/             # 單元測試與畫面流程測試（test_web.py 測網頁版橋接層和打包）
web/                   # 網頁版
├── index.html
├── style.css
├── app.js             # 畫面、輸入、計時、存檔與紀錄（localStorage）
├── worker.js          # Web Worker：載入 Pyodide 和遊戲核心
└── sudoku_web.py      # Python 橋接層：把 sudoku/engine 包成 JSON 介面
scripts/build_web.py   # 打包網頁版到 dist/
.github/workflows/pages.yml  # push 到 main 時測試並部署到 GitHub Pages
```

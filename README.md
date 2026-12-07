# Voc. 單字出題系統 v4.3.1

目前使用 v4.3.1 命題流程與 Framework 2.2。先讀 [START_HERE.md](START_HERE.md)。舊 v4.3／v4.2 是歷史版本；舊命令與資料不得冒稱通過新版正式交付。

## 直接試用

開啟 `output/v4.3/Ivy_U25_164_A2_Context_v2.2.html`。這是含本次 164 題的獨立測驗檔，保留原題目與詳解，更新介面：答題後停留原位、名稱移除 ALCAS、下載／分享獨立入口、結果頁新增收合的完整試題。

名稱預設「Ivy U25 單字與片語測驗」。之後由 ChatGPT 在首次命題設定表帶入預設名稱，讓教師修改；不是讓學生在測驗中改名。

新名稱會建立獨立的本機作答紀錄，舊版進度請在原檔繼續；原始下載檔未被修改。

## ChatGPT 專案改用新版

將專案指令替換為 `ChatGPT_Project_Prompt_v4.3.1.txt`，並提供完整同版本副本：

- `單字自動命題_RAG_v4.3.1_啟動檢查與正式交付.md`
- `CEFR_英文單字四選一命題清單.md`
- `output/v4.3/Voc_System_v2.2_Framework.html`
- `tools/` 中的 Python 工具
- `config/release-lock.json` 與 START_HERE.md、README.md

規範與工具儲存庫：https://github.com/jameszdog101-ui/vocab-quiz-system （main）。

GitHub 檔案同步與 ChatGPT 專案指令分開管理；仍需在 ChatGPT 專案貼上新版 Prompt，並確保能讀取本儲存庫或已上傳的對應檔案。測驗尚未公開部署。

## 建置與驗證

Python 3.10 以上工具僅用標準函式庫，語法檢查與邏輯測試另用 Node.js，無需安裝 npm 套件。先確認工具可執行，再開始命題：

```powershell
python tools/preflight.py --run-dir runs/ivy-u26-repair --run-id ivy-u26-repair --repair-reason "接續已核准草稿，舊計時未知"
python tools/run_progress.py runs/ivy-u26-repair/progress.json start --stage review
# 實際完成本批四項審查、語境、完整詳解與原文線索後，記錄本批審查（不代填 passed）：
python tools/record_review.py bank.json --ids 1 2 3 --reviewer "實際審查者"
python tools/run_progress.py runs/ivy-u26-repair/progress.json end --stage review --bank bank.json --ids 1 2 3
# 逐批完成全部題號後，正式交付至全新目錄；有真實瀏覽器報告時改用 --browser-report：
python tools/release_quiz.py bank.json output/v4.3/Voc_System_v2.2_Framework.html runs/ivy-u26-repair/release-001 --progress runs/ivy-u26-repair/progress.json --browser-unverified-reason "填本次實際未測原因"
```

新命題省略 repair-reason，並記錄 source、逐批 generate 與 review。已審題目改動後，重新確認時加 --reason 記錄修訂原因。題庫須符合 bankSchemaVersion 4.3.1（見新 RAG）；既有 U25 是歷史已交付卷，不會假補新審查資料。只執行題庫檢查可用 `python tools/validate_bank.py bank.json --release --report validation.json`。舊 build_quiz.py 的 CLI 已轉接相同交付檢查，歷史一次性 U25 migration CLI 已停用。

維護時執行測試：

```powershell
python tools/test_tools.py
python tools/test_release.py
node tools/test_runtime.cjs
```

Framework 是待填題庫的範本，直接開啟空範本會顯示題庫未填提示。請開啟已建置的 Ivy HTML 試用。

新卷先以同一主題庫完成題幹、選項與逐項語言審查，再展開詳解；用 `finalize_bank.py` 衍生完整句、字數與平衡答位，`lexical_cache.py` 無損共用查表證據，`run_progress.py` 記錄各階段耗時及續跑進度。修改題目後先將相應審查狀態改為 pending／rewrite，重審後才恢復 passed。

## 驗收狀態

資料檢查、工具故障案例與 Node VM 邏輯測試已通過。Node 使用 DOM 替身，不能驗證真實版面或捲動。瀏覽器 URL 政策禁止開啟本機 HTML，故手機版面、實際停留位置、原生分享、實際下載與 PDF／ZIP 匯出待在使用者瀏覽器確認。

v4.3.1 修補與測試詳見 `output/v4.3.1/check-report.md`。`output/v4.3/` 的報告與 manifest 是原交付包的歷史紀錄，不代表目前 tools 的雜湊；目前啟動檢查以 config/release-lock.json 為準。既有 U25 的 AI 語言審查沿用，目標義項獨立 CEFR 未核實者仍保留 null。

U26 目前只有事後 log，尚未取得原始題庫與 HTML。本次可驗證的是系統修補與重現失敗條件，不代表 U26 全卷已修復或審核完成。

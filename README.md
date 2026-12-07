# Voc. 單字出題系統 v4.3

目前使用 v4.3 命題流程與 Framework 2.2。舊 v4.2 檔案保留為歷史參考，不再與新版同時套用。

## 直接試用

開啟 `output/v4.3/Ivy_U25_164_A2_Context_v2.2.html`。這是含本次 164 題的獨立測驗檔，保留原題目與詳解，更新介面：答題後停留原位、名稱移除 ALCAS、下載／分享獨立入口、結果頁新增收合的完整試題。

名稱預設「Ivy U25 單字與片語測驗」。之後由 ChatGPT 在首次命題設定表帶入預設名稱，讓教師修改；不是讓學生在測驗中改名。

新名稱會建立獨立的本機作答紀錄，舊版進度請在原檔繼續；原始下載檔未被修改。

## ChatGPT 專案改用新版

將專案指令替換為 `ChatGPT_Project_Prompt_v4.3.txt`，並提供：

- `單字自動命題_RAG_v4.3_教材涵蓋與效率優化.md`
- `CEFR_英文單字四選一命題清單.md`
- `output/v4.3/Voc_System_v2.2_Framework.html`
- `tools/` 中的 Python 工具

規範與工具儲存庫：https://github.com/jameszdog101-ui/vocab-quiz-system （main）。

GitHub 檔案同步與 ChatGPT 專案指令分開管理；仍需在 ChatGPT 專案貼上新版 Prompt，並確保能讀取本儲存庫或已上傳的對應檔案。測驗尚未公開部署。

## 建置與驗證

Python 工具僅用標準函式庫，語法檢查與邏輯測試另用 Node.js，無需安裝 npm 套件。

```powershell
python tools/validate_bank.py output/v4.3/bank.json --report output/v4.3/validation.json
python tools/build_quiz.py output/v4.3/bank.json output/v4.3/Voc_System_v2.2_Framework.html output/v4.3/Ivy_U25_164_A2_Context_v2.2.html
python tools/render_review.py output/v4.3/bank.json output/v4.3/review-draft.md
python tools/test_tools.py
node tools/test_runtime.cjs
```

Framework 是待填題庫的範本，直接開啟空範本會顯示題庫未填提示。請開啟已建置的 Ivy HTML 試用。

新卷先以同一主題庫完成題幹、選項與逐項語言審查，再展開詳解；用 `finalize_bank.py` 衍生完整句、字數與平衡答位，`lexical_cache.py` 無損共用查表證據，`run_progress.py` 記錄各階段耗時及續跑進度。修改題目後先將相應審查狀態改為 pending／rewrite，重審後才恢復 passed。

## 驗收狀態

資料檢查、工具故障案例與 Node VM 邏輯測試已通過。Node 使用 DOM 替身，不能驗證真實版面或捲動。瀏覽器 URL 政策禁止開啟本機 HTML，故手機版面、實際停留位置、原生分享、實際下載與 PDF／ZIP 匯出待在使用者瀏覽器確認。

詳見 `output/v4.3/check-report.md`；既有 AI 語言審查沿用，目標義項獨立 CEFR 未核實者仍保留 null。

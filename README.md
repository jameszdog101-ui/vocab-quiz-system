# Voc. 單字出題系統 v4.3.1

目前使用 v4.3.1 命題流程與 Framework 2.2.2。先讀 [START_HERE.md](START_HERE.md)。舊 v4.3／v4.2 是歷史版本；舊命令與資料不得冒稱通過新版正式交付。

## 直接試用

開啟 `output/v4.3/Ivy_U25_164_A2_Context_v2.2.html`。這是含本次 164 題的獨立測驗檔，保留原題目與詳解，答題後停留原位，結果頁可展開完整試題。

新卷的名稱由 Menu 依教材及單元預填，例如「Ivy U25 單字與片語測驗」，教師可在確認時修改。

新名稱會建立獨立的本機作答紀錄，舊版進度請在原檔繼續；原始下載檔未被修改。

## 在 ChatGPT Project 啟動

使用同一次發行的三份檔案：

1. `Voc_Toolkit_<發行識別>.zip`：完整 Python 工具、Framework 2.2.2、設定、工具鎖及包內規範。
2. `Project_Prompt_<發行識別>.txt`：上傳並將原文貼入 Project 指令。
3. `Project_RAG_<發行識別>.md`：含命題規範及 CEFR 清單，上傳為 Project 來源。

移除舊版工具來源連結與舊指令。ALCAS V2 的唯一教材來源是 Google Drive 指定的 [ALCAS V2 Google Sheet](https://docs.google.com/spreadsheets/d/1yHPNIukWBR_uNw-PZPR0sbY1sywKAUxSTTttbXALw9I/edit)。

在實際出題的環境取得三份附件原始檔。使用 Python 3.10 以上將 ZIP 解壓到全新目錄，進入該目錄，再執行：

```powershell
python -m zipfile -e /path/to/Voc_Toolkit_4.3.1-local.4.zip voc-tools
cd voc-tools
python tools/preflight.py --project-prompt /path/to/Project_Prompt_4.3.1-local.4.txt --project-rag /path/to/Project_RAG_4.3.1-local.4.md --run-dir runs/new-unit --run-id new-unit
```

以上附件路徑換成實際位置。出現 `ready` 才可進入 P1。若環境無法取得附件原檔、解壓或執行 Python／Node，保存具體錯誤後，在同一 Project 重新取得原始附件或可回讀的封存檔。已解壓的同版工具可重用，新 run 仍須完成本機檢查。只確認讀到文件時，P0 仍未完成。

### 從教材與單元到 HTML

1. 在網路版 ChatGPT Project 開啟同一對話完成流程。教師輸入教材與單元，例如「Ivy U26」。使用已驗證的工具包，通過本機 preflight 後完成 P1。沿用已確認的教材索引，核對本單元來源列、去重、義項及候選誘答容量，將 `p1_inventory.json`、`source-snapshot.json`、`preflight.json`、`progress.json` 存在同一個 `runs/<run-id>/`。
2. 一次顯示可調整的完整 Menu。預填全部獨立目標、A2 語境、16～18 個英文單字、最多一句、連續審查、直接整合及封閉式教材詞庫。國中卷預填依 CEFR 語境自然融入文法，並在同一份 Menu 詢問是否有指定問法或句型。題數及 Tier 依 P1 和核准的草稿詳略計算。教師回覆「全部採用建議值」，或指定要修改的欄位並確認其餘建議值後，將完整核准值及確認原文或訊息引用寫入 `approved-settings.json`。這一步前禁止正式出題或排答位。
3. 在原 Project 對話保存核准設定，按核准的審查模式執行。首次讀取缺指定單元、必要頁籤或詞彙列時，直接重讀同一份 ALCAS V2 Google Sheet 原表。核對後保存本次來源快照，核准後沿用。重讀仍缺資料或無法存取時，記錄缺項及錯誤，暫停 P1。
4. 網路版 Project 使用同一題庫，逐題審查並保存每批快照。採用連續審查與直接整合時，在同一任務接續至全部題號完成、錯題訂正 PDF 與複習題 ZIP 匯出實測、正式發布。教師選逐 Tier 確認或先核定草稿時，按核准的節點暫停。交付時先提供 `quiz.html` 下載連結，附教師審核稿與實際驗證摘要。

同一任務續跑先用有效的來源快照和最新 checkpoint。遇到確實無法恢復的資料、工具或權限問題，回報具體原因、已通過的題數、最新快照及待完成項目。單卷教材原列與成品留在該次工作區。

### 維護端發行更新

在維護工作區修改並檢查工具，遞增 Project Prompt 與 RAG 第一行的發行識別，再更新工具鎖。Git 用於保存維護履歷與追溯舊版。

```powershell
python tools/build_project_bundle.py refresh-lock 4.3.1-local.4
python -m unittest discover -s tools -p "test_*.py"
node tools/test_runtime.cjs
python tools/build_project_bundle.py build output/project-4.3.1-local.4
```

後續每次發行遞增識別。維護測試使用工作區的測試資料。發行包只收錄工具鎖所列的程式與文件，不包含歷史成品或測試題庫。發布前在乾淨目錄以三份附件實跑 P0，再成套更換 Project 的附件與指令。更新受阻時保留上次可用的發行版本。請保留舊套件供原 run 續跑；歷史文字快照僅供後端還原舊版。

## 建置與驗證

Python 3.10 以上工具僅用標準函式庫，語法檢查與邏輯測試另用 Node.js，無需安裝 npm 套件。新卷記錄工具包發行識別，確認 `preflight` 通過與新版 `run_progress.py` 支援 `--reviewer`、`--next-stage`、`--brief`，再開始命題：

在實際出題環境保存工具包發行識別、工具鎖 SHA-256 與 `status: ready`。以下是已確認套件來源的本機維護工作區命令。若已用上節指令建立本次 run，直接從 `source` 階段開始。

```powershell
python tools/preflight.py --run-dir runs/new-unit --run-id new-unit
python tools/run_progress.py runs/new-unit/progress.json start --stage source
# 實際取得、鎖定並盤點來源後才結束來源階段。
python tools/run_progress.py runs/new-unit/progress.json end --stage source --brief
```

P1 結束後，顯示完整命題參數 Menu 並預填建議值。得到教師確認才開始下列命令。教師明確要求「直接出題」、「使用預設設定」，或接續已核准的既有題庫時，可以省略 Menu。

```powershell
# 139 僅為示例。使用教師核准的題數。
python tools/finalize_bank.py --plan 139 --seed new-unit
# 將 answerPositionPlan 存入 bank.json 的 settings。按 Q1 起算，值 0～3 對應 A～D。
python tools/run_progress.py runs/new-unit/progress.json start --stage generate --brief
# 本批草稿完成後，驗證、保存草稿快照，並開始審查計時。
python tools/run_progress.py runs/new-unit/progress.json end --stage generate --bank bank.json --ids 1 2 3 --next-stage review --brief
# 實際審查、撰寫詳解且標記通過後，定稿、寫入審查憑證與保存進度在同一命令完成。
python tools/run_progress.py runs/new-unit/progress.json end --stage review --bank bank.json --ids 1 2 3 --reviewer "實際審查者" --brief
```

以三次回覆內交付已核准題數的 HTML 為目標，教師的參數確認權優先。確認後可按 Tier 切內部批次，例如 Ivy U26 每個 28 題 Tier 分成兩批 14 題；近義詞與需要密集改寫的批次可縮小，仍逐題實際代入四個選項並審查語境。連續模式每批審查存檔後，在新工具呼叫執行 `python tools/run_progress.py runs/new-unit/progress.json resume --bank bank.json`，按輸出的缺題、待審題與下一步直接接續。最後一批完成後依核准方式發布。

草稿可單獨用 `python tools/validate_bank.py bank.json --draft` 檢查。成功結束批次後，`progress.json` 的 `snapshotPath` 指向最近的題庫快照。續跑時用 `checkpoint --bank bank.json` 列出完成與待審題號。若中斷時點未知，用 `abort --reason "實際原因" --unknown-duration` 留存事件。報表分列完成與已知中止耗時。

HTML 直連無法下載時，執行 `python tools/package_delivery.py runs/new-unit/release-001 /mnt/data/Ivy_Quiz.zip`。ZIP 只收原 HTML、審查稿及發布報告，保留原瀏覽器驗收狀態。

### 接續既有題庫

續跑時使用與原 checkpoint 工具鎖 SHA-256 一致的工具包，以保留審查與計時紀錄。若需用新版工具包另開修復 run，保留舊計時檔。TSV 修補使用 UTF-8，必填 `questionId`，可更新 `text`、`options`、`answer`、`optionChecks`、`translation`、`point`、`summary`。`options`、`answer`、`optionChecks` 使用 JSON。空白儲存格不更新。修改選項或答案時一併提供四筆判斷。

```powershell
python tools/apply_question_patch.py bank.json changes.tsv
python tools/apply_question_patch.py bank.json changes.tsv --output bank-patched.json
```

先檢查預覽回報的題號與欄位，再指定新輸出路徑。驗證通過後，將新副本用作工作題庫。題目改動後，該題會回到待審。

以下分開命令適用於以同版工具續跑既有題庫或另開修復 run。新卷使用上一節的批次命令。

```powershell
python tools/preflight.py --run-dir runs/ivy-u26-repair --run-id ivy-u26-repair --repair-reason "接續已核准草稿，舊計時未知"
python tools/run_progress.py runs/ivy-u26-repair/progress.json start --stage review
# 完成本批審查、詳解與原文線索後，衍生本批完整句、字數和選項解析，再記錄審查。
python tools/finalize_bank.py bank.json bank.json --ids 1 2 3
python tools/record_review.py bank.json --ids 1 2 3 --reviewer "實際審查者"
python tools/run_progress.py runs/ivy-u26-repair/progress.json end --stage review --bank bank.json --ids 1 2 3
# 修復既有題庫的發布指令，新卷另依下節驗收兩項匯出：
python tools/release_quiz.py bank.json output/v4.3/Voc_System_v2.2_Framework.html runs/ivy-u26-repair/release-001 --progress runs/ivy-u26-repair/progress.json
```

新命題省略 repair-reason，並記錄 source、逐批 generate 與 review。已審題目改動後，重新確認時加 --reason 記錄修訂原因。題庫須符合 bankSchemaVersion 4.3.1（見新 RAG）；既有 U25 是歷史已交付卷，不會假補新審查資料。只執行題庫檢查可用 `python tools/validate_bank.py bank.json --release --report validation.json`。舊 build_quiz.py 的 CLI 已轉接相同交付檢查，歷史一次性 U25 migration CLI 已停用。

### 新卷匯出驗收與交付

全卷審查完成後，以同版題庫與 Framework 產生候選 HTML。使用 Node.js 22 以上及可連線至 Framework 匯出元件的 Chrome／Chromium。以下指令以無介面瀏覽器執行一題未作答的測驗，觸發錯題訂正 PDF、複習題 ZIP，保存實際匯出檔與雜湊。將瀏覽器執行檔路徑換成實際位置。

```powershell
python -c "import sys; from pathlib import Path; sys.path.insert(0, 'tools'); from build_quiz import build; import json; p=Path('runs/new-unit'); b=json.loads((p/'bank.json').read_bytes().decode('utf-8-sig')); t=Path('output/v4.3/Voc_System_v2.2_Framework.html').read_bytes().decode('utf-8-sig'); (p/'candidate.html').write_bytes(build(b,t)[0].encode('utf-8'))"
node tools/test_quiz_exports.cjs runs/new-unit/candidate.html runs/new-unit/exports "/path/to/chrome"
python tools/release_quiz.py runs/new-unit/bank.json output/v4.3/Voc_System_v2.2_Framework.html runs/new-unit/release-001 --progress runs/new-unit/progress.json --export-report runs/new-unit/exports/export-report.json
```

正式發布核對匯出證據、候選 HTML 雜湊、PDF 檔案及 ZIP 中的 JPEG。失敗時保留實際錯誤；重試另用新的匯出目錄。交付只使用發布目錄內的 `quiz.html`。匯出檔含測試作答，留在驗收目錄。

桌機、手機、洗牌後作答、離線重開等一般瀏覽器操作改為按需驗收。若教師另請完整驗收，`--browser-report` 仍接受同版題庫、框架、HTML 三份 SHA-256 及七個通過鍵：`desktop-answer-position`、`mobile-layout`、`shuffled-explanations`、`submission-review`、`complete-paper`、`download-reopen`、`no-student-records`。報告另含 `status:"passed"`、`tester`、`testedAt`。該驗收與 PDF／ZIP 匯出分開記錄。

## 驗收狀態

資料檢查、工具故障案例與 Node VM 邏輯測試已通過。Node 使用 DOM 替身；瀏覽器驗收以各 run 的實測報告為準。

v4.3.1 修補與測試詳見 `output/v4.3.1/check-report.md`。`output/v4.3/` 的報告與 manifest 是原交付包的歷史紀錄，不代表目前 tools 的雜湊；目前啟動檢查以 config/release-lock.json 為準。既有 U25 的 AI 語言審查沿用，目標義項獨立 CEFR 未核實者仍保留 null。

Ivy U26 已依來源快照重新命題。2026-12-11 的 Codex 執行先完成 P1，教師核准 140 題及直接整合後，以十個內部批次完成逐題審查。正式驗證為 5 個 Tier 各 28 題、A～D 各 35 題、140 個目標全覆蓋；隔離 Chrome 通過當版七項瀏覽器操作。這是舊版實測紀錄；新卷依本版規則驗收匯出。

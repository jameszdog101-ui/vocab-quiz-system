# Voc. 單字出題系統 v4.3.1

目前使用 v4.3.1 命題流程與 Framework 2.2.2。先讀 [START_HERE.md](START_HERE.md)。舊 v4.3／v4.2 是歷史版本；舊命令與資料不得冒稱通過新版正式交付。

## 直接試用

開啟 `output/v4.3/Ivy_U25_164_A2_Context_v2.2.html`。這是含本次 164 題的獨立測驗檔，保留原題目與詳解，答題後停留原位，結果頁可展開完整試題。

新卷的名稱由 Menu 依教材及單元預填，例如「Ivy U25 單字與片語測驗」，教師可在確認時修改。

新名稱會建立獨立的本機作答紀錄，舊版進度請在原檔繼續；原始下載檔未被修改。

## ChatGPT 專案改用新版

將專案指令替換為 `ChatGPT_Project_Prompt_v4.3.1.txt`，並讓出題環境從 GitHub 取得同一提交的完整儲存庫：

- `單字自動命題_RAG_v4.3.1_啟動檢查與正式交付.md`
- `CEFR_英文單字四選一命題清單.md`
- `output/v4.3/Voc_System_v2.2_Framework.html`
- `tools/` 中的 Python 工具
- `config/release-lock.json` 與 START_HERE.md、README.md

規範與工具儲存庫：https://github.com/jameszdog101-ui/vocab-quiz-system （main）。

GitHub 是工具與規範的唯一來源，專案來源保留 ALCAS V2 等教材。GitHub 無法取得而本次尚未驗證完整副本時，保留進度及錯誤並暫停，專案上傳的 ZIP 不可作工具備援。

### 從教材與單元到 HTML

1. 優先在能讀取教材及執行工具的 Codex 工作區開始。教師輸入教材與單元，例如「Ivy U26」。固定 GitHub commit、通過 preflight，才完成 P1。沿用已確認的教材索引，核對本單元來源列、去重、義項與容量，將 `p1_inventory.json`、`source-snapshot.json`、`preflight.json`、`progress.json` 存在同一個 `runs/<run-id>/`。
2. 一次顯示可調整的完整 Menu。預填全部獨立目標、A2 語境、16～18 個英文單字、最多一句、連續審查及直接整合。題數及 Tier 依 P1 和核准的草稿詳略計算。教師回覆「全部採用建議值」，或指定要修改的欄位並確認其餘建議值後，將完整核准值及確認原文或訊息引用寫入 `approved-settings.json`。這一步前禁止正式出題或排答位。
3. 在同一 Codex 任務從已存 P1 與核准設定接續。若由一般 ChatGPT 專案先顯示 Menu，使用介面實際可用的交接方式將 run、來源快照、核准設定及必要工作檔交給 Codex。跨聊天無法直接傳送時，提供一段可複製的接續指令及可取回的檔案或共用工作區路徑。接收方檢查實際存取及 preflight，沿用有效的核准紀錄。
4. Codex 使用同一題庫，逐題審查並保存每批快照。採用連續審查與直接整合時，在同一任務接續至全部題號完成、瀏覽器驗收及正式發布。教師選逐 Tier 確認或先核定草稿時，按核准的節點暫停。交付時先提供 `quiz.html` 下載連結，附教師審核稿與實際驗證摘要。

同一任務續跑先用有效的來源快照和最新 checkpoint。遇到確實無法恢復的資料、工具或權限問題，回報具體原因、已通過的題數、最新快照及待完成項目。單卷教材原列與成品留在該次工作區，GitHub 同步流程與規範。

### GitHub Connector 取檔

當 Git 連線受阻，先固定 GitHub `main` 的 commit。透過 Connector 從同一 commit 取 `tools/github_snapshot.py`、`config/release-lock.json` 的原始內容，以及 `config/github-snapshot/manifest.json` 與清單指定的全部 `part-*.txt`。將快照清單與各分段放在同一資料夾。用原始鎖檔算出 SHA-256，再在 Python 執行環境還原到新目錄：

```powershell
python github_snapshot.py restore snapshot-input voc-tools --lock-sha256 ORIGINAL_LOCK_SHA256
cd voc-tools
python tools/preflight.py
```

還原工具會先核對分段、原始鎖檔和每份鎖定檔案的雜湊。缺段時重新從 GitHub 取該段，回傳長度有限時可按行分次取得同一段。若 Connector 無法把完整原文交給 Python，保存已取得的資料與缺段紀錄，可帶有效來源快照到能通過驗收的 Codex 工作區接續。可直接連 GitHub 的環境則使用同一 commit 的 checkout。

維護工具或規範並更新工具鎖後，以 `python tools/github_snapshot.py pack . config/github-snapshot` 更新快照，並將快照和工具鎖放在同一提交。

## 建置與驗證

Python 3.10 以上工具僅用標準函式庫，語法檢查與邏輯測試另用 Node.js，無需安裝 npm 套件。新卷從 GitHub main 取用完整工具，記錄 commit，確認 `preflight` 通過與新版 `run_progress.py` 支援 `--reviewer`、`--next-stage`、`--brief`，再開始命題：

在實際出題環境記錄 GitHub commit、工作目錄、工具鎖與 `status: ready`。此驗收完成後才能正式結案 P1 並顯示參數 Menu。同一工作目錄與 commit 可重用驗證過的副本，換環境或版本時重新驗收。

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

以三次回覆內交付已核准題數的 HTML 為目標，教師的參數確認權優先。確認後可按 Tier 切內部批次，例如 Ivy U26 每個 28 題 Tier 分成兩批 14 題；近義詞與需要密集改寫的批次可縮小，仍逐題實際代入四個選項並審查語境。確實要繼續工作時，在審查命令加 `--next-stage generate`。最後一批結束時保留無進行中的階段，再依核准的整合方式發布。

草稿可單獨用 `python tools/validate_bank.py bank.json --draft` 檢查。成功結束批次後，`progress.json` 的 `snapshotPath` 指向最近的題庫快照。續跑時用 `checkpoint --bank bank.json` 列出完成與待審題號。若中斷時點未知，用 `abort --reason "實際原因" --unknown-duration` 留存事件。報表分列完成與已知中止耗時。

### 接續既有題庫

續跑時從 GitHub 取得與原 checkpoint 工具鎖一致的 commit，以保留審查與計時紀錄。若改以 GitHub 新工具鎖開修復 run，保留舊計時檔。TSV 修補使用 UTF-8，必填 `questionId`，可更新 `text`、`options`、`answer`、`optionChecks`、`translation`、`point`、`summary`。`options`、`answer`、`optionChecks` 使用 JSON。空白儲存格不更新。修改選項或答案時一併提供四筆判斷。

```powershell
python tools/apply_question_patch.py bank.json changes.tsv
python tools/apply_question_patch.py bank.json changes.tsv --output bank-patched.json
```

先檢查預覽回報的題號與欄位，再指定新輸出路徑。驗證通過後，將新副本用作工作題庫。題目改動後，該題會回到待審。

以下分開命令適用於從 GitHub 取回原始提交、續跑同工具鎖的既有題庫。新卷使用上一節的批次命令。

```powershell
python tools/preflight.py --run-dir runs/ivy-u26-repair --run-id ivy-u26-repair --repair-reason "接續已核准草稿，舊計時未知"
python tools/run_progress.py runs/ivy-u26-repair/progress.json start --stage review
# 完成本批審查、詳解與原文線索後，衍生本批完整句、字數和選項解析，再記錄審查。
python tools/finalize_bank.py bank.json bank.json --ids 1 2 3
python tools/record_review.py bank.json --ids 1 2 3 --reviewer "實際審查者"
python tools/run_progress.py runs/ivy-u26-repair/progress.json end --stage review --bank bank.json --ids 1 2 3
# 逐批完成全部題號後，正式交付至全新目錄；有真實瀏覽器報告時改用 --browser-report：
python tools/release_quiz.py bank.json output/v4.3/Voc_System_v2.2_Framework.html runs/ivy-u26-repair/release-001 --progress runs/ivy-u26-repair/progress.json --browser-unverified-reason "填本次實際未測原因"
```

新命題省略 repair-reason，並記錄 source、逐批 generate 與 review。已審題目改動後，重新確認時加 --reason 記錄修訂原因。題庫須符合 bankSchemaVersion 4.3.1（見新 RAG）；既有 U25 是歷史已交付卷，不會假補新審查資料。只執行題庫檢查可用 `python tools/validate_bank.py bank.json --release --report validation.json`。舊 build_quiz.py 的 CLI 已轉接相同交付檢查，歷史一次性 U25 migration CLI 已停用。

### 瀏覽器驗收與交付

全卷審查完成後，在本次工作區用 `tools/build_quiz.py` 的 `build(bank, template)` 產生僅供驗收的候選 HTML，保持正式題庫及 Framework 原始內容。使用隔離的 Chrome／Chromium（可用 headless）做以下瀏覽器檢查：

| 報告項目 | 通過條件 |
| --- | --- |
| `desktop-answer-position` | 桌機開卷，畫面的 A～D 順序與當次作答資料一致，可選中正確選項。 |
| `mobile-layout` | 以手機寬度開卷，選項可見、可作答及切題，主要畫面無橫向溢出。使用模擬時註明。 |
| `shuffled-explanations` | 洗牌後全卷選項、正解及四項詳解仍正確配對。 |
| `submission-review` | 選定已知答案後交卷，分數及答對／未作答狀態正確。 |
| `complete-paper` | 交卷後展開完整試題，題數與本次作答卷相符，正解及詳解可讀。 |
| `download-reopen` | 下載候選 HTML 的同一份位元內容，核對雜湊，在離線瀏覽器中重開並可開始測驗。 |
| `no-student-records` | 以乾淨測試設定檔開啟，姓名欄空白且無續答紀錄，檔案只有題庫與測驗設定。 |

上述七項都實測通過時，在本次 run 寫入瀏覽器報告，包含 `status:"passed"`、`testedAt`、`tester`、`checks`（以表列鍵記錄 `"passed"`），以及 `bankSha256`、`frameworkSha256`、`htmlSha256`。題庫與候選 HTML 使用原始位元組計算，Framework 依正式建置所用的 UTF-8 文字計算（忽略 BOM，保留換行）。若候選內容改動，重新驗收相符版本。未測項目不得填通過，使用 `--browser-unverified-reason` 說明具體限制。

```powershell
python tools/release_quiz.py runs/new-unit/bank.json output/v4.3/Voc_System_v2.2_Framework.html runs/new-unit/release-001 --progress runs/new-unit/progress.json --browser-report runs/new-unit/browser-report.json
```

只有此命令建出的 `release-001/quiz.html` 才正式交付。核對 `release.json` 的狀態、題數／涵蓋率、審查進度及 HTML 雜湊。瀏覽器驗收範圍以實測項目為準，例如離線重開不涵蓋需要外部程式庫的複習 ZIP 或 PDF 匯出。

維護時執行測試：

```powershell
python tools/test_tools.py
python tools/test_release.py
node tools/test_runtime.cjs
```

Framework 是待填題庫的範本，直接開啟空範本會顯示題庫未填提示。請開啟已建置的 Ivy HTML 試用。

新卷先以同一主題庫完成題幹、選項與逐項語言審查，再展開詳解。用 `lexical_cache.py` 無損共用查表證據。手動修改題目後先將相應審查狀態改為 pending／rewrite，在新的 review 或 revise 事件中完成審查並記錄原因。正式驗證 JSON 同時保留分類摘要及逐筆明細。

## 驗收狀態

資料檢查、工具故障案例與 Node VM 邏輯測試已通過。Node 使用 DOM 替身；瀏覽器驗收以各 run 的實測報告為準。

v4.3.1 修補與測試詳見 `output/v4.3.1/check-report.md`。`output/v4.3/` 的報告與 manifest 是原交付包的歷史紀錄，不代表目前 tools 的雜湊；目前啟動檢查以 config/release-lock.json 為準。既有 U25 的 AI 語言審查沿用，目標義項獨立 CEFR 未核實者仍保留 null。

Ivy U26 已依來源快照重新命題。2026-12-11 的 Codex 執行先完成 P1，教師核准 140 題及直接整合後，以十個內部批次完成逐題審查。正式驗證為 5 個 Tier 各 28 題、A～D 各 35 題、140 個目標全覆蓋；隔離 Chrome 通過上表七項。這是新卷實測紀錄，後續每卷依當次來源容量與瀏覽器結果驗收。

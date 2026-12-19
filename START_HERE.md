# v4.3.1 啟動方式

新卷使用 Project 內成套發布的完整工具包、Project Prompt 與 RAG。依 README 將工具包解壓到全新目錄，保留目錄結構，並在實際出題環境驗證三份檔案。

1. 依 README 安裝同次發行的三份 Project 檔案。
2. 使用 Python 3.10 以上與 Node.js；不需安裝 npm 套件。
3. Project 啟動時依 README 執行 `tools/preflight.py`，傳入 Project Prompt 與 RAG 附件原檔，只有 status=ready 才開始。
4. 新命題在 preflight 加上 `--run-dir runs/本次ID --run-id 本次ID` 建立 run。既有草稿需要另開修復 run 時，加 `--repair-reason "實際原因"`，保留舊紀錄。
5. 教師提供教材與單元後，在原網路版 Project 對話完成 P1 來源盤點並存檔，再顯示完整命題參數 Menu，預填連續審查、直接整合及封閉式教材詞庫。國中卷依 CEFR 語境自然加入文法，於同一份 Menu 詢問是否有指定問法或句型。取得教師確認後才配置答位。該對話沿用來源快照和核准紀錄，依設定生成、逐題審查、存檔、驗證及交付 HTML。教師明確要求直接出題、使用預設設定，或續跑已核准題庫時可省略 Menu。ALCAS V2 只讀 README 指定的 Google Sheet，缺少指定資料就重讀同一份原表。接續與發布命令見 README。

每份考卷可在 Menu 設定指定文法融入比例 0%～100% 及學期／主題，啟用時建議 30%。指定句型用於題幹，全卷仍以詞彙與片語作答。命令及來源見 README。

工具包無法取得或驗證時，保存具體錯誤、缺項及進度，在同一 Project 使用同套原檔或封存檔重驗。續跑採用與原工具鎖相符的套件。

Ivy U25 範例可直接開啟，目前使用 Framework 2.2.2。Ivy U26 新卷已在 Codex 完成 140 題審查與正式交付，流程與瀏覽器驗收範圍見 README。

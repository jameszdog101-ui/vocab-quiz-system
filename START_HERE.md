# v4.3.1 啟動方式

新卷使用 GitHub main 同一 commit 的完整鎖定工具與規範，保留目錄結構並記錄 commit。Git 連線受阻時，依 README 用 Connector 取同一提交的文字快照。

1. 將專案指令換成 ChatGPT_Project_Prompt_v4.3.1.txt。
2. 使用 Python 3.10 以上與 Node.js；不需安裝 npm 套件。
3. 在根目錄先執行 `python tools/preflight.py`，只有 status=ready 才開始。
4. 新命題以 `python tools/preflight.py --run-dir runs/本次ID --run-id 本次ID` 建立 run。既有草稿需要另開修復 run 時，加 `--repair-reason "實際原因"`，保留舊紀錄。
5. 新卷先完成 P1 來源盤點，再顯示完整且預填建議值的命題參數 Menu。取得教師確認後，才用 `finalize_bank.py --plan 題數 --seed 本次ID` 配置答位，開始分批生成、審查及存檔。教師明確要求直接出題、使用預設設定，或續跑已核准題庫時可省略 Menu。完整命令見 README，最後由 release_quiz.py 交付。

GitHub 或工具取得受阻時，保存具體錯誤、缺項及進度，暫停受阻階段。專案上傳的 ZIP 不可作工具備援。接續既有題庫時，從 GitHub 取得與原工具鎖相符的 commit。

Ivy U25 可直接開啟，目前使用 Framework 2.2.2。學生可在結果頁匯出複習題 ZIP 與訂正 PDF。U26 原始題庫／HTML 未提供，不能把修補工具說成已修復 U26 全卷。

# v4.3.1 啟動方式

請使用完整同版本儲存庫或工具包，保留原本目錄結構。單獨貼 prompt、只看 README，或只有 Framework 檔案，不能代替實際工具執行。

1. 將專案指令換成 ChatGPT_Project_Prompt_v4.3.1.txt。
2. 使用 Python 3.10 以上與 Node.js；不需安裝 npm 套件。
3. 在根目錄先執行 `python tools/preflight.py`，只有 status=ready 才開始。
4. 新命題以 `python tools/preflight.py --run-dir runs/本次ID --run-id 本次ID` 建立 run。接續已核准草稿時加 `--repair-reason "實際原因"`，不重問設定、不捏造舊時間。
5. 新卷先完成 P1 來源盤點，再顯示完整且預填建議值的命題參數 Menu。取得教師確認後，才用 `finalize_bank.py --plan 題數 --seed 本次ID` 配置答位，開始分批生成、審查及存檔。教師明確要求直接出題、使用預設設定，或續跑已核准題庫時可省略 Menu。完整命令見 README，最後由 release_quiz.py 交付。

GitHub 或工具取得受阻時，保存具體錯誤及缺項。可使用已上傳的同版本完整副本；不得重寫框架、縮減主題庫或改 lock 來繞過檢查。

Ivy U25 可直接開啟，目前使用 Framework 2.2.2。學生可在結果頁匯出複習題 ZIP 與訂正 PDF。U26 原始題庫／HTML 未提供，不能把修補工具說成已修復 U26 全卷。

# Ivy U26 單字與片語測驗｜生成 Log 與失敗分析

稽核日期：2026-12-07。性質：事後重建紀錄，非原始 run_progress.py 日誌。歷史各階段開始、結束及耗時均無可核實紀錄（null）。未修改原始題庫及 HTML。

## 1. 核定設定
RAG v4.3；A2-Context；140 題；完整句 16–18 words；最多一句；四選一；4 Tier 各 35；精簡審核；快速交付並直接整合 Framework v2.2；教材校正及去重已授權。快速交付不代表免除品質驗收。

## 2. 階段紀錄
| 階段 | 狀態 | 證據／限制 |
|---|---|---|
| 來源盤點 | 完成 | Corpus 第 2–144 列，143 筆；來源快照 SHA-256 與本機教材檔一致；未比對即時線上版本 |
| 去重校正 | 完成 | 合併 35/36、46/47、57/69；校正來源列 4、17、52；143 列各映射一次 |
| 確認點 1 | 完成 | 使用者已核定全部設定 |
| 命題 | 草稿完成 | 140 題，4 Tier 各 35；全部 reviewStatus=draft |
| 基礎檢查 | 部分通過 | 四選項互異、單一空格、正解回填一致、答案各 35、無三連同答案 |
| 句長 | 失敗 | 16:1、17:70、18:68、19:1；Q128 超限 |
| 語意審查 | 未完成 | 無逐項理由、無正式審核完成紀錄；下列抽查發現風險 |
| A2-Context | 未核實 | 無語境詞彙證據、例外紀錄及 MOE 初篩資料；目標 CEFR 全部 null（此本身不是 A2-Context 違規） |
| 修訂 | 未完成 | Q128 仍保留；無可核實修訂歷程 |
| 官方驗證 | 未執行 | 原摘要記載未執行 validate_bank.py |
| HTML 輸出 | 草稿完成 | 獨立實作，非 Framework v2.2；未使用 build_quiz.py |
| 驗收 | 部分完成 | 本次重新比對嵌入 JSON 完全一致；Node v22.16.0 --check 通過；無真實瀏覽器驗收 |
| 進度紀錄 | 未執行 | 原摘要記載未執行 run_progress.py，歷史秒數不可追溯 |

## 3. 失敗原因與優先序
| ID | 優先序 | 已確認現象 | 原因／證據限制 | 改善及放行條件 |
|---|---|---|---|---|
| F01 | P0 | 非指定框架 | 先前對話回報執行環境下載 GitHub 受阻；無原始 HTTP 錯誤或權限紀錄，不能判定是私庫權限、網路或檔案傳輸問題。獨立框架替代未經明確降版授權 | 固定 main commit，取得 v2.2 及官方工具的可執行本機副本；核對資料區外一致 |
| F02 | P0 | 140 題全部 draft，主題庫僅 settings/sourceSha256/questions | 缺少 v4.3 結構與語意審核資料：examConfig、coreVocabulary、items、optionChecks、語境證據等；精簡審核被實作為僅列線索 | 補齊主題庫結構及 560 個選項判斷；修訂風險題並執行官方驗證 |
| F03 | P1 | Q128 19 words | 句長檢查雖發現超限，未作為輸出前阻擋條件 | 修為 16–18 words，重審四項及重算全卷 |
| F04 | P0 | 未核實 A2-Context | 無非目標詞彙、文法難度及例外證據；無法由模式名稱推斷合規 | 依 checklist 審查語境、干擾項及文法，例外明列；未知目標 CEFR 保持 null |
| F05 | P1 | 缺完整詳解 | HTML 結果頁只有完整句、教材義項及線索，沒有中文句譯與逐選項詳解 | 主題庫產生詳解並核對結果頁 |
| F06 | P0 | 官方驗證及真實瀏覽器驗收未執行 | 基礎靜態檢查無法代替官方結構檢查或真實操作 | 執行官方工具及瀏覽器測試：全卷/Tier、洗牌、作答位置、交卷、錯題、完整試題、下載、分享、無學生紀錄 |
| F07 | P1 | 無階段耗時與修訂履歷 | 未執行 run_progress.py；不能由檔案時間回推歷史耗時 | 每階段即時紀錄起訖秒數、checkpoint、修訂原因與驗收輸出 |
| F08 | P1 | 未明確阻擋未驗收交付 | 草稿有標示限制，但未完成正式規範仍交付替代 HTML | 建立 draft/validated/released 狀態門檻；未通過只可標為草稿 |

## 4. 具體抽查與修訂候選（未套用）
- Q128：The hotel room was small and dirty, and ________, there was no water to drink or use. 正解 worst of all，19 words。建議改為 The room was small and dirty, and ________, there was no water to drink or use.（18 words，依本次計數規則）；干擾項 For example、By the way 仍須重審，大小寫亦須統一。
- Q138：Teachers often ________ of keeping a large class quiet while helping every student learn something useful. 正解 face the challenge；avoid the task 在文法上成立，語意亦非不可能，應重寫情境或更換干擾項。
- Q134：suggest that we 為預期答案；其餘 forget/deny/doubt that we 的語用需逐一核對，不能單憑句型判定。
- Q007：線索 needs to sit 未在題幹出現，實際為 looks tired and needs rest；應改為原文線索或明確標記推論。
- Q128：線索 no water to drink or wash 與原文 no water to drink or use 不一致。
- 48 題線索不是完整句的連續字串，其中 35 題含省略號、13 題不含省略號且非連續字串：Q007、Q010、Q011、Q023、Q048、Q056、Q062、Q069、Q074、Q087、Q099、Q118、Q128。此為需複核的追溯性提示，不代表 48 題均錯誤。
- 本節僅抽查，非全卷 560 選項完成審核；未斷言所有題目唯一答案或 A2 合規。

## 5. 建議修復路徑
沿用來源快照與核定設定，不重跑 P1、不再次詢問授權。取得同版本工具與框架 → 將既有草稿轉成 v4.3 主題庫 → 逐題四選項審查與 A2-Context 審查 → 修訂並重算 → 官方 validate_bank.py → build_quiz.py → 資料及框架一致性檢查 → 真實瀏覽器驗收 → 交付 HTML、題庫、審核視圖及驗證摘要。從修復開始以 run_progress.py 即時紀錄；歷史耗時保留 null。

## 6. 本次稽核方法與檔案指紋
Python JSON 解析、來源列集合／次數比對、SHA-256、正解回填、字數重新計算（英數詞及內部連字號／撇號）、答案分布、HTML script JSON 比對；Node --check。這些是本次獨立靜態複核，不是官方 v4.3 驗證。未啟動瀏覽器、未驗證線上教材、未重新查閱 GitHub 歷史錯誤。

- `ALCAS V2`：`13a99da091ef8ca0cd60ca74a30b1d6f7b92075e49cf61eac64fa823f3959d2f`
- `Ivy_U26_source_snapshot.json`：`542e3cc1d986d8ae6329be10fd9801ddd921d77039516f944eeefbf54b0844db`
- `Ivy_U26_bank_draft.json`：`e7305522ab98772957f2c5fc8d14a488979e3322506f350c61301e8d8e2fc2d9`
- `Ivy U26 單字與片語測驗.html`：`f9d58815b6e4b3ceb95eb9f1ed2415844232909b1fff4b77be76c6aa95981524`
- `Ivy_U26_review_draft.md`：`fb8167c85bd9db10285c0c771bd7479fb1c37d7957c86943ac6b78820a7de56f`
- `Ivy_U26_validation.txt`：`379bbbf27c28b59a707e5c04597acecb7876e407418d78d7a49818a727724b52`
- `ivywork/template.html`：`9b59483a82c598ad2ae0a2f487c12e120d68ac7d08e935905cbe9ac1942ea5ab`

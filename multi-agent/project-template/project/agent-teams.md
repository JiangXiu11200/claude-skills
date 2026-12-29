# Agent teams 啟動範本

在專案目錄啟動 `claude`, 把範本貼進去, 並替換 `<...>` 的內容

teammate 會載入 CLAUDE.md, 但看不到主對話的歷史, 任務背景要寫進提示

## 1. 新功能或跨模組修改

```text
請建立 agent team 完成以下需求:
<需求、相關目錄、驗收條件>

先用 planner 這個 agent type 產生計畫, 給我確認後再開始實作
確認後建立以下 teammate:
- impl-a: 使用 implementer agent type, 只能修改 <目錄或檔案 A>
- impl-b: 使用 implementer agent type, 只能修改 <目錄或檔案 B>
- tester: 使用 test-writer agent type, 只能修改 tests/

規則:
- 同一個檔案只能由一個 teammate 修改, 共用介面先由你定案再分派
- 你只負責協調, 等 teammate 完成, 不要自己實作
- 實作完成後, 用沒有參與實作的 code-reviewer 審查, 涉及驗證、API 或 SQL 時再加 security-reviewer
- 需要任何連線時先停下來問我, 不得 push
- 最後回報修改內容、測試結果與未解決事項
```

## 2. 原因不明的問題

```text
請建立 agent team 調查以下問題:
<現象、開始時間、影響範圍、log 位置>

建立三個 teammate, 都使用 debugger agent type, 各自負責一個假設:
- hyp-a: <例如 程式邏輯或最近的變更>
- hyp-b: <例如 網路、設備或外部服務>
- hyp-c: <例如 資料庫、排程或資源不足>

請他們互相傳訊息, 嘗試用證據推翻彼此的假設
只調查, 不修改檔案. 需要連線查詢時, 彙整成一份清單一次問我
最後給我根因、證據、已排除的假設與最小修正建議
```

## 3. 遺留系統審查或上線前審查

```text
請建立 agent team 審查 <目錄或 branch>, 只審查, 不修改檔案:
- correctness: 使用 code-reviewer agent type, 看正確性、並行與錯誤處理
- security: 使用 security-reviewer agent type, 看驗證、輸入與機密
- operations: 使用 debugger agent type, 看重啟、斷線、逾時與 log 是否足以排查問題

完成後互相檢查對方的發現, 移除無法說明具體情境的項目
最後依嚴重度合併成一份清單, 並標出建議先處理的三項
```

## 收尾

```text
請所有 teammate 結束, 並列出未完成的任務與目前未 commit 的檔案
```

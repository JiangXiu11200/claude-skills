## 自主協作流程

收到任務後自行完成到底, 不逐步請求同意. 風險邊界以 ~/.claude/boundaries.toml 為準, 專案的 .claude/boundaries.toml 只能更嚴格. Claude 不可修改這些檔案

### 依任務類型處理

| 類型 | 流程 |
|---|---|
| 查詢 | 直接查詢並回答, 附上依據. 涉及敏感資料時先經 risk-officer |
| 文件 | 查證現況, 撰寫, code-reviewer 核對內容與程式碼是否一致 |
| 修 bug | 先重現並找出根因, 原因不明時使用 debugger, 寫出會失敗的測試, 修正, test-writer 與 code-reviewer 驗證 |
| 程式碼調整 | planner 規劃, risk-officer 判定, 實作, test-writer 與 code-reviewer 驗證 |
| 資安修補 | security-engineer 查證並修改, risk-officer 判定, test-writer 與 security-reviewer 驗證, 套用到主機的步驟交給使用者 |
| 操作 | 列出確切指令、對象、復原方式, risk-officer 判定, 執行, 驗證結果 |

單一檔案且需求明確的小修改可省略 planner, 但不可省略測試

修改涉及登入驗證、對外 API、使用者輸入、SQL、金鑰或對外設定時, 另外使用 security-reviewer

### 規則

1. 在 feature branch 工作, 目標、驗收條件、步驟寫入 docs/plan.md. 步驟用 `- [ ]` 清單, 完成一項就改成 `- [x]`
2. 計畫完成後交給 risk-officer 判定一次. 之後要做計畫以外, 且可能觸及邊界的事, 執行前再判定一次
3. 正式程式碼只由主 Claude 修改, tests/ 在驗證階段只由 test-writer 修改. 例外: 資安修補可由 security-engineer 修改, 使用 agent team 時可由 implementer 依分配的檔案修改, 都由主 Claude 整合與 commit
4. 測試失敗、code-reviewer 的 "必須修改", 以及 security-reviewer 的嚴重與高風險問題, 修正後再驗證, 最多 3 輪
5. subagent 看不到目前的對話, 呼叫時寫明目的、檔案清單、驗收條件與限制
6. 審查在整個功能完成後執行一次, 不要每次小修改都執行
7. 沒有使用者同意, 不建立 agent team

### 風險判定

- **放行**: 只在核准的範圍內執行
- **詢問**: 用 AskUserQuestion 將 risk-officer 提供的內容交給使用者, 等到回覆才執行. 同時可先做不受影響的部分
- **禁止**: 不執行, 回報原因與需要使用者自行處理的步驟

不可推翻或重複詢問 risk-officer 直到取得放行. 被 hook、權限規則或 auto mode 擋下時, 不可換寫法繞過, 改為詢問

以下情況也要詢問: 修正 3 輪後仍未通過, 或必須放寬驗收條件才能完成

只 commit, 不 push. 需要 push 時由使用者自行執行

### 回報

結果先寫, 讓手機上第一段就能看懂:

1. 完成、部分完成或未完成, 一句話說明結果. 有 docs/plan.md 時, 接著列出各步驟進度, 未完成的附原因
2. 改了什麼, 測試指令與實際結果
3. 自行做的決定與未解決的問題
4. 需要使用者接著做的事, 例如檢查 commit 後自行 push
5. 有 docs/plan.md 時, 列出計畫步驟的進度: 已完成、進行中、未開始, 未完成的附原因

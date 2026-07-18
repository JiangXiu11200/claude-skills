# claude-skills

個人 Claude Code / Claude Cowork 使用的 Skill 集合，將工程慣例、程式碼風格與部署流程標準化為可執行的指示，讓 Claude 在各專案中維持一致的行為。


## Skills Index

| Skill | 用途 | 主要觸發情境 | 外部參考連結 |
|---|---|---|---|
| [`uv-package-manager`](./uv-package-manager/SKILL.md) | Python 專案一律用 uv 管理；含 ruff 設定、dependency-groups 分組、三種部署情境（連網 / 離線 air-gapped / 需程式碼保護）的同步策略 | 建新專案、裝套件、部署到邊緣裝置 | - [Python 套件管理工具: Astral uv](https://hackmd.io/@MV1MNu9pSWqPmTx9CRvHbA/rJJAiBpzWl) <br> - [Python 程式碼品質管理工具 - Astral Ruff](https://hackmd.io/@MV1MNu9pSWqPmTx9CRvHbA/rJBL5VgKWe) |
| [`testing-python`](./testing-python/SKILL.md) | pytest 單元測試慣例：原子化測試、參數化、fixture、mocking、async 測試、Web API in-memory 測試 | 寫測試、審查測試、除錯測試失敗 |
| [`code-style-python`](./code-style-python/SKILL.md) | Python 程式碼風格規範：註解寫法、符號規則、縮排規則 | 撰寫、審查、重構任何 Python 程式碼（含測試） |
| [`git-commit`](./git-commit/SKILL.md) | Git commit 紀律：約定式提交格式、單一主題原則、機密資訊防護、禁止自動 push | 執行任何 `git commit` 前 |
| [`legacy-refactoring`](./legacy-refactoring/legacy-refactoring.md) | 遺留系統重構方法論：先審查後修改兩階段流程、行為保持鐵律、characterization test 先行、SQL 參數化、疑似死碼標記、安全邊界防護 | 重構、修改、或分析任何遺留專案程式碼時 |
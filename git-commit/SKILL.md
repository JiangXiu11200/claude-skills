---
name: git-commit
description: Git commit 紀律與約定式提交 (Conventional Commits) 規範 - 適用於所有專案的 commit 訊息格式、單一主題原則、以及禁止自動 push 的規則, 執行任何 git commit 前套用
---

# Git Commit 規範

適用於所有專案, 執行任何 `git commit` 前遵循本規範

## 核心規則

1. **一次 commit 一個主題**: 每次只做一種類型的修改, 不同性質的變更 (如 refactor 與 fix) 分開 commit, 不混在同一個 commit 內
  - 執行程序: commit 前必看 `git status` 與 `git diff --staged`, 確認 staged 內容與本次主題一致
  - 禁止無差別 `git add -A` / `git add .`, 一律指定檔案 stage; 工作目錄混有多個主題時分批處理, 無法拆分時詢問開發者
  - 禁止 commit 與本次任務無關的檔案 (編輯器設定、暫存檔、開發者自己改到一半的檔案)
2. **commit 後不得執行 push**: 一律由開發者自行決定何時 push, Claude 不主動執行 `git push`, 即使任務描述隱含「完成後上傳」也要先詢問
3. **commit message 說明 WHY**: 主題行描述做了什麼, body (如有) 說明為什麼改, 不只重述 diff


## 約定式提交格式 (Conventional Commits)

```
<type>(<scope>): <subject>
```

- `<type>`: 必填, 見下表
- `<scope>`: 選填, 用小括號標記修改範圍 (模組名、功能區塊), 如 `feat(auth): ...`
- `<subject>`: 簡短描述, 不加句尾句號

### type 一覽

| type       | 用途                                       |
|------------|--------------------------------------------|
| `feat`     | 新功能                                     |
| `fix`      | 修正 bug                                   |
| `refactor` | 重構 (不改變對外行為)                      |
| `test`     | 新增或修改測試                             |
| `docs`     | 文件變更                                   |
| `style`    | 格式調整 (不影響程式邏輯, 如 ruff format)  |
| `chore`    | 雜項 (相依套件更新、建置設定、CI 調整等)   |
| `perf`     | 效能改善                                   |

### 範例

```
feat(auth): 新增使用者登入失敗次數鎖定機制
fix(parser): 修正日期字串解析時區偏移錯誤
refactor(db): engine.execute 改為 SQLAlchemy 2.0 風格
test(users): 補 /api/users 分頁邊界測試
chore: 更新 uv.lock 相依套件版本
docs(readme): 補充離線部署流程說明
```

## 機密資訊防護

- commit message 內**禁止**出現任何連線資訊 (IP、帳號、密碼、token、金鑰)
- commit 前檢查 staged 內容, 若含疑似機密 (連線字串、credentials), 停下並詢問開發者, 不要直接 commit

## Claude Code 署名

- commit message **保留** Claude Code 署名尾註
- 署名與 body 之間空一行, 不得移除或改寫, 供團隊追溯 AI 產生的 commit

## 執行前檢查清單

- [ ] 這次 staged 的變更只有一個主題
- [ ] type 與 scope 正確反映變更性質與位置
- [ ] message 無機密資訊
- [ ] 未執行 push (除非開發者明確要求)
- [ ] 署名尾註存在且格式正確

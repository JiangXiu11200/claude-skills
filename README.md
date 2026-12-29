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


## Remote Control 設置

[`remote-control/`](./remote-control/) 提供 Claude Code 自主執行任務所需的權限邊界與協作流程。任務在邊界內自動執行，觸及邊界時暫停並請求使用者確認。

邊界控管分為兩層：

- **強制檢查**：`guard.py` 以 PreToolUse hook 形式運作，於 Claude 呼叫 shell、檔案、網路與 MCP 工具前，依 `~/.claude/boundaries.toml` 判定放行、詢問或禁止。判定優先順序為 deny > allow > ask；未符合任何規則時交由 auto mode 判斷。
- **協作流程**：`CLAUDE.md` 依任務類型定義 subagent 分工，包括由 risk-officer 審核計畫、由 test-writer 與 code-reviewer 驗證修改，並限制僅 commit、不 push。

### 目錄結構

```
remote-control/
├── boundaries.toml              # 邊界設定範本（不含真實主機）
├── claude-global/               # 安裝至 ~/.claude 的內容
│   ├── install.py               # 安裝程式
│   ├── files/
│   │   ├── boundaries.toml      # 預設邊界設定，首次安裝時複製至 ~/.claude
│   │   ├── CLAUDE.md            # 協作流程規則
│   │   ├── settings.json        # 權限設定
│   │   ├── hooks/guard.py       # 邊界檢查 hook
│   │   └── agents/*.md          # subagent 定義（8 個）
│   └── tests/test_guard.py      # guard.py 測試
└── project-template/project/    # 專案層級範本
    ├── .claude/settings.json    # 啟用 agent teams
    └── agent-teams.md           # agent team 提示範本
```

### 安裝

前置需求：[uv](https://docs.astral.sh/uv/)。

1. 執行安裝程式：
   ```powershell
   cd remote-control/claude-global
   uv run --no-project --python 3.12 install.py
   ```
2. 於 `~/.claude/boundaries.toml` 的 `[network]` 區段設定需禁止或詢問的主機。正式環境位址僅應寫入此檔，不應寫入 repo 內的 `boundaries.toml`，以免進入版本控制。
3. 重新啟動 Claude Code 以載入 hook 與 agents。

#### 安裝程式的作業內容

覆寫任何既有檔案前，安裝程式會先將其備份至 `~/.claude/backups/multi-agent-<timestamp>/`。

| 對象 | 作業 |
|---|---|
| `~/.claude/agents/`、`~/.claude/hooks/guard.py` | 複製並覆寫 |
| `~/.claude/boundaries.toml` | 僅在不存在時建立，既有檔案保持不變 |
| `~/.claude/CLAUDE.md` | 以 `<!-- multi-agent:begin -->` / `<!-- multi-agent:end -->` 標記區塊寫入流程規則，區塊外內容保留 |
| `~/.claude/settings.json` | 合併設定：指定 auto mode、追加權限規則、註冊 hook |

安裝程式可重複執行，不會產生重複的規則或 hook。

#### 設定的維護

實際生效的邊界設定為 `~/.claude/boundaries.toml`：

- 調整邊界時直接編輯此檔，儲存後即生效。`files/boundaries.toml` 僅於首次安裝時複製，後續修改並重新執行安裝程式不會套用。
- 此檔不在版本控制內，更換電腦或重新安裝前應自行備份。
- Claude 以編輯工具修改任何 `boundaries.toml` 或 `~/.claude/hooks/` 時一律禁止；以 shell 指令修改時需經使用者確認。專案層級的 `.claude/boundaries.toml` 亦須由使用者自行建立。

### 邊界規則 (boundaries.toml)

| 區段 | 檢查對象 | 比對方式 |
|---|---|---|
| `network` | 指令、網址與腳本內容中的 IP 與網域 | IP、CIDR 或網域，支援 `*` 萬用字元 |
| `commands` | shell 指令 | 正規表示式；指令依 `;`、`&&`、`\|` 等分隔符號拆分後逐段比對 |
| `scripts` | 指令所執行腳本的內容 | 正規表示式 |
| `files` | 讀寫的檔案；`ask_write` 僅於寫入時詢問 | 檔名或路徑，支援 `*` 萬用字元 |
| `fields` | 設定檔中異動的欄位 | 欄位名稱，支援 `*` 萬用字元 |
| `tools` | 內建工具與 MCP 工具 | 工具名稱，支援 `*` 萬用字元 |
| `policy` | 需依情境判斷的邊界 | 文字描述，由 risk-officer 判斷，不由 hook 強制執行 |

規則可為字串，或以 `desc` 附加說明。觸發詢問時，確認畫面顯示 `desc` 內容而非正規表示式：

```toml
[commands]
ask = [
  '\bcrontab\b',
  { match = '\bdocker\b.*\bexec\b', desc = "在容器內執行指令" },
]
```

allow 規則的適用限制：

- `scripts` 與 `files.ask_write` 不支援 allow。
- 為防止藉由串接指令繞過詢問，下列情況下 `commands` 的 allow 不生效：指令片段含引號、跳脫字元或 `#`，或整段指令含 `$(`、`<(` 或反引號。

> 專案可另行建立 `.claude/boundaries.toml`，僅能追加 deny 與 ask 規則，無法放寬全域設定。

### 測試

```powershell
cd remote-control/claude-global
uv run --no-project --python 3.12 --with pytest pytest tests -q
```

測試以範本 `remote-control/boundaries.toml` 為設定，不受個人邊界設定影響。

驗證單一指令在現行設定下的判定結果：

```powershell
uv run --no-project --python 3.12 $HOME/.claude/hooks/guard.py --test "docker restart n8n"
```

`--test` 讀取 `guard.py` 上層目錄的 `boundaries.toml`。若改為執行 repo 內的 `files/hooks/guard.py`，讀取的是 `files/boundaries.toml` 而非已安裝的設定；該檔不存在時會回報「邊界檢查失敗」。

---
name: uv-package-manager
description: 所有 Python 專案一律用 uv 管理，不用 pip/venv；程式碼品質一律用 ruff 檢查與格式化。涵蓋新專案建立、日常開發指令、相依套件分組（dev/build-tools）、以及部署到不同環境（連網/離線/需程式碼保護）時的同步策略。
---

# UV 套件管理 — 開發慣例與部署情境判斷

**原則：**
- 任何新的 Python 專案或腳本，一律用 uv 建立與管理，不手動建 venv、不用 pip install。
- 每個專案一定會裝 `ruff`，作為 lint + format 工具，不額外裝 flake8/black/isort。

## 新專案起手式

```bash
uv init <project-name>
cd <project-name>
uv python pin 3.12          # 固定版本，依專案需求改（本專案常用 3.11–3.13）
uv add <主要相依套件>
uv add --dev pytest ruff    # 開發用工具依專案需求增減
```

既有專案：

```bash
uv sync                     # 依 uv.lock 還原環境，不要手動 pip install
```

**`requires-python` 寫法慣例**（`pyproject.toml`）：
```toml
requires-python = ">=3.10,<3.14"   # 區間式：明確宣告測試過的支援範圍（本專案慣例）
```
`.python-version`（`uv python pin` 產生）記錄「這個專案實際跑哪個版本」，`requires-python` 宣告「相容範圍」，兩者目的不同、都要有。上界 `<3.14` 可避免未來新版 Python 出現時，未經測試就被解析器採用。

## 日常開發指令

```bash
uv run python main.py       # 執行，不需要先 activate
uv run pytest               # 跑測試
uv add <package>            # 新增相依套件（自動寫入 pyproject.toml + uv.lock）
uv add --dev <package>      # 新增開發用相依套件
uv remove <package>         # 移除
uv lock                     # 相依套件手動改過 pyproject.toml 後，重新鎖定
uv sync                     # 依 lockfile 還原/更新環境
```

**單次腳本（不想建整個專案）：**
```bash
uv run --with requests python script.py   # 臨時裝一個套件跑一次，不污染任何專案環境
```

## 程式碼品質：ruff（每個專案都要裝）

```bash
uv add --dev ruff           # 一律裝進 dev 群組，不進正式相依套件
```

**固定指令：**
```bash
uv run ruff check . --fix   # 檢查 + 自動修復
uv run ruff format .        # 格式化（等同 black）
```

**固定設定（`pyproject.toml`，line-length 統一 120）：**
```toml
[tool.ruff]
line-length = 120
target-version = "py310"                    # 依 requires-python 最低版本調整
extend-exclude = [".git", ".venv", "logs/"]

[tool.ruff.lint]
select = ["E", "F", "I", "UP", "N"]
# E: pycodestyle  F: Pyflakes  I: isort  UP: pyupgrade  N: pep8-naming
per-file-ignores = { "**/tc_factory.py" = ["F401"] }   # 本地測試用檔案，允許 unused import

[tool.ruff.format]
quote-style = "double"
indent-style = "space"
```

需要對特定路徑（如 `tests/**`、`__init__.py`）放寬規則時，一律用 `per-file-ignores` 集中管理；單行例外才用行尾 `# noqa: E501`，不要反過來。

## 相依套件分組管理（dependency-groups）

用 `--dev` 或 `--group <name>` 區分「正式相依」「開發用」「建置用」三類，避免正式環境裝到不必要的工具：

```bash
uv add --dev ruff pillow              # 開發期工具/輔助套件 → dev
uv add --group build-tools nuitka pyinstaller   # 打包工具 → 獨立的 build-tools 群組
```

對應 `pyproject.toml`：
```toml
[dependency-groups]
build-tools = [
    "nuitka[onefile]>=4.0.2",   # [onefile] extra 已含 nuitka 本體，不需再列一行 nuitka
    "pyinstaller>=6.20.0",
]
dev = [
    "pillow>=12.2.0",
    "ruff>=0.14.6",
]
```

> `pyinstaller` 跟 `nuitka` 屬性相同（都是打包工具，非日常開發依賴），一律歸在 `build-tools`，不要跟 `ruff`/測試工具混在 `dev` 群組。

**依情境同步：**
```bash
uv sync                       # 預設：正式相依 + dev（不含 build-tools）
uv sync --no-dev               # 只裝正式相依（模擬正式環境）
uv sync --group build-tools    # 需要打包時才加裝 nuitka/pyinstaller
```

## 本地路徑相依套件（tc-package / fsmframework / tcp-tools 類型）

目前不嚴格區分 workspace member 與純 local path 依賴，混用；一律用以下方式加入：
```bash
uv add ./path/to/local-package        # 一般本地套件
uv add -e ./path/to/local-package     # 需要邊改邊測時用 editable
```

## 版本控制注意事項

- `pyproject.toml` 與 `uv.lock` **兩個都要 commit**，缺一不可（lockfile 才能確保重現）。
- `.venv/` 一律加進 `.gitignore`，不進版控。

---

# 部署情境判斷

新專案／日常開發用上面的方式即可。以下針對**部署到目標環境**時該用哪種同步方式。判斷依據：目標端能否連網、是否需要保護原始碼。

## 決策流程

```
目標環境能連網？
├─ 能 ── 需要保護原始碼（廠商可連線，但不能讓對方看到 .py）？
│         ├─ 需要 ── 情境 3：打包成執行檔
│         └─ 不需要 ── 情境 1：uv sync 直接安裝
└─ 不能（air-gapped，如 私有無法連上 Internet 的邊緣端系統）
          └─ 情境 2：離線同步
```

---

## 情境 1：開發 / 有網路、無需保護原始碼

直接同步，不需額外處理。

```bash
uv sync                    # 依 pyproject.toml + uv.lock 安裝
uv run python main.py      # 或 uv run pytest 等
```

新增/更新相依套件後記得一起提交：
```bash
uv add <package>
git add pyproject.toml uv.lock
git commit -m "..."  # Ex: chore: update project dependencies
```

---

## 情境 2：離線私有環境（air-gapped，如 ecx-2000 / 無網路 Windows IoT）

**預設做法：搬移 lockfile + wheelhouse（方案 A）**，可控性最高，不受目標機先前快取狀態影響。

> 注意：uv **沒有** `uv pip download` 指令，下載 wheel 這一步要借用真正的 pip（可透過 `uvx pip` 免安裝執行）。

```bash
# 開發機（有網路）
uv lock
uv export --format requirements-txt --no-hashes --no-dev > requirements.txt
uvx pip wheel --only-binary=:all: -r requirements.txt -w ./wheelhouse
# 或用 pip download（效果相同）：
# uvx pip download -r requirements.txt -d ./wheelhouse

# 將 wheelhouse/ + pyproject.toml + uv.lock 一併傳到目標機

# 目標機（離線）
uv sync --frozen --no-dev --no-index --find-links ./wheelhouse
```

**跨平台注意（開發機 ≠ 目標機平台時，如 Linux/macOS 開發 → Windows IoT 目標機）：**
```bash
# 下載時要指定目標平台與 Python 版本，且只抓 binary wheel
uvx pip download -r requirements.txt -d ./wheelhouse \
    --platform win_amd64 --python-version 312 --only-binary=:all:
```
若某套件沒有目標平台的 binary wheel（只有 sdist），`--only-binary=:all:` 會直接報錯——這是好事，提早在開發機發現，而不是到現場才發現目標機編譯不了。

**兩個常見陷阱：**
- **dev 群組要一致**：`uv sync` 預設會連 dev 群組一起解析；若 export 時用了 `--no-dev`，目標機 sync 也必須加 `--no-dev`，否則會因 wheelhouse 缺 dev 套件而解析失敗。
- **目標機的前置條件**：目標機本身要有 uv（單一執行檔，直接複製 binary 過去即可）和對應版本的 Python（離線時 `uv python install` 無法下載，需事先準備或用系統 Python）。

**備選方案（依情況使用，非預設）：**

- **直接搬 `.venv`**：僅適合臨時應急，正式部署一律走方案 A。

  **前置條件（三項全部符合才可用，任一不符就改走方案 A）：**
  1. 作業系統與 CPU 架構完全一致（例如都是 Windows x64）
  2. Python 版本一致（至少到 minor 版本，例如都是 3.12.x）
  3. **base Python 安裝路徑一致**——venv 不含 Python 本體，`.venv/pyvenv.cfg` 的 `home =` 指向開發機的 base Python 路徑（如 `C:\Python312`），目標機的 Python 必須裝在**相同路徑**，否則解壓後連 python 都起不來

  **搬移方式：**
  ```bash
  # Linux 開發機
  tar czf venv.tar.gz .venv
  ```
  ```powershell
  # Windows 開發機
  Compress-Archive -Path .venv -DestinationPath venv.zip
  # 或現場直接 robocopy 整個資料夾
  ```

  **目標機執行方式（重要）：** 不要 activate、不要用 `.venv/Scripts/` 下的 entry-point exe（如 `pytest.exe`），這些都內嵌開發機的絕對路徑，搬過去大多會壞。一律用 `python -m` 形式直接執行：
  ```powershell
  # Windows
  .venv\Scripts\python.exe main.py
  .venv\Scripts\python.exe -m pytest
  ```
  ```bash
  # Linux
  .venv/bin/python main.py
  .venv/bin/python -m pytest
  ```

- **`uv sync --frozen --offline`（僅靠既有全域快取）**：只在目標機**先前連過網路、快取已命中**時才會成功，換版本/新增套件就會失敗。不當主力方案，僅用於本機重跑加速。

---

## 情境 3：非私有環境（廠商可連線）、需保護原始碼

用 uv 管理開發期間的相依套件，**交付前**改用 Nuitka 或 PyInstaller 打包成執行檔，目標端不需要 Python/uv 環境。

```bash
# 開發階段照常用 uv 管理相依套件（不含打包工具）
uv sync

# 交付前才加裝 build-tools 群組（nuitka / pyinstaller）
uv sync --group build-tools

# 打包（擇一）
uv run python -m nuitka --standalone --onefile main.py
# 或
uv run pyinstaller --onefile main.py
```

注意事項：
- Nuitka `--standalone` vs `--onefile`：前者是資料夾（啟動快、易除錯），後者是單一 exe（部署簡單但每次啟動需解壓縮，較慢）。邊緣裝置若在意啟動速度，優先用 `--standalone` + WinSW 常駐。
- 打包後仍需驗證目標機上不含開發期的 `.py` 原始碼、`uv.lock`、`pyproject.toml` 等檔案一併外流。但若是版本檔案，如 `_version.py` 這類無洩漏風險的程式碼，則不在此限，或者當不確定時，直接詢問開發者。

---

## 常見錯誤

- 誤用「直接搬 `.venv`」到不同作業系統或不同 Python 小版本的機器上 → 直接壞掉，改用情境 2 的方案 A。
- 搬 `.venv` 後在目標機 activate 或直接執行 `.venv/Scripts/` 下的 exe → 內嵌的開發機絕對路徑失效而壞掉，一律改用 `python -m` 形式執行。
- 誤以為有 `uv pip download` 指令 → 不存在，下載 wheel 要用 `uvx pip download` 或 `uvx pip wheel`。
- 開發機和目標機平台不同（如 macOS → Windows），下載 wheel 時忘記加 `--platform`/`--only-binary=:all:` → wheelhouse 裡是錯誤平台的 wheel，到現場才發現裝不起來。
- export 用了 `--no-dev` 但目標機 sync 沒加 `--no-dev` → 解析時找不到 dev 套件直接失敗。
- 忘記 `uv lock` 就直接 `export`，導致 requirements.txt 版本與最新程式碼不符。
- 離線環境誤用「僅靠全域快取」同步，換套件版本後才發現快取沒命中，臨時卡住部署。
- 把 `pyinstaller`/`nuitka` 裝進 `dev` 群組，導致一般開發同步（`uv sync`）就順帶裝了不必要的打包工具，拖慢環境建置。
- `ruff` 設定改了 `select` 卻忘記同時檢查 `per-file-ignores` 是否需要對應調整，導致某些本地測試檔案突然被大量報錯。

---
name: code-style-python
description: Python 程式碼風格規範 - 定義註解寫法、符號規則、docstring 格式和程式碼生成標準, 用於撰寫新程式碼 (含測試程式碼)、審查或重構現有程式碼時套用, 與 ruff 互補 (機器可檢查的交給 ruff, 本規範管 ruff 管不到的)
---

# 程式碼風格規範 (Code Style Guide)

本規範定義 Python 程式碼寫法標準, 包括符號、註解、docstring 格式, 以及禁止事項

## 套用時機

- 撰寫新的 Python 程式碼 (含測試程式碼, 測試不是例外)
- 審查或重構現有程式碼
- 生成任何 Python class, function, method, module

## 與 ruff 的分工

**原則: 機器可自動檢查/修復的交給 ruff, 本規範只管 ruff 管不到的部分**

由 ruff 強制執行, 生成程式碼時遵循但不需人工逐條檢查 (設定見 `uv-package-manager` skill):

| 項目 | ruff 規則 |
|------|-----------|
| 縮排 4 格空格, 禁止 tab | format: indent-style = "space" |
| 行長度 120 | line-length = 120 |
| 字串引號用雙引號 `"` | format: quote-style = "double" |
| import 排序與分組 | lint: I (isort) |
| 命名慣例 (snake_case / PascalCase / UPPER_CASE) | lint: N (pep8-naming) |
| `Optional[X]` → `X \| None` 等新語法 | lint: UP (pyupgrade) |
| 未使用的 import / 變數 | lint: F (Pyflakes) |

本規範獨有 (ruff 無法檢查, 生成時必須自行遵守):

- 半形符號與中文句尾規則 (第 1 節)
- 禁止分隔線 (第 2 節)
- 註解與 docstring 格式 (第 3 節)
- 例外處理與 logging 慣例 (第 5, 6 節)

---

## 1. 符號規則 - 強制使用半形

所有程式碼、註解、docstring 中出現的標點符號**一律使用半形**, 且**中文文字結尾不加句號**

### 禁止使用的符號

| 禁止        | 正確替代    | 說明                     |
|-------------|-------------|--------------------------|
| `，`        | `,`         | 逗號用半形               |
| `。`        | (不加)      | 中文句尾不加句號         |
| `.`         | (不加)      | 英文句號在中文語境也不加 |
| `：`        | `:`         | 冒號用半形               |
| `；`        | `;`         | 分號用半形               |
| `（`        | `(`         | 括號用半形               |
| `）`        | `)`         | 括號用半形               |
| `【`        | `[`         | 方括號用半形             |
| `】`        | `]`         | 方括號用半形             |
| `「`        | `"`         | 引號用半形               |
| `」`        | `"`         | 引號用半形               |

**正確範例:**

```python
def parse(self, raw: bytes) -> dict:
    """
    解析 raw bytes, 回傳結構化資料

    Args:
        raw: 單一完整封包的原始 bytes

    Returns:
        解析後的 dict (包含所有訊息欄位)
    """
```

**錯誤範例:**

```python
def parse(self, raw: bytes) -> dict:
    """
    解析 raw bytes，回傳結構化資料。

    Args:
        raw: 單一完整封包的原始 bytes.

    Returns:
        解析後的 dict（包含所有訊息欄位）。
    """
```

---

## 2. 禁止分隔線

**嚴格禁止**在程式碼中使用任何形式的分隔線註解

禁止的寫法:

```python
# 禁止 -------------------------------------------------
# 禁止 ===================================================
# 禁止 ***************************************************
# 禁止 ---
# 禁止 ===
```

正確的視覺分隔方式 - 使用**空行**:

```python
class Example:
    def method_a(self) -> None:
        pass

    def method_b(self) -> None:
        pass

    def method_c(self) -> None:
        pass
```

---

## 3. 註解與 Docstring 格式

### 3.1 Module-level docstring

放在檔案最頂端, import 之前:

```python
"""
FrameParser - 解析 UMRR raw bytes 為 ParsedFrame 結構
"""

from __future__ import annotations

from dataclasses import dataclass
```

### 3.2 Class docstring

緊接在 class 定義之後:

```python
class HealthCheckAPI:
    """
    FastAPI 健康檢查端點實作
    提供服務狀態、資料庫連線與版本資訊的查詢介面
    """
```

### 3.3 Method/Function docstring

使用 Google style, 包含 Args 和 Returns; 若函式會主動 raise 例外, 加上 Raises:

```python
def parse(self, raw: bytes) -> dict:
    """
    解析單一封包 raw bytes

    Args:
        raw: 單一完整封包的原始 bytes

    Returns:
        解析後的結構化資料 (key 為欄位名稱, value 為數值)

    Raises:
        ChecksumError: CRC 驗證失敗時
    """
```

若函式簡單明確, 可用單行 docstring:

```python
def is_valid(self) -> bool:
    """回傳封包是否通過 CRC 驗證"""
```

### 3.4 Inline 註解

僅在 WHY 不明顯時才加, 說明原因而非行為:

```python
message_id = 0x0320  # 4.2.1 硬體狀態 CAN ID, 對應規格書第 42 頁
payload = data[4:-2]  # 去頭 (4 bytes header) 去尾 (2 bytes CRC)
```

不要描述已顯而易見的行為:

```python
# 禁止: 這種無意義的註解
count = count + 1  # 把 count 加 1
```

```python
# 禁止: 這種無意義的註解

# 連線到 PostgreSQL
conn = psycopg2.connect(
    dbname="xxx",
    user="xxx",
    password="xxx",
    host="localhost",
    port="5432"
)
```
---

## 4. Type Hints

所有 function/method 必須加完整型別標注, 使用 Python 3.10+ 語法:

```python
# 正確: 現代語法
def parse(self, raw: bytes) -> dict[str, Any]:
    ...

def get_filter(self) -> MessageType | None:
    ...

# 禁止: 舊式語法
from typing import Optional, Union
def parse(self, raw: bytes) -> Optional[dict]:
    ...
```

例外情況: 如果專案版本低於 3.10, 則詢問使用者是否升級版本, 若否, 則使用舊式語法

> 註: ruff 的 UP 規則會自動修正大部分舊語法, 但生成新程式碼時應直接寫對, 不依賴事後修復

---

## 5. 例外處理

- **禁止 bare except**, 至少捕捉 `Exception`, 且只捕捉能實際處理的例外:

```python
# 正確
try:
    packet = parse_packet(raw)
except ChecksumError:
    logger.warning("封包 CRC 驗證失敗, 丟棄: %s", raw.hex())
    return None

# 禁止: bare except 會吞掉 KeyboardInterrupt / SystemExit
try:
    packet = parse_packet(raw)
except:
    pass
```

- **禁止靜默吞例外** (`except ...: pass`), 至少記 log
- 自訂例外類別命名以 `Error` 結尾 (如 `ChecksumError`, `FrameSyncError`)

---

## 6. Logging 慣例

- 每個模組固定使用 `logger = logging.getLogger(__name__)`, 禁止直接呼叫 `logging.info(...)` 或使用 root logger
- log 訊息使用 **lazy % formatting**, 不用 f-string (避免 log level 未啟用時仍執行字串插值):

```python
logger = logging.getLogger(__name__)

# 正確
logger.debug("收到封包: cmd=0x%04X, addr=0x%04X", cmd, addr)

# 禁止
logger.debug(f"收到封包: cmd=0x{cmd:04X}, addr=0x{addr:04X}")
```

- log 訊息內文同樣遵守第 1 節半形符號規則
- 禁止用 `print()` 做除錯輸出, 一律用 logger (臨時腳本除外)

---

## 7. 其他規則

- **魔術數字必須具名**: 協定欄位長度、位址、逾時秒數等一律定義為模組常數, 並加註解說明來源:

```python
_HEADER_LEN = 4          # 封包標頭固定 4 bytes, 規格書 3.1 節
_SOURCE_ADDR = 0x0200    # 本機來源位址

# 禁止
payload = data[4:-2]     # 4 和 2 是什麼? (若無註解說明即為魔術數字)
```

- 字串格式化優先用 f-string (logging 除外, 見第 6 節), 不用 `%` 或 `.format()`

---

## 8. 程式碼生成檢查清單

生成任何 Python 程式碼前, 確認:

- [ ] 所有符號為半形 (`,` `:` `(` `)`)
- [ ] 中文文字結尾不加句號 (中文或英文句號皆不加)
- [ ] 無任何 `# ---` 或 `# ===` 分隔線
- [ ] Module, class, method 均有 docstring, 會 raise 的函式有 Raises 段
- [ ] Docstring 與 log 訊息內符號使用半形
- [ ] 型別標注使用 `X | None` 而非 `Optional[X]`, 除非專案版本低於 3.10 且使用者知悉並同意
- [ ] 無 bare except, 無靜默吞例外
- [ ] logging 使用 `getLogger(__name__)` + lazy % formatting, 無 print 除錯
- [ ] 無未具名的魔術數字
- [ ] 縮排/引號/命名/import 排序交由 ruff 把關 (`uv run ruff check . --fix && uv run ruff format .`)

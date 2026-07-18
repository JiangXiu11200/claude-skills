---
name: testing-python
description: 使用 pytest 撰寫並評估有效的 Python 測試。適用於撰寫測試、審查測試程式碼、除錯測試失敗、或提升測試覆蓋率時。涵蓋測試設計、fixture、參數化、mocking 與 async 測試。
---

# 撰寫有效的 Python 測試

## 核心原則

1. **所有測試程式碼同樣必須遵循 `code-style` skill 的規範**（註解寫法、符號規則、縮排規則）。
2. 每個測試都應該是**原子的（atomic）**、**自我完備的（self-contained）**，且只測試**單一功能**。一個測試同時測多件事，會更難除錯與維護。

## 測試結構

### 原子化單元測試

每個測試只驗證單一行為。測試名稱應該要能在失敗時直接告訴你「壞掉的是什麼」。若多個 assert 都在驗證同一個行為，放在同一個測試裡是可以的。

```python
# 正確範例：名稱直接說明壞掉的是什麼
def test_user_creation_sets_defaults():
    user = User(name="Alice")
    assert user.role == "member"
    assert user.id is not None
    assert user.created_at is not None

# 正確範例：這個測試失敗時，到底是哪個行為壞了？
def test_user():
    user = User(name="Alice")
    assert user.role == "member"
    user.promote()
    assert user.role == "admin"
    assert user.can_delete_others()
```

### 同一概念的不同變化，用參數化處理

```python
import pytest

@pytest.mark.parametrize("input,expected", [
    ("hello", "HELLO"),
    ("World", "WORLD"),
    ("", ""),
    ("123", "123"),
])
def test_uppercase_conversion(input, expected):
    assert input.upper() == expected
```

### 不同功能用獨立的測試

不要把不相關的行為硬塞進參數化。如果測試邏輯不同，就寫成獨立的測試。

## 專案特定規則

### 不需要 async marker

本專案全域使用 `asyncio_mode = "auto"`，async 測試不需要加裝飾器：

```python
# 正確
async def test_async_operation():
    result = await some_async_function()
    assert result == expected

# 錯誤 —— 不要加這個
@pytest.mark.asyncio
async def test_async_operation():
    ...
```

### import 一律放在模組頂端

所有 import 都放在檔案最上方：

```python
# 正確
import pytest
from httpx import ASGITransport, AsyncClient

from myapp.main import app

async def test_something():
    ...

# 錯誤 —— 不要在函式內 import
async def test_something():
    from myapp.main import app  # 不要這樣做
    ...
```

### Web API 測試使用 in-memory 方式，不起真實伺服器

測試 API 時直接把 app 物件掛給測試 client，在記憶體內走完 request/response，不開 port、不經過網路：

```python
# FastAPI / ASGI（async）
from httpx import ASGITransport, AsyncClient

from myapp.main import app

async def test_get_parking_status():
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        resp = await client.get("/api/parking/status")
        assert resp.status_code == 200
        assert resp.json()["available"] >= 0
```

```python
# Flask（sync）
from myapp import create_app

def test_get_parking_status():
    app = create_app(testing=True)
    with app.test_client() as client:
        resp = client.get("/api/parking/status")
        assert resp.status_code == 200
        assert resp.get_json()["available"] >= 0
```

只有在明確要測試網路層行為（連線逾時、TCP framing、重連機制等）時，才起真實的 server／socket——這類跨元件測試依 `integration-testing-iot` skill 處理。

### 純函式／協程的測試範例

大多數邏輯應該抽成可直接測試的純函式或協程，不依賴 I/O：

```python
import pytest

from myapp.parser import parse_packet

def test_parse_packet_extracts_command_code():
    raw = bytes.fromhex("AA5F1C0002000101")
    packet = parse_packet(raw)
    assert packet.command == 0x5F1C
    assert packet.addr == 0x0200

async def test_evaluator_returns_pass_when_all_conditions_met(evaluator):
    result = await evaluator.evaluate(phase_id=2)
    assert result.passed is True
```

### 複雜資料結構用 inline snapshot

測試 JSON schema 或複雜結構時，使用 `inline-snapshot`：

```python
from inline_snapshot import snapshot

def test_schema_generation():
    schema = generate_schema(MyModel)
    assert schema == snapshot()  # 第一次執行時會自動填入
```

相關指令：
- `pytest --inline-snapshot=create` —— 填入空白的 snapshot
- `pytest --inline-snapshot=fix` —— 有意變更後更新 snapshot

## Fixture

### 優先使用 function scope 的 fixture

```python
@pytest.fixture
def client():
    return Client()

async def test_with_client(client):
    result = await client.ping()
    assert result is not None
```

### 檔案操作使用 `tmp_path`

```python
def test_file_writing(tmp_path):
    file = tmp_path / "test.txt"
    file.write_text("content")
    assert file.read_text() == "content"
```

## Mocking

### 在邊界處 mock

```python
from unittest.mock import patch, AsyncMock

async def test_external_api_call():
    with patch("mymodule.external_client.fetch", new_callable=AsyncMock) as mock:
        mock.return_value = {"data": "test"}
        result = await my_function()
        assert result == {"data": "test"}
```

### 不要 mock 自己擁有的程式碼

盡可能用真實實作來測試自己的程式碼。要 mock 的是外部服務，不是內部類別。

## 測試命名

使用能說明情境的描述性名稱：

```python
# 好
def test_login_fails_with_invalid_password():
def test_user_can_update_own_profile():
def test_admin_can_delete_any_user():

# 壞
def test_login():
def test_update():
def test_delete():
```

## 錯誤情境測試

```python
import pytest

def test_raises_on_invalid_input():
    with pytest.raises(ValueError, match="must be positive"):
        calculate(-1)

async def test_async_raises():
    with pytest.raises(ConnectionError):
        await connect_to_invalid_host()
```

## 執行測試

```bash
uv run pytest -n auto              # 平行執行所有測試
uv run pytest -n auto -x           # 遇到第一個失敗就停止
uv run pytest path/to/test.py      # 執行特定檔案
uv run pytest -k "test_name"       # 執行符合關鍵字的測試
uv run pytest -m "not integration" # 排除 integration 測試
```

## 檢查清單

提交測試前確認：
- [ ] 每個測試只測一件事
- [ ] 沒有 `@pytest.mark.asyncio` 裝飾器
- [ ] import 都在模組頂端
- [ ] 測試名稱具描述性
- [ ] Web API 測試使用 in-memory 方式（不起真實 server），除非在測網路層行為
- [ ] 同一行為的變化用參數化
- [ ] 不同行為用獨立測試

"""
將多 AI 協作與邊界設定安裝到 ~/.claude

執行: uv run --no-project --python 3.12 install.py
"""

import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

SOURCE = Path(__file__).resolve().parent / "files"
TARGET = Path.home() / ".claude"
BEGIN = "<!-- multi-agent:begin -->"
END = "<!-- multi-agent:end -->"
HOOK_TIMEOUT_SECONDS = 15
HOOK_MATCHER = "^(Bash|PowerShell|Monitor|WebFetch|WebSearch|Read|Edit|Write|NotebookEdit|Grep|Glob|mcp__.*)$"


def backup(path: Path, stamp: str) -> None:
    """備份既有檔案"""
    if path.is_file():
        folder = TARGET / "backups" / f"multi-agent-{stamp}"
        destination = folder / path.relative_to(TARGET)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(path, destination)


def merge_settings(current: dict[str, Any], uv_path: str) -> dict[str, Any]:
    """將權限與 hook 合併到既有設定, 重複執行不會產生重複項目"""
    ours = json.loads((SOURCE / "settings.json").read_text(encoding="utf-8"))["permissions"]
    permissions = current.setdefault("permissions", {})
    permissions["defaultMode"] = ours["defaultMode"]
    for key in ("allow", "deny"):
        permissions[key] = list(dict.fromkeys([*permissions.get(key, []), *ours[key]]))
    guard = str(TARGET / "hooks" / "guard.py")
    hook = {
        "type": "command",
        "command": uv_path,
        "args": ["run", "--no-project", "--python", "3.12", guard],
        "timeout": HOOK_TIMEOUT_SECONDS,
        "onFailure": "block",
    }
    groups = current.setdefault("hooks", {}).setdefault("PreToolUse", [])
    groups[:] = [group for group in groups if guard not in json.dumps(group, ensure_ascii=False).replace("\\\\", "\\")]
    groups.append({"matcher": HOOK_MATCHER, "hooks": [hook]})
    return current


def main() -> int:
    """執行安裝"""
    uv_path = shutil.which("uv")
    if not uv_path:
        print("找不到 uv, 請先安裝")
        return 1
    settings_path = TARGET / "settings.json"
    # 先解析設定, 格式錯誤時在修改任何檔案之前就停止
    current = json.loads(settings_path.read_text(encoding="utf-8")) if settings_path.is_file() else {}
    settings = merge_settings(current, uv_path)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")

    for source in [*(SOURCE / "agents").glob("*.md"), SOURCE / "hooks" / "guard.py"]:
        destination = TARGET / source.relative_to(SOURCE)
        backup(destination, stamp)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)

    boundaries = TARGET / "boundaries.toml"
    if boundaries.exists():
        print("保留既有的 boundaries.toml")
    else:
        shutil.copy2(SOURCE / "boundaries.toml", boundaries)

    memory = TARGET / "CLAUDE.md"
    backup(memory, stamp)
    text = memory.read_text(encoding="utf-8") if memory.is_file() else ""
    text = re.sub(f"{re.escape(BEGIN)}.*?{re.escape(END)}\n?", "", text, flags=re.DOTALL).rstrip()
    block = f"{BEGIN}\n{(SOURCE / 'CLAUDE.md').read_text(encoding='utf-8').strip()}\n{END}\n"
    memory.write_text(f"{text}\n\n{block}" if text else block, encoding="utf-8")

    backup(settings_path, stamp)
    settings_path.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"安裝完成: {TARGET}")
    print(f"邊界設定檔: {boundaries}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

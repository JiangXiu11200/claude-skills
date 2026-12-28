"""
Claude Code PreToolUse hook - 依 boundaries.toml 強制執行邊界

檢查方式: python guard.py --test "curl http://192.168.1.10"
"""

import difflib
import fnmatch
import ipaddress
import json
import os
import re
import sys
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any

HOME_DIR = Path(__file__).resolve().parent.parent
GLOBAL_CONFIG = HOME_DIR / "boundaries.toml"
SECTIONS = ("network", "commands", "scripts", "files", "fields", "tools")
SHELL_TOOLS = {"Bash", "PowerShell", "Monitor"}
WRITE_TOOLS = {"Edit", "Write", "NotebookEdit"}
SCRIPT_SUFFIXES = {".py", ".sh", ".ps1", ".bat", ".js", ".ts", ".sql"}
MAX_SCRIPT_BYTES = 1_000_000  # 避免大型檔案拖慢每次工具呼叫
BLOCK_EXIT_CODE = 2  # Claude Code 規定 exit 2 代表阻擋

IP_RE = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.]*\d)")
HOST_RE = re.compile(r"(?<![\w.-])(?:[a-z0-9-]+\.)+[a-z][a-z0-9-]*", re.IGNORECASE)
TOKEN_RE = re.compile(r"""[\s"'`;|&<>()=,@]+""")
KEY_RE = re.compile(r"""^\s*(?:-\s+)?(?:export\s+)?["']?([A-Za-z_][\w.-]*)["']?\s*[:=]""")
CONF_KEY_RE = re.compile(r"^\s*([A-Za-z_]\w*)\s+\S")
SHELL_EDIT_RE = re.compile(r"\b(sed|perl)\s+-\w*i|\btee\b|\byq\b.*\s-i|Set-Content|Out-File", re.IGNORECASE)
SELF_RE = re.compile(r"boundaries\.toml|\.claude[/\\]+(hooks|settings)", re.IGNORECASE)
READ_ONLY_RE = re.compile(r"^\s*(cat|ls|head|tail|less|grep|rg)\b[^;|&><`$\n]*$")
CONTINUATION_RE = re.compile(r"[\\`]\r?\n")  # bash 與 PowerShell 的行尾接續
SUBSHELL_RE = re.compile(r"\$\(|<\(|`")  # 指令內還會執行其他指令, 不能套用 allow
ALLOW_UNSAFE_RE = re.compile(r"[\\#'\"]")  # 跳脫、註解與引號可能讓片段切錯, 不套用 allow
HEREDOC_RE = re.compile(r"<<")
INDIRECT_RE = re.compile(
    r"^\s*(\$|&\s|\.\s|eval\b|source\b|alias\b|function\b|Set-Alias\b|New-Alias\b|iex\b|Invoke-Expression\b)",
    re.IGNORECASE,
)
SEPARATORS = ";|&\n"
MAX_REASONS = 3
MAX_FRAGMENT = 60

Finding = tuple[str, str]
Config = dict[str, Any]
Rule = str | dict[str, str]  # 規則可寫成字串, 或 { match = "...", desc = "白話說明" }
Matcher = Callable[[str, str], str | None]


def load_config(cwd: Path) -> Config:
    """
    載入全域邊界, 並追加專案邊界

    Args:
        cwd: Claude 目前的工作目錄

    Returns:
        合併後的設定, 專案只能追加 deny 與 ask 類規則

    Raises:
        OSError: 全域設定檔不存在或無法讀取時
        tomllib.TOMLDecodeError: 設定檔格式錯誤時
        ValueError: 規則格式錯誤時
    """
    config: Config = tomllib.loads(GLOBAL_CONFIG.read_text(encoding="utf-8"))
    for name in SECTIONS:
        config.setdefault(name, {})
    for folder in (cwd, *cwd.parents):
        path = folder / ".claude" / "boundaries.toml"
        if not path.is_file() or path.resolve() == GLOBAL_CONFIG:
            continue
        project = tomllib.loads(path.read_text(encoding="utf-8"))
        for name in SECTIONS:
            for key in ("deny", "ask", "ask_write", "files"):
                extra = project.get(name, {}).get(key, [])
                config[name][key] = [*config[name].get(key, []), *extra]
    # 規則寫錯時立即阻擋, 不要等到被比對到才發現
    for name in SECTIONS:
        for key in ("deny", "ask", "allow", "ask_write"):
            for rule in config[name].get(key, []):
                rule_parts(rule)
    return config


def shorten(text: str) -> str:
    """將片段壓成一行並截短, 讓確認畫面容易閱讀"""
    text = " ".join(text.split())
    return text if len(text) <= MAX_FRAGMENT else f"{text[: MAX_FRAGMENT - 3]}..."


def short_path(path: str) -> str:
    """只顯示路徑最後兩層"""
    return "/".join(path.replace("\\", "/").rstrip("/").split("/")[-2:])


def rule_parts(rule: Rule) -> tuple[str, str]:
    """
    取出規則的比對內容與白話說明

    Raises:
        ValueError: 規則格式錯誤時, 例如 dict 缺少 match 或鍵名寫錯. 由 main 一律阻擋
    """
    if isinstance(rule, str) and rule:
        return rule, ""
    if isinstance(rule, dict):
        pattern, desc = rule.get("match"), rule.get("desc", "")
        if isinstance(pattern, str) and pattern and isinstance(desc, str) and set(rule) <= {"match", "desc"}:
            return pattern, desc
    raise ValueError(f"規則格式錯誤: {rule!r}, 應為字串或 {{ match = '...', desc = '...' }}")


def find_rule(rules: list[Rule], value: str, matches: Matcher) -> tuple[str, str] | None:
    """
    找出第一條符合的規則

    Returns:
        (符合的片段, 規則的白話說明), 沒有符合時為 None
    """
    for rule in rules:
        pattern, desc = rule_parts(rule)
        if (hit := matches(pattern, value)) is not None:
            return hit, desc
    return None


def judge(
    rules: Config, value: str, matches: Matcher, describe: Callable[[str], str], use_allow: bool = True
) -> Finding | None:
    """
    依 deny > allow > ask 的順序判定單一對象

    Args:
        rules: 含 deny、allow、ask 的規則
        value: 要判定的對象
        matches: 比對函式, 符合時回傳符合的片段
        describe: 規則沒有 desc 時, 由符合的片段產生白話說明
        use_allow: 是否套用 allow 例外

    Returns:
        (deny 或 ask, 白話原因), 沒有符合時為 None
    """
    if found := find_rule(rules.get("deny", []), value, matches):
        return "deny", found[1] or describe(found[0])
    if use_allow and find_rule(rules.get("allow", []), value, matches):
        return None
    if found := find_rule(rules.get("ask", []), value, matches):
        return "ask", found[1] or describe(found[0])
    return None


def match_regex(pattern: str, value: str) -> str | None:
    """不分大小寫的正規表示式比對"""
    match = re.search(pattern, value, re.IGNORECASE | re.DOTALL)
    return shorten(match.group(0)) if match else None


def match_name(pattern: str, value: str) -> str | None:
    """不分大小寫的萬用字元比對"""
    return value if fnmatch.fnmatchcase(value.lower(), pattern.lower()) else None


def match_network(pattern: str, value: str) -> str | None:
    """比對 IP、網段或網域"""
    try:
        network = ipaddress.ip_network(pattern, strict=False)
    except ValueError:
        return match_name(pattern, value)
    try:
        return value if ipaddress.ip_address(value) in network else None
    except ValueError:
        return None


def match_path(pattern: str, value: str) -> str | None:
    """比對檔名或路徑"""
    path = value.replace("\\", "/")
    if "/" not in pattern:
        return value if match_name(pattern, path.rstrip("/").rsplit("/", 1)[-1]) is not None else None
    expanded = os.path.expanduser(pattern).replace("\\", "/")
    hit = match_name(expanded, path) is not None or match_name(expanded, f"/{path}") is not None
    return value if hit else None


def check_network(config: Config, text: str) -> list[Finding | None]:
    """檢查文字中出現的 IP 與網域"""
    targets = dict.fromkeys(IP_RE.findall(text) + HOST_RE.findall(text))
    return [judge(config["network"], target, match_network, lambda hit: f"連線到 {hit}") for target in targets]


def check_path(config: Config, path: str, writing: bool) -> list[Finding | None]:
    """檢查檔案路徑, 並解析 symlink 的實際位置"""
    candidates = dict.fromkeys([path, str(Path(path).resolve())])
    action = "修改" if writing else "讀取"
    found = [
        judge(config["files"], item, match_path, lambda hit: f"{action}敏感檔案 {short_path(hit)}")
        for item in candidates
    ]
    if writing:
        rules = {"ask": config["files"].get("ask_write", [])}
        found += [
            judge(rules, item, match_path, lambda hit: f"修改部署或服務設定 {short_path(hit)}") for item in candidates
        ]
    return found


def is_config_file(config: Config, path: str) -> bool:
    """回傳檔案是否屬於需要檢查欄位的設定檔"""
    return any(match_path(pattern, path) is not None for pattern in config["fields"].get("files", []))


def line_keys(lines: list[str], index: int, is_conf: bool) -> list[str]:
    """
    找出某一行所屬的欄位, 包含上層欄位

    Args:
        lines: 檔案的所有行
        index: 要查的行
        is_conf: 是否為 nginx 這類以空白分隔的格式

    Returns:
        該行與所有上層的欄位名稱
    """
    keys: list[str] = []
    limit = None
    for position in range(index, -1, -1):
        line = lines[position]
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(line) - len(line.lstrip())
        is_item = stripped.startswith("-")
        # YAML 允許清單項目與上層欄位縮排相同
        if limit is not None and not (indent < limit[0] or (indent == limit[0] and limit[1] and not is_item)):
            continue
        match = KEY_RE.match(line) or (CONF_KEY_RE.match(line) if is_conf else None)
        if match:
            keys.append(match.group(1))
        limit = (indent, is_item)
    return keys


def check_fields(config: Config, path: str, before: str, after: str) -> list[Finding | None]:
    """檢查設定檔異動的行是否動到受管制的欄位"""
    old, new = before.splitlines(), after.splitlines()
    is_conf = path.lower().endswith(".conf")
    keys: dict[str, None] = {}
    for tag, old_start, old_end, new_start, new_end in difflib.SequenceMatcher(None, old, new, False).get_opcodes():
        if tag == "equal":
            continue
        for lines, start, end in ((old, old_start, old_end), (new, new_start, new_end)):
            for index in range(start, end):
                if lines[index].strip():
                    keys.update(dict.fromkeys(line_keys(lines, index, is_conf)))
    return [
        judge(config["fields"], key, match_name, lambda hit: f"修改 {short_path(path)} 的 {hit} 設定") for key in keys
    ]


def check_write(config: Config, tool: str, data: dict[str, Any], path: Path) -> list[Finding | None]:
    """檢查檔案修改"""
    if path.resolve().is_relative_to(HOME_DIR / "hooks") or path.name == "boundaries.toml":
        return [("deny", "邊界設定與檢查程式只能由使用者修改")]
    if path.name in {"settings.json", "settings.local.json"} and path.parent.name == ".claude":
        return [("ask", f"修改 Claude 權限設定 {short_path(str(path))}")]
    found = check_path(config, str(path), writing=True)
    if tool == "NotebookEdit" or not is_config_file(config, str(path)):
        return found
    before = path.read_text(encoding="utf-8", errors="replace") if path.is_file() else ""
    if tool == "Write":
        after = data.get("content", "")
    else:
        count = -1 if data.get("replace_all") else 1
        after = before.replace(data.get("old_string", ""), data.get("new_string", ""), count)
    return found + check_fields(config, str(path), before, after)


def check_script(config: Config, name: str, script: Path) -> list[Finding | None]:
    """檢查指令提到的腳本內容"""
    if script.stat().st_size > MAX_SCRIPT_BYTES:
        return [("ask", f"腳本 {name} 過大, 無法檢查內容")]
    content = script.read_text(encoding="utf-8", errors="replace")
    found = check_network(config, content) if config["network"].get("scan_scripts") else []
    for kind in ("deny", "ask"):
        for rule in config["scripts"].get(kind, []):
            pattern, desc = rule_parts(rule)
            if match := re.search(pattern, content, re.IGNORECASE | re.MULTILINE):
                found.append((kind, desc or f"使用 {shorten(match.group(0))}"))
    return [(item[0], f"執行腳本 {name}, 腳本會{item[1]}") if item else None for item in found]


def split_segments(command: str) -> list[str]:
    """
    將指令依 ; && || | & 與換行切成片段, 引號內與 2>&1 這類重新導向不切

    Args:
        command: 完整指令

    Returns:
        非空白的片段, 引號沒有成對時其餘部分視為同一個片段
    """
    text = CONTINUATION_RE.sub(" ", command)
    segments: list[str] = []
    current: list[str] = []
    quote = ""
    index = 0
    while index < len(text):
        char = text[index]
        if quote:
            current.append(char)
            if char == "\\" and quote == '"' and index + 1 < len(text):
                current.append(text[index + 1])
                index += 1
            elif char == quote:
                quote = ""
        elif char == "\\" and index + 1 < len(text):
            # 跳脫的字元 (例如 \; \|) 是字面字元, 不切開
            current.append(char + text[index + 1])
            index += 1
        elif char in "'\"":
            quote = char
            current.append(char)
        elif char in SEPARATORS and not (
            char == "&" and ((current and current[-1] in "<>") or text[index + 1 : index + 2] == ">")
        ):
            segments.append("".join(current))
            current = []
        else:
            current.append(char)
        index += 1
    segments.append("".join(current))
    return [segment.strip() for segment in segments if segment.strip()]


def check_commands(config: Config, command: str) -> list[Finding | None]:
    """
    檢查指令規則

    deny 同時比對整串指令與各片段, 確保不比整串比對寬鬆
    ask 與 allow 逐片段比對, 避免規則跨過管線比對到其他指令的參數,
    也避免在允許的指令後面串接其他指令來繞過詢問.
    有 heredoc 或間接呼叫 (變數、別名、eval) 時, 指令可能跨片段組成, ask 另外比對整串指令
    """
    rules = config["commands"]

    def describe(hit: str) -> str:
        return f"執行 {hit}"

    segments = split_segments(command)
    found = [judge({"deny": rules.get("deny", [])}, command, match_regex, describe)]
    if HEREDOC_RE.search(command) or any(INDIRECT_RE.match(segment) for segment in segments):
        found.append(judge({"ask": rules.get("ask", [])}, command, match_regex, describe))
    # 有命令替換時, 整串指令都不套用 allow
    subshell = SUBSHELL_RE.search(command)
    for segment in segments:
        use_allow = not subshell and not ALLOW_UNSAFE_RE.search(segment)
        found.append(judge(rules, segment, match_regex, describe, use_allow=use_allow))
    return found


def check_shell(config: Config, command: str, cwd: Path) -> list[Finding | None]:
    """檢查 shell 指令, 包含指令提到的檔案與腳本"""
    found = check_network(config, command)
    found += check_commands(config, command)
    if SELF_RE.search(command) and not READ_ONLY_RE.match(command):
        found.append(("ask", "指令提到 Claude 邊界或權限設定"))
    edits = SHELL_EDIT_RE.search(command)
    for token in filter(None, TOKEN_RE.split(command)):
        found.append(judge(config["files"], token, match_path, lambda hit: f"存取敏感檔案 {short_path(hit)}"))
        if edits and is_config_file(config, token):
            found.append(("ask", f"用指令修改設定檔 {short_path(token)}, 無法確認動到哪些欄位"))
        script = cwd / os.path.expanduser(token)
        if script.suffix.lower() in SCRIPT_SUFFIXES and script.is_file() and not READ_ONLY_RE.match(command):
            found += check_script(config, token, script)
    return found


def evaluate(event: dict[str, Any]) -> Finding | None:
    """
    判定一次工具呼叫

    Args:
        event: Claude Code 傳入的 PreToolUse 事件

    Returns:
        (deny 或 ask, 原因), 沒有觸及邊界時為 None
    """
    cwd = Path(event.get("cwd") or os.getcwd())
    config = load_config(cwd)
    tool: str = event.get("tool_name", "")
    data: dict[str, Any] = event.get("tool_input") or {}
    raw_path = data.get("file_path") or data.get("notebook_path") or data.get("path")
    if not isinstance(raw_path, str):  # MCP 工具的 path 參數可能不是路徑
        raw_path = None
    if tool in SHELL_TOOLS:
        found = check_shell(config, data.get("command", ""), cwd)
    elif tool == "WebFetch":
        found = check_network(config, data.get("url", ""))
    elif tool in WRITE_TOOLS and raw_path:
        found = check_write(config, tool, data, cwd / raw_path)
    else:
        found = check_path(config, str(cwd / raw_path), writing=False) if raw_path else []
        if isinstance(data.get("glob"), str) and data["glob"]:
            found.append(judge(config["files"], data["glob"], match_path, lambda hit: f"搜尋敏感檔案 {hit}"))
    found.append(judge(config["tools"], tool, match_name, lambda hit: f"使用工具 {hit}"))
    if tool.startswith("mcp__"):
        found += check_network(config, json.dumps(data, ensure_ascii=False))
    hits = [item for item in found if item]
    for decision in ("deny", "ask"):
        reasons = list(dict.fromkeys(reason for kind, reason in hits if kind == decision))
        if reasons:
            return decision, summarize(reasons)
    return None


def summarize(reasons: list[str]) -> str:
    """將原因合併成一句話, 超過上限時只列前幾項"""
    text = "、".join(reasons[:MAX_REASONS])
    if len(reasons) > MAX_REASONS:
        text += f" 等 {len(reasons)} 項"
    return text


def main() -> int:
    """執行 hook, 任何錯誤都以阻擋處理"""
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    try:
        if sys.argv[1:2] == ["--test"]:
            result = evaluate({"tool_name": "Bash", "tool_input": {"command": sys.argv[2]}})
            print(": ".join(result) if result else "未觸及邊界, 交給 auto mode 判斷")
            return 0
        result = evaluate(json.loads(sys.stdin.buffer.read()))
    except Exception as error:  # 檢查失敗時放行等於沒有邊界, 所以一律阻擋
        print(f"邊界檢查失敗, 已阻擋. 請使用者檢查 {GLOBAL_CONFIG}: {error}", file=sys.stderr)
        return BLOCK_EXIT_CODE
    if result:
        output = {
            "hookEventName": "PreToolUse",
            "permissionDecision": result[0],
            "permissionDecisionReason": f"[邊界] {'已禁止' if result[0] == 'deny' else '需要確認'}: {result[1]}",
        }
        print(json.dumps({"hookSpecificOutput": output}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

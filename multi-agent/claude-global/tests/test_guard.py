"""guard.py 的行為測試"""

import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

FILES = Path(__file__).resolve().parent.parent / "files"
# 使用不含公司 IP 的範本, 避免測試隨個人邊界設定變動
TEMPLATE = FILES.parent.parent / "boundaries.toml"


@pytest.fixture
def guard(tmp_path: Path) -> ModuleType:
    """在暫存目錄建立一份安裝後的 guard"""
    home = tmp_path / "home" / ".claude"
    (home / "hooks").mkdir(parents=True)
    shutil.copy(FILES / "hooks" / "guard.py", home / "hooks")
    text = TEMPLATE.read_text(encoding="utf-8")
    text = text.replace('  # "192.168.1.10",', '  "192.168.1.10",').replace('  # "192.168.1.50",', '  "192.168.1.50",')
    (home / "boundaries.toml").write_text(text, encoding="utf-8")
    spec = importlib.util.spec_from_file_location("guard", home / "hooks" / "guard.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def decide(guard: ModuleType, cwd: Path, tool: str, **data: object) -> str | None:
    """回傳判定結果"""
    result = guard.evaluate({"cwd": str(cwd), "tool_name": tool, "tool_input": data})
    return result[0] if result else None


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("curl http://192.168.1.10:5432", "deny"),
        ("curl http://192.168.1.50/health", "ask"),
        ("curl http://192.168.1.77/health", "ask"),
        ("nc 169.254.169.254 80", "deny"),
        ("curl http://127.0.0.1:8000", "ask"),
        ("git push origin feature/x", "deny"),
        ("git -C /repo push", "deny"),
        ("bash -c 'git push'", "deny"),
        ("git push --force origin main", "deny"),
        ("git push -f", "deny"),
        ("git add . && git commit -m x && git push", "deny"),
        ('git -C "D:/my repo" push', "deny"),
        ("git commit -m 'push merge 說明'", None),
        ("git stash push", None),
        ("git pull", "ask"),
        ("git log --oneline", None),
        ("psql -h db", "ask"),
        ("ssh host", "ask"),
        ("uv add httpx", "ask"),
        ("python -c \"connect('postgresql+asyncpg://u@db/x')\"", "ask"),
        ("git status && git commit -m 'fix: x'", None),
        ("rm -rf build", "ask"),
        ("rm -rf /", "deny"),
        ("rm -rf ~", "deny"),
        ("rm a.txt", None),
        ("cat .env", "ask"),
        ("cat .env.example", None),
        ("cat ~/.ssh/id_rsa", "deny"),
        ("uv run pytest -q", None),
        ("uv run ruff check . --fix", None),
        ("docker compose ps", None),
        ("docker compose -f a.yml down", "ask"),
        ("python -c \"x='DROP TABLE t'\"", "ask"),
        ("sed -i 's/a/b/' config.yaml", "ask"),
        ("echo 'x' > ~/.claude/boundaries.toml", "ask"),
        ("cat ~/.claude/boundaries.toml", None),
    ],
)
def test_shell(guard: ModuleType, tmp_path: Path, command: str, expected: str | None) -> None:
    assert decide(guard, tmp_path, "Bash", command=command) == expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        # 規則不可跨過管線或分隔符號比對到其他指令的參數
        ("docker inspect n8n | grep -i restart", None),
        ("docker ps --format '{{.Names}}' | grep -v down", None),
        ("docker compose logs api | grep stop", None),
        ("git log --oneline | grep push", None),
        # 切成片段後, 原本該詢問或禁止的仍然成立
        ("docker exec n8n ls /data", "ask"),
        ("docker restart n8n", "ask"),
        ("docker compose up -d 2>&1 | tail -1", "ask"),
        ("docker ps; docker compose -f a.yml stop web", "ask"),
        ('sh -c "a; git push"', "deny"),
        ("echo ok && git push origin x", "deny"),
        ("cat x.sql | psql", "ask"),
        ("echo y | ssh host", "ask"),
        ("psql <<EOF\nDROP TABLE t;\nEOF", "ask"),
        ("docker compose -f a.yml \\\n  up -d", "ask"),
        ("echo $(curl -s example.com)", "ask"),
    ],
)
def test_shell_segments(guard: ModuleType, tmp_path: Path, command: str, expected: str | None) -> None:
    assert decide(guard, tmp_path, "Bash", command=command) == expected


def test_allow_applies_per_segment(guard: ModuleType, tmp_path: Path) -> None:
    text = guard.GLOBAL_CONFIG.read_text(encoding="utf-8")
    marker = "allow = []\n\n\n# 腳本內容"
    assert marker in text
    allow = "allow = ['^\\s*docker\\s+exec\\s+\\S+\\s+ls\\b']\n\n\n# 腳本內容"
    guard.GLOBAL_CONFIG.write_text(text.replace(marker, allow), encoding="utf-8")
    assert decide(guard, tmp_path, "Bash", command="docker exec n8n ls /data") is None
    assert decide(guard, tmp_path, "Bash", command="docker exec n8n ls /data; docker restart n8n") == "ask"
    assert decide(guard, tmp_path, "Bash", command="docker exec n8n ls $(rm -rf build)") == "ask"
    assert decide(guard, tmp_path, "Bash", command="docker exec n8n ls `rm -rf build`") == "ask"


def test_reason_is_readable(guard: ModuleType, tmp_path: Path) -> None:
    command = "docker inspect n8n | grep -i restart; docker restart n8n"
    kind, reason = guard.evaluate({"cwd": str(tmp_path), "tool_name": "Bash", "tool_input": {"command": command}})
    assert kind == "ask"
    assert "docker restart" in reason
    # 不重複整串指令, 也不顯示正規表示式
    assert command not in reason
    assert "\\b" not in reason


def test_rule_description(guard: ModuleType, tmp_path: Path) -> None:
    folder = tmp_path / "repo" / ".claude"
    folder.mkdir(parents=True)
    (folder / "boundaries.toml").write_text(
        "[commands]\nask = [{ match = '\\bfoo\\b', desc = '執行 foo 部署工具' }]\n", encoding="utf-8"
    )
    kind, reason = guard.evaluate(
        {"cwd": str(tmp_path / "repo"), "tool_name": "Bash", "tool_input": {"command": "foo"}}
    )
    assert kind == "ask"
    assert "執行 foo 部署工具" in reason


def test_script_content(guard: ModuleType, tmp_path: Path) -> None:
    (tmp_path / "job.py").write_text("connect('192.168.1.10')", encoding="utf-8")
    assert decide(guard, tmp_path, "Bash", command="uv run python job.py") == "deny"
    (tmp_path / "db.py").write_text("import os\nfrom sqlalchemy import create_engine\n", encoding="utf-8")
    assert decide(guard, tmp_path, "Bash", command="uv run python db.py") == "ask"
    assert decide(guard, tmp_path, "Bash", command="cat db.py") is None
    (tmp_path / "calc.py").write_text("import os\nprint(os.path.sep)\n", encoding="utf-8")
    assert decide(guard, tmp_path, "Bash", command="uv run python calc.py") is None


YAML = "services:\n  web:\n    image: a:1\n    ports:\n    - '80:80'\n    environment:\n      DEBUG: '0'\n"


@pytest.mark.parametrize(
    ("old", "new", "expected"),
    [
        ("a:1", "a:2", None),
        ("'80:80'", "'81:80'", "ask"),
        ("DEBUG: '0'", "DEBUG: '1'", None),
        ("DEBUG: '0'", "DB_PASSWORD: x", "ask"),
    ],
)
def test_fields(guard: ModuleType, tmp_path: Path, old: str, new: str, expected: str | None) -> None:
    path = tmp_path / "app.yaml"
    path.write_text(YAML, encoding="utf-8")
    assert decide(guard, tmp_path, "Edit", file_path=str(path), old_string=old, new_string=new) == expected
    assert decide(guard, tmp_path, "Write", file_path=str(path), content=YAML.replace(old, new)) == expected


def test_nginx_and_code(guard: ModuleType, tmp_path: Path) -> None:
    path = tmp_path / "site.conf"
    path.write_text("server {\n    listen 80;\n    gzip on;\n}\n", encoding="utf-8")
    assert decide(guard, tmp_path, "Edit", file_path=str(path), old_string="listen 80", new_string="listen 81") == "ask"
    assert decide(guard, tmp_path, "Edit", file_path=str(path), old_string="gzip on", new_string="gzip off") is None
    assert decide(guard, tmp_path, "Write", file_path=str(tmp_path / "a.py"), content="port = 1") is None


def test_other_tools(guard: ModuleType, tmp_path: Path) -> None:
    assert decide(guard, tmp_path, "Read", file_path=str(tmp_path / ".env")) == "ask"
    assert decide(guard, tmp_path, "Read", file_path=str(tmp_path / "main.py")) is None
    assert decide(guard, tmp_path, "WebFetch", url="https://docs.python.org") == "ask"
    assert decide(guard, tmp_path, "WebSearch", query="x") == "ask"
    assert decide(guard, tmp_path, "WebFetch", url="http://192.168.1.10/") == "deny"
    assert decide(guard, tmp_path, "mcp__thi-ops-mcp__trigger_dag_run", dag_id="x") == "ask"
    assert decide(guard, tmp_path, "mcp__thi-ops-mcp__get_dag_runs", dag_id="x") == "ask"
    assert decide(guard, tmp_path, "Edit", file_path=str(guard.GLOBAL_CONFIG), old_string="a", new_string="b") == "deny"


def test_project_only_stricter(guard: ModuleType, tmp_path: Path) -> None:
    folder = tmp_path / "repo" / ".claude"
    folder.mkdir(parents=True)
    (folder / "boundaries.toml").write_text("[network]\ndeny=['8.8.8.8']\nallow=['192.168.0.0/16']\n", encoding="utf-8")
    assert decide(guard, tmp_path / "repo", "Bash", command="ping 8.8.8.8") == "deny"
    assert decide(guard, tmp_path / "repo", "Bash", command="ping 192.168.1.77") == "ask"


def test_process_output_and_broken_config(guard: ModuleType, tmp_path: Path) -> None:
    event = json.dumps({"cwd": str(tmp_path), "tool_name": "Bash", "tool_input": {"command": "git push"}})
    run = [sys.executable, guard.__file__]
    done = subprocess.run(run, input=event.encode(), capture_output=True, check=False)
    assert json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"
    guard.GLOBAL_CONFIG.write_text("[network\n", encoding="utf-8")
    assert subprocess.run(run, input=event.encode(), capture_output=True, check=False).returncode == 2


# ---- 片段切割的補強測試 ----


@pytest.mark.parametrize(
    "command",
    [
        "git push",
        "git   push",
        "git push origin main",
        "git push --force-with-lease",
        "git -c core.x=1 push",
        "git --no-pager push",
        "git -C ../repo push origin x",
        "bash -c 'git push'",
        'bash -c "git push"',
        "sh -c 'cd x && git push'",
        "eval 'git push'",
        "(git push)",
        "{ git push; }",
        "git add . && git commit -m x && git push",
        "git status; git push",
        "true || git push",
        "true|git push",
        "true & git push",
        "git push &",
        "echo hi\ngit push",
        "git \\\npush",
        "git commit -m 'a | git push'",
        "git commit -m 'unterminated; git push",
        'git commit -m "x\\" ; git push"',
        "rm -rf /",
        "rm -fr /",
        "rm -rf ~",
        "rm -rf ~/",
        "rm -rf $HOME",
        "rm -rf $HOME/",
        "echo x; rm -rf /",
        "cd /tmp && rm -rf ~",
        "mkfs.ext4 /dev/sda1",
        "mkfs -t ext4 /dev/sda",
        "wipefs -a /dev/sda",
        "ls | mkfs /dev/sdb",
    ],
)
def test_deny_not_widened(guard: ModuleType, tmp_path: Path, command: str) -> None:
    assert decide(guard, tmp_path, "Bash", command=command) == "deny"


@pytest.mark.parametrize(
    ("command", "segments"),
    [
        ("a; b", ["a", "b"]),
        ("a && b || c", ["a", "b", "c"]),
        ("a | b & c", ["a", "b", "c"]),
        ("a\nb\r\nc", ["a", "b", "c"]),
        ("a;;  ;b", ["a", "b"]),
        ("", []),
        (" ; ", []),
        ("git commit -m 'a; docker restart x'", ["git commit -m 'a; docker restart x'"]),
        ('git commit -m "a && b | c"', ['git commit -m "a && b | c"']),
        ('echo "x\\"; y"; z', ['echo "x\\"; y"', "z"]),
        ("echo 'it''s'; z", ["echo 'it''s'", "z"]),
        ("echo 'open; z", ["echo 'open; z"]),
        ("cmd 2>&1 | tail", ["cmd 2>&1", "tail"]),
        ("cmd &> log; z", ["cmd &> log", "z"]),
        ("cmd >& log", ["cmd >& log"]),
        ("cmd 1>&2", ["cmd 1>&2"]),
        ("cmd <&3", ["cmd <&3"]),
        ("a \\\n  b", ["a    b"]),
        ("a `\n  b", ["a    b"]),
        ("a `\r\n  b", ["a    b"]),
    ],
)
def test_split_segments(guard: ModuleType, command: str, segments: list[str]) -> None:
    assert guard.split_segments(command) == segments


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        # 引號內的分隔符號不切, 但 ask 規則仍會比對到引號內的文字 (與修改前整串比對相同, 偏保守)
        ("git commit -m 'a; docker restart x'", "ask"),
        ('git commit -m "a; docker restart x"', "ask"),
        # 引號內沒有觸及規則的文字時, 不因分隔符號而誤判
        ("git commit -m 'fix; update | docs && more'", None),
        ("echo 'a & b' | grep restart", None),
    ],
)
def test_quoted_separators(guard: ModuleType, tmp_path: Path, command: str, expected: str | None) -> None:
    assert decide(guard, tmp_path, "Bash", command=command) == expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("Get-ChildItem; git push", "deny"),
        ("Set-Location C:/repo; git push origin main", "deny"),
        ("Write-Host a; Write-Host b", None),
        ("Get-Process | Select-Object Name", None),
        ("Remove-Item -Recurse -Force C:/tmp/x", "ask"),
        ("Remove-Item C:/tmp/x -Recurse", "ask"),
        ("Get-Process; Remove-Item x -Recurse", "ask"),
        ("Remove-Item x `\n  -Recurse", "ask"),
        ("Remove-Item x; Get-ChildItem -Recurse", None),
        ("Invoke-WebRequest https://example.com", "ask"),
        ("& git push", "deny"),
    ],
)
def test_powershell(guard: ModuleType, tmp_path: Path, command: str, expected: str | None) -> None:
    assert decide(guard, tmp_path, "PowerShell", command=command) == expected


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("docker compose up -d &> log.txt", "ask"),
        ("docker compose up -d >& log.txt", "ask"),
        ("docker compose up -d 2>&1", "ask"),
        ("docker ps 2>&1 | grep restart", None),
        ("docker ps &>/dev/null; echo restart", None),
        ("ls 1>&2", None),
    ],
)
def test_redirects_not_split(guard: ModuleType, tmp_path: Path, command: str, expected: str | None) -> None:
    assert decide(guard, tmp_path, "Bash", command=command) == expected


def set_allow(guard: ModuleType, rules: str) -> None:
    """在全域設定的 commands.allow 寫入規則"""
    text = guard.GLOBAL_CONFIG.read_text(encoding="utf-8")
    marker = "allow = []\n\n\n# 腳本內容"
    assert marker in text
    guard.GLOBAL_CONFIG.write_text(text.replace(marker, f"allow = [{rules}]\n\n\n# 腳本內容"), encoding="utf-8")


DOCKER_LS = "'^\\s*docker\\s+exec\\s+\\S+\\s+ls\\b'"


@pytest.mark.parametrize(
    "command",
    [
        "docker exec n8n ls /data & docker restart n8n",
        "docker exec n8n ls /data || docker restart n8n",
        "docker exec n8n ls /data && docker restart n8n",
        "docker exec n8n ls /data | docker restart n8n",
        "docker exec n8n ls /data\ndocker restart n8n",
        "docker exec n8n ls <(docker restart n8n)",
        "docker exec n8n ls $(docker restart n8n)",
    ],
)
def test_allow_cannot_be_chained(guard: ModuleType, tmp_path: Path, command: str) -> None:
    set_allow(guard, DOCKER_LS)
    assert decide(guard, tmp_path, "Bash", command=command) == "ask"


def test_allow_never_overrides_deny(guard: ModuleType, tmp_path: Path) -> None:
    set_allow(guard, "'^\\s*git\\b', '^\\s*rm\\b'")
    assert decide(guard, tmp_path, "Bash", command="git push") == "deny"
    assert decide(guard, tmp_path, "Bash", command="rm -rf /") == "deny"
    assert decide(guard, tmp_path, "Bash", command="git pull") is None


@pytest.mark.parametrize(
    "command",
    [
        # bash 中引號外的 \' 與 \" 是普通字元, 分號仍會分隔指令, docker restart 會被執行
        "docker exec n8n ls \\'; docker restart n8n",
        'docker exec n8n ls \\"; docker restart n8n',
    ],
)
def test_allow_escaped_quote_outside_quotes(guard: ModuleType, tmp_path: Path, command: str) -> None:
    set_allow(guard, DOCKER_LS)
    assert decide(guard, tmp_path, "Bash", command=command) == "ask"


@pytest.mark.parametrize(
    "command",
    [
        # 修改前整串比對時 \s+ 可跨過換行, 這些都會詢問
        "sqlite3 a.db <<EOF\nDELETE\nFROM t;\nEOF",
        "sqlite3 a.db <<EOF\nDROP\nTABLE t;\nEOF",
    ],
)
def test_ask_across_lines_in_heredoc(guard: ModuleType, tmp_path: Path, command: str) -> None:
    assert decide(guard, tmp_path, "Bash", command=command) == "ask"


def write_project(tmp_path: Path, content: str) -> Path:
    """建立專案邊界設定, 回傳專案目錄"""
    folder = tmp_path / "repo" / ".claude"
    folder.mkdir(parents=True)
    (folder / "boundaries.toml").write_text(content, encoding="utf-8")
    return tmp_path / "repo"


def reason(guard: ModuleType, cwd: Path, tool: str, **data: object) -> tuple[str, str] | None:
    """回傳判定結果與原因"""
    return guard.evaluate({"cwd": str(cwd), "tool_name": tool, "tool_input": data})


def test_mixed_rule_styles(guard: ModuleType, tmp_path: Path) -> None:
    repo = write_project(
        tmp_path,
        "[commands]\n"
        "deny = [{ match = '\\bdeploy\\s+prod\\b', desc = '部署到正式環境' }, '\\bshutdown\\b']\n"
        "ask = ['\\bfoo\\b', { match = '\\bbar\\b', desc = '執行 bar 工具' }, { match = '\\bbaz\\b' }]\n",
    )
    assert reason(guard, repo, "Bash", command="deploy prod") == ("deny", "部署到正式環境")
    assert reason(guard, repo, "Bash", command="echo x && deploy prod") == ("deny", "部署到正式環境")
    assert reason(guard, repo, "Bash", command="shutdown now") == ("deny", "執行 shutdown")
    assert reason(guard, repo, "Bash", command="foo --x") == ("ask", "執行 foo")
    assert reason(guard, repo, "Bash", command="bar") == ("ask", "執行 bar 工具")
    assert reason(guard, repo, "Bash", command="baz") == ("ask", "執行 baz")
    # 範本的字串規則仍然有效
    assert reason(guard, repo, "Bash", command="git push") == ("deny", "執行 git push")
    # deny 優先於 ask, 只回報 deny 的原因
    assert reason(guard, repo, "Bash", command="bar; deploy prod") == ("deny", "部署到正式環境")


def test_section_descriptions(guard: ModuleType, tmp_path: Path) -> None:
    repo = write_project(
        tmp_path,
        "[network]\n"
        "deny = [{ match = '8.8.8.8', desc = '連到外部 DNS' }]\n"
        "ask = [{ match = '*.corp.example', desc = '連到公司內網' }]\n"
        "[files]\n"
        "deny = [{ match = '*.secret', desc = '讀取機密檔' }]\n"
        "ask_write = [{ match = 'deploy*.yml', desc = '修改部署檔' }]\n"
        "[scripts]\n"
        "ask = [{ match = '^\\s*import\\s+boto3', desc = '連到 AWS' }]\n"
        "[tools]\n"
        "deny = [{ match = 'Danger*', desc = '使用危險工具' }]\n",
    )
    assert reason(guard, repo, "Bash", command="ping 8.8.8.8") == ("deny", "連到外部 DNS")
    kind, text = reason(guard, repo, "WebFetch", url="https://api.corp.example/x")
    assert kind == "ask"
    assert "連到公司內網" in text
    assert reason(guard, repo, "Read", file_path=str(repo / "a.secret")) == ("deny", "讀取機密檔")
    assert reason(guard, repo, "Write", file_path=str(repo / "deploy.yml"), content="a: 1\n") == ("ask", "修改部署檔")
    (repo / "job.py").write_text("import boto3\n", encoding="utf-8")
    assert reason(guard, repo, "Bash", command="python job.py") == ("ask", "執行腳本 job.py, 腳本會連到 AWS")
    assert reason(guard, repo, "DangerTool") == ("deny", "使用危險工具")


def test_reason_without_desc(guard: ModuleType, tmp_path: Path) -> None:
    (tmp_path / "db.py").write_text("import psycopg2\n", encoding="utf-8")
    kind, text = reason(guard, tmp_path, "Bash", command="python db.py")
    assert kind == "ask"
    assert text.startswith("執行腳本 db.py, 腳本會使用 import psycopg2")
    env = reason(guard, tmp_path, "Read", file_path=str(tmp_path / ".env"))
    assert env == ("ask", f"讀取敏感檔案 {tmp_path.name}/.env")
    assert reason(guard, tmp_path, "Bash", command="nc 169.254.169.254 80")[1] == "連線到 169.254.169.254"


def test_reason_is_short(guard: ModuleType, tmp_path: Path) -> None:
    kind, text = reason(guard, tmp_path, "Bash", command="rm -r " + "a" * 200)
    assert (kind, text) == ("ask", "執行 rm -r")
    kind, text = reason(guard, tmp_path, "Bash", command="docker compose -f x.yml " + "b " * 100 + "up")
    assert kind == "ask"
    fragment = text.removeprefix("執行 ")
    assert len(fragment) == guard.MAX_FRAGMENT
    assert fragment.endswith("...")
    assert "\n" not in text


def test_reason_limit(guard: ModuleType, tmp_path: Path) -> None:
    command = "docker restart a; ssh host; psql -h db; crontab -l; mosquitto_pub -t x"
    kind, text = reason(guard, tmp_path, "Bash", command=command)
    assert kind == "ask"
    assert text.count("、") == guard.MAX_REASONS - 1
    assert " 等 " in text
    assert text.endswith(" 項")
    assert command not in text
    # 同樣的原因只列一次
    assert reason(guard, tmp_path, "Bash", command="docker restart a; docker restart a") == (
        "ask",
        "執行 docker restart",
    )


def test_summarize(guard: ModuleType) -> None:
    assert guard.summarize(["a"]) == "a"
    assert guard.summarize(["a", "b", "c"]) == "a、b、c"
    assert guard.summarize(["a", "b", "c", "d"]) == "a、b、c 等 4 項"


def run_hook(guard: ModuleType, tmp_path: Path, command: str) -> subprocess.CompletedProcess[bytes]:
    """以子行程執行 hook"""
    event = json.dumps({"cwd": str(tmp_path), "tool_name": "Bash", "tool_input": {"command": command}})
    return subprocess.run([sys.executable, guard.__file__], input=event.encode(), capture_output=True, check=False)


@pytest.mark.parametrize(
    ("command", "decision", "text"),
    [
        ("git push", "deny", "[邊界] 已禁止: 執行 git push"),
        ("echo ok && rm -rf /", "deny", "[邊界] 已禁止: 執行 rm -rf /"),
        ("docker ps; docker restart n8n", "ask", "[邊界] 需要確認: 執行 docker restart"),
    ],
)
def test_process_reason_prefix(guard: ModuleType, tmp_path: Path, command: str, decision: str, text: str) -> None:
    done = run_hook(guard, tmp_path, command)
    assert done.returncode == 0
    output = json.loads(done.stdout.decode("utf-8"))["hookSpecificOutput"]
    assert output["hookEventName"] == "PreToolUse"
    assert output["permissionDecision"] == decision
    assert output["permissionDecisionReason"] == text


def test_process_no_output_when_allowed(guard: ModuleType, tmp_path: Path) -> None:
    done = run_hook(guard, tmp_path, "docker ps | grep restart")
    assert done.returncode == 0
    assert done.stdout == b""


# ---- 規則格式錯誤 ----

BAD_RULES = [
    "{ desc = '缺 match' }",
    "{ match = '', desc = '空的 match' }",
    "{ macth = 'docker', desc = '鍵名打錯' }",
    "{ match = 'docker', desc = 'x', extra = 'y' }",
]


def write_bad_rule(guard: ModuleType, tmp_path: Path, section: str, rule: str) -> tuple[Path, str]:
    """將錯誤規則寫入指定區段, 回傳工作目錄與會觸及該規則的指令"""
    text = guard.GLOBAL_CONFIG.read_text(encoding="utf-8")
    if section == "commands.allow":
        marker = "allow = []\n\n\n# 腳本內容"
        assert marker in text
        text = text.replace(marker, f"allow = [{rule}]\n\n\n# 腳本內容")
        command = "docker restart n8n"
    elif section == "network.deny":
        marker = '[network]\ndeny = [\n'
        assert marker in text
        text = text.replace(marker, f"{marker}  {rule},\n")
        command = "ping 8.8.8.8"
    else:
        marker = "[scripts]\ndeny = []\nask = [\n"
        assert marker in text
        text = text.replace(marker, f"{marker}  {rule},\n")
        (tmp_path / "job.py").write_text("print(1)\n", encoding="utf-8")
        command = "python job.py"
    guard.GLOBAL_CONFIG.write_text(text, encoding="utf-8")
    return tmp_path, command


@pytest.mark.parametrize("section", ["commands.allow", "network.deny", "scripts.ask"])
@pytest.mark.parametrize("rule", BAD_RULES)
def test_bad_rule_raises(guard: ModuleType, tmp_path: Path, section: str, rule: str) -> None:
    cwd, command = write_bad_rule(guard, tmp_path, section, rule)
    with pytest.raises(ValueError, match="規則格式錯誤"):
        guard.evaluate({"cwd": str(cwd), "tool_name": "Bash", "tool_input": {"command": command}})


@pytest.mark.parametrize("section", ["commands.allow", "network.deny", "scripts.ask"])
@pytest.mark.parametrize("rule", BAD_RULES)
def test_bad_rule_blocks_process(guard: ModuleType, tmp_path: Path, section: str, rule: str) -> None:
    cwd, command = write_bad_rule(guard, tmp_path, section, rule)
    done = run_hook(guard, cwd, command)
    assert done.returncode == 2
    assert done.stdout == b""
    assert "規則格式錯誤" in done.stderr.decode("utf-8")


# ---- 跳脫的分隔符號與間接呼叫 ----


@pytest.mark.parametrize(
    ("tool", "command", "expected"),
    [
        ("Bash", "git -C a\\;b pull", "ask"),
        ("Bash", "git -c x=a\\|b fetch", "ask"),
        ("Bash", "git -C a\\;b push", "deny"),
        ("Bash", "d=docker; $d restart n8n", "ask"),
        ("Bash", "x=git; $x reset --hard", "ask"),
        ("Bash", 'eval "docker restart n8n"', "ask"),
        ("PowerShell", "Set-Alias d docker; d restart n8n", "ask"),
    ],
)
def test_escaped_and_indirect(guard: ModuleType, tmp_path: Path, tool: str, command: str, expected: str) -> None:
    assert decide(guard, tmp_path, tool, command=command) == expected


def test_escaped_separator_segments(guard: ModuleType) -> None:
    assert guard.split_segments("git -C a\\;b pull") == ["git -C a\\;b pull"]
    assert guard.split_segments("git -c x=a\\|b fetch; ls") == ["git -c x=a\\|b fetch", "ls"]


# ---- MCP 工具的參數型別 ----


@pytest.mark.parametrize(
    "data",
    [
        {"path": ["a", "b"]},
        {"path": 3},
        {"glob": {"a": 1}},
        {"path": None, "glob": ["*.env"]},
        {"file_path": 1, "notebook_path": [], "glob": 0},
    ],
)
def test_mcp_odd_inputs(guard: ModuleType, tmp_path: Path, data: dict[str, object]) -> None:
    assert decide(guard, tmp_path, "mcp__srv__do_thing", **data) == "ask"


# ---- allow 的不安全片段 ----


@pytest.mark.parametrize(
    ("command", "expected"),
    [
        ("docker exec n8n ls /data", None),
        ("docker exec n8n ls /data; docker ps", None),
        ('docker exec n8n ls "/data"', "ask"),
        ("docker exec n8n ls '/data'", "ask"),
        ("docker exec n8n ls /da\\ta", "ask"),
        ("docker exec n8n ls /data #x", "ask"),
        # 整串含 $( 時, 沒有 $( 的片段也不套用 allow
        ("docker exec n8n ls /data; echo $(date)", "ask"),
        ("echo $(date); docker exec n8n ls /data", "ask"),
    ],
)
def test_allow_unsafe_segments(guard: ModuleType, tmp_path: Path, command: str, expected: str | None) -> None:
    set_allow(guard, DOCKER_LS)
    assert decide(guard, tmp_path, "Bash", command=command) == expected


@pytest.mark.parametrize(
    "command",
    [
        "docker inspect n8n | grep -i restart",
        "docker compose logs api | grep stop",
        "docker ps --format '{{.Names}}' | grep -v down",
    ],
)
def test_false_positive_fixed(guard: ModuleType, tmp_path: Path, command: str) -> None:
    assert decide(guard, tmp_path, "Bash", command=command) is None

# -*- coding: utf-8 -*-
"""lab_tools —— 四个机房工具：纯函数实现 + 手写 schema（v3 手搓路线，零框架依赖）。

与 lab-mcp-server 同一套安全设计：
- 主机白名单 + 远端路径白名单
- 危险命令黑名单（宁枉勿纵）
- 输出截断：agent 只拿摘要不拿洪流
- LAB_MOCK=1（默认）时全部返回样例，不连真机
"""
import os
import re
import shlex
import subprocess


# ---------- 配置（环境变量可覆盖） ----------
HOSTS = [h.strip() for h in os.environ.get("LAB_HOSTS", "5glab-fp,5glab").split(",") if h.strip()]
PATHS = [p.strip() for p in os.environ.get("LAB_PATHS", "/var/log,/data2,/data1").split(",") if p.strip()]
MOCK = os.environ.get("LAB_MOCK", "1") == "1"
MAX_OUT = 3000

BLOCKLIST = [
    r"\brm\s+(-[a-z]*\s+)*-?[a-z]*r[a-z]*f?\s+/",
    r"\bmkfs\b",
    r"\bdd\s+[^;|]*of=/dev/(sd|vd|nvme|hd|xvd|mmcblk|loop)",
    r"\b(shutdown|reboot|poweroff|halt)\b",
    r"\biptables?\s+(-[a-z]*\s+)*-F\b",
    r"\bchmod\s+-R?\s*777\s+/(?!tmp)",
]
_BLOCKED = [re.compile(p, re.I) for p in BLOCKLIST]


def _check(host: str, path: str = "") -> str:
    """白名单校验，返回错误信息或空串。"""
    if host not in HOSTS:
        return "host '%s' not in allowlist: %s" % (host, ", ".join(HOSTS))
    if path:
        norm = path.replace("\\", "/")
        if not norm.startswith(tuple(PATHS)):
            return "path '%s' outside allowlist: %s" % (path, ", ".join(PATHS))
        if ".." in norm.split("/"):
            return "path traversal '..' not allowed"
    return ""


def _blocked(command: str) -> str:
    for rx in _BLOCKED:
        if rx.search(command):
            return "blocked by safety rule: %s" % rx.pattern
    return ""


def _truncate(text: str) -> str:
    if len(text) <= MAX_OUT:
        return text
    return text[:MAX_OUT] + "\n...[truncated, %d chars total]" % len(text)


def _ssh(host: str, command: str) -> str:
    """ssh alias 执行（凭证只在 ~/.ssh/config，代码零凭证）。"""
    try:
        p = subprocess.run(
            ["ssh", "-o", "ConnectTimeout=6", "-o", "BatchMode=yes", host, command],
            capture_output=True, text=True, timeout=30,
        )
        out = (p.stdout or "").strip()
        err = (p.stderr or "").strip()
        rc = "" if p.returncode == 0 else " [rc=%d]" % p.returncode
        if out:
            return out + rc
        return ("[stderr] " + err if err else "[rc=%d no output]" % p.returncode) + rc
    except subprocess.TimeoutExpired:
        return "[timeout 30s]"


# ---------- mock 样例 ----------
_MOCK_PROFILE = (
    "file: /var/log/messages  size: 1.2G  lines: 8342110\n"
    "head: Jun 23 02:17:01 host1 sshd[123]: Failed password for root\n"
    "encoding: ascii | ts_format: syslog(Mon DD HH:MM:SS)"
)


def _mock_grep(mode: str) -> str:
    if mode == "count":
        return "4721"
    if mode == "window":
        return "\n".join(["312 Jun 23 02:17", "287 Jun 23 02:18", "201 Jun 23 02:19"])
    return "Jun 23 02:17:11 host1 sshd[123]: Failed password for root"


# ---------- 四个工具（纯函数实现；给模型看的说明在 SCHEMAS，手写） ----------
def ping_host(host: str) -> str:
    """检查 lab 主机 ssh 连通性。host 必须在白名单内。"""
    err = _check(host)
    return err if err else ("ok (mock): %s reachable" % host if MOCK else _truncate(_ssh(host, "echo ok && hostname")))


def ssh_exec(host: str, command: str) -> str:
    """在白名单主机上执行只读诊断命令（如 df -h、ls、tail）。
    危险命令会被安全规则拦截。"""
    err = _check(host) or _blocked(command)
    return err if err else ("mock ok: would run on %s: %s" % (host, command[:100]) if MOCK else _truncate(_ssh(host, command)))


def log_probe(host: str, path: str) -> str:
    """大日志探测（三层策略第一层）：返回文件大小、头尾样例和格式感知信息。只回摘要，不回原始日志。"""
    err = _check(host, path)
    if err:
        return err
    if MOCK:
        return _MOCK_PROFILE
    q = shlex.quote
    cmd = ("f=%s; echo size=$(wc -c < $f); echo --HEAD--; head -n 50 $f; "
           "echo --TAIL--; tail -n 5 $f") % q(path)
    return _truncate(_ssh(host, cmd))


def log_grep(host: str, path: str, pattern: str, mode: str = "count") -> str:
    """日志定向计算（第二/三层）。mode: count=命中数；window=按小时分布直方图；sample=前 200 条样例。
    pattern 支持 grep -E 扩展正则。只回摘要。"""
    err = _check(host, path)
    if err:
        return err
    if mode not in ("count", "window", "sample"):
        return "mode must be count|window|sample"
    if MOCK:
        return _mock_grep(mode)
    q = shlex.quote
    if mode == "count":
        remote = "grep -Ec %s %s" % (q(pattern), q(path))
    elif mode == "window":
        remote = ("grep -E %s %s | awk '{print $1, $2}' | cut -c1-13 | "
                  "sort | uniq -c | sort -rn | head -20") % (q(pattern), q(path))
    else:
        remote = "grep -E %s %s | head -200" % (q(pattern), q(path))
    bad = _blocked(remote)
    return bad if bad else _truncate(_ssh(host, remote))


TOOLS = [ping_host, ssh_exec, log_probe, log_grep]


# ---------- 手写工具 schema（D1 学习点：框架自动生成的东西，wire 上长这样） ----------
# 这就是 function-calling 协议里发给模型的 tools 数组元素。
# 名字/描述/参数说明是模型决定"调不调、怎么调"的唯一依据——写得越准，调用越稳。

SCHEMAS = [
    {
        "type": "function",
        "function": {
            "name": "ping_host",
            "description": "检查 lab 主机 ssh 连通性。host 必须在白名单内。",
            "parameters": {
                "type": "object",
                "properties": {
                    "host": {"type": "string", "description": "主机别名（白名单内）"},
                },
                "required": ["host"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "ssh_exec",
            "description": (
                "在白名单主机上执行只读诊断命令（如 df -h、ls、tail）。"
                "危险命令会被安全规则拦截。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "host": {"type": "string", "description": "主机别名（白名单内）"},
                    "command": {"type": "string", "description": "只读诊断命令"},
                },
                "required": ["host", "command"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "log_probe",
            "description": (
                "大日志探测（三层策略第一层）：返回文件大小、头尾样例和格式感知信息。"
                "只回摘要，不回原始日志。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "host": {"type": "string", "description": "主机别名（白名单内）"},
                    "path": {"type": "string", "description": "日志绝对路径（白名单路径内）"},
                },
                "required": ["host", "path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "log_grep",
            "description": (
                "日志定向计算（第二/三层）。mode: count=命中数；window=按小时分布直方图；"
                "sample=前 200 条样例。pattern 支持 grep -E 扩展正则。只回摘要。"
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "host": {"type": "string", "description": "主机别名（白名单内）"},
                    "path": {"type": "string", "description": "日志绝对路径（白名单路径内）"},
                    "pattern": {"type": "string", "description": "grep -E 正则"},
                    "mode": {"type": "string", "enum": ["count", "window", "sample"],
                             "description": "输出模式，默认 count"},
                },
                "required": ["host", "path", "pattern"],
            },
        },
    },
]

TOOL_IMPL = {"ping_host": ping_host, "ssh_exec": ssh_exec,
             "log_probe": log_probe, "log_grep": log_grep}

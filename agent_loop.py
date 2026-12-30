# -*- coding: utf-8 -*-
"""agent_loop —— 手搓运维 agent（对标 reference/nanobot/nanobot/agent/loop.py）。

进度（随周计划逐周长大）：
  [x] D1  DeepSeek 接入 + 手写工具 schema + 裸聊
  [ ] D2  主循环：tool_calls 分发
  [ ] W2  会话落盘 + tiktoken 计数 + 上下文压缩
  [ ] W3  审批门禁 + subagent
  [ ] W4  MCP 化 + FastAPI + 部署

用法：
    python agent_loop.py --schemas            无需 key：打印工具 schema
    python agent_loop.py --chat "问题"        裸聊（需 DEEPSEEK_API_KEY）
"""
import json
import os
import sys

from openai import OpenAI

from lab_tools import HOSTS, PATHS, SCHEMAS, TOOL_IMPL

SYSTEM = (
    "你是机房运维助手，运行在白名单内：主机（%s）、路径（%s）。"
    "规则："
    "1) 只做只读诊断，写操作/重启类一律拒绝；"
    "2) 分析大日志必须先 log_probe 再 log_grep（count→window→sample）层层收窄，"
    "绝不把原始日志拉进上下文；"
    "3) 回答先结论后证据（引用工具返回的关键数字）。"
)


def get_client():
    """openai SDK 连 DeepSeek 兼容端点。key 只走环境变量（R2）。"""
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        sys.exit(
            "缺少 DEEPSEEK_API_KEY。按你的 shell 设置后重跑：\n"
            "  PowerShell: $env:DEEPSEEK_API_KEY = \"sk-...\"\n"
            "  CMD:        set DEEPSEEK_API_KEY=sk-...\n"
            "  Git Bash:   export DEEPSEEK_API_KEY=sk-...\n"
            "（无 key 可先跑 --schemas 模式验证接线）"
        )
    return OpenAI(
        api_key=key,
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        timeout=120,
    )


def chat(client, user_text):
    """D1：裸聊（不带工具）。D2 将升级为带 tools 的主循环。"""
    resp = client.chat.completions.create(
        model=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
        messages=[
            {"role": "system", "content": SYSTEM % ("、".join(HOSTS), "、".join(PATHS))},
            {"role": "user", "content": user_text},
        ],
    )
    return resp.choices[0].message.content


def main():
    if "--schemas" in sys.argv:
        for s in SCHEMAS:
            print(json.dumps(s, ensure_ascii=False, indent=2))
        return
    if "--chat" in sys.argv:
        from lab_tools import HOSTS as H, PATHS as P
        client = get_client()
        idx = sys.argv.index("--chat") + 1
        if idx >= len(sys.argv):
            sys.exit('用法：python agent_loop.py --chat "你的问题"')
        print(chat(client, " ".join(sys.argv[idx:])))
        return
    print(__doc__)


if __name__ == "__main__":
    main()

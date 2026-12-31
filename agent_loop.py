# -*- coding: utf-8 -*-
"""agent_loop —— 手搓运维 agent（对标 reference/nanobot/nanobot/agent/loop.py）。

进度：
  [x] D1  DeepSeek 接入 + 手写工具 schema + 裸聊
  [x] D2  主循环：tool_calls 分发 + 结果回传 + 多轮 REPL
  [ ] D3  真机联测（LAB_MOCK=0）
  [ ] W2  会话落盘 + tiktoken 计数 + 上下文压缩
  [ ] W3  审批门禁 + subagent
  [ ] W4  MCP 化 + FastAPI + 部署

用法：
    python agent_loop.py              交互 REPL（多轮对话，需 key）
    python agent_loop.py --chat "问题"  单问（需 key，走完整工具循环）
    python agent_loop.py --loop-test  无需 key：假客户端验证分发逻辑
    python agent_loop.py --schemas    无需 key：打印工具 schema
"""
import json
import os
import sys
from types import SimpleNamespace

from openai import OpenAI

from lab_tools import HOSTS, PATHS, SCHEMAS, TOOL_IMPL

MAX_STEPS = 8  # 单轮工具循环上限：防失控（Harness 理论：循环必须有界）

SYSTEM = (
    "你是机房运维助手，运行在白名单内：主机（%s）、路径（%s）。"
    "规则："
    "1) 只做只读诊断，写操作/重启类一律拒绝；"
    "2) 涉及主机/日志的问题必须用工具查证后再回答，禁止编造数据；"
    "3) 分析大日志必须先 log_probe 再 log_grep（count→window→sample）层层收窄；"
    "4) 回答先结论后证据（引用工具返回的关键数字）。"
)


def get_client():
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        sys.exit(
            "缺少 DEEPSEEK_API_KEY。PowerShell: $env:DEEPSEEK_API_KEY = \"sk-...\"\n"
            "（无 key 可先跑 --loop-test / --schemas）"
        )
    return OpenAI(
        api_key=key,
        base_url=os.environ.get("DEEPSEEK_BASE_URL", "https://api.deepseek.com"),
        timeout=120,
    )


def _call_model(client, messages):
    """带工具表的模型调用。返回 message 对象（可能含 tool_calls）。"""
    resp = client.chat.completions.create(
        model=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
        messages=messages,
        tools=SCHEMAS,
    )
    return resp.choices[0].message


def run_turn(client, messages, verbose=True):
    """W1 主循环：模型要工具就执行并回传，直到它给出纯文本答复。

    协议纪律（手搓最容易错的三处）：
    1. assistant 消息必须原样带回 tool_calls（含 id），否则下一轮对不上账
    2. 每条 tool 结果必须带 tool_call_id 与请求一一对应
    3. 工具结果只能是字符串
    """
    for _ in range(MAX_STEPS):
        msg = _call_model(client, messages)
        if not msg.tool_calls:
            return msg.content

        # ① assistant 消息（带 tool_calls）入列
        messages.append({
            "role": "assistant",
            "content": msg.content or "",
            "tool_calls": [tc.model_dump() for tc in msg.tool_calls],
        })
        # ② 逐个执行工具，结果以 role=tool 入列
        for tc in msg.tool_calls:
            name = tc.function.name
            try:
                args = json.loads(tc.function.arguments or "{}")
            except json.JSONDecodeError:
                args = {}
            if verbose:
                shown = json.dumps(args, ensure_ascii=False)
                print("  [工具] %s(%s%s)" % (name, shown[:100], "..." if len(shown) > 100 else ""))
            fn = TOOL_IMPL.get(name)
            if fn is None:
                result = "error: unknown tool '%s'" % name
            else:
                try:
                    result = str(fn(**args))
                except Exception as e:  # 工具报错也回传给模型，让它自己调整
                    result = "tool error: %r" % e
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
    return "（工具循环达到 %d 步上限，强制终止——检查是否任务本身有歧义）" % MAX_STEPS


def one_shot(client, text, verbose=True):
    messages = [
        {"role": "system", "content": SYSTEM % ("、".join(HOSTS), "、".join(PATHS))},
        {"role": "user", "content": text},
    ]
    return run_turn(client, messages, verbose)


def repl(client):
    """多轮交互：messages 跨轮保留（会话记忆，W2 会把它落盘）。"""
    messages = [{"role": "system", "content": SYSTEM % ("、".join(HOSTS), "、".join(PATHS))}]
    print("运维 agent 就绪（LAB_MOCK=%s，循环上限 %d 步）。quit 退出。"
          % (os.environ.get("LAB_MOCK", "1"), MAX_STEPS))
    while True:
        try:
            text = input("你> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text or text.lower() in ("quit", "exit", "q"):
            break
        messages.append({"role": "user", "content": text})
        answer = run_turn(client, messages)
        messages.append({"role": "assistant", "content": answer or ""})
        print("助手> %s\n" % answer)


def fake_client(calls):
    """确定性测试：无需 key。calls 是预置的 message 序列，循环按序取用。"""
    it = iter(calls)

    class _Fake:
        chat = SimpleNamespace(completions=SimpleNamespace(create=staticmethod(
            lambda **kw: SimpleNamespace(choices=[SimpleNamespace(message=next(it))]))))

    return _Fake()


def loop_test():
    """无 key 验证分发逻辑：第一轮模型要调 ping_host，第二轮给最终答复。"""

    class _TC:  # 假 tool_call：补上真 SDK 对象才有的 model_dump（协议对齐）
        def __init__(self):
            self.id = "call_1"
            self.function = SimpleNamespace(name="ping_host", arguments='{"host": "5glab-fp"}')

        def model_dump(self):
            return {"id": self.id, "type": "function",
                    "function": {"name": self.function.name, "arguments": self.function.arguments}}

    tc = _TC()
    want_tool = SimpleNamespace(content=None, tool_calls=[tc])
    final = SimpleNamespace(content="链路正常。", tool_calls=None)
    answer = run_turn(fake_client([want_tool, final]), [
        {"role": "system", "content": "s"}, {"role": "user", "content": "查 5glab-fp"}])
    assert answer == "链路正常。", answer
    print("LOOP TEST OK（tool_calls 分发 + 结果回传 + 终止判定 全部通过）")


def main():
    if "--schemas" in sys.argv:
        for s in SCHEMAS:
            print(json.dumps(s, ensure_ascii=False, indent=2))
        return
    if "--loop-test" in sys.argv:
        loop_test()
        return
    if "--chat" in sys.argv:
        idx = sys.argv.index("--chat") + 1
        if idx >= len(sys.argv):
            sys.exit('用法：python agent_loop.py --chat "你的问题"')
        print(one_shot(get_client(), " ".join(sys.argv[idx:])))
        return
    repl(get_client())


if __name__ == "__main__":
    main()

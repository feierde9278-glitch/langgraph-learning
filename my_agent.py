# -*- coding: utf-8 -*-
"""my_agent —— W1 收官：能调 lab 工具的对话式运维 agent。

架构（W1 版：函数直调，W4 将升级为 MCP 协议）：

    你 <--> CLI 循环 <--> create_react_agent(DeepSeek) <--> lab_tools 四工具

运行方式：
    python my_agent.py              # 交互模式（需要 DEEPSEEK_API_KEY）
    python my_agent.py --selftest   # 无 key 自检：假模型跑通整条图（验证接线用）

安全设计继承 lab-mcp-server：白名单、危险命令拦截、输出截断，见 lab_tools.py。
"""
import os
import sys

from langchain_core.messages import AIMessage

from lab_tools import HOSTS, PATHS, TOOLS

SYSTEM_PROMPT = (
    "你是机房运维助手，运行在白名单内：主机（%s）、路径（%s）。"
    "规则："
    "1) 只做只读诊断，任何写操作、重启类命令一律拒绝；"
    "2) 分析大日志必须先 log_probe 再 log_grep（count→window→sample）层层收窄，"
    "绝不试图把原始日志拉进上下文；"
    "3) 每次给用户的回答：先结论，后证据（引用工具返回的关键数字/行）。"
) % (", ".join(HOSTS), ", ".join(PATHS))


def build_agent(model=None):
    """组装 agent。selftest 时传假模型，正常运行用 DeepSeek。
    用 langchain 1.x 的新入口 create_agent（langgraph 的 create_react_agent 已弃用）。
    """
    if model is None:
        from langchain_deepseek import ChatDeepSeek
        model = ChatDeepSeek(
            model=os.environ.get("DEEPSEEK_MODEL", "deepseek-chat"),
            api_key=os.environ.get("DEEPSEEK_API_KEY"),
            api_base=os.environ.get("DEEPSEEK_API_BASE", "https://api.deepseek.com"),
        )
    from langchain.agents import create_agent
    return create_agent(model, tools=TOOLS, system_prompt=SYSTEM_PROMPT)


def selftest():
    """无 API key 的接线验证：假模型 + mock 工具跑通整条链路。"""
    from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
    from lab_tools import ping_host

    class FakeToolModel(GenericFakeChatModel):
        """教材点：agent 要求模型实现 bind_tools；假模型没有，覆写一下。"""

        def bind_tools(self, tools, **kwargs):
            return self

    fake = FakeToolModel(messages=iter([AIMessage(content="自检回复：链路 OK")]))
    agent = build_agent(fake)
    print("[1] graph 构建成功，工具已挂载：", sorted(t.name for t in TOOLS))

    print("[2] 直调工具（mock）：", ping_host.invoke({"host": "5glab-fp"}))
    print("[3] 越权被拒：", ping_host.invoke({"host": "evil-host"}))

    result = agent.invoke({"messages": [("user", "自检：请报告状态")]})
    last = result["messages"][-1]
    print("[4] agent 一轮对话跑通，回复：", last.content)
    print("SELFTEST OK")


def main():
    if "--selftest" in sys.argv:
        selftest()
        return

    if not os.environ.get("DEEPSEEK_API_KEY"):
        sys.exit("缺少 DEEPSEEK_API_KEY 环境变量。\n"
                 "设置后运行：export DEEPSEEK_API_KEY=你的key && python my_agent.py\n"
                 "（key 不进代码不落盘；或先跑 python my_agent.py --selftest 验证接线）")

    agent = build_agent()
    print("运维 agent 就绪（LAB_MOCK=%s）。输入问题开始，quit 退出。" % os.environ.get("LAB_MOCK", "1"))
    while True:
        try:
            text = input("你> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not text or text.lower() in ("quit", "exit", "q"):
            break
        result = agent.invoke({"messages": [("user", text)]})
        print("助手> %s\n" % result["messages"][-1].content)


if __name__ == "__main__":
    main()

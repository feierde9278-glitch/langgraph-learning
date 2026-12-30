# langgraph-learning

个人智能体方向的阶段 1 学习仓：从零造一个"能调真实机房工具的运维 agent"，
以 [HKUDS/nanobot](https://github.com/HKUDS/nanobot) 为参考架构对照精读。

## 文件

| 文件 | 说明 |
|---|---|
| `first_graph.py` | D1：最简双节点图 → State 流动 / reducer / 三节点 |
| `lab_tools.py` | lab-mcp-server 四工具的函数直调版（白名单/拦截/截断/mock） |
| `my_agent.py` | W1 收官：create_agent(DeepSeek) + 四工具的对话式运维 agent |
| `docs/` | LangGraph 官方 overview/quickstart 本地副本（gitignore） |
| `reference/nanobot/` | nanobot 浅克隆（gitignore，每周精读的"参考答案"） |

## 运行

```bash
# 无 key 自检（假模型跑通整条链路，验证接线）
python my_agent.py --selftest

# 交互模式（需环境变量 DEEPSEEK_API_KEY；LAB_MOCK=0 连真机）
python my_agent.py
```

## 计划

四周路线见 `notes/阶段1周计划-LangGraph攻坚-笔记.md`（本地）：
W1 骨架 → W2 记忆(checkpointer) → W3 审批门禁+多 agent → W4 上下文压缩+MCP 化+部署。

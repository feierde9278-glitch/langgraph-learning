# -*- coding: utf-8 -*-
"""D1 first_graph —— 你的第一张 LangGraph 图（参考实现，D2-D5 请自己写）。

这张图只有两个节点，对应计划里"节点 A 写 state、节点 B 读并追加"：

    START --> 采集(collect) --> 摘要(report) --> END

运行：python first_graph.py
学习要点（对照注释看）：
  1. State 用 TypedDict 定义 —— 全图共享的"数据总线"
  2. 节点 = 普通函数：入参是当前 state，返回值是"要合并回去的部分更新"
  3. 默认合并语义 = 整字段覆盖（不是逐元素合并！list 想追加必须自己返回新列表）
  4. compile() 之后的图可以 invoke（拿最终态）也可以 stream（逐步看 state 演变）
"""

from typing import TypedDict

from langgraph.graph import StateGraph, START, END


# ---------- 1. 定义 State：全图共享的数据总线 ----------
class State(TypedDict):
    turn: int          # 当前轮次（演示简单字段的覆盖语义）
    log: list[str]     # 处理日志（演示 list 的"手动追加"写法）


# ---------- 2. 定义节点：普通函数，返回"部分更新" ----------
def collect(state: State) -> dict:
    """节点 A：采集。模拟干活的节点，写入自己的产出。"""
    turn = state.get("turn", 0) + 1
    # 注意：想"追加"就得自己读旧值、拼新列表、整个字段返回
    # （默认语义是覆盖；D2 会学 Annotated[list, add] 让框架自动按 add 合并）
    new_log = list(state.get("log", []))
    new_log.append(f"[collect] 第{turn}轮采集完成")
    return {"turn": turn, "log": new_log}


def report(state: State) -> dict:
    """节点 B：摘要。读取 A 的产出，追加一条摘要。"""
    log = state.get("log", [])
    new_log = list(log)
    new_log.append(f"[report] 读到 {len(log)} 条记录，摘要完成")
    return {"log": new_log}   # turn 没动就不返回——不写的字段不会被覆盖


# ---------- 3. 组装图：节点 + 边 + 编译 ----------
builder = StateGraph(State)
builder.add_node("collect", collect)
builder.add_node("report", report)


builder.add_edge(START, "collect")      # 入口 -> collect
builder.add_edge("collect", "report")   # collect -> report
builder.add_edge("report", END)         # report -> 出口

graph = builder.compile()


# ---------- 4. 两种运行方式 ----------
if __name__ == "__main__":
    print("== invoke：一次拿到最终 state ==")
    final = graph.invoke({"turn": 0, "log": []})
    for line in final["log"]:
        print("  ", line)
    print("   turn =", final["turn"])

    print()
    print("== stream：逐步看 state 演变（每步一个节点跑完后的增量） ==")
    for step in graph.stream({"turn": 0, "log": []}):
        for node_name, update in step.items():
            print(f"  [{node_name}] 增量更新: {update}")

    print()
    print("== 你接下来的动手练习（D1 作业，改完再 commit） ==")
    print("  a) 加第三个节点 polish，排在 report 之后，往 log 追加一条润色记录")
    print("  b) 把 State 的 log 改成 Annotated[list[str], operator.add]，")
    print("     节点里只返回新增的一条——观察合并语义的变化（D2 预习）")
    print("  c) 思考：如果 collect 和 report 之间还想加一条回边（循环），")
    print("     链式写法为什么做不到？（W1 自检第 1 问的答案）")

# -*- coding: utf-8 -*-
"""D1 first_graph —— 练习完成版（a: polish 节点 ｜ b: Annotated reducer ｜ c: 回边答案）

图结构：

    START --> collect --> report --> polish --> END

对照上一版（git 里有），两个关键变化：

  1. State.log 加了 Annotated[list[str], operator.add] —— reducer 语义：
     框架自动把各节点返回的"增量"用 operator.add 合并进列表，
     节点里不用再手动读旧列表、拼新列表（上一版的写法可以删了）
  2. 多了第三个节点 polish，串在 report 之后

运行：python first_graph.py
"""

import operator
from typing import Annotated, TypedDict

from langgraph.graph import StateGraph, START, END


# ---------- 1. State：全图共享的数据总线 ----------
class State(TypedDict):
    turn: int  # 无 reducer：整字段覆盖（只有一个节点写它，没问题）
    # 有 reducer：各节点只返回新增的一条，框架负责合并（练习 b）
    log: Annotated[list[str], operator.add]


# ---------- 2. 节点：普通函数，返回"部分更新" ----------
def collect(state: State) -> dict:
    """采集：turn +1，往 log 增量追加一条。"""
    turn = state.get("turn", 0) + 1
    return {"turn": turn, "log": [f"[collect] 第{turn}轮采集完成"]}


def report(state: State) -> dict:
    """摘要：读当前 log 长度，增量追加一条。"""
    n = len(state.get("log", []))
    return {"log": [f"[report] 读到 {n} 条记录，摘要完成"]}


def polish(state: State) -> dict:
    """润色（练习 a 新增的第三个节点）。"""
    return {"log": ["[polish] 润色完成，输出定稿"]}


# ---------- 3. 组装图 ----------
builder = StateGraph(State)
builder.add_node("collect", collect)
builder.add_node("report", report)
builder.add_node("polish", polish)

builder.add_edge(START, "collect")
builder.add_edge("collect", "report")
builder.add_edge("report", "polish")
builder.add_edge("polish", END)

graph = builder.compile()


# ---------- 4. 运行 ----------
if __name__ == "__main__":
    print("== invoke：一次拿到最终 state ==")
    final = graph.invoke({"turn": 0, "log": []})
    for line in final["log"]:
        print("  ", line)
    print("   turn =", final["turn"])

    print()
    print("== stream：逐步看每个节点的增量更新 ==")
    for step in graph.stream({"turn": 0, "log": []}):
        for node_name, update in step.items():
            print(f"  [{node_name}] 增量更新: {update}")

    print()
    print("== (c) 回边思考题的答案 ==")
    print("  想让 report 不满意时回到 collect 重跑：")
    print("  - 链式写法做不到：管道是固定单向的，没有'往回走'这个概念")
    print("  - 图写法：builder.add_edge(\"report\", \"collect\") 加一条回边即可")
    print("  - 但要配合条件边决定'走回边还是去 END'，否则永远循环——")
    print("    这正是 D3 条件边要学的东西")

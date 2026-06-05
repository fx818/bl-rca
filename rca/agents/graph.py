from langgraph.graph import StateGraph, START, END

from rca.agents.state import RCAState
from rca.agents.nodes import (
    prepare_node,
    approval_agent_node,
    dau_agent_node,
    traffic_agent_node,
    holiday_agent_node,
    synthesize_node,
)


def build_graph():
    g = StateGraph(RCAState)

    g.add_node("prepare", prepare_node)
    g.add_node("approval_agent", approval_agent_node)
    g.add_node("dau_agent", dau_agent_node)
    g.add_node("traffic_agent", traffic_agent_node)
    g.add_node("holiday_agent", holiday_agent_node)
    g.add_node("synthesize", synthesize_node)

    # prepare → all 4 agents (parallel fan-out)
    g.add_edge(START, "prepare")
    g.add_edge("prepare", "approval_agent")
    g.add_edge("prepare", "dau_agent")
    g.add_edge("prepare", "traffic_agent")
    g.add_edge("prepare", "holiday_agent")

    # all 4 agents → synthesize (barrier / fan-in)
    g.add_edge(["approval_agent", "dau_agent", "traffic_agent", "holiday_agent"], "synthesize")

    g.add_edge("synthesize", END)

    return g.compile()

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
AI_BRIDGE_ROOT = PROJECT_ROOT / "ai_bridge"
if str(AI_BRIDGE_ROOT) not in sys.path:
    sys.path.insert(0, str(AI_BRIDGE_ROOT))

from context_graph_store import ContextGraphStore
from graph_query import execute_graph_query
from knowledge_graph import (
    ContextGraph,
    GraphEdge,
    GraphNode,
    auto_index_context_graph,
    context_graph_query_payload,
    context_graph_suggest_payload,
    context_graph_visualize_payload,
    load_context_graph,
)


REPORT_PATH = PROJECT_ROOT / "tests" / "reports" / "upgrade_phase1_report.json"


def _assert(condition: bool, message: str) -> None:
    if not condition:
        raise AssertionError(message)


def test_graph_crud_and_query() -> dict:
    graph = ContextGraph()
    graph.add_node(GraphNode("material:titanium_ti64", "material", {"label": "Titanium Ti-6Al-4V", "yield_strength_mpa": 880, "density_g_cm3": 4.43}, ["metal"]))
    graph.add_node(GraphNode("design:bracket_v3", "design", {"label": "Bracket V3", "material": "titanium_ti64", "peak_stress_mpa": 420}, ["bracket"]))
    graph.add_edge(GraphEdge("material:titanium_ti64", "design:bracket_v3", "USED_IN", 0.9))

    result = execute_graph_query(graph, 'FIND designs WHERE material="titanium_ti64" AND stress < 500')
    _assert(result["count"] == 1, "FIND query should match the titanium bracket.")

    subgraph = graph.export_subgraph("design:bracket_v3", 1)
    _assert(len(subgraph["nodes"]) == 2, "Subgraph should include design and material.")
    return {"find_count": result["count"], "subgraph_nodes": len(subgraph["nodes"])}


def test_seeded_queries_and_suggestions(tmp_path: Path) -> dict:
    graph_path = tmp_path / "context_graph.json"
    graph = load_context_graph(str(graph_path))
    _assert(len(graph.nodes) > 20, "Seed graph should contain legacy material/component knowledge.")

    query = context_graph_query_payload("FIND materials WHERE yield > 800", str(graph_path))
    _assert(query["count"] >= 1, "Seed graph should find high-yield materials.")

    suggestions = context_graph_suggest_payload({"density_max": 4.5, "yield_min": 800}, str(graph_path))
    _assert(suggestions["count"] >= 1, "Material suggestion should return candidates.")
    return {"seed_nodes": len(graph.nodes), "high_yield": query["count"], "suggestions": suggestions["count"]}


def test_store_events_and_auto_index(tmp_path: Path) -> dict:
    graph_path = tmp_path / "context_graph.json"
    store = ContextGraphStore(graph_path)
    graph = ContextGraph()
    graph.add_node(GraphNode("material:aluminum_6061", "material", {"label": "Aluminum 6061", "yield_strength_mpa": 276, "density_g_cm3": 2.7}, ["metal"]))
    store.write_snapshot(graph)
    store.append_event({"op": "add_node", "node": GraphNode("constraint:max_stress", "constraint", {"label": "Max stress < 500 MPa"}, ["stress"]).to_dict()})
    loaded = store.load()
    _assert("constraint:max_stress" in loaded.nodes, "Append-only event should replay added node.")

    indexed = auto_index_context_graph({
        "type": "geometry_ready",
        "objectId": "shape_777",
        "label": "Indexed Bracket",
        "data": {"objectId": "shape_777", "label": "Indexed Bracket", "volume_cubic_mm": 12500},
        "command": {"type": "shape.box", "params": {"material": "aluminum_6061", "process": "cnc_milling", "label": "Indexed Bracket"}},
    }, str(graph_path))
    _assert(indexed.get("indexed"), "Geometry result should auto-index into Context Graph.")

    visual = context_graph_visualize_payload("design:shape_777", 2, str(graph_path))
    _assert(any(node["id"] == "design:shape_777" for node in visual["nodes"]), "Visualization should include auto-indexed design.")
    return {"event_nodes": len(loaded.nodes), "indexed_node": indexed.get("primary_node_id"), "visual_nodes": len(visual["nodes"])}


def main() -> int:
    results: dict[str, object] = {}
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        results["crud"] = test_graph_crud_and_query()
        results["seeded"] = test_seeded_queries_and_suggestions(tmp_path)
        results["auto_index"] = test_store_events_and_auto_index(tmp_path)

    report = {
        "phase": "upgrade_v2_phase1_context_graph",
        "passed": True,
        "checks": results,
        "artifacts": [
            "kaiju/ai_bridge/knowledge_graph.py",
            "kaiju/ai_bridge/context_graph_store.py",
            "kaiju/ai_bridge/graph_query.py",
            "kaiju/gui/src/panels/context-graph-panel.js",
            "kaiju/gui/src/services/context-graph-client.js",
        ],
    }
    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

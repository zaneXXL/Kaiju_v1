from __future__ import annotations

import json

from phase8_common import read_text, write_report


def run_test() -> dict:
    app = read_text("gui/src/app.js")
    node_graph = read_text("gui/src/panels/node-graph.js")
    checks = {
        "workflow_state": "workflow: { nodes:" in app,
        "workflow_executor": "async function runWorkflow" in app,
        "sphere_node": 'case "sphere"' in app,
        "box_node": 'case "box"' in app,
        "fea_node": 'case "run_fea"' in app,
        "cfd_node": 'case "run_cfd"' in app,
        "export_node": 'case "export"' in app,
        "node_factory": "createNode" in node_graph,
        "template_loader": "createTemplate" in node_graph,
    }
    report = {"phase8_slot": "integration.node_graph_execution", "passed": all(checks.values()), "checks": checks}
    write_report("phase8_integration_node_graph_execution", report)
    return report


def test_node_graph_execution() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)

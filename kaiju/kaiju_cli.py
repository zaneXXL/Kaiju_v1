from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ai_bridge.autonomous_design import run_autonomous_design
from ai_bridge.cem_router import build_cem_route_payload
from ai_bridge.phase6_feature_registry import export_phase6_catalog, phase6_catalog_payload, run_phase6_feature
from docs.master_reference.generate_master_reference import generate_master_reference


def _load_json(value: str) -> dict[str, Any]:
    if not value:
        return {}
    path = Path(value)
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return json.loads(value)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="kaiju", description="Kaiju LCEM headless command line interface.")
    sub = parser.add_subparsers(dest="command", required=True)

    catalog = sub.add_parser("feature-catalog", help="Print or export the Phase 6 feature catalog.")
    catalog.add_argument("--output", default="", help="Optional output JSON path.")

    run_feature = sub.add_parser("run-feature", help="Run a Phase 6 feature by key or command name.")
    run_feature.add_argument("feature", help="Feature key or command name.")
    run_feature.add_argument("--params", default="{}", help="JSON object or path to a JSON file.")

    generate = sub.add_parser("generate", help="Run a deterministic feature spec and write a result JSON.")
    generate.add_argument("--spec", required=True, help="Spec JSON path containing feature/params.")
    generate.add_argument("--output", required=True, help="Output JSON path.")

    cem_route = sub.add_parser("cem-route", help="Classify a prompt using the CEM-first router.")
    cem_route.add_argument("prompt", help="Natural-language engineering prompt.")

    cem_build = sub.add_parser("cem-build", help="Run a CEM-first build through the live GeometryServer.")
    cem_build.add_argument("prompt", help="Natural-language engineering prompt.")
    cem_build.add_argument("--geometry-port", type=int, default=5050, help="GeometryServer gRPC port.")
    cem_build.add_argument("--output", default="", help="Optional output JSON path.")

    docs = sub.add_parser("master-docs", help="Generate the Phase 9 Kaiju master technical reference.")
    docs.add_argument("--no-pdf", action="store_true", help="Generate Markdown/HTML/manifest only.")

    args = parser.parse_args(argv)
    if args.command == "feature-catalog":
        payload = phase6_catalog_payload()
        if args.output:
            print(export_phase6_catalog(args.output))
        else:
            print(json.dumps(payload, indent=2))
        return 0
    if args.command == "run-feature":
        payload = run_phase6_feature(args.feature, _load_json(args.params))
        print(json.dumps(payload, indent=2))
        return 0
    if args.command == "generate":
        spec = _load_json(args.spec)
        payload = run_phase6_feature(str(spec.get("feature", spec.get("command", ""))), spec.get("params") if isinstance(spec.get("params"), dict) else spec)
        output = Path(args.output)
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(str(output))
        return 0
    if args.command == "cem-route":
        print(json.dumps(build_cem_route_payload(args.prompt), indent=2))
        return 0
    if args.command == "cem-build":
        result = asyncio.run(run_autonomous_design(args.prompt, geometry_port=args.geometry_port))
        payload = result.to_dict()
        if args.output:
            output = Path(args.output)
            output.parent.mkdir(parents=True, exist_ok=True)
            output.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            print(str(output))
        else:
            print(json.dumps(payload, indent=2))
        return 0 if payload.get("status") in {"pass", "review"} else 1
    if args.command == "master-docs":
        payload = generate_master_reference(render_pdf=not args.no_pdf)
        print(json.dumps(payload, indent=2))
        return 0 if payload.get("complete") else 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

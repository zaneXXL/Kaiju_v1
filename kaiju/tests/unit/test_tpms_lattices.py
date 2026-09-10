from __future__ import annotations

import json

from phase8_common import dispatcher_command_types, write_report
from cem_library.lattices.bio_mimicry import generate_biomimicry_lattice


def run_test() -> dict:
    commands = dispatcher_command_types()
    lattice = generate_biomimicry_lattice(topology="trabecular_bone", size_mm=24, cell_size_mm=8, relative_density=0.24)
    checks = {
        "gyroid": "ai.lattice.gyroid" in commands,
        "schwarz": "ai.lattice.schwartz" in commands or "ai.lattice.schwarz_p" in commands,
        "diamond": "ai.lattice.diamond" in commands,
        "voronoi": "ai.lattice.voronoi" in commands,
        "volume_lattice": "lattice.volume" in commands,
        "biomimicry_payload": lattice.node_count > 0 and lattice.beam_count > 0,
    }
    report = {
        "phase8_slot": "unit.tpms_lattices",
        "passed": all(checks.values()),
        "checks": checks,
        "biomimicry_summary": lattice.summary,
    }
    write_report("phase8_unit_tpms_lattices", report)
    return report


def test_tpms_lattices() -> None:
    assert run_test()["passed"]


if __name__ == "__main__":
    report = run_test()
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

from knowledge_graph import append_design_history, load_knowledge_graph


@dataclass
class DesignMemoryBrief:
    intent_class: str
    geometry_class: str
    material: str
    process: str
    similar_count: int
    lessons: list[str] = field(default_factory=list)
    recurring_materials: list[str] = field(default_factory=list)
    recurring_processes: list[str] = field(default_factory=list)
    recent_labels: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def build_design_memory_brief(
    *,
    intent_class: str = "",
    geometry_class: str = "",
    material: str = "",
    process: str = "",
    load_n: float | None = None,
    limit: int = 6,
) -> DesignMemoryBrief:
    kg = load_knowledge_graph()
    records = kg.find_similar_designs(
        intent_class=intent_class,
        geometry_class=geometry_class,
        material=material,
        process=process,
        min_load_n=(load_n * 0.75) if load_n is not None else None,
        max_load_n=(load_n * 1.25) if load_n is not None else None,
        limit=limit,
    )

    material_counts: dict[str, int] = {}
    process_counts: dict[str, int] = {}
    lessons: list[str] = []
    recent_labels: list[str] = []
    for record in records:
        if record.material:
            material_counts[record.material] = material_counts.get(record.material, 0) + 1
        if record.process:
            process_counts[record.process] = process_counts.get(record.process, 0) + 1
        if record.label:
            recent_labels.append(record.label)
        if record.notes:
            lessons.append(record.notes)
        elif record.status:
            lessons.append(f"{record.label or record.intent_class}: {record.status}")

    recurring_materials = [key for key, _ in sorted(material_counts.items(), key=lambda item: (-item[1], item[0]))]
    recurring_processes = [key for key, _ in sorted(process_counts.items(), key=lambda item: (-item[1], item[0]))]

    if not lessons and records:
        lessons.append("Similar historical designs exist but do not yet carry detailed notes.")
    if not lessons:
        lessons.append("No similar historical designs were found yet, so this run will establish a new baseline.")

    return DesignMemoryBrief(
        intent_class=intent_class or geometry_class,
        geometry_class=geometry_class or intent_class,
        material=material,
        process=process,
        similar_count=len(records),
        lessons=lessons[:4],
        recurring_materials=recurring_materials[:3],
        recurring_processes=recurring_processes[:3],
        recent_labels=recent_labels[-4:],
    )


def record_design_feedback(
    *,
    label: str,
    intent_class: str,
    material: str,
    process: str,
    geometry_class: str = "",
    status: str = "",
    metrics: dict[str, Any] | None = None,
    load_case: dict[str, Any] | None = None,
    simulation_results: dict[str, Any] | None = None,
    feature_tags: list[str] | None = None,
    source: str = "phase8",
    notes: str = "",
) -> None:
    append_design_history(
        {
            "label": label,
            "intent_class": intent_class,
            "material": material,
            "process": process,
            "geometry_class": geometry_class,
            "status": status,
            "metrics": metrics or {},
            "load_case": load_case or {},
            "simulation_results": simulation_results or {},
            "feature_tags": feature_tags or [],
            "source": source,
            "notes": notes,
        }
    )

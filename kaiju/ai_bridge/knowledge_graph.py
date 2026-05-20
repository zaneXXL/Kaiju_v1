from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from typing import Dict, List, Optional, Set, Tuple


def _norm_key(value: str) -> str:
    return (value or "").strip().lower().replace(" ", "_").replace("-", "_")


@dataclass(frozen=True)
class KGNode:
    key: str
    label: str = ""
    desc: str = ""


@dataclass(frozen=True)
class KGEdge:
    src: str
    rel: str
    dst: str
    note: str = ""


@dataclass(frozen=True)
class MaterialProfile:
    key: str
    label: str
    family: str
    density_g_cm3: float
    yield_strength_mpa: float
    youngs_modulus_gpa: float
    thermal_conductivity_w_mk: float
    specific_heat_j_gk: float
    cost_per_cm3_usd: float
    design_safety_factor: float = 2.0
    max_service_temp_c: float = 0.0
    anisotropy_penalty: float = 1.0
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass(frozen=True)
class ProcessProfile:
    key: str
    label: str
    category: str
    min_wall_mm: float
    min_feature_mm: float
    throughput_cm3_per_hr: float
    machine_rate_usd_per_hr: float
    max_overhang_deg: float = 0.0
    nozzle_mm: float = 0.0
    layer_height_mm: float = 0.0
    powder_size_um: float = 0.0
    tool_diameter_mm: float = 0.0
    draft_angle_deg: float = 0.0
    shrinkage_factor: float = 1.0
    anisotropy_z_penalty: float = 1.0
    compatible_families: tuple[str, ...] = ()
    notes: str = ""

    def to_dict(self) -> dict:
        data = asdict(self)
        data["compatible_families"] = list(self.compatible_families)
        return data


@dataclass(frozen=True)
class HistoricalDesignRecord:
    label: str
    intent_class: str
    material: str
    process: str
    geometry_class: str = ""
    status: str = ""
    metrics: dict = field(default_factory=dict)
    load_case: dict = field(default_factory=dict)
    simulation_results: dict = field(default_factory=dict)
    feature_tags: list[str] = field(default_factory=list)
    source: str = ""
    notes: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class GeometryKnowledgeGraph:
    def __init__(self) -> None:
        self._nodes: Dict[str, KGNode] = {}
        self._out: Dict[str, List[KGEdge]] = {}
        self._materials: Dict[str, MaterialProfile] = {}
        self._processes: Dict[str, ProcessProfile] = {}
        self._history: List[HistoricalDesignRecord] = []

    def add_node(self, key: str, label: str = "", desc: str = "") -> None:
        k = _norm_key(key)
        if not k:
            return
        self._nodes[k] = KGNode(key=k, label=label or k, desc=desc or "")

    def add_edge(self, src: str, rel: str, dst: str, note: str = "") -> None:
        s = _norm_key(src)
        r = _norm_key(rel)
        d = _norm_key(dst)
        if not s or not r or not d:
            return
        if s not in self._nodes:
            self.add_node(s, label=s)
        if d not in self._nodes:
            self.add_node(d, label=d)
        self._out.setdefault(s, []).append(KGEdge(src=s, rel=r, dst=d, note=note or ""))

    def add_material(self, profile: MaterialProfile) -> None:
        self._materials[_norm_key(profile.key)] = profile

    def add_process(self, profile: ProcessProfile) -> None:
        self._processes[_norm_key(profile.key)] = profile

    def add_history(self, record: HistoricalDesignRecord) -> None:
        self._history.append(record)

    def nodes(self) -> List[KGNode]:
        return sorted(self._nodes.values(), key=lambda node: node.key)

    def edges(self) -> List[KGEdge]:
        result: List[KGEdge] = []
        for key in sorted(self._out.keys()):
            result.extend(self._out[key])
        return result

    def materials(self) -> List[MaterialProfile]:
        return sorted(self._materials.values(), key=lambda item: item.key)

    def processes(self) -> List[ProcessProfile]:
        return sorted(self._processes.values(), key=lambda item: item.key)

    def history(self) -> List[HistoricalDesignRecord]:
        return list(self._history)

    def edges_from(self, src: str, rel: Optional[str] = None) -> List[KGEdge]:
        s = _norm_key(src)
        if s not in self._out:
            return []
        if rel is None:
            return list(self._out[s])
        relation = _norm_key(rel)
        return [edge for edge in self._out[s] if edge.rel == relation]

    def get_material(self, key: str) -> Optional[MaterialProfile]:
        aliases = {
            "pla_plus": "pla",
            "pla+": "pla",
            "aluminum": "aluminum_6061",
            "aluminium": "aluminum_6061",
            "steel": "stainless_steel_316l",
            "ti64": "titanium_ti64",
        }
        normalized = aliases.get(_norm_key(key), _norm_key(key))
        return self._materials.get(normalized)

    def get_process(self, key: str) -> Optional[ProcessProfile]:
        aliases = {
            "3d_print": "fdm",
            "3dprint": "fdm",
            "print": "fdm",
            "sla_print": "sla",
            "sls_print": "sls",
            "metal_print": "dmls",
            "cnc": "cnc_milling",
            "cast": "sand_casting",
        }
        normalized = aliases.get(_norm_key(key), _norm_key(key))
        return self._processes.get(normalized)

    def compatible_processes(self, material_key: str) -> List[ProcessProfile]:
        material = self.get_material(material_key)
        if material is None:
            return []
        family = _norm_key(material.family)
        return [
            process
            for process in self.processes()
            if not process.compatible_families or family in {_norm_key(item) for item in process.compatible_families}
        ]

    def recent_history(self, intent_class: str = "", limit: int = 6) -> List[HistoricalDesignRecord]:
        items = self._history
        if intent_class:
            normalized = _norm_key(intent_class)
            items = [record for record in items if _norm_key(record.intent_class) == normalized]
        return items[-limit:]

    def compatibility_matrix(self) -> dict[str, list[str]]:
        matrix: dict[str, list[str]] = {}
        for material in self.materials():
            matrix[material.key] = [process.key for process in self.compatible_processes(material.key)]
        return matrix

    def find_similar_designs(
        self,
        *,
        intent_class: str = "",
        geometry_class: str = "",
        material: str = "",
        process: str = "",
        min_load_n: float | None = None,
        max_load_n: float | None = None,
        limit: int = 6,
    ) -> List[HistoricalDesignRecord]:
        items = list(self._history)
        if intent_class:
            normalized = _norm_key(intent_class)
            items = [record for record in items if _norm_key(record.intent_class) == normalized]
        if geometry_class:
            normalized = _norm_key(geometry_class)
            items = [record for record in items if _norm_key(record.geometry_class or record.intent_class) == normalized]
        if material:
            normalized = _norm_key(material)
            items = [record for record in items if _norm_key(record.material) == normalized]
        if process:
            normalized = _norm_key(process)
            items = [record for record in items if _norm_key(record.process) == normalized]
        if min_load_n is not None or max_load_n is not None:
            filtered: List[HistoricalDesignRecord] = []
            for record in items:
                load_value = _extract_load_n(record)
                if load_value is None:
                    continue
                if min_load_n is not None and load_value < min_load_n:
                    continue
                if max_load_n is not None and load_value > max_load_n:
                    continue
                filtered.append(record)
            items = filtered
        return items[-limit:]

    def patterns_for_load(
        self,
        load_n: float,
        *,
        geometry_class: str = "",
        limit: int = 4,
    ) -> List[HistoricalDesignRecord]:
        window = max(abs(load_n) * 0.25, 50.0)
        return self.find_similar_designs(
            geometry_class=geometry_class,
            min_load_n=load_n - window,
            max_load_n=load_n + window,
            limit=limit,
        )

    def expand_requires(self, root: str, depth: int = 2) -> Tuple[Set[str], List[KGEdge]]:
        normalized = _norm_key(root)
        if not normalized:
            return set(), []
        seen: Set[str] = {normalized}
        used_edges: List[KGEdge] = []
        frontier: List[Tuple[str, int]] = [(normalized, 0)]
        while frontier:
            current, level = frontier.pop(0)
            if level >= depth:
                continue
            for edge in self.edges_from(current, "requires"):
                used_edges.append(edge)
                if edge.dst not in seen:
                    seen.add(edge.dst)
                    frontier.append((edge.dst, level + 1))
        return seen, used_edges

    def to_prompt_block(self, max_nodes: int = 18, max_edges_per_node: int = 6) -> str:
        curated = [
            "gearbox",
            "gear",
            "shaft",
            "bearing",
            "housing",
            "bolt",
            "nut",
            "washer",
            "hole",
            "pipe",
            "flange",
            "gasket",
            "key",
            "coupling",
            "motor",
            "impeller",
            "valve",
            "fastener",
        ]
        keys = [key for key in curated if key in self._nodes]
        if len(keys) < max_nodes:
            for node in self.nodes():
                if node.key in keys:
                    continue
                keys.append(node.key)
                if len(keys) >= max_nodes:
                    break

        lines: List[str] = []
        lines.append("MECHANICAL GEOMETRY KNOWLEDGE GRAPH")
        lines.append("  Each line: <component> <relation> <component> [note]")
        lines.append("")

        for key in keys:
            edges = self.edges_from(key)[:max_edges_per_node]
            if not edges:
                continue
            lines.append(f"{key}:")
            for edge in edges:
                note = f" ({edge.note})" if edge.note else ""
                lines.append(f"  - {edge.rel} -> {edge.dst}{note}")
            lines.append("")

        if self._materials:
            lines.append("MATERIAL PROFILES:")
            for material in self.materials()[:6]:
                lines.append(
                    f"  - {material.key}: density {material.density_g_cm3} g/cm3, "
                    f"yield {material.yield_strength_mpa} MPa, E={material.youngs_modulus_gpa} GPa, "
                    f"k={material.thermal_conductivity_w_mk} W/mK"
                )
            lines.append("")

        if self._processes:
            lines.append("MANUFACTURING PROCESSES:")
            for process in self.processes()[:6]:
                extra = f", overhang {process.max_overhang_deg} deg" if process.max_overhang_deg > 0 else ""
                if process.nozzle_mm > 0:
                    extra += f", nozzle {process.nozzle_mm} mm"
                if process.layer_height_mm > 0:
                    extra += f", layer {process.layer_height_mm} mm"
                if process.powder_size_um > 0:
                    extra += f", powder {process.powder_size_um:.0f} um"
                lines.append(
                    f"  - {process.key}: min wall {process.min_wall_mm} mm, min feature {process.min_feature_mm} mm{extra}"
                )
            lines.append("")

        recent = self.recent_history(limit=4)
        if recent:
            lines.append("RECENT DESIGN HISTORY:")
            for record in recent:
                load_value = _extract_load_n(record)
                load_text = f", load {load_value:.1f} N" if load_value is not None else ""
                status_text = f", status {record.status}" if record.status else ""
                lines.append(
                    f"  - {record.intent_class} / {record.material} / {record.process}{load_text}{status_text}: "
                    f"{json.dumps(record.metrics, sort_keys=True)[:120]}"
                )
            lines.append("")

        matrix = self.compatibility_matrix()
        if matrix:
            lines.append("COMPATIBILITY MATRIX:")
            for material_key in sorted(matrix.keys())[:6]:
                lines.append(f"  - {material_key}: {', '.join(matrix[material_key])}")
            lines.append("")

        return "\n".join(lines).strip() + "\n"


def _build_default_graph() -> GeometryKnowledgeGraph:
    graph = GeometryKnowledgeGraph()

    for key, label in [
        ("gearbox", "Gearbox"),
        ("housing", "Housing"),
        ("gear", "Gear"),
        ("shaft", "Shaft"),
        ("bearing", "Bearing"),
        ("key", "Key"),
        ("coupling", "Coupling"),
        ("bolt", "Bolt"),
        ("nut", "Nut"),
        ("washer", "Washer"),
        ("hole", "Hole"),
        ("pipe", "Pipe"),
        ("flange", "Flange"),
        ("gasket", "Gasket"),
        ("valve", "Valve"),
        ("motor", "Motor"),
        ("impeller", "Impeller"),
        ("fluid", "Fluid"),
        ("fastener", "Fastener"),
        ("part", "Part"),
    ]:
        graph.add_node(key, label)

    graph.add_edge("gear", "requires", "shaft", note="mounting/support")
    graph.add_edge("gear", "rotates_on", "bearing")
    graph.add_edge("gear", "transfers_power_to", "gear")
    graph.add_edge("gear", "keyed_to", "key")
    graph.add_edge("shaft", "supported_by", "bearing")
    graph.add_edge("shaft", "couples_to", "coupling")
    graph.add_edge("bolt", "passes_through", "hole")
    graph.add_edge("bolt", "fastens", "part")
    graph.add_edge("bolt", "uses", "washer")
    graph.add_edge("bolt", "uses", "nut")
    graph.add_edge("bolt", "is_a", "fastener")
    graph.add_edge("nut", "is_a", "fastener")
    graph.add_edge("washer", "is_a", "fastener")
    graph.add_edge("pipe", "connects", "flange")
    graph.add_edge("pipe", "carries", "fluid")
    graph.add_edge("flange", "uses", "gasket")
    graph.add_edge("flange", "fastened_by", "bolt")
    graph.add_edge("valve", "connects", "pipe")
    graph.add_edge("impeller", "requires", "shaft")
    graph.add_edge("impeller", "moves", "fluid")
    graph.add_edge("gearbox", "requires", "housing")
    graph.add_edge("gearbox", "requires", "shaft")
    graph.add_edge("gearbox", "requires", "gear")
    graph.add_edge("gearbox", "requires", "bearing")
    graph.add_edge("gearbox", "requires", "bolt")
    graph.add_edge("gearbox", "may_use", "motor")
    graph.add_edge("gearbox", "may_use", "coupling")

    for material in [
        MaterialProfile("pla", "PLA", "polymer", 1.24, 55.0, 3.5, 0.19, 1.80, 0.07, 2.2, 55.0, 1.25, "Good default for prototypes."),
        MaterialProfile("petg", "PETG", "polymer", 1.27, 50.0, 2.1, 0.21, 1.25, 0.09, 2.0, 75.0, 1.20, "Better toughness than PLA."),
        MaterialProfile("nylon", "Nylon", "polymer", 1.14, 70.0, 1.7, 0.25, 1.70, 0.14, 2.1, 110.0, 1.18, "Flexible engineering polymer."),
        MaterialProfile("aluminum_6061", "Aluminum 6061", "metal", 2.70, 276.0, 69.0, 167.0, 0.90, 0.55, 1.8, 200.0, 1.00, "General structural metal."),
        MaterialProfile("stainless_steel_316l", "Stainless Steel 316L", "metal", 8.00, 290.0, 193.0, 16.3, 0.50, 1.10, 1.8, 500.0, 1.00, "Corrosion resistant metal."),
        MaterialProfile("titanium_ti64", "Titanium Ti-6Al-4V", "metal", 4.43, 880.0, 114.0, 6.7, 0.53, 3.40, 1.7, 400.0, 1.00, "High strength-to-weight ratio."),
    ]:
        graph.add_material(material)

    for process in [
        ProcessProfile("fdm", "FDM", "additive", 1.6, 0.8, 12.0, 3.5, 45.0, 0.4, 0.2, 0.0, 0.0, 0.0, 1.0, 0.72, ("polymer",), "Extrusion-based printing."),
        ProcessProfile("sla", "SLA", "additive", 1.0, 0.3, 9.0, 4.2, 35.0, 0.0, 0.05, 0.0, 0.0, 0.0, 1.0, 0.9, ("polymer",), "High-resolution photopolymer printing."),
        ProcessProfile("sls", "SLS", "additive", 1.2, 0.6, 18.0, 6.5, 0.0, 0.0, 0.12, 60.0, 0.0, 0.0, 1.0, 0.95, ("polymer",), "Powder-bed polymer process."),
        ProcessProfile("dmls", "DMLS", "additive", 0.8, 0.4, 5.5, 18.0, 45.0, 0.0, 0.04, 40.0, 0.0, 0.0, 1.0, 0.92, ("metal",), "Metal powder-bed fusion."),
        ProcessProfile("cnc_milling", "CNC Milling", "subtractive", 1.0, 0.5, 24.0, 12.0, 0.0, 0.0, 0.0, 0.0, 3.0, 0.0, 1.0, 1.0, ("metal", "polymer"), "Tool-access constrained."),
        ProcessProfile("sand_casting", "Sand Casting", "casting", 3.0, 2.0, 40.0, 8.0, 0.0, 0.0, 0.0, 250.0, 0.0, 2.0, 1.015, 1.0, ("metal",), "Requires draft and shrink compensation."),
    ]:
        graph.add_process(process)

    return graph


def _default_extension_path() -> str:
    return os.path.join(os.path.dirname(__file__), "knowledge_graph.json")


def _default_history_path() -> str:
    return os.path.join(os.path.dirname(__file__), "knowledge_graph_history.json")


def _merge_extension(graph: GeometryKnowledgeGraph, data: dict) -> None:
    nodes = data.get("nodes", {})
    if isinstance(nodes, dict):
        for key, value in nodes.items():
            if isinstance(value, dict):
                graph.add_node(key, label=str(value.get("label", key)), desc=str(value.get("desc", "")))
            else:
                graph.add_node(str(key), label=str(value))

    edges = data.get("edges", [])
    if isinstance(edges, list):
        for edge in edges:
            if isinstance(edge, dict):
                graph.add_edge(
                    str(edge.get("src", "")),
                    str(edge.get("rel", "")),
                    str(edge.get("dst", "")),
                    note=str(edge.get("note", "")),
                )

    materials = data.get("materials", [])
    if isinstance(materials, list):
        for item in materials:
            if not isinstance(item, dict):
                continue
            graph.add_material(
                MaterialProfile(
                    key=_norm_key(str(item.get("key", ""))),
                    label=str(item.get("label", item.get("key", ""))),
                    family=str(item.get("family", "")),
                    density_g_cm3=float(item.get("density_g_cm3", 0.0) or 0.0),
                    yield_strength_mpa=float(item.get("yield_strength_mpa", 0.0) or 0.0),
                    youngs_modulus_gpa=float(item.get("youngs_modulus_gpa", 0.0) or 0.0),
                    thermal_conductivity_w_mk=float(item.get("thermal_conductivity_w_mk", 0.0) or 0.0),
                    specific_heat_j_gk=float(item.get("specific_heat_j_gk", 0.0) or 0.0),
                    cost_per_cm3_usd=float(item.get("cost_per_cm3_usd", 0.0) or 0.0),
                    design_safety_factor=float(item.get("design_safety_factor", 2.0) or 2.0),
                    max_service_temp_c=float(item.get("max_service_temp_c", 0.0) or 0.0),
                    anisotropy_penalty=float(item.get("anisotropy_penalty", 1.0) or 1.0),
                    notes=str(item.get("notes", "")),
                )
            )

    processes = data.get("processes", [])
    if isinstance(processes, list):
        for item in processes:
            if not isinstance(item, dict):
                continue
            families = item.get("compatible_families", [])
            graph.add_process(
                ProcessProfile(
                    key=_norm_key(str(item.get("key", ""))),
                    label=str(item.get("label", item.get("key", ""))),
                    category=str(item.get("category", "")),
                    min_wall_mm=float(item.get("min_wall_mm", 0.0) or 0.0),
                    min_feature_mm=float(item.get("min_feature_mm", 0.0) or 0.0),
                    throughput_cm3_per_hr=float(item.get("throughput_cm3_per_hr", 0.0) or 0.0),
                    machine_rate_usd_per_hr=float(item.get("machine_rate_usd_per_hr", 0.0) or 0.0),
                    max_overhang_deg=float(item.get("max_overhang_deg", 0.0) or 0.0),
                    nozzle_mm=float(item.get("nozzle_mm", 0.0) or 0.0),
                    layer_height_mm=float(item.get("layer_height_mm", 0.0) or 0.0),
                    powder_size_um=float(item.get("powder_size_um", 0.0) or 0.0),
                    tool_diameter_mm=float(item.get("tool_diameter_mm", 0.0) or 0.0),
                    draft_angle_deg=float(item.get("draft_angle_deg", 0.0) or 0.0),
                    shrinkage_factor=float(item.get("shrinkage_factor", 1.0) or 1.0),
                    anisotropy_z_penalty=float(item.get("anisotropy_z_penalty", 1.0) or 1.0),
                    compatible_families=tuple(str(value) for value in families) if isinstance(families, list) else (),
                    notes=str(item.get("notes", "")),
                )
            )

    history = data.get("history", [])
    if isinstance(history, list):
        for item in history:
            if not isinstance(item, dict):
                continue
            graph.add_history(
                HistoricalDesignRecord(
                    label=str(item.get("label", "")),
                    intent_class=str(item.get("intent_class", "")),
                    material=str(item.get("material", "")),
                    process=str(item.get("process", "")),
                    geometry_class=str(item.get("geometry_class", "")),
                    status=str(item.get("status", "")),
                    metrics=item.get("metrics", {}) if isinstance(item.get("metrics", {}), dict) else {},
                    load_case=item.get("load_case", {}) if isinstance(item.get("load_case", {}), dict) else {},
                    simulation_results=item.get("simulation_results", {}) if isinstance(item.get("simulation_results", {}), dict) else {},
                    feature_tags=[str(value) for value in item.get("feature_tags", [])] if isinstance(item.get("feature_tags", []), list) else [],
                    source=str(item.get("source", "")),
                    notes=str(item.get("notes", "")),
                )
            )


def load_knowledge_graph(json_path: Optional[str] = None) -> GeometryKnowledgeGraph:
    graph = _build_default_graph()

    extension_path = json_path or _default_extension_path()
    if os.path.exists(extension_path):
        try:
            with open(extension_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                _merge_extension(graph, data)
        except Exception:
            pass

    history_path = _default_history_path()
    if os.path.exists(history_path):
        try:
            with open(history_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, dict):
                _merge_extension(graph, {"history": data.get("history", [])})
        except Exception:
            pass

    return graph


def append_design_history(record: dict, history_path: Optional[str] = None, max_records: int = 250) -> None:
    path = history_path or _default_history_path()
    payload = {"history": []}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as handle:
                loaded = json.load(handle)
            if isinstance(loaded, dict) and isinstance(loaded.get("history"), list):
                payload["history"] = loaded["history"]
        except Exception:
            payload = {"history": []}

    payload["history"].append(record)
    payload["history"] = payload["history"][-max_records:]
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(payload, handle, indent=2)


def knowledge_graph_prompt_block() -> str:
    return load_knowledge_graph().to_prompt_block()


def _extract_load_n(record: HistoricalDesignRecord) -> float | None:
    for container in (record.load_case, record.metrics, record.simulation_results):
        if not isinstance(container, dict):
            continue
        for key in ("load_magnitude_n", "load_n", "force_n"):
            value = container.get(key)
            try:
                if value is not None:
                    return float(value)
            except (TypeError, ValueError):
                continue
    return None

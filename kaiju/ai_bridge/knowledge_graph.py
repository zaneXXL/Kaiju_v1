from __future__ import annotations

import json
import os
from collections import deque
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Set, Tuple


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


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _coerce_float(value: Any, default: float = 0.0) -> float:
    try:
        if value is None:
            return default
        return float(value)
    except (TypeError, ValueError):
        return default


def _deep_get(data: dict, *keys: str, default: Any = None) -> Any:
    for key in keys:
        if not isinstance(data, dict):
            return default
        data = data.get(key)
    return data if data is not None else default


@dataclass
class GraphNode:
    """Universal node in Kaiju's relational Context Graph."""

    id: str
    node_type: str
    data: dict = field(default_factory=dict)
    tags: List[str] = field(default_factory=list)
    created_at: str = field(default_factory=_utc_now)
    confidence: float = 1.0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "node_type": self.node_type,
            "data": self.data,
            "tags": list(self.tags),
            "created_at": self.created_at,
            "confidence": float(self.confidence),
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "GraphNode":
        return cls(
            id=str(payload.get("id", "")),
            node_type=str(payload.get("node_type", payload.get("type", "unknown"))),
            data=payload.get("data", {}) if isinstance(payload.get("data", {}), dict) else {},
            tags=[str(tag) for tag in payload.get("tags", [])] if isinstance(payload.get("tags", []), list) else [],
            created_at=str(payload.get("created_at", _utc_now())),
            confidence=_coerce_float(payload.get("confidence", 1.0), 1.0),
        )


@dataclass
class GraphEdge:
    """Relationship between two Context Graph nodes."""

    source_id: str
    target_id: str
    edge_type: str
    weight: float = 1.0
    metadata: dict = field(default_factory=dict)

    def key(self) -> tuple[str, str, str]:
        return (self.source_id, self.target_id, self.edge_type)

    def to_dict(self) -> dict:
        return {
            "source_id": self.source_id,
            "target_id": self.target_id,
            "edge_type": self.edge_type,
            "weight": float(self.weight),
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "GraphEdge":
        return cls(
            source_id=str(payload.get("source_id", payload.get("source", ""))),
            target_id=str(payload.get("target_id", payload.get("target", ""))),
            edge_type=str(payload.get("edge_type", payload.get("type", "RELATED_TO"))).upper(),
            weight=_coerce_float(payload.get("weight", 1.0), 1.0),
            metadata=payload.get("metadata", {}) if isinstance(payload.get("metadata", {}), dict) else {},
        )


class ContextGraph:
    """Relational engineering memory graph for designs, materials, results, and intent."""

    def __init__(self, *, version: str = "2.0.0") -> None:
        self.version = version
        self.nodes: Dict[str, GraphNode] = {}
        self.edges: List[GraphEdge] = []
        self.auto_learning_enabled = True

    def add_node(
        self,
        node: GraphNode | dict | None = None,
        *,
        node_id: str = "",
        node_type: str = "",
        data: Optional[dict] = None,
        tags: Optional[List[str]] = None,
        confidence: float = 1.0,
    ) -> GraphNode:
        if isinstance(node, dict):
            node = GraphNode.from_dict(node)
        elif node is None:
            node = GraphNode(
                id=node_id,
                node_type=node_type,
                data=data or {},
                tags=tags or [],
                confidence=confidence,
            )
        if not node.id:
            label = str((node.data or {}).get("label") or (node.data or {}).get("name") or node.node_type)
            node.id = f"{_norm_key(node.node_type)}:{_norm_key(label)}"
        node.id = _norm_key(node.id).replace("__", "_")
        node.node_type = _norm_key(node.node_type or "unknown")
        existing = self.nodes.get(node.id)
        if existing:
            merged_data = {**existing.data, **node.data}
            merged_tags = sorted({*existing.tags, *node.tags})
            self.nodes[node.id] = GraphNode(
                id=node.id,
                node_type=node.node_type or existing.node_type,
                data=merged_data,
                tags=merged_tags,
                created_at=existing.created_at,
                confidence=max(float(existing.confidence), float(node.confidence)),
            )
        else:
            node.tags = sorted({_norm_key(tag) for tag in node.tags if str(tag).strip()})
            self.nodes[node.id] = node
        return self.nodes[node.id]

    def add_edge(
        self,
        edge: GraphEdge | dict | None = None,
        *,
        source_id: str = "",
        target_id: str = "",
        edge_type: str = "RELATED_TO",
        weight: float = 1.0,
        metadata: Optional[dict] = None,
    ) -> GraphEdge:
        if isinstance(edge, dict):
            edge = GraphEdge.from_dict(edge)
        elif edge is None:
            edge = GraphEdge(
                source_id=source_id,
                target_id=target_id,
                edge_type=edge_type,
                weight=weight,
                metadata=metadata or {},
            )
        edge.source_id = _norm_key(edge.source_id).replace("__", "_")
        edge.target_id = _norm_key(edge.target_id).replace("__", "_")
        edge.edge_type = _norm_key(edge.edge_type).upper()
        if not edge.source_id or not edge.target_id:
            return edge
        if edge.source_id not in self.nodes:
            self.add_node(node_id=edge.source_id, node_type="unknown", data={"label": edge.source_id}, confidence=0.5)
        if edge.target_id not in self.nodes:
            self.add_node(node_id=edge.target_id, node_type="unknown", data={"label": edge.target_id}, confidence=0.5)
        for index, existing in enumerate(self.edges):
            if existing.key() == edge.key():
                merged = GraphEdge(
                    source_id=edge.source_id,
                    target_id=edge.target_id,
                    edge_type=edge.edge_type,
                    weight=max(existing.weight, edge.weight),
                    metadata={**existing.metadata, **edge.metadata},
                )
                self.edges[index] = merged
                return merged
        self.edges.append(edge)
        return edge

    def nodes_by_type(self, node_type: str) -> List[GraphNode]:
        wanted = _norm_key(node_type).rstrip("s")
        aliases = {
            "sim": "sim_result",
            "simulation": "sim_result",
            "result": "sim_result",
            "mfg": "mfg_profile",
            "manufacturing": "mfg_profile",
            "variant": "design_variant",
        }
        wanted = aliases.get(wanted, wanted)
        return [
            node for node in self.nodes.values()
            if node.node_type == wanted or node.node_type.rstrip("s") == wanted
        ]

    def edges_for(self, node_id: str, *, direction: str = "both") -> List[GraphEdge]:
        normalized = _norm_key(node_id)
        return [
            edge for edge in self.edges
            if direction in ("both", "out") and edge.source_id == normalized
            or direction in ("both", "in") and edge.target_id == normalized
        ]

    def query(self, cypher_like_query: str) -> List[GraphNode]:
        try:
            from graph_query import execute_graph_query
        except ImportError:
            from .graph_query import execute_graph_query

        result = execute_graph_query(self, cypher_like_query)
        return [GraphNode.from_dict(item) for item in result.get("nodes", [])]

    def find_similar(self, design_id: str, top_k: int = 5) -> List[Tuple[GraphNode, float]]:
        origin = self.nodes.get(_norm_key(design_id))
        if not origin:
            candidates = [node for node in self.nodes.values() if _norm_key(design_id) in _norm_key(node.id)]
            origin = candidates[0] if candidates else None
        if not origin:
            return []

        def score(candidate: GraphNode) -> float:
            if candidate.id == origin.id:
                return -1.0
            origin_tags = set(origin.tags)
            candidate_tags = set(candidate.tags)
            tag_score = len(origin_tags & candidate_tags) / max(1, len(origin_tags | candidate_tags))
            data_score = 0.0
            for key in ("material", "process", "geometry_class", "intent_class", "label"):
                if _norm_key(str(origin.data.get(key, ""))) and _norm_key(str(origin.data.get(key, ""))) == _norm_key(str(candidate.data.get(key, ""))):
                    data_score += 0.16
            return min(1.0, tag_score * 0.55 + data_score + candidate.confidence * 0.10)

        same_type = [node for node in self.nodes.values() if node.node_type == origin.node_type]
        ranked = [(node, score(node)) for node in same_type]
        ranked = [(node, value) for node, value in ranked if value >= 0]
        ranked.sort(key=lambda item: item[1], reverse=True)
        return ranked[: max(1, int(top_k))]

    def suggest_material(self, constraints: dict) -> List[GraphNode]:
        materials = self.nodes_by_type("material")
        if not materials:
            return []

        max_density = _coerce_float(constraints.get("density_max", constraints.get("density_g_cm3_max", constraints.get("density", constraints.get("max_density")))), 0.0)
        min_yield = _coerce_float(constraints.get("yield_min", constraints.get("yield_strength_mpa_min", constraints.get("yield", constraints.get("min_yield")))), 0.0)
        max_cost = _coerce_float(constraints.get("cost_max", constraints.get("cost_per_cm3_usd_max", constraints.get("cost", constraints.get("max_cost")))), 0.0)
        min_temp = _coerce_float(constraints.get("temperature_min", constraints.get("max_service_temp_c_min", constraints.get("service_temp_c", constraints.get("min_temp")))), 0.0)
        min_conductivity = _coerce_float(constraints.get("conductivity_min", constraints.get("thermal_conductivity_w_mk_min", constraints.get("thermal_conductivity"))), 0.0)

        scored: list[tuple[GraphNode, float]] = []
        for material in materials:
            data = material.data
            score = 0.0
            checks = 0
            density = _coerce_float(data.get("density_g_cm3"))
            yield_strength = _coerce_float(data.get("yield_strength_mpa"))
            cost = _coerce_float(data.get("cost_per_cm3_usd"))
            temp = _coerce_float(data.get("max_service_temp_c"))
            conductivity = _coerce_float(data.get("thermal_conductivity_w_mk"))
            if max_density:
                checks += 1
                score += 1.0 if density and density <= max_density else max(0.0, 1.0 - (density - max_density) / max(max_density, 1.0))
            if min_yield:
                checks += 1
                score += 1.0 if yield_strength >= min_yield else max(0.0, yield_strength / max(min_yield, 1.0))
            if max_cost:
                checks += 1
                score += 1.0 if cost and cost <= max_cost else max(0.0, 1.0 - (cost - max_cost) / max(max_cost, 1.0))
            if min_temp:
                checks += 1
                score += 1.0 if temp >= min_temp else max(0.0, temp / max(min_temp, 1.0))
            if min_conductivity:
                checks += 1
                score += 1.0 if conductivity >= min_conductivity else max(0.0, conductivity / max(min_conductivity, 1.0))
            if checks == 0:
                score = yield_strength / max(density, 0.1)
            else:
                score /= checks
            material.data["context_graph_score"] = round(score, 4)
            scored.append((material, score))
        scored.sort(key=lambda item: item[1], reverse=True)
        return [item[0] for item in scored[:8]]

    def get_design_lineage(self, design_id: str) -> List[GraphNode]:
        start = _norm_key(design_id)
        lineage: List[GraphNode] = []
        seen: set[str] = set()
        queue: deque[str] = deque([start])
        while queue:
            node_id = queue.popleft()
            if node_id in seen:
                continue
            seen.add(node_id)
            node = self.nodes.get(node_id)
            if node:
                lineage.append(node)
            for edge in self.edges:
                if edge.edge_type in {"DERIVED_FROM", "VARIANT_OF", "SIMILAR_TO"}:
                    if edge.source_id == node_id and edge.target_id not in seen:
                        queue.append(edge.target_id)
                    elif edge.target_id == node_id and edge.source_id not in seen:
                        queue.append(edge.source_id)
        return lineage

    def auto_index(self, design_result: dict) -> dict:
        if not self.auto_learning_enabled or not isinstance(design_result, dict):
            return {"indexed": False, "nodes": [], "edges": []}

        created_nodes: list[GraphNode] = []
        created_edges: list[GraphEdge] = []

        def remember_node(node: GraphNode) -> GraphNode:
            saved = self.add_node(node)
            created_nodes.append(saved)
            return saved

        def remember_edge(edge: GraphEdge) -> GraphEdge:
            saved = self.add_edge(edge)
            created_edges.append(saved)
            return saved

        result_type = str(design_result.get("type", design_result.get("result_type", "design")) or "design")
        payload = design_result.get("data") if isinstance(design_result.get("data"), dict) else design_result
        shape_id = str(payload.get("objectId", payload.get("shape_id", payload.get("shapeId", ""))) or "").strip()
        label = str(payload.get("label", design_result.get("label", shape_id or "design")) or "design").strip()
        command = design_result.get("command") if isinstance(design_result.get("command"), dict) else {}
        params = command.get("params", {}) if isinstance(command.get("params", {}), dict) else {}
        material = str(payload.get("material", params.get("material", design_result.get("material", ""))) or "").strip()
        process = str(payload.get("process", params.get("process", design_result.get("process", ""))) or "").strip()
        geometry_class = str(payload.get("geometry_class", command.get("type", result_type)) or result_type).split(".")[-1]

        if result_type.endswith("_result") or "sim" in result_type or any(key in payload for key in ("peak_stress_mpa", "drag_coefficient", "safety_factor")):
            sim_id = f"sim_result:{_norm_key(result_type)}:{_norm_key(shape_id or label)}:{len(self.nodes)}"
            sim_node = remember_node(GraphNode(
                id=sim_id,
                node_type="sim_result",
                data={**payload, "result_type": result_type, "label": label or shape_id, "shape_id": shape_id},
                tags=sorted({"simulation", _norm_key(result_type), _norm_key(geometry_class)}),
                confidence=1.0,
            ))
            if shape_id:
                design_id = f"design:{_norm_key(shape_id)}"
                remember_node(GraphNode(
                    id=design_id,
                    node_type="design",
                    data={"shape_id": shape_id, "label": label or shape_id, "geometry_class": geometry_class},
                    tags=["design", _norm_key(geometry_class)],
                    confidence=0.9,
                ))
                remember_edge(GraphEdge(sim_node.id, design_id, "SIMULATES", 1.0, {"result_type": result_type}))
                sf = _coerce_float(payload.get("safety_factor"), 0.0)
                relation = "PASSED_AT" if sf >= 1.0 or not sf else "FAILED_AT"
                remember_edge(GraphEdge(design_id, sim_node.id, relation, 1.0, {"safety_factor": sf}))
            if material:
                mat_id = f"material:{_norm_key(material)}"
                remember_edge(GraphEdge(sim_node.id, mat_id, "USED_MATERIAL", 0.82, {}))
            return {
                "indexed": True,
                "nodes": [node.to_dict() for node in created_nodes],
                "edges": [edge.to_dict() for edge in created_edges],
                "primary_node_id": sim_node.id,
            }

        design_id = f"design:{_norm_key(shape_id or label)}"
        design_node = remember_node(GraphNode(
            id=design_id,
            node_type="design",
            data={
                "shape_id": shape_id,
                "label": label,
                "geometry_class": geometry_class,
                "material": material,
                "process": process,
                "volume_cubic_mm": payload.get("volume_cubic_mm", payload.get("volumeCubicMm", 0.0)),
                "triangle_count": payload.get("triangleCount", payload.get("triangle_count", 0)),
                "params": params,
                "command_type": command.get("type", result_type),
            },
            tags=sorted({"design", _norm_key(geometry_class), _norm_key(material), _norm_key(process)} - {""}),
            confidence=1.0,
        ))
        if material:
            material_id = f"material:{_norm_key(material)}"
            remember_edge(GraphEdge(material_id, design_node.id, "USED_IN", 0.9, {"source": "auto_index"}))
        if process:
            process_id = f"mfg_profile:{_norm_key(process)}"
            remember_edge(GraphEdge(design_node.id, process_id, "MANUFACTURED_BY", 0.72, {"source": "auto_index"}))
        source_shape = str(params.get("source_shape_id", params.get("shape_id", params.get("sourceRef", ""))) or "")
        if source_shape and source_shape != shape_id:
            remember_edge(GraphEdge(design_node.id, f"design:{_norm_key(source_shape)}", "DERIVED_FROM", 0.75, {"command": command.get("type", "")}))
        return {
            "indexed": True,
            "nodes": [node.to_dict() for node in created_nodes],
            "edges": [edge.to_dict() for edge in created_edges],
            "primary_node_id": design_node.id,
        }

    def export_subgraph(self, root_id: str = "", depth: int = 2) -> dict:
        if not self.nodes:
            return {"nodes": [], "edges": [], "root_id": root_id, "depth": depth}
        root = _norm_key(root_id)
        if not root or root not in self.nodes:
            root = next(iter(self.nodes.keys()))
        max_depth = max(0, min(int(depth), 6))
        seen = {root}
        queue: deque[tuple[str, int]] = deque([(root, 0)])
        while queue:
            current, level = queue.popleft()
            if level >= max_depth:
                continue
            for edge in self.edges_for(current):
                other = edge.target_id if edge.source_id == current else edge.source_id
                if other and other not in seen:
                    seen.add(other)
                    queue.append((other, level + 1))
        edges = [edge for edge in self.edges if edge.source_id in seen and edge.target_id in seen]
        return {
            "nodes": [self.nodes[node_id].to_dict() for node_id in sorted(seen) if node_id in self.nodes],
            "edges": [edge.to_dict() for edge in edges],
            "root_id": root,
            "depth": max_depth,
            "version": self.version,
        }

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "auto_learning_enabled": self.auto_learning_enabled,
            "nodes": [node.to_dict() for node in sorted(self.nodes.values(), key=lambda item: item.id)],
            "edges": [edge.to_dict() for edge in self.edges],
        }

    @classmethod
    def from_dict(cls, payload: dict) -> "ContextGraph":
        graph = cls(version=str(payload.get("version", "2.0.0")))
        graph.auto_learning_enabled = bool(payload.get("auto_learning_enabled", True))
        for node_payload in payload.get("nodes", []):
            if isinstance(node_payload, dict):
                graph.add_node(GraphNode.from_dict(node_payload))
        for edge_payload in payload.get("edges", []):
            if isinstance(edge_payload, dict):
                graph.add_edge(GraphEdge.from_dict(edge_payload))
        return graph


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

    def materials_by_category(self, category: str = "") -> List[MaterialProfile]:
        normalized = _norm_key(category)
        if not normalized:
            return self.materials()
        return [
            material for material in self.materials()
            if _norm_key(material.family) == normalized
        ]

    def search_materials(self, query: str = "", category: str = "") -> List[MaterialProfile]:
        items = self.materials_by_category(category)
        normalized = _norm_key(query)
        if not normalized:
            return items
        return [
            material for material in items
            if normalized in _norm_key(material.key)
            or normalized in _norm_key(material.label)
            or normalized in _norm_key(material.notes)
        ]

    def compare_materials(self, material_keys: List[str]) -> dict:
        profiles = [self.get_material(key) for key in material_keys]
        selected = [profile for profile in profiles if profile is not None]
        if not selected:
            return {"materials": [], "rankings": {}, "best": {}}

        def best_by(attr: str, reverse: bool = True) -> list[str]:
            return [
                profile.key for profile in sorted(
                    selected,
                    key=lambda item: float(getattr(item, attr)),
                    reverse=reverse,
                )
            ]

        rankings = {
            "strength": best_by("yield_strength_mpa"),
            "stiffness": best_by("youngs_modulus_gpa"),
            "thermal_conductivity": best_by("thermal_conductivity_w_mk"),
            "lightweight": best_by("density_g_cm3", reverse=False),
            "low_cost": best_by("cost_per_cm3_usd", reverse=False),
            "temperature": best_by("max_service_temp_c"),
        }
        best = {metric: order[0] for metric, order in rankings.items() if order}
        return {
            "materials": [profile.to_dict() for profile in selected],
            "rankings": rankings,
            "best": best,
        }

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

    for material in [
        MaterialProfile("abs", "ABS", "polymer", 1.04, 42.0, 2.2, 0.18, 1.30, 0.08, 2.0, 90.0, 1.25, "Tough consumer-product polymer."),
        MaterialProfile("asa", "ASA", "polymer", 1.07, 48.0, 2.3, 0.17, 1.25, 0.10, 2.0, 95.0, 1.22, "UV-stable ABS alternative."),
        MaterialProfile("pc", "Polycarbonate", "polymer", 1.20, 65.0, 2.4, 0.20, 1.20, 0.16, 2.2, 120.0, 1.18, "Transparent high-impact polymer."),
        MaterialProfile("peek", "PEEK", "polymer", 1.30, 97.0, 3.6, 0.25, 1.34, 0.95, 2.0, 250.0, 1.10, "High-temperature engineering polymer."),
        MaterialProfile("pei_ultem", "PEI Ultem", "polymer", 1.27, 110.0, 3.2, 0.22, 1.25, 0.70, 2.0, 170.0, 1.12, "Aerospace flame-retardant polymer."),
        MaterialProfile("pp", "Polypropylene", "polymer", 0.90, 35.0, 1.5, 0.22, 1.90, 0.05, 2.0, 100.0, 1.25, "Chemical-resistant lightweight polymer."),
        MaterialProfile("hdpe", "HDPE", "polymer", 0.95, 28.0, 1.0, 0.50, 1.90, 0.04, 2.0, 85.0, 1.25, "Low-cost chemical tank polymer."),
        MaterialProfile("pom_acetal", "POM Acetal", "polymer", 1.41, 70.0, 3.0, 0.31, 1.47, 0.10, 2.0, 105.0, 1.12, "Low-friction precision polymer."),
        MaterialProfile("ptfe", "PTFE", "polymer", 2.20, 23.0, 0.6, 0.25, 1.00, 0.22, 2.2, 260.0, 1.05, "Very low-friction fluoropolymer."),
        MaterialProfile("pmma", "PMMA Acrylic", "polymer", 1.18, 65.0, 3.2, 0.19, 1.47, 0.08, 2.0, 85.0, 1.15, "Clear rigid polymer."),
        MaterialProfile("tpu_95a", "TPU 95A", "elastomer", 1.21, 28.0, 0.08, 0.20, 1.70, 0.13, 2.5, 80.0, 1.35, "Flexible printable elastomer."),
        MaterialProfile("silicone_50a", "Silicone 50A", "elastomer", 1.12, 7.0, 0.01, 0.20, 1.50, 0.18, 3.0, 200.0, 1.15, "Soft high-temperature elastomer."),
        MaterialProfile("aluminum_7075", "Aluminum 7075-T6", "metal", 2.81, 503.0, 71.7, 130.0, 0.96, 0.75, 1.7, 150.0, 1.00, "High-strength aerospace aluminum."),
        MaterialProfile("aluminum_2024", "Aluminum 2024-T3", "metal", 2.78, 345.0, 73.1, 121.0, 0.88, 0.68, 1.7, 150.0, 1.00, "Fatigue-resistant aircraft aluminum."),
        MaterialProfile("aluminum_5052", "Aluminum 5052", "metal", 2.68, 193.0, 70.3, 138.0, 0.88, 0.45, 1.8, 150.0, 1.00, "Formable corrosion-resistant aluminum."),
        MaterialProfile("copper_c101", "Copper C101", "metal", 8.94, 70.0, 117.0, 391.0, 0.385, 1.35, 1.8, 200.0, 1.00, "High-purity thermal/electrical conductor."),
        MaterialProfile("copper_c110", "Copper C110", "metal", 8.89, 69.0, 115.0, 385.0, 0.385, 1.05, 1.8, 200.0, 1.00, "Common ETP copper."),
        MaterialProfile("brass_360", "Brass 360", "metal", 8.50, 310.0, 97.0, 115.0, 0.38, 0.85, 1.8, 200.0, 1.00, "Free-machining brass."),
        MaterialProfile("bronze_932", "Bearing Bronze 932", "metal", 8.83, 125.0, 103.0, 52.0, 0.38, 1.10, 1.9, 250.0, 1.00, "Bearing and bushing bronze."),
        MaterialProfile("mild_steel_a36", "Mild Steel A36", "metal", 7.85, 250.0, 200.0, 54.0, 0.49, 0.35, 1.8, 425.0, 1.00, "Low-cost structural steel."),
        MaterialProfile("steel_4140", "Steel 4140", "metal", 7.85, 655.0, 205.0, 42.0, 0.48, 0.62, 1.8, 480.0, 1.00, "Heat-treatable alloy steel."),
        MaterialProfile("steel_4340", "Steel 4340", "metal", 7.85, 860.0, 205.0, 44.0, 0.48, 0.78, 1.7, 480.0, 1.00, "High-strength aircraft steel."),
        MaterialProfile("tool_steel_d2", "Tool Steel D2", "metal", 7.70, 1530.0, 210.0, 20.0, 0.46, 1.20, 1.6, 520.0, 1.00, "Wear-resistant tool steel."),
        MaterialProfile("stainless_steel_304", "Stainless Steel 304", "metal", 8.00, 215.0, 193.0, 16.2, 0.50, 0.80, 1.8, 500.0, 1.00, "General corrosion-resistant stainless."),
        MaterialProfile("stainless_steel_17_4ph", "Stainless Steel 17-4PH", "metal", 7.75, 1000.0, 200.0, 18.0, 0.46, 1.35, 1.6, 315.0, 1.00, "Precipitation-hardened stainless."),
        MaterialProfile("inconel_625", "Inconel 625", "superalloy", 8.44, 460.0, 207.0, 9.8, 0.41, 4.20, 1.6, 870.0, 1.00, "Nickel superalloy for corrosion/heat."),
        MaterialProfile("inconel_718", "Inconel 718", "superalloy", 8.19, 1035.0, 200.0, 11.4, 0.44, 4.80, 1.6, 700.0, 1.00, "High-strength nickel superalloy."),
        MaterialProfile("hastelloy_x", "Hastelloy X", "superalloy", 8.22, 360.0, 205.0, 9.1, 0.49, 5.20, 1.6, 900.0, 1.00, "Combustor-grade nickel alloy."),
        MaterialProfile("magnesium_az31", "Magnesium AZ31", "metal", 1.77, 200.0, 45.0, 96.0, 1.00, 0.90, 1.9, 120.0, 1.00, "Very lightweight magnesium alloy."),
        MaterialProfile("zinc_zamak3", "Zamak 3", "metal", 6.60, 208.0, 83.0, 113.0, 0.42, 0.42, 1.9, 100.0, 1.00, "Die-cast zinc alloy."),
        MaterialProfile("tungsten", "Tungsten", "metal", 19.25, 750.0, 411.0, 174.0, 0.13, 8.50, 1.6, 1200.0, 1.00, "Very dense high-temperature metal."),
        MaterialProfile("carbon_fiber_epoxy", "Carbon Fiber Epoxy", "composite", 1.60, 600.0, 70.0, 6.0, 0.85, 1.80, 1.9, 120.0, 1.45, "High stiffness-to-weight composite."),
        MaterialProfile("glass_fiber_nylon", "Glass Fiber Nylon", "composite", 1.35, 125.0, 7.5, 0.35, 1.50, 0.22, 2.0, 140.0, 1.35, "Stiff reinforced printable polymer."),
        MaterialProfile("carbon_fiber_peek", "Carbon Fiber PEEK", "composite", 1.40, 150.0, 18.0, 0.60, 1.20, 1.25, 1.9, 260.0, 1.30, "High-temp reinforced polymer."),
        MaterialProfile("g10_fr4", "G10/FR4", "composite", 1.85, 310.0, 22.0, 0.30, 1.10, 0.18, 2.0, 130.0, 1.25, "Electrical insulating laminate."),
        MaterialProfile("alumina_96", "Alumina 96%", "ceramic", 3.70, 300.0, 300.0, 25.0, 0.78, 0.75, 2.8, 1000.0, 1.00, "Electrical/thermal ceramic."),
        MaterialProfile("zirconia", "Zirconia", "ceramic", 6.05, 900.0, 200.0, 2.5, 0.46, 1.60, 2.8, 1000.0, 1.00, "Tough engineering ceramic."),
        MaterialProfile("silicon_carbide", "Silicon Carbide", "ceramic", 3.21, 400.0, 410.0, 120.0, 0.75, 2.80, 3.0, 1400.0, 1.00, "High-temperature wear ceramic."),
        MaterialProfile("borosilicate_glass", "Borosilicate Glass", "ceramic", 2.23, 35.0, 64.0, 1.2, 0.83, 0.12, 3.2, 500.0, 1.00, "Thermal-shock resistant glass."),
        MaterialProfile("soda_lime_glass", "Soda Lime Glass", "ceramic", 2.50, 33.0, 70.0, 1.0, 0.84, 0.06, 3.2, 300.0, 1.00, "Low-cost glass."),
        MaterialProfile("graphite", "Graphite", "carbon", 1.80, 35.0, 10.0, 120.0, 0.71, 0.45, 2.5, 500.0, 1.20, "Machinable high-temperature carbon."),
        MaterialProfile("epoxy_cast", "Cast Epoxy", "polymer", 1.18, 45.0, 2.8, 0.20, 1.10, 0.09, 2.2, 120.0, 1.20, "Casting and potting resin."),
        MaterialProfile("phenolic", "Phenolic", "polymer", 1.35, 70.0, 6.0, 0.25, 1.30, 0.12, 2.2, 160.0, 1.20, "Heat-resistant thermoset."),
        MaterialProfile("wood_birch_plywood", "Birch Plywood", "natural", 0.70, 35.0, 10.0, 0.13, 1.70, 0.02, 3.0, 80.0, 1.80, "Low-cost anisotropic sheet material."),
        MaterialProfile("balsa", "Balsa", "natural", 0.16, 10.0, 3.0, 0.05, 1.70, 0.03, 3.5, 70.0, 2.00, "Ultra-light natural core material."),
        MaterialProfile("concrete", "Concrete", "civil", 2.40, 30.0, 30.0, 1.7, 0.88, 0.01, 3.5, 200.0, 1.00, "Compression-focused civil material."),
        MaterialProfile("carbon_carbon", "Carbon-Carbon", "composite", 1.75, 180.0, 80.0, 40.0, 0.71, 8.00, 2.4, 2000.0, 1.35, "Extreme-temperature aerospace composite."),
        MaterialProfile("kevlar_epoxy", "Kevlar Epoxy", "composite", 1.38, 500.0, 35.0, 0.04, 1.40, 2.10, 2.2, 140.0, 1.55, "Impact-resistant aramid composite."),
        MaterialProfile("nickel_200", "Nickel 200", "metal", 8.90, 150.0, 204.0, 70.0, 0.44, 2.20, 1.8, 600.0, 1.00, "Pure nickel corrosion service."),
        MaterialProfile("monel_400", "Monel 400", "superalloy", 8.80, 240.0, 179.0, 22.0, 0.43, 3.10, 1.8, 550.0, 1.00, "Marine nickel-copper alloy."),
        MaterialProfile("tin_babbitt", "Tin Babbitt", "metal", 7.30, 60.0, 50.0, 50.0, 0.23, 1.70, 2.2, 120.0, 1.00, "Soft bearing alloy."),
        MaterialProfile("lead", "Lead", "metal", 11.34, 12.0, 16.0, 35.0, 0.13, 0.50, 4.0, 100.0, 1.00, "Dense shielding metal."),
        MaterialProfile("silver", "Silver", "metal", 10.49, 55.0, 83.0, 429.0, 0.24, 7.50, 2.0, 200.0, 1.00, "Highest thermal/electrical conductivity."),
        MaterialProfile("gold", "Gold", "metal", 19.30, 120.0, 79.0, 318.0, 0.13, 60.0, 2.0, 200.0, 1.00, "Corrosion-proof electrical contact metal."),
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

    # ── 13.3 MatWeb & Fastener databases community import ──
    try:
        from templates_db import MATWEB_MATERIALS, FASTENER_STANDARDS
        for key, p in MATWEB_MATERIALS.items():
            graph.add_material(
                MaterialProfile(
                    key=key,
                    label=p["label"],
                    family=p["family"],
                    density_g_cm3=p["density_g_cm3"],
                    yield_strength_mpa=p["yield_strength_mpa"],
                    youngs_modulus_gpa=p["youngs_modulus_gpa"],
                    thermal_conductivity_w_mk=p["thermal_conductivity_w_mk"],
                    specific_heat_j_gk=p["specific_heat_j_gk"],
                    cost_per_cm3_usd=p["cost_per_cm3_usd"],
                    design_safety_factor=p["design_safety_factor"],
                    max_service_temp_c=p["max_service_temp_c"],
                    notes=p["notes"]
                )
            )
        for standard, fasteners in FASTENER_STANDARDS.items():
            for f_key, p in fasteners.items():
                node_key = f"{standard}_{f_key}".lower()
                graph.add_node(node_key, label=f"{standard} {f_key}", desc=f"Standard fastener thread diam: {p.get('thread_diam_mm')}mm, pitch: {p.get('pitch_mm')}mm")
                graph.add_edge(node_key, "is_a", "fastener", note=f"{standard} standard spec")
    except Exception:
        pass

    return graph


def _default_extension_path() -> str:
    return os.path.join(os.path.dirname(__file__), "knowledge_graph.json")


def _default_history_path() -> str:
    return os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "knowledge", "knowledge_graph_history.json")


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


def material_database_payload(category: str = "", search: str = "", limit: int = 200) -> dict:
    graph = load_knowledge_graph()
    materials = graph.search_materials(search, category)
    limit = max(1, min(int(limit), 500))
    categories = sorted({material.family for material in graph.materials()})
    return {
        "materials": [material.to_dict() for material in materials[:limit]],
        "count": len(materials),
        "categories": categories,
        "category": category,
        "search": search,
    }


def compare_materials_payload(material_keys: List[str]) -> dict:
    return load_knowledge_graph().compare_materials(material_keys)


def _context_graph_seed() -> ContextGraph:
    legacy = load_knowledge_graph()
    graph = ContextGraph()

    for node in legacy.nodes():
        graph.add_node(GraphNode(
            id=f"component:{node.key}",
            node_type="component",
            data={"label": node.label, "description": node.desc},
            tags=["component", node.key],
            confidence=1.0,
        ))
    for edge in legacy.edges():
        graph.add_edge(GraphEdge(
            source_id=f"component:{edge.src}",
            target_id=f"component:{edge.dst}",
            edge_type=edge.rel.upper(),
            weight=0.78,
            metadata={"note": edge.note, "source": "legacy_mechanical_graph"},
        ))
    for material in legacy.materials():
        graph.add_node(GraphNode(
            id=f"material:{material.key}",
            node_type="material",
            data=material.to_dict(),
            tags=["material", _norm_key(material.family), material.key],
            confidence=1.0,
        ))
    for process in legacy.processes():
        graph.add_node(GraphNode(
            id=f"mfg_profile:{process.key}",
            node_type="mfg_profile",
            data=process.to_dict(),
            tags=["manufacturing", _norm_key(process.category), process.key],
            confidence=1.0,
        ))
        for family in process.compatible_families:
            for material in legacy.materials_by_category(family):
                graph.add_edge(GraphEdge(
                    source_id=f"material:{material.key}",
                    target_id=f"mfg_profile:{process.key}",
                    edge_type="MANUFACTURED_BY",
                    weight=0.68,
                    metadata={"source": "compatibility_matrix"},
                ))
    for index, record in enumerate(legacy.history()):
        design_id = f"design:{_norm_key(record.label or f'history_{index}')}"
        graph.add_node(GraphNode(
            id=design_id,
            node_type="design",
            data=record.to_dict(),
            tags=["design", _norm_key(record.intent_class), _norm_key(record.geometry_class), *record.feature_tags],
            confidence=0.92,
        ))
        if record.material:
            graph.add_edge(GraphEdge(f"material:{record.material}", design_id, "USED_IN", 0.84, {"source": "legacy_history"}))
        if record.process:
            graph.add_edge(GraphEdge(design_id, f"mfg_profile:{record.process}", "MANUFACTURED_BY", 0.84, {"source": "legacy_history"}))
        if record.simulation_results:
            sim_id = f"sim_result:{_norm_key(record.label or f'history_{index}')}"
            graph.add_node(GraphNode(
                id=sim_id,
                node_type="sim_result",
                data=record.simulation_results,
                tags=["simulation", _norm_key(record.status), _norm_key(record.intent_class)],
                confidence=0.9,
            ))
            graph.add_edge(GraphEdge(sim_id, design_id, "SIMULATES", 0.9, {"source": "legacy_history"}))
    return graph


def _context_graph_store(path: Optional[str] = None):
    try:
        from context_graph_store import ContextGraphStore
    except ImportError:
        from .context_graph_store import ContextGraphStore

    return ContextGraphStore(path)


def load_context_graph(path: Optional[str] = None) -> ContextGraph:
    return _context_graph_store(path).load(seed_graph=_context_graph_seed())


def context_graph_query_payload(query: str, path: Optional[str] = None) -> dict:
    try:
        from graph_query import execute_graph_query
    except ImportError:
        from .graph_query import execute_graph_query

    graph = load_context_graph(path)
    return execute_graph_query(graph, query)


def context_graph_visualize_payload(root_id: str = "", depth: int = 2, path: Optional[str] = None) -> dict:
    graph = load_context_graph(path)
    if not root_id:
        designs = graph.nodes_by_type("design")
        root_id = designs[-1].id if designs else ""
    return graph.export_subgraph(root_id=root_id, depth=depth)


def context_graph_suggest_payload(constraints: dict, path: Optional[str] = None) -> dict:
    graph = load_context_graph(path)
    nodes = graph.suggest_material(constraints if isinstance(constraints, dict) else {})
    return {
        "type": "context_graph_suggestions",
        "constraints": constraints if isinstance(constraints, dict) else {},
        "nodes": [node.to_dict() for node in nodes],
        "count": len(nodes),
    }


def context_graph_add_node_payload(node_payload: dict, path: Optional[str] = None) -> dict:
    store = _context_graph_store(path)
    graph = store.load(seed_graph=_context_graph_seed())
    node = graph.add_node(node_payload if isinstance(node_payload, dict) else {})
    store.append_event({"op": "add_node", "node": node.to_dict()})
    store.ensure_snapshot(graph)
    return {"type": "context_graph_node_added", "node": node.to_dict(), "graph": graph.export_subgraph(node.id, 1)}


def context_graph_add_edge_payload(edge_payload: dict, path: Optional[str] = None) -> dict:
    store = _context_graph_store(path)
    graph = store.load(seed_graph=_context_graph_seed())
    edge = graph.add_edge(edge_payload if isinstance(edge_payload, dict) else {})
    store.append_event({"op": "add_edge", "edge": edge.to_dict()})
    store.ensure_snapshot(graph)
    return {"type": "context_graph_edge_added", "edge": edge.to_dict(), "graph": graph.export_subgraph(edge.source_id, 1)}


def context_graph_auto_learn_payload(enabled: bool, path: Optional[str] = None) -> dict:
    store = _context_graph_store(path)
    graph = store.load(seed_graph=_context_graph_seed())
    graph.auto_learning_enabled = bool(enabled)
    store.append_event({"op": "set_auto_learning", "enabled": graph.auto_learning_enabled})
    store.write_snapshot(graph)
    return {"type": "context_graph_auto_learn", "enabled": graph.auto_learning_enabled}


def auto_index_context_graph(design_result: dict, path: Optional[str] = None) -> dict:
    store = _context_graph_store(path)
    graph = store.load(seed_graph=_context_graph_seed())
    result = graph.auto_index(design_result)
    if result.get("indexed"):
        store.append_event({"op": "auto_index", "payload": design_result})
        store.ensure_snapshot(graph)
    return result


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

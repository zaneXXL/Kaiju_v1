from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any


@dataclass(frozen=True)
class CemRoute:
    use_cem: bool
    domain: str
    route: str
    confidence: float
    reason: str
    signals: tuple[str, ...]
    primitive_safe: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


_PRIMITIVE_TERMS = (
    "sphere",
    "ball",
    "box",
    "cube",
    "cylinder",
    "circle",
    "shell",
    "union",
    "subtract",
    "intersect",
)

_ADVANCED_DOMAINS: tuple[tuple[str, str, tuple[str, ...]], ...] = (
    (
        "aircraft",
        "aircraft",
        (
            "airplane",
            "aircraft",
            "aeroplane",
            "airfoil",
            "wing",
            "uav",
            "drone",
            "fuselage",
            "streamline",
            "drag",
            "lift",
            "cfd",
        ),
    ),
    (
        "rocket_nozzle",
        "rocket_nozzle",
        (
            "rocket",
            "nozzle",
            "thruster",
            "propellant",
            "chamber pressure",
            "thrust",
            "regenerative",
        ),
    ),
    (
        "electric_motor",
        "electric_motor",
        (
            "electric motor",
            "motor",
            "rotor",
            "stator",
            "torque",
            "rpm",
            "winding",
            "magnetic",
            "actuator",
        ),
    ),
    (
        "heat_exchanger",
        "heat_exchanger",
        (
            "heat exchanger",
            "heat-exchanger",
            "heatx",
            "coolant",
            "cooling channel",
            "thermal",
            "counterflow",
            "flow rate",
        ),
    ),
    (
        "pressure_vessel",
        "pressure_vessel",
        (
            "pressure vessel",
            "pressure tank",
            "tank",
            "psi",
            "bar",
            "withstand pressure",
        ),
    ),
    (
        "structural",
        "structural",
        (
            "bracket",
            "mount",
            "fixture",
            "housing",
            "load",
            "stress",
            "fea",
            "force",
            "lbf",
            "pound",
            "survive",
            "survives",
            "withstand",
        ),
    ),
    (
        "lattice_material",
        "structural",
        (
            "lattice",
            "infill",
            "gyroid",
            "tpms",
            "voronoi",
            "octet",
            "metamaterial",
            "lightweight",
            "weight reduction",
            "optimize mass",
        ),
    ),
)

_ENGINEERING_SIGNALS = (
    "simulate",
    "simulation",
    "solver",
    "performance",
    "optimize",
    "constraint",
    "safety factor",
    "manufacturing",
    "material",
    "temperature",
    "thermal",
    "velocity",
    "flow",
    "deflection",
    "stress",
    "strain",
    "mass",
    "weight",
    "efficiency",
)

_WORKFLOW_ONLY_TERMS = ("workflow", "node graph", "pipeline")
_BUILD_TERMS = ("build", "create", "make", "generate", "design", "manufacture", "optimize")


def _normal(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "").lower()).strip()


def _find_signals(text: str, candidates: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(token for token in candidates if token in text)


def is_simple_primitive_prompt(prompt: str) -> bool:
    """True only for explicit primitive CAD operations with no engineering intent."""
    text = _normal(prompt)
    if not text:
        return False
    if any(term in text for term in _WORKFLOW_ONLY_TERMS):
        return False
    if any(signal in text for signal in _ENGINEERING_SIGNALS):
        return False
    if any(token in text for _domain, _route, tokens in _ADVANCED_DOMAINS for token in tokens):
        return False
    primitive_hits = _find_signals(text, _PRIMITIVE_TERMS)
    if not primitive_hits:
        return False
    return bool(_find_signals(text, _BUILD_TERMS) or len(text.split()) <= 8)


def classify_cem_prompt(prompt: str) -> CemRoute:
    text = _normal(prompt)
    if not text:
        return CemRoute(False, "none", "none", 0.0, "empty prompt", tuple(), primitive_safe=False)

    primitive_safe = is_simple_primitive_prompt(text)
    if primitive_safe:
        return CemRoute(
            False,
            "primitive",
            "geometry_server",
            0.96,
            "explicit primitive CAD operation",
            _find_signals(text, _PRIMITIVE_TERMS),
            primitive_safe=True,
        )

    best_domain = "engineering"
    best_route = "structural"
    best_signals: tuple[str, ...] = tuple()
    lattice_modifier_signals: tuple[str, ...] = tuple()
    for domain, route, tokens in _ADVANCED_DOMAINS:
        signals = _find_signals(text, tokens)
        if not signals:
            continue
        if domain == "lattice_material":
            lattice_modifier_signals = signals
            continue
        best_domain = domain
        best_route = route
        best_signals = signals
        break

    if not best_signals and lattice_modifier_signals:
        best_domain = "lattice_material"
        best_route = "structural"
        best_signals = lattice_modifier_signals

    general_signals = _find_signals(text, _ENGINEERING_SIGNALS)
    has_build_intent = bool(_find_signals(text, _BUILD_TERMS))
    has_workflow_only_intent = any(term in text for term in _WORKFLOW_ONLY_TERMS) and not has_build_intent

    if has_workflow_only_intent:
        return CemRoute(
            False,
            "workflow",
            "workflow_graph",
            0.72,
            "explicit workflow planning request",
            best_signals + general_signals,
            primitive_safe=False,
        )

    if best_signals or general_signals:
        confidence = min(0.99, 0.68 + 0.08 * len(best_signals) + 0.04 * len(general_signals))
        reason = f"CEM-first engineering route: {best_domain.replace('_', ' ')}"
        return CemRoute(
            True,
            best_domain,
            best_route,
            confidence,
            reason,
            best_signals + tuple(signal for signal in general_signals if signal not in best_signals),
            primitive_safe=False,
        )

    return CemRoute(False, "general", "ai_planner", 0.35, "no engineering domain detected", tuple(), primitive_safe=False)


def should_route_cem_first(prompt: str) -> bool:
    return classify_cem_prompt(prompt).use_cem


def build_cem_route_payload(prompt: str) -> dict[str, Any]:
    route = classify_cem_prompt(prompt)
    return {
        "type": "cem_route",
        "prompt": str(prompt or ""),
        "route": route.to_dict(),
        "summary": route.reason,
    }

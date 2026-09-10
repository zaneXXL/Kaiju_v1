from __future__ import annotations

import mimetypes
from dataclasses import asdict, dataclass, field
from pathlib import Path
import sys
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parent.parent
CASPIAN_DIR = PROJECT_ROOT / "caspian"
if str(CASPIAN_DIR) not in sys.path:
    sys.path.insert(0, str(CASPIAN_DIR))

try:
    from PIL import Image
except Exception:  # pragma: no cover - optional dependency
    Image = None

try:
    import numpy as np
except Exception:  # pragma: no cover - optional dependency
    np = None

try:
    from tools.transcription_tools import transcribe_audio
except Exception:  # pragma: no cover - optional dependency
    transcribe_audio = None


@dataclass
class MultimodalAssetSummary:
    path: str
    kind: str
    transcript: str = ""
    visual_summary: dict[str, Any] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class MultimodalPromptBundle:
    prompt: str
    combined_prompt: str
    assets: list[MultimodalAssetSummary] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "prompt": self.prompt,
            "combined_prompt": self.combined_prompt,
            "assets": [asset.to_dict() for asset in self.assets],
            "notes": list(self.notes),
        }


def _read_text_sidecar(asset_path: Path) -> str:
    for candidate in (asset_path.with_suffix(".txt"), Path(str(asset_path) + ".txt")):
        if candidate.exists():
            return candidate.read_text(encoding="utf-8", errors="ignore").strip()
    return ""


def _describe_image(asset_path: Path) -> tuple[dict[str, Any], list[str]]:
    notes: list[str] = []
    if Image is None or np is None:
        return {"shape_hint": "reference_part", "aspect_ratio": 1.0}, ["Vision libraries unavailable, using a generic reference-part hint."]

    image = Image.open(asset_path).convert("L")
    width, height = image.size
    array = np.asarray(image, dtype="float32") / 255.0
    mask = array < 0.88
    fill_ratio = float(mask.mean()) if mask.size else 0.0
    aspect_ratio = float(width / max(height, 1))

    shape_hint = "reference_part"
    if fill_ratio > 0.45 and 0.85 <= aspect_ratio <= 1.15:
        shape_hint = "pressure_component"
    elif aspect_ratio >= 1.45:
        shape_hint = "bracket_or_heat_sink"
    elif aspect_ratio <= 0.72:
        shape_hint = "tower_or_cylinder"

    ys, xs = np.where(mask)
    bbox = {
        "x0": int(xs.min()) if xs.size else 0,
        "y0": int(ys.min()) if ys.size else 0,
        "x1": int(xs.max()) if xs.size else width,
        "y1": int(ys.max()) if ys.size else height,
    }
    notes.append(f"Inferred visual silhouette '{shape_hint}' from {width}x{height} image.")
    return {
        "shape_hint": shape_hint,
        "aspect_ratio": round(aspect_ratio, 3),
        "fill_ratio": round(fill_ratio, 3),
        "bbox": bbox,
    }, notes


def _transcribe_asset(asset_path: Path) -> tuple[str, list[str]]:
    notes: list[str] = []
    sidecar = _read_text_sidecar(asset_path)
    if sidecar:
        notes.append("Used transcript sidecar text file.")
        return sidecar, notes
    if transcribe_audio is None:
        notes.append("Speech-to-text bridge unavailable.")
        return "", notes
    result = transcribe_audio(str(asset_path))
    if result.get("success"):
        notes.append(f"Transcribed audio with provider {result.get('provider', 'unknown')}.")
        return str(result.get("transcript", "")).strip(), notes
    notes.append(str(result.get("error", "Audio transcription failed.")))
    return "", notes


def summarize_asset(asset_path: str | Path) -> MultimodalAssetSummary:
    path = Path(asset_path).expanduser().resolve()
    if not path.exists():
        raise FileNotFoundError(f"Multimodal asset '{path}' does not exist.")

    guessed_type, _ = mimetypes.guess_type(path.name)
    suffix = path.suffix.lower()
    if guessed_type and guessed_type.startswith("audio/") or suffix in {".wav", ".mp3", ".m4a", ".ogg", ".aac", ".flac", ".webm"}:
        transcript, notes = _transcribe_asset(path)
        return MultimodalAssetSummary(path=str(path), kind="audio", transcript=transcript, notes=notes)
    if guessed_type and guessed_type.startswith("image/") or suffix in {".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff"}:
        visual_summary, notes = _describe_image(path)
        return MultimodalAssetSummary(path=str(path), kind="image", visual_summary=visual_summary, notes=notes)
    if suffix in {".txt", ".md"}:
        return MultimodalAssetSummary(
            path=str(path),
            kind="text",
            transcript=path.read_text(encoding="utf-8", errors="ignore").strip(),
            notes=["Loaded textual sidecar input."],
        )
    return MultimodalAssetSummary(path=str(path), kind="file", notes=["Unsupported asset type, path preserved as a reference only."])


def build_multimodal_prompt(prompt: str, asset_paths: list[str] | None = None) -> MultimodalPromptBundle:
    assets = [summarize_asset(path) for path in asset_paths or [] if str(path).strip()]
    notes: list[str] = []
    prompt_parts: list[str] = [prompt.strip()] if prompt.strip() else []

    for asset in assets:
        if asset.kind == "audio" and asset.transcript:
            prompt_parts.append(f"Voice transcript: {asset.transcript}")
        elif asset.kind == "image":
            shape_hint = asset.visual_summary.get("shape_hint", "reference_part")
            prompt_parts.append(f"Reference image suggests a {shape_hint.replace('_', ' ')}.")
        elif asset.kind == "text" and asset.transcript:
            prompt_parts.append(f"Reference text: {asset.transcript}")
        else:
            prompt_parts.append(f"Reference asset path: {asset.path}")
        notes.extend(asset.notes)

    if not prompt_parts:
        prompt_parts.append("Create an engineering concept from the supplied multimodal references.")

    combined_prompt = " ".join(part for part in prompt_parts if part)
    return MultimodalPromptBundle(
        prompt=prompt.strip(),
        combined_prompt=combined_prompt,
        assets=assets,
        notes=notes,
    )


def sketch_to_3d_payload(prompt: str, asset_paths: list[str] | None = None) -> dict[str, Any]:
    bundle = build_multimodal_prompt(prompt, asset_paths)
    return {
        "mode": "generative_sketch_to_3d",
        "prompt": bundle.combined_prompt,
        "assets": [asset.to_dict() for asset in bundle.assets],
        "commands": [
            {"type": "shape.box", "params": {"length_mm": 60, "width_mm": 24, "height_mm": 8}},
            {"type": "mesh.variable_fillet", "params": {"radius_mm": 2.0}},
        ],
        "notes": bundle.notes,
        "summary": "Sketch-to-3D multimodal payload prepared.",
    }

from __future__ import annotations

import json
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from docs.master_reference.generate_master_reference import count_pdf_pages


DOC_DIR = ROOT / "docs" / "master_reference"
MANIFEST = DOC_DIR / "kaiju_master_reference_manifest.json"
HTML = DOC_DIR / "kaiju_master_reference.html"
PDF = DOC_DIR / "kaiju_master_reference.pdf"
INVENTORY = DOC_DIR / "source_inventory.json"


def main() -> int:
    required = [MANIFEST, HTML, PDF, INVENTORY]
    missing = [path for path in required if not path.exists()]
    assert not missing, f"Missing Phase 9 artifacts: {missing}"

    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    inventory = json.loads(INVENTORY.read_text(encoding="utf-8"))
    html = HTML.read_text(encoding="utf-8")
    page_count = count_pdf_pages(PDF)

    assert manifest["phase"] == "reconstruction_phase_9"
    assert manifest["complete"] is True
    assert manifest["source_file_count"] >= 100
    assert len(inventory) == manifest["source_file_count"]
    assert page_count >= 100, f"Expected 100+ page PDF, got {page_count}"
    assert "System Architecture" in html
    assert "Appendix C. CEM And Command Reference" in html
    assert "Appendix G. Significant File Inventory" in html
    assert PDF.stat().st_size > 100_000

    report = {
        "phase": "reconstruction_phase_9",
        "passed": True,
        "pdf_pages": page_count,
        "source_file_count": manifest["source_file_count"],
        "outputs": manifest["outputs"],
    }
    report_path = ROOT / "tests" / "reports" / "reconstruction_phase9_gate.json"
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

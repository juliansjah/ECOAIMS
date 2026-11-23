import json
from typing import Optional, Dict, Any
from visualization.reporting import render_report as _render

def load_template(template_path: Optional[str]) -> Dict[str, Any]:
    if template_path:
        with open(template_path, "r", encoding="utf-8") as f:
            return json.load(f)
    return {
        "title": "ECO-AIMS Report",
        "sections": [
            {"type": "text", "title": "Ringkasan", "value": "{summary_text}"}
        ]
    }

def render_report(out_pdf_path: str, context: dict, template: Optional[Dict[str, Any]] = None) -> str:
    return _render(out_pdf_path, context=context, template=template or load_template(None))

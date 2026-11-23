from pathlib import Path
from typing import Any, Dict, List, Optional
import json
import pandas as pd
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, Image, PageBreak
from reportlab.lib.styles import getSampleStyleSheet

def load_template(path: Optional[str]) -> Dict[str, Any]:
    if not path:
        return {}
    p = Path(path)
    with open(p, "r", encoding="utf-8") as f:
        return json.load(f)

def _df_to_table(df: pd.DataFrame, max_rows: int, max_cols: int) -> Table:
    view = df.head(max_rows).copy()
    if len(view.columns) > max_cols:
        view = view.iloc[:, :max_cols]
    data = [list(view.columns)] + view.astype(str).values.tolist()
    t = Table(data, repeatRows=1)
    style = TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#E6E6E6")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.black),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#FAFAFA")]),
    ])
    t.setStyle(style)
    return t

def render_report(
    out_pdf_path: str,
    context: Dict[str, Any],
    template: Optional[Dict[str, Any]] = None,
) -> str:
    tpl = template or {}
    title = tpl.get("title", "ECO-AIMS Report")
    sections: List[Dict[str, Any]] = tpl.get("sections", [])
    max_table_rows = int(tpl.get("max_table_rows", 30))
    max_table_cols = int(tpl.get("max_table_cols", 12))
    page_size = A4

    styles = getSampleStyleSheet()
    story = []
    story.append(Paragraph(title, styles["Title"]))
    story.append(Spacer(1, 0.4 * cm))

    if "subtitle" in tpl:
        story.append(Paragraph(str(tpl["subtitle"]), styles["Heading2"]))
        story.append(Spacer(1, 0.2 * cm))

    if not sections:
        sections = [
            {"type": "text", "title": "Ringkasan", "value": "{summary_text}"},
            {"type": "table", "title": "Merge Report", "dataframe": "merge_report_df"},
        ]

    for sec in sections:
        stype = str(sec.get("type", "text")).lower()
        stitle = sec.get("title")
        if stitle:
            story.append(Paragraph(str(stitle), styles["Heading2"]))
            story.append(Spacer(1, 0.15 * cm))
        if stype == "page_break":
            story.append(PageBreak())
            continue
        if stype == "text":
            raw = sec.get("value", "")
            if isinstance(raw, str):
                val = raw.format(**context)
            else:
                val = str(raw)
            story.append(Paragraph(val.replace("\n", "<br/>"), styles["BodyText"]))
            story.append(Spacer(1, 0.25 * cm))
            continue
        if stype == "table":
            key = sec.get("dataframe")
            df = context.get(key)
            if isinstance(df, pd.DataFrame):
                story.append(_df_to_table(df, max_table_rows, max_table_cols))
                story.append(Spacer(1, 0.35 * cm))
            continue
        if stype == "image":
            path = sec.get("path")
            if isinstance(path, str):
                img_path = path.format(**context)
                p = Path(img_path)
                if p.exists():
                    w = sec.get("width_cm", 16)
                    story.append(Image(str(p), width=float(w) * cm, height=float(w) * cm * 0.6))
                    story.append(Spacer(1, 0.35 * cm))
            continue

    doc = SimpleDocTemplate(out_pdf_path, pagesize=page_size, title=title)
    doc.build(story)
    return out_pdf_path


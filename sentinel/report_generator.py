"""Generate a professional PDF from an existing Sentinel investigation.

This module is deliberately presentation-only: it does not call Ollama,
Hindsight, GitHub, or any other external service.
"""
from __future__ import annotations

import re
from datetime import datetime, timezone
from io import BytesIO
from typing import Any
from uuid import uuid4
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    HRFlowable,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)


NAVY = colors.HexColor("#14213D")
BLUE = colors.HexColor("#3157A4")
PALE_BLUE = colors.HexColor("#EAF0FB")
INK = colors.HexColor("#263247")
MUTED = colors.HexColor("#667085")
BORDER = colors.HexColor("#D8DFEA")
LIGHT = colors.HexColor("#F5F7FB")


def _value(obj: Any, key: str, default: Any = None) -> Any:
    """Read a field from dictionaries or SDK model objects."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def _text(value: Any, default: str = "Not provided") -> str:
    if value is None or value == "":
        return default
    return str(value)


def _paragraph_text(value: Any) -> str:
    """Escape untrusted incident text before passing it to ReportLab."""
    return escape(_text(value)).replace("\n", "<br/>")


def _markdown_inline(value: str) -> str:
    """Render the small, safe inline-Markdown subset used in the agent brief."""
    escaped = escape(value)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = re.sub(r"`([^`]+)`", r'<font name="Courier">\1</font>', escaped)
    return escaped


def _create_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(
        name="SentinelCoverTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=29,
        leading=34,
        textColor=NAVY,
        alignment=TA_LEFT,
        spaceAfter=8,
    ))
    styles.add(ParagraphStyle(
        name="SentinelCoverSubtitle",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=11,
        leading=16,
        textColor=MUTED,
        alignment=TA_LEFT,
    ))
    styles.add(ParagraphStyle(
        name="SentinelSection",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=14,
        leading=18,
        textColor=BLUE,
        spaceBefore=12,
        spaceAfter=7,
        keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="SentinelSubheading",
        parent=styles["Heading3"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        textColor=NAVY,
        spaceBefore=7,
        spaceAfter=4,
        keepWithNext=True,
    ))
    styles.add(ParagraphStyle(
        name="SentinelBody",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=9,
        leading=13,
        textColor=INK,
        spaceAfter=6,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="SentinelSmall",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=7.5,
        leading=10,
        textColor=MUTED,
        spaceAfter=3,
    ))
    styles.add(ParagraphStyle(
        name="SentinelTableLabel",
        parent=styles["BodyText"],
        fontName="Helvetica-Bold",
        fontSize=8,
        leading=11,
        textColor=NAVY,
    ))
    styles.add(ParagraphStyle(
        name="SentinelTableValue",
        parent=styles["BodyText"],
        fontName="Helvetica",
        fontSize=8,
        leading=11,
        textColor=INK,
        splitLongWords=1,
    ))
    styles.add(ParagraphStyle(
        name="SentinelBriefHeading",
        parent=styles["Heading3"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        textColor=NAVY,
        spaceBefore=8,
        spaceAfter=4,
        keepWithNext=True,
    ))
    return styles


def _draw_page_chrome(canvas, doc):
    canvas.saveState()
    page_width, _ = A4
    canvas.setStrokeColor(BORDER)
    canvas.setLineWidth(0.55)
    canvas.line(20 * mm, 15 * mm, page_width - 20 * mm, 15 * mm)
    canvas.setFont("Helvetica", 7.5)
    canvas.setFillColor(MUTED)
    canvas.drawString(20 * mm, 10 * mm, "SENTINEL  |  CONFIDENTIAL")
    canvas.drawRightString(page_width - 20 * mm, 10 * mm, f"Page {doc.page}")
    if doc.page > 1:
        canvas.setFont("Helvetica-Bold", 7)
        canvas.setFillColor(BLUE)
        canvas.drawRightString(page_width - 20 * mm, A4[1] - 13 * mm, "INCIDENT INVESTIGATION REPORT")
    canvas.restoreState()


def _metadata_table(incident: dict[str, Any], styles) -> Table:
    rows = [
        ("Incident reference", incident.get("incident_reference")),
        ("Product / application", incident.get("product")),
        ("Affected service", incident.get("service")),
        ("Severity", incident.get("severity")),
        ("Recent changes", incident.get("recent_changes")),
    ]
    data = [
        [
            Paragraph(_paragraph_text(label), styles["SentinelTableLabel"]),
            Paragraph(_paragraph_text(_text(value)), styles["SentinelTableValue"]),
        ]
        for label, value in rows
    ]
    table = Table(data, colWidths=[48 * mm, 112 * mm], hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (0, -1), PALE_BLUE),
        ("BACKGROUND", (1, 0), (1, -1), colors.white),
        ("BOX", (0, 0), (-1, -1), 0.6, BORDER),
        ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 8),
        ("RIGHTPADDING", (0, 0), (-1, -1), 8),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
    ]))
    return table


def _add_brief(story: list, answer: str, styles) -> None:
    """Preserve the agent's original wording while rendering headings and lists."""
    if not answer.strip():
        story.append(Paragraph("No incident brief was returned by the reasoning model.", styles["SentinelBody"]))
        return

    for raw_line in answer.splitlines():
        line = raw_line.strip()
        if not line:
            story.append(Spacer(1, 3))
            continue

        heading = re.match(r"^#{1,4}\s+(.+)$", line)
        if heading:
            story.append(Paragraph(_markdown_inline(heading.group(1)), styles["SentinelBriefHeading"]))
            continue

        bullet = re.match(r"^(?:[-*•])\s+(.+)$", line)
        numbered = re.match(r"^\d+[.)]\s+(.+)$", line)
        if bullet:
            story.append(Paragraph("&#8226;&nbsp;&nbsp;" + _markdown_inline(bullet.group(1)), styles["SentinelBody"]))
        elif numbered:
            story.append(Paragraph(_markdown_inline(line), styles["SentinelBody"]))
        else:
            story.append(Paragraph(_markdown_inline(line), styles["SentinelBody"]))


def generate_incident_report(incident: dict[str, Any], investigation: dict[str, Any]) -> bytes:
    """Return a complete PDF report built only from supplied investigation data."""
    incident = incident or {}
    investigation = investigation or {}
    report_id = f"SNT-{uuid4().hex[:10].upper()}"
    generated_at = datetime.now(timezone.utc).strftime("%d %B %Y, %H:%M UTC")
    styles = _create_styles()
    buffer = BytesIO()

    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        rightMargin=20 * mm,
        leftMargin=20 * mm,
        topMargin=22 * mm,
        bottomMargin=22 * mm,
        title=f"Sentinel Incident Report - {_text(incident.get('incident_reference'), 'Unreferenced incident')}",
        author="Sentinel",
        subject="Incident investigation report",
    )

    story = []

    # Cover page
    story.extend([
        Spacer(1, 24 * mm),
        Paragraph("SENTINEL", styles["SentinelCoverTitle"]),
        Paragraph("INCIDENT INVESTIGATION REPORT", styles["SentinelCoverSubtitle"]),
        Spacer(1, 10 * mm),
        HRFlowable(width="100%", thickness=2, color=BLUE, spaceBefore=2, spaceAfter=12),
        Paragraph("INCIDENT DETAILS", styles["SentinelSection"]),
        _metadata_table(incident, styles),
        Spacer(1, 12 * mm),
        Paragraph(f"<b>Report ID:</b> {_paragraph_text(report_id)}", styles["SentinelBody"]),
        Paragraph(f"<b>Generated:</b> {_paragraph_text(generated_at)}", styles["SentinelBody"]),
        Spacer(1, 8 * mm),
        Paragraph(
            "CONFIDENTIAL — FOR AUTHORISED PERSONNEL",
            styles["SentinelSmall"],
        ),
        Paragraph(
            "Prepared from the incident information and investigation results available in Sentinel "
            "at the time of generation. This document does not represent live monitoring or "
            "independent verification of the findings.",
            styles["SentinelSmall"],
        ),
        PageBreak(),
    ])

    # Report contents
    story.append(Paragraph("REPORT CONTENTS", styles["SentinelSection"]))
    for section in (
        "1. Executive summary",
        "2. Incident overview and reported evidence",
        "3. Investigation and AI-generated incident brief",
        "4. Historical Hindsight memory evidence",
        "5. Investigation activity and performance",
        "6. Repository inspection",
        "7. Root-cause verification status",
        "8. Response guidance and limitations",
    ):
        story.append(Paragraph(_paragraph_text(section), styles["SentinelBody"]))
    story.append(PageBreak())

    story.append(Paragraph("1. EXECUTIVE SUMMARY", styles["SentinelSection"]))
    story.append(Paragraph(
        "This section reproduces Sentinel's generated incident brief in the investigation section "
        "below. The brief contains the model's assessment and must be reviewed by an authorised responder.",
        styles["SentinelBody"],
    ))

    story.append(Paragraph("2. INCIDENT OVERVIEW AND REPORTED EVIDENCE", styles["SentinelSection"]))
    story.append(_metadata_table(incident, styles))
    story.append(Spacer(1, 7))
    story.append(Paragraph("<b>Symptoms and observed evidence supplied:</b>", styles["SentinelBody"]))
    story.append(Paragraph(_paragraph_text(incident.get("symptoms")), styles["SentinelBody"]))

    story.append(Paragraph("3. INVESTIGATION AND AI-GENERATED INCIDENT BRIEF", styles["SentinelSection"]))
    story.append(Paragraph(
        f"Reasoning model: {_paragraph_text(investigation.get('model', 'Not recorded'))}",
        styles["SentinelSmall"],
    ))
    _add_brief(story, _text(investigation.get("answer"), ""), styles)

    story.append(Paragraph("4. HISTORICAL HINDSIGHT MEMORY EVIDENCE", styles["SentinelSection"]))
    memories = investigation.get("memories") or []
    memory_status = investigation.get("memory_status", "unknown")
    story.append(Paragraph(
        f"Memory status: <b>{_paragraph_text(memory_status)}</b> · "
        f"Search attempts: {_paragraph_text(investigation.get('memory_search_count', 'Not recorded'))} · "
        f"Successful searches: {_paragraph_text(investigation.get('memory_successful_searches', 'Not recorded'))}",
        styles["SentinelBody"],
    ))
    if memories:
        for index, memory in enumerate(memories, start=1):
            memory_id = _value(memory, "id", None)
            memory_type = _value(memory, "type", "memory")
            memory_text = _value(memory, "text", str(memory))
            story.append(Paragraph(
                f"Memory {index} — {_paragraph_text(memory_type)}"
                + (f" · ID: {_paragraph_text(memory_id)}" if memory_id else ""),
                styles["SentinelSubheading"],
            ))
            story.append(Paragraph(_paragraph_text(memory_text), styles["SentinelBody"]))
            matched_queries = _value(memory, "matched_queries", []) or []
            if matched_queries:
                story.append(Paragraph(
                    "<b>Retrieved by:</b> " + _paragraph_text(" | ".join(map(str, matched_queries))),
                    styles["SentinelSmall"],
                ))
    else:
        explanation = {
            "unavailable": "Hindsight memory was unavailable. The investigation has no successfully retrieved historical memory evidence.",
            "empty": "Hindsight searches completed but returned no matching memories. This is a knowledge gap, not proof that no prior incident exists.",
            "unknown": "No historical memory records were included in the investigation result.",
        }.get(memory_status, "No historical memory records were returned.")
        story.append(Paragraph(_paragraph_text(explanation), styles["SentinelBody"]))

    story.append(Paragraph("5. INVESTIGATION ACTIVITY AND PERFORMANCE", styles["SentinelSection"]))
    performance = investigation.get("performance") or {}
    if performance:
        metrics = [
            ("Total investigation time", performance.get("total_ms"), "ms"),
            ("Local model wall time", performance.get("ollama_total_wall_ms"), "ms"),
            ("Hindsight recall time", performance.get("hindsight_total_ms"), "ms"),
        ]
        metric_data = [[
            Paragraph("Metric", styles["SentinelTableLabel"]),
            Paragraph("Recorded value", styles["SentinelTableLabel"]),
        ]]
        for label, value, unit in metrics:
            metric_data.append([
                Paragraph(_paragraph_text(label), styles["SentinelTableValue"]),
                Paragraph(_paragraph_text(f"{value} {unit}" if value is not None else "Not recorded"), styles["SentinelTableValue"]),
            ])
        metric_table = Table(metric_data, colWidths=[80 * mm, 80 * mm], hAlign="LEFT")
        metric_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), PALE_BLUE),
            ("GRID", (0, 0), (-1, -1), 0.4, BORDER),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ]))
        story.append(metric_table)
    else:
        story.append(Paragraph("Performance metrics were not recorded for this investigation.", styles["SentinelBody"]))

    trace = investigation.get("trace") or []
    if trace:
        story.append(Spacer(1, 6))
        story.append(Paragraph("Agent activity trace", styles["SentinelSubheading"]))
        for index, item in enumerate(trace, start=1):
            tool_name = _value(item, "tool", "Memory operation")
            status = _value(item, "status", "unknown")
            reason = _value(item, "reason", "")
            query = _value(item, "query", "")
            summary = f"{index}. {tool_name} — {status}"
            story.append(Paragraph(_paragraph_text(summary), styles["SentinelBody"]))
            if reason:
                story.append(Paragraph("<b>Reason:</b> " + _paragraph_text(reason), styles["SentinelSmall"]))
            if query:
                story.append(Paragraph("<b>Query:</b> " + _paragraph_text(query), styles["SentinelSmall"]))
            error = _value(item, "error", "")
            if error:
                story.append(Paragraph("<b>Recorded error:</b> " + _paragraph_text(error), styles["SentinelSmall"]))

    story.append(Paragraph("6. REPOSITORY INSPECTION", styles["SentinelSection"]))
    repository = investigation.get("repository_inspection")
    if repository:
        story.append(Paragraph(
            f"Repository: {_paragraph_text(repository.get('repository'))}<br/>"
            f"Branch: {_paragraph_text(repository.get('branch'))}<br/>"
            f"Commit: {_paragraph_text(repository.get('commit_sha'))}",
            styles["SentinelBody"],
        ))
        files = repository.get("files") or []
        if files:
            story.append(Paragraph("<b>Files supplied as read-only source context:</b>", styles["SentinelBody"]))
            for path in files:
                story.append(Paragraph("&#8226;&nbsp;&nbsp;" + _paragraph_text(path), styles["SentinelSmall"]))
    else:
        inspection_error = investigation.get("repository_inspection_error")
        message = (
            f"Repository source was not inspected: {inspection_error}"
            if inspection_error
            else "No repository source inspection was recorded for this investigation."
        )
        story.append(Paragraph(_paragraph_text(message), styles["SentinelBody"]))

    story.append(Paragraph("7. ROOT-CAUSE VERIFICATION STATUS", styles["SentinelSection"]))
    story.append(Paragraph(
        "Sentinel's investigation brief may contain leading hypotheses and confidence assessments, "
        "but this report does not independently verify a root cause. No root cause should be treated "
        "as confirmed unless a human responder validates it against current telemetry and records a "
        "verified resolution. If verification has not occurred, the root cause remains unconfirmed.",
        styles["SentinelBody"],
    ))

    story.append(Paragraph("8. RESPONSE GUIDANCE AND LIMITATIONS", styles["SentinelSection"]))
    story.append(Paragraph(
        "Human review is required. Validate findings against current telemetry and approved runbooks. "
        "Sentinel does not execute commands or perform remediation. Historical memories are precedents, "
        "not proof of the active incident's cause. Repository inspection, when present, is a read-only "
        "source snapshot and may not represent the deployed revision.",
        styles["SentinelBody"],
    ))

    reflection = investigation.get("reflection")
    if reflection:
        reflection_text = _value(reflection, "text", "")
        if reflection_text:
            story.append(Paragraph("HINDSIGHT REFLECTION", styles["SentinelSection"]))
            _add_brief(story, str(reflection_text), styles)
        based_on = _value(reflection, "based_on", []) or []
        if based_on:
            story.append(Paragraph("<b>Reflection source references</b>", styles["SentinelSubheading"]))
            for source in based_on:
                story.append(Paragraph("&#8226;&nbsp;&nbsp;" + _paragraph_text(source), styles["SentinelSmall"]))

    doc.build(story, onFirstPage=_draw_page_chrome, onLaterPages=_draw_page_chrome)
    return buffer.getvalue()

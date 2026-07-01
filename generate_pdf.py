"""
generate_pdf.py

Generates a beautiful, high-quality, single-page PDF document representing
Step 1: Technical Design as required by the assignment instructions.
Uses ReportLab to build the PDF.
"""

import argparse
import os
import sys

try:
    from reportlab.lib.pagesizes import letter
    from reportlab.lib import colors
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
except ImportError:
    print("ReportLab is not installed. Please install it using: pip install reportlab")
    sys.exit(1)


def generate_design_pdf(name: str, email: str, output_path: str):
    # Initialize Document with 0.5 inch margins to fit on a single page
    doc = SimpleDocTemplate(
        output_path,
        pagesize=letter,
        rightMargin=36,
        leftMargin=36,
        topMargin=36,
        bottomMargin=36
    )
    
    styles = getSampleStyleSheet()
    
    # Custom Palette
    PRIMARY_COLOR = colors.HexColor("#1A365D")    # Dark Navy
    SECONDARY_COLOR = colors.HexColor("#2B6CB0")  # Slate Blue
    TEXT_COLOR = colors.HexColor("#2D3748")       # Charcoal
    BG_COLOR = colors.HexColor("#F7FAFC")         # Off-white
    BORDER_COLOR = colors.HexColor("#E2E8F0")     # Light Grey
    
    # Custom Typography Styles
    title_style = ParagraphStyle(
        'DocTitle',
        parent=styles['Heading1'],
        fontName='Helvetica-Bold',
        fontSize=20,
        leading=24,
        textColor=PRIMARY_COLOR,
        spaceAfter=4
    )
    
    meta_style = ParagraphStyle(
        'DocMeta',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=9,
        leading=12,
        textColor=SECONDARY_COLOR,
        spaceAfter=12
    )
    
    h2_style = ParagraphStyle(
        'SectionHeader',
        parent=styles['Heading2'],
        fontName='Helvetica-Bold',
        fontSize=11,
        leading=14,
        textColor=PRIMARY_COLOR,
        spaceAfter=4,
        keepWithNext=True
    )
    
    body_style = ParagraphStyle(
        'BodyTextCustom',
        parent=styles['BodyText'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=11.5,
        textColor=TEXT_COLOR,
        spaceAfter=6
    )
    
    bullet_style = ParagraphStyle(
        'BulletCustom',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=11.5,
        textColor=TEXT_COLOR,
        leftIndent=12,
        firstLineIndent=-8,
        spaceAfter=4
    )

    story = []
    
    # Title & Metadata Header
    story.append(Paragraph("TECHNICAL DESIGN: MULTI-SOURCE CANDIDATE TRANSFORMER", title_style))
    story.append(Paragraph(f"<b>Candidate:</b> {name} &nbsp;|&nbsp; <b>Email:</b> {email} &nbsp;|&nbsp; <b>Project:</b> Eightfold Assignment", meta_style))
    story.append(Spacer(1, 4))
    
    # 1. Pipeline Breakdown
    story.append(Paragraph("1. System Pipeline Architecture", h2_style))
    pipeline_text = (
        "The system processes multiple disparate resumes and structured candidate records using a deterministic pipeline: "
        "<b>Ingest</b> (load files/URLs) &rarr; "
        "<b>Detect</b> (infer formats like CSV, ATS JSON, GitHub, Resume PDF/TXT) &rarr; "
        "<b>Extract</b> (parse raw documents into schema dictionaries) &rarr; "
        "<b>Normalize</b> (standardize types: E.164 phone, ISO-8601 YYYY-MM dates, ISO-3166-1 country codes, canonical skills mapping) &rarr; "
        "<b>Merge</b> (deduplicate and resolve conflicts using source priorities) &rarr; "
        "<b>Confidence Scorer</b> (calculate verification metrics based on cross-source agreement) &rarr; "
        "<b>Project</b> (reshape fields using custom runtime config) &rarr; "
        "<b>Validate</b> (verify correctness against final output JSON Schema)."
    )
    story.append(Paragraph(pipeline_text, body_style))
    story.append(Spacer(1, 4))

    # 2. Output Schema & Normalizations
    story.append(Paragraph("2. Canonical Output Schema & Normalizations", h2_style))
    story.append(Paragraph("&bull; <b>Phones:</b> Standardized using Google's libphonenumbers library to E.164 (e.g., +15551234567).", bullet_style))
    story.append(Paragraph("&bull; <b>Dates:</b> Normalized using dateutil to YYYY-MM format, handling ranges with 'present' as current date.", bullet_style))
    story.append(Paragraph("&bull; <b>Locations:</b> Parsed into city, region, and ISO-3166-1 alpha-2 country codes using pycountry.", bullet_style))
    story.append(Paragraph("&bull; <b>Skills:</b> Consolidated and cleaned using a predefined canonical alias mapping (e.g., 'python3' &rarr; 'Python').", bullet_style))
    story.append(Spacer(1, 4))

    # 3. Merge & Conflict-Resolution Policy
    story.append(Paragraph("3. Merge, Conflict-Resolution & Confidence Assignment", h2_style))
    merge_text = (
        "We prioritize structured sources over unstructured free text: "
        "<b>ATS JSON (100) &gt; Recruiter CSV (90) &gt; GitHub Profile (70) &gt; Resume (50) &gt; Recruiter Notes (30)</b>. "
        "For single-value fields (e.g. name, location, headline), the value from the highest priority source is selected. "
        "List fields (emails, phones) are accumulated as unique unions. Nested arrays (experience, education) are deduplicated by key matching. "
        "Confidence is assigned to individual skills based on cross-source verification: <b>High (1.0)</b> if verified in &ge; 3 source types, "
        "<b>Medium (0.6 - 0.7)</b> if from a single structured/GitHub source, and <b>Low (0.4)</b> if only from unstructured notes."
    )
    story.append(Paragraph(merge_text, body_style))
    story.append(Spacer(1, 4))

    # 4. Runtime Output Projection Config
    story.append(Paragraph("4. Runtime Custom-Output Projection", h2_style))
    proj_text = (
        "The system separates the internal database-ready canonical record from the final client-facing projection layer. "
        "A JSON configuration map controls fields mapping (utilizing JSONPath-like resolution, e.g. emails[0] or skills[].name), "
        "toggles confidence/provenance, and enforces missing-value behaviors: <b>null</b> (default values), <b>omit</b> (skip key), or "
        "<b>error</b> (raise an exception if required fields are absent)."
    )
    story.append(Paragraph(proj_text, body_style))
    story.append(Spacer(1, 4))

    # 5. Edge Cases & Scope Limits
    story.append(Paragraph("5. Critical Edge Cases & Implementation Guardrails", h2_style))
    story.append(Paragraph("&bull; <b>API Rate Limits:</b> Handled via offline mock profiles for test candidate names, with seamless web fallback.", bullet_style))
    story.append(Paragraph("&bull; <b>Garbage/Missing Sources:</b> Robust try/except boundaries discard empty rows or unparseable files without halting pipeline.", bullet_style))
    story.append(Paragraph("&bull; <b>Conflicting Names/IDs:</b> Generated deterministically from normalized email handles to guarantee uniqueness.", bullet_style))
    story.append(Paragraph("&bull; <b>Time-Constrained Scope Cut:</b> Avoided complex NLP/NER models for resumes in favor of robust, high-performance regex pattern matching combined with a large canonical dictionary list to achieve extreme reliability under pressure.", bullet_style))

    # Build PDF
    doc.build(story)
    print(f"Successfully generated design document PDF at: {output_path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate Eightfold Assignment PDF")
    parser.add_argument("--name", default="Eightfold Candidate", help="Your Full Name")
    parser.add_argument("--email", default="candidate@example.com", help="Your Email Address")
    parser.add_argument("--output", default="TechnicalDesign_Eightfold.pdf", help="Output filename")
    
    args = parser.parse_args()
    generate_design_pdf(args.name, args.email, args.output)

"""Génération PDF professionnelle – rapport de consultation MediGraph AI."""

from __future__ import annotations

import io
import re
from datetime import datetime
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

DISCLAIMER = (
  "Ce système ne remplace pas une consultation médicale. "
  "Les informations constituent une orientation clinique préliminaire uniquement."
)
PROJECT_TITLE = "MediGraph AI – Rapport d'orientation clinique préliminaire"


def _strip_md(text: str) -> str:
  if not text:
    return ""
  t = re.sub(r"#{1,6}\s*", "", text)
  t = re.sub(r"\*\*([^*]+)\*\*", r"\1", t)
  t = re.sub(r"\*([^*]+)\*", r"\1", t)
  t = re.sub(r"_([^_]+)_", r"\1", t)
  return t.strip()


def _para(text: str, style: ParagraphStyle) -> Paragraph:
  safe = (text or "—").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
  safe = safe.replace("\n", "<br/>")
  return Paragraph(safe, style)


def build_consultation_pdf(state: dict) -> bytes:
  """Construit un PDF médical à partir de l'état complet de consultation."""
  buffer = io.BytesIO()
  doc = SimpleDocTemplate(
    buffer,
    pagesize=A4,
    rightMargin=2 * cm,
    leftMargin=2 * cm,
    topMargin=2 * cm,
    bottomMargin=2 * cm,
    title=PROJECT_TITLE,
  )
  styles = getSampleStyleSheet()
  title_style = ParagraphStyle(
    "MediTitle",
    parent=styles["Heading1"],
    fontSize=18,
    textColor=colors.HexColor("#0f766e"),
    spaceAfter=6,
    alignment=TA_CENTER,
  )
  subtitle_style = ParagraphStyle(
    "MediSub",
    parent=styles["Normal"],
    fontSize=10,
    textColor=colors.HexColor("#64748b"),
    alignment=TA_CENTER,
    spaceAfter=16,
  )
  heading_style = ParagraphStyle(
    "MediHead",
    parent=styles["Heading2"],
    fontSize=13,
    textColor=colors.HexColor("#0d9488"),
    spaceBefore=14,
    spaceAfter=8,
  )
  body_style = ParagraphStyle(
    "MediBody",
    parent=styles["Normal"],
    fontSize=10,
    leading=14,
    alignment=TA_JUSTIFY,
    spaceAfter=8,
  )
  disclaimer_style = ParagraphStyle(
    "MediDisclaimer",
    parent=styles["Normal"],
    fontSize=9,
    textColor=colors.HexColor("#b45309"),
    backColor=colors.HexColor("#fffbeb"),
    borderPadding=8,
    spaceBefore=16,
  )

  thread_id = state.get("thread_id", "N/A")
  now = datetime.now().strftime("%d/%m/%Y %H:%M")
  story: list[Any] = [
    _para(PROJECT_TITLE, title_style),
    _para(f"Session : {thread_id[:8]}… · Généré le {now}", subtitle_style),
    Spacer(1, 0.3 * cm),
  ]

  sections = [
    ("Résumé du cas patient", state.get("patient_case", "")),
    ("Synthèse clinique préliminaire", _strip_md(state.get("diagnostic_summary", ""))),
    ("Recommandations intermédiaires", _strip_md(state.get("interim_care", ""))),
    ("Intervention du médecin", _strip_md(state.get("physician_treatment", ""))),
    ("Rapport final", _strip_md(state.get("final_report", ""))),
  ]

  for title, content in sections:
    if content:
      story.append(_para(title, heading_style))
      story.append(_para(content, body_style))

  answers = state.get("patient_answers") or []
  if answers:
    story.append(_para("Questionnaire patient (5 questions)", heading_style))
    rows = [["#", "Question", "Réponse"]]
    for i, a in enumerate(answers, 1):
      if isinstance(a, dict):
        rows.append([str(i), a.get("question", ""), a.get("answer", "")])
    table = Table(rows, colWidths=[1 * cm, 7 * cm, 7 * cm])
    table.setStyle(
      TableStyle(
        [
          ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f766e")),
          ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
          ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
          ("FONTSIZE", (0, 0), (-1, -1), 9),
          ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#e2e8f0")),
          ("VALIGN", (0, 0), (-1, -1), "TOP"),
          ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f0fdfa")]),
        ]
      )
    )
    story.append(table)
    story.append(Spacer(1, 0.4 * cm))

  flags = state.get("red_flags") or []
  if flags:
    story.append(_para("Signaux d'alerte", heading_style))
    story.append(_para(" · ".join(flags), body_style))

  story.append(_para(f"⚠ {DISCLAIMER}", disclaimer_style))
  doc.build(story)
  buffer.seek(0)
  return buffer.getvalue()

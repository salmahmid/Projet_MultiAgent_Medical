"""Test génération PDF."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.pdf_report import build_consultation_pdf


def test_build_pdf_bytes():
  state = {
    "thread_id": "test-pdf-123",
    "patient_case": "Toux et fièvre",
    "diagnostic_summary": "## Synthèse test",
    "interim_care": "Repos et hydratation",
    "physician_treatment": "Surveillance 48h",
    "final_report": "# Rapport final test",
    "patient_answers": [{"question": "Q1", "answer": "R1"}],
    "red_flags": [],
  }
  pdf = build_consultation_pdf(state)
  assert pdf[:4] == b"%PDF"
  assert len(pdf) > 500

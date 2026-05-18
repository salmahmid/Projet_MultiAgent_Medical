"""Bonus : export du rapport final en PDF."""

from pathlib import Path

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas


def export_report_to_pdf(report_text: str, output_path: str | Path) -> Path:
  path = Path(output_path)
  path.parent.mkdir(parents=True, exist_ok=True)
  c = canvas.Canvas(str(path), pagesize=A4)
  width, height = A4
  y = height - 50
  for line in report_text.split("\n"):
    if y < 50:
      c.showPage()
      y = height - 50
    c.drawString(50, y, line[:100])
    y -= 14
  c.save()
  return path

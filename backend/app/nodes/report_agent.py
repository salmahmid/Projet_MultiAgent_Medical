"""Nœud ReportAgent : génération du rapport final structuré."""

import logging
from datetime import datetime

from langchain_core.messages import AIMessage

from backend.app.state import MedicalState

logger = logging.getLogger(__name__)

DISCLAIMER = (
  "⚠️ **AVERTISSEMENT :** Ce système ne remplace pas une consultation médicale. "
  "Les informations fournies constituent une orientation clinique préliminaire uniquement. "
  "Consultez toujours un professionnel de santé qualifié."
)


def report_agent_node(state: MedicalState) -> dict:
  """Génère le rapport final structuré à partir de l'état complet."""
  logger.info("ENTER REPORT AGENT")

  patient_case = state.get("patient_case", "Non renseigné")
  answers = state.get("patient_answers", [])
  summary = state.get("diagnostic_summary", "")
  interim = state.get("interim_care", "")
  physician = state.get("physician_treatment", "Non renseigné")
  red_flags = state.get("red_flags", [])

  qa_section = "\n".join(
    f"| {i} | {a.get('question', '')} | {a.get('answer', '')} |"
    for i, a in enumerate(answers, 1)
  )

  flags_section = (
    "\n".join(f"- {f}" for f in red_flags) if red_flags else "_Aucun signal d'alerte détecté._"
  )

  report = f"""# Rapport d'orientation clinique préliminaire

**Date :** {datetime.now().strftime("%d/%m/%Y %H:%M")}
**Identifiant session :** {state.get("thread_id", "N/A")}

---

## 1. Motif de consultation

{patient_case}

---

## 2. Questionnaire patient (5 questions)

| # | Question | Réponse |
|---|----------|---------|
{qa_section}

---

## 3. Synthèse clinique préliminaire

{summary}

---

## 4. Recommandation intermédiaire

{interim}

---

## 5. Signaux d'alerte

{flags_section}

---

## 6. Intervention du médecin (Human-in-the-Loop)

{physician}

---

## 7. Avertissement légal

{DISCLAIMER}

---

_Rapport généré automatiquement par le système multi-agents médical LangGraph._
"""

  if not report or not report.strip():
    report = (
      f"# Rapport d'orientation clinique préliminaire\n\n"
      f"{DISCLAIMER}\n\n"
      f"_Erreur : contenu du rapport vide – données partielles récupérées._"
    )

  logger.info("FINAL REPORT GENERATED (len=%d)", len(report))

  result = {
    "final_report": report,
    "session_status": "completed",
    "next": "FINISH",
    "messages": [AIMessage(content="[ReportAgent] Rapport final généré.")],
  }
  logger.info("STATE UPDATE SUCCESS – final_report set, next=FINISH")
  return result

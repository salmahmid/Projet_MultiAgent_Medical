"""Nœud PhysicianReview : Human-in-the-Loop pour validation médecin."""

import logging

from langchain_core.messages import AIMessage
from langgraph.types import interrupt

from backend.app.state import MedicalState

logger = logging.getLogger(__name__)


def physician_review_node(state: MedicalState) -> dict:
  """
  Point d'interruption Human-in-the-Loop.
  Attend physician_treatment via Command(resume=...).
  """
  if state.get("final_report"):
    logger.info("PhysicianReview: final_report already present – skip")
    return {
      "session_status": "completed",
      "next": "FINISH",
      "messages": [AIMessage(content="[PhysicianReview] Rapport déjà généré.")],
    }

  treatment = interrupt(
    {
      "type": "physician_review",
      "diagnostic_summary": state.get("diagnostic_summary", ""),
      "interim_care": state.get("interim_care", ""),
      "red_flags": state.get("red_flags", []),
    }
  )

  if not treatment:
    return {
      "session_status": "awaiting_physician",
      "messages": [AIMessage(content="[PhysicianReview] En attente des instructions du médecin.")],
    }

  logger.info("PhysicianReview: treatment received – routing to report_agent")
  return {
    "physician_treatment": str(treatment),
    "session_status": "physician_done",
    "next": "report_agent",
    "messages": [AIMessage(content="[PhysicianReview] Traitement médecin enregistré.")],
  }

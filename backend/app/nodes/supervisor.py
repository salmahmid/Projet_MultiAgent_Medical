"""Nœud Supervisor : contrôle les transitions du workflow."""

import logging
from typing import Literal

from langchain_core.messages import AIMessage, HumanMessage

from backend.app.state import MedicalState

logger = logging.getLogger(__name__)


def _has_unprocessed_answer(state: MedicalState) -> bool:
  """Vérifie si une réponse patient non encore enregistrée est disponible."""
  messages = state.get("messages", [])
  answers = state.get("patient_answers", [])
  if not messages:
    return False
  last = messages[-1]
  if not isinstance(last, HumanMessage):
    return False
  if answers and answers[-1].get("answer") == last.content:
    return False
  return True


def supervisor_node(state: MedicalState) -> dict:
  """
  Décide de la prochaine étape en fonction de l'état courant.
  Respecte le workflow strict du cahier des charges.
  """
  question_count = state.get("question_count", 0)
  diagnostic_summary = state.get("diagnostic_summary", "")
  physician_treatment = state.get("physician_treatment", "")
  final_report = state.get("final_report", "")
  pending_question = state.get("pending_question", "")
  session_status = state.get("session_status", "started")

  # Réponse patient reçue (via interrupt) → traitement dans DiagnosticAgent
  if pending_question and (state.get("_interrupt_answer") or _has_unprocessed_answer(state)):
    return {"next": "diagnostic_agent", "messages": [AIMessage(content="[Supervisor] → DiagnosticAgent (réponse reçue)")]}

  # En attente de réponse patient → nœud d'interruption
  if pending_question and session_status == "awaiting_patient_answer":
    return {"next": "wait_patient", "messages": [AIMessage(content="[Supervisor] → attente réponse patient")]}

  # Phase questions : générer la prochaine question seulement s'il n'y a pas déjà une en attente
  if question_count < 5 and not diagnostic_summary and not pending_question:
    return {"next": "diagnostic_agent", "messages": [AIMessage(content="[Supervisor] → DiagnosticAgent")]}

  # Synthèse faite (5 questions complétées) → revue médecin (HITL)
  if question_count >= 5 and diagnostic_summary and not physician_treatment:
    logger.info(
      "TRANSITION TO PHYSICIAN REVIEW – thread_id=%s question_count=%s",
      state.get("thread_id"),
      question_count,
    )
    return {"next": "physician_review", "messages": [AIMessage(content="[Supervisor] → PhysicianReview")]}

  if diagnostic_summary and not physician_treatment and session_status in (
    "awaiting_physician",
    "collecting",
    "started",
  ):
    logger.info(
      "TRANSITION TO PHYSICIAN REVIEW – thread_id=%s question_count=%s session_status=%s",
      state.get("thread_id"),
      question_count,
      session_status,
    )
    return {"next": "physician_review", "messages": [AIMessage(content="[Supervisor] → PhysicianReview")]}

  # Médecin a validé, rapport pas encore généré (priorité haute)
  if session_status == "physician_done" and not final_report:
    logger.info("Supervisor → report_agent (physician_done)")
    return {"next": "report_agent", "messages": [AIMessage(content="[Supervisor] → ReportAgent")]}

  if physician_treatment and not final_report:
    logger.info("Supervisor → report_agent (physician_treatment set)")
    return {"next": "report_agent", "messages": [AIMessage(content="[Supervisor] → ReportAgent")]}

  # Workflow terminé
  if final_report:
    logger.info("Supervisor → FINISH")
    return {"next": "FINISH", "messages": [AIMessage(content="[Supervisor] Workflow terminé")]}

  # Défaut : diagnostic
  logger.warning("Supervisor default → diagnostic_agent (unexpected state)")
  return {"next": "diagnostic_agent", "messages": [AIMessage(content="[Supervisor] → DiagnosticAgent (défaut)")]}


def route_supervisor(
  state: MedicalState,
) -> Literal["diagnostic_agent", "physician_review", "report_agent", "wait_patient", "__end__"]:
  """Fonction de routage conditionnelle pour LangGraph."""
  next_step = state.get("next", "diagnostic_agent")
  if next_step == "FINISH":
    return "__end__"
  return next_step  # type: ignore[return-value]

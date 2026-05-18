"""État partagé du workflow médical multi-agents."""

from typing import Annotated, Literal, TypedDict

from langgraph.graph.message import add_messages


class MedicalState(TypedDict, total=False):
  """État partagé strict du graphe LangGraph."""

  messages: Annotated[list, add_messages]
  next: Literal["diagnostic_agent", "physician_review", "report_agent", "FINISH"]
  question_count: int
  interim_care: str
  diagnostic_summary: str
  physician_treatment: str
  final_report: str
  # Champs additionnels pour le workflow
  thread_id: str
  patient_case: str
  pending_question: str
  patient_answers: list[dict]
  red_flags: list[str]
  session_status: str
  _interrupt_answer: str

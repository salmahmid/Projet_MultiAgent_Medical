"""Nœud d'attente – interruption dynamique pour la réponse patient."""

from langchain_core.messages import AIMessage
from langgraph.types import interrupt

from backend.app.state import MedicalState


def wait_patient_node(state: MedicalState) -> dict:
  """
  Interrompt le workflow et expose la question en attente.
  La reprise fournit la réponse patient via Command(resume=...).
  """
  question = state.get("pending_question", "")
  count = state.get("question_count", 0)

  # Interruption HITL – la valeur de reprise est la réponse patient
  patient_response = interrupt(
    {
      "type": "patient_input",
      "question": question,
      "question_number": count + 1,
      "total_questions": 5,
    }
  )

  return {
    "messages": [AIMessage(content=f"[WaitPatient] Réponse reçue pour Q{count + 1}")],
    "_interrupt_answer": patient_response,
  }

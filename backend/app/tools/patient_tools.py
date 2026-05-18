"""Outils patient : questions et collecte des réponses."""

from langchain_core.tools import tool


@tool
def ask_patient(question: str) -> str:
  """
  Pose une question au patient et retourne sa réponse.
  Incrémente question_count dans l'état (géré par le nœud appelant).

  Args:
    question: La question clinique à poser au patient.

  Returns:
    La réponse du patient (fournie via reprise du workflow).
  """
  return f"[Question enregistrée] {question}"


def increment_question_count(current: int) -> int:
  """Incrémente le compteur de questions."""
  return min(current + 1, 5)

"""Tests du flux questions 1-5 sans doublon ni blocage."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.app.graph_service import get_graph, resume_patient_answer, start_consultation
from backend.app.state import MedicalState

ANSWERS = ["réponse 1", "réponse 2", "réponse 3", "réponse 4", "réponse 5"]


def test_five_questions_no_duplicate_pending():
  thread_id = "test-flow-no-dup"
  graph = get_graph()
  config = {"configurable": {"thread_id": thread_id}}

  initial: MedicalState = {
    "thread_id": thread_id,
    "patient_case": "Toux et fièvre depuis 3 jours, fatigue modérée",
    "question_count": 0,
    "patient_answers": [],
    "messages": [],
    "session_status": "started",
  }

  state = start_consultation(thread_id, initial)
  assert state.get("pending_question")
  seen_questions: list[str] = []

  for i, answer in enumerate(ANSWERS):
    state = resume_patient_answer(thread_id, answer)
    assert state.get("question_count") == i + 1, f"question_count après réponse {i + 1}"
    answers = state.get("patient_answers", [])
    assert len(answers) == i + 1
    if i < 4:
      pq = state.get("pending_question", "")
      assert pq, f"pending_question manquante après réponse {i + 1}"
      assert pq not in seen_questions, f"question dupliquée: {pq}"
      seen_questions.append(pq)
      snapshot = graph.get_state(config)
      assert snapshot.interrupts, f"interrupt manquant après réponse {i + 1}"
    else:
      assert state.get("diagnostic_summary")
      assert state.get("question_count") == 5

  assert len(set(seen_questions)) == 4

"""
Tests des 3 scénarios cliniques :
1. Cas respiratoire simple
2. Cas avec signaux d'alerte (red flags)
3. Cas bénin
"""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from langgraph.types import Command

from backend.app.graph import build_graph
from backend.app.state import MedicalState

ANSWERS_RESPIRATORY = [
  "Toux sèche depuis 3 jours",
  "Fièvre à 38°C",
  "Intensité 5/10",
  "Fatigue modérée",
  "Pas d'antécédents particuliers",
]

ANSWERS_RED_FLAGS = [
  "Douleur thoracique intense",
  "Essoufflement sévère depuis ce matin",
  "Intensité 9/10",
  "Fièvre très élevée 40°C",
  "Pas de traitement en cours",
]

ANSWERS_BENIGN = [
  "Rhume léger",
  "Depuis 2 jours",
  "Intensité 2/10",
  "Nez qui coule",
  "Aucun antécédent",
]

PHYSICIAN_NOTE = (
  "Surveillance à domicile 48h. Consultation si aggravation. "
  "Ce système ne remplace pas une consultation médicale."
)


def run_full_consultation(case: str, answers: list[str]) -> dict:
  """Simule un parcours complet via le graphe LangGraph."""
  graph = build_graph()
  thread_id = "test-" + case[:8].replace(" ", "-")
  config = {"configurable": {"thread_id": thread_id}}

  initial: MedicalState = {
    "thread_id": thread_id,
    "patient_case": case,
    "question_count": 0,
    "patient_answers": [],
    "messages": [],
    "session_status": "started",
  }

  graph.invoke(initial, config)
  state = dict(graph.get_state(config).values)

  for answer in answers:
    graph.invoke(Command(resume=answer), config)
    state = dict(graph.get_state(config).values)

  graph.invoke(Command(resume=PHYSICIAN_NOTE), config)
  state = dict(graph.get_state(config).values)

  return state


class TestScenarioRespiratory:
  def test_five_questions(self):
    state = run_full_consultation(
      "Toux sèche et mal de gorge depuis 3 jours, légère fièvre",
      ANSWERS_RESPIRATORY,
    )
    assert state.get("question_count") == 5
    assert len(state.get("patient_answers", [])) == 5

  def test_interim_care_generated(self):
    state = run_full_consultation(
      "Toux sèche et mal de gorge depuis 3 jours",
      ANSWERS_RESPIRATORY,
    )
    assert state.get("interim_care")
    assert "Recommandation intermédiaire" in state["interim_care"]

  def test_physician_step(self):
    state = run_full_consultation(
      "Toux sèche et mal de gorge",
      ANSWERS_RESPIRATORY,
    )
    assert state.get("physician_treatment")

  def test_final_report(self):
    state = run_full_consultation(
      "Toux sèche et mal de gorge",
      ANSWERS_RESPIRATORY,
    )
    assert state.get("final_report")
    assert "ne remplace pas une consultation médicale" in state["final_report"].lower()


class TestScenarioRedFlags:
  def test_red_flags_detected(self):
    state = run_full_consultation(
      "Douleur thoracique et essoufflement sévère",
      ANSWERS_RED_FLAGS,
    )
    assert len(state.get("red_flags", [])) > 0

  def test_urgent_recommendation(self):
    state = run_full_consultation(
      "Douleur thoracique et difficulté à respirer",
      ANSWERS_RED_FLAGS,
    )
    assert "Signaux d'alerte" in state.get("interim_care", "")

  def test_complete_workflow(self):
    state = run_full_consultation(
      "Douleur thoracique",
      ANSWERS_RED_FLAGS,
    )
    assert state.get("question_count") == 5
    assert state.get("final_report")


class TestScenarioBenign:
  def test_benign_case(self):
    state = run_full_consultation(
      "Rhume léger et bénin, fatigue légère",
      ANSWERS_BENIGN,
    )
    assert state.get("question_count") == 5
    assert state.get("diagnostic_summary")
    assert state.get("final_report")

  def test_no_major_red_flags(self):
    state = run_full_consultation(
      "Rhume léger bénin",
      ANSWERS_BENIGN,
    )
    assert len(state.get("red_flags", [])) == 0

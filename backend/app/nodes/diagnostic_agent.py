"""Nœud DiagnosticAgent : 5 questions, synthèse, recommandation intermédiaire."""

from langchain_core.messages import AIMessage, HumanMessage  # noqa: F401

from backend.app.state import MedicalState
from backend.app.tools.care_tools import recommend_interim_care
from backend.app.tools.mcp_client import get_mcp_client
from backend.app.tools.patient_tools import ask_patient, increment_question_count

# Templates de questions par index (complétés par MCP)
QUESTION_TEMPLATES = [
  "Pouvez-vous décrire plus précisément vos symptômes principaux ?",
  "Depuis combien de temps ces symptômes sont-ils présents ?",
  "Quelle est l'intensité de vos symptômes (échelle 1-10) ?",
  "Avez-vous d'autres symptômes associés (fièvre, fatigue, douleur) ?",
  "Avez-vous des antécédents médicaux ou prenez-vous des traitements actuellement ?",
]

RED_FLAG_KEYWORDS = {
  "douleur thoracique": "Douleur thoracique",
  "essoufflement sévère": "Essoufflement sévère",
  "confusion": "Altération de la conscience",
  "saignement": "Saignement important",
  "perte de connaissance": "Perte de connaissance",
  "fièvre très élevée": "Fièvre très élevée",
  "difficulté à respirer": "Détresse respiratoire",
  "raideur nuque": "Raideur de la nuque",
}


def _detect_red_flags(text: str) -> list[str]:
  lower = text.lower()
  return [label for kw, label in RED_FLAG_KEYWORDS.items() if kw in lower]


def _build_summary(case: str, answers: list[dict]) -> str:
  lines = [
    "## Synthèse clinique préliminaire",
    "",
    f"**Motif initial :** {case}",
    "",
    "**Éléments recueillis :**",
  ]
  for i, item in enumerate(answers, 1):
    lines.append(f"{i}. **Q:** {item.get('question', 'N/A')}")
    lines.append(f"   **R:** {item.get('answer', 'N/A')}")
  lines.extend(
    [
      "",
      "_Cette synthèse constitue une orientation clinique préliminaire et ne constitue pas un diagnostic médical._",
    ]
  )
  return "\n".join(lines)


def diagnostic_agent_node(state: MedicalState) -> dict:
  """
  - Pose exactement 5 questions via ask_patient
  - Stocke les réponses dans patient_answers
  - Génère diagnostic_summary et interim_care
  """
  question_count = state.get("question_count", 0)
  patient_case = state.get("patient_case", "")
  patient_answers = list(state.get("patient_answers", []))
  pending_question = state.get("pending_question", "")
  messages = state.get("messages", [])
  last_answer = state.get("_interrupt_answer", "")

  if not last_answer and messages:
    if isinstance(messages[-1], HumanMessage):
      last_answer = messages[-1].content

  answers = state.get("patient_answers", [])
  already_processed = answers and answers[-1].get("answer") == last_answer

  # Traiter la réponse reçue après interruption wait_patient
  if pending_question and last_answer and not already_processed:
    patient_answers.append({"question": pending_question, "answer": last_answer})
    ask_patient.invoke({"question": pending_question})
    question_count = increment_question_count(question_count)
    updates: dict = {
      "question_count": question_count,
      "patient_answers": patient_answers,
      "pending_question": "",
      "_interrupt_answer": "",
      "session_status": "collecting",
      "messages": [HumanMessage(content=last_answer)],
    }
    if question_count >= 5:
      all_text = patient_case + " " + " ".join(
        f"{a['question']} {a['answer']}" for a in patient_answers
      )
      red_flags = _detect_red_flags(all_text)
      summary = _build_summary(patient_case, patient_answers)
      interim = recommend_interim_care.invoke(
        {"symptoms_summary": summary, "red_flags": red_flags}
      )
      updates.update(
        {
          "diagnostic_summary": summary,
          "interim_care": interim,
          "red_flags": red_flags,
          "session_status": "awaiting_physician",
          "messages": [
            AIMessage(content="[DiagnosticAgent] Synthèse et recommandation intermédiaire générées.")
          ],
        }
      )
    return updates

  # Générer la prochaine question (MCP + templates)
  if question_count < 5:
    mcp = get_mcp_client()
    hints = mcp.get_clinical_question_hints(patient_case, question_count)
    question = hints[0] if hints else QUESTION_TEMPLATES[question_count]
    return {
      "pending_question": question,
      "session_status": "awaiting_patient_answer",
      "messages": [AIMessage(content=f"[DiagnosticAgent] Question {question_count + 1}/5: {question}")],
    }

  return {"messages": [AIMessage(content="[DiagnosticAgent] Phase terminée.")]}

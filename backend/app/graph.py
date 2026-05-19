"""Construction du graphe LangGraph – Système multi-agents médical."""

from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph

from backend.app.nodes.diagnostic_agent import diagnostic_agent_node
from backend.app.nodes.physician_review import physician_review_node
from backend.app.nodes.report_agent import report_agent_node
from backend.app.nodes.supervisor import route_supervisor, supervisor_node
from backend.app.nodes.wait_patient import wait_patient_node
from backend.app.state import MedicalState

# Noms des nœuds (alignés avec le workflow)
SUPERVISOR = "supervisor"
DIAGNOSTIC_AGENT = "diagnostic_agent"
PHYSICIAN_REVIEW = "physician_review"
REPORT_AGENT = "report_agent"
WAIT_PATIENT = "wait_patient"


def build_graph(checkpointer=None):
  """
  Workflow strict :
  START → Supervisor → DiagnosticAgent → (ask_patient x5) → recommend_interim_care
        → Supervisor → PhysicianReview (interrupt) → Supervisor → ReportAgent → END
  """
  workflow = StateGraph(MedicalState)

  workflow.add_node(SUPERVISOR, supervisor_node)
  workflow.add_node(DIAGNOSTIC_AGENT, diagnostic_agent_node)
  workflow.add_node(PHYSICIAN_REVIEW, physician_review_node)
  workflow.add_node(REPORT_AGENT, report_agent_node)
  workflow.add_node(WAIT_PATIENT, wait_patient_node)

  workflow.add_edge(START, SUPERVISOR)

  workflow.add_conditional_edges(
    SUPERVISOR,
    route_supervisor,
    {
      DIAGNOSTIC_AGENT: DIAGNOSTIC_AGENT,
      PHYSICIAN_REVIEW: PHYSICIAN_REVIEW,
      REPORT_AGENT: REPORT_AGENT,
      WAIT_PATIENT: WAIT_PATIENT,
      "__end__": END,
    },
  )

  # Retour systématique au supervisor après chaque agent
  # DiagnosticAgent → Supervisor : après 5 réponses, le supervisor route vers physician_review
  workflow.add_edge(DIAGNOSTIC_AGENT, SUPERVISOR)
  workflow.add_edge(PHYSICIAN_REVIEW, SUPERVISOR)
  workflow.add_edge(REPORT_AGENT, SUPERVISOR)
  workflow.add_edge(WAIT_PATIENT, SUPERVISOR)

  memory = checkpointer or MemorySaver()
  return workflow.compile(checkpointer=memory)


# Instance exportée pour LangGraph Studio
graph = build_graph()

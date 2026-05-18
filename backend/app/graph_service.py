"""Service d'exécution LangGraph – reprises, interruptions, persistance."""

from __future__ import annotations

import asyncio
import logging
from functools import partial
from typing import Any

from langgraph.types import Command

from backend.app.graph import build_graph
from backend.app.nodes.report_agent import report_agent_node
from backend.app.persistence import load_session, save_session

logger = logging.getLogger(__name__)

_graph = None


def get_graph():
  global _graph
  if _graph is None:
    _graph = build_graph()
  return _graph


def _config(thread_id: str) -> dict:
  return {"configurable": {"thread_id": thread_id}}


def _snapshot_to_state(snapshot) -> dict:
  if not snapshot or not snapshot.values:
    return {}
  return dict(snapshot.values)


def _persist(thread_id: str, state: dict) -> None:
  save_session(
    thread_id,
    state.get("patient_case", ""),
    state,
    state.get("session_status", "unknown"),
  )
  logger.info("STATE UPDATE SUCCESS – persisted thread_id=%s status=%s", thread_id[:8], state.get("session_status"))


def _sync_from_graph(thread_id: str) -> dict:
  """Lit l'état depuis le checkpointer LangGraph et met à jour le cache SQLite."""
  graph = get_graph()
  snapshot = graph.get_state(_config(thread_id))
  state = _snapshot_to_state(snapshot)
  if state:
    _persist(thread_id, state)
  return state


def get_state(thread_id: str, *, prefer_cache: bool = True) -> dict:
  """
  Lit l'état de consultation.
  Si le graphe contient un final_report plus récent que le cache, le graphe prime.
  """
  graph_state = _sync_from_graph(thread_id) if not prefer_cache else {}

  if prefer_cache:
    stored = load_session(thread_id)
    cached = stored["state"] if stored and stored.get("state") else {}

    if not graph_state:
      graph_state = _sync_from_graph(thread_id)

    # Le graphe fait foi pour le rapport final (évite cache SQLite obsolète)
    if graph_state.get("final_report"):
      return graph_state
    if graph_state.get("physician_treatment") and not cached.get("physician_treatment"):
      return graph_state
    if cached:
      return cached
    return graph_state

  return graph_state


def _has_interrupt(snapshot) -> bool:
  return bool(snapshot and snapshot.interrupts)


def _interrupt_type(snapshot) -> str | None:
  if not _has_interrupt(snapshot):
    return None
  payload = snapshot.interrupts[0].value
  if isinstance(payload, dict):
    return payload.get("type")
  return None


def start_consultation(thread_id: str, initial: dict) -> dict:
  graph = get_graph()
  config = _config(thread_id)
  graph.invoke(initial, config)
  return _sync_from_graph(thread_id)


def resume_patient_answer(thread_id: str, answer: str) -> dict:
  """
  Reprend après une question patient.
  S'arrête dès que la synthèse est produite (évite d'enchaîner PhysicianReview
  dans le même invoke, ce qui bloquait le worker et provoquait les timeouts).
  """
  graph = get_graph()
  config = _config(thread_id)

  for _ in graph.stream(Command(resume=answer), config, stream_mode="updates"):
    snapshot = graph.get_state(config)
    state = _snapshot_to_state(snapshot)
    if state.get("diagnostic_summary"):
      state["session_status"] = "awaiting_physician"
      _persist(thread_id, state)
      return state

  state = _sync_from_graph(thread_id)
  if state.get("diagnostic_summary"):
    state["session_status"] = "awaiting_physician"
    _persist(thread_id, state)
  return state


def advance_to_physician_interrupt(thread_id: str) -> dict:
  """Avance le graphe jusqu'à l'interruption PhysicianReview (si pas déjà fait)."""
  graph = get_graph()
  config = _config(thread_id)
  snapshot = graph.get_state(config)

  if _interrupt_type(snapshot) == "physician_review":
    state = _snapshot_to_state(snapshot)
    state["session_status"] = "awaiting_physician"
    _persist(thread_id, state)
    return state

  state = _snapshot_to_state(snapshot)
  if state.get("final_report"):
    return state

  if state.get("physician_treatment") and not state.get("final_report"):
    return _run_until_final_report(thread_id, state.get("physician_treatment", ""))

  graph.invoke(None, config)
  snapshot = graph.get_state(config)
  state = _snapshot_to_state(snapshot)
  if _has_interrupt(snapshot):
    state["session_status"] = "awaiting_physician"
    _persist(thread_id, state)
  return state


def _run_until_final_report(thread_id: str, treatment: str) -> dict:
  """Exécute le graphe jusqu'à ce que final_report soit présent."""
  graph = get_graph()
  config = _config(thread_id)
  snapshot = graph.get_state(config)

  # Reprise à l'interrupt médecin si nécessaire
  if _has_interrupt(snapshot) and _interrupt_type(snapshot) == "physician_review":
    logger.info("Resuming physician_review with treatment")
    stream_input: Command | None = Command(resume=treatment)
  elif not _snapshot_to_state(snapshot).get("final_report"):
    logger.info("Advancing graph after physician treatment")
    stream_input = None
    # Injecter le traitement si le graphe est entre deux nœuds
    current = _snapshot_to_state(snapshot)
    if treatment and not current.get("physician_treatment"):
      graph.update_state(
        config,
        {"physician_treatment": treatment, "session_status": "physician_done"},
      )
  else:
    state = _snapshot_to_state(snapshot)
    state["session_status"] = "completed"
    _persist(thread_id, state)
    return state

  for _ in graph.stream(stream_input, config, stream_mode="updates"):
    state = _snapshot_to_state(graph.get_state(config))
    if state.get("final_report"):
      logger.info("FINAL REPORT GENERATED (stream)")
      state["session_status"] = "completed"
      _persist(thread_id, state)
      return state

  state = _sync_from_graph(thread_id)

  # Poursuite si le graphe s'est arrêté avant ReportAgent
  if not state.get("final_report"):
    logger.info("Continuing graph execution to reach ReportAgent")
    for _ in graph.stream(None, config, stream_mode="updates"):
      state = _snapshot_to_state(graph.get_state(config))
      if state.get("final_report"):
        logger.info("FINAL REPORT GENERATED (continue stream)")
        break

  # Fallback direct : garantir final_report
  if not state.get("final_report"):
    logger.warning("ReportAgent not reached – generating report via fallback")
    if treatment and not state.get("physician_treatment"):
      state["physician_treatment"] = treatment
    if not state.get("physician_treatment"):
      state["physician_treatment"] = treatment or "Non renseigné"
    state["session_status"] = "physician_done"
    updates = report_agent_node(state)
    graph.update_state(config, updates)
    state = _sync_from_graph(thread_id)

  state["session_status"] = "completed"
  _persist(thread_id, state)
  return state


def resume_physician_treatment(thread_id: str, treatment: str) -> dict:
  """Reprend à l'interruption médecin et exécute ReportAgent jusqu'au rapport final."""
  graph = get_graph()
  config = _config(thread_id)
  snapshot = graph.get_state(config)

  if not _has_interrupt(snapshot) or _interrupt_type(snapshot) != "physician_review":
    advance_to_physician_interrupt(thread_id)
    snapshot = graph.get_state(config)

  state = _run_until_final_report(thread_id, treatment)

  if not state.get("final_report"):
    raise RuntimeError("Échec de génération du rapport final")

  logger.info("resume_physician_treatment complete – final_report len=%d", len(state["final_report"]))
  return state


async def run_sync(fn, *args, **kwargs) -> Any:
  """Exécute une opération LangGraph synchrone hors du event loop FastAPI."""
  loop = asyncio.get_event_loop()
  return await loop.run_in_executor(None, partial(fn, *args, **kwargs))

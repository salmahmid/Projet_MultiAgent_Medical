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

_STATUS_ORDER = {
  "unknown": -1,
  "created": 0,
  "started": 1,
  "awaiting_patient_answer": 2,
  "collecting": 3,
  "awaiting_physician": 4,
  "physician_done": 5,
  "completed": 6,
}

_SUMMARY_KEYS = (
  "diagnostic_summary",
  "interim_care",
  "red_flags",
  "question_count",
  "patient_answers",
  "patient_case",
  "thread_id",
)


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


def _is_graph_ahead(graph_state: dict, cached: dict) -> bool:
  if not graph_state:
    return False
  if graph_state.get("final_report") and not cached.get("final_report"):
    return True
  if graph_state.get("diagnostic_summary") and not cached.get("diagnostic_summary"):
    return True
  if graph_state.get("interim_care") and not cached.get("interim_care"):
    return True
  if graph_state.get("physician_treatment") and not cached.get("physician_treatment"):
    return True
  if graph_state.get("question_count", 0) > cached.get("question_count", 0):
    return True
  g = _STATUS_ORDER.get(graph_state.get("session_status", "unknown"), -1)
  c = _STATUS_ORDER.get(cached.get("session_status", "unknown"), -1)
  return g > c


def _sync_from_graph(thread_id: str, *, persist: bool = True) -> dict:
  graph = get_graph()
  snapshot = graph.get_state(_config(thread_id))
  state = _snapshot_to_state(snapshot)
  if state and persist:
    _persist(thread_id, state)
  return state


def get_state(thread_id: str, *, prefer_cache: bool = True) -> dict:
  if prefer_cache:
    stored = load_session(thread_id)
    if stored and stored.get("state"):
      cached = stored["state"]
      if cached.get("diagnostic_summary") or cached.get("final_report"):
        return cached
      graph_state = _sync_from_graph(thread_id, persist=False)
      if _is_graph_ahead(graph_state, cached):
        _persist(thread_id, graph_state)
        return graph_state
      return cached
  return _sync_from_graph(thread_id)


def _has_interrupt(snapshot) -> bool:
  return bool(snapshot and snapshot.interrupts)


def _interrupt_type(snapshot) -> str | None:
  if not _has_interrupt(snapshot):
    return None
  payload = snapshot.interrupts[0].value
  if isinstance(payload, dict):
    return payload.get("type")
  return None


def _finalize_physician_ready(
  graph,
  config: dict,
  thread_id: str,
  node_output: dict | None = None,
) -> dict:
  """Fusionne la synthèse (5e réponse) dans le checkpointer et le cache SQLite."""
  snapshot = graph.get_state(config)
  state = _snapshot_to_state(snapshot)

  if node_output:
    for key in _SUMMARY_KEYS:
      if key in node_output and node_output[key] is not None:
        state[key] = node_output[key]

  if not state.get("diagnostic_summary") and node_output:
    state["diagnostic_summary"] = node_output.get("diagnostic_summary", "")

  state["session_status"] = "awaiting_physician"
  state["pending_question"] = ""
  if state.get("question_count", 0) < 5:
    state["question_count"] = 5

  graph.update_state(
    config,
    {
      "diagnostic_summary": state.get("diagnostic_summary", ""),
      "interim_care": state.get("interim_care", ""),
      "red_flags": state.get("red_flags", []),
      "question_count": state.get("question_count", 5),
      "patient_answers": state.get("patient_answers", []),
      "session_status": "awaiting_physician",
      "pending_question": "",
    },
  )

  _persist(thread_id, state)
  logger.info("TRANSITIONING TO PHYSICIAN REVIEW – thread_id=%s", thread_id[:8])
  return state


def _finish_patient_step(graph, config, thread_id: str) -> dict:
  snapshot = graph.get_state(config)
  state = _snapshot_to_state(snapshot)
  if state.get("diagnostic_summary"):
    state["session_status"] = "awaiting_physician"
    state["pending_question"] = ""
    _persist(thread_id, state)
  return state


def start_consultation(thread_id: str, initial: dict) -> dict:
  graph = get_graph()
  config = _config(thread_id)
  for _ in graph.stream(initial, config, stream_mode="updates"):
    snapshot = graph.get_state(config)
    if _has_interrupt(snapshot):
      state = _snapshot_to_state(snapshot)
      _persist(thread_id, state)
      return state
  return _sync_from_graph(thread_id)


def resume_patient_answer(thread_id: str, answer: str) -> dict:
  graph = get_graph()
  config = _config(thread_id)

  for event in graph.stream(Command(resume=answer), config, stream_mode="updates"):
    for node_output in event.values():
      if not isinstance(node_output, dict):
        continue
      if node_output.get("question_count", 0) >= 5:
        logger.info("QUESTION_COUNT = 5 – thread_id=%s", thread_id[:8])
      if node_output.get("diagnostic_summary"):
        logger.info("GENERATING SUMMARY – thread_id=%s", thread_id[:8])
        return _finalize_physician_ready(graph, config, thread_id, node_output)

  snapshot = graph.get_state(config)
  state = _snapshot_to_state(snapshot)

  if state.get("diagnostic_summary") or state.get("question_count", 0) >= 5:
    if state.get("diagnostic_summary"):
      return _finalize_physician_ready(graph, config, thread_id, state)
    logger.warning(
      "question_count=5 sans diagnostic_summary – thread_id=%s",
      thread_id[:8],
    )

  if _has_interrupt(snapshot) and _interrupt_type(snapshot) == "patient_input":
    return _finish_patient_step(graph, config, thread_id)

  return _sync_from_graph(thread_id)


def advance_to_physician_interrupt(thread_id: str) -> dict:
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
  if not state.get("diagnostic_summary"):
    return state

  for _ in graph.stream(None, config, stream_mode="updates"):
    snapshot = graph.get_state(config)
    if _interrupt_type(snapshot) == "physician_review":
      state = _snapshot_to_state(snapshot)
      state["session_status"] = "awaiting_physician"
      _persist(thread_id, state)
      logger.info("TRANSITIONING TO PHYSICIAN REVIEW – thread_id=%s", thread_id[:8])
      return state

  snapshot = graph.get_state(config)
  state = _snapshot_to_state(snapshot)
  if _interrupt_type(snapshot) == "physician_review":
    state["session_status"] = "awaiting_physician"
    _persist(thread_id, state)
  return state


def _run_until_final_report(thread_id: str, treatment: str) -> dict:
  graph = get_graph()
  config = _config(thread_id)
  snapshot = graph.get_state(config)

  if _has_interrupt(snapshot) and _interrupt_type(snapshot) == "physician_review":
    stream_input: Command | None = Command(resume=treatment)
  elif not _snapshot_to_state(snapshot).get("final_report"):
    stream_input = None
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

  for event in graph.stream(stream_input, config, stream_mode="updates"):
    for node_output in event.values():
      if isinstance(node_output, dict) and node_output.get("final_report"):
        state = _snapshot_to_state(graph.get_state(config))
        state["session_status"] = "completed"
        _persist(thread_id, state)
        return state

  state = _sync_from_graph(thread_id)
  if not state.get("final_report"):
    for event in graph.stream(None, config, stream_mode="updates"):
      for node_output in event.values():
        if isinstance(node_output, dict) and node_output.get("final_report"):
          state = _snapshot_to_state(graph.get_state(config))
          break

  if not state.get("final_report"):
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
  graph = get_graph()
  config = _config(thread_id)
  snapshot = graph.get_state(config)

  if not _has_interrupt(snapshot) or _interrupt_type(snapshot) != "physician_review":
    advance_to_physician_interrupt(thread_id)

  state = _run_until_final_report(thread_id, treatment)
  if not state.get("final_report"):
    raise RuntimeError("Échec de génération du rapport final")
  return state


async def run_sync(fn, *args, **kwargs) -> Any:
  loop = asyncio.get_event_loop()
  return await loop.run_in_executor(None, partial(fn, *args, **kwargs))

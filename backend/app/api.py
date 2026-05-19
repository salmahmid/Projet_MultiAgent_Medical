"""API FastAPI – endpoints de consultation médicale multi-agents."""

import logging
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response

from backend.app.graph_service import (
  get_state,
  resume_patient_answer,
  resume_physician_treatment,
  run_sync,
  start_consultation,
)
from backend.app.pdf_report import build_consultation_pdf
from backend.app.persistence import init_db, save_session
from backend.app.schemas import (
  ConsultationResumeRequest,
  ConsultationStartRequest,
  ConsultationStatusResponse,
  PatientAnswerItem,
  ReportResponse,
  SessionStartResponse,
)
from backend.app.state import MedicalState

DISCLAIMER = "Ce système ne remplace pas une consultation médicale."
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
  init_db()
  yield


app = FastAPI(
  title="Système Multi-Agents Médical",
  description="Orientation clinique préliminaire – NE PAS utiliser comme diagnostic médical.",
  version="1.0.0",
  lifespan=lifespan,
)

app.add_middleware(
  CORSMiddleware,
  allow_origins=["*"],
  allow_credentials=True,
  allow_methods=["*"],
  allow_headers=["*"],
)


def _state_to_response(thread_id: str, state: dict) -> ConsultationStatusResponse:
  raw_answers = state.get("patient_answers") or []
  patient_answers = [
    PatientAnswerItem(question=a.get("question", ""), answer=a.get("answer", ""))
    for a in raw_answers
    if isinstance(a, dict)
  ]
  return ConsultationStatusResponse(
    thread_id=thread_id,
    status=state.get("session_status", "unknown"),
    question_count=state.get("question_count", 0),
    pending_question=state.get("pending_question") or None,
    patient_case=state.get("patient_case") or None,
    patient_answers=patient_answers,
    diagnostic_summary=state.get("diagnostic_summary") or None,
    interim_care=state.get("interim_care") or None,
    physician_treatment=state.get("physician_treatment") or None,
    final_report=state.get("final_report") or None,
    red_flags=state.get("red_flags", []),
  )


@app.post("/sessions/start", response_model=SessionStartResponse)
async def start_session():
  """Crée une nouvelle session de consultation."""
  thread_id = str(uuid.uuid4())
  initial: MedicalState = {
    "thread_id": thread_id,
    "question_count": 0,
    "patient_answers": [],
    "messages": [],
    "session_status": "created",
  }
  save_session(thread_id, "", initial, "created")
  return SessionStartResponse(
    thread_id=thread_id,
    message="Session créée. Utilisez /consultation/start pour démarrer.",
  )


@app.post("/consultation/start", response_model=ConsultationStatusResponse)
async def start_consultation_endpoint(body: ConsultationStartRequest):
  """Démarre le workflow avec la description du cas patient."""
  thread_id = body.thread_id
  initial: MedicalState = {
    "thread_id": thread_id,
    "patient_case": body.patient_case,
    "question_count": 0,
    "patient_answers": [],
    "messages": [],
    "session_status": "started",
    "pending_question": "",
  }

  try:
    state = await run_sync(start_consultation, thread_id, initial)
  except Exception as exc:
    raise HTTPException(status_code=500, detail=f"Erreur workflow: {exc}") from exc

  return _state_to_response(thread_id, state)


@app.post("/consultation/resume", response_model=ConsultationStatusResponse)
async def resume_consultation(body: ConsultationResumeRequest):
  """Reprend le workflow après réponse patient ou validation médecin."""
  thread_id = body.thread_id

  try:
    if body.patient_answer:
      # Pas d'advance_to_physician_interrupt ici : l'UI HITL n'en a pas besoin.
      # Le graphe avance jusqu'à l'interrupt médecin uniquement à la validation médecin.
      state = await run_sync(resume_patient_answer, thread_id, body.patient_answer)
      if state.get("question_count", 0) >= 5:
        logger.info("QUESTION_COUNT = 5 – API thread_id=%s", thread_id[:8])
      if state.get("diagnostic_summary"):
        logger.info("TRANSITIONING TO PHYSICIAN REVIEW – API thread_id=%s", thread_id[:8])
    elif body.physician_treatment:
      state = await run_sync(resume_physician_treatment, thread_id, body.physician_treatment)
    else:
      raise HTTPException(status_code=400, detail="Fournir patient_answer ou physician_treatment")
  except HTTPException:
    raise
  except Exception as exc:
    raise HTTPException(status_code=500, detail=f"Erreur reprise workflow: {exc}") from exc

  if body.physician_treatment and not state.get("final_report"):
    state = get_state(thread_id, prefer_cache=False)
  return _state_to_response(thread_id, state)


@app.get("/consultation/{thread_id}", response_model=ConsultationStatusResponse)
async def get_consultation(thread_id: str, fresh: bool = False):
  """Retourne l'état courant. ?fresh=true force la synchro depuis le graphe LangGraph."""
  state = get_state(thread_id, prefer_cache=not fresh)
  if not state:
    raise HTTPException(status_code=404, detail="Session introuvable")
  return _state_to_response(thread_id, state)


@app.get("/consultation/{thread_id}/report.pdf")
async def get_report_pdf(thread_id: str):
  """Télécharge le rapport complet en PDF."""
  state = get_state(thread_id, prefer_cache=False)
  if not state:
    raise HTTPException(status_code=404, detail="Session introuvable")
  if not state.get("final_report") and not state.get("diagnostic_summary"):
    raise HTTPException(status_code=404, detail="Rapport non encore disponible")
  pdf_bytes = build_consultation_pdf(state)
  filename = f"medigraph_rapport_{thread_id[:8]}.pdf"
  return Response(
    content=pdf_bytes,
    media_type="application/pdf",
    headers={"Content-Disposition": f'attachment; filename="{filename}"'},
  )


@app.get("/consultation/{thread_id}/report", response_model=ReportResponse)
async def get_report(thread_id: str):
  """Retourne le rapport final structuré (toujours synchronisé depuis le graphe)."""
  state = get_state(thread_id, prefer_cache=False)
  if not state:
    raise HTTPException(status_code=404, detail="Session introuvable")
  report = state.get("final_report")
  if not report:
    raise HTTPException(status_code=404, detail="Rapport non encore généré")
  return ReportResponse(thread_id=thread_id, final_report=report, disclaimer=DISCLAIMER)


@app.get("/health")
async def health():
  return {"status": "ok", "disclaimer": DISCLAIMER}

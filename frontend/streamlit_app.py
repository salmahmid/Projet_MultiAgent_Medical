"""
MediGraph AI – Interface Streamlit moderne
Communique avec le backend FastAPI (LangGraph multi-agents).
"""

from __future__ import annotations

import logging
import os
from typing import Any

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")
DISCLAIMER = "Ce système ne remplace pas une consultation médicale."

logger = logging.getLogger("medigraph.streamlit")
logging.basicConfig(level=logging.INFO)

# ─── Page config ─────────────────────────────────────────────────────────────
st.set_page_config(
  page_title="MediGraph AI – Orientation Clinique",
  page_icon="🩺",
  layout="wide",
  initial_sidebar_state="expanded",
)

# ─── Custom CSS ──────────────────────────────────────────────────────────────
st.markdown(
  """
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,400;0,9..40,500;0,9..40,600;0,9..40,700&display=swap');

html, body, [class*="css"] {
  font-family: 'DM Sans', system-ui, sans-serif;
}

.main .block-container {
  padding-top: 1.5rem;
  max-width: 1100px;
}

.hero-banner {
  background: linear-gradient(135deg, #0f766e 0%, #0d9488 40%, #14b8a6 100%);
  border-radius: 16px;
  padding: 1.75rem 2rem;
  color: white;
  margin-bottom: 1.5rem;
  box-shadow: 0 8px 32px rgba(15, 118, 110, 0.25);
}
.hero-banner h1 { color: white !important; font-size: 1.85rem; margin: 0; font-weight: 700; }
.hero-banner p { color: rgba(255,255,255,0.9); margin: 0.4rem 0 0; font-size: 0.95rem; }

.glass-card {
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: blur(12px);
  border: 1px solid rgba(15, 118, 110, 0.12);
  border-radius: 14px;
  padding: 1.25rem 1.5rem;
  margin-bottom: 1rem;
  box-shadow: 0 4px 24px rgba(0,0,0,0.04);
}

[data-testid="stSidebar"] {
  background: linear-gradient(180deg, #f0fdfa 0%, #ecfeff 100%);
}

.timeline-step {
  display: flex;
  align-items: center;
  gap: 0.6rem;
  padding: 0.55rem 0.75rem;
  border-radius: 10px;
  margin-bottom: 0.35rem;
  font-size: 0.88rem;
  color: #64748b;
}
.timeline-step.active {
  background: rgba(15, 118, 110, 0.12);
  color: #0f766e;
  font-weight: 600;
}
.timeline-step.done { color: #0f766e; }

.badge {
  display: inline-block;
  padding: 0.25rem 0.65rem;
  border-radius: 999px;
  font-size: 0.75rem;
  font-weight: 600;
  letter-spacing: 0.02em;
}
.badge-waiting { background: #fef3c7; color: #b45309; }
.badge-reviewing { background: #dbeafe; color: #1d4ed8; }
.badge-completed { background: #d1fae5; color: #047857; }
.badge-collecting { background: #e0e7ff; color: #4338ca; }

.chat-bubble-ai {
  background: #f0fdfa;
  border-left: 4px solid #14b8a6;
  border-radius: 0 12px 12px 12px;
  padding: 0.85rem 1rem;
  margin: 0.5rem 0;
}
.chat-bubble-user {
  background: #f8fafc;
  border-left: 4px solid #94a3b8;
  border-radius: 12px 0 12px 12px;
  padding: 0.85rem 1rem;
  margin: 0.5rem 0;
  text-align: right;
}

.progress-label {
  font-size: 0.8rem;
  color: #64748b;
  margin-bottom: 0.25rem;
}

.report-box {
  background: #fafafa;
  border: 1px solid #e2e8f0;
  border-radius: 12px;
  padding: 1.5rem;
  line-height: 1.65;
}

.stSpinner > div { border-top-color: #0d9488 !important; }

div[data-testid="stForm"] { border: none; padding: 0; }
</style>
""",
  unsafe_allow_html=True,
)

# ─── API helpers ─────────────────────────────────────────────────────────────
def _http() -> httpx.Client:
  if "http_client" not in st.session_state:
    st.session_state.http_client = httpx.Client(base_url=API_URL, timeout=120.0)
  return st.session_state.http_client


def api_post(path: str, payload: dict, *, timeout: float = 120.0) -> dict:
  r = _http().post(path, json=payload, timeout=timeout)
  r.raise_for_status()
  return r.json()


def api_get(path: str, *, timeout: float = 15.0, params: dict | None = None) -> dict:
  r = _http().get(path, params=params or {}, timeout=timeout)
  r.raise_for_status()
  return r.json()


def sync_consultation(thread_id: str, *, fresh: bool = False) -> dict:
  """Rafraîchit l'état (cache SQLite par défaut ; fresh=true = graphe LangGraph)."""
  params = {"fresh": "true"} if fresh else {}
  status = api_get(f"/consultation/{thread_id}", params=params)
  st.session_state.consultation = status
  logger.info("FRONTEND STATE REFRESHED – thread_id=%s status=%s q=%s", thread_id[:8], status.get("status"), status.get("question_count"))
  return status


def rebuild_chat_history(status: dict) -> list[dict]:
  """Historique Q/R depuis l'état API (évite les doublons côté UI)."""
  history: list[dict] = []
  for item in status.get("patient_answers") or []:
    q = item.get("question") if isinstance(item, dict) else getattr(item, "question", "")
    a = item.get("answer") if isinstance(item, dict) else getattr(item, "answer", "")
    if q:
      history.append({"role": "ai", "text": q})
    if a:
      history.append({"role": "user", "text": a})
  pending = status.get("pending_question")
  if pending:
    if not history or history[-1].get("text") != pending or history[-1].get("role") != "ai":
      history.append({"role": "ai", "text": pending})
  return history


def should_go_physician(status: dict) -> bool:
  """True dès que les 5 questions sont terminées et la synthèse est prête."""
  if status.get("diagnostic_summary"):
    return True
  if status.get("status") == "awaiting_physician":
    return True
  return status.get("question_count", 0) >= 5 and not status.get("pending_question")


def status_badge(status: dict) -> str:
  s = status.get("status", "unknown")
  if status.get("final_report") or s == "completed":
    return '<span class="badge badge-completed">● Terminé</span>'
  if s == "awaiting_physician" or status.get("diagnostic_summary"):
    return '<span class="badge badge-reviewing">● Revue médecin</span>'
  if s == "awaiting_patient_answer" or status.get("pending_question"):
    return '<span class="badge badge-waiting">● En attente patient</span>'
  return '<span class="badge badge-collecting">● Collecte en cours</span>'


def render_timeline(current_step: str) -> None:
  steps = [
    ("patient_input", "1", "Saisie patient"),
    ("questions", "2", "Questionnaire (5)"),
    ("physician", "3", "Revue médecin"),
    ("report", "4", "Rapport final"),
  ]
  order = [s[0] for s in steps]
  idx = order.index(current_step) if current_step in order else 0
  for key, num, label in steps:
    i = order.index(key)
    if i < idx:
      cls, icon = "done", "✓"
    elif i == idx:
      cls, icon = "active", "→"
    else:
      cls, icon = "", "○"
    st.sidebar.markdown(
      f'<div class="timeline-step {cls}">{icon} {num}. {label}</div>',
      unsafe_allow_html=True,
    )


# ─── Session defaults ────────────────────────────────────────────────────────
_DEFAULTS = {
  "thread_id": None,
  "step": "patient_input",
  "consultation": {},
  "chat_history": [],
  "last_sync": 0.0,
}
for k, v in _DEFAULTS.items():
  if k not in st.session_state:
    st.session_state[k] = v


# ─── Sidebar ─────────────────────────────────────────────────────────────────
with st.sidebar:
  st.markdown("### 🩺 MediGraph AI")
  st.caption("Workflow LangGraph · HITL médecin")
  st.divider()
  render_timeline(st.session_state.step)
  st.divider()
  if st.session_state.consultation:
    st.markdown(status_badge(st.session_state.consultation), unsafe_allow_html=True)
  st.markdown(f"**API** `{API_URL}`")
  if st.session_state.thread_id:
    st.markdown(f"**Session** `{st.session_state.thread_id[:8]}…`")
  if st.button("↻ Actualiser l'état", use_container_width=True):
    if st.session_state.thread_id:
      sync_consultation(st.session_state.thread_id, fresh=True)
      if should_go_physician(st.session_state.consultation):
        st.session_state.step = "physician"
    st.rerun()


# ─── Hero ────────────────────────────────────────────────────────────────────
st.markdown(
  """
<div class="hero-banner">
  <h1>MediGraph AI</h1>
  <p>Orientation clinique préliminaire assistée par agents · LangGraph + revue médecin</p>
</div>
""",
  unsafe_allow_html=True,
)
st.markdown(
  f'<p style="color:#b45309;font-size:0.85rem;">⚠️ {DISCLAIMER}</p>',
  unsafe_allow_html=True,
)


# ═══════════════════════════════════════════════════════════════════════════
# STEP 1 – Patient intake
# ═══════════════════════════════════════════════════════════════════════════
if st.session_state.step == "patient_input":
  st.markdown('<div class="glass-card">', unsafe_allow_html=True)
  st.subheader("📋 Nouvelle consultation")
  st.markdown("Décrivez vos symptômes ou le cas clinique à orienter.")

  with st.form("patient_form", clear_on_submit=False):
    case = st.text_area(
      "Description du cas",
      height=140,
      placeholder="Ex. : Toux sèche depuis 3 jours, légère fièvre, fatigue modérée…",
      label_visibility="collapsed",
    )
    submitted = st.form_submit_button("Démarrer la consultation →", type="primary", use_container_width=True)

  st.markdown("</div>", unsafe_allow_html=True)

  if submitted:
    if len(case.strip()) < 10:
      st.error("Veuillez fournir une description d'au moins 10 caractères.")
    else:
      try:
        with st.status("Initialisation du workflow multi-agents…", expanded=True) as init_status:
          session = api_post("/sessions/start", {})
          thread_id = session["thread_id"]
          init_status.update(label="Lancement DiagnosticAgent…")
          result = api_post(
            "/consultation/start",
            {"thread_id": thread_id, "patient_case": case.strip()},
            timeout=180.0,
          )
          init_status.update(label="Consultation démarrée", state="complete")
        st.session_state.thread_id = thread_id
        st.session_state.consultation = result
        st.session_state.chat_history = rebuild_chat_history(result)
        st.session_state.step = "questions"
        logger.info("FRONTEND STATE REFRESHED – new consultation %s", thread_id[:8])
        st.rerun()
      except httpx.HTTPError as e:
        st.error(f"Erreur API : {e}. Vérifiez que le backend est démarré (`python run_backend.py`).")


# ═══════════════════════════════════════════════════════════════════════════
# STEP 2 – Questions
# ═══════════════════════════════════════════════════════════════════════════
elif st.session_state.step == "questions":
  thread_id = st.session_state.thread_id
  status = st.session_state.consultation or {}

  # Transition immédiate si synthèse déjà présente
  if should_go_physician(status):
    st.session_state.step = "physician"
    st.session_state.consultation = status
    logger.info("FRONTEND REFRESH SUCCESS – auto transition to physician")
    st.rerun()

  count = status.get("question_count", 0)
  pending = status.get("pending_question")
  progress_val = min(count, 5) / 5.0

  col_a, col_b = st.columns([3, 1])
  with col_a:
    st.markdown(f'<p class="progress-label">Étape 2 · Question {min(count + 1, 5)} sur 5</p>', unsafe_allow_html=True)
    st.progress(progress_val, text=f"{int(progress_val * 100)} % complété")
  with col_b:
    st.markdown(status_badge(status), unsafe_allow_html=True)

  st.session_state.chat_history = rebuild_chat_history(status)

  if st.session_state.chat_history:
    st.markdown('<div class="glass-card">', unsafe_allow_html=True)
    st.markdown("**Historique de la consultation**")
    for entry in st.session_state.chat_history:
      if entry.get("role") == "ai":
        st.markdown(
          f'<div class="chat-bubble-ai"><strong>🤖 Agent</strong><br>{entry["text"]}</div>',
          unsafe_allow_html=True,
        )
      else:
        st.markdown(
          f'<div class="chat-bubble-user"><strong>Vous</strong><br>{entry["text"]}</div>',
          unsafe_allow_html=True,
        )
    st.markdown("</div>", unsafe_allow_html=True)

  st.markdown('<div class="glass-card">', unsafe_allow_html=True)

  if pending:
    st.markdown(f"### 💬 Question {count + 1} / 5")
    st.info(pending)

    with st.form("answer_form"):
      answer = st.text_input("Votre réponse", placeholder="Saisissez votre réponse…", label_visibility="collapsed")
      send = st.form_submit_button("Envoyer →", type="primary", use_container_width=True)

    if send:
      if not answer.strip():
        st.warning("Veuillez saisir une réponse.")
      else:
        try:
          with st.spinner("Analyse clinique en cours…"):
            result = api_post(
              "/consultation/resume",
              {"thread_id": thread_id, "patient_answer": answer.strip()},
              timeout=180.0,
            )
          st.session_state.consultation = result
          st.session_state.chat_history = rebuild_chat_history(result)
          logger.info(
            "FRONTEND STATE REFRESHED – after answer q=%s summary=%s",
            result.get("question_count"),
            bool(result.get("diagnostic_summary")),
          )
          if should_go_physician(result):
            st.session_state.step = "physician"
            logger.info("FRONTEND REFRESH SUCCESS – after Q5")
            st.success("Les 5 questions sont complétées — passage à la revue médecin.")
            st.rerun()
          st.rerun()
        except httpx.HTTPError as e:
          st.error(f"Erreur : {e}")
          try:
            status = sync_consultation(thread_id, fresh=False)
            if should_go_physician(status):
              st.session_state.step = "physician"
              st.rerun()
          except httpx.HTTPError:
            pass
  else:
    # Après Q5 : pending vide est normal → transition médecin (pas de boucle infinie)
    if count >= 5 or should_go_physician(status):
      if not status.get("diagnostic_summary"):
        try:
          status = sync_consultation(thread_id, fresh=True)
          st.session_state.consultation = status
        except httpx.HTTPError as e:
          st.error(f"Synchronisation : {e}")
          st.stop()
      st.session_state.step = "physician"
      logger.info("FRONTEND REFRESH SUCCESS – Q5 without pending")
      st.rerun()
    sync_key = f"sync_q_{count}"
    if st.session_state.get(sync_key, 0) < 1:
      st.session_state[sync_key] = st.session_state.get(sync_key, 0) + 1
      try:
        status = sync_consultation(thread_id, fresh=True)
        st.session_state.consultation = status
        st.session_state.chat_history = rebuild_chat_history(status)
        if should_go_physician(status):
          st.session_state.step = "physician"
          logger.info("FRONTEND REFRESH SUCCESS – sync recovered physician")
          st.rerun()
        st.rerun()
      except httpx.HTTPError as e:
        st.error(f"Synchronisation impossible : {e}")
    else:
      st.session_state[sync_key] = 0
      st.warning("Question en cours de chargement. Réessayez dans un instant ou actualisez la page.")
      if st.button("↻ Recharger la question"):
        st.session_state[sync_key] = 0
        st.rerun()

  st.markdown("</div>", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════
# STEP 3 – Physician review
# ═══════════════════════════════════════════════════════════════════════════
elif st.session_state.step == "physician":
  thread_id = st.session_state.thread_id
  status = st.session_state.consultation or {}

  if not status.get("diagnostic_summary"):
    try:
      status = sync_consultation(thread_id, fresh=True)
    except httpx.HTTPError as e:
      st.error(f"Impossible de récupérer l'état : {e}")
      st.stop()

  if status.get("final_report"):
    st.session_state.step = "report"
    st.rerun()

  st.markdown(status_badge(status), unsafe_allow_html=True)
  st.subheader("👨‍⚕️ Revue médecin (Human-in-the-Loop)")

  col1, col2 = st.columns(2)
  with col1:
    st.markdown('<div class="glass-card">', unsafe_allow_html=True)
    st.markdown("#### 📊 Synthèse clinique préliminaire")
    st.markdown(status.get("diagnostic_summary") or "_Non disponible_")
    st.markdown("</div>", unsafe_allow_html=True)
  with col2:
    st.markdown('<div class="glass-card">', unsafe_allow_html=True)
    st.markdown("#### 💊 Recommandation intermédiaire")
    st.markdown(status.get("interim_care") or "_Non disponible_")
    st.markdown("</div>", unsafe_allow_html=True)

  if status.get("red_flags"):
    st.error("🚨 Signaux d'alerte : " + " · ".join(status["red_flags"]))

  st.markdown('<div class="glass-card">', unsafe_allow_html=True)
  with st.form("physician_form"):
    treatment = st.text_area(
      "Traitement / instructions du médecin",
      height=120,
      placeholder="Ex. : Surveillance 48 h, paracétamol si fièvre, consultation si aggravation…",
    )
    validate = st.form_submit_button("Valider et générer le rapport →", type="primary", use_container_width=True)

  if validate:
    if not treatment.strip():
      st.warning("Veuillez saisir les instructions du médecin.")
    else:
      try:
        with st.spinner("Génération du rapport final par ReportAgent…"):
          result = api_post(
            "/consultation/resume",
            {"thread_id": thread_id, "physician_treatment": treatment.strip()},
            timeout=180.0,
          )
        st.session_state.consultation = result
        logger.info("FRONTEND STATE REFRESHED – physician validated")
        if result.get("final_report"):
          st.session_state.step = "report"
          st.rerun()
        st.error("Le rapport final n'a pas été généré. Réessayez ou consultez les logs backend.")
      except httpx.HTTPError as e:
        st.error(f"Erreur : {e}")

  st.markdown("</div>", unsafe_allow_html=True)


# ═══════════════════════════════════════════════════════════════════════════
# STEP 4 – Final report
# ═══════════════════════════════════════════════════════════════════════════
elif st.session_state.step == "report":
  thread_id = st.session_state.thread_id

  st.markdown('<span class="badge badge-completed">● Consultation terminée</span>', unsafe_allow_html=True)
  st.subheader("📄 Rapport final")

  try:
    report_data = api_get(f"/consultation/{thread_id}/report")
  except httpx.HTTPError:
    status = sync_consultation(thread_id, fresh=True)
    report_data = {"final_report": status.get("final_report", ""), "disclaimer": DISCLAIMER}

  st.markdown('<div class="glass-card report-box">', unsafe_allow_html=True)
  st.markdown(report_data.get("final_report", "_Rapport indisponible_"))
  st.markdown("</div>", unsafe_allow_html=True)

  st.error(report_data.get("disclaimer", DISCLAIMER))

  pdf_name = f"medigraph_rapport_{thread_id[:8]}.pdf"
  try:
    pdf_response = _http().get(f"/consultation/{thread_id}/report.pdf", timeout=30.0)
    pdf_response.raise_for_status()
    pdf_bytes = pdf_response.content
  except httpx.HTTPError:
    pdf_bytes = None

  c1, c2, c3 = st.columns(3)
  with c1:
    if pdf_bytes:
      st.download_button(
        "📄 Télécharger le rapport PDF",
        data=pdf_bytes,
        file_name=pdf_name,
        mime="application/pdf",
        use_container_width=True,
        type="primary",
      )
    else:
      st.caption("PDF indisponible — vérifiez que le rapport final est généré.")
  with c2:
    st.download_button(
      "⬇️ Télécharger (.md)",
      data=report_data.get("final_report", ""),
      file_name=f"rapport_{thread_id[:8]}.md",
      mime="text/markdown",
      use_container_width=True,
    )
  with c3:
    if st.button("🔄 Nouvelle consultation", use_container_width=True):
      for key in list(st.session_state.keys()):
        del st.session_state[key]
      st.rerun()

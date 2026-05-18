"""
Application Streamlit – Interface patient / médecin
Communique avec le backend FastAPI.
"""

import os

import httpx
import streamlit as st

API_URL = os.getenv("API_URL", "http://127.0.0.1:8000")
DISCLAIMER = "Ce système ne remplace pas une consultation médicale."

st.set_page_config(
  page_title="Orientation Clinique Préliminaire",
  page_icon="🏥",
  layout="wide",
)

st.title("Système Multi-Agents Médical – LangGraph")
st.caption("Orientation clinique préliminaire – **Ne constitue pas un diagnostic médical**")
st.warning(DISCLAIMER)


def api_post(path: str, payload: dict, *, timeout: float = 120.0) -> dict:
  with httpx.Client(timeout=timeout) as client:
    r = client.post(f"{API_URL}{path}", json=payload)
    r.raise_for_status()
    return r.json()


def api_get(path: str, *, timeout: float = 10.0) -> dict:
  with httpx.Client(timeout=timeout) as client:
    r = client.get(f"{API_URL}{path}")
    r.raise_for_status()
    return r.json()


# Initialisation session Streamlit
if "thread_id" not in st.session_state:
  st.session_state.thread_id = None
if "step" not in st.session_state:
  st.session_state.step = "patient_input"
if "consultation" not in st.session_state:
  st.session_state.consultation = {}


# Sidebar navigation
steps = {
  "patient_input": "1. Saisie patient",
  "questions": "2. Questions (5/5)",
  "physician": "3. Revue médecin",
  "report": "4. Rapport final",
}
st.sidebar.title("Navigation")
for key, label in steps.items():
  if st.session_state.step == key:
    st.sidebar.markdown(f"**→ {label}**")
  else:
    st.sidebar.markdown(label)

st.sidebar.divider()
st.sidebar.markdown(f"**API :** `{API_URL}`")
if st.session_state.thread_id:
  st.sidebar.markdown(f"**Session :** `{st.session_state.thread_id[:8]}...`")


# ─── Écran 1 : Saisie patient ───────────────────────────────────────────────
if st.session_state.step == "patient_input":
  st.header("Saisie du patient")
  st.markdown("Décrivez vos symptômes ou le cas clinique à orienter.")

  with st.form("patient_form"):
    case = st.text_area(
      "Description du cas",
      height=150,
      placeholder="Ex : Toux sèche depuis 3 jours, légère fièvre, fatigue...",
    )
    submitted = st.form_submit_button("Démarrer la consultation", type="primary")

  if submitted:
    if len(case.strip()) < 10:
      st.error("Veuillez fournir une description d'au moins 10 caractères.")
    else:
      try:
        session = api_post("/sessions/start", {})
        thread_id = session["thread_id"]
        result = api_post(
          "/consultation/start",
          {"thread_id": thread_id, "patient_case": case.strip()},
        )
        st.session_state.thread_id = thread_id
        st.session_state.consultation = result
        st.session_state.step = "questions"
        st.rerun()
      except httpx.HTTPError as e:
        st.error(f"Erreur API : {e}. Vérifiez que le backend est démarré.")


# ─── Écran 2 : Questions / Réponses ───────────────────────────────────────────
elif st.session_state.step == "questions":
  st.header("Questionnaire patient")
  thread_id = st.session_state.thread_id

  # Utiliser le cache local ; GET uniquement si nécessaire (évite timeout pendant un POST long)
  status = st.session_state.consultation or {}
  if not status.get("pending_question") and not status.get("diagnostic_summary"):
    try:
      status = api_get(f"/consultation/{thread_id}")
      st.session_state.consultation = status
    except httpx.HTTPError as e:
      st.error(f"Impossible de récupérer l'état : {e}")
      st.stop()

  count = status.get("question_count", 0)
  pending = status.get("pending_question")

  # Progression
  progress = min(count, 5) / 5
  st.progress(progress, text=f"Progression : question {min(count + 1, 5)}/5")

  if status.get("diagnostic_summary"):
    st.success("Les 5 questions ont été complétées.")
    st.session_state.step = "physician"
    st.rerun()

  if pending:
    st.subheader(f"Question {count + 1} sur 5")
    st.info(pending)

    with st.form("answer_form"):
      answer = st.text_input("Votre réponse", placeholder="Saisissez votre réponse...")
      send = st.form_submit_button("Envoyer la réponse", type="primary")

    if send and answer.strip():
      with st.spinner("Analyse en cours…"):
        try:
          result = api_post(
            "/consultation/resume",
            {"thread_id": thread_id, "patient_answer": answer.strip()},
            timeout=180.0,
          )
          st.session_state.consultation = result
          if result.get("diagnostic_summary"):
            st.session_state.step = "physician"
          st.rerun()
        except httpx.HTTPError as e:
          st.error(f"Erreur : {e}")
  else:
    st.warning("En attente de la prochaine question...")
    if st.button("Actualiser"):
      st.rerun()


# ─── Écran 3 : Revue médecin ──────────────────────────────────────────────────
elif st.session_state.step == "physician":
  st.header("Revue du médecin (Human-in-the-Loop)")
  thread_id = st.session_state.thread_id

  status = st.session_state.consultation or {}
  if not status.get("diagnostic_summary"):
    try:
      status = api_get(f"/consultation/{thread_id}")
      st.session_state.consultation = status
    except httpx.HTTPError as e:
      st.error(f"Impossible de récupérer l'état : {e}")
      st.stop()

  col1, col2 = st.columns(2)
  with col1:
    st.subheader("Synthèse clinique préliminaire")
    st.markdown(status.get("diagnostic_summary") or "_Non disponible_")
  with col2:
    st.subheader("Recommandation intermédiaire")
    st.markdown(status.get("interim_care") or "_Non disponible_")

  if status.get("red_flags"):
    st.error("Signaux d'alerte détectés : " + ", ".join(status["red_flags"]))

  if status.get("final_report"):
    st.session_state.step = "report"
    st.rerun()

  with st.form("physician_form"):
    treatment = st.text_area(
      "Traitement / instructions du médecin",
      height=120,
      placeholder="Ex : Surveillance 48h, paracétamol si fièvre, consultation si aggravation...",
    )
    validate = st.form_submit_button("Valider et générer le rapport", type="primary")

  if validate and treatment.strip():
    with st.spinner("Génération du rapport final…"):
      try:
        result = api_post(
          "/consultation/resume",
          {"thread_id": thread_id, "physician_treatment": treatment.strip()},
          timeout=180.0,
        )
        st.session_state.consultation = result
        if result.get("final_report"):
          st.session_state.step = "report"
          st.rerun()
        else:
          st.error(
            "Le rapport final n'a pas été généré. Réessayez ou vérifiez les logs du backend."
          )
      except httpx.HTTPError as e:
        st.error(f"Erreur : {e}")


# ─── Écran 4 : Rapport final ──────────────────────────────────────────────────
elif st.session_state.step == "report":
  st.header("Rapport final")
  thread_id = st.session_state.thread_id

  try:
    report_data = api_get(f"/consultation/{thread_id}/report")
  except httpx.HTTPError:
    status = api_get(f"/consultation/{thread_id}")
    report_data = {"final_report": status.get("final_report", ""), "disclaimer": DISCLAIMER}

  st.markdown(report_data.get("final_report", ""))
  st.divider()
  st.error(report_data.get("disclaimer", DISCLAIMER))

  if st.button("Nouvelle consultation"):
    for key in list(st.session_state.keys()):
      del st.session_state[key]
    st.rerun()

  # Export texte
  st.download_button(
    "Télécharger le rapport (.md)",
    data=report_data.get("final_report", ""),
    file_name=f"rapport_{thread_id[:8]}.md",
    mime="text/markdown",
  )

# Projet Multi-Agent Médical (MediGraph AI)

Système multi-agents **LangGraph** pour une orientation clinique préliminaire (TP académique — **ne remplace pas** une consultation médicale).

Repository : [Projet_MultiAgent_Medical](https://github.com/salmahmid/Projet_MultiAgent_Medical.git)

---

## Prérequis

- Python **3.10+**
- Environnement virtuel `.venv`

---

## Installation (une seule fois)

**PowerShell** (à la racine du projet) :

```powershell
cd "C:\Users\HP\Documents\4IADATA\IA Ditribuer\Projet_MultiAgents_Medical"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
```

---

## Exécution du projet (3 terminaux)

### Terminal 1 — Backend FastAPI (obligatoire)

```powershell
cd "C:\Users\HP\Documents\4IADATA\IA Ditribuer\Projet_MultiAgents_Medical"
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = (Get-Location).Path
$env:MCP_SKIP = "true"
python run_backend.py
```

→ API : http://127.0.0.1:8000  
→ Docs : http://127.0.0.1:8000/docs

### Terminal 2 — Interface Streamlit (obligatoire)

```powershell
cd "C:\Users\HP\Documents\4IADATA\IA Ditribuer\Projet_MultiAgents_Medical"
.\.venv\Scripts\Activate.ps1
$env:API_URL = "http://127.0.0.1:8000"
streamlit run frontend/streamlit_app.py
```

→ UI : http://localhost:8501

### Terminal 3 — Serveur MCP (optionnel)

Uniquement si vous voulez des questions enrichies via MCP (sinon templates locaux = **plus rapide**) :

```powershell
cd "C:\Users\HP\Documents\4IADATA\IA Ditribuer\Projet_MultiAgents_Medical"
.\.venv\Scripts\Activate.ps1
python -m mcp_server.server
```

Puis dans `.env` : `MCP_ENABLED=true` et `MCP_SKIP=false`, et **redémarrer le backend**.

---

## Commandes utiles

| Action | Commande |
|--------|----------|
| Tests | `$env:PYTHONPATH=(Get-Location).Path; pytest tests/ -v` |
| Santé API | `curl http://127.0.0.1:8000/health` |
| Docker | `docker-compose up --build` |

---

## Performances

Pour éviter les lenteurs sur « Analyse en cours » :

1. Garder **`MCP_SKIP=true`** (défaut) si le serveur MCP n'est pas lancé.
2. Ne pas activer **`UVICORN_RELOAD`** en démonstration (ralentit chaque requête).
3. Redémarrer le backend après modification du code.

---

## Structure

```
Projet_MultiAgents_Medical/
├── backend/app/       # FastAPI, LangGraph, agents
├── frontend/          # Streamlit
├── mcp_server/        # Serveur MCP optionnel
├── tests/
└── run_backend.py
```

---

## Licence

Usage pédagogique uniquement.

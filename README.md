# Projet MultiAgent Medical

Repository: Projet_MultiAgent_Medical

Lien GitHub:
https://github.com/salmahmid/Projet_MultiAgent_Medical.git

Description
-----------
Ce projet est un travail pratique (TP) simulant un processus d'orientation clinique préliminaire à l'aide d'un système multi-agents (LangGraph). Il s'agit d'un projet académique à but pédagogique — **ce n'est pas** un dispositif médical et ne doit pas être utilisé pour des diagnostics.

Prérequis
---------
- Python 3.10+
- Une virtualenv (recommandé)
- `requirements.txt` contient les dépendances nécessaires

Installation rapide
------------------
```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
pip install -r requirements.txt
```

Démarrage (local)
------------------
Le projet s'exécute en plusieurs processus : serveur MCP, backend (FastAPI) et frontend (Streamlit). Exemple (Windows) :

Terminal 1 — Serveur MCP
```bash
python -m mcp_server.server
```

Terminal 2 — Backend
```bash
.venv\Scripts\activate
$env:PYTHONPATH=(Get-Location)
python run_backend.py
```

Terminal 3 — Frontend
```bash
.venv\Scripts\activate
$env:API_URL="http://127.0.0.1:8000"
streamlit run frontend/streamlit_app.py
```

Structure du projet
-------------------
Arborescence principale :

```
Projet_MultiAgents_Medical/
├── backend/
│   ├── app/
│   │   ├── api.py
│   │   ├── graph.py
   ...
├── mcp_server/
├── frontend/
├── tests/
└── requirements.txt
```

Tests
-----
```bash
set PYTHONPATH=%CD%
pytest tests/ -v
```

Docker
------
```bash
docker-compose up --build
```

Contribuer
---------
1. Forker le dépôt
2. Créer une branche feature
3. Ouvrir une pull request

Licence
-------
Usage pédagogique uniquement. Ne pas utiliser comme dispositif médical.

Contact
-------
Pour toute question : ouvrir une issue ou contacter les auteurs du TP.

"""Lance le serveur FastAPI."""

import os

import uvicorn

if __name__ == "__main__":
  reload = os.getenv("UVICORN_RELOAD", "false").lower() in ("1", "true", "yes")
  uvicorn.run(
    "backend.app.api:app",
    host=os.getenv("API_HOST", "127.0.0.1"),
    port=int(os.getenv("API_PORT", "8000")),
    reload=reload,
  )

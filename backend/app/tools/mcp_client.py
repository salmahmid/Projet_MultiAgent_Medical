"""Client MCP pour intégration d'outils externes dans DiagnosticAgent."""

import json
import os
from typing import Any

import httpx

MCP_SERVER_URL = os.getenv("MCP_SERVER_URL", "http://127.0.0.1:8765")
MCP_TIMEOUT = float(os.getenv("MCP_TIMEOUT", "0.8"))
# Par défaut : templates locaux (rapide). Mettre MCP_ENABLED=true pour le serveur MCP.
MCP_ENABLED = os.getenv("MCP_ENABLED", "").lower() in ("1", "true", "yes")
MCP_SKIP = os.getenv("MCP_SKIP", "true").lower() in ("1", "true", "yes") or not MCP_ENABLED


class MCPClient:
  """Client léger pour appeler le serveur MCP médical."""

  def __init__(self, base_url: str | None = None):
    self.base_url = (base_url or MCP_SERVER_URL).rstrip("/")
    self._http: httpx.Client | None = None

  def _client(self) -> httpx.Client:
    if self._http is None:
      self._http = httpx.Client(timeout=MCP_TIMEOUT)
    return self._http

  def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """Appelle un outil exposé par le serveur MCP."""
    if MCP_SKIP:
      return {"fallback": True, "hints": _fallback_clinical_hints(arguments)}
    try:
      response = self._client().post(
        f"{self.base_url}/tools/{tool_name}",
        json=arguments,
      )
      response.raise_for_status()
      return response.json()
    except httpx.HTTPError as exc:
      return {
        "error": str(exc),
        "fallback": True,
        "hints": _fallback_clinical_hints(arguments),
      }

  def get_clinical_question_hints(self, case_description: str, question_index: int) -> list[str]:
    """Récupère des suggestions de questions via MCP ou fallback local."""
    if MCP_SKIP:
      return _fallback_clinical_hints(
        {"case_description": case_description, "question_index": question_index}
      )
    data = self.call_tool(
      "get_question_hints",
      {"case_description": case_description, "question_index": question_index},
    )
    if data.get("fallback") or "hints" not in data:
      return _fallback_clinical_hints(
        {"case_description": case_description, "question_index": question_index}
      )
    return data.get("hints", [])


def _fallback_clinical_hints(arguments: dict[str, Any]) -> list[str]:
  """Suggestions locales si le serveur MCP est indisponible."""
  index = arguments.get("question_index", 0)
  generic = [
    "Depuis combien de temps ressentez-vous ces symptômes ?",
    "Quelle est l'intensité de vos symptômes sur une échelle de 1 à 10 ?",
    "Avez-vous de la fièvre ou des frissons ?",
    "Prenez-vous actuellement des médicaments ?",
    "Avez-vous des antécédents médicaux pertinents ?",
  ]
  respiratory = [
    "Avez-vous une toux sèche ou grasse ?",
    "Ressentez-vous un essoufflement au repos ou à l'effort ?",
    "Avez-vous des douleurs thoraciques ?",
    "Observez-vous un changement de couleur des expectorations ?",
    "Avez-vous été en contact avec une personne malade récemment ?",
  ]
  case = (arguments.get("case_description") or "").lower()
  pool = respiratory if any(w in case for w in ("toux", "respir", "gorge", "essoufflement")) else generic
  return [pool[min(index, len(pool) - 1)]]


_default_client: MCPClient | None = None


def get_mcp_client() -> MCPClient:
  global _default_client
  if _default_client is None:
    _default_client = MCPClient()
  return _default_client

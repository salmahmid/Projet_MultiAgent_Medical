"""
Serveur MCP médical – expose des outils d'orientation clinique.
Démarrage : python -m mcp_server.server
"""

import json
from http.server import BaseHTTPRequestHandler, HTTPServer

HOST = "127.0.0.1"
PORT = 8765

# Base de hints par type de cas
HINTS_DB = {
  "respiratory": [
    "Avez-vous une toux sèche ou productive ? Depuis combien de jours ?",
    "Ressentez-vous un essoufflement au repos ou à l'effort ?",
    "Avez-vous de la fièvre ? Si oui, quelle température maximale ?",
    "Avez-vous des douleurs thoraciques ou une oppression ?",
    "Êtes-vous à jour de vos vaccinations (grippe, COVID) ?",
  ],
  "benign": [
    "Quels sont vos symptômes principaux aujourd'hui ?",
    "Depuis quand les ressentez-vous ?",
    "Ont-ils évolué (amélioration / stabilité / aggravation) ?",
    "Prenez-vous des médicaments en automédication ?",
    "Avez-vous des allergies connues ?",
  ],
  "default": [
    "Pouvez-vous décrire vos symptômes principaux en détail ?",
    "Depuis combien de temps sont-ils présents ?",
    "Quelle est leur intensité sur une échelle de 1 à 10 ?",
    "Avez-vous d'autres symptômes associés ?",
    "Avez-vous consulté récemment pour un problème similaire ?",
  ],
}


def classify_case(description: str) -> str:
  lower = description.lower()
  if any(w in lower for w in ("toux", "respir", "gorge", "essoufflement", "bronch")):
    return "respiratory"
  if any(w in lower for w in ("léger", "bénin", "fatigue légère", "rhume")):
    return "benign"
  return "default"


def get_question_hints(case_description: str, question_index: int) -> dict:
  category = classify_case(case_description)
  hints = HINTS_DB.get(category, HINTS_DB["default"])
  idx = min(question_index, len(hints) - 1)
  return {
    "hints": [hints[idx]],
    "category": category,
    "question_index": question_index,
    "source": "mcp_medical_server",
  }


class MCPHandler(BaseHTTPRequestHandler):
  def log_message(self, format, *args):  # noqa: A003
    pass

  def _send_json(self, code: int, payload: dict) -> None:
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    self.send_response(code)
    self.send_header("Content-Type", "application/json; charset=utf-8")
    self.send_header("Content-Length", str(len(body)))
    self.end_headers()
    self.wfile.write(body)

  def do_GET(self):  # noqa: N802
    if self.path == "/health":
      self._send_json(200, {"status": "ok", "tools": ["get_question_hints"]})
    else:
      self._send_json(404, {"error": "Not found"})

  def do_POST(self):  # noqa: N802
    if not self.path.startswith("/tools/"):
      self._send_json(404, {"error": "Unknown endpoint"})
      return

    tool_name = self.path.split("/tools/")[-1]
    length = int(self.headers.get("Content-Length", 0))
    raw = self.rfile.read(length).decode("utf-8") if length else "{}"
    try:
      args = json.loads(raw)
    except json.JSONDecodeError:
      self._send_json(400, {"error": "Invalid JSON"})
      return

    if tool_name == "get_question_hints":
      result = get_question_hints(
        args.get("case_description", ""),
        int(args.get("question_index", 0)),
      )
      self._send_json(200, result)
    else:
      self._send_json(404, {"error": f"Tool '{tool_name}' not found"})


def main():
  server = HTTPServer((HOST, PORT), MCPHandler)
  print(f"MCP Medical Server running on http://{HOST}:{PORT}")
  print("Tools: get_question_hints")
  server.serve_forever()


if __name__ == "__main__":
  main()

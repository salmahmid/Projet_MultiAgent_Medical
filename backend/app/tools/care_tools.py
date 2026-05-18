"""Outils de recommandation de soins intermédiaires."""

from langchain_core.tools import tool

SAFE_RECOMMENDATIONS = [
  "Repos et réduction de l'activité physique",
  "Hydratation régulière (eau, tisanes)",
  "Surveillance des symptômes à domicile",
  "Consulter un professionnel de santé en cas d'aggravation",
  "Éviter l'automédication sans avis médical",
]


@tool
def recommend_interim_care(symptoms_summary: str, red_flags: list[str] | None = None) -> str:
  """
  Génère des recommandations intermédiaires sûres (orientation clinique préliminaire).

  Args:
    symptoms_summary: Synthèse des symptômes collectés.
    red_flags: Signaux d'alerte éventuels détectés.

  Returns:
    Recommandations intermédiaires structurées.
  """
  flags = red_flags or []
  lines = ["## Recommandation intermédiaire (orientation clinique préliminaire)", ""]
  for rec in SAFE_RECOMMENDATIONS:
    lines.append(f"- {rec}")

  if flags:
    lines.extend(
      [
        "",
        "### Signaux d'alerte identifiés",
        *[f"- ⚠️ {f}" for f in flags],
        "",
        "**Action prioritaire :** Consulter un professionnel de santé dans les plus brefs délais.",
      ]
    )
  else:
    lines.extend(
      [
        "",
        "Aucun signal d'alerte majeur identifié dans les informations fournies.",
        "Poursuivre la surveillance et consulter si les symptômes persistent ou s'aggravent.",
      ]
    )

  lines.append(f"\n_Contexte analysé : {symptoms_summary[:500]}_")
  return "\n".join(lines)

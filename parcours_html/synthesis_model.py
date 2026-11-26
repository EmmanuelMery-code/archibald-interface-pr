"""Préremplissage du classeur de synthèse avec des modèles (fichiers JSON du dossier ``modeles_synthese``).

Un modèle reprend les informations qui ne se déduisent pas du code Salesforce : documentation, fiches APIHub,
tickets APIM, référents, environnements, dossiers SharePoint, guide de lecture, accès MyAccess.

- Les informations d'une interface sont reprises pour les interfaces dont un code figure dans le modèle ;
  une cellule déjà renseignée n'est jamais écrasée.
- Les informations de la page (boutons d'en-tête, guide, dossiers, accès, notes) ne sont reprises que si le nom
  de la squad du modèle figure dans le titre ou le surtitre de la page.

Aucun modèle trouvé ou aucun code en commun : le classeur est créé sans ces informations.
"""

from __future__ import annotations

import json
from pathlib import Path

from parcours_html.brief import AccessGroup, AccessRight, Brief, DocCard, DocFile, LegendItem
from parcours_html.textutil import fold

MODEL_DIR = Path(__file__).resolve().parents[1] / "modeles_synthese"
INTERFACE_FIELDS = (
    "docs",
    "apihub",
    "swagger",
    "tickets",
    "referent",
    "system",
    "mhint_apim",
    "mhint_env",
    "rec_apim",
    "rec_env",
)


def load_models(directory: Path = MODEL_DIR) -> list[dict]:
    """Tous les modèles lisibles du dossier. Un fichier illisible est ignoré."""

    if not directory.is_dir():
        return []
    models: list[dict] = []
    for path in sorted(directory.glob("*.json")):
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(payload, dict) and isinstance(payload.get("interfaces"), dict):
            payload["_name"] = path.stem
            models.append(payload)
    return models


def apply_models(brief: Brief, models: list[dict] | None = None) -> list[str]:
    """Applique chaque modèle concerné ; retourne le nom de ceux qui ont servi."""

    used: list[str] = []
    for model in load_models() if models is None else models:
        if apply_model(brief, model):
            used.append(str(model.get("_name") or model.get("squad") or "modèle"))
    return used


def apply_model(brief: Brief, model: dict) -> bool:
    known: dict = model.get("interfaces") or {}
    codes = {code for interface in brief.interfaces() for code in interface.codes}
    if not codes & set(known):
        return False
    for interface in brief.interfaces():
        record = next((known[code] for code in interface.codes if code in known), None)
        if record:
            for attr in INTERFACE_FIELDS:
                if not getattr(interface, attr).strip() and str(record.get(attr) or "").strip():
                    setattr(interface, attr, str(record[attr]))
        for code in interface.codes:
            link = str((known.get(code) or {}).get("link") or "").strip()
            if link and not interface.code_links.get(code):
                interface.code_links[code] = link
    if _same_squad(brief, str(model.get("squad") or "")):
        _apply_page(brief, model)
    return True


def _same_squad(brief: Brief, squad: str) -> bool:
    wanted = fold(squad).strip()
    return bool(wanted) and wanted in fold(f"{brief.title} {brief.eyebrow}")


def _apply_page(brief: Brief, model: dict) -> None:
    page: dict = model.get("page") or {}
    if not brief.header_links:
        brief.header_links = [
            DocCard(str(item["title"]), str(item.get("subtitle") or ""), str(item["href"]))
            for item in page.get("header_links") or []
        ]
    if not brief.guide:
        brief.guide = [(str(item["term"]), str(item["text"])) for item in page.get("guide") or []]
    for attr in ("guide_intro", "registry_note", "env_note", "access_note"):
        if not getattr(brief, attr).strip() and str(page.get(attr) or "").strip():
            setattr(brief, attr, str(page[attr]))
    for attr in ("env_heading", "access_heading"):
        if str(page.get(attr) or "").strip():
            setattr(brief, attr, str(page[attr]))
    if not brief.access:
        brief.access = [
            AccessGroup(
                str(group.get("title") or ""),
                [
                    AccessRight(str(right["name"]), str(right.get("usage") or ""), str(right.get("scope") or ""))
                    for right in group.get("rights") or []
                ],
            )
            for group in page.get("access") or []
        ]
    dossiers = model.get("dossiers") or []
    if dossiers:
        brief.docs = [
            DocCard(
                str(item["title"]),
                str(item.get("subtitle") or ""),
                str(item["href"]),
                files=[DocFile(str(f["title"]), str(f.get("kind") or ""), str(f["href"])) for f in item.get("files") or []],
                notes=[str(note) for note in item.get("notes") or []],
                pending=bool(item.get("pending")),
            )
            for item in dossiers
        ]
    known = {item.label.casefold() for item in brief.legend if item.kind == "mark"}
    for mark in page.get("legend_marks") or []:
        label = str(mark.get("label") or "").strip()
        if label and label.casefold() not in known:
            brief.legend.append(LegendItem("mark", "", label, str(mark.get("note") or "")))

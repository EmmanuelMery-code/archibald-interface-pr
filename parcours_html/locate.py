"""Résout les fichiers concrets à lire dans les répertoires choisis."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Sources:
    brief: tuple[Path, ...]
    mappings: tuple[Path, ...]
    openapi_bmc_flux: Path | None
    openapi_bmc_pj: Path | None
    openapi_mhcontext: Path | None
    org_metadata: Path
    org_classes: Path
    org_objects: Path
    org_named: Path
    org_external: Path
    org_remote: Path
    org_omni: Path
    named_ciam: Path | None
    named_apim: Path | None
    named_entra: Path | None
    remote_score: Path | None
    output: Path
    diagram: Path
    object_catalog: Path | None = None
    synthesis_book: Path | None = None


def resolve_sources(
    brief_dir: Path,
    mappings_dir: Path,
    openapi_dir: Path | None,
    org_dir: Path,
    output_dir: Path,
    output_name: str,
    diagram_name: str,
    object_catalog: Path | None = None,
    synthesis_book: Path | None = None,
) -> Sources:
    brief = _brief_files(brief_dir)
    mappings = _mapping_workbooks(mappings_dir)
    specs = _optional_roles(openapi_dir, "*.json", _role_json, ("flux", "pj", "context"))
    org = _org_root(org_dir)
    output = _output_file(output_dir, output_name, "Nom de la page")
    diagram = _output_file(output_dir, diagram_name, "Nom du diagramme")
    if output.resolve() == diagram.resolve():
        raise FileNotFoundError("La page et le diagramme doivent porter des noms différents.")
    named = org / "namedCredentials"
    remote = org / "remoteSiteSettings"
    return Sources(
        brief=brief,
        mappings=mappings,
        openapi_bmc_flux=specs["flux"],
        openapi_bmc_pj=specs["pj"],
        openapi_mhcontext=specs["context"],
        org_metadata=org / "customMetadata",
        org_classes=org / "classes",
        org_objects=org / "objects",
        org_named=named,
        org_external=org / "externalCredentials",
        org_remote=remote,
        org_omni=org / "omniDataTransforms",
        named_ciam=_optional_file(named / "MH_CIAM.namedCredential-meta.xml"),
        named_apim=_optional_file(named / "MH_APIM.namedCredential-meta.xml"),
        named_entra=_optional_file(named / "MH_EntraTokenEndpoint.namedCredential-meta.xml"),
        remote_score=_optional_file(remote / "ExtranetScoreDecisions.remoteSite-meta.xml"),
        output=output,
        diagram=diagram,
        object_catalog=object_catalog,
        synthesis_book=synthesis_book,
    )


def _brief_files(directory: Path) -> tuple[Path, ...]:
    """Tous les fichiers Markdown du dossier, quel que soit leur nom."""

    _require_dir(directory, "Texte")
    found = tuple(path for path in sorted(directory.glob("*.md")) if not path.name.startswith("~$"))
    if not found:
        raise FileNotFoundError(f"Texte : aucun fichier Markdown dans {directory}.")
    return found


def _optional_file(path: Path) -> Path | None:
    """Preuve annexe : l'absence du dossier ou du fichier n'empêche pas la création."""

    return path if path.is_file() else None


def _optional_roles(directory: Path | None, pattern: str, classify, roles: tuple[str, ...]) -> dict[str, Path | None]:
    """Lit un dossier annexe s'il existe. Son absence n'empêche pas la création."""

    resolved: dict[str, Path | None] = {role: None for role in roles}
    if directory is None or not directory.is_dir():
        return resolved
    found: dict[str, list[Path]] = {role: [] for role in roles}
    for path in sorted(directory.glob(pattern)):
        if path.name.startswith("~$"):
            continue
        role = classify(path)
        if role in found:
            found[role].append(path)
    for role, matches in found.items():
        if len(matches) == 1:
            resolved[role] = matches[0]
    return resolved


def _mapping_workbooks(directory: Path) -> tuple[Path, ...]:
    """Tous les classeurs Excel du dossier, structure ou ancien format."""

    _require_dir(directory, "Tableaux")
    books = tuple(path for path in sorted(directory.glob("*.xlsx")) if not path.name.startswith("~$"))
    if not books:
        raise FileNotFoundError(f"Tableaux : aucun classeur Excel dans {directory}.")
    return books


def _role_json(path: Path) -> str | None:
    name = path.name.casefold()
    if "fluxpj" in name or "piecesjointes" in name:
        return "pj"
    if "context" in name or "contexte" in name:
        return "context"
    if "flux" in name:
        return "flux"
    payload = json.loads(path.read_text(encoding="utf-8"))
    paths = {item.casefold() for item in (payload.get("paths") or {})}
    title = str((payload.get("info") or {}).get("title") or "").casefold()
    if "/flux/piecesjointes" in paths:
        return "pj"
    if "/flux/vente" in paths:
        return "flux"
    if "/jeton" in paths or "contexte" in title:
        return "context"
    return None


def _org_root(directory: Path) -> Path:
    _require_dir(directory, "Org Salesforce")
    candidates = (
        directory,
        directory / "force-app" / "main" / "default",
        directory / "retrieve" / "force-app" / "main" / "default",
    )
    for candidate in candidates:
        if (candidate / "customMetadata").is_dir() and (candidate / "classes").is_dir():
            return candidate
    raise FileNotFoundError(
        "Org Salesforce : le dossier choisi ne contient pas customMetadata et classes. "
        "Sélectionnez le dossier force-app/main/default du retrieve."
    )


def _output_file(directory: Path, name: str, label: str) -> Path:
    cleaned = Path(name.strip()).name
    if not cleaned or cleaned in {".", ".."}:
        raise FileNotFoundError(f"{label} : indiquez le nom du fichier HTML à créer.")
    if not cleaned.casefold().endswith(".html"):
        cleaned += ".html"
    if not directory.exists():
        directory.mkdir(parents=True, exist_ok=True)
    if not directory.is_dir():
        raise FileNotFoundError(f"Le répertoire de sortie n'est pas un dossier : {directory}")
    return directory / cleaned


def _require_dir(directory: Path, label: str) -> None:
    if not directory.exists() or not directory.is_dir():
        raise FileNotFoundError(f"{label} : dossier introuvable ({directory}).")

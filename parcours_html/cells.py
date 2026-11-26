"""Format des cellules du registre qui portent des liens : lu par le classeur et par la page.

Une cellule contient une ligne par valeur :

- Documentation : « libellé | adresse » ; la première ligne est le document, les suivantes (par exemple « dossier »)
  sont des liens secondaires.
- APIHub : « chemin | adresse », ou un texte seul (« non concerné », « à définir »).
- Swagger : une adresse.
- Tickets APIM : « SAPI-3483 conso ADFS | adresse » ; le premier mot est le ticket, le reste son usage.
- Référent : le nom, puis l'adresse e-mail (une ligne chacun).
- Système final : le nom, puis un complément facultatif.
- Environnement : la valeur (int, tst, recf, NA, à compléter…), puis « libellé | adresse » pour chaque lien ;
  « Système | valeur | libellé | adresse » quand plusieurs systèmes sont en aval.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

URL_RE = re.compile(r"https?://\S+", re.IGNORECASE)


def _lines(text: str) -> list[str]:
    return [" ".join(line.split()) for line in text.replace("\r\n", "\n").replace("\r", "\n").split("\n") if line.strip()]


def _parts(line: str) -> list[str]:
    return [part.strip() for part in line.split("|")]


def _is_url(value: str) -> bool:
    return URL_RE.fullmatch(value.strip()) is not None


def _check_url(value: str, where: str) -> str:
    text = "%20".join(value.split())
    if not _is_url(text):
        raise ValueError(f"{where} : l'adresse « {value.strip()} » doit commencer par http:// ou https://.")
    return text


def parse_links(text: str, where: str | None = None) -> list[tuple[str, str]]:
    """Lignes « libellé | adresse ». Avec ``where``, une ligne incorrecte lève ValueError ; sinon elle est ignorée."""

    links: list[tuple[str, str]] = []
    for line in _lines(text):
        label, separator, address = line.rpartition("|")
        if not separator:
            label, address = "", line
        try:
            href = _check_url(address, where or "")
        except ValueError:
            if where is not None:
                raise ValueError(f"{where} : « {line} » doit s'écrire « libellé | adresse ».") from None
            continue
        links.append((label.strip(), href))
    return links


@dataclass
class Ticket:
    code: str
    note: str
    href: str


def parse_tickets(text: str, where: str | None = None) -> list[Ticket]:
    tickets: list[Ticket] = []
    for label, href in parse_links(text, where):
        code, _, note = label.partition(" ")
        tickets.append(Ticket(code or "ticket", note.strip(), href))
    return tickets


@dataclass
class Apihub:
    text: str = ""
    path: str = ""
    href: str = ""


def parse_apihub(text: str, where: str | None = None) -> Apihub:
    value = " ".join(text.split())
    if not value:
        return Apihub()
    if "|" in value:
        links = parse_links(value, where)
        if links:
            return Apihub(path=links[0][0], href=links[0][1])
        return Apihub(text=" ".join(value.replace("|", " ").split()))
    return Apihub(text=value)


def parse_referent(text: str) -> tuple[list[str], list[str]]:
    """Noms et adresses e-mail, dans l'ordre des lignes."""

    names: list[str] = []
    mails: list[str] = []
    for line in _lines(text):
        (mails if "@" in line and " " not in line else names).append(line)
    return names, mails


def parse_system(text: str) -> tuple[str, str]:
    lines = _lines(text)
    return (lines[0] if lines else ""), " ".join(lines[1:])


@dataclass
class SystemEnv:
    name: str
    value: str
    label: str = ""
    href: str = ""


@dataclass
class Env:
    value: str = ""
    links: list[tuple[str, str]] = field(default_factory=list)
    systems: list[SystemEnv] = field(default_factory=list)


def parse_env(text: str, where: str | None = None) -> Env:
    env = Env()
    for line in _lines(text):
        parts = _parts(line)
        if len(parts) == 1:
            if env.value:
                if where is not None:
                    raise ValueError(
                        f"{where} : une seule valeur est permise avant les liens ; « {line} » doit s'écrire « libellé | adresse »."
                    )
                continue
            env.value = parts[0]
        elif len(parts) == 2:
            if not _is_url(parts[1]):
                if where is not None:
                    raise ValueError(f"{where} : « {line} » doit s'écrire « libellé | adresse ».")
                continue
            env.links.append((parts[0], _check_url(parts[1], where or "")))
        else:
            name, value = parts[0], parts[1]
            label = parts[2] if len(parts) > 2 else ""
            href = parts[3] if len(parts) > 3 else ""
            if href:
                href = _check_url(href, where or "") if where is not None or _is_url(href) else ""
            env.systems.append(SystemEnv(name, value, label, href))
    return env

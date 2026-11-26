"""Lecture d'une pull request GitHub avec la CLI ``gh``.

La connexion est celle de ``gh`` (navigateur, SSO compris) : GitHub n'accepte plus
l'identifiant et le mot de passe pour son API. Aucun secret n'est saisi ni enregistré
par l'outil.
"""

from __future__ import annotations

from parcours_html.i18n import t
import base64
import json
import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import parse_qsl, quote
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any, Callable

PR_URL_RE = re.compile(r"^https?://([^/\s]+)/([^/\s]+)/([^/\s]+)/pull/(\d+)(?:[/?#].*)?$", re.IGNORECASE)
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)


class GitHubError(Exception):
    """Erreur lisible par l'utilisateur."""


@dataclass(frozen=True)
class PrRef:
    host: str
    owner: str
    repo: str
    number: int

    @property
    def url(self) -> str:
        return f"https://{self.host}/{self.owner}/{self.repo}/pull/{self.number}"

    @property
    def api(self) -> str:
        return f"repos/{self.owner}/{self.repo}"


@dataclass
class PrFile:
    path: str
    status: str
    additions: int
    deletions: int
    patch: str = ""
    previous: str = ""
    content: str = ""  # contenu complet à la tête de la PR (Apex et flows seulement)


@dataclass
class PrCommit:
    sha: str
    message: str
    author: str
    date: str


@dataclass
class PrReview:
    author: str
    state: str
    body: str
    date: str


@dataclass
class PrComment:
    author: str
    body: str
    date: str
    path: str = ""
    line: int = 0


@dataclass
class PrCheck:
    name: str
    status: str
    conclusion: str


@dataclass
class PullRequest:
    ref: PrRef
    title: str
    body: str
    state: str
    draft: bool
    merged: bool
    mergeable_state: str
    author: str
    base: str
    head: str
    created: str
    updated: str
    closed: str
    merged_at: str
    labels: list[str] = field(default_factory=list)
    reviewers: list[str] = field(default_factory=list)
    additions: int = 0
    deletions: int = 0
    changed_files: int = 0
    commit_count: int = 0
    files: list[PrFile] = field(default_factory=list)
    commits: list[PrCommit] = field(default_factory=list)
    reviews: list[PrReview] = field(default_factory=list)
    comments: list[PrComment] = field(default_factory=list)
    checks: list[PrCheck] = field(default_factory=list)
    head_sha: str = ""
    head_repo: str = ""
    content_failures: int = 0


# Une fonction qui lit un chemin d'API et retourne le JSON (liste complète si pagination).
Fetcher = Callable[[PrRef, str, bool], Any]


def parse_pr_urls(text: str) -> tuple[list[PrRef], list[str]]:
    """Lit une adresse par ligne (ou séparées par des espaces ou virgules)."""

    refs: list[PrRef] = []
    errors: list[str] = []
    for token in re.split(r"[\s,;]+", text.strip()):
        if not token:
            continue
        match = PR_URL_RE.match(token)
        if not match:
            errors.append(token)
            continue
        host, owner, repo, number = match.groups()
        ref = PrRef(host.casefold(), owner, repo, int(number))
        if ref not in refs:
            refs.append(ref)
    return refs, errors


# ---------------------------------------------------------------------------
# CLI gh
# ---------------------------------------------------------------------------


def gh_executable() -> str | None:
    return shutil.which("gh")


def _require_gh() -> str:
    exe = gh_executable()
    if exe is None:
        raise GitHubError(t("La CLI GitHub (gh) est introuvable. Installez-la depuis https://cli.github.com puis relancez l'outil."))
    return exe


def _run(args: list[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            args,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            stdin=subprocess.DEVNULL,
            creationflags=NO_WINDOW,
        )
    except subprocess.TimeoutExpired as exc:
        raise GitHubError(t("GitHub ne répond pas (délai dépassé).")) from exc
    except OSError as exc:
        raise GitHubError(f"La CLI gh n'a pas pu être lancée : {exc}") from exc


def explain(stderr: str) -> str:
    text = " ".join(stderr.split())
    folded = text.casefold()
    if "saml" in folded or "sso" in folded:
        return (
            "L'organisation exige une autorisation SSO. Reconnectez-vous avec « Se connecter » et autorisez l'organisation "
            f"dans le navigateur. Détail : {text}"
        )
    if "gh auth login" in folded or "http 401" in folded or "authentication" in folded or "not logged" in folded:
        return t("Vous n'êtes pas connecté à GitHub. Utilisez « Se connecter ».")
    if "http 404" in folded:
        return t("Introuvable. L'adresse est peut-être fausse, ou le dépôt privé n'est pas accessible avec ce compte (vérifiez aussi l'autorisation SSO).")
    if "rate limit" in folded or "http 403" in folded:
        return f"Accès refusé ou limite GitHub atteinte. Détail : {text}"
    return text or t("Erreur GitHub inconnue.")


def current_user(host: str) -> str:
    """Identifiant du compte connecté à ce serveur. Lève GitHubError si aucune session."""

    result = _run([_require_gh(), "api", "--hostname", host, "user", "--jq", ".login"], 30)
    if result.returncode != 0:
        raise GitHubError(explain(result.stderr))
    login = result.stdout.strip()
    if not login:
        raise GitHubError(t("Aucune session GitHub active."))
    return login


def start_login(host: str) -> subprocess.Popen:
    """Ouvre la connexion de gh dans une console : code à saisir et page du navigateur."""

    return subprocess.Popen(
        [_require_gh(), "auth", "login", "--hostname", host, "--web", "--git-protocol", "https"],
        creationflags=NEW_CONSOLE,
    )


def _decode_pages(text: str) -> list:
    """Réunit les tableaux JSON mis bout à bout par ``gh api --paginate``."""

    decoder = json.JSONDecoder()
    items: list = []
    index = 0
    while index < len(text):
        while index < len(text) and text[index].isspace():
            index += 1
        if index >= len(text):
            break
        value, index = decoder.raw_decode(text, index)
        if isinstance(value, list):
            items.extend(value)
        else:
            items.append(value)
    return items


def gh_fetch(ref: PrRef, path: str, paginate: bool) -> Any:
    command = [_require_gh(), "api", "--hostname", ref.host, "--method", "GET"]
    if paginate:
        command.append("--paginate")
    # Les paramètres de requête passent par « -f » : le caractère « & » casserait la ligne de commande du shim gh.cmd.
    base, _, query = path.partition("?")
    for key, value in [("per_page", "100"), *parse_qsl(query)]:
        command += ["-f", f"{key}={value}"]
    command.append(base)
    result = _run(command, 180)
    if result.returncode != 0:
        raise GitHubError(explain(result.stderr or result.stdout))
    text = result.stdout.strip()
    if not text:
        return [] if paginate else {}
    try:
        return _decode_pages(text) if paginate else json.loads(text)
    except json.JSONDecodeError as exc:
        raise GitHubError(t("Réponse GitHub illisible.")) from exc


# ---------------------------------------------------------------------------
# Lecture de la pull request
# ---------------------------------------------------------------------------


def _login(user: object) -> str:
    return str(user.get("login", "")) if isinstance(user, dict) else ""


@dataclass(frozen=True)
class PrSummary:
    number: int
    title: str
    state: str
    author: str
    url: str
    created: str = ""


REPO_URL_RE = re.compile(r"^(?:https?://([^/\s]+)/)?([^/\s]+)/([^/\s#?]+?)(?:\.git)?(?:/.*)?$", re.IGNORECASE)
PR_STATES = {"open": "Ouvertes", "closed": "Fermées", "all": "Toutes"}
MAX_PULL_REQUESTS = 10000
DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y")


def parse_date(text: str) -> date | None:
    """Lit une date saisie (AAAA-MM-JJ ou JJ/MM/AAAA) ; vide : aucune date. Lève ValueError si illisible."""

    value = text.strip()
    if not value:
        return None
    for pattern in DATE_FORMATS:
        try:
            return datetime.strptime(value, pattern).date()
        except ValueError:
            continue
    raise ValueError(f"Date illisible : « {value} ». Utilisez AAAA-MM-JJ ou JJ/MM/AAAA.")


def _created_day(item: dict) -> date | None:
    try:
        return datetime.strptime(str(item.get("created_at") or "")[:10], "%Y-%m-%d").date()
    except ValueError:
        return None


def parse_repo(text: str, default_host: str) -> tuple[str, str, str] | None:
    """Lit « organisation/dépôt » ou une adresse de dépôt ou de pull request ; retourne (serveur, organisation, dépôt)."""

    value = text.strip().strip('"')
    if not value:
        return None
    match = REPO_URL_RE.match(value)
    if not match:
        return None
    host, owner, repo = match.groups()
    return (host or default_host).casefold(), owner, repo


def list_pull_requests(
    host: str,
    owner: str,
    repo: str,
    state: str = "open",
    limit: int = 30,
    fetch: Fetcher = gh_fetch,
    created_after: date | None = None,
    created_before: date | None = None,
    progress: Callable[[int], None] | None = None,
) -> list[PrSummary]:
    """Pull requests d'un dépôt, les plus récemment créées d'abord (``limit`` au maximum).

    ``created_after`` et ``created_before`` sont inclusifs ; on peut en donner une seule ou les deux.
    """

    if state not in PR_STATES:
        state = "open"
    limit = max(1, min(MAX_PULL_REQUESTS, limit))
    if created_after and created_before and created_after > created_before:
        created_after, created_before = created_before, created_after
    ref = PrRef(host, owner, repo, 0)
    found: list[PrSummary] = []
    page = 1
    done = False
    while not done:
        batch = fetch(ref, f"{ref.api}/pulls?state={state}&sort=created&direction=desc&page={page}", False)
        if not isinstance(batch, list) or not batch:
            break
        for item in batch:
            if not isinstance(item, dict) or "number" not in item:
                continue
            day = _created_day(item)
            if day is not None:
                if created_after and day < created_after:
                    done = True  # liste triée du plus récent au plus ancien : plus rien d'utile ensuite
                    break
                if created_before and day > created_before:
                    continue
            number = int(item["number"])
            found.append(
                PrSummary(
                    number,
                    str(item.get("title") or ""),
                    "merged" if item.get("merged_at") else str(item.get("state") or ""),
                    _login(item.get("user")),
                    f"https://{host}/{owner}/{repo}/pull/{number}",
                    str(item.get("created_at") or ""),
                )
            )
            if len(found) >= limit:
                done = True
                break
        if progress:
            progress(len(found))
        if len(batch) < 100:
            break
        page += 1
    return found


CODE_SUFFIXES = (".cls", ".trigger", ".flow-meta.xml")
MAX_CONTENT_FILES = 80
MAX_CONTENT_BYTES = 400_000


def _is_test_name(path: str) -> bool:
    stem = path.rsplit("/", 1)[-1].split(".")[0].casefold()
    return stem.endswith(("test", "tests", "_test")) or stem.startswith("test") or "_test_" in stem


def _decode_content(payload: Any) -> str:
    if not isinstance(payload, dict) or payload.get("encoding") != "base64":
        return ""
    try:
        raw = base64.b64decode(str(payload.get("content") or ""), validate=False)
    except ValueError:
        return ""
    return raw[:MAX_CONTENT_BYTES].decode("utf-8", errors="replace")


def load_contents(pr: PullRequest, fetch: Fetcher) -> None:
    """Lit le contenu complet des classes, triggers et flows (hors tests) : base du diagramme de comportement.

    Un échec sur un fichier n'arrête pas le rapport : le fichier est simplement ignoré.
    """

    wanted = [
        item
        for item in pr.files
        if item.status != "removed" and item.path.endswith(CODE_SUFFIXES) and not _is_test_name(item.path)
    ]
    wanted.sort(key=lambda item: -(item.additions + item.deletions))
    wanted = wanted[:MAX_CONTENT_FILES]
    repos = [pr.ref.api]
    if pr.head_repo and pr.head_repo.casefold() != f"{pr.ref.owner}/{pr.ref.repo}".casefold():
        repos.append(f"repos/{pr.head_repo}")

    def read(item: PrFile) -> bool:
        for repo in repos:
            try:
                payload = fetch(pr.ref, f"{repo}/contents/{quote(item.path, safe='/')}?ref={pr.head_sha}", False)
            except GitHubError:
                continue
            text = _decode_content(payload)
            if text:
                item.content = text
                return True
        return False

    if not wanted:
        return
    with ThreadPoolExecutor(max_workers=6) as pool:
        results = list(pool.map(read, wanted))
    pr.content_failures = results.count(False)


def load_pull_request(ref: PrRef, fetch: Fetcher = gh_fetch) -> PullRequest:
    base = f"{ref.api}/pulls/{ref.number}"
    data = fetch(ref, base, False)
    if not isinstance(data, dict) or "number" not in data:
        raise GitHubError(f"Réponse inattendue pour {ref.url}.")
    pr = PullRequest(
        ref=ref,
        title=str(data.get("title") or ""),
        body=str(data.get("body") or ""),
        state=str(data.get("state") or ""),
        draft=bool(data.get("draft")),
        merged=bool(data.get("merged")),
        mergeable_state=str(data.get("mergeable_state") or ""),
        author=_login(data.get("user")),
        base=str((data.get("base") or {}).get("ref") or ""),
        head=str((data.get("head") or {}).get("ref") or ""),
        created=str(data.get("created_at") or ""),
        updated=str(data.get("updated_at") or ""),
        closed=str(data.get("closed_at") or ""),
        merged_at=str(data.get("merged_at") or ""),
        labels=[str(item.get("name", "")) for item in data.get("labels") or [] if isinstance(item, dict)],
        reviewers=[_login(item) for item in data.get("requested_reviewers") or []],
        additions=int(data.get("additions") or 0),
        deletions=int(data.get("deletions") or 0),
        changed_files=int(data.get("changed_files") or 0),
        commit_count=int(data.get("commits") or 0),
    )
    head_sha = str((data.get("head") or {}).get("sha") or "")
    pr.head_sha = head_sha
    pr.head_repo = str(((data.get("head") or {}).get("repo") or {}).get("full_name") or "")

    for item in fetch(ref, f"{base}/files", True):
        pr.files.append(
            PrFile(
                path=str(item.get("filename", "")),
                status=str(item.get("status", "")),
                additions=int(item.get("additions") or 0),
                deletions=int(item.get("deletions") or 0),
                patch=str(item.get("patch") or ""),
                previous=str(item.get("previous_filename") or ""),
            )
        )
    for item in fetch(ref, f"{base}/commits", True):
        commit = item.get("commit") or {}
        who = _login(item.get("author")) or str((commit.get("author") or {}).get("name") or "")
        pr.commits.append(
            PrCommit(
                sha=str(item.get("sha", ""))[:7],
                message=str(commit.get("message") or ""),
                author=who,
                date=str((commit.get("author") or {}).get("date") or ""),
            )
        )
    for item in fetch(ref, f"{base}/reviews", True):
        pr.reviews.append(
            PrReview(
                author=_login(item.get("user")),
                state=str(item.get("state") or ""),
                body=str(item.get("body") or ""),
                date=str(item.get("submitted_at") or ""),
            )
        )
    for item in fetch(ref, f"{base}/comments", True):
        pr.comments.append(
            PrComment(
                author=_login(item.get("user")),
                body=str(item.get("body") or ""),
                date=str(item.get("created_at") or ""),
                path=str(item.get("path") or ""),
                line=int(item.get("line") or item.get("original_line") or 0),
            )
        )
    for item in fetch(ref, f"{ref.api}/issues/{ref.number}/comments", True):
        pr.comments.append(
            PrComment(author=_login(item.get("user")), body=str(item.get("body") or ""), date=str(item.get("created_at") or ""))
        )
    if head_sha:
        load_contents(pr, fetch)
        try:
            payload = fetch(ref, f"{ref.api}/commits/{head_sha}/check-runs", False)
        except GitHubError:
            payload = {}
        for item in (payload.get("check_runs") or []) if isinstance(payload, dict) else []:
            pr.checks.append(
                PrCheck(str(item.get("name", "")), str(item.get("status", "")), str(item.get("conclusion") or ""))
            )
    return pr

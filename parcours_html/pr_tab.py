"""Onglet « Pull requests » : connexion GitHub (CLI gh) et création d'un rapport HTML par pull request."""

from __future__ import annotations

import json
import os
import queue
import threading
import tkinter as tk
import webbrowser
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from parcours_html.i18n import t
from parcours_html.github_pr import (
    GitHubError,
    PrRef,
    current_user,
    MAX_PULL_REQUESTS,
    PR_STATES,
    PrSummary,
    gh_executable,
    list_pull_requests,
    load_pull_request,
    parse_date,
    parse_pr_urls,
    parse_repo,
    start_login,
)
from parcours_html.pr_analysis import analyze
from parcours_html.pr_page import file_name, render_pr_page

CONFIG_PATH = Path(__file__).resolve().parents[1] / "configuration_pr.json"
DEFAULT_HOST = "github.com"
MUTED = "#5b6b7b"


@dataclass
class _Failure:
    ref: PrRef
    error: str


def _load_settings() -> dict:
    try:
        payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return {}
    return payload if isinstance(payload, dict) else {}


def build_pull_request_tab(root: tk.Tk, notebook: ttk.Notebook) -> ttk.Frame:
    return _PullRequestTab(root, notebook).frame


class _PullRequestTab:
    def __init__(self, root: tk.Tk, notebook: ttk.Notebook) -> None:
        self.root = root
        self.messages: queue.Queue = queue.Queue()
        self.busy = False
        self.reading = False
        self.login_process = None
        settings = _load_settings()

        self.frame = ttk.Frame(notebook, padding=16)
        notebook.add(self.frame, text=t("Pull requests"))
        self.frame.columnconfigure(0, weight=1)
        self.frame.rowconfigure(5, weight=1)

        ttk.Label(self.frame, text=t("Rapports de pull requests"), font=("Segoe UI", 16, "bold")).grid(row=0, column=0, sticky="w")
        ttk.Label(
            self.frame,
            text=t("Se connecte à GitHub, lit chaque pull request et crée un fichier HTML avec ses graphiques (zoom avant et arrière)."),
            wraplength=820,
        ).grid(row=1, column=0, sticky="w", pady=(2, 10))

        login = ttk.LabelFrame(self.frame, text=t("Connexion GitHub"), padding=10)
        login.grid(row=2, column=0, sticky="ew")
        login.columnconfigure(1, weight=1)
        ttk.Label(login, text=t("Serveur")).grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.host = tk.StringVar(value=settings.get("serveur") or DEFAULT_HOST)
        ttk.Entry(login, textvariable=self.host, width=28).grid(row=0, column=1, sticky="w")
        self.login_button = ttk.Button(login, text=t("Se connecter"), command=self._login)
        self.login_button.grid(row=0, column=2, padx=(12, 0))
        ttk.Button(login, text=t("Vérifier la connexion"), command=self._check).grid(row=0, column=3, padx=(8, 0))
        self.status = tk.StringVar(value=t("Connexion non vérifiée."))
        ttk.Label(login, textvariable=self.status, font=("Segoe UI", 10, "bold")).grid(
            row=1, column=0, columnspan=4, sticky="w", pady=(8, 0)
        )
        ttk.Label(
            login,
            text=(
                t("GitHub n'accepte plus l'identifiant et le mot de passe pour ses outils. « Se connecter » ouvre la connexion de la CLI GitHub (gh) : une console affiche un code à saisir dans le navigateur, avec votre compte et son SSO. Aucun mot de passe n'est saisi ni enregistré ici.")
            ),
            wraplength=820,
            foreground=MUTED,
        ).grid(row=2, column=0, columnspan=4, sticky="w", pady=(4, 0))

        ttk.Label(self.frame, text=t("Adresses des pull requests"), font=("Segoe UI", 10, "bold")).grid(
            row=3, column=0, sticky="w", pady=(12, 0)
        )
        urls = ttk.Frame(self.frame)
        urls.grid(row=4, column=0, sticky="ew")
        urls.columnconfigure(0, weight=1)
        reader = ttk.Frame(urls)
        reader.grid(row=0, column=0, sticky="ew", pady=(2, 6))
        reader.columnconfigure(1, weight=1)
        ttk.Label(reader, text=t("Dépôt")).grid(row=0, column=0, sticky="w", padx=(0, 8))
        self.repo = tk.StringVar(value=settings.get("depot") or "")
        ttk.Entry(reader, textvariable=self.repo).grid(row=0, column=1, sticky="ew")
        ttk.Label(reader, text=t("État")).grid(row=0, column=2, padx=(12, 6))
        self.state_names = list(PR_STATES.values())
        self.state = tk.StringVar(value=PR_STATES.get(settings.get("etat"), self.state_names[0]))
        ttk.Combobox(reader, textvariable=self.state, values=self.state_names, state="readonly", width=10).grid(row=0, column=3)
        ttk.Label(reader, text=t("Maximum")).grid(row=0, column=4, padx=(12, 6))
        self.limit = tk.StringVar(value=str(settings.get("maximum") or 30))
        ttk.Spinbox(reader, from_=1, to=MAX_PULL_REQUESTS, textvariable=self.limit, width=7).grid(row=0, column=5)
        self.read_button = ttk.Button(reader, text=t("Lire les PR"), command=self._read)
        self.read_button.grid(row=0, column=6, padx=(12, 0))
        dates = ttk.Frame(reader)
        dates.grid(row=1, column=0, columnspan=7, sticky="w", pady=(6, 0))
        ttk.Label(dates, text=t("Créées après le")).grid(row=0, column=0, padx=(0, 6))
        self.after_date = tk.StringVar(value=settings.get("apres") or "")
        ttk.Entry(dates, textvariable=self.after_date, width=12).grid(row=0, column=1)
        ttk.Label(dates, text=t("et avant le")).grid(row=0, column=2, padx=(12, 6))
        self.before_date = tk.StringVar(value=settings.get("avant") or "")
        ttk.Entry(dates, textvariable=self.before_date, width=12).grid(row=0, column=3)
        ttk.Button(dates, text=t("Effacer les dates"), command=self._clear_dates).grid(row=0, column=4, padx=(12, 0))
        ttk.Label(
            dates,
            text=t("AAAA-MM-JJ ou JJ/MM/AAAA, bornes incluses ; une seule date suffit."),
            foreground=MUTED,
        ).grid(row=0, column=5, padx=(12, 0))
        ttk.Label(
            urls,
            text=(
                t("« Lire les PR » remplit la zone avec les pull requests du dépôt (organisation/depot ou son adresse). Vous pouvez aussi saisir une adresse par ligne, par exemple https://github.com/organisation/depot/pull/2291")
            ),
            foreground=MUTED,
            wraplength=740,
        ).grid(row=1, column=0, sticky="w", pady=(0, 4))
        self.urls = tk.Text(urls, height=5, wrap="none", font=("Consolas", 10))
        self.urls.grid(row=2, column=0, sticky="ew")
        self.urls.insert("1.0", settings.get("urls") or "")

        lower = ttk.Frame(self.frame)
        lower.grid(row=5, column=0, sticky="nsew", pady=(12, 0))
        lower.columnconfigure(0, weight=1)
        lower.rowconfigure(4, weight=1)
        ttk.Label(lower, text=t("Répertoire de sortie"), font=("Segoe UI", 10, "bold")).grid(row=0, column=0, sticky="w")
        line = ttk.Frame(lower)
        line.grid(row=1, column=0, sticky="ew", pady=(2, 6))
        line.columnconfigure(0, weight=1)
        self.output = tk.StringVar(value=settings.get("sortie") or str(Path.home() / "Downloads"))
        ttk.Entry(line, textvariable=self.output).grid(row=0, column=0, sticky="ew")
        ttk.Button(line, text=t("Parcourir"), command=self._browse).grid(row=0, column=1, padx=(8, 0))
        self.open_after = tk.BooleanVar(value=bool(settings.get("ouvrir", True)))
        ttk.Checkbutton(lower, text=t("Ouvrir les fichiers dans le navigateur à la fin"), variable=self.open_after).grid(
            row=2, column=0, sticky="w"
        )
        ttk.Label(lower, text=t("Déroulement"), font=("Segoe UI", 10, "bold")).grid(row=3, column=0, sticky="w", pady=(8, 2))
        log_frame = ttk.Frame(lower)
        log_frame.grid(row=4, column=0, sticky="nsew")
        log_frame.columnconfigure(0, weight=1)
        log_frame.rowconfigure(0, weight=1)
        self.log = tk.Text(log_frame, height=8, wrap="word", state="disabled", font=("Consolas", 9))
        self.log.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(log_frame, orient="vertical", command=self.log.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.log.configure(yscrollcommand=scroll.set)

        actions = ttk.Frame(self.frame)
        actions.grid(row=6, column=0, sticky="ew", pady=(12, 0))
        self.create_button = ttk.Button(actions, text=t("Créer les fichiers HTML"), command=self._create)
        self.create_button.pack(side="right")
        ttk.Button(actions, text=t("Ouvrir le répertoire"), command=self._open_folder).pack(side="right", padx=(0, 8))

        self.root.after(150, self._poll)
        if gh_executable() is None:
            self.status.set(t("La CLI GitHub (gh) est introuvable : installez-la depuis https://cli.github.com"))
        else:
            self.root.after(400, self._check)

    # -- journal et file de messages -------------------------------------------------

    def _write(self, text: str) -> None:
        self.log.configure(state="normal")
        self.log.insert("end", text + "\n")
        self.log.see("end")
        self.log.configure(state="disabled")

    def _poll(self) -> None:
        try:
            while True:
                kind, *payload = self.messages.get_nowait()
                if kind == "log":
                    self._write(payload[0])
                elif kind == "status":
                    self.status.set(payload[0])
                elif kind == "done":
                    self._finish(payload[0], payload[1])
                elif kind == "ask_replace":
                    self._ask_replace(payload[0], payload[1], payload[2])
                elif kind == "prs":
                    self._fill(payload[0], payload[1])
                elif kind == "prs_error":
                    self._read_failed(payload[0])
        except queue.Empty:
            pass
        if self.login_process is not None and self.login_process.poll() is not None:
            self.login_process = None
            self.login_button.state(["!disabled"])
            self._check()
        try:
            self.root.after(150, self._poll)
        except tk.TclError:
            return

    # -- connexion -------------------------------------------------------------------

    def _host(self) -> str:
        return self.host.get().strip().lower().removeprefix("https://").removeprefix("http://").strip("/") or DEFAULT_HOST

    def _check(self) -> None:
        host = self._host()
        self.status.set(t("Vérification de la connexion à {host}…", host=host))

        def work() -> None:
            try:
                login = current_user(host)
                self.messages.put(("status", t("Connecté à {host} en tant que {login}.", host=host, login=login)))
            except GitHubError as exc:
                self.messages.put(("status", t("Non connecté à {host} : {error}", host=host, error=exc)))

        threading.Thread(target=work, daemon=True).start()

    def _login(self) -> None:
        try:
            self.login_process = start_login(self._host())
        except (GitHubError, OSError) as exc:
            messagebox.showerror("Connexion impossible", str(exc), parent=self.root)
            return
        self.login_button.state(["disabled"])
        self.status.set(t("Connexion en cours : suivez les instructions de la console et du navigateur."))

    # -- création --------------------------------------------------------------------

    def _browse(self) -> None:
        current = self.output.get().strip().strip('"')
        chosen = filedialog.askdirectory(
            parent=self.root,
            initialdir=current if current and Path(current).is_dir() else None,
            title=t("Choisir le répertoire de sortie"),
        )
        if chosen:
            self.output.set(chosen)

    def _open_folder(self) -> None:
        folder = Path(self.output.get().strip().strip('"'))
        if not folder.is_dir():
            messagebox.showerror(t("Répertoire introuvable"), t("Le répertoire de sortie n'existe pas encore."), parent=self.root)
            return
        try:
            os.startfile(folder)
        except (AttributeError, OSError) as exc:
            messagebox.showerror(t("Ouverture impossible"), str(exc), parent=self.root)

    # -- lecture de la liste des pull requests ---------------------------------------

    def _state_key(self) -> str:
        names = {label: key for key, label in PR_STATES.items()}
        return names.get(self.state.get(), "open")

    def _limit_value(self) -> int:
        try:
            return max(1, min(MAX_PULL_REQUESTS, int(self.limit.get())))
        except ValueError:
            return 30

    def _clear_dates(self) -> None:
        self.after_date.set("")
        self.before_date.set("")

    def _guess_repo(self) -> str:
        refs, _invalid = parse_pr_urls(self.urls.get("1.0", "end"))
        return f"{refs[0].owner}/{refs[0].repo}" if refs else ""

    def _read(self) -> None:
        if self.reading:
            return
        text = self.repo.get().strip() or self._guess_repo()
        parsed = parse_repo(text, self._host())
        if parsed is None:
            messagebox.showerror(
                t("Dépôt manquant"),
                t("Indiquez le dépôt sous la forme organisation/depot, ou collez l'adresse du dépôt ou d'une de ses pull requests."),
                parent=self.root,
            )
            return
        host, owner, repo = parsed
        self.repo.set(f"{owner}/{repo}")
        if host != self._host():
            self.host.set(host)
        try:
            after = parse_date(self.after_date.get())
            before = parse_date(self.before_date.get())
        except ValueError as exc:
            messagebox.showerror("Date invalide", str(exc), parent=self.root)
            return
        if after and before and after > before:
            after, before = before, after
            self.after_date.set(after.isoformat())
            self.before_date.set(before.isoformat())
        state, limit = self._state_key(), self._limit_value()
        self.limit.set(str(limit))
        self.reading = True
        self.read_button.state(["disabled"])
        period = ""
        if after and before:
            period = t(", créées du {start} au {end}", start=after.isoformat(), end=before.isoformat())
        elif after:
            period = t(", créées à partir du {date}", date=after.isoformat())
        elif before:
            period = t(", créées jusqu'au {date}", date=before.isoformat())
        self._write(
            t(
                "Lecture des pull requests de {repo} ({state}{period}, {limit} au maximum) …",
                repo=f"{host}/{owner}/{repo}",
                state=self.state.get().casefold(),
                period=period,
                limit=limit,
            )
        )

        def progress(count: int) -> None:
            self.messages.put(("log", t("  … {count} pull request(s) retenue(s)", count=count)))

        def work() -> None:
            try:
                found = list_pull_requests(
                    host, owner, repo, state, limit, created_after=after, created_before=before, progress=progress
                )
                self.messages.put(("prs", found, f"{owner}/{repo}"))
            except GitHubError as exc:
                self.messages.put(("prs_error", str(exc)))
            except Exception as exc:  # erreur imprévue : on la montre sans arrêter l'outil
                self.messages.put(("prs_error", t("Erreur inattendue : {error}", error=exc)))

        threading.Thread(target=work, daemon=True).start()

    def _read_failed(self, message: str) -> None:
        self.reading = False
        self.read_button.state(["!disabled"])
        self._write(t("  échec : {error}", error=message))
        messagebox.showerror(t("Lecture impossible"), message, parent=self.root)

    def _fill(self, found: list[PrSummary], repo: str) -> None:
        self.reading = False
        self.read_button.state(["!disabled"])
        if not found:
            self._write(t("  aucune pull request trouvée."))
            messagebox.showinfo(t("Aucune pull request"), t("Aucune pull request ne correspond dans {repo}.", repo=repo), parent=self.root)
            return
        self._write(t("  {count} pull request(s) trouvée(s) :", count=len(found)))
        for item in found[:40]:
            self._write(f"  #{item.number} [{item.state}] {item.created[:10]} {item.title[:80]} ({item.author})")
        if len(found) > 40:
            self._write(t("  … et {count} autre(s), toutes placées dans la zone des adresses.", count=len(found) - 40))
        current = self.urls.get("1.0", "end").strip()
        addition = "\n".join(item.url for item in found)
        if current:
            choice = messagebox.askyesnocancel(
                t("Adresses déjà saisies"),
                t(
                    "{count} pull request(s) trouvée(s).\n\nOui : remplacer les adresses actuelles.\nNon : les ajouter à la suite.\nAnnuler : ne rien changer.",
                    count=len(found),
                ),
                parent=self.root,
            )
            if choice is None:
                self._write(t("  zone des adresses laissée telle quelle."))
                return
            if choice is False:
                known = {line.strip() for line in current.splitlines()}
                addition = "\n".join([current] + [item.url for item in found if item.url not in known])
        self.urls.delete("1.0", "end")
        self.urls.insert("1.0", addition)
        self.messages.put(("status", t("{count} adresse(s) placée(s) dans la zone.", count=len(found))))

    def _save_settings(self) -> None:
        payload = {
            "depot": self.repo.get().strip(),
            "etat": self._state_key(),
            "maximum": self._limit_value(),
            "apres": self.after_date.get().strip(),
            "avant": self.before_date.get().strip(),
            "serveur": self.host.get().strip(),
            "urls": self.urls.get("1.0", "end").strip(),
            "sortie": self.output.get().strip(),
            "ouvrir": bool(self.open_after.get()),
        }
        try:
            CONFIG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        except OSError:
            pass

    def _create(self) -> None:
        if self.busy:
            return
        refs, invalid = parse_pr_urls(self.urls.get("1.0", "end"))
        if invalid:
            messagebox.showerror(
                t("Adresse incorrecte"),
                t("Ces adresses ne sont pas des pull requests (https://serveur/organisation/depot/pull/numéro) :\n\n")
                + "\n".join(invalid[:10]),
                parent=self.root,
            )
            return
        if not refs:
            messagebox.showerror(t("Adresse manquante"), t("Saisissez au moins une adresse de pull request."), parent=self.root)
            return
        raw = self.output.get().strip().strip('"')
        if not raw:
            messagebox.showerror(t("Répertoire manquant"), t("Indiquez le répertoire de sortie."), parent=self.root)
            return
        folder = Path(raw)
        try:
            folder.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            messagebox.showerror(t("Répertoire de sortie"), str(exc), parent=self.root)
            return
        self._save_settings()
        self.busy = True
        self.create_button.state(["disabled"])
        self._write(t("--- {count} pull request(s) ---", count=len(refs)))

        def replace_allowed(name: str, state: dict) -> bool:
            """Demande une seule fois (au premier fichier existant) s'il faut remplacer ; la réponse vaut pour la suite."""

            if state["replace"] is None:
                answer: dict = {}
                ready = threading.Event()
                self.messages.put(("ask_replace", name, answer, ready))
                ready.wait()
                state["replace"] = bool(answer.get("replace"))
            return state["replace"]

        def work() -> None:
            # Chaque page est écrite dès que sa pull request est lue : on n'attend pas la fin de la lecture des suivantes.
            written: list[Path] = []
            failed: list[_Failure] = []
            used: set[str] = set()
            state: dict = {"replace": None}
            for ref in refs:
                self.messages.put(("log", t("Lecture de {url} …", url=ref.url)))
                try:
                    pr = load_pull_request(ref)
                    self.messages.put(
                        (
                            "log",
                            t(
                                "  lue : {files} fichier(s), {commits} commit(s), {comments} commentaire(s)",
                                files=len(pr.files),
                                commits=len(pr.commits),
                                comments=len(pr.comments),
                            ),
                        )
                    )
                    page = render_pr_page(pr, analyze(pr))
                    name = file_name(pr)
                    if name.casefold() in used:
                        name = name.removesuffix(".html") + f"_{ref.repo}.html"
                    used.add(name.casefold())
                    target = folder / name
                    if target.exists() and not replace_allowed(name, state):
                        self.messages.put(("log", t("  conservé : {name}", name=target.name)))
                        continue
                    try:
                        target.write_text(page, encoding="utf-8")
                    except OSError as exc:
                        failed.append(_Failure(ref, t("Écriture impossible : {name} ({error})", name=target.name, error=exc)))
                        self.messages.put(("log", t("  écriture impossible : {name} ({error})", name=target.name, error=exc)))
                        continue
                    written.append(target)
                    self.messages.put(("log", t("  créé : {path}", path=target)))
                except GitHubError as exc:
                    failed.append(_Failure(ref, str(exc)))
                    self.messages.put(("log", t("  échec : {error}", error=exc)))
                except Exception as exc:  # erreur imprévue : on continue avec les autres
                    failed.append(_Failure(ref, t("Erreur inattendue : {error}", error=exc)))
                    self.messages.put(("log", t("  échec : erreur inattendue ({error})", error=exc)))
            self.messages.put(("done", written, failed))

        threading.Thread(target=work, daemon=True).start()

    def _ask_replace(self, name: str, answer: dict, ready: threading.Event) -> None:
        try:
            answer["replace"] = messagebox.askyesno(
                t("Fichier existant"),
                t(
                    "« {name} » existe déjà dans le répertoire de sortie.\n\n"
                    "Oui : remplacer ce fichier et tous les fichiers existants suivants.\n"
                    "Non : conserver tous les fichiers existants.",
                    name=name,
                ),
                parent=self.root,
            )
        finally:
            ready.set()

    def _finish(self, written: list[Path], failed: list[_Failure]) -> None:
        self.busy = False
        self.create_button.state(["!disabled"])
        self.messages.put(("status", t("{written} fichier(s) créé(s), {failed} échec(s).", written=len(written), failed=len(failed))))
        if self.open_after.get():
            for target in written:
                webbrowser.open(target.as_uri())
        if failed:
            messagebox.showwarning(
                t("Création partielle") if written else t("Création impossible"),
                "\n\n".join(f"{item.ref.url}\n{item.error}" for item in failed[:5]),
                parent=self.root,
            )
        elif written:
            messagebox.showinfo(t("Fichiers créés"), "\n".join(str(path) for path in written[:10]), parent=self.root)

"""Écran de choix des répertoires et de lancement de la génération."""

from __future__ import annotations

import json
import os
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from parcours_html.i18n import LANGUAGES, set_language, t
from parcours_html.branding import apply_icon, place_logo
from parcours_html.brief_editor import open_brief_editor
from parcours_html.locate import resolve_sources
from parcours_html.model_graph import read_object_selection
from parcours_html.pr_tab import build_pull_request_tab
from parcours_html.squad_sources import prepare_squad_sources, write_squad_sources
from parcours_html.synthesis_editor import open_synthesis_editor
from parcours_html.workbook_editor import open_workbook_editor

CONFIG_PATH = Path(__file__).resolve().parents[1] / "configuration.json"
LANGUAGE_PATH = CONFIG_PATH.with_name("langue.json")
APP_NAME = "Archibald : Interface, PR documentation"


@dataclass(frozen=True)
class FieldSpec:
    key: str
    title: str
    description: str
    manage: bool = False
    file: bool = False
    book: bool = False


FIELDS = (
    FieldSpec(
        "brief",
        "Texte",
        "Tous les fichiers Markdown du dossier sont lus, quel que soit leur nom.",
        manage=True,
    ),
    FieldSpec(
        "mappings",
        "Tableaux",
        "Tous les classeurs Excel du dossier sont lus : structure et anciens formats.",
        manage=True,
    ),
    FieldSpec(
        "org",
        "Métadonnées",
        "Dossier de métadonnées Salesforce (force-app/main/default) d'où sont lus les objets, les champs et les relations.",
    ),
    FieldSpec(
        "settings",
        "Réglages",
        "Fichier JSON contenant dd_object_squad. Le bouton « Créer les briefs et les structures » écrit, pour chaque squad, un brief dans Texte et un classeur dans Tableaux.",
        file=True,
    ),
    FieldSpec(
        "synthesis_book",
        "Classeur de la synthèse",
        "Facultatif. Classeur Excel qui reprend ce que la page affiche : informations et dossiers, légendes, zones du graphique "
        "et registre, avec une adresse pour rendre chaque code cliquable. S'il est indiqué, « Créer » en applique les valeurs. "
        "Le bouton « Créer le classeur de la synthèse » l'écrit.",
        file=True,
        book=True,
        manage=True,
    ),
    FieldSpec(
        "output",
        "Répertoire de sortie",
        "Dossier dans lequel les fichiers HTML seront créés.",
    ),
)


def _saved_language() -> str:
    try:
        payload = json.loads(LANGUAGE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return "fr"
    code = payload.get("langue") if isinstance(payload, dict) else None
    return code if code in {key for key, _label in LANGUAGES} else "fr"


def _save_language(code: str) -> None:
    try:
        LANGUAGE_PATH.write_text(json.dumps({"langue": code}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass


def choose_language() -> str | None:
    """Premier écran : choix de la langue. Renvoie le code choisi, ou None si la fenêtre est fermée."""
    screen = tk.Tk()
    screen.title(APP_NAME)
    screen.resizable(False, False)
    style = ttk.Style(screen)
    if "vista" in style.theme_names():
        style.theme_use("vista")
    apply_icon(screen)

    codes = [code for code, _label in LANGUAGES]
    chosen: list[str] = []
    frame = ttk.Frame(screen, padding=24)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text=APP_NAME, font=("Segoe UI", 14, "bold")).pack(anchor="w")
    ttk.Label(frame, text="Langue / Language", font=("Segoe UI", 10, "bold")).pack(anchor="w", pady=(18, 4))
    combo = ttk.Combobox(frame, state="readonly", values=[label for _code, label in LANGUAGES], width=28)
    combo.current(codes.index(_saved_language()))
    combo.pack(anchor="w")

    def _continue(_event=None) -> None:
        chosen.append(codes[combo.current()])
        screen.destroy()

    ttk.Button(frame, text="Continuer / Continue", command=_continue).pack(anchor="e", pady=(22, 0))
    screen.bind("<Return>", _continue)
    screen.protocol("WM_DELETE_WINDOW", screen.destroy)
    screen.mainloop()
    return chosen[0] if chosen else None


def launch(defaults: dict[str, str], generate, export_book=None) -> None:
    code = choose_language()
    if code is None:
        return
    set_language(code)
    _save_language(code)
    root = build_window(defaults, generate, export_book)
    root.mainloop()


def _loaded_defaults(defaults: dict[str, str]) -> tuple[dict[str, str], bool, bool, bool]:
    loaded = dict(defaults)
    synthesis = True
    model = True
    all_objects = False
    if not CONFIG_PATH.is_file():
        return loaded, synthesis, model, all_objects
    try:
        payload = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, UnicodeError):
        return loaded, synthesis, model, all_objects
    if not isinstance(payload, dict):
        return loaded, synthesis, model, all_objects
    mapping = {
        "texte": "brief",
        "tableaux": "mappings",
        "metadonnees": "org",
        "reglages": "settings",
        "classeur_synthese": "synthesis_book",
        "repertoire_sortie": "output",
        "page": "filename",
        "diagramme": "diagram",
        "fichier_objets": "objects_file",
    }
    for source, target in mapping.items():
        value = payload.get(source)
        if isinstance(value, str):
            loaded[target] = value
    if isinstance(payload.get("synthese"), bool):
        synthesis = payload["synthese"]
    if isinstance(payload.get("modele"), bool):
        model = payload["modele"]
    if isinstance(payload.get("tous_objets"), bool):
        all_objects = payload["tous_objets"]
    return loaded, synthesis, model, all_objects


def build_window(defaults: dict[str, str], generate, export_book=None) -> tk.Tk:
    defaults, synthesis_checked, model_checked, all_checked = _loaded_defaults(defaults)
    root = tk.Tk()
    root.title(APP_NAME)
    root.minsize(760, 640)
    root.geometry("920x760")
    style = ttk.Style(root)
    if "vista" in style.theme_names():
        style.theme_use("vista")

    apply_icon(root)
    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True)
    place_logo(root, notebook, 64, x=-14, y=3)
    shell = ttk.Frame(notebook, padding=16)
    notebook.add(shell, text=t("Diagrammes"))
    build_pull_request_tab(root, notebook)
    shell.columnconfigure(0, weight=1)
    shell.rowconfigure(1, weight=1)

    header = ttk.Frame(shell)
    header.grid(row=0, column=0, sticky="ew")
    ttk.Label(header, text=t("Création des diagrammes"), font=("Segoe UI", 16, "bold")).pack(anchor="w")
    ttk.Label(
        header,
        text=t("Choisissez les répertoires sources, le dossier de sortie et le nom des fichiers."),
        wraplength=820,
    ).pack(anchor="w", pady=(2, 12))

    canvas = tk.Canvas(shell, highlightthickness=0, borderwidth=0)
    canvas.grid(row=1, column=0, sticky="nsew")
    scroll = ttk.Scrollbar(shell, orient="vertical", command=canvas.yview)
    scroll.grid(row=1, column=1, sticky="ns")
    canvas.configure(yscrollcommand=scroll.set)

    form = ttk.Frame(canvas)
    form.columnconfigure(0, weight=1)
    window_id = canvas.create_window((0, 0), window=form, anchor="nw")

    variables: dict[str, tk.StringVar] = {}
    row = 0
    for spec in FIELDS:
        variable = tk.StringVar(value=defaults.get(spec.key, ""))
        variables[spec.key] = variable
        ttk.Label(form, text=t(spec.title), font=("Segoe UI", 10, "bold")).grid(row=row, column=0, sticky="w")
        ttk.Label(form, text=t(spec.description), wraplength=820, foreground="#5b6b7b").grid(
            row=row + 1, column=0, sticky="w", pady=(0, 4)
        )
        line = ttk.Frame(form)
        line.grid(row=row + 2, column=0, sticky="ew", pady=(0, 12))
        line.columnconfigure(0, weight=1)
        ttk.Entry(line, textvariable=variable).grid(row=0, column=0, sticky="ew")
        browse = _browse_book if spec.book else _browse_file if spec.file else _browse
        ttk.Button(line, text=t("Parcourir"), command=lambda var=variable, action=browse: action(root, var)).grid(
            row=0, column=1, padx=(8, 0)
        )
        if spec.manage:
            command = {"brief": _manage_text, "synthesis_book": _manage_book}.get(spec.key, _manage_tables)
            ttk.Button(
                line,
                text=t("Gérer le fichier"),
                command=lambda var=variable, action=command: action(root, var),
            ).grid(row=0, column=2, padx=(8, 0))
        row += 3

    ttk.Label(form, text=t("Nom de la page"), font=("Segoe UI", 10, "bold")).grid(row=row, column=0, sticky="w")
    ttk.Label(
        form,
        text=t("Nom du fichier HTML de synthèse."),
        wraplength=820,
        foreground="#5b6b7b",
    ).grid(row=row + 1, column=0, sticky="w", pady=(0, 4))
    filename = tk.StringVar(value=defaults.get("filename", "Interface_synthese.html"))
    ttk.Entry(form, textvariable=filename).grid(row=row + 2, column=0, sticky="ew", pady=(0, 12))

    ttk.Label(form, text=t("Nom du diagramme"), font=("Segoe UI", 10, "bold")).grid(
        row=row + 3, column=0, sticky="w"
    )
    ttk.Label(
        form,
        text=t("Nom du fichier HTML qui regroupe les diagrammes, avec un onglet par vue."),
        wraplength=820,
        foreground="#5b6b7b",
    ).grid(row=row + 4, column=0, sticky="w", pady=(0, 4))
    diagram_name = tk.StringVar(
        value=defaults.get("diagram", "diagramme_BDD.html")
    )
    ttk.Entry(form, textvariable=diagram_name).grid(row=row + 5, column=0, sticky="ew", pady=(0, 8))

    def _fit(_event=None) -> None:
        canvas.configure(scrollregion=canvas.bbox("all"))
        canvas.itemconfigure(window_id, width=canvas.winfo_width())

    form.bind("<Configure>", _fit)
    canvas.bind("<Configure>", _fit)

    def _wheel(event) -> None:
        canvas.yview_scroll(int(-event.delta / 120), "units")

    def _wheel_on(_event) -> None:
        canvas.bind_all("<MouseWheel>", _wheel)

    def _wheel_off(_event) -> None:
        canvas.unbind_all("<MouseWheel>")

    canvas.bind("<Enter>", _wheel_on)
    canvas.bind("<Leave>", _wheel_off)
    def _cleanup(event) -> None:
        if event.widget is not root:
            return
        try:
            canvas.unbind_all("<MouseWheel>")
        except tk.TclError:
            return

    root.bind("<Destroy>", _cleanup)

    choices = ttk.Frame(shell)
    choices.grid(row=2, column=0, sticky="ew", pady=(12, 0))
    choices.columnconfigure(0, weight=1)
    create_synthesis = tk.BooleanVar(value=synthesis_checked)
    create_model = tk.BooleanVar(value=model_checked)
    create_all = tk.BooleanVar(value=all_checked)
    objects_file = tk.StringVar(value=defaults.get("objects_file", ""))
    ttk.Checkbutton(
        choices,
        text=t("Création de la synthèse d'interface"),
        variable=create_synthesis,
    ).grid(row=0, column=0, sticky="w")
    ttk.Checkbutton(
        choices,
        text=t("Création du modèle de données"),
        variable=create_model,
    ).grid(row=1, column=0, sticky="w", pady=(4, 0))
    all_button = ttk.Checkbutton(
        choices,
        text=t("Tous les objets"),
        variable=create_all,
    )
    all_button.grid(row=2, column=0, sticky="w", pady=(4, 0))
    ttk.Label(
        choices,
        text=t("Ajoute un dernier onglet au diagramme, avec les objets du fichier JSON."),
        wraplength=820,
        foreground="#5b6b7b",
    ).grid(row=3, column=0, sticky="w")
    file_block = ttk.Frame(choices)
    file_block.columnconfigure(0, weight=1)
    ttk.Label(file_block, text=t("Fichier des objets"), font=("Segoe UI", 10, "bold")).grid(
        row=0, column=0, sticky="w", pady=(8, 0)
    )
    ttk.Label(
        file_block,
        text=t("Fichier JSON de la liste des objets (bdd.json, section dd_object_squad). Obligatoire lorsque la case est cochée."),
        wraplength=820,
        foreground="#5b6b7b",
    ).grid(row=1, column=0, sticky="w", pady=(0, 4))
    file_line = ttk.Frame(file_block)
    file_line.grid(row=2, column=0, sticky="ew")
    file_line.columnconfigure(0, weight=1)
    ttk.Entry(file_line, textvariable=objects_file).grid(row=0, column=0, sticky="ew")
    ttk.Button(file_line, text=t("Parcourir"), command=lambda: _browse_json(root, objects_file)).grid(
        row=0, column=1, padx=(8, 0)
    )

    def _sync_all(*_args) -> None:
        if create_model.get():
            all_button.state(["!disabled"])
        else:
            all_button.state(["disabled"])
        if create_model.get() and create_all.get():
            file_block.grid(row=4, column=0, sticky="ew")
        elif file_block.winfo_manager():
            file_block.grid_remove()

    create_model.trace_add("write", _sync_all)
    create_all.trace_add("write", _sync_all)
    _sync_all()

    actions = ttk.Frame(shell)
    actions.grid(row=3, column=0, sticky="ew", pady=(12, 0))
    ttk.Button(
        actions,
        text=t("Créer les briefs et les structures"),
        command=lambda: _create_squad_sources(
            root,
            variables,
            filename,
            diagram_name,
            create_synthesis,
            create_model,
            create_all,
            objects_file,
        ),
    ).pack(side="left")
    ttk.Button(
        actions,
        text=t("Créer le classeur de la synthèse"),
        command=lambda: _create_synthesis_book(
            root,
            variables,
            filename,
            diagram_name,
            defaults,
            export_book,
            create_synthesis,
            create_model,
            create_all,
            objects_file,
        ),
    ).pack(side="left", padx=(8, 0))
    ttk.Button(
        actions,
        text=t("Créer"),
        command=lambda: _create(
            root,
            variables,
            filename,
            diagram_name,
            defaults,
            generate,
            create_synthesis,
            create_model,
            create_all,
            objects_file,
        ),
    ).pack(side="right")
    ttk.Button(actions, text=t("Annuler"), command=root.destroy).pack(side="right", padx=(0, 8))
    root.bind("<Escape>", lambda _event: root.destroy())
    return root


def _browse_json(root: tk.Tk, variable: tk.StringVar) -> None:
    raw = variable.get().strip().strip('"')
    initial = Path(raw) if raw else None
    kwargs = {
        "parent": root,
        "title": t("Choisir le fichier JSON des objets"),
        "filetypes": ((t("Fichier JSON"), "*.json"), (t("Tous les fichiers"), "*.*")),
    }
    if initial and initial.parent.is_dir():
        kwargs["initialdir"] = str(initial.parent)
    if initial and initial.is_file():
        kwargs["initialfile"] = initial.name
    chosen = filedialog.askopenfilename(**kwargs)
    if chosen:
        variable.set(chosen)


def _browse_book(root: tk.Tk, variable: tk.StringVar) -> None:
    raw = variable.get().strip().strip('"')
    initial = Path(raw) if raw else None
    kwargs = {
        "parent": root,
        "title": t("Choisir le classeur de la synthèse"),
        "filetypes": ((t("Classeur Excel"), "*.xlsx"), (t("Tous les fichiers"), "*.*")),
        "defaultextension": ".xlsx",
        "confirmoverwrite": False,
    }
    if initial and initial.parent.is_dir():
        kwargs["initialdir"] = str(initial.parent)
        kwargs["initialfile"] = initial.name
    chosen = filedialog.asksaveasfilename(**kwargs)
    if chosen:
        variable.set(chosen)


def _browse_file(root: tk.Tk, variable: tk.StringVar) -> None:
    initial = variable.get().strip().strip('"')
    parent = Path(initial).parent if initial else None
    chosen = filedialog.askopenfilename(
        parent=root,
        initialdir=str(parent) if parent is not None and parent.is_dir() else None,
        title=t("Choisir le fichier JSON"),
        filetypes=(("JSON", "*.json"), (t("Tous les fichiers"), "*.*")),
    )
    if chosen:
        variable.set(chosen)


def _browse(root: tk.Tk, variable: tk.StringVar) -> None:
    initial = variable.get().strip()
    chosen = filedialog.askdirectory(
        parent=root,
        initialdir=initial if initial and Path(initial).is_dir() else None,
        title=t("Choisir un répertoire"),
        mustexist=True,
    )
    if chosen:
        variable.set(chosen)


def _existing_directory(raw: str) -> Path | None:
    text = raw.strip().strip('"')
    if not text:
        return None
    path = Path(text)
    return path if path.is_dir() else None


def _manage_text(root: tk.Tk, variable: tk.StringVar) -> None:
    raw = variable.get().strip().strip('"')
    directory = Path(raw) if raw else None
    if directory is None or not directory.is_dir():
        messagebox.showerror(
            t("Dossier manquant"),
            t("Choisissez d'abord un dossier existant avec Parcourir."),
            parent=root,
        )
        return
    open_brief_editor(root, directory)


def _manage_tables(root: tk.Tk, variable: tk.StringVar) -> None:
    raw = variable.get().strip().strip('"')
    directory = Path(raw) if raw else None
    if directory is None or not directory.is_dir():
        messagebox.showerror(
            t("Dossier manquant"),
            t("Choisissez d'abord un dossier existant avec Parcourir."),
            parent=root,
        )
        return
    open_workbook_editor(root, directory)


def _manage_book(root: tk.Tk, variable: tk.StringVar) -> None:
    raw = variable.get().strip().strip('"')
    if not raw or not Path(raw).is_file():
        messagebox.showerror(
            t("Classeur manquant"),
            t("Le classeur n'existe pas encore. Choisissez-le avec Parcourir, ou écrivez-le avec « Créer le classeur de la synthèse »."),
            parent=root,
        )
        return
    open_synthesis_editor(root, Path(raw))


def _create_synthesis_book(
    root: tk.Tk,
    variables: dict[str, tk.StringVar],
    filename: tk.StringVar,
    diagram_name: tk.StringVar,
    defaults: dict[str, str],
    export_book,
    create_synthesis: tk.BooleanVar,
    create_model: tk.BooleanVar,
    create_all: tk.BooleanVar,
    objects_file: tk.StringVar,
) -> None:
    if export_book is None:
        messagebox.showerror(t("Classeur de la synthèse"), t("La création du classeur n'est pas disponible."), parent=root)
        return
    try:
        sources = resolve_sources(
            brief_dir=_directory(variables["brief"].get(), t("Texte")),
            mappings_dir=_directory(variables["mappings"].get(), t("Tableaux")),
            openapi_dir=_existing_directory(defaults.get("openapi", "")),
            org_dir=_directory(variables["org"].get(), t("Métadonnées")),
            output_dir=_directory(variables["output"].get(), t("Répertoire de sortie")),
            output_name=filename.get(),
            diagram_name=diagram_name.get(),
        )
    except (FileNotFoundError, OSError, ValueError) as exc:
        messagebox.showerror(t("Répertoires incomplets"), str(exc), parent=root)
        return
    raw = variables["synthesis_book"].get().strip().strip('"')
    target = Path(raw) if raw else sources.output.with_suffix(".xlsx")
    if target.suffix.casefold() != ".xlsx":
        target = target.with_suffix(".xlsx")
    if target.exists():
        replace = messagebox.askyesno(
            t("Fichier existant"),
            t("Ce classeur existe déjà :\n{target}\n\nLe remplacer ? Les modifications qu'il contient seront perdues.", target=target),
            parent=root,
        )
        if not replace:
            return
    root.configure(cursor="watch")
    root.update_idletasks()
    try:
        interfaces, rows = export_book(sources, target)
    except (Exception, SystemExit) as exc:
        message = exc.code if isinstance(exc, SystemExit) and not isinstance(exc.code, int) else exc
        hint = t("\n\nSi le classeur est ouvert dans Excel, fermez-le puis recommencez.") if isinstance(exc, OSError) else ""
        messagebox.showerror(t("Classeur de la synthèse"), f"{message}{hint}", parent=root)
        return
    finally:
        root.configure(cursor="")
    variables["synthesis_book"].set(str(target))
    config = _save_configuration(
        variables,
        filename,
        diagram_name,
        bool(create_synthesis.get()),
        bool(create_model.get()),
        bool(create_all.get()),
        objects_file,
    )
    opened = messagebox.askyesno(
        t("Classeur créé"),
        t(
            "{target}\n\n{interfaces} interfaces au registre, {rows} lignes pour le graphique.\n\n"
            "Il sera lu à la prochaine création de la page. Les répertoires sont enregistrés dans :\n"
            "{config}\n\nOuvrir le classeur dans Excel ?",
            target=target,
            interfaces=interfaces,
            rows=rows,
            config=config,
        ),
        parent=root,
    )
    if opened:
        try:
            os.startfile(target)
        except (AttributeError, OSError) as exc:
            messagebox.showerror(t("Ouverture impossible"), str(exc), parent=root)


def _create_squad_sources(
    root: tk.Tk,
    variables: dict[str, tk.StringVar],
    filename: tk.StringVar,
    diagram_name: tk.StringVar,
    create_synthesis: tk.BooleanVar,
    create_model: tk.BooleanVar,
    create_all: tk.BooleanVar,
    objects_file: tk.StringVar,
) -> None:
    raw_settings = variables["settings"].get().strip().strip('"')
    if not raw_settings:
        messagebox.showerror(t("Fichier manquant"), t("Réglages : indiquez le fichier JSON."), parent=root)
        return
    try:
        brief_dir = _directory(variables["brief"].get(), t("Texte"))
        mappings_dir = _directory(variables["mappings"].get(), t("Tableaux"))
        org_dir = _directory(variables["org"].get(), t("Métadonnées"))
    except FileNotFoundError as exc:
        messagebox.showerror(t("Répertoires incomplets"), str(exc), parent=root)
        return
    root.configure(cursor="watch")
    root.update_idletasks()
    try:
        drafts = prepare_squad_sources(Path(raw_settings), org_dir, brief_dir, mappings_dir)
    except (FileNotFoundError, OSError, ValueError) as exc:
        messagebox.showerror(t("Fichiers par squad"), str(exc), parent=root)
        return
    finally:
        root.configure(cursor="")
    existing = [path for draft in drafts for path in (draft.brief_path, draft.workbook_path) if path.exists()]
    if existing:
        names = "\n".join(path.name for path in existing[:12])
        extra = "" if len(existing) <= 12 else t("\n… et {count} autres", count=len(existing) - 12)
        replace = messagebox.askyesno(
            t("Fichiers existants"),
            t("Ces fichiers existent déjà :\n{names}{extra}\n\nLes remplacer ?", names=names, extra=extra),
            parent=root,
        )
        if not replace:
            return
    try:
        written = write_squad_sources(drafts)
    except (OSError, ValueError) as exc:
        messagebox.showerror(t("Fichiers par squad"), str(exc), parent=root)
        return
    config = _save_configuration(
        variables,
        filename,
        diagram_name,
        bool(create_synthesis.get()),
        bool(create_model.get()),
        bool(create_all.get()),
        objects_file,
    )
    lines = [
        f"{item.squad} : {item.interface_count} interface{'s' if item.interface_count != 1 else ''}"
        for item in written[:15]
    ]
    extra = "" if len(written) <= 15 else t("\n… et {count} autres squads", count=len(written) - 15)
    total = sum(item.interface_count for item in written)
    messagebox.showinfo(
        t("Fichiers par squad"),
        t("{squads} squads, {total} interfaces.", squads=len(written), total=total)
        + "\n\n"
        + "\n".join(lines)
        + extra
        + t(
            "\n\nBriefs :\n{briefs}\n\nClasseurs :\n{workbooks}\n\n"
            "La création des pages lit tous les fichiers de ces dossiers.\n\n"
            "Les répertoires sont enregistrés dans :\n{config}",
            briefs=brief_dir,
            workbooks=mappings_dir,
            config=config,
        ),
        parent=root,
    )


def _book_path(variables: dict[str, tk.StringVar]) -> Path | None:
    raw = variables["synthesis_book"].get().strip().strip('"')
    return Path(raw) if raw else None


def _directory(raw: str, label: str) -> Path:
    text = raw.strip().strip('"')
    if not text:
        raise FileNotFoundError(t("{label} : indiquez un dossier.", label=label))
    return Path(text)


def _create(
    root: tk.Tk,
    variables: dict[str, tk.StringVar],
    filename: tk.StringVar,
    diagram_name: tk.StringVar,
    defaults: dict[str, str],
    generate,
    create_synthesis: tk.BooleanVar,
    create_model: tk.BooleanVar,
    create_all: tk.BooleanVar,
    objects_file: tk.StringVar,
) -> None:
    synthesis = bool(create_synthesis.get())
    model = bool(create_model.get())
    all_objects = model and bool(create_all.get())
    if not synthesis and not model:
        messagebox.showwarning(
            t("Aucune création"),
            t("Rien n'est fait : aucune case n'est cochée."),
            parent=root,
        )
        return
    catalog: Path | None = None
    if all_objects:
        raw = objects_file.get().strip().strip('"')
        if not raw:
            messagebox.showerror(
                t("Fichier manquant"),
                t("Tous les objets : indiquez le fichier JSON."),
                parent=root,
            )
            return
        catalog = Path(raw)
        try:
            read_object_selection(catalog)
        except ValueError as exc:
            messagebox.showerror(t("Fichier des objets"), str(exc), parent=root)
            return
    try:
        sources = resolve_sources(
            brief_dir=_directory(variables["brief"].get(), t("Texte")),
            mappings_dir=_directory(variables["mappings"].get(), t("Tableaux")),
            openapi_dir=_existing_directory(defaults.get("openapi", "")),
            org_dir=_directory(variables["org"].get(), t("Métadonnées")),
            output_dir=_directory(variables["output"].get(), t("Répertoire de sortie")),
            output_name=filename.get(),
            diagram_name=diagram_name.get(),
            object_catalog=catalog,
            synthesis_book=_book_path(variables) if synthesis else None,
        )
    except (FileNotFoundError, OSError, ValueError) as exc:
        messagebox.showerror(t("Répertoires incomplets"), str(exc), parent=root)
        return
    targets = []
    if synthesis:
        targets.append(sources.output)
    if model:
        targets.append(sources.diagram)
    existing = [path for path in targets if path.exists()]
    if existing:
        listed = "\n".join(str(path) for path in existing)
        replace = messagebox.askyesno(
            t("Fichier existant"),
            t("Ces fichiers existent déjà :\n{listed}\n\nLes remplacer ?", listed=listed),
            parent=root,
        )
        if not replace:
            return
    root.configure(cursor="watch")
    root.update_idletasks()
    try:
        written = generate(sources, synthesis=synthesis, model=model)
    except (Exception, SystemExit) as exc:
        message = exc.code if isinstance(exc, SystemExit) and not isinstance(exc.code, int) else exc
        messagebox.showerror(t("Création impossible"), str(message), parent=root)
        return
    finally:
        root.configure(cursor="")
    if written.page is None and written.diagram is None:
        messagebox.showerror(t("Création impossible"), _generation_message(written), parent=root)
        return
    config = _save_configuration(
        variables, filename, diagram_name, synthesis, model, bool(create_all.get()), objects_file
    )
    text = _generation_message(written) + t("\n\nLes répertoires sont enregistrés dans :\n{config}", config=config)
    if written.page_error or written.diagram_error:
        messagebox.showwarning(t("Création partielle"), text, parent=root)
        return
    messagebox.showinfo(t("Fichiers créés"), text, parent=root)


def _generation_message(written) -> str:
    lines = []
    if written.synthesis:
        if written.page is not None:
            lines.append(t("La page a été créée :\n{path}", path=written.page))
        else:
            lines.append(t("La page n'a pas été créée :\n{error}", error=written.page_error))
    if written.model:
        if written.diagram is not None:
            lines.append(t("Le diagramme a été créé :\n{path}", path=written.diagram))
        else:
            lines.append(t("Le diagramme n'a pas été créé :\n{error}", error=written.diagram_error))
    return "\n\n".join(lines)


def _save_configuration(
    variables: dict[str, tk.StringVar],
    filename: tk.StringVar,
    diagram_name: tk.StringVar,
    synthesis: bool,
    model: bool,
    all_objects: bool,
    objects_file: tk.StringVar,
) -> Path:
    payload = {
        "texte": variables["brief"].get().strip(),
        "tableaux": variables["mappings"].get().strip(),
        "metadonnees": variables["org"].get().strip(),
        "reglages": variables["settings"].get().strip(),
        "classeur_synthese": variables["synthesis_book"].get().strip(),
        "repertoire_sortie": variables["output"].get().strip(),
        "page": filename.get().strip(),
        "diagramme": diagram_name.get().strip(),
        "synthese": synthesis,
        "modele": model,
        "tous_objets": all_objects,
        "fichier_objets": objects_file.get().strip(),
    }
    CONFIG_PATH.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return CONFIG_PATH

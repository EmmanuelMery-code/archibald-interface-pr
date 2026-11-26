"""Écran de gestion du classeur de la synthèse : quatre onglets, sans ouvrir Excel."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk
from typing import Callable

from parcours_html.branding import place_logo
from parcours_html.synthesis_book import (
    ACCESS_GROUP_LABEL,
    DIRECTIONS,
    DOC_LABEL,
    FILE_LABEL,
    GRAPH_HEADERS,
    GUIDE_LABEL,
    HEADER_LABEL,
    NOTE_LABEL,
    RIGHT_LABEL,
    INFO_HEADERS,
    LEGEND_HEADERS,
    LINE_STYLES,
    PILL_STYLES,
    POINT_LABEL,
    REGISTRY_HEADERS,
    SHEET_GRAPH,
    SHEET_INFO,
    SHEET_LEGEND,
    SHEET_REGISTRY,
    STATUSES,
    TYPE_NAMES,
    Tables,
    parse,
    read_book,
    write_book,
)

Choices = dict[int, tuple[tuple[str, ...], bool]]


def open_synthesis_editor(master: tk.Misc, path: Path) -> None:
    try:
        tables = read_book(path)
    except (OSError, ValueError) as exc:
        messagebox.showerror("Lecture impossible", str(exc), parent=master)
        return
    _Editor(master, path, tables)


def _display(value: str) -> str:
    compact = " ".join(value.split())
    return compact if len(compact) <= 90 else compact[:89].rstrip() + "…"


class _Tab:
    """Un onglet : un tableau de lignes de texte modifiées sur place."""

    def __init__(
        self,
        editor: "_Editor",
        notebook: ttk.Notebook,
        title: str,
        headers: tuple[str, ...],
        rows: list[list[str]],
        *,
        help_text: str,
        display: tuple[int, ...],
        readonly: tuple[int, ...] = (),
        multiline: tuple[int, ...] = (),
        adders: tuple[tuple[str, list[str]], ...] = (),
        movable: bool = True,
        restorable: bool = False,
        searchable: bool = False,
        choices: Callable[[list[str]], Choices] | None = None,
        dialog_hint: str = "",
    ) -> None:
        self.editor = editor
        self.title = title
        self.headers = headers
        self.rows = rows
        self.display = display
        self.readonly = readonly
        self.multiline = multiline
        self.choices = choices or (lambda _row: {})
        self.dialog_hint = dialog_hint
        self.query = tk.StringVar()

        frame = ttk.Frame(notebook, padding=12)
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(2, weight=1)
        notebook.add(frame, text=title)
        ttk.Label(frame, text=help_text, wraplength=1040, foreground="#5b6b7b").grid(row=0, column=0, columnspan=2, sticky="w")

        bar = ttk.Frame(frame)
        bar.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(8, 8))
        if len(adders) > 3:
            # Beaucoup de types de lignes : un seul menu plutôt qu'une rangée de boutons.
            menu_button = ttk.Menubutton(bar, text="Ajouter…")
            menu = tk.Menu(menu_button, tearoff=False)
            for label, preset in adders:
                menu.add_command(label=label, command=lambda item=preset: self._add(item))
            menu_button.configure(menu=menu)
            menu_button.pack(side="left", padx=(0, 8))
        else:
            for label, preset in adders:
                ttk.Button(bar, text=label, command=lambda item=preset: self._add(item)).pack(side="left", padx=(0, 8))
        ttk.Button(bar, text="Modifier la ligne", command=self._edit).pack(side="left", padx=(0, 8))
        if restorable:
            ttk.Button(bar, text="Rétablir la valeur calculée", command=self._restore).pack(side="left", padx=(0, 8))
        if adders:
            ttk.Button(bar, text="Retirer la ligne", command=self._remove).pack(side="left", padx=(0, 8))
        if movable:
            ttk.Button(bar, text="Monter", command=lambda: self._move(-1)).pack(side="left", padx=(0, 8))
            ttk.Button(bar, text="Descendre", command=lambda: self._move(1)).pack(side="left", padx=(0, 8))
        if searchable:
            entry = ttk.Entry(bar, textvariable=self.query, width=28)
            entry.pack(side="right")
            ttk.Label(bar, text="Rechercher").pack(side="right", padx=(0, 6))
            self.query.trace_add("write", lambda *_args: self._fill())

        columns = ["line", *[f"c{index}" for index in display]]
        self.tree = ttk.Treeview(frame, columns=columns, show="headings", selectmode="browse")
        self.tree.heading("line", text="Ligne")
        self.tree.column("line", width=52, stretch=False, anchor="e")
        for index in display:
            self.tree.heading(f"c{index}", text=headers[index])
            self.tree.column(f"c{index}", width=max(90, min(260, 9 * len(headers[index]) + 40)), stretch=True, anchor="w")
        y_scroll = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        x_scroll = ttk.Scrollbar(frame, orient="horizontal", command=self.tree.xview)
        self.tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        self.tree.grid(row=2, column=0, sticky="nsew")
        y_scroll.grid(row=2, column=1, sticky="ns")
        x_scroll.grid(row=3, column=0, sticky="ew")
        self.tree.bind("<Double-Button-1>", self._double)
        if adders:
            self.tree.bind("<Delete>", lambda _event: self._remove())
        self._fill()

    def _fill(self, select: int | None = None) -> None:
        self.tree.delete(*self.tree.get_children())
        needle = self.query.get().strip().casefold()
        for index, row in enumerate(self.rows):
            if needle and needle not in " ".join(row).casefold():
                continue
            values = [index + 2, *[_display(row[column] if column < len(row) else "") for column in self.display]]
            self.tree.insert("", "end", iid=str(index), values=values)
        if select is not None and self.tree.exists(str(select)):
            self.tree.selection_set(str(select))
            self.tree.see(str(select))

    def _selected(self) -> int | None:
        picked = self.tree.selection()
        if not picked:
            messagebox.showinfo("Aucune ligne", "Sélectionnez d'abord une ligne.", parent=self.editor.window)
            return None
        return int(picked[0])

    def _double(self, event) -> None:
        if self.tree.identify_region(event.x, event.y) != "cell":
            return
        row_id = self.tree.identify_row(event.y)
        if row_id:
            self.tree.selection_set(row_id)
            self._edit()

    def _ask(self, title: str, row: list[str]) -> list[str] | None:
        padded = row + [""] * (len(self.headers) - len(row))
        return _row_dialog(
            self.editor.window,
            title,
            self.headers,
            padded,
            readonly=self.readonly,
            multiline=self.multiline,
            choices=self.choices(padded),
            hint=self.dialog_hint,
        )

    def _add(self, preset: list[str]) -> None:
        edited = self._ask("Nouvelle ligne", list(preset))
        if edited is None:
            return
        picked = self.tree.selection()
        position = int(picked[0]) + 1 if picked else len(self.rows)
        self.rows.insert(position, edited)
        self.editor.dirty = True
        self._fill(select=position)

    def _edit(self) -> None:
        index = self._selected()
        if index is None:
            return
        edited = self._ask("Modifier la ligne", self.rows[index])
        if edited is None:
            return
        self.rows[index] = edited
        self.editor.dirty = True
        self._fill(select=index)

    def _restore(self) -> None:
        index = self._selected()
        if index is None:
            return
        row = self.rows[index]
        row[2] = row[3]
        self.editor.dirty = True
        self._fill(select=index)

    def _remove(self) -> None:
        index = self._selected()
        if index is None:
            return
        self.rows.pop(index)
        self.editor.dirty = True
        self._fill(select=min(index, len(self.rows) - 1))

    def _move(self, step: int) -> None:
        index = self._selected()
        if index is None:
            return
        target = index + step
        if not 0 <= target < len(self.rows):
            return
        self.rows[index], self.rows[target] = self.rows[target], self.rows[index]
        self.editor.dirty = True
        self._fill(select=target)


class _Editor:
    def __init__(self, master: tk.Misc, path: Path, tables: Tables) -> None:
        self.path = path
        self.tables = tables
        self.dirty = False
        self.window = tk.Toplevel(master)
        self.window.title(f"Gérer le classeur de la synthèse — {path.name}")
        self.window.minsize(900, 560)
        self.window.geometry("1180x720")
        self.window.grab_set()
        self.window.columnconfigure(0, weight=1)
        self.window.rowconfigure(0, weight=1)

        notebook = ttk.Notebook(self.window)
        notebook.grid(row=0, column=0, sticky="nsew", padx=12, pady=(12, 0))
        place_logo(self.window, notebook, 26, x=-6, y=0)
        _Tab(
            self,
            notebook,
            SHEET_INFO,
            INFO_HEADERS,
            tables.info,
            help_text=(
                "Textes de la page (titres, introduction, notes), boutons d'en-tête, guide de lecture, dossiers SharePoint "
                "avec leurs fichiers, accès MyAccess et points ouverts. Une rubrique sans information n'est pas affichée."
            ),
            display=(0, 1, 2, 3, 4),
            readonly=(0,),
            multiline=(1, 2, 4),
            adders=(
                ("Ajouter un dossier", [DOC_LABEL, "", "", "", ""]),
                ("Ajouter un fichier (sous le dossier choisi)", [FILE_LABEL, "", "Word", "", ""]),
                ("Ajouter une note de dossier", [NOTE_LABEL, "", "", "", ""]),
                ("Ajouter un bouton d'en-tête", [HEADER_LABEL, "", "", "", ""]),
                ("Ajouter une rubrique du guide", [GUIDE_LABEL, "", "", "", ""]),
                ("Ajouter une rubrique d'accès", [ACCESS_GROUP_LABEL, "", "", "", ""]),
                ("Ajouter un droit d'accès (sous la rubrique choisie)", [RIGHT_LABEL, "", "", "", ""]),
                ("Ajouter un point ouvert", [POINT_LABEL, "", "", "", ""]),
            ),
            dialog_hint=(
                "Dossier : titre, sous-titre, lien ; Détail « en attente » grise le dossier. Fichier, note : ajoutés au dossier qui les précède "
                "(fichier : titre, type Word / Excel / JSON, lien). Bouton d'en-tête : titre, sous-titre, lien. "
                "Rubrique du guide : terme et texte (une puce par ligne commençant par « - »). Droit d'accès : droit, usage, interfaces "
                "concernées dans Détail. Point ouvert : la valeur seule. Les liens commencent par http:// ou https://."
            ),
        )
        _Tab(
            self,
            notebook,
            SHEET_LEGEND,
            LEGEND_HEADERS,
            tables.legend,
            help_text="Traits, pastilles et repères de la légende. La note sert pour une pastille et pour un repère (style vide).",
            display=(0, 1, 2, 3),
            readonly=(0,),
            multiline=(2,),
            adders=(
                ("Ajouter un trait", ["Trait", "", "", "plein"]),
                ("Ajouter une pastille", ["Pastille", "", "", "vert"]),
                ("Ajouter un repère", ["Repère", "", "", ""]),
            ),
            choices=_legend_choices,
        )
        _Tab(
            self,
            notebook,
            SHEET_GRAPH,
            GRAPH_HEADERS,
            tables.graph,
            help_text=(
                "Zones du schéma. Changez la colonne Valeur : une valeur différente de la valeur calculée est appliquée. "
                "Pour masquer une zone, mettez non à la ligne Affiché."
            ),
            display=(0, 1, 2, 3),
            readonly=(0, 1, 3),
            multiline=(2, 3),
            movable=False,
            restorable=True,
            searchable=True,
            choices=_graph_choices,
            dialog_hint="Une liste prend une valeur par ligne.",
        )
        _Tab(
            self,
            notebook,
            SHEET_REGISTRY,
            REGISTRY_HEADERS,
            tables.registry,
            help_text=(
                "Groupes et interfaces du registre. Chaque code peut recevoir une adresse : le code devient alors cliquable sur la page."
            ),
            display=(0, 2, 3, 4, 5, 6, 10, 11, 12, 14, 15, 16, len(REGISTRY_HEADERS) - 1),
            multiline=(1, 2, 3, 4, 7, 8, 9, *range(11, len(REGISTRY_HEADERS))),
            adders=(
                ("Ajouter une interface", ["", "", "", "", "", "", "", "", "", "", "à confirmer", *[""] * (len(REGISTRY_HEADERS) - 11)]),
                ("Ajouter un groupe", [""] * len(REGISTRY_HEADERS)),
            ),
            choices=_registry_choices,
            dialog_hint=(
                "Groupe vide : même groupe que la ligne précédente. Code : un par ligne. Lien du code : l'adresse (avec un seul code) "
                "ou « CODE adresse » sur chaque ligne. Liens du groupe : « libellé | adresse » par ligne. "
                "Documentation : « libellé | adresse » par ligne. APIHub : « chemin | adresse » ou un texte seul (non concerné, à définir). "
                "Tickets APIM : « SAPI-3483 conso ADFS | adresse » par ligne. Référent : le nom puis l'e-mail, un par ligne. "
                "Système final : le nom, puis un complément. Colonnes mhint et rec : la valeur (INT, TST, NA, à compléter) "
                "puis « libellé | adresse » par ligne, ou « Système | env | libellé | adresse » pour plusieurs systèmes. "
                "Une colonne sans aucune valeur sur tout le registre n'est pas affichée."
            ),
        )

        actions = ttk.Frame(self.window, padding=(12, 8, 12, 12))
        actions.grid(row=1, column=0, sticky="ew")
        ttk.Button(actions, text="Enregistrer", command=self._save).pack(side="right")
        ttk.Button(actions, text="Annuler", command=self._cancel).pack(side="right", padx=(0, 8))
        self.window.bind("<Escape>", self._cancel)
        self.window.protocol("WM_DELETE_WINDOW", self._cancel)

    def _cancel(self, _event=None) -> str:
        if self.dirty and not messagebox.askyesno(
            "Modifications non enregistrées",
            "Fermer sans enregistrer les modifications ?",
            parent=self.window,
        ):
            return "break"
        self.window.destroy()
        return "break"

    def _save(self) -> None:
        try:
            parse(self.tables)
        except ValueError as exc:
            messagebox.showerror("Classeur incomplet", str(exc), parent=self.window)
            return
        try:
            write_book(self.path, self.tables)
        except (OSError, ValueError) as exc:
            messagebox.showerror(
                "Enregistrement impossible",
                f"{exc}\n\nSi le classeur est ouvert dans Excel, fermez-le puis recommencez.",
                parent=self.window,
            )
            return
        self.dirty = False
        messagebox.showinfo("Classeur enregistré", str(self.path), parent=self.window)
        self.window.destroy()


def _legend_choices(row: list[str]) -> Choices:
    kind = row[0].strip().casefold()
    if kind == "repère":
        return {0: (tuple(TYPE_NAMES.values()), True)}
    styles = tuple(LINE_STYLES.values()) if kind == "trait" else tuple(PILL_STYLES.values())
    return {0: (tuple(TYPE_NAMES.values()), True), 3: (styles, True)}


def _graph_choices(row: list[str]) -> Choices:
    return {2: (("oui", "non"), True)} if row[1].strip() == "Affiché" else {}


def _registry_choices(_row: list[str]) -> Choices:
    return {6: (("", *DIRECTIONS), True), 10: (STATUSES, False)}


def _row_dialog(
    master,
    title: str,
    headers: tuple[str, ...],
    row: list[str],
    *,
    readonly: tuple[int, ...],
    multiline: tuple[int, ...],
    choices: Choices,
    hint: str,
) -> list[str] | None:
    dialog = tk.Toplevel(master)
    dialog.title(title)
    dialog.transient(master.winfo_toplevel())
    dialog.grab_set()
    dialog.columnconfigure(0, weight=1)
    dialog.rowconfigure(1, weight=1)
    if hint:
        ttk.Label(dialog, text=hint, wraplength=640, foreground="#5b6b7b").grid(
            row=0, column=0, sticky="w", padx=12, pady=(12, 4)
        )

    # Les champs vivent dans une zone défilante : le registre en compte plus de vingt.
    holder = ttk.Frame(dialog)
    holder.grid(row=1, column=0, sticky="nsew")
    holder.columnconfigure(0, weight=1)
    holder.rowconfigure(0, weight=1)
    canvas = tk.Canvas(holder, highlightthickness=0, borderwidth=0)
    scroll = ttk.Scrollbar(holder, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=scroll.set)
    canvas.grid(row=0, column=0, sticky="nsew")
    scroll.grid(row=0, column=1, sticky="ns")
    form = ttk.Frame(canvas)
    form.columnconfigure(1, weight=1)
    window_id = canvas.create_window((0, 0), window=form, anchor="nw")
    form.bind("<Configure>", lambda _event: canvas.configure(scrollregion=canvas.bbox("all")))
    canvas.bind("<Configure>", lambda event: canvas.itemconfigure(window_id, width=event.width))

    getters: list[Callable[[], str]] = []
    for index, header in enumerate(headers):
        current = row[index]
        ttk.Label(form, text=header, wraplength=190).grid(row=index, column=0, sticky="nw", padx=(12, 8), pady=4)
        if index in readonly:
            ttk.Label(form, text=current or "—", wraplength=520, justify="left").grid(
                row=index, column=1, sticky="w", padx=(0, 12), pady=4
            )
            getters.append(lambda value=current: value)
        elif index in choices:
            values, strict = choices[index]
            variable = tk.StringVar(value=current)
            ttk.Combobox(
                form,
                textvariable=variable,
                values=list(values),
                state="readonly" if strict else "normal",
                width=40,
            ).grid(row=index, column=1, sticky="ew", padx=(0, 12), pady=4)
            getters.append(lambda var=variable: var.get().strip())
        elif index in multiline:
            widget = tk.Text(form, height=3, wrap="word", font=("Segoe UI", 10), width=64)
            widget.insert("1.0", current)
            widget.grid(row=index, column=1, sticky="ew", padx=(0, 12), pady=4)
            getters.append(lambda box=widget: box.get("1.0", "end").strip())
        else:
            variable = tk.StringVar(value=current)
            ttk.Entry(form, textvariable=variable).grid(row=index, column=1, sticky="ew", padx=(0, 12), pady=4)
            getters.append(lambda var=variable: var.get().strip())

    # Hauteur : tout le formulaire s'il tient à l'écran, sinon la zone défile.
    dialog.update_idletasks()
    wanted = form.winfo_reqheight() + 120
    height = min(wanted, max(360, dialog.winfo_screenheight() - 140))
    dialog.geometry(f"760x{height}")

    def wheel(event) -> None:
        if isinstance(event.widget, tk.Text):
            return
        canvas.yview_scroll(-1 * (event.delta // 120), "units")

    dialog.bind("<MouseWheel>", wheel)

    result: list[str] | None = None

    def close(save: bool) -> None:
        nonlocal result
        if save:
            result = [getter() for getter in getters]
        dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.grid(row=2, column=0, sticky="e", padx=12, pady=12)
    ttk.Button(buttons, text="Valider", command=lambda: close(True)).pack(side="right")
    ttk.Button(buttons, text="Annuler", command=lambda: close(False)).pack(side="right", padx=(0, 8))
    dialog.bind("<Escape>", lambda _event: close(False))
    dialog.protocol("WM_DELETE_WINDOW", lambda: close(False))
    dialog.wait_window()
    return result

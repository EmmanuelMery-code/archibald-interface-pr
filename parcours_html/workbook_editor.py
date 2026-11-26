"""Écran de gestion des classeurs Excel, sans manipuler le format du fichier."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from openpyxl import Workbook, load_workbook

from parcours_html.branding import make_logo
from openpyxl.styles import Font

_HELP = {
    "mode d'emploi": "Ce texte reste dans le classeur pour expliquer son contenu. Il n'est pas repris sur la page.",
    "paramètres d'extraction": "Formats du fichier, découpage, nombre de requêtes, navette horaire et lecture seule.",
    "filtres de sélection": "Un critère par ligne. Un libellé qui commence par « Risque de l'opportunity » alimente les risques du schéma.",
    "questions en suspens": "Une question sans réponse reste ouverte. Elle peut aussi signaler la navette horaire ou la lecture seule.",
    "points de service": "La ligne qui commence par Méthode et celle qui commence par URL décrivent les pièces jointes et le flux de vente.",
    "codes de document": "La mention « avis INSEE » quelque part dans cette feuille est reprise sur la page.",
    "familles": "Santé, Prévoyance et Épargne sont affichées lorsque Reprise sur la page vaut oui.",
    "classes apex": "Un nom de classe par ligne. Ces noms sont cherchés dans les métadonnées.",
    "attributs extraits": "Une ligne par donnée extraite : attribut, colonne du fichier, ordre, périmètre, objet et champ.",
    "champs de l'appel unitaire": "Champs renvoyés par l'appel unitaire, avec l'objet et le champ Salesforce correspondants.",
    "champs d'interface": "Champs échangés par chaque interface.",
    "écarts relevés": "Écarts constatés, leur gravité et leur suivi.",
    "présence des champs": "Présence d'un champ selon la famille et la déclinaison.",
    "correspondances par famille": "Correspondance entre une balise source et un champ Salesforce, famille par famille.",
    "appels sortants": "Paramètres des appels sortants : chemin, format, valeurs et objet Salesforce.",
    "transcodifications": "Valeur d'origine et valeur cible, liste par liste.",
}


@dataclass
class _Section:
    sheet_name: str
    kind: str
    headers: list[str]
    rows: list[list[str]] = field(default_factory=list)
    prose: str = ""
    choices: list[tuple[str, ...] | None] = field(default_factory=list)
    body: ttk.Frame | None = None
    widget: tk.Text | None = None
    tree: ttk.Treeview | None = None
    pairs: list[tuple[tk.StringVar, tk.StringVar]] = field(default_factory=list)
    names: list[tk.StringVar] = field(default_factory=list)


def open_workbook_editor(master: tk.Misc, directory: Path) -> None:
    files = _workbook_files(directory)
    if not files:
        _Editor(master, directory, _template())
        return
    try:
        sections = _load_sections(files)
    except (OSError, ValueError) as exc:
        messagebox.showerror("Lecture impossible", str(exc), parent=master)
        return
    _Editor(master, directory, sections)


def _workbook_files(directory: Path) -> tuple[Path, ...]:
    if not directory.is_dir():
        return ()
    return tuple(path for path in sorted(directory.glob("*.xlsx")) if path.is_file() and not path.name.startswith("~$"))


def _template() -> list[_Section]:
    specs = (
        ("Mode d'emploi", "prose", [], "Ce classeur décrit les tableaux lus pour créer les pages.\nChaque section ci-dessous correspond à une feuille."),
        ("Paramètres d'extraction", "fields", ["Indication", "Valeur"], ""),
        ("Filtres de sélection", "table", ["Libellé du critère", "Périmètre couvert", "Objet Salesforce", "Champ Salesforce", "Numéro de requête", "Valeur ou condition", "Commentaire"], ""),
        ("Questions en suspens", "table", ["Numéro", "Sujet", "Question", "Interlocuteur", "Réponse"], ""),
        ("Attributs extraits", "table", ["Section", "Attribut dans le fichier produit", "Nom de la colonne du fichier", "Ordre de la colonne", "Périmètre couvert", "Donnée métier", "Objet Salesforce", "Champ Salesforce"], ""),
        ("Champs de l'appel unitaire", "table", ["Groupe de la réponse", "Champ renvoyé", "Type attendu", "Libellé de l'objet", "Objet Salesforce", "Libellé du champ", "Champ Salesforce", "Type du champ"], ""),
        ("Points de service", "table", ["Élément décrit", "Pièces jointes", "Flux de vente"], ""),
        ("Champs d'interface", "table", ["Interface", "Sens de l'échange", "Feuille d'origine", "Groupe", "Chemin", "Emplacement", "Type", "Contraintes", "Obligatoire", "Description", "Attribut technique"], ""),
        ("Codes de document", "table", ["Enregistrement", "Libellé", "Objet Salesforce", "Type de document", "Risque", "Code transmis"], ""),
        ("Écarts relevés", "table", ["Interface", "Gravité", "Constat", "Suivi", "Détail du suivi", "Localisation"], ""),
        ("Présence des champs", "table", ["Section", "Champ", "Description", "Type ou valeurs", "Famille et déclinaison", "Présence"], ""),
        ("Familles", "table", ["Famille", "Déclinaison", "Reprise sur la page", "Feuille d'origine"], ""),
        ("Correspondances par famille", "table", ["Famille", "Déclinaison", "Reprise sur la page", "Objet Salesforce", "Nom du champ", "Libellé du champ", "Type du champ", "Valeurs possibles", "Type de ligne", "Balise source", "Type de la balise"], ""),
        ("Appels sortants", "table", ["Chemin de l'appel", "Obligatoire", "Type", "Format", "Valeurs énumérées", "Exemple", "Description", "Objet Salesforce"], ""),
        ("Transcodifications", "table", ["Liste", "Valeur d'origine", "Valeur cible"], ""),
        ("Classes Apex", "names", ["Nom de la classe"], ""),
    )
    sections = []
    for name, kind, headers, prose in specs:
        rows: list[list[str]] = []
        if kind == "fields":
            rows = [
                ["Formats du fichier produit", ""],
                ["Découpage du fichier", ""],
                ["Nombre de requêtes enchaînées", ""],
                ["Navette horaire", "non"],
                ["Lecture seule", "non"],
            ]
        elif name == "Points de service":
            rows = [["Méthode", "", ""], ["URL appelée", "", ""]]
        sections.append(_Section(name, kind, headers, rows, prose, _choices(headers, rows)))
    return sections


def _load_sections(files: tuple[Path, ...]) -> list[_Section]:
    grouped: dict[str, _Section] = {}
    order: list[str] = []
    for path in files:
        workbook = load_workbook(path, read_only=True, data_only=False)
        try:
            for name in workbook.sheetnames:
                matrix = _matrix(workbook[name])
                key = name.casefold()
                kind = _kind(name, matrix)
                headers, rows, prose = _split(kind, matrix)
                if key not in grouped:
                    grouped[key] = _Section(name, kind, headers, rows, prose, _choices(headers, rows))
                    order.append(key)
                    continue
                current = grouped[key]
                if kind == "prose" and prose and prose not in current.prose:
                    current.prose = f"{current.prose}\n\n{prose}".strip()
                elif kind == current.kind and headers == current.headers:
                    current.rows.extend(row for row in rows if any(cell.strip() for cell in row))
                    current.choices = _choices(current.headers, current.rows)
                else:
                    alias = f"{name} — {path.stem}"
                    alias_key = alias.casefold()
                    grouped[alias_key] = _Section(alias, kind, headers, rows, prose, _choices(headers, rows))
                    order.append(alias_key)
        finally:
            workbook.close()
    return [grouped[key] for key in order]


def _kind(name: str, matrix: list[list[str]]) -> str:
    folded = name.casefold()
    width = max((len(row) for row in matrix), default=0)
    texts = [row[0] for row in matrix if row and row[0].strip()]
    if "mode d'emploi" in folded:
        return "prose"
    if texts and width <= 1 and sum(len(text) for text in texts) / len(texts) > 80:
        return "prose"
    if "param" in folded and "extraction" in folded and width <= 2:
        return "fields"
    if folded == "classes apex" or (width <= 1 and len(matrix) <= 80):
        return "names"
    return "table"


def _split(kind: str, matrix: list[list[str]]) -> tuple[list[str], list[list[str]], str]:
    if kind == "prose":
        return [], [], "\n".join(row[0] if row else "" for row in matrix).strip()
    if not matrix:
        return [], [], ""
    headers = matrix[0]
    rows = [row[: len(headers)] + [""] * max(0, len(headers) - len(row)) for row in matrix[1:]]
    return headers, rows, ""


def _choices(headers: list[str], rows: list[list[str]]) -> list[tuple[str, ...] | None]:
    found: list[tuple[str, ...] | None] = []
    for index, header in enumerate(headers):
        folded = header.casefold()
        if "reprise" in folded:
            found.append(("oui", "non"))
        else:
            found.append(None)
    return found


def _matrix(worksheet) -> list[list[str]]:
    raw: list[list[str]] = []
    width = 0
    for row in worksheet.iter_rows(values_only=True):
        values = [_text(cell) for cell in row]
        while values and not values[-1]:
            values.pop()
        if any(values):
            width = max(width, len(values))
        raw.append(values)
    while raw and not any(raw[-1]):
        raw.pop()
    for row in raw:
        row.extend([""] * (width - len(row)))
    return raw


def _text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, bool):
        return "oui" if value else "non"
    return str(value).strip() if not isinstance(value, str) else value


def _field_choices(label: str) -> tuple[str, ...] | None:
    folded = label.casefold()
    if "navette" in folded or "lecture" in folded:
        return ("oui", "non")
    return None


def _help(name: str) -> str:
    return _HELP.get(name.casefold(), "Chaque ligne reprend une donnée du classeur. Le titre de chaque colonne décrit son contenu.")


def _display(value: str) -> str:
    compact = " ".join(value.split())
    if len(compact) <= 120:
        return compact
    return compact[:119].rstrip() + "…"


class _Editor:
    def __init__(self, master: tk.Misc, directory: Path, sections: list[_Section]) -> None:
        self.directory = directory
        self.sections = sections
        self.window = tk.Toplevel(master)
        self.window.title("Gérer les tableaux")
        self.window.minsize(920, 640)
        self.window.geometry("1120x780")
        self.window.resizable(True, True)
        self.window.grab_set()
        self.window.columnconfigure(0, weight=1)
        self.window.rowconfigure(1, weight=1)

        header = ttk.Frame(self.window, padding=(16, 8, 16, 0))
        header.grid(row=0, column=0, columnspan=2, sticky="ew")
        ttk.Label(header, text=self.window.title(), font=("Segoe UI", 12, "bold")).pack(side="left", anchor="w")
        mascot = make_logo(header, 40)
        if mascot is not None:
            mascot.pack(side="right")

        self.canvas = tk.Canvas(self.window, highlightthickness=0, borderwidth=0)
        self.canvas.grid(row=1, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(self.window, orient="vertical", command=self.canvas.yview)
        scroll.grid(row=1, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=scroll.set)
        self.form = ttk.Frame(self.canvas, padding=16)
        self.form.columnconfigure(0, weight=1)
        self.window_id = self.canvas.create_window((0, 0), window=self.form, anchor="nw")
        self.form.bind("<Configure>", self._fit)
        self.canvas.bind("<Configure>", self._fit)
        self.window.bind("<MouseWheel>", self._wheel)

        actions = ttk.Frame(self.window, padding=(16, 8, 16, 16))
        actions.grid(row=2, column=0, columnspan=2, sticky="ew")
        ttk.Button(actions, text="Remplacer", command=self._replace).pack(side="right")
        ttk.Button(actions, text="Sauvegarder", command=self._save).pack(side="right", padx=(0, 8))
        ttk.Button(actions, text="Annuler", command=self._cancel).pack(side="right", padx=(0, 8))
        self.window.bind("<Escape>", self._cancel)
        self.window.protocol("WM_DELETE_WINDOW", self._cancel)
        for section in self.sections:
            self._draw_section(section)
        self.window.update_idletasks()
        self._fit()

    def _fit(self, _event=None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self.canvas.itemconfigure(self.window_id, width=self.canvas.winfo_width())

    def _wheel(self, event) -> None:
        self.canvas.yview_scroll(int(-event.delta / 120), "units")

    def _cancel(self, _event=None) -> str:
        self.window.destroy()
        return "break"

    def _draw_section(self, section: _Section) -> None:
        frame = ttk.LabelFrame(self.form, text=section.sheet_name, padding=12)
        frame.grid(sticky="ew", pady=(0, 12))
        frame.columnconfigure(0, weight=1)
        ttk.Label(frame, text=_help(section.sheet_name), wraplength=980, foreground="#5b6b7b").grid(sticky="w", pady=(0, 8))
        section.body = ttk.Frame(frame)
        section.body.grid(sticky="ew")
        section.body.columnconfigure(0, weight=1)
        if section.kind == "prose":
            self._draw_prose(section)
        elif section.kind == "fields":
            self._draw_fields(section)
        elif section.kind == "names":
            self._draw_names(section)
        else:
            self._draw_table(section)

    def _draw_prose(self, section: _Section) -> None:
        widget = tk.Text(section.body, height=6, wrap="word", font=("Segoe UI", 10))
        widget.insert("1.0", section.prose)
        widget.grid(sticky="ew")
        section.widget = widget

    def _draw_fields(self, section: _Section) -> None:
        self._clear_body(section)
        section.pairs = []
        for index, row in enumerate(section.rows):
            label = tk.StringVar(value=row[0] if row else "")
            current = row[1] if len(row) > 1 else ""
            value = tk.StringVar(value=current)
            section.pairs.append((label, value))
            line = ttk.Frame(section.body)
            line.grid(sticky="ew", pady=2)
            line.columnconfigure(1, weight=1)
            line.columnconfigure(3, weight=2)
            ttk.Label(line, text="Indication").grid(row=0, column=0, padx=(0, 4))
            ttk.Entry(line, textvariable=label).grid(row=0, column=1, sticky="ew")
            ttk.Label(line, text="Valeur").grid(row=0, column=2, padx=(8, 4))
            self._value_widget(line, value, current, _field_choices(row[0] if row else "")).grid(
                row=0, column=3, sticky="ew"
            )
            ttk.Button(line, text="Retirer", command=lambda item=index: self._remove_field(section, item)).grid(row=0, column=4, padx=(8, 0))
        ttk.Button(section.body, text="Ajouter un paramètre", command=lambda item=section: self._add_field(item)).grid(sticky="w", pady=(8, 0))

    def _draw_names(self, section: _Section) -> None:
        self._clear_body(section)
        section.names = []
        heading = section.headers[0] if section.headers else "Nom"
        for index, row in enumerate(section.rows):
            variable = tk.StringVar(value=row[0] if row else "")
            section.names.append(variable)
            line = ttk.Frame(section.body)
            line.grid(sticky="ew", pady=2)
            line.columnconfigure(1, weight=1)
            ttk.Label(line, text=heading).grid(row=0, column=0, padx=(0, 8))
            ttk.Entry(line, textvariable=variable).grid(row=0, column=1, sticky="ew")
            ttk.Button(line, text="Retirer", command=lambda item=index: self._remove_name(section, item)).grid(row=0, column=2, padx=(8, 0))
        ttk.Button(section.body, text="Ajouter une ligne", command=lambda item=section: self._add_name(item)).grid(sticky="w", pady=(8, 0))

    def _draw_table(self, section: _Section) -> None:
        columns = [f"c{index}" for index in range(max(1, len(section.headers)))]
        tree = ttk.Treeview(section.body, columns=columns, show="headings", height=min(8, max(3, len(section.rows) or 3)))
        for index, header in enumerate(section.headers or ["Colonne"]):
            tree.heading(columns[index], text=header or f"Colonne {index + 1}")
            tree.column(columns[index], width=max(110, min(220, 8 * len(header or "Colonne"))), stretch=True, anchor="w")
        y_scroll = ttk.Scrollbar(section.body, orient="vertical", command=tree.yview)
        x_scroll = ttk.Scrollbar(section.body, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        tree.grid(row=0, column=0, sticky="ew")
        y_scroll.grid(row=0, column=1, sticky="ns")
        x_scroll.grid(row=1, column=0, sticky="ew")
        section.body.columnconfigure(0, weight=1)
        self._fill_tree(section, tree)
        tree.bind("<Double-Button-1>", lambda event, item=section: self._edit_table(item, event))
        section.tree = tree
        buttons = ttk.Frame(section.body)
        buttons.grid(row=2, column=0, sticky="w", pady=(8, 0))
        ttk.Button(buttons, text="Ajouter une ligne", command=lambda item=section: self._add_row(item)).pack(side="left")
        ttk.Button(buttons, text="Modifier la ligne", command=lambda item=section: self._edit_table(item)).pack(side="left", padx=(8, 0))
        ttk.Button(buttons, text="Retirer la ligne", command=lambda item=section: self._remove_row(item)).pack(side="left", padx=(8, 0))

    def _fill_tree(self, section: _Section, tree: ttk.Treeview) -> None:
        tree.delete(*tree.get_children())
        width = max(1, len(section.headers))
        for index, row in enumerate(section.rows):
            padded = row + [""] * (width - len(row))
            tree.insert("", "end", iid=str(index), values=[_display(cell) for cell in padded[:width]])

    def _value_widget(self, parent, variable: tk.StringVar, current: str, choices: tuple[str, ...] | None):
        if not choices:
            return ttk.Entry(parent, textvariable=variable)
        values = list(choices)
        if current.strip() and current.strip().casefold() not in {item.casefold() for item in values}:
            values.insert(0, current.strip())
        return ttk.Combobox(parent, textvariable=variable, values=values, state="readonly")

    def _clear_body(self, section: _Section) -> None:
        if section.body is None:
            return
        for child in section.body.winfo_children():
            child.destroy()

    def _remember_fields(self, section: _Section) -> None:
        section.rows = [[label.get(), value.get()] for label, value in section.pairs]

    def _remember_names(self, section: _Section) -> None:
        section.rows = [[variable.get()] for variable in section.names]

    def _add_field(self, section: _Section) -> None:
        self._remember_fields(section)
        section.rows.append(["", ""])
        self._draw_fields(section)

    def _remove_field(self, section: _Section, index: int) -> None:
        self._remember_fields(section)
        section.rows.pop(index)
        if not section.rows:
            section.rows.append(["", ""])
        self._draw_fields(section)

    def _add_name(self, section: _Section) -> None:
        self._remember_names(section)
        section.rows.append([""])
        self._draw_names(section)

    def _remove_name(self, section: _Section, index: int) -> None:
        self._remember_names(section)
        section.rows.pop(index)
        if not section.rows:
            section.rows.append([""])
        self._draw_names(section)

    def _add_row(self, section: _Section) -> None:
        blank = [""] * max(1, len(section.headers))
        edited = _edit_row(self.window, "Nouvelle ligne", section.headers, blank, section.choices)
        if edited is None:
            return
        section.rows.append(edited)
        if section.tree is not None:
            self._fill_tree(section, section.tree)

    def _edit_table(self, section: _Section, event=None) -> None:
        if section.tree is None:
            return
        if event is not None:
            if section.tree.identify_region(event.x, event.y) not in {"cell", "tree"}:
                return
            row_id = section.tree.identify_row(event.y)
            if not row_id:
                return
            section.tree.selection_set(row_id)
        selected = section.tree.selection()
        if not selected:
            messagebox.showinfo("Aucune ligne", "Sélectionnez d'abord une ligne.", parent=self.window)
            return
        index = int(selected[0])
        edited = _edit_row(self.window, "Modifier la ligne", section.headers, section.rows[index], section.choices)
        if edited is None:
            return
        section.rows[index] = edited
        self._fill_tree(section, section.tree)
        if section.tree.exists(str(index)):
            section.tree.selection_set(str(index))

    def _remove_row(self, section: _Section) -> None:
        if section.tree is None:
            return
        selected = section.tree.selection()
        if not selected:
            messagebox.showinfo("Aucune ligne", "Sélectionnez d'abord une ligne.", parent=self.window)
            return
        section.rows.pop(int(selected[0]))
        self._fill_tree(section, section.tree)

    def _collect(self) -> None:
        for section in self.sections:
            if section.kind == "prose" and section.widget is not None:
                section.prose = section.widget.get("1.0", "end").strip()
            elif section.kind == "fields":
                self._remember_fields(section)
            elif section.kind == "names":
                self._remember_names(section)

    def _save(self) -> None:
        self._write(replace=False)

    def _replace(self) -> None:
        confirmed = messagebox.askyesno(
            "Remplacer les fichiers",
            "Les classeurs Excel de ce dossier seront supprimés, puis le tableau sera enregistré dans un nouveau fichier.",
            parent=self.window,
        )
        if confirmed:
            self._write(replace=True)

    def _write(self, *, replace: bool) -> None:
        self._collect()
        suggested = "tableaux.xlsx"
        existing = [path for path in self.directory.glob("*.xlsx") if not path.name.startswith("~$")]
        if not replace and len(existing) == 1:
            suggested = existing[0].name
        chosen = filedialog.asksaveasfilename(
            parent=self.window,
            title="Nouveau classeur" if replace else "Sauvegarder les tableaux",
            initialdir=str(self.directory),
            initialfile=suggested,
            defaultextension=".xlsx",
            filetypes=[("Classeur Excel", "*.xlsx")],
        )
        if not chosen:
            return
        name = Path(chosen).name
        if not name.lower().endswith(".xlsx"):
            name += ".xlsx"
        target = self.directory / name
        if not replace and target.exists():
            overwrite = messagebox.askyesno(
                "Fichier déjà présent",
                f"{name} existe déjà. Voulez-vous le remplacer ?",
                parent=self.window,
            )
            if not overwrite:
                return
        _write_workbook(target, self.sections)
        kept = []
        if replace:
            for path in self.directory.glob("*.xlsx"):
                if path.name.startswith("~$") or path.resolve() == target.resolve():
                    continue
                path.unlink()
        else:
            kept = [
                path.name
                for path in self.directory.glob("*.xlsx")
                if not path.name.startswith("~$") and path.resolve() != target.resolve()
            ]
        notice = str(target)
        if kept:
            notice += (
                "\n\nLes autres classeurs Excel du dossier sont conservés et seront lus avec celui-ci :\n"
                + "\n".join(kept)
            )
        messagebox.showinfo("Tableaux enregistrés", notice, parent=self.window)
        self.window.destroy()


def _write_workbook(target: Path, sections: list[_Section]) -> None:
    workbook = Workbook()
    default = workbook.active
    used: set[str] = set()
    header_font = Font(bold=True)
    for section in sections:
        worksheet = workbook.create_sheet(_excel_name(section.sheet_name, used))
        if section.kind == "prose":
            for line in section.prose.splitlines() or [""]:
                worksheet.append([line])
            continue
        headers = section.headers or ["Colonne"]
        worksheet.append(headers)
        for cell in worksheet[1]:
            cell.font = header_font
        width = len(headers)
        for row in section.rows:
            if section.kind != "prose" and not any(cell.strip() for cell in row):
                continue
            padded = [(row[index] if index < len(row) else "").strip() for index in range(width)]
            if section.kind == "names" and not padded[0]:
                continue
            if section.kind == "fields" and not any(padded[:2]):
                continue
            worksheet.append(padded)
    if default is not None and default.title == "Sheet" and len(workbook.sheetnames) > 1:
        workbook.remove(default)
    workbook.save(target)


def _excel_name(name: str, used: set[str]) -> str:
    cleaned = "".join(char for char in name if char not in "[]:*?/\\").strip() or "Feuille"
    base = cleaned[:31]
    candidate = base
    number = 2
    while candidate.casefold() in used:
        suffix = f" {number}"
        candidate = base[: 31 - len(suffix)] + suffix
        number += 1
    used.add(candidate.casefold())
    return candidate


def _edit_row(master, title: str, headers: list[str], row: list[str], choices: list[tuple[str, ...] | None]) -> list[str] | None:
    dialog = tk.Toplevel(master)
    dialog.title(title)
    dialog.transient(master.winfo_toplevel())
    dialog.grab_set()
    dialog.columnconfigure(1, weight=1)
    result: list[str] | None = None
    variables: list[tk.StringVar] = []
    texts: list[tk.Text | None] = []
    for index, header in enumerate(headers or ["Colonne"]):
        current = row[index] if index < len(row) else ""
        ttk.Label(dialog, text=header or f"Colonne {index + 1}", wraplength=220).grid(row=index, column=0, sticky="nw", padx=(12, 8), pady=4)
        choice = choices[index] if index < len(choices) else None
        if choice and "\n" not in current and len(current) <= 20:
            variable = tk.StringVar(value=current)
            variables.append(variable)
            texts.append(None)
            values = list(choice)
            if current.strip() and current.strip().casefold() not in {item.casefold() for item in values}:
                values.insert(0, current.strip())
            ttk.Combobox(dialog, textvariable=variable, values=values, state="readonly", width=40).grid(row=index, column=1, sticky="ew", padx=(0, 12), pady=4)
            continue
        if "\n" in current or len(current) > 80 or any(word in header.casefold() for word in ("description", "commentaire", "question", "détail", "detail", "constat")):
            widget = tk.Text(dialog, height=3, wrap="word", font=("Segoe UI", 10), width=48)
            widget.insert("1.0", current)
            widget.grid(row=index, column=1, sticky="ew", padx=(0, 12), pady=4)
            variables.append(tk.StringVar())
            texts.append(widget)
            continue
        variable = tk.StringVar(value=current)
        variables.append(variable)
        texts.append(None)
        ttk.Entry(dialog, textvariable=variable).grid(row=index, column=1, sticky="ew", padx=(0, 12), pady=4)

    def close(save: bool) -> None:
        nonlocal result
        if save:
            result = []
            for variable, widget in zip(variables, texts):
                result.append(widget.get("1.0", "end").strip() if widget is not None else variable.get().strip())
        dialog.destroy()

    buttons = ttk.Frame(dialog)
    buttons.grid(row=len(headers or ["Colonne"]), column=0, columnspan=2, sticky="e", padx=12, pady=12)
    ttk.Button(buttons, text="Valider", command=lambda: close(True)).pack(side="right")
    ttk.Button(buttons, text="Annuler", command=lambda: close(False)).pack(side="right", padx=(0, 8))
    dialog.bind("<Escape>", lambda _event: close(False))
    dialog.protocol("WM_DELETE_WINDOW", lambda: close(False))
    dialog.wait_window()
    return result

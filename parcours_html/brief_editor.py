"""Écran de gestion du texte, sans syntaxe Markdown."""

from __future__ import annotations

import tkinter as tk
from dataclasses import dataclass, field
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from parcours_html.branding import make_logo
from parcours_html.brief import Brief, DocCard, Group, Interface, LegendItem, load_briefs, render_brief
from parcours_html.brief import _pill_css

DIRECTION_LABELS = {"": "Non précisé", "sortante": "Sortante", "entrante": "Entrante"}
DIRECTION_VALUES = {label: value for value, label in DIRECTION_LABELS.items()}
STATUSES = ("en place", "à venir", "à confirmer")


@dataclass
class _Link:
    label: str = ""
    href: str = ""


@dataclass
class _Interface:
    code: str = ""
    name: str = ""
    kind: str = ""
    direction: str = ""
    channel: str = ""
    trigger: str = ""
    components: str = ""
    status: str = "en place"


@dataclass
class _Group:
    title: str = ""
    links: list[_Link] = field(default_factory=list)
    interfaces: list[_Interface] = field(default_factory=list)


@dataclass
class _Legend:
    label: str = ""
    note: str = ""


@dataclass
class _Document:
    title: str = ""
    subtitle: str = ""
    href: str = ""


def open_brief_editor(master: tk.Misc, directory: Path) -> None:
    files = tuple(
        path
        for path in sorted(directory.glob("*.md"))
        if path.is_file() and not path.name.startswith("~$")
    )
    _Editor(master, directory, _from_brief(load_briefs(files)))


def _plain(value: str) -> str:
    return value.replace("`", "")


def _from_brief(brief: Brief) -> dict:
    pills = [item for item in brief.legend if item.kind == "pill"]
    groups = []
    for group in brief.groups:
        groups.append(
            _Group(
                title=_plain(group.title),
                links=[_Link(_plain(label), href) for label, href in group.links] or [_Link()],
                interfaces=[
                    _Interface(
                        code=" ".join(interface.codes),
                        name=_plain(interface.name),
                        kind=_plain(interface.kind),
                        direction=interface.direction,
                        channel=_plain(interface.channel),
                        trigger=_plain(interface.trigger),
                        components=_plain(interface.components),
                        status=_plain(interface.status) or "en place",
                    )
                    for interface in group.interfaces
                ]
                or [_Interface()],
            )
        )
    return {
        "eyebrow": _plain(brief.eyebrow),
        "title": _plain(brief.title),
        "intro": _plain(brief.intro),
        "legends": [_Legend(_plain(item.label), _plain(item.note)) for item in pills] or [_Legend()],
        "docs_heading": _plain(brief.docs_heading) or "Dossiers",
        "docs": [
            _Document(_plain(card.title), _plain(card.subtitle), card.href)
            for card in brief.docs
        ]
        or [_Document()],
        "registry_heading": _plain(brief.registry_heading) or "Registre",
        "groups": groups or [_Group(links=[_Link()], interfaces=[_Interface()])],
        "open_heading": _plain(brief.open_heading) or "Points ouverts",
        "points": [_plain(point) for point in brief.open_points] or [""],
    }


class _Editor:
    def __init__(self, master: tk.Misc, directory: Path, state: dict) -> None:
        self.directory = directory
        self.state = state
        self.window = tk.Toplevel(master)
        self.window.title("Gérer le texte")
        self.window.minsize(860, 620)
        self.window.geometry("1040x760")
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

        actions = ttk.Frame(self.window, padding=(16, 8, 16, 16))
        actions.grid(row=2, column=0, columnspan=2, sticky="ew")
        ttk.Button(actions, text="Remplacer", command=self._replace).pack(side="right")
        ttk.Button(actions, text="Sauvegarder", command=self._save).pack(side="right", padx=(0, 8))
        ttk.Button(actions, text="Annuler", command=self._cancel).pack(side="right", padx=(0, 8))
        self.window.bind("<Escape>", self._cancel)
        self.window.protocol("WM_DELETE_WINDOW", self._cancel)
        self._draw()

    def _fit(self, _event=None) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))
        self.canvas.itemconfigure(self.window_id, width=self.canvas.winfo_width())

    def _cancel(self, _event=None) -> str:
        self.window.destroy()
        return "break"

    def _draw(self) -> None:
        for child in self.form.winfo_children():
            child.destroy()
        self._header()
        self._legend()
        self._documents()
        self._registry()
        self._points()
        self.window.update_idletasks()
        self._fit()

    def _section(self, title: str, help_text: str) -> ttk.LabelFrame:
        frame = ttk.LabelFrame(self.form, text=title, padding=12)
        frame.grid(sticky="ew", pady=(0, 12))
        frame.columnconfigure(1, weight=1)
        ttk.Label(frame, text=help_text, wraplength=900, foreground="#5b6b7b").grid(
            row=0, column=0, columnspan=2, sticky="w", pady=(0, 8)
        )
        return frame

    def _line(self, parent: ttk.LabelFrame, row: int, label: str, value: str, *, height: int = 1) -> tk.Variable:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="nw", padx=(0, 8), pady=3)
        if height > 1:
            widget = tk.Text(parent, height=height, wrap="word", font=("Segoe UI", 10))
            widget.insert("1.0", value)
            widget.grid(row=row, column=1, sticky="ew", pady=3)
            return widget
        variable = tk.StringVar(value=value)
        ttk.Entry(parent, textvariable=variable).grid(row=row, column=1, sticky="ew", pady=3)
        return variable

    def _header(self) -> None:
        frame = self._section(
            "En-tête",
            "Le surtitre apparaît au-dessus du titre. Le périmètre est le paragraphe affiché au-dessus du schéma.",
        )
        self.eyebrow = self._line(frame, 1, "Surtitre", self.state["eyebrow"])
        self.title = self._line(frame, 2, "Titre", self.state["title"])
        self.intro = self._line(frame, 3, "Périmètre", self.state["intro"], height=4)

    def _legend(self) -> None:
        frame = self._section(
            "Légende",
            "Chaque ligne associe un mot à son explication. Le mot, par exemple ADFS, apparaît dans la légende du schéma. "
            "Les traits Appel API, Redirection navigateur, Extraction ETL et À venir restent affichés.",
        )
        self.legend_vars: list[tuple[tk.StringVar, tk.StringVar]] = []
        for index, item in enumerate(self.state["legends"]):
            label = tk.StringVar(value=item.label)
            note = tk.StringVar(value=item.note)
            self.legend_vars.append((label, note))
            line = ttk.Frame(frame)
            line.grid(row=index + 1, column=0, columnspan=2, sticky="ew", pady=2)
            line.columnconfigure(1, weight=1)
            line.columnconfigure(3, weight=3)
            ttk.Label(line, text="Précision").grid(row=0, column=0, padx=(0, 4))
            ttk.Entry(line, textvariable=label, width=18).grid(row=0, column=1, sticky="ew")
            ttk.Label(line, text="Explication").grid(row=0, column=2, padx=(8, 4))
            ttk.Entry(line, textvariable=note).grid(row=0, column=3, sticky="ew")
            ttk.Button(line, text="Retirer", command=lambda item=index: self._remove_legend(item)).grid(
                row=0, column=4, padx=(8, 0)
            )
        ttk.Button(frame, text="Ajouter une légende", command=self._add_legend).grid(
            row=1 + len(self.state["legends"]), column=1, sticky="w", pady=(8, 0)
        )

    def _documents(self) -> None:
        frame = self._section("Dossiers", "Chaque dossier devient une carte avec un titre, une précision et une adresse.")
        self.docs_heading = self._line(frame, 1, "Titre de la section", self.state["docs_heading"])
        self.doc_vars: list[tuple[tk.StringVar, tk.StringVar, tk.StringVar]] = []
        for index, document in enumerate(self.state["docs"]):
            row = 2 + index
            box = ttk.Frame(frame)
            box.grid(row=row, column=0, columnspan=2, sticky="ew", pady=2)
            box.columnconfigure(1, weight=1)
            box.columnconfigure(3, weight=1)
            box.columnconfigure(5, weight=2)
            title = tk.StringVar(value=document.title)
            subtitle = tk.StringVar(value=document.subtitle)
            href = tk.StringVar(value=document.href)
            self.doc_vars.append((title, subtitle, href))
            ttk.Label(box, text="Titre").grid(row=0, column=0, padx=(0, 4))
            ttk.Entry(box, textvariable=title, width=24).grid(row=0, column=1, sticky="ew")
            ttk.Label(box, text="Précision").grid(row=0, column=2, padx=(8, 4))
            ttk.Entry(box, textvariable=subtitle, width=24).grid(row=0, column=3, sticky="ew")
            ttk.Label(box, text="Adresse").grid(row=0, column=4, padx=(8, 4))
            ttk.Entry(box, textvariable=href).grid(row=0, column=5, sticky="ew")
            ttk.Button(box, text="Retirer", command=lambda item=index: self._remove_doc(item)).grid(row=0, column=6, padx=(8, 0))
        ttk.Button(frame, text="Ajouter un dossier", command=self._add_doc).grid(
            row=2 + len(self.state["docs"]), column=1, sticky="w", pady=(8, 0)
        )

    def _registry(self) -> None:
        frame = self._section(
            "Registre",
            "Un groupe rassemble des interfaces. Le code identifie l'interface, par exemple EX-1. "
            "Choisissez le sens dans la liste. Séparez les composants par un espace.",
        )
        self.registry_heading = self._line(frame, 1, "Titre de la section", self.state["registry_heading"])
        self.group_forms: list[dict] = []
        row = 2
        for group_index, group in enumerate(self.state["groups"]):
            box = ttk.LabelFrame(frame, text=f"Groupe {group_index + 1}", padding=8)
            box.grid(row=row, column=0, columnspan=2, sticky="ew", pady=6)
            box.columnconfigure(1, weight=1)
            title = tk.StringVar(value=group.title)
            ttk.Label(box, text="Titre du groupe").grid(row=0, column=0, sticky="w", padx=(0, 8))
            ttk.Entry(box, textvariable=title).grid(row=0, column=1, sticky="ew")
            ttk.Button(box, text="Retirer ce groupe", command=lambda item=group_index: self._remove_group(item)).grid(
                row=0, column=2, padx=(8, 0)
            )
            link_vars = []
            for link_index, link in enumerate(group.links):
                label = tk.StringVar(value=link.label)
                href = tk.StringVar(value=link.href)
                link_vars.append((label, href))
                line = ttk.Frame(box)
                line.grid(row=1 + link_index, column=0, columnspan=3, sticky="ew", pady=2)
                line.columnconfigure(1, weight=1)
                line.columnconfigure(3, weight=2)
                ttk.Label(line, text="Lien").grid(row=0, column=0, padx=(0, 4))
                ttk.Entry(line, textvariable=label).grid(row=0, column=1, sticky="ew")
                ttk.Label(line, text="Adresse").grid(row=0, column=2, padx=(8, 4))
                ttk.Entry(line, textvariable=href).grid(row=0, column=3, sticky="ew")
                ttk.Button(
                    line,
                    text="Retirer",
                    command=lambda group_item=group_index, link_item=link_index: self._remove_link(group_item, link_item),
                ).grid(row=0, column=4, padx=(8, 0))
            ttk.Button(box, text="Ajouter un lien", command=lambda item=group_index: self._add_link(item)).grid(
                row=1 + len(group.links), column=1, sticky="w", pady=(4, 8)
            )
            interface_vars = []
            start = 2 + len(group.links)
            for interface_index, interface in enumerate(group.interfaces):
                interface_vars.append(self._interface_row(box, start + interface_index, group_index, interface_index, interface))
            ttk.Button(
                box,
                text="Ajouter une interface",
                command=lambda item=group_index: self._add_interface(item),
            ).grid(row=start + len(group.interfaces), column=1, sticky="w", pady=(8, 0))
            self.group_forms.append({"title": title, "links": link_vars, "interfaces": interface_vars})
            row += 1
        ttk.Button(frame, text="Ajouter un groupe", command=self._add_group).grid(row=row, column=1, sticky="w", pady=(8, 0))

    def _interface_row(self, parent, row: int, group_index: int, interface_index: int, interface: _Interface) -> dict:
        box = ttk.Frame(parent)
        box.grid(row=row, column=0, columnspan=3, sticky="ew", pady=4)
        for column in range(8):
            box.columnconfigure(column, weight=1)
        fields = {
            "code": tk.StringVar(value=interface.code),
            "name": tk.StringVar(value=interface.name),
            "kind": tk.StringVar(value=interface.kind),
            "direction": tk.StringVar(value=DIRECTION_LABELS.get(interface.direction, "Non précisé")),
            "channel": tk.StringVar(value=interface.channel),
            "trigger": tk.StringVar(value=interface.trigger),
            "components": tk.StringVar(value=interface.components),
            "status": tk.StringVar(value=interface.status if interface.status in STATUSES else interface.status),
        }
        labels = (
            ("Code", "code"),
            ("Nom", "name"),
            ("Type", "kind"),
            ("Sens", "direction"),
            ("Canal", "channel"),
            ("Déclencheur", "trigger"),
            ("Composants", "components"),
            ("Statut", "status"),
        )
        for column, (label, key) in enumerate(labels):
            ttk.Label(box, text=label).grid(row=0, column=column, sticky="w")
            if key == "direction":
                ttk.Combobox(box, textvariable=fields[key], values=tuple(DIRECTION_LABELS.values()), state="readonly", width=14).grid(
                    row=1, column=column, sticky="ew", padx=(0, 4)
                )
            elif key == "status":
                ttk.Combobox(box, textvariable=fields[key], values=STATUSES, width=12).grid(
                    row=1, column=column, sticky="ew", padx=(0, 4)
                )
            else:
                ttk.Entry(box, textvariable=fields[key]).grid(row=1, column=column, sticky="ew", padx=(0, 4))
        ttk.Button(
            box,
            text="Retirer",
            command=lambda group_item=group_index, item=interface_index: self._remove_interface(group_item, item),
        ).grid(row=1, column=8, padx=(4, 0))
        return fields

    def _points(self) -> None:
        frame = self._section("Points ouverts", "Chaque ligne devient une question encore ouverte. Laissez vide s'il n'y en a pas.")
        self.open_heading = self._line(frame, 1, "Titre de la section", self.state["open_heading"])
        self.point_vars: list[tk.StringVar] = []
        for index, point in enumerate(self.state["points"]):
            variable = tk.StringVar(value=point)
            self.point_vars.append(variable)
            line = ttk.Frame(frame)
            line.grid(row=2 + index, column=0, columnspan=2, sticky="ew", pady=2)
            line.columnconfigure(0, weight=1)
            ttk.Entry(line, textvariable=variable).grid(row=0, column=0, sticky="ew")
            ttk.Button(line, text="Retirer", command=lambda item=index: self._remove_point(item)).grid(row=0, column=1, padx=(8, 0))
        ttk.Button(frame, text="Ajouter une question", command=self._add_point).grid(
            row=2 + len(self.state["points"]), column=1, sticky="w", pady=(8, 0)
        )

    def _collect(self) -> None:
        self.state["eyebrow"] = self.eyebrow.get()
        self.state["title"] = self.title.get()
        self.state["intro"] = self.intro.get("1.0", "end").strip()
        self.state["legends"] = [
            _Legend(label.get(), note.get()) for label, note in self.legend_vars
        ]
        self.state["docs_heading"] = self.docs_heading.get()
        self.state["docs"] = [
            _Document(title.get(), subtitle.get(), href.get()) for title, subtitle, href in self.doc_vars
        ]
        self.state["registry_heading"] = self.registry_heading.get()
        groups = []
        for form in self.group_forms:
            groups.append(
                _Group(
                    title=form["title"].get(),
                    links=[_Link(label.get(), href.get()) for label, href in form["links"]],
                    interfaces=[
                        _Interface(
                            code=fields["code"].get(),
                            name=fields["name"].get(),
                            kind=fields["kind"].get(),
                            direction=DIRECTION_VALUES.get(fields["direction"].get(), ""),
                            channel=fields["channel"].get(),
                            trigger=fields["trigger"].get(),
                            components=fields["components"].get(),
                            status=fields["status"].get(),
                        )
                        for fields in form["interfaces"]
                    ],
                )
            )
        self.state["groups"] = groups
        self.state["open_heading"] = self.open_heading.get()
        self.state["points"] = [variable.get() for variable in self.point_vars]

    def _add_doc(self) -> None:
        self._collect()
        self.state["docs"].append(_Document())
        self._draw()

    def _remove_doc(self, index: int) -> None:
        self._collect()
        self.state["docs"].pop(index)
        if not self.state["docs"]:
            self.state["docs"].append(_Document())
        self._draw()

    def _add_group(self) -> None:
        self._collect()
        self.state["groups"].append(_Group(links=[_Link()], interfaces=[_Interface()]))
        self._draw()

    def _remove_group(self, index: int) -> None:
        self._collect()
        self.state["groups"].pop(index)
        if not self.state["groups"]:
            self.state["groups"].append(_Group(links=[_Link()], interfaces=[_Interface()]))
        self._draw()

    def _add_link(self, group_index: int) -> None:
        self._collect()
        self.state["groups"][group_index].links.append(_Link())
        self._draw()

    def _remove_link(self, group_index: int, link_index: int) -> None:
        self._collect()
        links = self.state["groups"][group_index].links
        links.pop(link_index)
        if not links:
            links.append(_Link())
        self._draw()

    def _add_interface(self, group_index: int) -> None:
        self._collect()
        self.state["groups"][group_index].interfaces.append(_Interface())
        self._draw()

    def _remove_interface(self, group_index: int, interface_index: int) -> None:
        self._collect()
        interfaces = self.state["groups"][group_index].interfaces
        interfaces.pop(interface_index)
        if not interfaces:
            interfaces.append(_Interface())
        self._draw()

    def _add_legend(self) -> None:
        self._collect()
        self.state["legends"].append(_Legend())
        self._draw()

    def _remove_legend(self, index: int) -> None:
        self._collect()
        self.state["legends"].pop(index)
        if not self.state["legends"]:
            self.state["legends"].append(_Legend())
        self._draw()

    def _add_point(self) -> None:
        self._collect()
        self.state["points"].append("")
        self._draw()

    def _remove_point(self, index: int) -> None:
        self._collect()
        self.state["points"].pop(index)
        if not self.state["points"]:
            self.state["points"].append("")
        self._draw()

    def _brief(self) -> Brief | None:
        self._collect()
        if not self.state["title"].strip() and not self.state["eyebrow"].strip():
            messagebox.showerror("Texte incomplet", "Indiquez un surtitre ou un titre.", parent=self.window)
            return None
        groups = []
        for group in self.state["groups"]:
            interfaces = []
            for interface in group.interfaces:
                if not interface.code.strip() and not interface.name.strip():
                    continue
                interfaces.append(
                    Interface(
                        index=0,
                        codes=interface.code.split(),
                        name=interface.name.strip(),
                        kind=interface.kind.strip(),
                        direction=interface.direction.strip(),
                        channel=interface.channel.strip(),
                        trigger=interface.trigger.strip(),
                        components=interface.components.strip(),
                        status=interface.status.strip(),
                        group_title=group.title.strip(),
                    )
                )
            links = [
                (link.label.strip(), link.href.strip())
                for link in group.links
                if link.label.strip() or link.href.strip()
            ]
            if not group.title.strip() and not interfaces and not links:
                continue
            groups.append(Group(title=group.title.strip(), links=links, interfaces=interfaces))
        docs = [
            DocCard(title=document.title.strip(), subtitle=document.subtitle.strip(), href=document.href.strip())
            for document in self.state["docs"]
            if document.title.strip() or document.href.strip()
        ]
        return Brief(
            eyebrow=self.state["eyebrow"].strip(),
            title=self.state["title"].strip(),
            intro=self.state["intro"].strip(),
            legend=[
                LegendItem("pill", _pill_css(item.label.strip()), item.label.strip(), item.note.strip())
                for item in self.state["legends"]
                if item.label.strip()
            ],
            docs_heading=self.state["docs_heading"].strip() or "Dossiers",
            docs=docs,
            registry_heading=self.state["registry_heading"].strip() or "Registre",
            groups=groups,
            open_heading=self.state["open_heading"].strip() or "Points ouverts",
            open_points=[point.strip() for point in self.state["points"] if point.strip()],
            legend_explicit=True,
        )

    def _save(self) -> None:
        self._write(replace=False)

    def _replace(self) -> None:
        confirmed = messagebox.askyesno(
            "Remplacer les fichiers",
            "Les fichiers Markdown de ce dossier seront supprimés, puis le texte sera enregistré dans un nouveau fichier.",
            parent=self.window,
        )
        if confirmed:
            self._write(replace=True)

    def _write(self, *, replace: bool) -> None:
        brief = self._brief()
        if brief is None:
            return
        suggested = "texte.md"
        existing = [path for path in self.directory.glob("*.md") if not path.name.startswith("~$")]
        if not replace and len(existing) == 1:
            suggested = existing[0].name
        chosen = filedialog.asksaveasfilename(
            parent=self.window,
            title="Nouveau fichier" if replace else "Sauvegarder le texte",
            initialdir=str(self.directory),
            initialfile=suggested,
            defaultextension=".md",
            filetypes=[("Markdown", "*.md")],
        )
        if not chosen:
            return
        name = Path(chosen).name
        if not name.lower().endswith(".md"):
            name += ".md"
        target = self.directory / name
        if not replace and target.exists():
            overwrite = messagebox.askyesno(
                "Fichier déjà présent",
                f"{name} existe déjà. Voulez-vous le remplacer ?",
                parent=self.window,
            )
            if not overwrite:
                return
        text = render_brief(brief)
        target.write_text(text, encoding="utf-8")
        kept = []
        if replace:
            for path in self.directory.glob("*.md"):
                if path.name.startswith("~$") or path.resolve() == target.resolve():
                    continue
                path.unlink()
        else:
            kept = [
                path.name
                for path in self.directory.glob("*.md")
                if not path.name.startswith("~$") and path.resolve() != target.resolve()
            ]
        notice = str(target)
        if kept:
            notice += (
                "\n\nLes autres fichiers Markdown du dossier sont conservés et seront lus avec celui-ci :\n"
                + "\n".join(kept)
            )
        messagebox.showinfo("Texte enregistré", notice, parent=self.window)
        self.window.destroy()

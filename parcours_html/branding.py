"""Icône de l'application (barre de titre) et mascotte affichée en haut à droite des écrans."""

from __future__ import annotations

import tkinter as tk
from pathlib import Path
from tkinter import ttk

ASSETS = Path(__file__).resolve().parent / "assets"
ICON = ASSETS / "archi.ico"
SIZES = (96, 64, 40, 26)


def apply_icon(window: tk.Misc) -> None:
    """Icône de la fenêtre et de toutes les fenêtres filles créées ensuite."""

    try:
        window.iconbitmap(default=str(ICON))
    except (tk.TclError, OSError):
        pass


def make_logo(parent: tk.Misc, size: int) -> ttk.Label | None:
    """Étiquette portant la mascotte ; ``None`` si l'image est introuvable ou illisible."""

    chosen = min(SIZES, key=lambda value: abs(value - size))
    path = ASSETS / f"archi_{chosen}.png"
    try:
        image = tk.PhotoImage(master=parent, file=str(path))
    except (tk.TclError, OSError):
        return None
    label = ttk.Label(parent, image=image, takefocus=False)
    label.image = image  # sans cette référence, Tk efface l'image
    return label


def place_logo(parent: tk.Misc, anchor: tk.Misc, size: int, x: int = -12, y: int = 2) -> ttk.Label | None:
    """Pose la mascotte dans le coin supérieur droit de ``anchor`` (zone libre à droite des onglets ou du titre)."""

    label = make_logo(parent, size)
    if label is not None:
        label.place(in_=anchor, relx=1.0, x=x, y=y, anchor="ne")
        label.lift()
    return label

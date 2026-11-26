import json
import tempfile
from pathlib import Path

import tkinter as tk
from tkinter import ttk

from parcours_html.model_graph import ALL_OBJECTS, ModelLink, ModelTab, OrgObject, Relation, read_object_selection
from parcours_html.model_page import render_model_page
from parcours_html.ui import build_window

selection = read_object_selection(Path("bdd.json"))
assert selection["Account"] == "Vision Client", selection["Account"]
assert selection["InsurancePolicy"] == "Vision Client | Parcours de vente"
assert len(selection) > 100

flat = Path(tempfile.gettempdir()) / "objets_plats.json"
flat.write_text(json.dumps({"Lead": "Engagement Client"}), encoding="utf-8")
assert read_object_selection(flat) == {"Lead": "Engagement Client"}
try:
    read_object_selection(Path("configuration.json"))
    raise SystemExit("le fichier sans liste aurait dû être refusé")
except ValueError:
    pass

account = OrgObject("Account", custom=False, custom_fields=[f"Champ{i}__c" for i in range(8)])
account.relations.append(Relation("OwnerId", "Lookup", False, ("User",)))
user = OrgObject("User", custom=False)
overview = ModelTab("overview", "Vue d'ensemble", ["User"])
catalogue = ModelTab(
    ALL_OBJECTS,
    "Tous les objets",
    ["Account", "User"],
    links=[ModelLink("Account", "User", "OwnerId", "Lookup", False)],
    squads={"Account": "Vision Client", "User": "Support"},
    missing=("PersonAccount",),
)
page = render_model_page("BDD", {"Account": account, "User": user}, [overview, catalogue])
assert page.rfind("Tous les objets") > page.find("Vue d'ensemble")
assert "Vision Client" in page and "Support" in page
assert "+ 6 champs" in page
assert "Zoom avant" in page and "Zoom arrière" in page
assert "Télécharger SVG" in page and "Télécharger PNG" in page
assert "Objet standard" in page
assert 'class="choix-objet"' in page
assert "PersonAccount" in page and "absent de l'org" in page
plain = render_model_page("BDD", {"User": user}, [overview])
assert "choix-objet" not in plain
assert "Tous les objets" not in plain

root = build_window({}, lambda *args, **kwargs: None)
root.withdraw()
root.update()


def walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from walk(child)


def labeled(text):
    found = [item for item in walk(root) if isinstance(item, (ttk.Label, ttk.Checkbutton)) and item.cget("text") == text]
    assert found, text
    return found[0]


model = labeled("Création du modèle de données")
all_objects = labeled("Tous les objets")
file_label = labeled("Fichier des objets")
if not model.instate(["selected"]):
    model.invoke()
if all_objects.instate(["selected"]):
    all_objects.invoke()
root.update()
assert not file_label.winfo_ismapped()
all_objects.invoke()
root.update()
assert file_label.winfo_ismapped()
assert not all_objects.instate(["disabled"])
model.invoke()
root.update()
assert not file_label.winfo_ismapped()
assert all_objects.instate(["disabled"])
model.invoke()
root.update()
assert file_label.winfo_ismapped()
assert not all_objects.instate(["disabled"])
root.destroy()
print("ok")

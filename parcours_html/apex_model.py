"""Lecture légère d'un fichier Apex : classes, méthodes et arbre d'instructions avec appels, SOQL et DML.

Ce n'est pas un compilateur : l'analyse repose sur des expressions régulières et sur le
décompte des accolades. Elle suffit à reconstruire l'ordre des appels et les décisions.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

STANDARD = frozenset(
    """System Database String Schema Math Limits Test JSON Date Datetime Time Decimal Integer Long Double Boolean Blob Id
    Set List Map UserInfo ApexPages Trigger Label FeatureManagement Site Messaging Http HttpRequest HttpResponse
    EncodingUtil Crypto Url Pattern Matcher Type Exception Savepoint SObject Object Assert PageReference Auth Network
    Cache Process Flow Metadata Search Approval ConnectApi SObjectType Comparable Iterable Iterator Queueable Schedulable
    this super""".split()
)
KEYWORDS = frozenset({"if", "for", "while", "switch", "catch", "return", "throw", "new", "else", "try", "when", "do"})
_MODIFIERS = r"(?:public|private|protected|global|static|override|virtual|abstract|final|webservice|testmethod|transient|with\s+sharing|without\s+sharing|inherited\s+sharing)"


@dataclass
class Event:
    kind: str  # soql, dml, call, self, async
    target: str  # classe cible, objet, ou vide
    label: str


@dataclass
class Stmt:
    kind: str  # simple, if, loop, try, switch, return, throw
    text: str = ""
    events: list[Event] = field(default_factory=list)
    branches: list[tuple[str, list["Stmt"]]] = field(default_factory=list)
    body: list["Stmt"] = field(default_factory=list)


@dataclass
class ApexMethod:
    name: str
    params: str
    annotations: list[str]
    static: bool
    access: str
    masked: str
    clean: str
    types: dict[str, str] = field(default_factory=dict)
    stmts: list[Stmt] | None = None


@dataclass
class ApexClass:
    name: str
    path: str
    kind: str = "class"  # class ou trigger
    implements: list[str] = field(default_factory=list)
    extends: str = ""
    annotations: list[str] = field(default_factory=list)
    methods: dict[str, list[ApexMethod]] = field(default_factory=dict)
    fields: dict[str, str] = field(default_factory=dict)
    trigger_object: str = ""
    trigger_events: str = ""


# ---------------------------------------------------------------------------
# Nettoyage
# ---------------------------------------------------------------------------


def clean_and_mask(text: str) -> tuple[str, str]:
    """Retourne (texte sans commentaires, même texte avec le contenu des chaînes remplacé par « _ »)."""

    n = len(text)
    clean = list(text)
    i = 0
    while i < n:
        if text.startswith("//", i):
            j = text.find("\n", i)
            j = n if j < 0 else j
            for k in range(i, j):
                clean[k] = " "
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                if clean[k] != "\n":
                    clean[k] = " "
            i = j
        elif text[i] == "'":
            j = i + 1
            while j < n and text[j] != "'":
                j += 2 if text[j] == "\\" else 1
            i = min(j + 1, n)
        else:
            i += 1
    cleaned = "".join(clean)
    masked = list(cleaned)
    i = 0
    while i < n:
        if cleaned[i] == "'":
            j = i + 1
            while j < n and cleaned[j] != "'":
                j += 2 if cleaned[j] == "\\" else 1
            for k in range(i + 1, min(j, n)):
                if masked[k] != "\n":
                    masked[k] = "_"
            i = min(j + 1, n)
        else:
            i += 1
    return cleaned, "".join(masked)


def _match(text: str, start: int, open_char: str = "{", close_char: str = "}") -> int:
    """Index de l'accolade fermante qui correspond à celle ouverte à ``start`` (ou fin du texte)."""

    depth = 0
    for index in range(start, len(text)):
        char = text[index]
        if char == open_char:
            depth += 1
        elif char == close_char:
            depth -= 1
            if depth == 0:
                return index
    return len(text) - 1


# ---------------------------------------------------------------------------
# Classes et méthodes
# ---------------------------------------------------------------------------

_CLASS_RE = re.compile(
    r"((?:@\w+(?:\s*\([^)]*\))?\s*)*)(?:(?:public|private|global|virtual|abstract|with\s+sharing|without\s+sharing|inherited\s+sharing)\s+)*"
    r"class\s+(\w+)(?:\s+extends\s+([\w.<>]+))?(?:\s+implements\s+([\w.<>,\s]+?))?\s*\{"
)
_TRIGGER_RE = re.compile(r"\btrigger\s+(\w+)\s+on\s+(\w+)\s*\(([^)]*)\)\s*\{")
_METHOD_HEAD = re.compile(
    r"^\s*(?:" + _MODIFIERS + r"\s+)*(?:([\w.<>\[\],? ]+?)\s+)?(\w+)\s*\(([^()]*)\)\s*$"
)


def parse_apex(path: str, text: str) -> ApexClass | None:
    clean, masked = clean_and_mask(text)
    trigger = _TRIGGER_RE.search(masked)
    if trigger:
        name, obj, events = trigger.groups()
        start = trigger.end() - 1
        end = _match(masked, start)
        model = ApexClass(name=name, path=path, kind="trigger", trigger_object=obj, trigger_events=" ".join(events.split()))
        model.methods["trigger"] = [
            ApexMethod("trigger", "", [], False, "", masked[start + 1 : end], clean[start + 1 : end])
        ]
        return model
    found = _CLASS_RE.search(masked)
    if not found:
        return None
    annotations = re.findall(r"@(\w+)", found.group(1) or "")
    implements = [item.strip() for item in re.split(r"[,\s]+", found.group(4) or "") if item.strip()]
    model = ApexClass(
        name=found.group(2),
        path=path,
        implements=implements,
        extends=found.group(3) or "",
        annotations=annotations,
    )
    start = found.end() - 1
    end = _match(masked, start)
    _members(model, masked[start + 1 : end], clean[start + 1 : end])
    return model


def _members(model: ApexClass, body: str, clean: str) -> None:
    n = len(body)
    i = 0
    start = 0
    parens = 0
    while i < n:
        char = body[i]
        if char == "(":
            parens += 1
        elif char == ")":
            parens = max(0, parens - 1)
        elif char == "{" and parens == 0:
            head = body[start:i]
            end = _match(body, i)
            _member(model, head, body[i + 1 : end], clean[i + 1 : end])
            i = end + 1
            start = i
            continue
        elif char == ";" and parens == 0:
            _field(model, body[start:i])
            start = i + 1
        i += 1


def _field(model: ApexClass, head: str) -> None:
    stripped = re.sub(r"@\w+(?:\s*\([^)]*\))?", " ", head.split("=", 1)[0])
    found = re.search(r"([\w.]+)(?:<\s*([\w.]+)\s*>)?\s+(\w+)\s*$", stripped.strip())
    if found:
        type_name = found.group(2) or found.group(1)
        model.fields[found.group(3)] = type_name.split(".")[-1]


def _member(model: ApexClass, head: str, body: str, clean_body: str) -> None:
    if "=" in head or re.search(r"\b(class|interface|enum)\b", head):
        return
    annotations = re.findall(r"@(\w+)", head)
    bare = re.sub(r"@\w+(?:\s*\([^)]*\))?", " ", head)
    found = _METHOD_HEAD.match(bare)
    if not found:
        return
    name = found.group(2)
    if name in KEYWORDS:
        return
    access = next((word for word in ("global", "public", "protected", "private") if re.search(rf"\b{word}\b", bare)), "")
    method = ApexMethod(
        name=name,
        params=" ".join(found.group(3).split()),
        annotations=annotations,
        static=bool(re.search(r"\bstatic\b", bare)),
        access=access,
        masked=body,
        clean=clean_body,
    )
    method.types = _types(found.group(3) + " " + body, model.fields)
    model.methods.setdefault(name, []).append(method)


def _types(text: str, fields: dict[str, str]) -> dict[str, str]:
    """Type de chaque variable locale ou paramètre : sert à relier ``variable.methode()`` à sa classe."""

    types = dict(fields)
    for generic in re.finditer(r"\b(?:List|Set)\s*<\s*([\w.]+)\s*>\s+(\w+)", text):
        types[generic.group(2)] = generic.group(1).split(".")[-1]
    for plain in re.finditer(r"\b([A-Z][\w.]*)\s+([a-z_]\w*)\s*(?:=|;|,|\)|:)", text):
        if plain.group(1) not in {"List", "Set", "Map"} and plain.group(2) not in KEYWORDS:
            types.setdefault(plain.group(2), plain.group(1).split(".")[-1])
    return types


# ---------------------------------------------------------------------------
# Événements d'une instruction
# ---------------------------------------------------------------------------

_SOQL = re.compile(r"\[\s*SELECT\b.*?\bFROM\s+([A-Za-z_][\w.]*)", re.IGNORECASE | re.DOTALL)
_DML_TARGET = r"(?:new\s+)?(?:(?:List|Set)\s*<\s*)?([A-Za-z_][\w.]*)"
_DML_STMT = re.compile(r"^\s*(insert|update|delete|upsert|undelete|merge)\s+(?!\()" + _DML_TARGET, re.IGNORECASE)
_DML_DB = re.compile(r"\bDatabase\s*\.\s*(insert|update|delete|upsert|undelete)\w*\s*\(\s*" + _DML_TARGET, re.IGNORECASE)
COLLECTION_METHODS = frozenset(
    """add addAll isEmpty size get put putAll contains containsKey containsAll keySet values remove clear set sort
    getMessage getStackTraceString getTypeName equals hashCode toString clone deepClone iterator hasNext next
    startsWith endsWith substring split trim replace toLowerCase toUpperCase format valueOf abbreviate
    getSObjectType getPopulatedFieldsAsMap addError isSet""".split()
)
_ASYNC = re.compile(r"\b(Database\s*\.\s*executeBatch|System\s*\.\s*enqueueJob|System\s*\.\s*schedule)\s*\(")
_NEW_CALL = re.compile(r"\bnew\s+([A-Za-z_]\w*)\s*\([^()]*\)\s*\.\s*([A-Za-z_]\w*)\s*\(")
_QUALIFIED = re.compile(r"(?<![\w.])([A-Za-z_]\w*)\s*\.\s*([A-Za-z_]\w*)\s*\(")
_BARE = re.compile(r"(?<![\w.])([A-Za-z_]\w*)\s*\(")


def extract_events(segment: str, method: ApexMethod, own: set[str]) -> list[Event]:
    found: list[tuple[int, Event]] = []
    for item in _SOQL.finditer(segment):
        found.append((item.start(), Event("soql", item.group(1), f"SOQL {item.group(1)}")))
    dml = _DML_STMT.match(segment)
    if dml:
        found.append((dml.start(), _dml(dml.group(1), dml.group(2), method)))
    for item in _DML_DB.finditer(segment):
        found.append((item.start(), _dml(item.group(1), item.group(2), method)))
    for item in _ASYNC.finditer(segment):
        target = re.search(r"\bnew\s+([A-Za-z_]\w*)", segment[item.end() : item.end() + 240])
        if target:
            verb = item.group(1).replace(" ", "").split(".")[-1]
            found.append((item.start(), Event("async", target.group(1), f"{verb} (asynchrone)")))
    for item in _NEW_CALL.finditer(segment):
        if item.group(1) not in STANDARD:
            found.append((item.start(), Event("call", item.group(1), f"{item.group(2)}()")))
    for item in _QUALIFIED.finditer(segment):
        qualifier, name = item.group(1), item.group(2)
        if qualifier in {"this", "super"}:
            if name in own:
                found.append((item.start(), Event("self", "", f"{name}()")))
            continue
        if qualifier in STANDARD or qualifier in KEYWORDS:
            continue
        target = qualifier if qualifier[:1].isupper() else method.types.get(qualifier, "")
        if not target or target in STANDARD or target.endswith("Exception") or target in {"String", "Id", "Integer"}:
            continue
        if name in COLLECTION_METHODS and qualifier[:1].islower():
            continue
        found.append((item.start(), Event("call", target, f"{name}()")))
    for item in _BARE.finditer(segment):
        name = item.group(1)
        if name in own and name not in KEYWORDS and not re.search(r"\bnew\s+$", segment[: item.start()]):
            found.append((item.start(), Event("self", "", f"{name}()")))
    found.sort(key=lambda pair: pair[0])
    events: list[Event] = []
    for _position, event in found:
        if not events or (events[-1].kind, events[-1].target, events[-1].label) != (event.kind, event.target, event.label):
            events.append(event)
    return events


def _dml(verb: str, variable: str, method: ApexMethod) -> Event:
    base = variable.split("[")[0].split(".")[0]
    kind = method.types.get(base, base)
    return Event("dml", kind, f"DML {verb.lower()} {kind}")


# ---------------------------------------------------------------------------
# Arbre d'instructions
# ---------------------------------------------------------------------------

_STATEMENT = re.compile(r"(if|for|while|do|try|switch\s+on|return|throw)\b")


class _Parser:
    def __init__(self, method: ApexMethod, own: set[str]) -> None:
        self.m = method.masked
        self.c = method.clean
        self.n = len(self.m)
        self.i = 0
        self.method = method
        self.own = own

    def ws(self) -> None:
        while self.i < self.n and self.m[self.i].isspace():
            self.i += 1

    def block(self, closed: bool) -> list[Stmt]:
        out: list[Stmt] = []
        while True:
            self.ws()
            if self.i >= self.n:
                break
            char = self.m[self.i]
            if char == "}":
                self.i += 1
                if closed:
                    break
                continue
            if char == "{":
                self.i += 1
                out.extend(self.block(True))
            elif char == ";":
                self.i += 1
            else:
                out.append(self.statement())
        return out

    def sub(self) -> list[Stmt]:
        self.ws()
        if self.i < self.n and self.m[self.i] == "{":
            self.i += 1
            return self.block(True)
        if self.i < self.n and self.m[self.i] not in "};":
            return [self.statement()]
        return []

    def paren(self) -> tuple[str, str]:
        self.ws()
        if self.i >= self.n or self.m[self.i] != "(":
            return "", ""
        end = _match(self.m, self.i, "(", ")")
        inner = self.m[self.i + 1 : end], self.c[self.i + 1 : end]
        self.i = end + 1
        return inner

    def events(self, masked: str) -> list[Event]:
        return extract_events(masked, self.method, self.own)

    def simple_end(self) -> int:
        depth = 0
        j = self.i
        while j < self.n:
            char = self.m[j]
            if char in "([{":
                depth += 1
            elif char in ")]}":
                if depth == 0:
                    return j
                depth -= 1
            elif char == ";" and depth == 0:
                return j + 1
            j += 1
        return self.n

    def statement(self) -> Stmt:
        head = _STATEMENT.match(self.m, self.i)
        if head:
            word = head.group(1).split()[0]
            after = head.end()
            if word in {"if", "for", "while"} and not re.match(r"\s*\(", self.m[after:]):
                head = None
            elif word == "switch":
                self.i = after
                return self.switch()
            elif word in {"if", "for", "while"}:
                self.i = after
                return {"if": self.if_, "for": self.loop, "while": self.loop}[word]()
            elif word == "do":
                self.i = after
                return self.do()
            elif word == "try":
                self.i = after
                return self.try_()
        start = self.i
        end = self.simple_end()
        self.i = max(end, start + 1)
        segment_masked = self.m[start:end].strip()
        text = " ".join(self.c[start:end].split()).rstrip(";")
        kind = "simple"
        if re.match(r"return\b", segment_masked):
            kind = "return"
        elif re.match(r"throw\b", segment_masked):
            kind = "throw"
        return Stmt(kind, text, self.events(segment_masked))

    def if_(self) -> Stmt:
        masked, text = self.paren()
        stmt = Stmt("if", " ".join(text.split()), self.events(masked))
        stmt.branches.append((stmt.text, self.sub()))
        while True:
            self.ws()
            if not re.match(r"else\b", self.m[self.i :]):
                break
            self.i += 4
            self.ws()
            chained = re.match(r"if\s*\(", self.m[self.i :])
            if chained:
                self.i += 2
                _m, cond = self.paren()
                stmt.branches.append((" ".join(cond.split()), self.sub()))
            else:
                stmt.branches.append(("sinon", self.sub()))
                break
        return stmt

    def loop(self) -> Stmt:
        masked, text = self.paren()
        stmt = Stmt("loop", " ".join(text.split()), self.events(masked))
        stmt.body = self.sub()
        return stmt

    def do(self) -> Stmt:
        body = self.sub()
        self.ws()
        text = ""
        masked = ""
        if re.match(r"while\b", self.m[self.i :]):
            self.i += 5
            masked, text = self.paren()
            self.ws()
            if self.i < self.n and self.m[self.i] == ";":
                self.i += 1
        stmt = Stmt("loop", " ".join(text.split()), self.events(masked))
        stmt.body = body
        return stmt

    def try_(self) -> Stmt:
        stmt = Stmt("try")
        stmt.branches.append(("try", self.sub()))
        while True:
            self.ws()
            if re.match(r"catch\b", self.m[self.i :]):
                self.i += 5
                _m, text = self.paren()
                stmt.branches.append((f"catch {' '.join(text.split())}", self.sub()))
            elif re.match(r"finally\b", self.m[self.i :]):
                self.i += 7
                stmt.branches.append(("finally", self.sub()))
            else:
                break
        return stmt

    def switch(self) -> Stmt:
        start = self.i
        brace = self.m.find("{", start)
        if brace < 0:
            self.i = self.n
            return Stmt("simple")
        expression = " ".join(self.c[start:brace].split())
        stmt = Stmt("switch", expression, self.events(self.m[start:brace]))
        self.i = brace + 1
        while True:
            self.ws()
            if self.i >= self.n:
                break
            if self.m[self.i] == "}":
                self.i += 1
                break
            if re.match(r"when\b", self.m[self.i :]):
                open_at = self.m.find("{", self.i)
                if open_at < 0:
                    self.i = self.n
                    break
                label = " ".join(self.c[self.i : open_at].split())
                self.i = open_at + 1
                stmt.branches.append((label, self.block(True)))
            else:
                self.i += 1
        return stmt


def statements(model: ApexClass, method: ApexMethod) -> list[Stmt]:
    if method.stmts is None:
        method.stmts = _Parser(method, set(model.methods)).block(False)
    return method.stmts


def significant(block: list[Stmt]) -> list[Stmt]:
    """Garde les instructions qui portent un appel, une requête, une écriture, une décision ou une sortie."""

    kept: list[Stmt] = []
    for stmt in block:
        if stmt.kind in {"simple", "return", "throw"}:
            if stmt.events or stmt.kind != "simple":
                kept.append(Stmt(stmt.kind, stmt.text, stmt.events))
            continue
        copy = Stmt(stmt.kind, stmt.text, stmt.events)
        copy.body = significant(stmt.body)
        copy.branches = [(label, significant(inner)) for label, inner in stmt.branches]
        has_content = bool(copy.events or copy.body or any(inner for _label, inner in copy.branches))
        if has_content:
            kept.append(copy)
    return kept

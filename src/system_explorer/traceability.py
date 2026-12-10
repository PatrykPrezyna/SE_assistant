"""The Traceability view (spec 0040).

Its members are not kept by hand or by a method activity: every read
works them out from the current model, in five columns from the
stakeholders to the verification, and keeps the positions the team saved.
The logical components (the chunks of the Architecture package) are not
on the trace unless one satisfies a requirement (spec 0062).
"""

VIEW_ID = "traceability"
KIND = "traceability"
NAME = "Traceability"
DESCRIPTION = (
    "From each stakeholder to the needs, the system requirements, the "
    "elements that satisfy them, and their verification."
)

COLUMNS = ("stakeholders", "needs", "requirements", "elements", "verification")
LEFT = 40
TOP = 40
COLUMN_GAP = 420
ROW = 150
# A role inside the team that develops the product: not on the trace
# (spec 0058).
INTERNAL_CATEGORY = "InternalStakeholder"
# The package of the logical components (system_architecture.py). A part
# definition in it is on the trace only when it satisfies a requirement
# (spec 0062).
ARCHITECTURE_PACKAGE = "Architecture"


def is_traceability(data):
    return isinstance(data, dict) and data.get("kind") == KIND


def new_view():
    return {
        "version": 1,
        "name": NAME,
        "description": DESCRIPTION,
        "kind": KIND,
        "elements": [],
        "nodes": {},
        "hiddenEdges": [],
        "view": None,
        "options": {},
    }


def _in_package(node, word):
    path = node.get("packagePath") or node.get("package") or ""
    return any(word in part.lower() for part in path.split("::"))


def _in_named_package(node, name):
    path = node.get("packagePath") or node.get("package") or ""
    return name in path.split("::")


def left_out(model):
    """Node ids the trace leaves out: every stakeholder that specializes
    `InternalStakeholder` and a need stated only by them (spec 0058), and
    every logical component that satisfies no requirement (spec 0062)."""
    nodes = [n for n in model.get("nodes") or [] if not n.get("usageOwner")]
    by_id = {n["id"]: n for n in nodes}
    edges = [e for e in model.get("edges") or []
             if e.get("from") in by_id and e.get("to") in by_id]
    supers = {}
    stated_by = {}
    for e in edges:
        if e.get("kind") == "specialization":
            supers.setdefault(e["from"], []).append(e["to"])
        elif e.get("kind") == "stakeholder":
            stated_by.setdefault(e["from"], set()).add(e["to"])

    def internal(nid, seen):
        for parent in supers.get(nid, []):
            if parent in seen:
                continue
            seen.add(parent)
            if by_id[parent].get("name") == INTERNAL_CATEGORY:
                return True
            if internal(parent, seen):
                return True
        return False

    people = {nid for nid in by_id if internal(nid, set())}
    needs = {nid for nid, names in stated_by.items() if names <= people}
    satisfiers = {e["from"] for e in edges if e.get("kind") == "satisfy"}
    components = {
        n["id"] for n in nodes
        if n.get("kind") == "part def" and n["id"] not in satisfiers
        and _in_named_package(n, ARCHITECTURE_PACKAGE)}
    return people | needs | components


def columns(model):
    """The members of each column, as lists of node ids in reading order."""
    nodes = [n for n in model.get("nodes") or [] if not n.get("usageOwner")]
    by_id = {n["id"]: n for n in nodes}
    order = {n["id"]: i for i, n in enumerate(nodes)}
    edges = [e for e in model.get("edges") or []
             if e.get("from") in by_id and e.get("to") in by_id]

    def sources(kind):
        return {e["from"] for e in edges if e.get("kind") == kind}

    def targets(kind):
        return {e["to"] for e in edges if e.get("kind") == kind}

    typed_by = targets("typing")
    named_stakeholders = targets("stakeholder")
    states_stakeholder = sources("stakeholder")
    satisfiers = sources("satisfy")
    supers = {}
    for e in edges:
        if e.get("kind") == "specialization":
            supers.setdefault(e["from"], []).append(e["to"])

    def specializes_stakeholder(nid, seen=None):
        seen = seen or set()
        for parent in supers.get(nid, []):
            if parent in seen:
                continue
            seen.add(parent)
            if by_id[parent].get("name") == "Stakeholder":
                return True
            if specializes_stakeholder(parent, seen):
                return True
        return False
    skipped = left_out(model)
    verifiers = sources("verify")

    def kind(node):
        return node.get("kind") or ""

    def is_requirement(node):
        if not kind(node).startswith("requirement"):
            return False
        # a definition other requirements are typed by is a category,
        # not a requirement of its own
        return not (kind(node) == "requirement def" and node["id"] in typed_by)

    picked = {name: [] for name in COLUMNS}
    for node in nodes:
        nid = node["id"]
        k = kind(node)
        if nid in skipped:
            continue
        if k.startswith("verification") or nid in verifiers:
            picked["verification"].append(nid)
        elif is_requirement(node):
            if nid in states_stakeholder or _in_package(node, "need"):
                picked["needs"].append(nid)
            else:
                picked["requirements"].append(nid)
        elif nid in named_stakeholders or (
                k in ("part def", "actor def") and not node.get("abstract")
                and specializes_stakeholder(nid)):
            picked["stakeholders"].append(nid)
        elif nid in satisfiers:
            picked["elements"].append(nid)

    # needs follow the stakeholder they name, requirements the need they
    # derive from, so a trace reads across the columns
    def follow(members, anchor_column, edge_kind):
        rank = {nid: i for i, nid in enumerate(picked[anchor_column])}
        first = {}
        for e in edges:
            if e.get("kind") == edge_kind and e["to"] in rank:
                current = first.get(e["from"])
                if current is None or rank[e["to"]] < current:
                    first[e["from"]] = rank[e["to"]]
        return sorted(members, key=lambda nid: (
            first.get(nid, len(rank)), order[nid]))

    picked["needs"] = follow(picked["needs"], "stakeholders", "stakeholder")
    picked["requirements"] = follow(
        picked["requirements"], "needs", "derive")
    return picked


def _point(value):
    if not isinstance(value, dict):
        return None
    x, y = value.get("x"), value.get("y")
    if isinstance(x, bool) or isinstance(y, bool):
        return None
    if isinstance(x, (int, float)) and isinstance(y, (int, float)):
        return {"x": x, "y": y}
    return None


def compute(model, data):
    """`data` (a saved traceability view) with its members worked out from
    `model`. Saved positions stay; a new member goes to the bottom of its
    column; extras added with Show related stay while they are in the model.
    """
    view = dict(new_view())
    if isinstance(data, dict):
        view.update(data)
    view["kind"] = KIND
    if not isinstance(view.get("name"), str) or not view["name"].strip():
        view["name"] = NAME
    if not isinstance(view.get("description"), str) or not view["description"].strip():
        view["description"] = DESCRIPTION
    if model is None:
        return view
    known = {n["id"] for n in model.get("nodes") or []}
    saved_nodes = view.get("nodes") if isinstance(view.get("nodes"), dict) else {}
    picked = columns(model)
    skipped = left_out(model)

    elements = []
    nodes = {}
    for index, name in enumerate(COLUMNS):
        x = LEFT + index * COLUMN_GAP
        kept = [_point(saved_nodes.get(nid)) for nid in picked[name]]
        bottom = max((p["y"] for p in kept if p), default=None)
        y = TOP if bottom is None else bottom + ROW
        for nid, point in zip(picked[name], kept):
            elements.append(nid)
            if point is None:
                point = {"x": x, "y": y}
                y += ROW
            nodes[nid] = point
    for nid in view.get("elements") or []:
        if (isinstance(nid, str) and nid in known and nid not in nodes
                and nid not in skipped):
            elements.append(nid)
            point = _point(saved_nodes.get(nid))
            if point is not None:
                nodes[nid] = point
    view["elements"] = elements
    view["nodes"] = nodes
    return view

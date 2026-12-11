"""The project overview (spec 0048).

`overview.json` sits beside `layout.json`. It holds what a person typed
about the project (a picture, a short description, the other models of
the same product) and what a connector last reported about each of those
models (how it is connected, when it last synchronized, how many
artifacts were exchanged). The status counts are not stored: every read
works them out from the model.
"""

import hashlib
import json
import re
from datetime import datetime, timezone
from pathlib import Path

from . import system_element, traceability

FILE = "overview.json"
VERSION = 1

NAME_MAX = 80
WORD_MAX = 40
SUMMARY_MAX = 400
URL_MAX = 500
MAX_CONNECTIONS = 24
ARTIFACTS_MAX = 10_000_000

# No SVG: opened on its own address, an SVG file can run script.
IMAGE_TYPES = (".png", ".jpg", ".jpeg", ".gif", ".webp")

# A link is opened by a click on the page, so a scheme that runs script
# in the page, or that names the page's own data, is never stored.
REFUSED_SCHEMES = ("javascript", "data", "vbscript", "blob", "about")

DECLARED = ("name", "tool", "discipline", "url")
REPORTED = ("via", "lastSync", "artifacts")

# Every report a connector made, newest first, like a commit log.
HISTORY_MAX = 50
MESSAGE_MAX = 200

# A baseline is the state of the project at a meeting or a review, kept
# so that progress can be told against it.
BASELINES_DIR = "baselines"
MAX_BASELINES = 60
REPORT_NAMES = 8


class OverviewError(ValueError):
    """A refused operation. The message is shown to the person."""


def path_for(folder):
    return Path(folder) / FILE


def empty():
    return {"version": VERSION, "image": "", "summary": "", "connections": []}


def _text(value, limit):
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]


def _count(value):
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if 0 <= value <= ARTIFACTS_MAX else None


def _time(value):
    """An ISO 8601 time as UTC text, or None."""
    if not isinstance(value, str) or not value.strip():
        return None
    try:
        when = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=timezone.utc)
    return when.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def link_problem(url):
    """Why `url` cannot be a card's link, or None when it can."""
    if not isinstance(url, str):
        return "The link must be text."
    if len(url) > URL_MAX:
        return f"The link is longer than {URL_MAX} characters."
    if any(ord(ch) < 32 or ord(ch) == 127 for ch in url):
        return "The link contains a character that cannot be in a link."
    text = url.strip()
    if not text:
        return None
    scheme = re.match(r"^\s*([A-Za-z][A-Za-z0-9+.\-]*)\s*:", text)
    if scheme:
        name = scheme.group(1).lower()
        if name in REFUSED_SCHEMES:
            return f"A {name}: link cannot be opened from here."
        if len(name) < 2:
            # one letter is a drive (C:\...), not an application
            return "A file link must stay inside the project folder."
        return None
    # no scheme: a file in the project folder
    if text.startswith(("/", "\\")) or ".." in re.split(r"[\\/]", text):
        return "A file link must stay inside the project folder."
    return None


def image_problem(image):
    if not isinstance(image, str):
        return "The picture must be a file name."
    text = image.strip()
    if not text:
        return None
    if len(text) > URL_MAX:
        return "The picture's path is too long."
    if re.match(r"^[A-Za-z][A-Za-z0-9+.\-]*:", text) or text.startswith(("/", "\\")):
        return "The picture must be a file inside the project folder."
    if ".." in re.split(r"[\\/]", text):
        return "The picture must be a file inside the project folder."
    if not text.lower().endswith(IMAGE_TYPES):
        return "The picture must be a PNG, JPEG, GIF or WebP file."
    return None


# A picture dropped on the page (spec 0051) is kept in the project folder,
# so the project carries it like any other file.
PICTURES_DIR = "pictures"
PICTURE_MAX = 5 * 1024 * 1024


def picture_type(data):
    """The file extension the bytes of a picture call for, or None.

    The type comes from the bytes, not from the name a browser sent, so
    a file that is not one of the four image types is never kept.
    """
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data.startswith((b"GIF87a", b"GIF89a")):
        return ".gif"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def save_picture(folder, name, data):
    """Write a dropped picture under `pictures/`; return its relative path.

    The same bytes under the same name are not written twice; a different
    picture with a name already taken gets a number.
    """
    if not isinstance(data, (bytes, bytearray)) or not data:
        raise OverviewError("The picture is empty.")
    if len(data) > PICTURE_MAX:
        raise OverviewError(
            f"The picture is larger than {PICTURE_MAX // (1024 * 1024)} MB.")
    ext = picture_type(bytes(data))
    if ext is None:
        raise OverviewError("The picture must be a PNG, JPEG, GIF or WebP file.")
    stem = Path(name if isinstance(name, str) else "").stem
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", stem).strip("-_")[:40] or "picture"
    target_dir = Path(folder) / PICTURES_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    candidate, n = f"{stem}{ext}", 2
    while (target_dir / candidate).exists():
        if (target_dir / candidate).read_bytes() == bytes(data):
            break
        candidate = f"{stem}-{n}{ext}"
        n += 1
    (target_dir / candidate).write_bytes(bytes(data))
    return f"{PICTURES_DIR}/{candidate}"


def _slug(name):
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:40] or "model"


def _clean_connection(raw):
    """One stored card, with anything unreadable dropped. None if unusable."""
    if not isinstance(raw, dict):
        return None
    cid = raw.get("id")
    name = _text(raw.get("name"), NAME_MAX)
    if not isinstance(cid, str) or not re.fullmatch(r"[a-z0-9][a-z0-9\-]{0,47}", cid):
        return None
    if not name:
        return None
    url = raw.get("url") if isinstance(raw.get("url"), str) else ""
    if link_problem(url):
        url = ""
    card = {
        "id": cid,
        "name": name,
        "tool": _text(raw.get("tool"), WORD_MAX),
        "discipline": _text(raw.get("discipline"), WORD_MAX),
        "url": url.strip(),
    }
    history = []
    seen = set()
    for item in raw.get("history") if isinstance(raw.get("history"), list) else []:
        entry = _clean_entry(cid, item)
        if entry and entry["id"] not in seen:
            seen.add(entry["id"])
            history.append(entry)
    if not history:
        # a file from before the history was kept, or one written by hand
        entry = _clean_entry(cid, {
            "at": raw.get("lastSync"), "via": raw.get("via"),
            "artifacts": raw.get("artifacts")})
        if entry:
            history.append(entry)
    _set_history(card, history)
    return card


def _entry_id(card_id, when, via, artifacts, message):
    """A short name for one report, the way a commit has one."""
    text = json.dumps([card_id, when, via, artifacts, message])
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:7]


def _clean_entry(card_id, raw):
    if not isinstance(raw, dict):
        return None
    when = _time(raw.get("at"))
    if when is None:
        return None
    entry = {"at": when, "via": _text(raw.get("via"), WORD_MAX)}
    count = _count(raw.get("artifacts"))
    if count is not None:
        entry["artifacts"] = count
    entry["message"] = _text(raw.get("message"), MESSAGE_MAX)
    entry["id"] = _entry_id(card_id, when, entry["via"], count, entry["message"])
    return entry


def _set_history(card, history):
    """Keep the log newest first; the card says what its newest report said."""
    history = sorted(history, key=lambda e: e["at"], reverse=True)[:HISTORY_MAX]
    for key in REPORTED:
        card.pop(key, None)
    card.pop("history", None)
    if history:
        head = history[0]
        card["via"] = head["via"]
        card["lastSync"] = head["at"]
        if "artifacts" in head:
            card["artifacts"] = head["artifacts"]
        card["history"] = history


def clean(data):
    """`data` as a well-formed overview. Never raises."""
    out = empty()
    if not isinstance(data, dict):
        return out
    image = data.get("image")
    if isinstance(image, str) and not image_problem(image):
        out["image"] = image.strip()
    out["summary"] = _text(data.get("summary"), SUMMARY_MAX)
    seen = set()
    for raw in data.get("connections") or []:
        card = _clean_connection(raw)
        if card and card["id"] not in seen and len(seen) < MAX_CONNECTIONS:
            seen.add(card["id"])
            out["connections"].append(card)
    return out


def load(folder):
    """The stored overview of `folder`. A missing or broken file is empty."""
    try:
        data = json.loads(path_for(folder).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return empty()
    return clean(data)


def now_text():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def apply(data, op, now=None):
    """`data` after one operation. Raises OverviewError when it is refused.

    Each operation changes only its own fields, so a connector's report
    and a person's edit do not overwrite each other.
    """
    data = clean(data)
    if not isinstance(op, dict):
        raise OverviewError("The request must be a JSON object.")
    kind = op.get("op")
    cards = data["connections"]
    by_id = {card["id"]: card for card in cards}

    if kind == "describe":
        if "summary" in op:
            if not isinstance(op["summary"], str):
                raise OverviewError("The description must be text.")
            if len(op["summary"].strip()) > SUMMARY_MAX:
                raise OverviewError(
                    f"The description is longer than {SUMMARY_MAX} characters.")
            data["summary"] = _text(op["summary"], SUMMARY_MAX)
        if "image" in op:
            problem = image_problem(op["image"])
            if problem:
                raise OverviewError(problem)
            data["image"] = op["image"].strip()
        return data

    if kind == "connect":
        raw = op.get("connection")
        if not isinstance(raw, dict):
            raise OverviewError("Name the connected model.")
        name = _text(raw.get("name"), NAME_MAX + 1)
        if not name:
            raise OverviewError("Give the connected model a name.")
        if len(name) > NAME_MAX:
            raise OverviewError(f"The name is longer than {NAME_MAX} characters.")
        url = raw.get("url", "")
        problem = link_problem(url)
        if problem:
            raise OverviewError(problem)
        cid = raw.get("id")
        if cid:
            if cid not in by_id:
                raise OverviewError("That connected model is no longer listed.")
            card = by_id[cid]
        else:
            if len(cards) >= MAX_CONNECTIONS:
                raise OverviewError(
                    f"A project lists at most {MAX_CONNECTIONS} connected models.")
            base = _slug(name)
            cid, n = base, 2
            while cid in by_id:
                cid = f"{base[:36]}-{n}"
                n += 1
            card = {"id": cid}
            cards.append(card)
        card["name"] = name
        card["tool"] = _text(raw.get("tool"), WORD_MAX)
        card["discipline"] = _text(raw.get("discipline"), WORD_MAX)
        card["url"] = url.strip()
        return data

    if kind == "disconnect":
        cid = op.get("id")
        if cid not in by_id:
            raise OverviewError("That connected model is no longer listed.")
        data["connections"] = [card for card in cards if card["id"] != cid]
        return data

    if kind == "sync":
        cid = op.get("id")
        if not isinstance(cid, str) or cid not in by_id:
            raise OverviewError("No connected model has that id.")
        card = by_id[cid]
        if "at" in op:
            when = _time(op["at"])
            if when is None:
                raise OverviewError("`at` must be an ISO 8601 time.")
        else:
            when = now or now_text()
        report = {"at": when, "via": op.get("via")}
        if "artifacts" in op:
            if _count(op["artifacts"]) is None:
                raise OverviewError("`artifacts` must be a whole number, 0 or more.")
            report["artifacts"] = op["artifacts"]
        if "message" in op:
            if not isinstance(op["message"], str):
                raise OverviewError("`message` must be text.")
            report["message"] = op["message"]
        entry = _clean_entry(cid, report)
        history = [e for e in card.get("history") or [] if e["id"] != entry["id"]]
        _set_history(card, [entry] + history)
        return data

    raise OverviewError("Unknown operation.")


def save(folder, data):
    target = path_for(folder)
    target.write_text(json.dumps(clean(data), indent=2) + "\n", encoding="utf-8")
    return target


def status(model):
    """How far the trace goes, counted from the model (spec 0040 groups)."""
    if not isinstance(model, dict):
        model = {}
    picked = traceability.columns(model)
    known = {n["id"] for n in model.get("nodes") or [] if not n.get("usageOwner")}
    edges = [e for e in model.get("edges") or []
             if e.get("from") in known and e.get("to") in known]

    def targets(kind, among):
        return {e["to"] for e in edges if e.get("kind") == kind} & set(among)

    stakeholders = picked["stakeholders"]
    needs = picked["needs"]
    requirements = picked["requirements"]
    return {
        "elements": len(known),
        "stakeholders": {
            "total": len(stakeholders),
            "done": len(targets("stakeholder", stakeholders)),
        },
        "needs": {
            "total": len(needs),
            "done": len(targets("derive", needs)),
        },
        "satisfied": {
            "total": len(requirements),
            "done": len(targets("satisfy", requirements)),
        },
        "verified": {
            "total": len(requirements),
            "done": len(targets("verify", requirements)),
        },
        "warnings": len(model.get("warnings") or []),
    }


def model_files(paths):
    """How many model files there are and when one last changed."""
    latest = None
    count = 0
    for p in paths or []:
        try:
            changed = Path(p).stat().st_mtime
        except OSError:
            continue
        count += 1
        latest = changed if latest is None else max(latest, changed)
    stamp = None
    if latest is not None:
        stamp = datetime.fromtimestamp(latest, timezone.utc).strftime(
            "%Y-%m-%dT%H:%M:%SZ")
    return {"count": count, "lastChanged": stamp}


# ---- what changed (spec 0049) ----

FACTS_MAX = 8        # link facts kept per element in a snapshot
FACT_CHARS = 80
CONTEXT_FACTS = 2    # facts shown beside an added or removed element
CONTEXT_CHANGES = 3  # links gained or lost shown beside a changed element


def _facts(model):
    """Short phrases that place each element: `{id: ["need of Nurse", ...]}`.

    The most telling first: whose need it is, what it is derived from or
    satisfies, what it is part of; then what it specializes, involves,
    connects to and has as parts (spec 0070).
    """
    names = {}
    for n in model.get("nodes") or []:
        if isinstance(n, dict) and isinstance(n.get("id"), str):
            names[n["id"]] = n.get("name") or n["id"]

    def name(nid):
        return names.get(nid) or nid.rsplit("::", 1)[-1]

    found = {}

    def add(nid, rank, text):
        found.setdefault(nid, set()).add((rank, text[:FACT_CHARS]))

    for e in model.get("edges") or []:
        if not isinstance(e, dict):
            continue
        kind, a, b = e.get("kind"), e.get("from"), e.get("to")
        if not isinstance(a, str) or not isinstance(b, str):
            continue
        if kind == "stakeholder":
            add(a, 0, f"need of {name(b)}")
        elif kind == "derive":
            add(a, 1, f"derived from {name(b)}")
        elif kind == "satisfy":
            add(a, 2, f"satisfies {name(b)}")
        elif kind == "verify":
            add(a, 3, f"verifies {name(b)}")
        elif kind == "composition" and e.get("usageId"):
            # one of these per part usage: owner -> the part's type
            add(b, 4, f"part of {name(a)}")
            add(a, 8, f"has part {e.get('label') or name(b)}")
        elif kind == "specialization":
            add(a, 5, f"specializes {name(b)}")
        elif kind == "association":
            add(a, 6, f"involves {name(b)}")
        elif kind == "connector":
            add(a, 7, f"connected to {name(b)}")
            add(b, 7, f"connected to {name(a)}")
    return {nid: [text for _rank, text in sorted(items)][:FACTS_MAX]
            for nid, items in found.items()}


def snapshot(model):
    """A fingerprint of every element: `{id: [name, kind, hash, facts]}`.

    The hash covers the element as parsed and the links that leave it,
    so a new satisfy or derive line marks the element as changed. The
    facts are short phrases that place the element ("part of Pump",
    "need of Nurse"); the list of changes shows them (spec 0070).
    """
    if not isinstance(model, dict):
        return {}
    links = {}
    for e in model.get("edges") or []:
        links.setdefault(e.get("from"), []).append(
            [e.get("kind"), e.get("to"), e.get("label")])
    facts = _facts(model)
    out = {}
    for n in model.get("nodes") or []:
        nid = n.get("id")
        if not isinstance(nid, str) or n.get("usageOwner"):
            continue
        text = json.dumps([n, sorted(links.get(nid, []), key=json.dumps)],
                          sort_keys=True, default=str)
        out[nid] = [n.get("name") or nid, n.get("kind") or "",
                    hashlib.sha1(text.encode("utf-8")).hexdigest()[:10],
                    facts.get(nid, [])]
    return out


def _snapshot_ok(value):
    """Entries of three (before spec 0070) or four; facts None when unknown."""
    if not isinstance(value, dict):
        return {}
    out = {}
    for k, v in value.items():
        if not isinstance(k, str) or not isinstance(v, list) or len(v) not in (3, 4):
            continue
        facts = None
        if len(v) == 4 and isinstance(v[3], list):
            facts = [f for f in v[3] if isinstance(f, str)]
        out[k] = [v[0], v[1], v[2], facts]
    return out


def change_context(old_facts, new_facts):
    """What a changed element gained and lost, in words (spec 0070)."""
    if old_facts is None or new_facts is None:
        return ", ".join((new_facts or [])[:CONTEXT_FACTS])
    parts = ["now " + f for f in new_facts if f not in old_facts]
    parts += ["no longer " + f for f in old_facts if f not in new_facts]
    if not parts:
        return "details edited"
    if len(parts) > CONTEXT_CHANGES:
        parts = parts[:CONTEXT_CHANGES - 1] + [
            "%d more link changes" % (len(parts) - CONTEXT_CHANGES + 1)]
    return ", ".join(parts)


def diff(old, new):
    """Elements added, removed and changed between two snapshots.

    Each row has a `context`: where an added or removed element sits,
    or what links a changed one gained and lost (spec 0070).
    """
    old, new = _snapshot_ok(old), _snapshot_ok(new)

    def row(i, source, context):
        return {"id": i, "name": source[i][0], "kind": source[i][1],
                "context": context}

    def placed(i, source):
        return ", ".join((source[i][3] or [])[:CONTEXT_FACTS])

    def ordered(items):
        return sorted(items, key=lambda r: (r["kind"], r["name"].lower(), r["id"]))

    return {
        "added": ordered([row(i, new, placed(i, new)) for i in new if i not in old]),
        "removed": ordered([row(i, old, placed(i, old)) for i in old if i not in new]),
        "changed": ordered([row(i, new, change_context(old[i][3], new[i][3]))
                            for i in new if i in old and new[i][2] != old[i][2]]),
    }


# ---- baselines (spec 0049) ----

def _baseline_id_ok(value):
    return isinstance(value, str) and bool(
        re.fullmatch(r"[0-9]{8}-[0-9]{6}(-[a-z0-9\-]{1,40})?", value))


def baselines_dir(folder):
    return Path(folder) / BASELINES_DIR


def list_baselines(folder):
    """`[{id, name, at}]`, newest first. A file that cannot be read is skipped."""
    found = []
    directory = baselines_dir(folder)
    if not directory.is_dir():
        return found
    for path in directory.glob("*.json"):
        if not _baseline_id_ok(path.stem):
            continue
        try:
            record = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        when = _time(record.get("at")) if isinstance(record, dict) else None
        if when is None:
            continue
        found.append({"id": path.stem,
                      "name": _text(record.get("name"), NAME_MAX) or path.stem,
                      "at": when})
    return sorted(found, key=lambda b: (b["at"], b["id"]), reverse=True)


def load_baseline(folder, baseline_id):
    """One baseline in full, or None."""
    if not _baseline_id_ok(baseline_id):
        return None
    try:
        record = json.loads(
            (baselines_dir(folder) / f"{baseline_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(record, dict) or _time(record.get("at")) is None:
        return None
    return {
        "id": baseline_id,
        "name": _text(record.get("name"), NAME_MAX) or baseline_id,
        "at": _time(record.get("at")),
        "status": record.get("status") if isinstance(record.get("status"), dict) else {},
        "snapshot": _snapshot_ok(record.get("snapshot")),
    }


def create_baseline(folder, name, model, now=None):
    """Write the state of the model as a baseline. Returns (record, path)."""
    if not isinstance(name, str) or not _text(name, NAME_MAX + 1):
        raise OverviewError("Give the baseline a name, such as the meeting.")
    name = _text(name, NAME_MAX + 1)
    if len(name) > NAME_MAX:
        raise OverviewError(f"The name is longer than {NAME_MAX} characters.")
    if len(list_baselines(folder)) >= MAX_BASELINES:
        raise OverviewError(f"A project keeps at most {MAX_BASELINES} baselines.")
    when = _time(now) or now_text()
    stamp = re.sub(r"[^0-9]", "", when)            # 20261209103000
    base = f"{stamp[:8]}-{stamp[8:14]}"
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40]
    baseline_id = f"{base}-{slug}" if slug else base
    directory = baselines_dir(folder)
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{baseline_id}.json"
    if target.exists():
        raise OverviewError("A baseline of that name was set this very second.")
    record = {"version": VERSION, "name": name, "at": when,
              "status": status(model), "snapshot": snapshot(model)}
    target.write_text(json.dumps(record, indent=1) + "\n", encoding="utf-8")
    return dict(record, id=baseline_id), target


def changes_since(folder, model, baseline_id=None):
    """What changed since a baseline (the newest when none is named), or None."""
    listed = list_baselines(folder)
    if not listed:
        return None
    wanted = baseline_id if any(b["id"] == baseline_id for b in listed) else listed[0]["id"]
    record = load_baseline(folder, wanted)
    if record is None:
        return None
    result = diff(record["snapshot"], snapshot(model))
    result["since"] = {"id": record["id"], "name": record["name"], "at": record["at"]}
    result["status"] = record["status"]
    return result


# ---- method progress (spec 0049) ----

def method_progress(folder):
    """The guided activities in order, each done, open, next or later.

    An optional addition (spec 0059) is done, open, or optional.

    None when the assistant package is not installed. The state files
    under process/ are only read.
    """
    try:
        from assistant.activities import ACTIVITIES
        from assistant.agent import activity_state
    except Exception:  # the explorer runs without the assistant
        return None
    rows = []
    current_found = False
    for activity in ACTIVITIES:
        try:
            state = activity_state(folder, activity)
        except Exception:
            state = None
        rules = [r for r in (state or {}).get("exit") or [] if isinstance(r, dict)]
        done = bool(state) and state.get("status") == "done"
        optional = bool(getattr(activity, "optional", False))
        if done:
            step = "done"
        elif optional:
            # an addition is never where the work continues (spec 0059)
            step = "open" if state else "optional"
        elif not current_found:
            step = "open" if state else "next"
            current_found = True
        else:
            step = "open" if state else "later"
        rows.append({
            "id": activity.id,
            "name": activity.name,
            "status": step,
            "rules": {"total": len(rules),
                      "met": sum(1 for r in rules if r.get("met") is True)},
            "view": activity.view_id or "",
            "optional": optional,
        })
    return rows


# ---- what needs attention, in words (the page and the report agree) ----

GAPS = (
    ("stakeholders", "stakeholder", "stakeholders", "has no need yet", "have no need yet"),
    ("needs", "need", "needs", "has no requirement derived from them",
     "have no requirement derived from them"),
    ("satisfied", "requirement", "requirements", "is not satisfied by an element",
     "are not satisfied by an element"),
    ("verified", "requirement", "requirements", "has no verification",
     "have no verification"),
)


def attention(data, warnings):
    """The gaps in the trace, the models that are behind, and the warnings."""
    items = []
    for card in data.get("connections") or []:
        if card.get("behind"):
            items.append(f"{card['name']}: the model changed since the last synchronization")
    counts = data.get("status") or {}
    for key, one, many, missing_one, missing_many in GAPS:
        part = counts.get(key) or {}
        total, done = part.get("total") or 0, part.get("done") or 0
        gap = total - done
        if gap > 0:
            items.append(f"{gap} of {total} {one if total == 1 else many} "
                         f"{missing_one if gap == 1 else missing_many}")
    items.extend(str(w) for w in warnings or [])
    return items


def payload(folder, model, model_paths, local_folder=None, since=None):
    """What the Overview page reads."""
    data = load(folder)
    files = model_files(model_paths)
    changed = files["lastChanged"]
    for card in data["connections"]:
        last = card.get("lastSync")
        # ISO 8601 UTC text of one shape compares in time order
        card["behind"] = bool(last and changed and changed > last)
    data["status"] = status(model)
    data["files"] = files
    data["snapshot"] = snapshot(model)
    data["baselines"] = list_baselines(folder)
    data["changes"] = changes_since(folder, model, since)
    data["method"] = method_progress(folder)
    system = system_info(folder, model)
    if system:
        # the description is the doc of the system part def (spec 0063)
        data["system"] = system
        data["summary"] = system["doc"]
    if local_folder is not None:
        data["folder"] = str(local_folder)
    return data


def system_info(folder, model):
    """The project's system part def: name, doc, and whether it can be edited.

    None when the project names no system, or when the model no longer
    defines it (then the description stored in overview.json is shown).
    """
    name = system_element.name_of(folder)
    if not name:
        return None
    doc = system_element.read_doc(model, name)
    if doc is None:
        return None
    return {"name": name, "doc": doc,
            "editable": bool(system_element.defined_by_hand(folder, name))}


def project_description(folder, model=None):
    """What the project is about, as the Overview shows it, or "".

    The doc of the system part def (spec 0063), or, for a project that
    names no system, the description in overview.json. Describe the
    project (spec 0083) is done when this is not empty. `model` is the
    parsed folder; it is parsed here when not given.
    """
    folder = Path(folder)
    if system_element.name_of(folder):
        if model is None:
            from .app import load_folder  # app imports this module
            try:
                model, _paths = load_folder(folder)
            except Exception:  # a model that does not parse has no doc
                model = None
        info = system_info(folder, model) if model is not None else None
        if info:
            return info["doc"] or ""
    try:
        return _text(load(folder).get("summary"), SUMMARY_MAX)
    except Exception:  # an unreadable overview.json describes nothing
        return ""


def report_data(folder, model, model_paths, project_name, since=None, now=None):
    """Everything the progress report says, as plain data (spec 0049)."""
    data = payload(folder, model, model_paths, since=since)
    changes = data["changes"]
    start = changes["since"]["at"] if changes else ""
    syncs = []
    for card in data["connections"]:
        log = [e for e in card.get("history") or [] if e["at"] > start]
        syncs.append({
            "name": card["name"],
            "tool": card.get("tool") or "",
            "discipline": card.get("discipline") or "",
            "lastSync": card.get("lastSync") or "",
            "via": card.get("via") or "",
            "behind": card["behind"],
            "reports": log,
        })
    return {
        "project": _text(project_name, NAME_MAX) or "Project",
        "summary": data["summary"],
        "generated": _time(now) or now_text(),
        "since": changes["since"] if changes else None,
        "status": data["status"],
        "statusThen": changes["status"] if changes else None,
        "changes": ({k: changes[k] for k in ("added", "changed", "removed")}
                    if changes else None),
        "method": data["method"],
        "connections": syncs,
        "attention": attention(data, (model or {}).get("warnings")),
        "files": data["files"],
    }

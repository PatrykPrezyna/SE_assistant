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

from . import traceability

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

def snapshot(model):
    """A fingerprint of every element: `{id: [name, kind, hash]}`.

    The hash covers the element as parsed and the links that leave it,
    so a new satisfy or derive line marks the element as changed.
    """
    if not isinstance(model, dict):
        return {}
    links = {}
    for e in model.get("edges") or []:
        links.setdefault(e.get("from"), []).append(
            [e.get("kind"), e.get("to"), e.get("label")])
    out = {}
    for n in model.get("nodes") or []:
        nid = n.get("id")
        if not isinstance(nid, str) or n.get("usageOwner"):
            continue
        text = json.dumps([n, sorted(links.get(nid, []), key=json.dumps)],
                          sort_keys=True, default=str)
        out[nid] = [n.get("name") or nid, n.get("kind") or "",
                    hashlib.sha1(text.encode("utf-8")).hexdigest()[:10]]
    return out


def _snapshot_ok(value):
    if not isinstance(value, dict):
        return {}
    return {k: v for k, v in value.items()
            if isinstance(k, str) and isinstance(v, list) and len(v) == 3}


def diff(old, new):
    """Elements added, removed and changed between two snapshots."""
    old, new = _snapshot_ok(old), _snapshot_ok(new)

    def rows(ids, source):
        items = [{"id": i, "name": source[i][0], "kind": source[i][1]} for i in ids]
        return sorted(items, key=lambda r: (r["kind"], r["name"].lower(), r["id"]))

    return {
        "added": rows([i for i in new if i not in old], new),
        "removed": rows([i for i in old if i not in new], old),
        "changed": rows([i for i in new if i in old and new[i][2] != old[i][2]], new),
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
        if done:
            step = "done"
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
    if local_folder is not None:
        data["folder"] = str(local_folder)
    return data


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

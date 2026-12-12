"""One editor at a time, kept in this process (spec 0101).

The lease is not written to disk and is not shared with another
process. A restart, or a second instance, starts with none.
"""

import hashlib
import os
import threading
import time
from pathlib import Path

# Who opened the project. Recording a name must not make a save look stale.
_SKIP_NAMES = {"project.json"}
_SKIP_DIRS = {".git"}


def _seconds(name, default):
    raw = os.environ.get(name, "")
    try:
        value = int(str(raw).strip())
    except (TypeError, ValueError):
        return default
    if value <= 0:
        return default
    return value


def model_revision(folder):
    """A short hash of the model files in ``folder``.

    ``project.json`` and ``.git`` are left out. An empty or unreadable
    folder hashes to ``""``.
    """
    root = Path(folder) if folder else None
    if root is None or not root.is_dir():
        return ""
    digest = hashlib.sha1()
    found = False
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(root)
        if rel.name in _SKIP_NAMES or _SKIP_DIRS.intersection(rel.parts):
            continue
        try:
            data = path.read_bytes()
        except OSError:
            continue
        found = True
        digest.update(rel.as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(data)
        digest.update(b"\0")
    if not found:
        return ""
    return digest.hexdigest()[:16]


class EditLeases:
    """The leases this process is holding, keyed by project id."""

    def __init__(self):
        self._lock = threading.Lock()
        self._rows = {}
        self.now = time.monotonic

    def clear(self):
        with self._lock:
            self._rows.clear()

    def _ttl(self):
        return _seconds("LEASE_TTL_SECONDS", 60)

    def _idle(self):
        return _seconds("LEASE_IDLE_SECONDS", 900)

    def _expire(self, project_id, now):
        row = self._rows.get(project_id)
        if not row or row.get("expired"):
            return
        away = now - row["heartbeat"] > self._ttl()
        idle = now - row["edited"] > self._idle()
        if not away and not idle:
            return
        self._rows[project_id] = {
            "expired": True,
            "key": row["key"],
            "name": row["name"],
            "reason": "idle" if idle else "away",
        }

    def _live(self, project_id):
        row = self._rows.get(project_id)
        if not row or row.get("expired"):
            return None
        return row

    def _shape(self, project_id, key, row, lost=False, notice=""):
        live = row if row and not row.get("expired") else None
        return {
            "enforced": True,
            "editing": bool(live and live["key"] == key),
            "available": live is None,
            "holder": live["key"] if live else None,
            "holderName": live["name"] if live else "",
            "lost": lost,
            "notice": notice,
        }

    def _hold(self, project_id, key, name, now, refresh_edit):
        row = self._live(project_id)
        if row is None:
            self._rows[project_id] = {
                "key": key, "name": name, "heartbeat": now, "edited": now,
            }
        elif row["key"] == key:
            row["name"] = name
            row["heartbeat"] = now
            if refresh_edit:
                row["edited"] = now
        else:
            return self._shape(project_id, key, row)
        return self._shape(project_id, key, self._live(project_id))

    def acquire(self, project_id, key, name):
        """Take a free lease, or refresh this person's heartbeat.

        Does not report a lost lease. An editor who already holds it
        keeps their idle clock.
        """
        now = self.now()
        with self._lock:
            self._expire(project_id, now)
            return self._hold(project_id, key, name, now, refresh_edit=False)

    def authorize(self, project_id, key, name):
        """Take a free lease on a write, or refresh the one this person holds.

        A write is an edit, so the idle clock moves. A lease someone
        else holds is left alone.
        """
        now = self.now()
        with self._lock:
            self._expire(project_id, now)
            return self._hold(project_id, key, name, now, refresh_edit=True)

    def heartbeat(self, project_id, key, name):
        """Refresh the holder's heartbeat. Does not take a free lease."""
        now = self.now()
        with self._lock:
            self._expire(project_id, now)
            row = self._rows.get(project_id)
            lost = False
            notice = ""
            if row and row.get("expired") and row.get("key") == key:
                if row.get("reason") == "idle":
                    notice = "You stopped editing, so the project is free."
                else:
                    notice = "You were away, so the project is free."
                lost = True
                self._rows.pop(project_id, None)
                row = None
            elif row and not row.get("expired") and row.get("displacedKey") == key:
                notice = f"{row['name']} took over editing."
                lost = True
                row.pop("displacedKey", None)
                row.pop("displacedName", None)
            live = row if row and not row.get("expired") else None
            if live and live["key"] == key:
                live["name"] = name or live["name"]
                live["heartbeat"] = now
            return self._shape(project_id, key, live, lost=lost, notice=notice)

    def release(self, project_id, key):
        """Drop the lease when this person holds it. Otherwise do nothing."""
        with self._lock:
            row = self._rows.get(project_id)
            if row and row.get("key") == key:
                self._rows.pop(project_id, None)
            return self._shape(project_id, key, self._live(project_id))

    def takeover(self, project_id, key, name):
        """This person holds the lease. The previous editor hears it next."""
        now = self.now()
        with self._lock:
            self._expire(project_id, now)
            previous = self._live(project_id)
            displaced = previous["key"] if previous and previous["key"] != key else None
            self._rows[project_id] = {
                "key": key, "name": name, "heartbeat": now, "edited": now,
            }
            if displaced:
                self._rows[project_id]["displacedKey"] = displaced
            return self._shape(project_id, key, self._rows[project_id])

    def status(self, project_id, key):
        now = self.now()
        with self._lock:
            self._expire(project_id, now)
            return self._shape(project_id, key, self._live(project_id))


leases = EditLeases()

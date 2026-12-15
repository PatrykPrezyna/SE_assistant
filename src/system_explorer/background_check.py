"""Run the official SysML v2 check in the background (spec 0112).

Set baseline and Save version start it. `official_check.py` runs as a
separate process, under the python of the conda environment that has the
kernel, on a copy of the project's .sysml files. The explorer stays
stdlib-only and no save waits for the parser.

A result says "passed" only when the parser finished and reported nothing.
A parser that is not installed, or did not finish, is "not checked".
"""

import hashlib
import json
import os
import shutil
import subprocess
import tempfile
import threading
from datetime import datetime, timezone
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent / "official_check.py"
ENV_PYTHON = "SYSTEM_EXPLORER_SYSML_PYTHON"
ENV_NAME = "sysml"  # the conda environment docs/validation.md creates
# official_check allows 900 s for the kernel start and 900 s for the check
TIMEOUT = 1860
MAX_PROBLEMS = 200

NOT_INSTALLED = ("The official SysML v2 parser is not installed on the machine "
                 "that runs the explorer. See docs/validation.md.")


def turned_off():
    return os.environ.get(ENV_PYTHON, "").strip().lower() == "off"


def _conda_roots():
    """Folders that can hold `envs/sysml`, the likeliest first."""
    roots = []
    exe = os.environ.get("CONDA_EXE")
    if exe:
        roots.append(Path(exe).parent.parent)
    prefix = os.environ.get("CONDA_PREFIX")
    if prefix:
        # the base environment, or <root>/envs/<name>
        roots += [Path(prefix), Path(prefix).parent.parent]
    for name in ("miniconda3", "anaconda3", "miniforge3", "mambaforge"):
        roots.append(Path.home() / name)
    return roots


def find_python():
    """The python that has the SysML kernel, or None."""
    chosen = os.environ.get(ENV_PYTHON, "").strip()
    if chosen:
        return chosen if not turned_off() and Path(chosen).is_file() else None
    # an antivirus can remove python.exe and leave pythonw.exe
    names = ("python.exe", "pythonw.exe") if os.name == "nt" else ("bin/python",)
    for root in _conda_roots():
        for name in names:
            path = root / "envs" / ENV_NAME / name
            if path.is_file():
                return str(path)
    return None


def read_sources(folder):
    """`{file name: bytes}` of the .sysml files directly in `folder`."""
    return {p.name: p.read_bytes()
            for p in sorted(Path(folder).glob("*.sysml"), key=lambda p: p.name)}


def fingerprint(sources):
    digest = hashlib.sha256()
    for name, data in sources.items():
        digest.update(f"{name}\0{len(data)}\0".encode("utf-8"))
        digest.update(data)
    return digest.hexdigest()


def _not_checked(reason):
    return {"state": "not-checked", "reason": reason, "problems": []}


def run_check(python, sources, timeout=TIMEOUT):
    """Run official_check on a copy of `sources` and return its result."""
    work = Path(tempfile.mkdtemp(prefix="system-explorer-check-"))
    try:
        model = work / "model"
        model.mkdir()
        for name, data in sources.items():
            (model / name).write_bytes(data)
        report, log = work / "report.json", work / "log.txt"
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        # settings of the explorer's own python, wrong for the other one
        for name in ("PYTHONPATH", "PYTHONHOME"):
            env.pop(name, None)
        # its own process group: Ctrl+C in the explorer's console must not
        # stop the check before it has closed the Java kernel
        options = ({"creationflags": subprocess.CREATE_NO_WINDOW
                    | subprocess.CREATE_NEW_PROCESS_GROUP}
                   if os.name == "nt" else {"start_new_session": True})
        # A file, not a pipe: the kernel writes to it too, and a pipe nobody
        # reads stops it.
        with open(log, "wb") as out:
            done = subprocess.run(
                [python, "-u", str(SCRIPT), str(model), "--json", str(report)],
                stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                timeout=timeout, env=env, **options)
        if report.is_file():
            problems = json.loads(report.read_text(encoding="utf-8"))["problems"]
            return {"state": "failed" if problems else "passed", "reason": "",
                    "count": len(problems), "problems": problems[:MAX_PROBLEMS]}
        text = log.read_text(encoding="utf-8", errors="replace")
        if "jupyter_client is not installed" in text or "NoSuchKernel" in text:
            return _not_checked(NOT_INSTALLED)
        lines = [line.strip() for line in text.splitlines() if line.strip()]
        last = lines[-1][:300] if lines else f"exit code {done.returncode}"
        return _not_checked(f"The official check did not finish: {last}")
    except subprocess.TimeoutExpired:
        return _not_checked("The official check took too long and was stopped.")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return _not_checked(f"The official check did not finish: {exc}")
    finally:
        shutil.rmtree(work, ignore_errors=True)


class BackgroundChecker:
    """One check at a time; the latest result of each model folder."""

    def __init__(self, find=find_python, run=run_check):
        self._find, self._run = find, run
        self._lock = threading.Lock()
        self._results = {}  # folder -> result, with the checked fingerprint
        self._queue = {}    # folder -> (python, sources), oldest first
        self._worker = None

    @staticmethod
    def _key(folder):
        return str(Path(folder).resolve())

    def start(self, folder):
        """Check the model as it is now. Returns at once and never raises:
        the save that calls this is already done."""
        if turned_off():
            return
        key = self._key(folder)
        try:
            sources = read_sources(folder)
        except OSError as exc:
            with self._lock:
                self._results[key] = dict(
                    _not_checked(f"The model could not be read: {exc}"), mark="")
            return
        if not sources:
            return
        mark = fingerprint(sources)
        python = self._find()
        with self._lock:
            now = self._results.get(key, {})
            if now.get("state") == "running" and now["mark"] == mark:
                return  # this text is being checked already
            if python is None:
                self._queue.pop(key, None)
                self._results[key] = dict(_not_checked(NOT_INSTALLED), mark=mark)
                return
            self._results[key] = {"state": "running", "reason": "",
                                  "problems": [], "mark": mark}
            self._queue[key] = (python, sources)
            if self._worker is None:
                self._worker = threading.Thread(target=self._work, daemon=True)
                self._worker.start()

    def _work(self):
        while True:
            with self._lock:
                if not self._queue:
                    self._worker = None
                    return
                key = next(iter(self._queue))
                python, sources = self._queue.pop(key)
            try:
                result = self._run(python, sources)
            except Exception as exc:  # the page must not wait for ever
                result = _not_checked(f"The official check did not finish: {exc}")
            mark = fingerprint(sources)
            with self._lock:
                # a newer save of this project has its own result coming
                if self._results.get(key, {}).get("mark") == mark:
                    self._results[key] = dict(
                        result, mark=mark,
                        checkedAt=datetime.now(timezone.utc).isoformat(
                            timespec="seconds"))

    def status(self, folder):
        """What the page shows for this folder."""
        none = {"state": "none", "reason": "", "problems": [], "stale": False}
        if folder is None or turned_off():
            return none
        with self._lock:
            result = self._results.get(self._key(folder))
        if result is None:
            return none
        shown = {k: v for k, v in result.items() if k != "mark"}
        shown["stale"] = False
        if result["state"] in ("passed", "failed"):
            try:
                shown["stale"] = fingerprint(read_sources(folder)) != result["mark"]
            except OSError:
                shown["stale"] = True  # cannot tell, so do not vouch for it
        return shown

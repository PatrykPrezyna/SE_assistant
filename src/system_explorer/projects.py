"""Projects inside one workspace folder.

Hosted mode has no durable disk (see docs/adr/0007-git-backed-projects.md).
A project that already lives in the code checkout is a directory under
``<workspace>/projects/<id>/`` and is committed with that checkout's git
sync. A project created while storage is ``github`` (spec 0095) lives in
its own clone, attached here with ``attach``, and is committed to that
repository instead. The workspace root is not itself a project. A save while a project is
open stays inside that project's folder.

The insulin-pump example and the Masterclass infusion-pump example ship
in this package. Neither is copied into the workspace until someone edits it.
"""

import json
import re
import secrets
import shutil
from datetime import datetime, timezone
from pathlib import Path

from . import system_element

EXAMPLE_ID = "example"
INFUSION_ID = "infusion"
REPOSITORY_ID = "repository"
PROJECT_COOKIE = "sx_project"
EXAMPLE_NAME = "Insulin pump"
INFUSION_NAME = "Infusion pump (SysML v2 Masterclass)"
# Display name of the project created by copying an example on first edit.
# The SysML packages stay as shipped; see specs/0005-project-naming.md.
EXAMPLE_COPY_NAME = "Insulin Pump Example"
INFUSION_COPY_NAME = "Infusion pump (SysML v2 Masterclass)"
DEFAULT_PROJECT_NAME = "New project"
NAME_MAX = 80
# Who opened a project from a link (spec 0080).
PERSON_NAME_MAX = 60
PEOPLE_MAX = 50


class ProjectNameError(ValueError):
    """A display name the library will not store."""


def normalize_project_name(name):
    """Strip a display name, or raise ProjectNameError.

    The name is the ``name`` field in ``project.json``. It is not a folder
    id and not a SysML package name, so the only rules are: text, not
    blank, and at most NAME_MAX characters.
    """
    if not isinstance(name, str):
        raise ProjectNameError("project name must be text")
    cleaned = name.strip()
    if not cleaned:
        raise ProjectNameError("project name is empty")
    if len(cleaned) > NAME_MAX:
        raise ProjectNameError(
            f"project name is longer than {NAME_MAX} characters"
        )
    return cleaned

def clean_person_name(raw):
    """A typed person name, safe for a git line, JSON and a page.

    Control characters, ``<``, ``>`` and ``"`` are dropped, white space is
    collapsed, and the result is cut to PERSON_NAME_MAX. '' when nothing
    usable is left. Hosted guest names are cleaned the same way.
    """
    text = "".join(ch for ch in str(raw or "")
                   if ch.isprintable() and ch not in '<>"')
    return " ".join(text.split())[:PERSON_NAME_MAX].strip()


def _people(meta):
    """The ``people`` list of project.json, without malformed entries."""
    found = []
    for item in meta.get("people") or []:
        if not isinstance(item, dict):
            continue
        name = clean_person_name(item.get("name"))
        if not name:
            continue
        found.append({
            "name": name,
            "first": str(item.get("first") or ""),
            "last": str(item.get("last") or ""),
        })
    return found


# Folder names we will create. `example`, `infusion`, and `repository` are
# cookie values, not directories, so a project can never shadow them.
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,80}$")
_PACKAGE_RE = re.compile(r"^[A-Za-z][A-Za-z0-9]*$")
_RESERVED = frozenset({EXAMPLE_ID, INFUSION_ID, REPOSITORY_ID})

# Spec 0100. A new project's files and packages do not follow the display
# name. ``Project.sysml`` holds package Project; ``ProjectContext.sysml``
# holds package ProjectContext. The context activity writes ``context.sysml``
# (package Context), a different file, including on a case-insensitive disk.
# Renaming the project does not rename these files or these packages.
PACKAGE = "Project"
CONTEXT_PACKAGE = "ProjectContext"


def _model_sources(package, system=None):
    """A package file and an empty context file.

    ``package`` is a SysML package name (``Project`` for a new project),
    not the display name and not the folder id. The context file is
    ``<package>Context.sysml``. ``system`` is the part def of the system
    of interest (spec 0063): the project's name as a SysML name. Its doc
    is the description the overview shows.
    """
    if system:
        model = (
            f"package {package} {{\n"
            f"    part def {system} {{\n"
            "    }\n"
            "}\n"
        )
    else:
        model = (
            f"package {package} {{\n"
            "    doc /*\n"
            "    A new project. Say what the system is, in a sentence or two.\n"
            "    */\n"
            "}\n"
        )
    context = (
        f"package {package}Context {{\n"
        f"    private import {package}::*;\n"
        "\n"
        "    doc /*\n"
        "    People and organizations around the system. Add each one as a part def\n"
        "    in this file, the same way the insulin pump example defines Patient\n"
        "    and Caregiver.\n"
        "    */\n"
        "}\n"
    )
    return {
        f"{package}.sysml": model,
        f"{package}Context.sysml": context,
    }


def example_dir() -> Path:
    """The bundled insulin-pump model. Present after pip install."""
    return Path(__file__).resolve().parent / "examples" / "insulin-pump"


def infusion_dir() -> Path:
    """The bundled Masterclass infusion-pump model. Present after pip install."""
    return Path(__file__).resolve().parent / "examples" / "infusion-pump"


def bundled_examples():
    """The examples the Projects menu lists, insulin pump first."""
    return (
        {
            "id": EXAMPLE_ID,
            "name": EXAMPLE_NAME,
            "copyName": EXAMPLE_COPY_NAME,
            "dir": example_dir(),
        },
        {
            "id": INFUSION_ID,
            "name": INFUSION_NAME,
            "copyName": INFUSION_COPY_NAME,
            "dir": infusion_dir(),
        },
    )


def example_by_id(example_id):
    for item in bundled_examples():
        if item["id"] == example_id:
            return item
    return None


def example_binding(example_id):
    """A read-only binding for a packaged example, or None."""
    spec = example_by_id(example_id)
    if spec is None:
        return None
    return {
        "folder": spec["dir"],
        "readOnly": True,
        "project": {
            "id": spec["id"],
            "name": spec["name"],
            "readOnly": True,
            "kind": "example",
        },
    }


def read_project_cookie(header):
    if not header:
        return None
    # A tiny reader so this module does not import cloud.py (cloud imports app).
    for part in header.split(";"):
        name, _, value = part.strip().partition("=")
        if name == PROJECT_COOKIE and value:
            return value
    return None


def project_cookie_header(project_id, secure=False, max_age=31536000):
    attrs = (
        f"{PROJECT_COOKIE}={project_id}; Path=/; SameSite=Lax; Max-Age={max_age}"
    )
    if secure:
        attrs += "; Secure"
    return attrs


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _sysml_files(folder: Path):
    return sorted(Path(folder).glob("*.sysml"), key=lambda p: p.name)


class ProjectLibrary:
    """The ``projects/`` tree inside one workspace root."""

    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        self.projects_dir = self.root / "projects"
        # Project ids whose files live outside projects/ (their own git
        # repository, spec 0095). The folder name is the project id.
        self._external = {}
        # Local workspace: the newest project when the process started,
        # opened for a browser that has no project cookie yet. Hosted mode
        # leaves this empty: a person with no cookie picks a project.
        # Nothing here creates a project (spec 0022).
        self.default_id = None

    def attach(self, project_id, folder: Path):
        """Register a project whose files are not under ``projects/``."""
        if project_id in _RESERVED or not _ID_RE.match(project_id or ""):
            raise ValueError(f"refusing project id {project_id}")
        self._external[project_id] = Path(folder).resolve()

    def detach(self, project_id):
        self._external.pop(project_id, None)

    def external_ids(self):
        return set(self._external)

    def external_id(self, path):
        """The attached project that contains ``path``, or None."""
        resolved = Path(path).resolve()
        for project_id, folder in self._external.items():
            try:
                rel = resolved.relative_to(folder)
            except ValueError:
                continue
            if any(part in ("", ".", "..") for part in rel.parts):
                continue
            return project_id
        return None

    def _project_folder(self, project_id):
        if project_id in self._external:
            return self._external[project_id]
        return self.projects_dir / project_id

    def _inside(self, path: Path, folder: Path):
        """Resolved ``path`` when it stays inside ``folder``."""
        resolved = Path(path).resolve()
        try:
            rel = resolved.relative_to(Path(folder).resolve())
        except ValueError:
            raise PermissionError(
                f"refusing to write outside the model folder: {path}"
            ) from None
        if any(part in ("", ".", "..") for part in rel.parts):
            raise PermissionError(
                f"refusing to write outside the model folder: {path}"
            )
        return resolved

    def assert_project_file(self, path: Path):
        """Refuse any write that is not inside a project folder.

        That is ``projects/<id>/``, or a folder attached as its own
        repository (spec 0095). A project save must not rewrite Cool
        Spine at the workspace root.
        """
        resolved = Path(path).resolve()
        ext = self.external_id(resolved)
        if ext:
            return resolved
        try:
            rel = resolved.relative_to(self.projects_dir.resolve())
        except ValueError:
            raise PermissionError(
                f"refusing to write outside projects/: {path}"
            ) from None
        if not rel.parts or rel.parts[0] in _RESERVED or not _ID_RE.match(rel.parts[0]):
            raise PermissionError(
                f"refusing to write outside a project folder: {path}"
            )
        return resolved

    def assert_repository_file(self, path: Path):
        """A Cool Spine write: inside the workspace root, not under projects/.

        ``..`` and a symlink that leaves the root are refused. Files under
        ``projects/`` belong to a saved project and are not part of this save.
        """
        resolved = self._inside(path, self.root)
        try:
            resolved.relative_to(self.projects_dir.resolve())
        except ValueError:
            return resolved
        raise PermissionError(
            f"refusing to write a project file from Cool Spine: {path}"
        )

    def create_empty(self, owner=None, name=None):
        """Write a package plus an empty context file. Does not commit.

        ``name`` is the display name. Omit it for the sign-in default.
        The files are ``Project.sysml`` and ``ProjectContext.sysml`` and
        the packages stay ``Project`` and ``ProjectContext`` (spec 0100).
        The name, as a SysML name, is the part def of the system
        (spec 0063), recorded in ``project.json`` as ``system``. A rejected
        name raises before any folder exists.
        """
        display = (
            DEFAULT_PROJECT_NAME if name is None
            else normalize_project_name(name)
        )
        project_id = self._new_id()
        dest = self.projects_dir / project_id
        dest.mkdir(parents=True)
        meta = {
            "id": project_id,
            "name": display,
            "created": _now(),
            "owner": owner or "",
            "kind": "empty",
            "system": system_element.identifier(display),
        }
        files = []
        for filename, text in _model_sources(PACKAGE, meta["system"]).items():
            path = dest / filename
            path.write_text(text, encoding="utf-8")
            files.append(self.assert_project_file(path))
        files.append(self._store_meta(dest, meta))
        return {**meta, "dir": dest, "files": files, "readOnly": False}

    def ensure_project(self, project_id, name, package):
        """Create ``projects/<id>/`` when that project is missing.

        Does not commit. Returns the info dict when a folder was created,
        or None when the project is already there. ``package`` is the
        SysML package name. An existing folder is not rewritten.
        """
        if project_id in _RESERVED or not _ID_RE.match(project_id or ""):
            raise ValueError(f"refusing project id {project_id}")
        if not _PACKAGE_RE.match(package or ""):
            raise ValueError(f"refusing package name {package}")
        display = normalize_project_name(name)
        if self._is_project(project_id):
            return None
        dest = self.projects_dir / project_id
        dest.mkdir(parents=True, exist_ok=True)
        meta = {
            "id": project_id,
            "name": display,
            "created": _now(),
            "owner": "",
            "kind": "empty",
        }
        files = []
        for filename, text in _model_sources(package).items():
            path = dest / filename
            path.write_text(text, encoding="utf-8")
            files.append(self.assert_project_file(path))
        files.append(self._store_meta(dest, meta))
        described = self._describe(dest)
        return {**described, "dir": dest, "files": files, "readOnly": False}

    def copy_example(self, owner=None, example_id=None):
        """Copy a packaged example into a new writable project.

        ``example_id`` defaults to the insulin pump, which is what the
        Example action opened before the Masterclass model was added.
        """
        spec = example_by_id(example_id or EXAMPLE_ID)
        if spec is None:
            raise FileNotFoundError(f"unknown example {example_id}")
        source = spec["dir"]
        if not _sysml_files(source):
            raise FileNotFoundError(f"{spec['name']} example is missing at {source}")
        project_id = self._new_id()
        dest = self.projects_dir / project_id
        shutil.copytree(source, dest)
        meta = {
            "id": project_id,
            "name": spec["copyName"],
            "created": _now(),
            "owner": owner or "",
            "kind": "copy",
        }
        self._store_meta(dest, meta)
        files = [
            self.assert_project_file(p)
            for p in dest.rglob("*")
            if p.is_file()
        ]
        return {**meta, "dir": dest, "files": files, "readOnly": False}

    def rename(self, project_id, name):
        """Set the display name. The folder id stays.

        A project with a system (spec 0063) renames that part def too, in
        every model file, register and view of the project. The file names
        and the package names stay (spec 0100). A project without a system
        (a copied example) keeps its SysML files. Does not commit. The
        caller passes the returned ``files`` to the same save path as any
        other project write. Raises ProjectNameError when the new SysML
        name is refused, before anything is written.
        """
        display = normalize_project_name(name)
        if not self._is_project(project_id):
            raise FileNotFoundError(project_id)
        folder = self._project_folder(project_id)
        meta = self._read_meta(folder)
        files = []
        old = system_element.name_of(folder)
        if old:
            taken = system_element.identifiers(folder) - system_element._derived(old)
            new = system_element.identifier(display, taken=taken)
            try:
                files = system_element.rename(folder, old, new)
            except system_element.SystemError_ as exc:
                raise ProjectNameError(str(exc)) from None
            meta["system"] = new
        # The id is the one the caller named. A GitHub project's folder
        # is ``model/``, so the folder name is not the id.
        meta["id"] = project_id
        meta["name"] = display
        if not meta.get("created"):
            meta["created"] = _now()
        path = self._store_meta(folder, meta)
        described = self._describe(folder)
        return {**described, "dir": folder,
                "files": [self.assert_project_file(p) for p in files] + [path],
                "readOnly": False}

    def record_person(self, project_id, name):
        """Record in project.json that ``name`` opened the project (spec 0080).

        The same name, case ignored, gets a new ``last``; a new name is
        added. Newest first, at most PEOPLE_MAX. Does not commit: the
        caller passes the returned ``files`` to the save path. Raises
        ProjectNameError for a blank name, FileNotFoundError for an id
        that is not a saved project.
        """
        clean = clean_person_name(name)
        if not clean:
            raise ProjectNameError("name is empty")
        if not self._is_project(project_id):
            raise FileNotFoundError(project_id)
        folder = self._project_folder(project_id)
        meta = self._read_meta(folder)
        now = _now()
        people = _people(meta)
        for item in people:
            if item["name"].casefold() == clean.casefold():
                item["name"] = clean
                item["last"] = now
                break
        else:
            people.append({"name": clean, "first": now, "last": now})
        people.sort(key=lambda item: item["last"], reverse=True)
        meta["people"] = people[:PEOPLE_MAX]
        path = self._store_meta(folder, meta)
        return {"name": clean, "people": meta["people"], "files": [path]}

    def list_projects(self):
        """Newest saved project first, then Cool Spine when the root has a model."""
        items = []
        if self.projects_dir.is_dir():
            for child in self.projects_dir.iterdir():
                if not child.is_dir() or not _ID_RE.match(child.name):
                    continue
                if child.name in _RESERVED or child.name in self._external:
                    continue
                items.append(self._describe(child))
        for project_id in self._external:
            if self._is_project(project_id):
                items.append(self._describe(self._external[project_id]))
        items.sort(key=lambda item: item.get("created") or "", reverse=True)
        repo = self.repository_entry()
        if repo:
            items.append(repo)
        return items

    def latest(self):
        """The newest saved project, or None. The root model does not count."""
        for item in self.list_projects():
            if item.get("kind") != "repository":
                return item
        return None

    def repository_entry(self):
        """The workspace root is not a project (spec 0095).

        ``.sysml`` files sitting next to ``projects/`` are left where they
        are. They are not listed and not opened.
        """
        return None

    def resolve(self, project_id):
        """Return a binding dict, or None when ``project_id`` is unknown."""
        if project_id in (EXAMPLE_ID, INFUSION_ID):
            return example_binding(project_id)
        if project_id == REPOSITORY_ID:
            entry = self.repository_entry()
            if entry is None:
                return None
            return {"folder": self.root, "readOnly": False, "project": entry}
        if project_id and self._is_project(project_id):
            folder = self._project_folder(project_id)
            return {
                "folder": folder,
                "readOnly": False,
                "project": self._describe(folder),
            }
        return None

    def _read_meta(self, folder: Path):
        meta_path = folder / "project.json"
        meta = {}
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except ValueError:
                meta = {}
        return meta if isinstance(meta, dict) else {}

    def _store_meta(self, folder: Path, meta):
        path = folder / "project.json"
        path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
        return self.assert_project_file(path)

    def _describe(self, folder: Path):
        meta = self._read_meta(folder)
        return {
            # The folder of a GitHub project is ``model/``, not the id.
            # ``project.json`` is the id. A legacy folder is named by it.
            "id": meta.get("id") or folder.name,
            "name": meta.get("name") or "Project",
            "created": meta.get("created") or "",
            "owner": meta.get("owner") or "",
            "kind": meta.get("kind") or "project",
            "readOnly": False,
            # the system part def the project is about (spec 0063)
            "system": system_element.name_of(folder) or "",
            # who opened it from a link, newest first (spec 0080)
            "people": _people(meta),
        }

    def _is_project(self, project_id):
        if not project_id or project_id in _RESERVED or not _ID_RE.match(project_id):
            return False
        folder = self._project_folder(project_id)
        return folder.is_dir() and (
            (folder / "project.json").is_file() or bool(_sysml_files(folder))
        )

    def write_project_at(self, folder: Path, meta, sources=None, copy_from=None):
        """Write ``meta`` and files into ``folder``, which may sit outside
        ``projects/``. The folder is attached so later saves are allowed.
        """
        folder = Path(folder)
        project_id = meta.get("id")
        if project_id in _RESERVED or not _ID_RE.match(project_id or ""):
            raise ValueError(f"refusing project id {project_id}")
        folder.mkdir(parents=True, exist_ok=True)
        outside = True
        try:
            folder.resolve().relative_to(self.projects_dir.resolve())
        except ValueError:
            outside = True
        else:
            outside = False
        if outside:
            self.attach(project_id, folder)
        if copy_from is not None:
            for item in Path(copy_from).iterdir():
                dest = folder / item.name
                if item.is_dir():
                    shutil.copytree(item, dest)
                else:
                    shutil.copy2(item, dest)
        for filename, text in (sources or {}).items():
            (folder / filename).write_text(text, encoding="utf-8")
        self._store_meta(folder, meta)
        files = [
            self.assert_project_file(path)
            for path in folder.rglob("*")
            if path.is_file() and ".git" not in path.resolve().parts
        ]
        return {**meta, "dir": folder, "files": files, "readOnly": False}

    def _new_id(self):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        for _ in range(5):
            project_id = f"p{stamp}-{secrets.token_hex(2)}"
            if not (self.projects_dir / project_id).exists():
                return project_id
        raise RuntimeError("could not allocate a project id")

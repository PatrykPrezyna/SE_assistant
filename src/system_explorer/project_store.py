"""One Git repository per hosted project (spec 0095).

The code checkout stays the home of projects that already live under
``projects/``. A new project, when storage is ``github``, is a private
repository of its own. The app's files live in one folder of that
repository (``model/`` by default). The registry is the owner's
repository list, filtered by name prefix: GitHub is the record, so
there is no index file to keep in step. A match counts when
``<model>/project.json`` names a project id. The repository name is the
prefix plus a slug of the display name, chosen once.

The token is passed to git as an HTTP header, the same way ``GitSync``
already does, and it is removed from any message that might be shown
or logged.
"""

import json
import os
import re
import shutil
import stat
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlsplit

from .cloud import GitSync
from .projects import (
    _ID_RE,
    _RESERVED,
    DEFAULT_PROJECT_NAME,
    example_by_id,
    normalize_project_name,
)
from .version import __version__
from . import system_element

_PREFIX_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$")
_OWNER_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]*$")
_BRANCH_RE = re.compile(r"^[A-Za-z0-9._/-]+$")
_MODEL_DIR_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,40}$")
# The whole repository name, prefix included. Room is left for "-2".
REPO_NAME_MAX = 60
_API = "https://api.github.com"


class GitHubError(Exception):
    """A GitHub call that the page can explain. ``status`` is the HTTP status
    to send. The message never contains the token.
    """

    def __init__(self, status, message):
        self.status = int(status)
        super().__init__(message)


def redact(text, token):
    """Drop the token if a response or a git error happened to echo it."""
    raw = "" if text is None else str(text)
    if token and token in raw:
        raw = raw.replace(token, "[token]")
    return raw


def _one_line(text, limit=200):
    return " ".join(str(text or "").split())[:limit]


class GitHubRepos:
    """The repository calls spec 0095 needs. ``transport`` stands in for
    the network in tests: ``(method, url, payload, token) -> (status, body, headers)``.
    """

    def __init__(self, token, transport=None):
        self.token = token or ""
        self.transport = transport or _urllib_transport
        self._login = None

    def login(self):
        if not self._login:
            body = self._ok("GET", "/user", "read the token's account")
            login = body.get("login") if isinstance(body, dict) else None
            if not login:
                raise GitHubError(
                    502, "GitHub did not return the account for this token.")
            self._login = str(login)
        return self._login

    def account_kind(self, owner):
        """``user`` when ``owner`` is the token's account, else ``org``.

        A different user account cannot receive new repositories from
        this token, so that case is an error rather than a guess.
        """
        # GitHub account names are not case-sensitive. The canonical
        # login is what later calls and the clone URL should use.
        if owner.lower() == self.login().lower():
            return "user"
        body = self._ok(
            "GET", f"/users/{quote(owner)}", "look up the repository owner")
        kind = (body.get("type") if isinstance(body, dict) else "") or ""
        if kind == "Organization":
            return "org"
        if kind == "User":
            raise GitHubError(
                403,
                f"PROJECTS_REPO_OWNER is {owner}, which is not the token's "
                f"account ({self.login()}) and is not an organization. "
                "Project repositories can be created on the token's account "
                "or in an organization the token administers.",
            )
        raise GitHubError(
            502,
            "GitHub did not say whether that owner is a user or an organization.",
        )

    def create_repo(self, owner, name, *, private, description, kind):
        payload = {
            "name": name,
            "private": bool(private),
            "description": _one_line(description, 350),
            "auto_init": False,
        }
        if kind == "org":
            path = f"/orgs/{quote(owner)}/repos"
        else:
            path = "/user/repos"
        return self._ok("POST", path, "create the repository", payload)

    def delete_repo(self, owner, name):
        """True when the repository is gone. A failed delete is not raised:
        the caller tells the person the name to remove.
        """
        try:
            status, _body, _headers = self._raw(
                "DELETE", f"/repos/{quote(owner)}/{quote(name)}")
        except GitHubError:
            return False
        return status in (204, 404)

    def list_repos(self, owner, kind):
        """Every repository this token can see for ``owner``, all pages."""
        if kind == "org":
            url = f"{_API}/orgs/{quote(owner)}/repos?per_page=100&type=all"
        else:
            url = f"{_API}/user/repos?per_page=100&affiliation=owner"
        found = []
        while url:
            status, body, headers = self._raw("GET", url)
            if status != 200 or not isinstance(body, list):
                self._raise(status, body, "list repositories")
            found.extend(body)
            url = _next_link(headers)
        return found

    def _ok(self, method, path, action, payload=None):
        status, body, _headers = self._raw(method, path, payload)
        if status in (200, 201):
            return body if isinstance(body, dict) else {}
        self._raise(status, body, action)

    def _raw(self, method, path, payload=None):
        url = path if path.startswith("https://") else _API + path
        try:
            return self.transport(method, url, payload, self.token)
        except GitHubError:
            raise
        except Exception as exc:
            raise GitHubError(
                502, redact(
                    f"Could not reach GitHub to {action_of(method)}. {_one_line(exc)}",
                    self.token,
                )
            ) from None

    def _raise(self, status, body, action):
        raise GitHubError(status_for(status), readable_github_error(
            status, body, action, self.token))


def action_of(method):
    return {"GET": "read from GitHub", "POST": "create a repository",
            "DELETE": "delete a repository"}.get(method, "call GitHub")


def status_for(status):
    """The status the page should see. 401 is reserved for 'sign in'."""
    code = int(status or 0)
    if code in (401, 403):
        return 403
    if code == 422:
        return 409
    if 400 <= code < 500:
        return 400
    return 502


def readable_github_error(status, body, action, token):
    code = int(status or 0)
    if code in (401, 403):
        text = (
            f"GitHub refused to {action}. The token cannot do that. "
            "A fine-grained personal access token needs Administration "
            "(read and write) and Contents (read and write) on all "
            "repositories of the owner. A classic token needs the repo "
            "scope. Check GITHUB_TOKEN on the server."
        )
    elif code == 404:
        text = (
            f"GitHub could not find that account or repository while trying "
            f"to {action}. Check PROJECTS_REPO_OWNER."
        )
    elif code == 422:
        detail = _github_detail(body)
        text = "GitHub did not accept the new repository."
        if detail:
            text = f"{text} {detail}"
    else:
        detail = _github_detail(body)
        text = f"GitHub failed while trying to {action} (HTTP {code or 'error'})."
        if detail:
            text = f"{text} {detail}"
    return redact(text, token)


def _github_detail(body):
    if not isinstance(body, dict):
        return _one_line(body, 160)
    errors = body.get("errors")
    if isinstance(errors, list) and errors:
        first = errors[0]
        if isinstance(first, dict) and first.get("message"):
            return _one_line(first.get("message"), 160)
        if isinstance(first, str):
            return _one_line(first, 160)
    return _one_line(body.get("message") or "", 160)


def _next_link(headers):
    link = ""
    if isinstance(headers, dict):
        link = headers.get("Link") or headers.get("link") or ""
    for part in str(link).split(","):
        if 'rel="next"' not in part:
            continue
        url = part.split(";", 1)[0].strip().strip("<>").strip()
        if url.startswith("https://"):
            return url
    return None


def _urllib_transport(method, url, payload, token):
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"system-explorer/{__version__}",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            raw = response.read()
            body = json.loads(raw) if raw else {}
            return response.status, body, dict(response.headers)
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            body = json.loads(raw) if raw else {}
        except ValueError:
            body = {"message": raw.decode("utf-8", "replace")[:300]}
        return exc.code, body, dict(exc.headers or {})
    except urllib.error.URLError as exc:
        raise GitHubError(
            502, redact(f"Could not reach GitHub. {_one_line(exc.reason)}", token)
        ) from None


def remote_for(created, owner, name):
    """The clone URL, without a user or a token embedded in it.

    A filesystem path is kept so tests can push to a local bare repository.
    """
    url = ""
    if isinstance(created, dict):
        url = str(created.get("clone_url") or "")
    if url.startswith("https://") or url.startswith("http://"):
        parts = urlsplit(url)
        host = parts.hostname
        if not host:
            return f"https://github.com/{owner}/{name}.git"
        path = parts.path or f"/{owner}/{name}.git"
        return f"https://{host}{path}"
    if url.startswith("/") or (len(url) > 2 and url[1] == ":"):
        return url
    return f"https://github.com/{owner}/{name}.git"


def slug_of(name):
    """``Electric Bike`` becomes ``electric-bike``.

    Lower case, digits, and hyphens. A name with nothing usable becomes
    ``project``.
    """
    slug = re.sub(r"[^a-z0-9]+", "-", str(name or "").lower()).strip("-")
    return slug or "project"


def choose_repo_name(prefix, slug, taken, max_len=REPO_NAME_MAX):
    """``prefix`` + slug, then ``-2``, ``-3``, until the name is free.

    The result is at most ``max_len`` characters. ``taken`` is the set of
    repository names that already exist.
    """
    slug = slug.strip("-") or "project"
    reserve = 3  # "-99"
    room = max_len - len(prefix) - reserve
    if room < 1:
        raise ValueError(
            "PROJECTS_REPO_PREFIX leaves no room for a project name."
        )
    base = slug[:room].strip("-") or "project"
    candidate = prefix + base
    if candidate not in taken and len(candidate) <= max_len:
        return candidate
    for number in range(2, 100):
        suffix = f"-{number}"
        trimmed = base
        if len(prefix) + len(trimmed) + len(suffix) > max_len:
            keep = max_len - len(prefix) - len(suffix)
            trimmed = base[:keep].strip("-") or "p"
        candidate = prefix + trimmed + suffix
        if candidate not in taken:
            return candidate
    raise GitHubError(409, "Could not find a free repository name.")


def _flag(name, default):
    raw = (os.environ.get(name) or "").strip().lower()
    if not raw:
        return default
    if raw in ("1", "true", "yes", "on"):
        return True
    if raw in ("0", "false", "no", "off"):
        return False
    print(f"warning: {name} is not true or false; using {str(default).lower()}",
          flush=True)
    return default


def open_store(library, token, repo_dir):
    """The hosted store, or None when storage is legacy.

    Reads ``PROJECTS_*`` from the environment. Raises ValueError when a
    value cannot be used, before any network call.
    """
    storage = (os.environ.get("PROJECTS_STORAGE") or "github").strip().lower()
    if storage == "legacy":
        return None
    if storage != "github":
        raise ValueError("PROJECTS_STORAGE must be github or legacy")
    prefix = (os.environ.get("PROJECTS_REPO_PREFIX") or "se-project-").strip()
    if not prefix:
        print("warning: PROJECTS_REPO_PREFIX is empty; new projects stay "
              "in the code repository", flush=True)
        return None
    owner = (os.environ.get("PROJECTS_REPO_OWNER") or "").strip()
    branch = (os.environ.get("PROJECTS_REPO_BRANCH") or "main").strip()
    model_dir = (os.environ.get("PROJECTS_MODEL_DIR") or "model").strip()
    repo_dir = Path(repo_dir).resolve()
    root = Path(
        os.environ.get("PROJECTS_WORK_DIR") or (repo_dir.parent / "project-repos")
    ).resolve()
    try:
        root.relative_to(repo_dir)
    except ValueError:
        inside = False
    else:
        inside = True
    if inside:
        raise ValueError(
            "PROJECTS_WORK_DIR is inside the code checkout. "
            "Project repositories must live outside it."
        )
    return ProjectStore(
        library,
        GitHubRepos(token),
        root,
        owner=owner,
        prefix=prefix,
        private=_flag("PROJECTS_REPO_PRIVATE", True),
        branch=branch,
        model_dir=model_dir,
    )


def _remove_checkout(folder):
    """Delete a checkout, also its read-only files.

    Git marks its object files read-only, and Windows refuses to delete
    such a file.
    """
    for path in Path(folder).rglob("*"):
        try:
            if path.is_file() and not path.is_symlink():
                path.chmod(path.stat().st_mode | stat.S_IWRITE)
        except OSError:
            pass
    shutil.rmtree(folder, ignore_errors=True)


class ProjectStore:
    """Projects that each have a git repository, plus the legacy folders
    the library already knows.
    """

    def __init__(self, library, github, root, *, owner="", prefix="se-project-",
                 private=True, branch="main", model_dir="model",
                 autosave_seconds=0, remind_seconds=300, pull_interval=30.0,
                 async_push=True):
        self.library = library
        self.github = github
        self.root = Path(root)
        self.owner = (owner or "").strip()
        self.prefix = (prefix or "").strip()
        self.private = bool(private)
        self.branch = (branch or "main").strip()
        self.model_dir = (model_dir or "model").strip().strip("/")
        self.autosave_seconds = float(autosave_seconds or 0)
        self.remind_seconds = float(remind_seconds or 0)
        self.pull_interval = float(pull_interval)
        self.async_push = bool(async_push)
        self._kind = None
        self._syncs = {}
        self._check_config()

    @property
    def enabled(self):
        return self.github is not None and bool(self.prefix)

    def sync_for(self, project_id):
        """The sync for a project that has its own repository, or None."""
        return self._syncs.get(project_id)

    def pull_for_cookie(self, header):
        from .projects import read_project_cookie
        project_id = read_project_cookie(header)
        sync = self.sync_for(project_id) if project_id else None
        if sync is not None:
            sync.pull()

    def start_autosave(self):
        for sync in self._syncs.values():
            sync.start_autosave()

    def flush(self):
        for sync in list(self._syncs.values()):
            sync.flush()

    def adopt(self):
        """Clone or pull every prefix match that holds a project. Returns
        how many were registered. A GitHub error propagates; one bad
        repository is skipped so the others still load.
        """
        self._ready()
        count = 0
        for repo in self.github.list_repos(self.owner, self._kind):
            if not isinstance(repo, dict):
                continue
            name = str(repo.get("name") or "")
            if not name.startswith(self.prefix):
                continue
            folder = self.root / name
            remote = remote_for(repo, self.owner, name)
            branch = str(repo.get("default_branch") or self.branch)
            sync = self._make_sync(remote, folder, branch)
            try:
                sync.clone_or_update()
            except RuntimeError as exc:
                print(f"warning: could not clone {name}: "
                      f"{redact(exc, self.github.token)}", flush=True)
                continue
            meta = self._read_meta(folder)
            project_id = meta.get("id") if isinstance(meta, dict) else None
            if not self._usable_id(project_id):
                print(f"warning: skipping {name}: "
                      f"{self.model_dir}/project.json is missing or its id "
                      "is not a project id", flush=True)
                continue
            if self._legacy_only(project_id):
                print(f"warning: {project_id} is already in the code "
                      "repository; leaving that copy in place", flush=True)
                continue
            model = folder / self.model_dir
            self.library.attach(project_id, model)
            self._syncs[project_id] = sync
            count += 1
        return count

    def create_project(self, owner=None, name=None, user=None, copy_from=None,
                       copy_name=None, kind=None):
        """Create the GitHub repository, write the project, push it.

        ``name`` is checked before any call. A failure after the
        repository exists deletes it and the local folder.
        """
        if name is None and copy_name is None:
            display = DEFAULT_PROJECT_NAME
        else:
            display = normalize_project_name(
                copy_name if copy_name is not None else name)
        self._ready()
        project_id = self._allocate_id()
        taken = self._taken_names()
        slug = slug_of(display)
        description = f"System Explorer project: {display}"
        created = None
        repo_name = None
        for _ in range(5):
            repo_name = choose_repo_name(self.prefix, slug, taken)
            try:
                created = self.github.create_repo(
                    self.owner, repo_name, private=self.private,
                    description=description, kind=self._kind)
                break
            except GitHubError as exc:
                if exc.status != 409:
                    raise
                taken.add(repo_name)
        if created is None:
            raise GitHubError(409, "Could not find a free repository name.")
        remote = remote_for(created, self.owner, repo_name)
        branch = str((created or {}).get("default_branch") or self.branch)
        folder = self.root / repo_name
        try:
            readme = folder / "README.md"
            readme.parent.mkdir(parents=True, exist_ok=True)
            readme.write_text(self._readme(display), encoding="utf-8")
            info = self._write(
                folder / self.model_dir, project_id, owner, display,
                repo_name, branch,
                copy_from=copy_from, kind=kind or ("copy" if copy_from else "empty"),
            )
            sync = self._make_sync(remote, folder, branch)
            sync.ensure_origin()
            message = (f"Copy {display}" if copy_from
                       else f"Create project '{display}'")
            # README.md is written once, beside the model folder. Later
            # saves commit only that folder.
            sync.commit_and_push(
                [readme, *info["files"]], message, user,
                push_now=True, outside=True)
        except GitHubError:
            self._discard(project_id, folder, repo_name)
            raise
        except Exception as exc:
            removed = self._discard(project_id, folder, repo_name)
            detail = redact(_one_line(exc), self.github.token)
            text = ("The project repository was created, but the files "
                    "could not be pushed.")
            if detail:
                text = f"{text} {detail}"
            if not removed:
                text += f" Remove {self.owner}/{repo_name} on GitHub."
            raise GitHubError(502, text) from None
        self._syncs[project_id] = sync
        if sync.deferred:
            sync.start_autosave()
        return info

    def copy_example(self, owner=None, example_id=None, user=None):
        spec = example_by_id(example_id)
        if spec is None:
            raise FileNotFoundError(f"unknown example {example_id}")
        source = spec["dir"]
        if not any(source.glob("*.sysml")):
            raise FileNotFoundError(
                f"{spec['name']} example is missing at {source}")
        return self.create_project(
            owner=owner, copy_name=spec["copyName"], user=user,
            copy_from=source, kind="copy")

    def _write(self, folder, project_id, owner, display, repo_name, branch,
               copy_from=None, kind="empty"):
        meta = {
            "id": project_id,
            "name": display,
            "created": _now(),
            "owner": owner or "",
            "kind": kind,
            "git": {
                "owner": self.owner,
                "name": repo_name,
                "branch": branch,
                "dir": self.model_dir,
            },
        }
        sources = None
        if copy_from is None:
            meta["system"] = system_element.identifier(display)
            sources = _model_sources(meta["system"])
        return self.library.write_project_at(
            folder, meta, sources=sources, copy_from=copy_from)

    def _discard(self, project_id, folder, repo_name):
        self.library.detach(project_id)
        _remove_checkout(folder)
        return self.github.delete_repo(self.owner, repo_name)

    def _ready(self):
        if self._kind:
            return
        login = self.github.login()
        if not self.owner or self.owner.lower() == login.lower():
            self.owner = login
            self._kind = "user"
            return
        self._kind = self.github.account_kind(self.owner)

    def _make_sync(self, remote, folder, branch):
        token = self.github.token
        if not str(remote).startswith(("https://", "http://")):
            token = None  # a local path has nowhere to send the header
        return GitSync(
            remote, folder, branch, token=token,
            pull_interval=self.pull_interval,
            async_push=self.async_push,
            autosave_seconds=self.autosave_seconds,
            remind_seconds=self.remind_seconds,
            model_prefix=self.model_dir,
            pull_before_push=True,
        )

    def _allocate_id(self):
        from datetime import datetime, timezone
        import secrets
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        for _ in range(5):
            project_id = f"p{stamp}-{secrets.token_hex(2)}"
            if (self.library.projects_dir / project_id).exists():
                continue
            if project_id in self.library.external_ids():
                continue
            if (self.root / project_id).exists():
                continue
            return project_id
        raise GitHubError(502, "Could not allocate a project id.")

    def _usable_id(self, project_id):
        return bool(project_id) and project_id not in _RESERVED and bool(
            _ID_RE.match(project_id))

    def _legacy_only(self, project_id):
        """True when the code checkout already has this project and we
        have not attached a repository for it. That copy stays.
        """
        if project_id in self._syncs or project_id in self.library.external_ids():
            return False
        folder = self.library.projects_dir / project_id
        return folder.is_dir() and (
            (folder / "project.json").is_file()
            or any(folder.glob("*.sysml"))
        )

    def _read_meta(self, clone):
        path = Path(clone) / self.model_dir / "project.json"
        if not path.is_file():
            return None
        try:
            meta = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
        return meta if isinstance(meta, dict) else None

    def _taken_names(self):
        names = set()
        for repo in self.github.list_repos(self.owner, self._kind):
            if isinstance(repo, dict) and repo.get("name"):
                names.add(str(repo["name"]))
        if self.root.is_dir():
            names.update(path.name for path in self.root.iterdir())
        return names

    def _readme(self, display):
        folder = self.model_dir
        return (
            f"# {display}\n\n"
            "This repository is a System Explorer project.\n\n"
            f"The `{folder}/` folder is managed by System Explorer: the "
            "SysML model, views, layout, baselines, and project.json. "
            "Other folders, such as documentation or source code, are "
            "left untouched.\n"
        )

    def _check_config(self):
        if self.prefix and not _PREFIX_RE.match(self.prefix):
            raise ValueError(
                "PROJECTS_REPO_PREFIX may contain only letters, numbers, "
                "dots, underscores and hyphens, and must start with a "
                "letter or number."
            )
        if self.owner and not _OWNER_RE.match(self.owner):
            raise ValueError(
                "PROJECTS_REPO_OWNER is not a GitHub account or organization name."
            )
        if not _BRANCH_RE.match(self.branch):
            raise ValueError(
                "PROJECTS_REPO_BRANCH has characters git will not take."
            )
        if (not _MODEL_DIR_RE.match(self.model_dir)
                or self.model_dir in (".", "..", ".git")):
            raise ValueError(
                "PROJECTS_MODEL_DIR must be one folder name, not a path."
            )


def _now():
    from .projects import _now as projects_now
    return projects_now()


def _model_sources(system):
    """The same starter files ``ProjectLibrary.create_empty`` writes."""
    from .projects import PACKAGE, _model_sources as sources
    return sources(PACKAGE, system)

"""Hosted (cloud) mode: serve a model folder from a GitHub repo to a team.

The local tool reads and writes files in a folder on your machine. Hosted,
that folder lives in a git checkout inside the container, and the git repo
stays the single source of truth:

- reads pull the checkout first (throttled), so pushes from teammates' IDEs
  show up on refresh;
- every View/layout save is committed — authored by the signed-in user —
  and pushed back to the branch;
- everyone must sign in: with GitHub, where only collaborators on the
  repo (or an explicit ALLOWED_USERS list) get in, or as a guest with a
  name, unless GUEST_SIGN_IN=0 turns guests off (spec 0054).

Configured entirely by environment variables (see cloud_main / FEATURES.md),
started with `system-explorer-cloud`. Stdlib only, plus the `git` binary.
"""

import base64
import hashlib
import hmac
import json
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, unquote, urlencode, urlsplit

from .app import explorer_return_path, make_handler
from . import review
from .projects import (
    ProjectLibrary,
    clean_person_name,
)
from .version import __version__

# Assistant imports are done on-demand to avoid circular dependencies

SESSION_COOKIE = "sx_session"
STATE_COOKIE = "sx_oauth_state"
# Where to land after sign-in. Only a sanitized explorer link is stored.
NEXT_COOKIE = "sx_next"
SESSION_SECONDS = 7 * 24 * 3600
BOT_NAME = "System Explorer"
BOT_EMAIL = "system-explorer@users.noreply.github.com"
# A guest's commits carry this address. ".invalid" is a reserved domain, so
# GitHub links the commit to no account (spec 0054).
GUEST_EMAIL = "guest@system-explorer.invalid"
# Remembers the last guest name in that browser, to fill in the form.
GUEST_NAME_COOKIE = "sx_guest_name"
GUEST_NAME_SECONDS = 365 * 24 * 3600
GUEST_NAME_MAX = 60
GUEST_FORM_MAX_BYTES = 4096


class CloudContext:
    """What make_handler needs to know when hosted."""

    def __init__(self, sync, auth, repo_root: Path, store=None):
        self.sync = sync          # GitSync of the code checkout
        self.auth = auth          # GitHubAuth, or None for anonymous access
        self.repo_root = repo_root
        # ProjectStore when new projects have their own repositories
        # (spec 0095). None keeps every project in this checkout.
        self.store = store


# ----------------------------------------------------------------------
# Git checkout <-> remote
# ----------------------------------------------------------------------


class GitSync:
    """A git checkout kept in step with one branch of a remote.

    The token never touches disk: it rides on each command as an
    Authorization header instead of being baked into the remote URL.
    Concurrent edits are not merged cleverly — pulls rebase, and a push
    rejected because a teammate pushed first is retried once after a pull.
    """

    def __init__(self, remote, repo_dir: Path, branch="main", token=None,
                 pull_interval=30.0, async_push=True, autosave_seconds=0,
                 remind_seconds=300, model_prefix=None, pull_before_push=False):
        self.remote = remote
        self.repo_dir = Path(repo_dir)
        self.branch = branch
        self.token = token
        self.pull_interval = pull_interval
        self.async_push = async_push
        # A project repository commits only under this directory (spec 0095).
        # None keeps a checkout that is itself the model.
        self.model_prefix = (str(model_prefix).strip("/") if model_prefix else "")
        # Rebase onto the remote before pushing, so a commit made outside
        # the model folder is not a rejected push.
        self.pull_before_push = bool(pull_before_push)
        # Deferred commits (spec 0082): with autosave_seconds > 0 a save
        # is only recorded; autosave(), a baseline, or a named save
        # commits it. 0 keeps the commit-every-save behavior.
        self.autosave_seconds = float(autosave_seconds or 0)
        self.remind_seconds = float(remind_seconds)
        self._pending = {}    # repo-relative path -> scope
        self._scopes = {}     # scope -> {"since", "notes", "autosaved"}
        # scope -> time.monotonic() of its oldest pending save (spec 0127)
        self._pending_since = {}
        self._autosave_timer = None
        self._lock = threading.RLock()  # serializes every git command
        self._last_pull = 0.0
        self._push_pending = False
        self._push_lock = threading.Lock()
        self._push_timer = None
        self._push_done = threading.Event()
        self._push_done.set()
        # Tests stretch this so a flush can run before the timer.
        self.push_delay = 1.0

    def _git(self, *args, check=True):
        cmd = ["git"]
        if self.token:
            basic = base64.b64encode(
                f"x-access-token:{self.token}".encode()).decode()
            cmd += ["-c", f"http.extraHeader=Authorization: Basic {basic}"]
        cmd += ["-c", f"user.name={BOT_NAME}", "-c", f"user.email={BOT_EMAIL}"]
        # The process may inherit a developer gitconfig that signs every
        # commit or turns on fsmonitor. Neither belongs to a hosted save:
        # signing can block on a key helper, and fsmonitor's temp files
        # disappear with the short-lived test repos.
        cmd += ["-c", "commit.gpgsign=false", "-c", "core.fsmonitor=false"]
        cmd += list(args)
        if args[0] != "clone" and not self.repo_dir.is_dir():
            # Without its folder, git would run in the process's working
            # directory and pull, add, or push in whatever repository is
            # there (a background push after a test removed its checkout
            # once staged files in the developer's own clone). Only a
            # clone, which names its target, runs without the folder.
            res = subprocess.CompletedProcess(
                cmd, 128, "", f"the checkout {self.repo_dir} does not exist")
        else:
            res = subprocess.run(
                cmd, cwd=self.repo_dir if args[0] != "clone" else None,
                capture_output=True, text=True)
        if check and res.returncode != 0:
            # stderr never contains the token: it isn't in the URL
            raise RuntimeError(f"git {args[0]} failed: {res.stderr.strip()}")
        return res

    def clone_or_update(self):
        with self._lock:
            if (self.repo_dir / ".git").is_dir():
                self.pull(force=True)
                return
            self.repo_dir.parent.mkdir(parents=True, exist_ok=True)
            self._git("clone", "--branch", self.branch, "--single-branch",
                      self.remote, str(self.repo_dir))
            self._last_pull = time.monotonic()

    def ensure_origin(self):
        """Make this folder a repository with ``origin``, when it is not one yet.

        Used for a project repository GitHub just created empty: the files
        are already in the folder, and the first commit pushes them.
        """
        with self._lock:
            if (self.repo_dir / ".git").is_dir():
                return
            self.repo_dir.mkdir(parents=True, exist_ok=True)
            self._git("init", "-q", "-b", self.branch)
            self._git("remote", "add", "origin", self.remote)

    def pull(self, force=False):
        """Fetch teammates' commits; at most once per pull_interval."""
        with self._lock:
            now = time.monotonic()
            if not force and now - self._last_pull < self.pull_interval:
                return
            self._last_pull = now
            res = self._git("pull", "--rebase", "--autostash", "-q",
                            "origin", self.branch, check=False)
            if res.returncode != 0:
                self._git("rebase", "--abort", check=False)
                print(f"warning: git pull failed: {res.stderr.strip()}",
                      file=sys.stderr)

    def _rel(self, path):
        # with / on Windows too, as git writes paths and model_prefix does
        return Path(path).resolve().relative_to(self.repo_dir.resolve()).as_posix()

    def _require_model(self, rel):
        """Refuse a path outside the model folder of a project repository."""
        prefix = self.model_prefix
        if not prefix:
            return
        for item in rel:
            if item != prefix and not item.startswith(prefix + "/"):
                raise RuntimeError(
                    f"refusing to commit outside {prefix}/: {item}"
                )

    def _known(self, rel):
        """``rel`` without files that are gone and were never committed.

        git refuses a path it has never seen. A save can name one when a
        file was written and removed between two commits.
        """
        gone = [r for r in rel if not (self.repo_dir / r).exists()]
        if not gone:
            return rel
        listed = self._git("ls-files", "-z", "--", *gone, check=False).stdout.split("\0")
        return [r for r in rel if r not in gone or r in listed
                or any(name.startswith(f"{r}/") for name in listed)]

    def commit_and_push(self, paths, message, user=None, allow_empty=False,
                        push_now=False, outside=False):
        """Commit `paths` (written or deleted) as `user`, then push.

        Returns True when a commit was made. `allow_empty` commits the
        message even when nothing changed (a named save after an
        autosave, spec 0082). `push_now` skips the push timer.
        """
        with self._lock:
            rel = [self._rel(p) for p in paths]
            if not outside:
                self._require_model(rel)
            rel = self._known(rel)
            if rel:
                # Paths only. Never `git add -A` of the whole repository.
                self._git("add", "-A", "--", *rel)
            staged = self._git("diff", "--cached", "--quiet", check=False)
            if staged.returncode == 0 and not allow_empty:
                return False  # saved content identical to what's committed
            args = ["commit", "-q", "-m", message]
            if staged.returncode == 0:
                args.append("--allow-empty")
            if user and user.get("guest"):
                name = clean_guest_name(user.get("name")) or "Guest"
                args += ["--author", f"{name} (guest) <{GUEST_EMAIL}>"]
            elif user:
                args += ["--author", f"{user.get('name') or user['login']} "
                                     f"<{_noreply_email(user)}>"]
            if self.model_prefix and rel:
                args += ["--", *rel]
            self._git(*args)
        if self.async_push and not push_now:
            self._schedule_push()
        else:
            self.push()
        return True

    # -- deferred commits (spec 0082) ------------------------------------

    @property
    def deferred(self):
        return self.autosave_seconds > 0

    def _changed(self, rel):
        """Paths among `rel` whose working copy differs from HEAD."""
        if not rel:
            return []
        res = self._git("status", "--porcelain", "--untracked-files=all",
                        "--", *rel, check=False)
        return [line for line in res.stdout.splitlines() if line.strip()]

    def record(self, paths, message, user=None, scope=""):
        """A deferred save: remember the files, commit nothing yet."""
        with self._lock:
            rel = [self._rel(p) for p in paths]
            self._require_model(rel)
            if not self._changed(rel):
                return False  # saved content identical to what's committed
            for r in rel:
                self._pending[r] = scope
            self._pending_since.setdefault(scope, time.monotonic())
            state = self._scopes.setdefault(
                scope, {"since": time.time(), "notes": [], "autosaved": False})
            who = ""
            if user:
                who = user.get("name") or user.get("login") or ""
            note = f"{message} ({who})" if who else message
            if note not in state["notes"]:
                state["notes"].append(note)
            return True

    def _scope_pending(self, scope):
        return [r for r, s in self._pending.items() if s == scope]

    def commit_scope(self, scope, paths, message, user=None):
        """A named commit: `paths` plus the scope's pending files, now.

        Ends the scope's unnamed changes. When everything was already
        autosaved, the commit is empty and carries only the message.
        """
        with self._lock:
            rel = [self._rel(p) for p in paths] + self._scope_pending(scope)
            state = self._scopes.get(scope)
            had_unnamed = bool(state and state["autosaved"])
            files = [self.repo_dir / r for r in dict.fromkeys(rel)]
            made = self.commit_and_push(files, message, user,
                                        allow_empty=had_unnamed and not paths,
                                        push_now=True)
            for r in rel:
                self._pending.pop(r, None)
            self._pending_since.pop(scope, None)
            self._scopes.pop(scope, None)
            return made

    def autosave(self, min_age=0.0):
        """Commit pending files as the bot, and push. True if it did.

        `min_age` (seconds) leaves a project alone until its oldest
        pending save is that old (spec 0127): the timer passes
        `autosave_seconds`. The default commits every pending file, as
        shutdown does.
        """
        with self._lock:
            if not self._pending:
                if self._ahead():
                    self.push()  # an earlier push failed: try again
                return False
            now = time.monotonic()
            scopes = [
                scope for scope in dict.fromkeys(self._pending.values())
                if scope not in self._pending_since
                or now - self._pending_since[scope] >= min_age
            ]
            if not scopes:
                return False  # every pending save is younger than min_age
            rel = [r for r, scope in self._pending.items() if scope in scopes]
            notes = []
            for scope in scopes:
                state = self._scopes.get(scope)
                if state:
                    notes += state["notes"]
                    state["notes"] = []
            count = len(self._changed(rel))
            body = "\n".join(f"- {n}" for n in notes)
            message = f"Autosave: {count} change(s)"
            if body:
                message += "\n\n" + body
            for r in rel:  # committed below, or nothing to commit
                self._pending.pop(r, None)
            for scope in scopes:
                self._pending_since.pop(scope, None)
            made = self.commit_and_push([self.repo_dir / r for r in rel],
                                        message, None, push_now=True)
            for scope in scopes:
                if scope in self._scopes:
                    if made:
                        self._scopes[scope]["autosaved"] = True
                    elif not self._scopes[scope]["autosaved"]:
                        self._scopes.pop(scope)  # reverted: nothing to name
            return made

    def _ahead(self):
        res = self._git("rev-list", "--count", f"origin/{self.branch}..HEAD",
                        check=False)
        return res.returncode == 0 and res.stdout.strip() not in ("", "0")

    def save_status(self, scope):
        """What the page needs to remind about unnamed changes."""
        with self._lock:
            state = self._scopes.get(scope)
            pending = bool(self._scope_pending(scope))
            if state and not pending and not state["autosaved"]:
                # reverted to what is committed: nothing left to name
                self._scopes.pop(scope, None)
                state = None
            return {
                "deferred": self.deferred,
                "pending": pending,
                "unnamedSeconds": (time.time() - state["since"]) if state else None,
                "remindSeconds": self.remind_seconds,
            }

    def _autosave_delay(self):
        """Seconds until the oldest pending save is `autosave_seconds` old.

        A whole period when nothing is pending: a save made meanwhile is
        younger than that when the timer wakes, and the timer then sleeps
        for the rest.
        """
        with self._lock:
            if not self._pending_since:
                return self.autosave_seconds
            due = min(self._pending_since.values()) + self.autosave_seconds
        floor = min(1.0, self.autosave_seconds)
        return min(self.autosave_seconds, max(floor, due - time.monotonic()))

    def start_autosave(self):
        """Autosave a project once its pending saves are autosave_seconds
        old (spec 0127), on a daemon timer."""
        if not self.deferred:
            return

        def tick():
            try:
                self.autosave(min_age=self.autosave_seconds)
            except RuntimeError as exc:
                print(f"warning: autosave failed: {exc}", file=sys.stderr)
            self.start_autosave()

        timer = threading.Timer(self._autosave_delay(), tick)
        timer.daemon = True
        self._autosave_timer = timer
        timer.start()

    def stop_autosave(self):
        timer = self._autosave_timer
        self._autosave_timer = None
        if timer is not None:
            timer.cancel()

    def _schedule_push(self):
        # a burst of saves (switching Views auto-saves) becomes one push
        with self._push_lock:
            self._push_pending = True
            self._push_done.clear()
            if self._push_timer is not None:
                self._push_timer.cancel()
            timer = threading.Timer(self.push_delay, self._push_background)
            self._push_timer = timer
            timer.start()

    def _push_background(self):
        with self._push_lock:
            if not self._push_pending:
                return
            self._push_pending = False
            self._push_timer = None
        try:
            self.push()
        except RuntimeError as exc:
            print(f"warning: {exc}", file=sys.stderr)
        finally:
            self._push_done.set()

    def flush(self, timeout=30):
        """Push a commit that is still waiting on the timer.

        The commit sits in the container until the push. Render sends
        SIGTERM and then drops the disk, so shutdown calls this before
        the process exits. A push that has already started is waited on.
        Deferred saves (spec 0082) are autosaved first.
        """
        if self.deferred:
            self.stop_autosave()
            try:
                self.autosave()
            except RuntimeError as exc:
                print(f"warning: {exc}", file=sys.stderr)
        with self._push_lock:
            timer = self._push_timer
            pending = self._push_pending
            if timer is not None:
                timer.cancel()
                self._push_timer = None
            if pending:
                self._push_pending = False
        if pending:
            try:
                self.push()
            except RuntimeError as exc:
                print(f"warning: {exc}", file=sys.stderr)
            finally:
                self._push_done.set()
            return
        self._push_done.wait(timeout)

    def _rebase_onto_remote(self):
        """Replay local commits onto origin, when that branch exists.

        A repository that has not been pushed yet has nothing to rebase
        onto. A conflict is aborted and raised; the working tree is left
        as it was.
        """
        fetched = self._git("fetch", "-q", "origin", self.branch, check=False)
        if fetched.returncode != 0:
            return
        have = self._git(
            "rev-parse", "--verify", "--quiet", f"origin/{self.branch}",
            check=False)
        if have.returncode != 0:
            return
        res = self._git(
            "rebase", "--autostash", f"origin/{self.branch}", check=False)
        if res.returncode != 0:
            self._git("rebase", "--abort", check=False)
            detail = (res.stderr or res.stdout or "").strip()
            raise RuntimeError(f"git rebase failed: {detail}")

    def push(self):
        with self._lock:
            if self.pull_before_push:
                self._rebase_onto_remote()
            res = self._git("push", "-q", "origin", f"HEAD:{self.branch}",
                            check=False)
            if res.returncode != 0:
                # a commit landed on the remote while this one was made
                if self.pull_before_push:
                    self._rebase_onto_remote()
                else:
                    self.pull(force=True)
                self._git("push", "-q", "origin", f"HEAD:{self.branch}")


def _noreply_email(user):
    # GitHub attributes commits to the account via its noreply address
    if user.get("id"):
        return f"{user['id']}+{user['login']}@users.noreply.github.com"
    return f"{user['login']}@users.noreply.github.com"


def clean_guest_name(raw):
    """The name a guest typed, safe for a git author line and a page.

    Control characters, ``<``, ``>`` and ``"`` are dropped, white space is
    collapsed, and the result is cut to GUEST_NAME_MAX. '' when nothing
    usable is left.
    """
    return clean_person_name(raw)[:GUEST_NAME_MAX].strip()


def guest_login(name):
    """``guest:<name>``. A GitHub login cannot contain ``:``."""
    return "guest:" + "-".join(name.lower().split())


# ----------------------------------------------------------------------
# Sign-in with GitHub, or as a named guest
# ----------------------------------------------------------------------


class GitHubAuth:
    """GitHub OAuth sign-in plus a signed, stateless session cookie.

    Who may sign in with GitHub: the ALLOWED_USERS list when given,
    otherwise anyone GitHub reports as a collaborator on `repo` (checked
    with the server's token at sign-in time). With `guests` on, anyone may
    also sign in as a guest by typing a name (spec 0054). The network calls
    are separate methods so tests can stub them.
    """

    def __init__(self, client_id, client_secret, session_secret, public_url,
                 repo, token=None, allowed_users=None, guests=True):
        self.client_id = client_id
        self.client_secret = client_secret
        self.key = session_secret.encode("utf-8")
        self.public_url = public_url.rstrip("/")
        self.secure = self.public_url.startswith("https://")
        self.repo = repo
        self.token = token
        self.allowed = {u.strip().lower() for u in (allowed_users or [])
                        if u.strip()}
        self.guests = guests

    # -- session cookie -------------------------------------------------

    def sign(self, payload: dict) -> str:
        body = base64.urlsafe_b64encode(
            json.dumps(payload, separators=(",", ":")).encode()).decode()
        mac = hmac.new(self.key, body.encode(), hashlib.sha256).hexdigest()
        return f"{body}.{mac}"

    def verify(self, value: str):
        body, _, mac = (value or "").rpartition(".")
        good = hmac.new(self.key, body.encode(), hashlib.sha256).hexdigest()
        if not body or not hmac.compare_digest(mac.encode(), good.encode()):
            return None
        try:
            payload = json.loads(base64.urlsafe_b64decode(body.encode()))
        except ValueError:
            return None
        if payload.get("exp", 0) < time.time():
            return None
        return payload

    def make_session(self, user) -> str:
        return self.sign({"login": user["login"], "name": user.get("name"),
                          "id": user.get("id"),
                          "exp": int(time.time()) + SESSION_SECONDS})

    def make_guest_session(self, name) -> str:
        return self.sign({"login": guest_login(name), "name": name,
                          "guest": True,
                          "exp": int(time.time()) + SESSION_SECONDS})

    def session_with_unlock(self, user, project_id) -> str:
        """Same session, plus the flag that ``project_id`` was unlocked.

        Flags already on the session stay. The expiry stays the one
        already signed. The password is not stored.
        """
        unlocked = {}
        current = user.get("unlocked")
        if isinstance(current, dict):
            for key, value in current.items():
                if isinstance(key, str) and value is True:
                    unlocked[key] = True
        if isinstance(project_id, str) and project_id:
            unlocked[project_id] = True
        payload = {
            "login": user.get("login"),
            "name": user.get("name"),
            "id": user.get("id"),
            "exp": user.get("exp"),
            "unlocked": unlocked,
        }
        if user.get("guest") is True:
            payload["guest"] = True
        return self.sign(payload)

    def next_cookie(self, path):
        """Remember a sanitized return path across the GitHub redirect."""
        return self._cookie(NEXT_COOKIE, quote(path, safe=""), 600)

    def login_destination(self, cookie_header):
        """The explorer URL to open after sign-in. Never an off-site URL."""
        raw = _read_cookie(cookie_header, NEXT_COOKIE)
        if not raw:
            return "/"
        return explorer_return_path(unquote(raw))

    def clear_next_cookie(self):
        return self._cookie(NEXT_COOKIE, "", 0)

    def unlock_cookie(self, user, project_id):
        remaining = int((user.get("exp") or 0) - time.time())
        if remaining < 1:
            remaining = 1
        return self._cookie(
            SESSION_COOKIE, self.session_with_unlock(user, project_id), remaining
        )

    def session_user(self, cookie_header):
        cookie = _read_cookie(cookie_header, SESSION_COOKIE)
        return self.verify(cookie) if cookie else None

    def _cookie(self, name, value, max_age):
        attrs = f"{name}={value}; Path=/; HttpOnly; SameSite=Lax; Max-Age={max_age}"
        return attrs + ("; Secure" if self.secure else "")

    # -- GitHub calls (stubbed in tests) ---------------------------------

    def exchange_code(self, code):
        data = _http_json(
            "https://github.com/login/oauth/access_token",
            data={"client_id": self.client_id,
                  "client_secret": self.client_secret, "code": code,
                  "redirect_uri": self.public_url + "/auth/callback"})
        if "access_token" not in data:
            raise PermissionError(data.get("error_description", "no token"))
        return data["access_token"]

    def fetch_user(self, access_token):
        return _http_json("https://api.github.com/user", token=access_token)

    def is_allowed(self, login):
        if self.allowed:
            return login.lower() in self.allowed
        url = f"https://api.github.com/repos/{self.repo}/collaborators/{login}"
        try:
            _http_json(url, token=self.token)
            return True  # 204: is a collaborator
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                return False
            raise

    # -- /auth/* routes --------------------------------------------------

    def handle(self, h, path):
        if path == "/auth/login":
            if self.guests:
                self._login_page(h)
            else:
                self._github_redirect(h)
        elif path == "/auth/github":
            self._github_redirect(h)
        elif path == "/auth/guest" and self.guests:
            self._guest(h)
        elif path == "/auth/callback":
            self._callback(h)
        elif path == "/auth/logout":
            h.send_response(302)
            h.send_header("Location", "/auth/signed-out")
            h.send_header("Set-Cookie", self._cookie(SESSION_COOKIE, "", 0))
            h.end_headers()
        elif path == "/auth/signed-out":
            _page(h, 200, "Signed out",
                  '<p>You are signed out. <a href="/auth/login">Sign in again</a></p>')
        elif path == "/auth/me":
            user = self.session_user(h.headers.get("Cookie"))
            if user is None:
                h.send_error(401, "sign in required")
            else:
                me = {"login": user["login"], "name": user.get("name")}
                if user.get("guest") is True:
                    me["guest"] = True
                h._send(json.dumps(me))
        else:
            h.send_error(404)

    def _github_redirect(self, h):
        state = secrets.token_urlsafe(16)
        query = urlencode({"client_id": self.client_id,
                           "redirect_uri": self.public_url + "/auth/callback",
                           "state": state, "allow_signup": "false"})
        h.send_response(302)
        h.send_header("Location",
                      "https://github.com/login/oauth/authorize?" + query)
        h.send_header("Set-Cookie", self._cookie(STATE_COOKIE, state, 600))
        h.end_headers()

    def _login_page(self, h, status=200, name=None, error=""):
        if name is None:
            name = clean_guest_name(unquote(
                _read_cookie(h.headers.get("Cookie"), GUEST_NAME_COOKIE) or ""))
        note = f'<p style="color:#b00020">{_esc(error)}</p>' if error else ""
        _page(h, status, "Sign in",
              f'{note}<form method="post" action="/auth/guest">'
              f'<p><label>Your name<br><input name="name" required '
              f'maxlength="{GUEST_NAME_MAX}" autofocus autocomplete="name" '
              f'value="{_esc(name)}" style="font-size:1em;padding:.4em;'
              f'width:18em"></label></p>'
              f'<p><button type="submit" style="font-size:1em;padding:.4em 1em">'
              f'Continue as guest</button></p></form>'
              f'<p style="color:#555">Your name is recorded on every change '
              f'you save.</p>'
              f'<p>Collaborators on the repo: '
              f'<a href="/auth/github">Sign in with GitHub</a></p>')

    def _guest(self, h):
        if h.command != "POST":
            h.send_error(405)
            return
        origin = h.headers.get("Origin")
        if origin is not None and origin.rstrip("/") != self.public_url:
            h._discard_body()
            _page(h, 403, "Sign-in refused",
                  '<p>That sign-in came from another site. '
                  '<a href="/auth/login">Sign in here</a></p>')
            return
        try:
            length = int(h.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0 or length > GUEST_FORM_MAX_BYTES:
            h.send_error(413)
            return
        raw = h.rfile.read(length).decode("utf-8", "replace") if length else ""
        name = clean_guest_name(parse_qs(raw).get("name", [""])[0])
        if not name:
            self._login_page(h, 400, name="", error="Enter your name.")
            return
        print(f"Guest sign-in: {name}", flush=True)
        h.send_response(302)
        h.send_header("Location", self.login_destination(h.headers.get("Cookie")))
        h.send_header("Set-Cookie", self._cookie(
            SESSION_COOKIE, self.make_guest_session(name), SESSION_SECONDS))
        h.send_header("Set-Cookie", self._cookie(
            GUEST_NAME_COOKIE, quote(name, safe=""), GUEST_NAME_SECONDS))
        h.send_header("Set-Cookie", self.clear_next_cookie())
        h.end_headers()

    def _callback(self, h):
        qs = parse_qs(urlsplit(h.path).query)
        state = qs.get("state", [""])[0]
        expected = _read_cookie(h.headers.get("Cookie"), STATE_COOKIE)
        if not state or not expected or not hmac.compare_digest(
                state.encode(), expected.encode()):
            _page(h, 400, "Sign-in failed",
                  '<p>The sign-in link expired. <a href="/auth/login">Try again</a></p>')
            return
        try:
            user = self.fetch_user(self.exchange_code(qs.get("code", [""])[0]))
            allowed = self.is_allowed(user["login"])
        except (PermissionError, urllib.error.URLError, KeyError) as exc:
            print(f"warning: sign-in failed: {exc}", file=sys.stderr)
            _page(h, 502, "Sign-in failed",
                  '<p>GitHub sign-in failed. <a href="/auth/login">Try again</a></p>')
            return
        if not allowed:
            _page(h, 403, "No access",
                  f"<p>GitHub user <b>{_esc(user['login'])}</b> is not a "
                  f"collaborator on {_esc(self.repo)}. Ask the repo owner "
                  f"to add you.</p>")
            return
        # Signing in does not create or choose a project. The project
        # cookie the browser already has decides what opens; with none,
        # the page shows the project list (spec 0022).
        h.send_response(302)
        h.send_header("Location", self.login_destination(h.headers.get("Cookie")))
        h.send_header("Set-Cookie", self._cookie(
            SESSION_COOKIE, self.make_session(user), SESSION_SECONDS))
        h.send_header("Set-Cookie", self._cookie(STATE_COOKIE, "", 0))
        h.send_header("Set-Cookie", self.clear_next_cookie())
        h.end_headers()


def _read_cookie(header, name):
    if not header:
        return None
    jar = SimpleCookie()
    try:
        jar.load(header)
    except Exception:
        return None
    return jar[name].value if name in jar else None


def _http_json(url, data=None, token=None):
    headers = {"Accept": "application/json",
               "User-Agent": f"system-explorer/{__version__}"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    body = urlencode(data).encode() if data is not None else None
    req = urllib.request.Request(url, data=body, headers=headers)
    with urllib.request.urlopen(req, timeout=15) as r:
        raw = r.read()
    return json.loads(raw) if raw else {}


def _esc(text):
    return (str(text).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def _page(h, status, title, body_html):
    data = (f"<!doctype html><meta charset=utf-8><title>{title}</title>"
            f"<body style='font-family:sans-serif;margin:3em'>"
            f"<h2>{title}</h2>{body_html}</body>").encode("utf-8")
    h.send_response(status)
    h.send_header("Content-Type", "text/html; charset=utf-8")
    h.send_header("Content-Length", str(len(data)))
    h.end_headers()
    h.wfile.write(data)


# ----------------------------------------------------------------------
# Entry point
# ----------------------------------------------------------------------


def _env(name, default=None, required=False):
    value = os.environ.get(name, default)
    if required and not value:
        sys.exit(f"missing required environment variable {name}")
    return value


def _minutes(name, default):
    """An environment variable in minutes, as seconds (spec 0082)."""
    raw = (_env(name, "") or "").strip()
    try:
        value = float(raw) if raw else float(default)
    except ValueError:
        print(f"warning: {name} is not a number; using {default}", flush=True)
        value = float(default)
    return max(value, 0.0) * 60


def serve_until_stopped(server, sync, also=()):
    """Serve until the process is asked to stop, then flush a waiting push.

    SIGTERM is what Render sends on restart. The handler only asks the
    server to leave `serve_forever`; `flush` runs after that returns so
    it is not called from inside the signal handler. ``also`` is flushed
    after ``sync`` (each project repository, spec 0095).
    """
    installed = []
    if threading.current_thread() is threading.main_thread():
        def _stop(signum, frame):
            threading.Thread(target=server.shutdown, daemon=True).start()

        for sig in (signal.SIGTERM, signal.SIGINT):
            installed.append((sig, signal.signal(sig, _stop)))
    try:
        server.serve_forever()
    finally:
        for sig, handler in installed:
            signal.signal(sig, handler)
        sync.flush()
        for item in also:
            item.flush()


def cloud_main():
    """`system-explorer-cloud`: clone the repo, then serve one model folder."""
    repo = _env("GITHUB_REPO", required=True)            # owner/name
    model_path = _env("MODEL_PATH", required=True)       # folder in the repo
    token = _env("GITHUB_TOKEN", required=True)
    branch = _env("GITHUB_BRANCH", "main")
    remote = _env("GIT_REMOTE", f"https://github.com/{repo}.git")
    work_dir = Path(_env("WORK_DIR", "/tmp/system-explorer/repo"))
    port = int(_env("PORT", "8080"))

    sync = GitSync(remote, work_dir, branch, token,
                   pull_interval=float(_env("PULL_INTERVAL", "30")),
                   autosave_seconds=_minutes("AUTOSAVE_MINUTES", 0),
                   remind_seconds=_minutes("REMIND_MINUTES", 5))
    print(f"Cloning {repo}@{branch} ...", flush=True)
    sync.clone_or_update()
    if sync.deferred:
        # spec 0082: saves wait for an autosave, a baseline, or Save version
        print(f"Deferred commits: autosave every "
              f"{sync.autosave_seconds / 60:g} min, reminder after "
              f"{sync.remind_seconds / 60:g} min", flush=True)
        sync.start_autosave()
    else:
        print("Every save is committed and pushed "
              "(set AUTOSAVE_MINUTES to defer)", flush=True)

    folder = (work_dir / model_path).resolve()
    try:
        folder.relative_to(work_dir.resolve())
    except ValueError:
        sys.exit(f"MODEL_PATH escapes the repository: {model_path}")
    if not folder.is_dir():
        sys.exit(f"MODEL_PATH is not a directory: {model_path}")
    # The folder is a workspace. A project that already lives under
    # projects/ is committed with this checkout. A new project is its own
    # repository (spec 0095). Nothing is created until someone asks.
    library = ProjectLibrary(folder)

    if _env("ALLOW_ANONYMOUS") == "1":
        auth = None
        print("WARNING: ALLOW_ANONYMOUS=1 - anyone with the URL can view "
              "and edit. Use only for local testing.", flush=True)
    else:
        auth = GitHubAuth(
            client_id=_env("GITHUB_CLIENT_ID", required=True),
            client_secret=_env("GITHUB_CLIENT_SECRET", required=True),
            session_secret=_env("SESSION_SECRET", required=True),
            public_url=_env("PUBLIC_URL", required=True),
            repo=repo, token=token,
            allowed_users=(_env("ALLOWED_USERS", "") or "").split(","),
            guests=_env("GUEST_SIGN_IN", "1") != "0",
        )
        print("Guest sign-in is " + ("on: anyone with the URL can sign in "
              "with a name and edit (GUEST_SIGN_IN=0 turns it off)."
              if auth.guests else "off."), flush=True)

    # Assistant configuration (optional). The methodology file ships with
    # this tool. The cloned model repo does not contain it.
    assistant_settings = None
    try:
        from assistant.config import explorer_settings
        assistant_settings = explorer_settings(folder, "", port)
        if assistant_settings:
            print(
                f"SE assistant enabled: {assistant_settings.base_url} "
                f"model {assistant_settings.model}",
                flush=True,
            )
        else:
            print(
                "SE assistant disabled (set ASSISTANT_BASE_URL and "
                "ASSISTANT_MODEL to enable)",
                flush=True,
            )
    except ImportError:
        print("SE assistant module not available", flush=True)
    
    # The Review form (spec 0081): the address the reviewers' answers go to.
    # Unset means review.DEFAULT_ADDRESS; "off" turns the form off.
    raw_review = review.configured_address(_env("REVIEW_EMAIL", ""))
    review_email = review.review_address(raw_review)
    if raw_review and not review_email:
        print("warning: REVIEW_EMAIL is not an e-mail address; Review is off",
              flush=True)
    elif review_email:
        print(f"Review form on: answers are e-mailed to {review_email}",
              flush=True)

    # New projects get their own repositories (spec 0095) unless
    # PROJECTS_STORAGE=legacy. Projects already under projects/, and
    # Cool Spine, stay in this checkout.
    from .project_store import GitHubError, open_store
    try:
        store = open_store(library, token, work_dir)
    except ValueError as exc:
        sys.exit(str(exc))
    if store is not None:
        store.autosave_seconds = sync.autosave_seconds
        store.remind_seconds = sync.remind_seconds
        store.pull_interval = sync.pull_interval
        store.async_push = sync.async_push
        try:
            count = store.adopt()
        except GitHubError as exc:
            print(f"warning: could not list project repositories: {exc}",
                  flush=True)
            count = 0
        owner = store.owner or "the token's account"
        visibility = "private" if store.private else "public"
        print(f"New projects: {visibility} repositories {owner}/{store.prefix}* "
              f"with files in {store.model_dir}/ ({count} already cloned)",
              flush=True)
        if sync.deferred:
            store.start_autosave()
    else:
        print("Project storage: legacy (new projects stay in this "
              "repository)", flush=True)

    handler = make_handler(folder, folder / "layout.json",
                           CloudContext(sync, auth, work_dir, store),
                           assistant_settings, library=library,
                           review_email=review_email)
    server = ThreadingHTTPServer(("0.0.0.0", port), handler)
    print(f"Serving workspace {repo}:{model_path} on port {port}", flush=True)
    print("Sign-in opens the project that browser last had open, or the "
          "project list.", flush=True)
    try:
        serve_until_stopped(server, sync, (store,) if store is not None else ())
    except KeyboardInterrupt:
        sync.flush()
        if store is not None:
            store.flush()


if __name__ == "__main__":
    cloud_main()

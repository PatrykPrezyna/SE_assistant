"""Commit and push a baseline from the local explorer (spec 0085).

The local tool writes files only, except here: Set baseline commits the
project's folder in the git repository the workspace is in, with the
person's own git identity, and pushes the branch. Only that folder is
committed; other changes in the repository, staged or not, are left as
they are. Nothing happens when the folder is not in a git repository,
or when SYSTEM_EXPLORER_NO_GIT is set (the test suite sets it).
"""

import os
import subprocess
from pathlib import Path

GIT_TIMEOUT = 60  # seconds; a push that waits for a password gives up


def _git(cwd, *args):
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"  # never wait for a password prompt
    try:
        return subprocess.run(
            ["git", *args], cwd=cwd, capture_output=True, text=True,
            timeout=GIT_TIMEOUT, env=env,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(["git", *args], 1, "", str(exc))


def _first_line(text):
    lines = [line.strip() for line in (text or "").splitlines() if line.strip()]
    return lines[-1] if lines else "git failed"


def repo_root(folder):
    """The top of the git repository `folder` is in, or None."""
    if os.environ.get("SYSTEM_EXPLORER_NO_GIT"):
        return None
    res = _git(folder, "rev-parse", "--show-toplevel")
    if res.returncode != 0 or not res.stdout.strip():
        return None
    return Path(res.stdout.strip()).resolve()


def commit_and_push(paths, message):
    """Commit `paths` (a project folder, or files) with `message`, then push.

    Returns {"repo": bool, "committed": bool, "pushed": bool, "error": str}.
    """
    result = {"repo": False, "committed": False, "pushed": False, "error": ""}
    paths = [Path(p).resolve() for p in paths]
    if not paths:
        return result
    start = paths[0] if paths[0].is_dir() else paths[0].parent
    root = repo_root(start)
    if root is None:
        return result
    result["repo"] = True
    try:
        rel = [p.relative_to(root).as_posix() for p in paths]
    except ValueError:
        result["error"] = "the files are not in the repository"
        return result
    if "." in rel or "" in rel:
        result["error"] = "will not commit the whole repository"
        return result
    add = _git(root, "add", "-A", "--", *rel)
    if add.returncode != 0:
        result["error"] = _first_line(add.stderr)
        return result
    staged = _git(root, "diff", "--cached", "--quiet", "--", *rel)
    if staged.returncode == 0:
        return result  # nothing new in the project since the last commit
    # with a path, git commits only that path; other staged files stay staged
    commit = _git(root, "commit", "-q", "-m", message, "--", *rel)
    if commit.returncode != 0:
        result["error"] = _first_line(commit.stderr or commit.stdout)
        return result
    result["committed"] = True
    push = _git(root, "push", "-q")
    if push.returncode != 0:
        # no upstream yet: push the branch to origin under its own name
        branch = _git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
        if branch and branch != "HEAD" and "upstream" in (push.stderr or ""):
            push = _git(root, "push", "-q", "-u", "origin", branch)
    if push.returncode != 0:
        result["error"] = _first_line(push.stderr)
        return result
    result["pushed"] = True
    return result

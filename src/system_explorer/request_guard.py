"""Checks a request must pass before a local server answers it.

The local explorer and the local assistant listen on 127.0.0.1 and have
no sign-in. A web page open in the same browser can still send requests
to that address, and a DNS name can be pointed at it (DNS rebinding).
Two header checks close both: the request must name a loopback host, and
a write that carries an ``Origin`` must come from the page this server
served. See specs/0017-request-hardening.md.
"""

import json
import os
from urllib.parse import urlsplit

LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
# Extra host names for a forwarded port (a remote workspace, a tunnel).
ALLOWED_HOSTS_ENV = "SYSTEM_EXPLORER_ALLOWED_HOSTS"
WRITE_METHODS = frozenset({"POST", "PUT", "DELETE", "PATCH"})
# A view, a layout, or twenty restored .sysml files fit well inside this.
MAX_BODY_BYTES = 32 * 1024 * 1024


class BadRequestBody(ValueError):
    """A request body the server will not act on."""

    def __init__(self, status, message):
        super().__init__(message)
        self.status = status
        self.message = message


def host_name(value):
    """The host part of a ``Host`` header or a URL authority, lowercased."""
    value = (value or "").strip().lower()
    if not value:
        return ""
    if value.startswith("["):
        end = value.find("]")
        return value[1:end] if end > 0 else ""
    return value.rsplit(":", 1)[0] if value.count(":") == 1 else value


def allowed_hosts(environ=None):
    environ = os.environ if environ is None else environ
    extra = {
        host_name(item)
        for item in (environ.get(ALLOWED_HOSTS_ENV) or "").split(",")
    }
    extra.discard("")
    return LOOPBACK_HOSTS | extra


def local_refusal(method, headers, environ=None):
    """Why a local server should refuse this request, or None.

    ``headers`` is the request's header mapping. A request with no
    ``Host`` and no ``Origin`` is a script or a test client, not a
    browser, and is let through.
    """
    host = headers.get("Host")
    if host and host_name(host) not in allowed_hosts(environ):
        return (
            "this server only answers on 127.0.0.1 or localhost; set "
            f"{ALLOWED_HOSTS_ENV} to allow another host name"
        )
    if (method or "").upper() not in WRITE_METHODS:
        return None
    origin = headers.get("Origin")
    if origin is None:
        return None
    parts = urlsplit(origin.strip())
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return "writes from another site are refused"
    if host and parts.netloc.lower() != host.strip().lower():
        return "writes from another site are refused"
    if host_name(parts.netloc) not in allowed_hosts(environ):
        return "writes from another site are refused"
    return None


def read_json_body(headers, rfile, empty=None, want_object=False):
    """Parse a JSON request body, or raise BadRequestBody.

    A body longer than MAX_BODY_BYTES is refused before it is read.
    ``empty`` is returned for a request with no body; leave it None to
    refuse that too. ``want_object`` refuses a list, a number, or a string.
    """
    raw_length = headers.get("Content-Length")
    try:
        length = int(raw_length) if raw_length not in (None, "") else 0
    except ValueError:
        raise BadRequestBody(400, "Content-Length is not a number") from None
    if length < 0:
        raise BadRequestBody(400, "Content-Length is not a number")
    if length > MAX_BODY_BYTES:
        raise BadRequestBody(413, "request is too large")
    raw = rfile.read(length) if length else b""
    if not raw.strip():
        if empty is not None:
            return empty
        raise BadRequestBody(400, "request body must be JSON")
    try:
        body = json.loads(raw.decode("utf-8"))
    except (UnicodeError, ValueError):
        raise BadRequestBody(400, "request body must be JSON") from None
    if want_object and not isinstance(body, dict):
        raise BadRequestBody(400, "request body must be a JSON object")
    return body

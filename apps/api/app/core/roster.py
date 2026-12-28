"""Signing in to the roster app: for the shift sync, and to check a person's roster password."""

from http.client import HTTPException
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, OpenerDirector, build_opener


class RosterRejected(RuntimeError):
    """The roster answered, and refused this username and password."""


class RosterUnavailable(RuntimeError):
    """The roster could not be asked, so the credentials are neither right nor wrong."""


def sign_in(base: str, username: str, password: str, timeout: float) -> OpenerDirector:
    """An opener holding a signed-in roster session. Blocking: run in a thread."""
    jar = CookieJar()
    opener = build_opener(HTTPCookieProcessor(jar))
    # Cloudflare rejects Python's default User-Agent
    opener.addheaders = [("User-Agent", "datapulse-roster-sync")]

    def cookie(name: str) -> str | None:
        return next((c.value for c in jar if c.name == name), None)

    login = f"{base.rstrip('/')}/accounts/login/"
    try:
        opener.open(login, timeout=timeout).close()  # sets the CSRF cookie
        csrf = cookie("csrftoken")
        if csrf is None:
            raise RosterUnavailable("roster login failed: no CSRF cookie")
        form = {"username": username, "password": password, "csrfmiddlewaretoken": csrf}
        opener.addheaders.append(("Referer", login))
        opener.open(login, urlencode(form).encode(), timeout=timeout).close()
    except HTTPError as e:
        # signed in, but the page it redirects to failed: the credentials were still right
        if cookie("sessionid") is None:
            raise RosterUnavailable(f"roster login failed: HTTP {e.code}") from e
    except (OSError, HTTPException) as e:  # DNS, refused, TLS, timeout, garbled answer
        if cookie("sessionid") is None:
            raise RosterUnavailable("roster login failed: no answer") from e
    if cookie("sessionid") is None:
        raise RosterRejected("roster login failed")
    return opener

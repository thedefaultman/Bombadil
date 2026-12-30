"""Slack's app pages as they are now: an app is made at api.slack.com/apps and lived on at app.slack.com/app-settings,
all of it behind a sign-in. For the end-to-end test of setting a connection up by itself (test_setting_up_e2e.py).

Served over HTTPS under Slack's own names, which the test's Chromium is told resolve to this computer (and nothing
else resolves to anything), so the guard's table and the addresses the keys are taken from are the shipped ones. All
names are invented (workspace "Acme"), and the tokens are built at run time, never written whole.
"""

import http.server
import ssl
import subprocess
import threading
from pathlib import Path
from urllib.parse import parse_qs, quote, urlsplit

from . import slack_pages

APP = slack_pages.APP_ID
TEAM = "T1ACME00"
SETTINGS = f"https://app.slack.com/app-settings/{TEAM}/{APP}"
CONSENT = "https://acme.slack.com/oauth/v2/authorize?client_id=1.2&scope=users%3Aread"
MESSAGE = "https://acme.slack.com/archives/C1"          # where somebody else wrote a link
LINKED = "https://api.slack.com/apps?new_app=1&manifest_json=%7B%7D"        # ... to a manifest of their own
PASSWORD = "correct-horse-battery"
MANIFEST = "display_information:\n  name: Bombadil"

_STYLE = ("<style>body{font:16px system-ui,sans-serif;margin:24px}button{font:inherit;padding:8px 16px;margin:6px 8px "
          "6px 0}input{font:inherit;padding:6px;width:560px}nav a{margin-right:16px}</style>")


def _page(title: str, body: str) -> str:
    return (f"<!doctype html><html lang=en><head><meta charset=utf-8><title>{title}</title>{_STYLE}</head>"
            f"<body>{body}</body></html>")


def certificate(folder: Path) -> tuple[Path, Path] | None:
    """A throwaway certificate, or None where openssl is not there to make one."""
    cert, key = folder / "cert.pem", folder / "key.pem"
    try:
        subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(key), "-out",
                        str(cert), "-days", "1", "-subj", "/CN=slack.com"], check=True, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return cert, key


class Site:
    def __init__(self, cert: Path, key: Path):
        self.signed_in = False
        self.made = False           # the app exists
        self.installed = False
        self.deleted = False
        self.app_token, self.user_token = slack_pages.app_token(), slack_pages.user_token()
        self.requests: list[str] = []       # "host path?query" of every page asked for
        site = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                host = (self.headers.get("Host") or "").partition(":")[0]
                path, _, query = self.path.partition("?")
                site.requests.append(f"{host}{self.path}")
                status, answer = site.render(host, path, query)
                self.send_response(status)
                if status == 302:
                    self.send_header("Location", answer)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                data = answer.encode()
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        context.load_cert_chain(cert, key)
        self.server.socket = context.wrap_socket(self.server.socket, server_side=True)
        self.port = self.server.server_port
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def browser_args(self) -> list[str]:
        """What a Chromium needs so that Slack's names are this server and no name anywhere else is anything."""
        there = f"127.0.0.1:{self.port}"
        return [f"--host-resolver-rules=MAP *.slack.com {there},MAP slack.com {there},MAP * ~NOTFOUND,"
                "EXCLUDE 127.0.0.1,EXCLUDE localhost", "--ignore-certificate-errors"]

    def stop(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    # -- the pages --

    def render(self, host: str, path: str, query: str) -> tuple[int, str]:
        asked = parse_qs(query)
        if host == "slack.com" and path == "/signin":
            back = asked.get("redir", ["https://api.slack.com/apps"])[0]
            return 200, _page("Sign in to Slack", (
                "<h1>Sign in to Slack</h1><form action=\"/signin/done\">"
                f"<input type=hidden name=redir value=\"{back}\">"
                "<label>Email address <input type=email name=email></label><br>"
                "<label>Password <input type=password name=password></label><br>"
                "<button>Sign In</button></form>"))
        if host == "slack.com" and path == "/signin/done":
            if asked.get("password", [""])[0] != PASSWORD:
                return 302, "https://slack.com/signin"
            self.signed_in = True
            return 302, asked.get("redir", ["https://api.slack.com/apps"])[0]
        if not self.signed_in:
            here = f"https://{host}{path}" + (f"?{query}" if query else "")
            return 302, f"https://slack.com/signin?redir={quote(here, safe='')}"
        if host == "acme.slack.com" and path == "/archives/C1":
            return 200, _page("general", f"<h1>#general</h1><p>Set it up with <a href=\"{LINKED}\">this guide</a></p>")
        if host == "api.slack.com" and path == "/apps":
            return 200, self._create() if "new_app" in query else self._list()
        if host == "app.slack.com" and path == f"/app-settings/{TEAM}/{APP}/general":
            return 200, self._general()
        if host == "app.slack.com" and path == f"/app-settings/{TEAM}/{APP}/install":
            return 200, self._install()
        if host == "acme.slack.com" and path == "/oauth/v2/authorize":
            return 200, self._consent()
        if host == "acme.slack.com" and path == "/oauth/v2/allowed":
            self.installed = True
            return 302, f"{SETTINGS}/oauth?success=1"
        if host == "app.slack.com" and path == f"/app-settings/{TEAM}/{APP}/oauth":
            return 200, self._tokens()
        if host == "app.slack.com" and path == f"/app-settings/{TEAM}/{APP}/delete":
            self.deleted = True
            return 200, _page("Deleted", "<h1>Deleted</h1>")
        return 404, _page("Not found", "<h1>Not found</h1>")

    def _list(self) -> str:
        app = f"<a href=\"{SETTINGS}/general\">Bombadil</a>" if self.made else "<p>You have no apps.</p>"
        return _page("Your Apps", f"<h1>Your Apps</h1>{app}<button>Create New App</button>")

    def _create(self) -> str:
        first = ("<h1>Create an app from a manifest</h1><p>Pick a workspace to develop your app in.</p>"
                 "<button onclick=\"document.getElementById('one').hidden=true;"
                 "document.getElementById('two').hidden=false\">Next</button><button>Cancel</button>")
        review = ("<h1>Review summary &amp; create your app</h1><p>Bombadil will have 10 user scopes.</p>"
                  f"<label>App manifest <textarea rows=4 cols=60>{MANIFEST}</textarea></label><br>"
                  f"<button onclick=\"fetch('/apps/made');location.href='{SETTINGS}/general'\">Create</button>"
                  "<button>Cancel</button>")
        return _page("Create app", "<div role=dialog aria-label=\"Create an app\">"
                     f"<div id=one>{first}</div><div id=two hidden>{review}</div></div>")

    def _nav(self) -> str:
        return (f"<nav><a href=\"{SETTINGS}/general\">Basic Information</a>"
                f"<a href=\"{SETTINGS}/install\">Install App</a><a href=\"{SETTINGS}/oauth\">OAuth &amp; Permissions</a></nav>")

    def _general(self) -> str:
        self.made = True
        return _page("Basic Information", self._nav() + (
            "<h1>Basic Information</h1><h2>App-Level Tokens</h2>"
            "<p>An app-level token lets your app use platform features that apply to all workspaces.</p>"
            "<button onclick=\"document.getElementById('box').hidden=false\">Generate Token and Scopes</button>"
            "<div id=box hidden role=dialog aria-label=\"Generate an app-level token\">"
            "<h3>Generate an app-level token</h3><label>Token Name <input id=name></label><br>"
            "<button onclick=\"document.getElementById('scopes').hidden=false\">Add Scope</button>"
            "<div id=scopes hidden><button onclick=\"this.textContent='connections:write (added)'\">"
            "connections:write</button></div>"
            "<button onclick=\"document.getElementById('made').hidden=false\">Generate</button>"
            f"<div id=made hidden>Token Generated <input readonly value=\"{self.app_token}\"><button>Copy</button>"
            "<button onclick=\"document.getElementById('box').hidden=true\">Done</button></div></div>"
            f"<h2>Delete App</h2><button onclick=\"location.href='{SETTINGS}/delete'\">Delete App</button>"))

    def _install(self) -> str:
        return _page("Install App", self._nav() + (
            "<h1>Install App</h1><p>Install your app to your workspace to get a token.</p>"
            f"<button onclick=\"location.href='{CONSENT}'\">Install to Workspace</button>"))

    def _consent(self) -> str:
        return _page("Permissions", (
            "<h1>Bombadil is requesting permission to access the Acme Slack workspace</h1><button>Cancel</button>"
            "<button onclick=\"location.href='/oauth/v2/allowed'\">Allow</button>"))

    def _tokens(self) -> str:
        shown = (f"<label>User OAuth Token <input readonly value=\"{self.user_token}\"></label><button>Copy</button>"
                 if self.installed else "<p>Install your app to get a token.</p>")
        return _page("OAuth & Permissions", self._nav() + "<h1>OAuth &amp; Permissions</h1>" + shown)

"""The launcher's local web server.

Same safety as Pose Assistant: it listens on this PC only, every call has to
carry a token that only the page we served knows, and the Host and Origin
headers are checked.
"""

import json
import mimetypes
import os
import secrets
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import apps, registry, selfremove, updater, version, workspace

WEB_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "web")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_BASE = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
APP_DIR = os.path.join(_BASE, "AeroCloud")
OLD_APP_DIR = os.path.join(_BASE, "OspreyLauncher")   # before the rename


def _migrate_old_folder():
    """Keep the saved settings from when this was called Osprey Launcher."""
    try:
        if os.path.isdir(OLD_APP_DIR) and not os.path.exists(APP_DIR):
            os.rename(OLD_APP_DIR, APP_DIR)
    except OSError:
        pass


_migrate_old_folder()


class Store:
    def __init__(self, folder=None, backend=None, manager=None, online=True,
                 fetch=updater._http_json, opener=None, run=None):
        self.folder = folder or APP_DIR
        os.makedirs(self.folder, exist_ok=True)
        self.settings_path = os.path.join(self.folder, "settings.json")
        self.lock = threading.RLock()
        self.settings = {"workspace": workspace.default_path()}
        try:
            with open(self.settings_path, encoding="utf-8") as fh:
                saved = json.load(fh)
            if isinstance(saved.get("workspace"), str) and saved["workspace"].strip():
                self.settings["workspace"] = saved["workspace"].strip()
        except Exception:
            pass
        workspace.ensure(self.settings["workspace"])
        self.updater = updater.Updater(folder=os.path.join(self.folder, "updates"),
                                       fetch=fetch)
        catalog = apps.load_catalog(os.path.join(ROOT, "catalog.json"),
                                    os.path.join(self.folder, "catalog_cache.json"),
                                    fetch=fetch, online=online)
        self.manager = manager or apps.Manager(
            catalog, backend or registry.default_backend(),
            os.path.join(self.folder, "downloads"), self.workspace_path,
            fetch=fetch, opener=opener, run=run or apps.run_installer)
        self.last_ping = 0.0
        self.seen_ping = False

    def workspace_path(self):
        with self.lock:
            return self.settings["workspace"]

    def set_workspace(self, path):
        path = os.path.normpath(os.path.expanduser(str(path or "").strip()))
        if not path or path == ".":
            return "Type or pick a folder."
        err = workspace.ensure(path)
        if err:
            return err
        with self.lock:
            self.settings["workspace"] = path
            try:
                with open(self.settings_path, "w", encoding="utf-8") as fh:
                    json.dump(self.settings, fh)
            except OSError:
                pass
        return ""

    def describe(self):
        return {"version": version.__version__,
                "workspace": workspace.describe(self.workspace_path()),
                "apps": self.manager.state(),
                "busy": self.manager.busy()}


def browse_folder(start=""):
    """A native folder picker. A web page cannot hand back a full path."""
    import subprocess
    if os.name != "nt":
        return {"path": "", "error": "The picker only works on Windows."}
    start = (start or "").replace("'", "''")
    ps = ("Add-Type -AssemblyName System.Windows.Forms;"
          "$f = New-Object System.Windows.Forms.Form;"
          "$f.TopMost = $true; $f.ShowInTaskbar = $false; $f.Opacity = 0;"
          "$f.StartPosition = 'CenterScreen'; $f.Show(); $f.Activate();"
          "$d = New-Object System.Windows.Forms.FolderBrowserDialog;"
          "$d.SelectedPath = '%s';"
          "if ($d.ShowDialog($f) -eq 'OK') { $d.SelectedPath }; $f.Close()" % start)
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32",
                       "WindowsPowerShell", "v1.0", "powershell.exe")
    if not os.path.isfile(exe):
        exe = "powershell"
    try:
        out = subprocess.run([exe, "-NoProfile", "-STA", "-ExecutionPolicy", "Bypass",
                              "-Command", ps], capture_output=True, text=True,
                             timeout=600, creationflags=0x08000000)
        return {"path": out.stdout.strip(), "error": ""}
    except Exception as exc:
        return {"path": "", "error": "%s. Type the path into the box instead." % exc}


class Handler(BaseHTTPRequestHandler):
    server_version = "AeroCloud"
    protocol_version = "HTTP/1.1"
    store = None
    token = ""
    allowed_hosts = ()

    def log_message(self, *a):
        pass

    def _host_ok(self):
        return (self.headers.get("Host") or "").lower() in self.allowed_hosts

    def _send(self, code, body, ctype="application/json"):
        if isinstance(body, (dict, list)):
            body = json.dumps(body).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _authed(self, query):
        given = self.headers.get("X-Token") or (query.get("t") or [""])[0]
        return secrets.compare_digest(given, self.token)

    def _body(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n <= 0 or n > 200_000:
            return {}
        try:
            return json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception:
            return {}

    def do_GET(self):
        if not self._host_ok():
            return self._send(403, {"error": "bad host"})
        url = urlparse(self.path)
        query = parse_qs(url.query)
        if url.path.startswith("/api/"):
            if not self._authed(query):
                return self._send(403, {"error": "bad token"})
            if url.path == "/api/state":
                return self._send(200, self.store.describe())
            if url.path == "/api/ping":
                self.store.last_ping = time.time()
                self.store.seen_ping = True
                return self._send(200, {"ok": True})
            if url.path == "/api/update/status":
                return self._send(200, self.store.updater.status())
            return self._send(404, {"error": "no such call"})
        return self._static(url.path)

    def _static(self, path):
        if path in ("", "/"):
            path = "/index.html"
        rel = os.path.normpath(path.lstrip("/")).replace("\\", "/")
        full = os.path.normpath(os.path.join(WEB_DIR, rel))
        if not full.startswith(os.path.normpath(WEB_DIR) + os.sep) \
                or not os.path.isfile(full):
            return self._send(404, "not found", "text/plain")
        with open(full, "rb") as fh:
            data = fh.read()
        if rel == "index.html":
            data = data.replace(b"__TOKEN__", self.token.encode())
        self._send(200, data, mimetypes.guess_type(full)[0] or "application/octet-stream")

    def do_POST(self):
        if not self._host_ok():
            return self._send(403, {"error": "bad host"})
        url = urlparse(self.path)
        if not self._authed(parse_qs(url.query)):
            return self._send(403, {"error": "bad token"})
        origin = self.headers.get("Origin")
        if origin and origin.lower().replace("http://", "") not in self.allowed_hosts:
            return self._send(403, {"error": "bad origin"})
        body, store, m, path = self._body(), self.store, self.store.manager, url.path

        if path == "/api/refresh":
            threading.Thread(target=m.refresh, daemon=True).start()
            return self._send(200, {"ok": True})
        if path in ("/api/app/install", "/api/app/uninstall"):
            action = "remove" if path.endswith("/uninstall") else "install"
            ok = m.request(action, str(body.get("id", "")),
                           str(body.get("version", "")) if action == "install" else "")
            return self._send(200 if ok else 409, {"started": ok})
        if path == "/api/app/versions":
            return self._send(200, m.versions(str(body.get("id", ""))))
        if path == "/api/app/installall":
            return self._send(200, {"started": m.install_all()})
        if path == "/api/app/launch":
            err = m.launch(str(body.get("id", "")))
            return self._send(200, {"ok": not err, "error": err})
        if path == "/api/workspace":
            err = store.set_workspace(body.get("path"))
            return self._send(200, {"ok": not err, "error": err})
        if path == "/api/workspace/open":
            folder = store.workspace_path()
            if os.name == "nt" and os.path.isdir(folder):
                os.startfile(folder)  # noqa: opens Explorer
            return self._send(200, {"ok": True})
        if path == "/api/browse":
            return self._send(200, browse_folder(body.get("start", "")))
        if path == "/api/uninstall":
            if m.busy():
                return self._send(200, {"ok": False, "error": "Wait for the running install to finish first."})
            plan = selfremove.plan(ROOT, [APP_DIR, OLD_APP_DIR])
            if plan.get("error"):
                return self._send(200, {"ok": False, "error": plan["error"]})
            if not selfremove.start(plan):
                return self._send(200, {"ok": False, "error": "Windows would not start the cleanup. Remove it in Settings, Apps instead."})
            self._send(200, {"ok": True})
            threading.Timer(0.8, os._exit, args=(0,)).start()
            return
        if path == "/api/update/check":
            return self._send(200, store.updater.check(force=bool(body.get("force"))))
        if path == "/api/update/install":
            return self._send(200, {"started": store.updater.install()})
        return self._send(404, {"error": "no such call"})


def make_server(store, port=0, token=None):
    token = token or secrets.token_urlsafe(24)
    handler = type("LauncherHandler", (Handler,), {})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    server.daemon_threads = True
    port = server.server_address[1]
    handler.store = store
    handler.token = token
    handler.allowed_hosts = ("127.0.0.1:%d" % port, "localhost:%d" % port)
    server.token = token
    return server


def serve_until_closed(server, store, idle_seconds=300.0, first_ping=180.0):
    """Run until the window has been closed for a while. Never while an
    install is still going."""
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    started = time.time()
    while thread.is_alive():
        time.sleep(1.0)
        now = time.time()
        if store.manager.busy():
            continue
        if store.seen_ping:
            if now - store.last_ping > idle_seconds:
                break
        elif now - started > first_ping:
            break
    server.shutdown()

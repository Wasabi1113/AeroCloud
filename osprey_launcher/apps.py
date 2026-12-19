"""The library: what can be installed, what is installed, and doing it.

An app is installed by downloading the installer attached to its newest
GitHub Release and running it quietly. Updating is the same thing. The
installer replaces the old files, so there is only one way in.
"""

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time
import urllib.request

from . import updater, version, winfront

CACHE_SECONDS = 600
NO_WINDOW = 0x08000000
DETACHED = 0x00000008 | 0x00000200


# ------------------------------------------------------------- the catalog
def valid_entry(e):
    """Only entries that look right and come from an allowed owner pass."""
    try:
        if not re.fullmatch(r"[a-z0-9_]{1,40}", str(e.get("id", ""))):
            return False
        if not str(e.get("name", "")).strip():
            return False
        if e.get("status") == "soon":
            return True
        owner, _, name = str(e.get("repo", "")).partition("/")
        if owner not in version.ALLOWED_OWNERS \
                or not re.fullmatch(r"[A-Za-z0-9_.\-]{1,80}", name):
            return False
        if not re.fullmatch(r"\{[0-9A-Fa-f\-]{36}\}", str(e.get("app_id", ""))):
            return False
        run = e.get("run") or {}
        exe = str(run.get("exe", "")).replace("/", "\\")
        if not exe or exe.startswith("\\") or ":" in exe or ".." in exe.split("\\"):
            return False
        return all(isinstance(a, str) for a in run.get("args", []))
    except Exception:
        return False


def _safe_image(name):
    """A picture shipped in the web folder: a plain file name, nothing else."""
    name = str(name or "")
    return name if re.fullmatch(r"[A-Za-z0-9_]+\.png", name) else ""


def clean_catalog(data):
    apps = data.get("apps") if isinstance(data, dict) else None
    if not isinstance(apps, list):
        return []
    return [a for a in apps if isinstance(a, dict) and valid_entry(a)]


def load_catalog(bundled_path, cache_path, fetch=updater._http_json,
                 url=version.CATALOG_URL, online=True):
    """The newest list we can get: the web, then the saved copy, then the
    one shipped with the launcher."""
    if online:
        try:
            apps = clean_catalog(fetch(url))
            if apps:
                try:
                    with open(cache_path, "w", encoding="utf-8") as fh:
                        json.dump({"apps": apps}, fh)
                except OSError:
                    pass
                return apps
        except Exception:
            pass
    for path in (cache_path, bundled_path):
        try:
            with open(path, encoding="utf-8") as fh:
                apps = clean_catalog(json.load(fh))
            if apps:
                return apps
        except Exception:
            continue
    return []


# ------------------------------------------------------------- doing things
def run_installer(path, args):
    """Run an installer and wait. Returns its exit code."""
    flags = NO_WINDOW if sys.platform == "win32" else 0
    return subprocess.run([path] + list(args), creationflags=flags).returncode


def start_program(exe, args, cwd, env):
    subprocess.Popen([exe] + list(args), cwd=cwd, env=env,
                     creationflags=DETACHED if sys.platform == "win32" else 0,
                     close_fds=True)


def uninstall_path(command):
    """The unins000.exe path out of Windows' quoted uninstall string."""
    m = re.match(r'\s*"([^"]+)"', command or "")
    return m.group(1) if m else (command or "").strip()


class Manager:
    def __init__(self, catalog, registry, folder, workspace_fn,
                 fetch=updater._http_json, opener=None,
                 run=run_installer, start=start_program):
        self.catalog = catalog
        self.registry = registry
        self.folder = folder
        self.workspace_fn = workspace_fn
        self.fetch = fetch
        self.opener = opener or updater.Updater._open
        self.run = run
        self.start = start
        self.lock = threading.RLock()
        self.latest = {}                     # id -> (time, info)
        self.tasks = {}                      # id -> state dict
        self.queue = []
        self.worker = None
        self.remove_wait = 90.0
        self.release_lists = {}              # id -> releases last listed

    def exe_path(self, e, rec):
        """Where the program's start file should be, or '' when it cannot be
        inside its install folder."""
        if not rec or not rec.get("location"):
            return ""
        base = os.path.normpath(rec["location"])
        exe = os.path.normpath(os.path.join(
            base, *e["run"]["exe"].replace("/", "\\").split("\\")))
        return exe if exe.startswith(base + os.sep) else ""

    # -- looking ---------------------------------------------------------
    def entry(self, app_id):
        for e in self.catalog:
            if e["id"] == app_id:
                return e
        return None

    def newest(self, e, force=False):
        """The newest release of an app, or None when GitHub is out of reach."""
        with self.lock:
            hit = self.latest.get(e["id"])
            if hit and not force and time.time() - hit[0] < CACHE_SECONDS:
                return hit[1]
        info = updater.look(e["repo"], "0.0.0", self.fetch)
        with self.lock:
            if info["ok"] or hit is None:
                self.latest[e["id"]] = (time.time(), info)
            # A forced look returns what GitHub said just now, even if that is
            # a failure, so an install never runs on an old answer.
            return info if force else self.latest[e["id"]][1]

    def refresh(self, force=True):
        for e in self.catalog:
            if e.get("status") != "soon":
                self.newest(e, force)

    def versions(self, app_id):
        """Every installable release of a program, newest first, for going
        back to an older one. {"ok", "error", "versions", "installed"}."""
        e = self.entry(app_id)
        if e is None or e.get("status") == "soon":
            return {"ok": False, "error": "That program is not available yet.",
                    "versions": [], "installed": ""}
        rec = self.registry.read(e["app_id"]) or {}
        try:
            found = updater.releases(e["repo"], self.fetch)
        except Exception as exc:
            return {"ok": False, "versions": [], "installed": rec.get("version", ""),
                    "error": "Could not reach GitHub (%s)." % type(exc).__name__}
        with self.lock:
            self.release_lists[app_id] = found
        return {"ok": True, "error": "", "versions": found,
                "installed": rec.get("version", "")}

    def busy(self):
        with self.lock:
            return bool(self.queue) or any(
                t["state"] in ("queued", "downloading", "installing", "removing")
                for t in self.tasks.values())

    def state(self):
        out = []
        for e in self.catalog:
            item = {"id": e["id"], "name": e["name"],
                    "tagline": e.get("tagline", ""),
                    "description": e.get("description", ""),
                    "icon": e.get("icon", ""), "accent": e.get("accent", "#0096ff"),
                    "art": e.get("art") if e.get("art") in ("pose_car", "flow", "driver_view") else "",
                    "soon": e.get("status") == "soon", "installed": False,
                    "installed_version": "", "latest": "", "update": False, "damaged": False,
                    "size": 0, "reachable": True, "task": self.task(e["id"])}
            if not item["soon"]:
                rec = self.registry.read(e["app_id"])
                if rec:
                    item["installed"] = True
                    item["installed_version"] = rec.get("version", "")
                    exe = self.exe_path(e, rec)
                    item["damaged"] = not exe or not os.path.isfile(exe)
                with self.lock:
                    hit = self.latest.get(e["id"])
                if hit:
                    info = hit[1]
                    item["reachable"] = bool(info["ok"])
                    item["latest"] = info["latest"] if info["ok"] else ""
                    item["size"] = info["size"]
                    have = updater.parse_version(item["installed_version"])
                    new = updater.parse_version(item["latest"])
                    item["update"] = bool(item["installed"] and have and new
                                          and new > have)
            out.append(item)
        return out

    def task(self, app_id):
        with self.lock:
            return dict(self.tasks.get(app_id) or
                        {"state": "idle", "done": 0, "total": 0, "error": ""})

    def _set(self, app_id, **kw):
        with self.lock:
            t = self.tasks.setdefault(app_id, {
                "state": "idle", "done": 0, "total": 0, "error": ""})
            t.update(kw)

    # -- asking ----------------------------------------------------------
    def request(self, action, app_id, version=""):
        """Queue an install, update or uninstall. Returns False if refused.
        version picks one release instead of the newest."""
        e = self.entry(app_id)
        if e is None or e.get("status") == "soon":
            return False
        with self.lock:
            if self.task(app_id)["state"] in ("queued", "downloading",
                                              "installing", "removing"):
                return False
            self._set(app_id, state="queued", done=0, total=0, error="")
            self.queue.append((action, app_id, str(version or "")))
            if self.worker is None or not self.worker.is_alive():
                self.worker = threading.Thread(target=self._work, daemon=True)
                self.worker.start()
        return True

    def install_all(self):
        """Install what is missing and update what is old."""
        count = 0
        for item in self.state():
            if item["soon"] or not item["reachable"] and not item["installed"]:
                continue
            if not item["installed"] or item["update"] or item["damaged"]:
                count += bool(self.request("install", item["id"]))
        return count

    def _work(self):
        while True:
            with self.lock:
                if not self.queue:
                    return
                action, app_id, version = self.queue.pop(0)
            try:
                if action == "remove":
                    self._remove(app_id)
                else:
                    self._install(app_id, version)
                self._set(app_id, state="idle", error="")
            except Exception as exc:
                self._set(app_id, state="error", error=str(exc) or type(exc).__name__)

    def _pick(self, e, version):
        """The release with this version number, as an install info dict."""
        want = updater.parse_version(version)
        with self.lock:
            known = list(self.release_lists.get(e["id"]) or [])
        if not any(updater.parse_version(r["version"]) == want for r in known):
            try:
                known = updater.releases(e["repo"], self.fetch)
            except Exception:
                raise RuntimeError("Could not reach GitHub.")
        for r in known:
            if want is not None and updater.parse_version(r["version"]) == want:
                return {"ok": True, "latest": r["version"], "url": r["url"],
                        "size": r["size"], "sha256": r["sha256"], "error": ""}
        raise RuntimeError("Version %s has no installer to download." % version)

    def _install(self, app_id, version=""):
        e = self.entry(app_id)
        info = self._pick(e, version) if version else self.newest(e, force=True)
        if not info["ok"]:
            raise RuntimeError(info["error"] or "Could not reach GitHub.")
        if not info["url"]:
            raise RuntimeError("There is no installer to download yet.")
        os.makedirs(self.folder, exist_ok=True)
        final = os.path.join(self.folder, "%s-%s-Setup.exe" % (e["id"], info["latest"]))
        part = final + ".part"
        sha, done = hashlib.sha256(), 0
        self._set(app_id, state="downloading", total=info["size"], done=0)
        with self.opener(info["url"]) as resp, open(part, "wb") as fh:
            while True:
                chunk = resp.read(262144)
                if not chunk:
                    break
                fh.write(chunk)
                sha.update(chunk)
                done += len(chunk)
                self._set(app_id, done=done)
        if info["size"] and done != info["size"]:
            raise RuntimeError("The download was cut short.")
        if info["sha256"] and sha.hexdigest() != info["sha256"]:
            raise RuntimeError("The download did not match its checksum.")
        os.replace(part, final)
        self._set(app_id, state="installing")
        code = self.run(final, ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART",
                                "/CLOSEAPPLICATIONS", "/NOLAUNCH=1"])
        if code != 0:
            raise RuntimeError("The installer stopped with code %s." % code)
        if not self.registry.read(e["app_id"]):
            raise RuntimeError("The installer finished but the program was not found.")
        try:
            os.remove(final)
        except OSError:
            pass

    def _remove(self, app_id):
        e = self.entry(app_id)
        rec = self.registry.read(e["app_id"])
        if not rec:
            return
        self._set(app_id, state="removing")
        unins = uninstall_path(rec.get("uninstall"))
        if unins and os.path.isfile(unins):
            code = self.run(unins, ["/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART"])
            if code != 0:
                raise RuntimeError("The uninstaller stopped with code %s." % code)
            # The uninstaller can hand over to a temporary copy and return
            # early, so wait until Windows no longer lists the program.
            deadline = time.time() + self.remove_wait
            while self.registry.read(e["app_id"]) and time.time() < deadline:
                time.sleep(0.5)
        if self.registry.read(e["app_id"]):
            # Its files are gone or the uninstaller is missing. Clear the
            # leftover record so the card is not stuck on "installed".
            folder = rec.get("location") or ""
            if not folder or not os.path.isdir(folder) or not unins or not os.path.isfile(unins):
                self.registry.remove(e["app_id"])
            if self.registry.read(e["app_id"]):
                raise RuntimeError("Windows still lists it. Remove it in Settings, Apps.")

    # -- playing ---------------------------------------------------------
    def launch(self, app_id):
        """Start an installed program with the workspace set. Returns an error
        text or ''."""
        e = self.entry(app_id)
        if e is None or e.get("status") == "soon":
            return "That program is not available yet."
        rec = self.registry.read(e["app_id"])
        if not rec or not rec.get("location"):
            return "It is not installed."
        base = os.path.normpath(rec["location"])
        exe = self.exe_path(e, rec)
        if not exe or not os.path.isfile(exe):
            return "The program's files are missing from %s. Press Repair to install it again." % base
        env = dict(os.environ)
        env["OSPREY_WORKSPACE"] = self.workspace_fn()
        env["OSPREY_LAUNCHER"] = version.__version__
        winfront.allow_any_to_front()
        try:
            self.start(exe, e["run"].get("args", []), base, env)
        except OSError as exc:
            return "Could not start it: %s" % exc.strerror
        title = str(e.get("window_title") or "").strip()
        if title:
            winfront.bring_to_front_later(title)
        return ""

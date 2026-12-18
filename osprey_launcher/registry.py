"""Finds out which programs are installed.

The installers are made with Inno Setup, which records every install under
the Windows uninstall list. That record is the single source of truth, so a
program installed or removed by hand is noticed too.

On a machine without Windows (tests, the demo) a small JSON file stands in.
"""

import json
import os
import sys
import tempfile

UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\%s_is1"


class WindowsRegistry:
    def read(self, app_id):
        import winreg
        views = (0, winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY)
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for view in views:
                try:
                    key = winreg.OpenKey(hive, UNINSTALL % app_id, 0,
                                         winreg.KEY_READ | view)
                except OSError:
                    continue
                with key:
                    def val(name):
                        try:
                            return str(winreg.QueryValueEx(key, name)[0])
                        except OSError:
                            return ""
                    return {"location": (val("InstallLocation") or val("Inno Setup: App Path")).rstrip("\\/"),
                            "version": val("DisplayVersion"),
                            "uninstall": val("UninstallString")}
        return None

    def remove(self, app_id):
        """Deletes a leftover record. Only for this user's own list."""
        import winreg
        for view in (0, winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                winreg.DeleteKeyEx(winreg.HKEY_CURRENT_USER, UNINSTALL % app_id, view, 0)
            except OSError:
                pass


class FakeRegistry:
    def __init__(self, path=None):
        self.path = path or os.path.join(tempfile.gettempdir(),
                                         "osprey_fake_registry.json")

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as fh:
                return json.load(fh)
        except Exception:
            return {}

    def _save(self, data):
        with open(self.path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    def read(self, app_id):
        return self._load().get(app_id)

    def write(self, app_id, location, version, uninstall=""):
        data = self._load()
        data[app_id] = {"location": location, "version": version,
                        "uninstall": uninstall}
        self._save(data)

    def remove(self, app_id):
        data = self._load()
        data.pop(app_id, None)
        self._save(data)


def default_backend():
    fake = os.environ.get("OSPREY_FAKE_REGISTRY")
    if sys.platform == "win32" and not fake:
        return WindowsRegistry()
    return FakeRegistry(fake)

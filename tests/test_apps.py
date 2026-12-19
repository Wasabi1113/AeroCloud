"""The library logic with a fake GitHub, fake installs and a fake registry."""
import hashlib
import io
import json
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from osprey_launcher import apps, registry, updater  # noqa: E402

FAILS = []
DATA = b"installer" * 3000
GUID = "{55265971-8A89-4A37-868A-A0B4F9B8255B}"


def check(name, cond):
    print(("  ok   " if cond else "  FAIL ") + name)
    if not cond:
        FAILS.append(name)


class Resp(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def rel(tag="v1.2.0", repo="Wasabi1113/PoseAssistant", **kw):
    asset = {"name": "Pose-Assistant-Setup.exe", "state": "uploaded",
             "size": len(DATA), "browser_download_url":
             "https://github.com/%s/releases/download/%s/Pose-Assistant-Setup.exe" % (repo, tag)}
    asset.update(kw)
    return {"tag_name": tag, "assets": [asset]}


def wait(m):
    for _ in range(200):
        if not m.busy():
            break
        time.sleep(0.02)


def main():
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    bundled = json.load(open(os.path.join(root, "catalog.json")))

    # catalog rules
    good = apps.clean_catalog(bundled)
    check("bundled catalog is all valid", len(good) == len(bundled["apps"]) == 3)
    bad = dict(bundled["apps"][0], repo="evil/Thing")
    check("foreign owner refused", not apps.valid_entry(bad))
    check("bad id refused", not apps.valid_entry(dict(bundled["apps"][0], id="A B")))
    check("exe path escape refused", not apps.valid_entry(
        dict(bundled["apps"][0], run={"exe": "..\\evil.exe", "args": []})))
    check("absolute exe refused", not apps.valid_entry(
        dict(bundled["apps"][0], run={"exe": "C:\\evil.exe", "args": []})))

    tmp = tempfile.mkdtemp()
    cache = os.path.join(tmp, "cache.json")
    got = apps.load_catalog(os.path.join(root, "catalog.json"), cache,
                            fetch=lambda u: {"apps": [bundled["apps"][1]]})
    check("web catalog wins and is cached", len(got) == 1 and os.path.exists(cache))

    def down(u):
        raise OSError("offline")
    got = apps.load_catalog(os.path.join(root, "catalog.json"), cache, fetch=down)
    check("offline falls back to saved copy", len(got) == 1)
    os.remove(cache)
    got = apps.load_catalog(os.path.join(root, "catalog.json"), cache, fetch=down)
    check("then to the bundled copy", len(got) == 3)

    # install, update, remove, launch
    reg = registry.FakeRegistry(os.path.join(tmp, "reg.json"))
    started = []
    ran = []

    def run(path, args):
        ran.append((os.path.basename(path), list(args)))
        if "unins" in os.path.basename(path):
            reg.remove(GUID)
        else:
            loc = os.path.join(tmp, "AeroApp")
            os.makedirs(os.path.join(loc, "python"), exist_ok=True)
            open(os.path.join(loc, "python", "pythonw.exe"), "w").close()
            ver = os.path.basename(path).split("-")[1]
            open(os.path.join(tmp, "unins000.exe"), "w").close()
            reg.write(GUID, loc, ver, '"%s"' % os.path.join(tmp, "unins000.exe"))
        return 0

    state = {"release": rel(asset_digest=None)}
    state["release"]["assets"][0]["digest"] = "sha256:" + hashlib.sha256(DATA).hexdigest()
    m = apps.Manager(good, reg, os.path.join(tmp, "dl"), lambda: os.path.join(tmp, "ws"),
                     fetch=lambda u: state["release"], opener=lambda u: Resp(DATA),
                     run=run, start=lambda exe, args, cwd, env: started.append((exe, args, env)))
    m.refresh()
    s = {a["id"]: a for a in m.state()}
    check("shows newest and not installed", s["pose_assistant"]["latest"] == "1.2.0" and not s["pose_assistant"]["installed"])
    check("soon apps cannot be installed", m.request("install", "wing_designer") is False)
    check("unknown app refused", m.request("install", "nope") is False)

    check("install starts", m.request("install", "pose_assistant"))
    check("a second request while busy is refused", m.request("install", "pose_assistant") is False)
    wait(m)
    s = m.state()[0]
    check("installed after install", s["installed"] and s["installed_version"] == "1.2.0" and not s["update"])
    check("installer ran quietly and without launching",
          ran and "/VERYSILENT" in ran[0][1] and "/NOLAUNCH=1" in ran[0][1])
    check("installer file cleaned up", not [f for f in os.listdir(os.path.join(tmp, "dl")) if f.endswith(".exe")])

    check("launch passes the workspace", m.launch("pose_assistant") == "" and
          started and started[0][2]["OSPREY_WORKSPACE"] == os.path.join(tmp, "ws"))

    state["release"] = rel("v1.3.0")
    state["release"]["assets"][0]["digest"] = "sha256:" + hashlib.sha256(DATA).hexdigest()
    m.refresh()
    s = m.state()[0]
    check("update noticed", s["update"] and s["latest"] == "1.3.0")
    check("install_all updates it", m.install_all() == 1)
    wait(m)
    check("install_all with nothing to do", m.install_all() == 0)

    check("remove runs the uninstaller", m.request("remove", "pose_assistant"))
    wait(m)
    check("removed", not m.state()[0]["installed"] and "unins000.exe" in ran[-1][0])
    check("launch refused when not installed", m.launch("pose_assistant") != "")

    # a leftover record whose files are gone: shown as damaged, repairable and removable
    m.registry.write(GUID, os.path.join(tmp, "Gone"), "1.0.0", os.path.join(tmp, "Gone", "unins000.exe"))
    s = m.state()[0]
    check("missing files are noticed", s["installed"] and s["damaged"])
    check("launch explains the missing files", "missing" in m.launch("pose_assistant"))
    check("repair installs again", m.request("install", "pose_assistant"))
    wait(m)
    s = m.state()[0]
    check("repaired", s["installed"] and not s["damaged"])
    m.registry.write(GUID, os.path.join(tmp, "Gone"), "1.0.0", os.path.join(tmp, "Gone", "unins000.exe"))
    m.remove_wait = 0.2
    check("removing a stale record works", m.request("remove", "pose_assistant"))
    wait(m)
    check("stale record cleared", not m.state()[0]["installed"] and m.task("pose_assistant")["state"] == "idle")

    # failures
    state["release"] = rel("v1.3.0")
    state["release"]["assets"][0]["digest"] = "sha256:" + "0" * 64
    m.refresh()
    m.request("install", "pose_assistant")
    wait(m)
    t = m.task("pose_assistant")
    check("bad checksum refused", t["state"] == "error" and not m.state()[0]["installed"])

    state["release"] = rel("v1.3.0")
    state["release"]["assets"][0]["size"] = len(DATA) + 5
    m.refresh()
    m.request("install", "pose_assistant")
    wait(m)
    check("short download refused", m.task("pose_assistant")["state"] == "error")

    state["release"] = rel("v1.3.0", repo="someone/else")
    m.refresh()
    check("installer link from another repo refused",
          m.newest(m.entry("pose_assistant"), force=True)["ok"] is False)

    if FAILS:
        print("FAILED:", FAILS)
        return 1
    print("apps ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

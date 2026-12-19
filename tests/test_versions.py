"""Picking an older release of a program."""
import hashlib, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from osprey_launcher import apps, registry, updater

GUID = "{55265971-8A89-4A37-868A-A0B4F9B8255B}"
REPO = "Wasabi1113/PoseAssistant"
DATA = b"installer bytes"

def rel(tag, name="Pose-Assistant-Setup.exe", assets=True, **kw):
    r = {"tag_name": tag, "published_at": "2026-12-01T00:00:00Z", "body": "notes",
         "assets": [{"name": name, "state": "uploaded", "size": len(DATA),
                     "browser_download_url": "https://github.com/%s/releases/download/%s/%s" % (REPO, tag, name),
                     "digest": "sha256:" + hashlib.sha256(DATA).hexdigest()}] if assets else []}
    r.update(kw)
    return r

LIST = [rel("v1.0.0", "Osprey-Pose-Assistant-Setup.exe"), rel("v1.0.2"), rel("v1.0.1", assets=False),
        rel("v1.1.0", draft=True),
        {"tag_name": "v0.9.0", "assets": [{"name": "x-Setup.exe", "browser_download_url": "https://evil.example/x-Setup.exe"}]}]

got = updater.releases(REPO, lambda u: LIST)
assert [r["version"] for r in got] == ["1.0.2", "1.0.0"], got       # newest first, no empty, draft or foreign ones

class Resp:
    def __init__(self, d): self.d = d
    def read(self, n=-1): d, self.d = self.d, b""; return d
    def __enter__(self): return self
    def __exit__(self, *a): pass

tmp = tempfile.mkdtemp()
reg = registry.FakeRegistry(os.path.join(tmp, "reg.json"))
ran = []
def run(path, args):
    ran.append(os.path.basename(path))
    loc = os.path.join(tmp, "app"); os.makedirs(os.path.join(loc, "python"), exist_ok=True)
    open(os.path.join(loc, "python", "pythonw.exe"), "w").close()
    reg.write(GUID, loc, os.path.basename(path).split("-")[1], "")
    return 0

entry = {"id": "pose_assistant", "name": "Pose Assistant", "status": "available", "repo": REPO,
         "app_id": GUID, "run": {"exe": "python\\pythonw.exe", "args": []}}
fetch = lambda u: LIST if "per_page" in u else LIST[1]
m = apps.Manager([entry], reg, os.path.join(tmp, "dl"), lambda: tmp, fetch=fetch,
                 opener=lambda u: Resp(DATA), run=run, start=lambda *a: None)
v = m.versions("pose_assistant")
assert v["ok"] and [r["version"] for r in v["versions"]] == ["1.0.2", "1.0.0"] and v["installed"] == ""

assert m.request("install", "pose_assistant", "1.0.0")
m.worker.join(10)
assert reg.read(GUID)["version"] == "1.0.0", (reg.read(GUID), m.task("pose_assistant"))
assert m.versions("pose_assistant")["installed"] == "1.0.0"
m.refresh()
st = m.state()[0]
assert st["update"] and st["latest"] == "1.0.2"                       # the newest is still offered

assert m.request("install", "pose_assistant", "9.9.9")
m.worker.join(10)
assert m.task("pose_assistant")["state"] == "error" and "9.9.9" in m.task("pose_assistant")["error"]
assert reg.read(GUID)["version"] == "1.0.0"
assert m.versions("nope")["ok"] is False
print("versions ok")

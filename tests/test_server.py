"""The launcher's local web server: security checks and the main calls."""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from osprey_launcher import demo, server  # noqa: E402

FAILS = []


def check(name, cond):
    print(("  ok   " if cond else "  FAIL ") + name)
    if not cond:
        FAILS.append(name)


def call(port, path, token, body=None, host=None, origin=None):
    headers = {"X-Token": token} if token is not None else {}
    data = None
    if body is not None:
        data = json.dumps(body).encode()
        headers["Content-Type"] = "application/json"
    if host:
        headers["Host"] = host
    if origin:
        headers["Origin"] = origin
    req = urllib.request.Request("http://127.0.0.1:%d%s" % (port, path), data=data, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, {}


def main():
    ws = tempfile.mkdtemp()
    store = server.Store(**demo.setup())
    store.set_workspace(os.path.join(ws, "space"))
    srv = server.make_server(store)
    port, tok = srv.server_address[1], srv.token
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    check("state needs the token", call(port, "/api/state", None)[0] == 403)
    check("wrong token refused", call(port, "/api/state", "nope")[0] == 403)
    check("odd host refused", call(port, "/api/state", tok, host="evil.com")[0] == 403)
    check("foreign origin refused", call(port, "/api/app/install", tok, {"id": "pose_assistant"}, origin="http://evil.com")[0] == 403)

    code, st = call(port, "/api/state", tok)
    ids = [a["id"] for a in st["apps"]]
    check("state lists the apps", code == 200 and ids[0] == "pose_assistant" and len(ids) == 5)
    check("workspace was created", os.path.isdir(os.path.join(ws, "space", "shared")))
    check("page is served", urllib.request.urlopen("http://127.0.0.1:%d/" % port).read().find(tok.encode()) > 0)
    check("path escape refused", call(port, "/..%2f..%2fetc/passwd", tok)[0] in (403, 404))

    check("coming soon cannot install", call(port, "/api/app/install", tok, {"id": "wing_designer"})[0] == 409)
    srv.manager = store.manager
    code, r = call(port, "/api/app/install", tok, {"id": "pose_assistant"})
    check("install accepted", code == 200 and r["started"])
    for _ in range(300):
        if not store.manager.busy():
            break
        time.sleep(0.05)
    a = call(port, "/api/state", tok)[1]["apps"][0]
    check("installed through the server", a["installed"])
    code, r = call(port, "/api/workspace", tok, {"path": ""})
    check("empty workspace refused", r["ok"] is False)
    code, r = call(port, "/api/app/uninstall", tok, {"id": "pose_assistant"})
    for _ in range(300):
        if not store.manager.busy():
            break
        time.sleep(0.05)
    check("removed through the server", not call(port, "/api/state", tok)[1]["apps"][0]["installed"])
    check("update status answers", call(port, "/api/update/status", tok)[0] == 200)
    code, r = call(port, "/api/uninstall", tok, {})
    check("uninstall refused when not an installed copy", code == 200 and r["ok"] is False)
    check("uninstall needs the token", call(port, "/api/uninstall", None, {})[0] == 403)
    check("still running after the refusal", call(port, "/api/state", tok)[0] == 200)
    srv.shutdown()

    if FAILS:
        print("FAILED:", FAILS)
        return 1
    print("server ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

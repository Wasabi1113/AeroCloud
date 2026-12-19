"""Fake GitHub and fake installs, so the window can be tried without either."""

import io
import os
import tempfile
import time

from . import registry

SIZE = 3_000_000


def release(repo, tag):
    return {"tag_name": tag, "body": "Demo release notes.", "assets": [{
        "name": "Setup.exe", "state": "uploaded", "size": SIZE,
        "browser_download_url": "https://github.com/%s/releases/download/%s/Setup.exe" % (repo, tag)}]}


class Slow(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()

    def read(self, n=-1):
        time.sleep(0.05)
        return super().read(min(n, 120_000) if n and n > 0 else n)


def setup():
    tmp = tempfile.mkdtemp(prefix="osprey_demo_")
    reg = registry.FakeRegistry(os.path.join(tmp, "reg.json"))

    def fetch(url):
        if "raw.githubusercontent" in url:
            raise OSError("demo")
        repo = url.split("/repos/")[1].split("/releases")[0]
        if "per_page" in url:
            return [release(repo, "v1.0.1"), release(repo, "v1.0.0")]
        return release(repo, "v1.0.1")

    def run(path, args):
        time.sleep(1.2)
        if "unins" in os.path.basename(path).lower():
            reg.remove("{55265971-8A89-4A37-868A-A0B4F9B8255B}")
        else:
            loc = os.path.join(tmp, "Pose Assistant")
            os.makedirs(os.path.join(loc, "python"), exist_ok=True)
            open(os.path.join(loc, "python", "pythonw.exe"), "w").close()
            unins = os.path.join(tmp, "unins000.exe")
            open(unins, "w").close()
            ver = os.path.basename(path).split("-")[1]
            reg.write("{55265971-8A89-4A37-868A-A0B4F9B8255B}", loc, ver, unins)
        return 0

    return {"folder": os.path.join(tmp, "data"), "backend": reg, "fetch": fetch,
            "online": False, "opener": lambda url: Slow(b"x" * SIZE), "run": run}

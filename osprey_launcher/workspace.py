"""The shared workspace folder.

Every program in the launcher is started with the environment variable
OSPREY_WORKSPACE pointing at this folder. Inside it, "shared" holds small
JSON files the programs hand to each other. CONTRACT.md describes them.
"""

import os
import time

README = """Osprey Racing workspace

The programs started from Aero Cloud read and write files here so
they can work together. You can open the files in any text editor.

  shared\\pose.json     the last pose Pose Assistant applied to the car
  shared\\car_mesh.bin  the car Pose Assistant sent to Driver View

Do not rename the shared folder. It is safe to delete a file. The program that
wrote it will make it again.
"""


def default_path():
    return os.path.join(os.path.expanduser("~"), "Documents",
                        "Osprey Aero Workspace")


def ensure(path):
    """Make the folder and its shared subfolder. Returns an error text or ''."""
    try:
        os.makedirs(os.path.join(path, "shared"), exist_ok=True)
        readme = os.path.join(path, "README.txt")
        if not os.path.exists(readme):
            with open(readme, "w", encoding="utf-8") as fh:
                fh.write(README)
        return ""
    except OSError as exc:
        return "Could not use that folder: %s" % exc.strerror


def describe(path):
    shared = os.path.join(path, "shared")
    files = []
    try:
        for name in sorted(os.listdir(shared)):
            full = os.path.join(shared, name)
            if os.path.isfile(full):
                files.append({"name": name, "bytes": os.path.getsize(full),
                              "age": max(0, int(time.time() - os.path.getmtime(full)))})
    except OSError:
        pass
    return {"path": path, "exists": os.path.isdir(path), "files": files}

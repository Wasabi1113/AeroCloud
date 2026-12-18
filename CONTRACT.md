# How a program plugs into the launcher

## Installing
- Per user Inno Setup installer, `PrivilegesRequired=lowest`, with a fixed `AppId` GUID. The launcher finds the install through the Inno uninstall registry key for that GUID.
- Release asset name ends in `Setup.exe`. The launcher checks the download comes from the same repo and checks the size and sha256 that GitHub reports.
- It must install quietly with `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CLOSEAPPLICATIONS`.
- When the installer gets `/NOLAUNCH=1` it must not start the program afterwards (see `ShouldRelaunch` in the Pose Assistant `.iss`).

## Catalog entry
```
{"id": "pose_assistant", "name": "...", "tagline": "...", "description": "...",
 "repo": "Wasabi1113/PoseAssistant", "app_id": "{GUID}",
 "run": {"exe": "python\\pythonw.exe", "args": ["run_osprey_aero.py"]},
 "accent": "#0096ff", "icon": "aero", "status": "available"}
```
`status: "soon"` shows a Coming soon card. `run.exe` is relative to the install folder and may not contain `..`. Only repos owned by an account in `ALLOWED_OWNERS` (`osprey_launcher/version.py`) are accepted.

## Running
The launcher starts the program with two environment variables:
- `OSPREY_WORKSPACE` the shared workspace folder
- `OSPREY_LAUNCHER` the launcher's version

## Sharing data
Programs talk by leaving files in `<workspace>/shared/`. Rules:
- JSON, with `schema`, `app`, `version` and `time` fields.
- Write to a `.tmp` name, then rename, so a reader never sees half a file.
- Never delete another program's file.

Files so far:
- `pose.json` written by Pose Assistant after Apply pose: `{"schema":1,"app":"pose-assistant","pose":{"<variable>": number}}`

## Car data stays private
- Never put geometry, CAD or simulation files in a program's repo, in a release, or in `<workspace>/shared/`. Shared files hold small numbers and settings only.
- Geometry is read from the team Google Drive folder on the person's own PC, or from a local cache under `%LOCALAPPDATA%`.
- Every repo copies `tools/check_no_cad.py` and runs it in its tests.

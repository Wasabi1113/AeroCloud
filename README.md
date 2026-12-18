# Aero Cloud

Aero Cloud is one window for the Osprey Racing aero tools. Install the ones you want, update them, start them, and let them share a workspace folder.

Windows only, because SOLIDWORKS is. No command window ever appears.

## For users

Download `Aero-Cloud-Setup.exe` from the Releases page, run it, and open the launcher. Press Install on a program, or Install all. Windows may show a SmartScreen warning because the installer is not signed. Choose More info, then Run anyway.

## For the team: adding a program

1. The program lives in its own public repo under Wasabi1113 and publishes an Inno Setup installer named `...Setup.exe` in its Releases.
2. Add an entry to `catalog.json` in this repo and push to `main`. Launchers pick it up the next time they open, with no new launcher release needed.
3. See `CONTRACT.md` for what a program has to do.

## Layout

- `osprey_launcher/` the program (local web server plus the window)
- `python/` embedded Python, so nothing has to be installed
- `catalog.json` the list of programs
- `installer/launcher.iss` builds the installer
- `tests/` run with `python run_tests.py`
- Try the window without GitHub or Windows: `python run_launcher.py --demo`

## Keeping the car private

The program code is public. The car is not. CAD, meshes and simulation files stay on the team Google Drive and in each person's own local cache, never in this repo.

- `.gitignore` blocks all common CAD and model file types.
- `python run_tests.py` runs `tools/check_no_cad.py`, so the GitHub build stops before publishing if a model file got in.
- The installer leaves those file types out of what it packs.
- Never paste a Drive link or folder id into the code. Each person points the program at their own synced Drive folder in the app.

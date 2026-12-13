**English** · [Русский](README.ru.md) · [Español](README.es.md) · [Português](README.pt.md) · [Français](README.fr.md) · [Deutsch](README.de.md) · [Türkçe](README.tr.md) · [Українська](README.uk.md) · [O‘zbekcha](README.uz.md) · [简体中文](README.zh.md) · [日本語](README.ja.md)

# DiskLens

Shows what fills up your drive, explains in plain words what it is, and helps you free up space. For Windows 10/11 (x64), in 11 languages.

![DiskLens](docs/screenshot.en.png)

## Installing

1. Download `DiskLens-Setup-<version>.exe` from the [Releases](https://github.com/Fazilbek-dev/DiskLens/releases/latest) page and run it.
2. If Windows says “Windows protected your PC”, click “More info”, then “Run anyway”. This happens because the installer has no digital signature.

Administrator rights aren't needed. To remove the app: Windows Settings → “Apps” → “DiskLens”.

## What it can do

- **What takes up space** — a clear list instead of a maze of folders: what each item is and whether it can be deleted.
- **Free up space** — a plan that counts how much space you'll get back. Safe caches can be cleaned in one go.
- **Move** — moves a folder to another drive and leaves a link in its place, so programs keep working. One button moves it back.
- **What's new** and **History** — new files in the last 7 and 30 days, and what has grown between scans.
- **Folders**, **Large files** and **Memory (RAM)**.
- **Icon next to the clock** — the close button hides the window there, and the app keeps running: hover over the icon to see free space, click it to open the window. To quit, right-click the icon and choose “Exit”. If you'd rather have the close button quit the app, clear “Close button minimizes to the tray”.

You can scan a whole drive or a single folder.

## Safety

- Nothing is deleted without your confirmation, and you always see the full list first.
- The app refuses to delete or move Windows files, installed programs, your whole user folder and sign-in keys.
- If the Recycle Bin is turned off for a drive, the app says so instead of promising that files can be restored.
- For caches, only the contents are deleted. Files in use and temporary files less than a day old are kept.
- When moving, the original is deleted only after every file has been copied and compared byte by byte. If anything goes wrong, everything goes back to where it was.
- The app connects to the internet only when you press “Check for updates”, or once a day if you turn on automatic checks (off by default), and only to GitHub. Every update is verified with a digital signature before it is installed. Settings, scan history and the move log are stored in `%USERPROFILE%\.disklens`.

The hints come from a built-in list of well-known folders. Read the explanation before deleting anything: you decide.

## Running from source

You need Python 3.12 or newer, no other libraries. Run `app.pyw`.

- Tests: `python -m unittest`
- App and installer: `powershell -File build.ps1` (needs PyInstaller and Inno Setup 6)
- New release: raise `version.py`, describe it in `docs/notes/<version>.json`, commit and push, then `powershell -File build.ps1 -Release`. It needs the signing key, created once with `python tools/release.py keygen`

| File | What's inside |
|---|---|
| `app.pyw` | the window |
| `core.py` | scanning, plan, history, memory |
| `rules.py` | the list of known folders: what they are and what to do with them |
| `remove.py` | deleting, with protection against mistakes |
| `relocate.py` | moving folders to another drive |
| `tray.py` | the icon next to the clock, one running copy |
| `update.py`, `ed25519.py` | updates and signature checks |
| `i18n.py`, `lang/` | languages |

Author: Fazilbek (Fazilbek-dev).

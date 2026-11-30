# CordSwitch

A compact Windows desktop utility for managing isolated Discord browser sessions, encrypted local account storage, and quick profile updates via Chrome DevTools Protocol (CDP) and the Discord API.

Built with **PySide6 (Qt 6)**, **Windows DPAPI**, and a native `.NET` silent launcher.

## Features

- **Isolated Browser Sessions:** Launches Chrome, Edge, Brave, Opera GX, Opera, Vivaldi, Thorium, or Chromium with an isolated `--user-data-dir` and injects the session token directly over the Chrome DevTools Protocol WebSocket before navigating to Discord.
- **Multi-Session and Persistent Profiles:** Choose between temporary per-launch directories (run multiple accounts side by side) or persistent per-account profile directories.
- **DPAPI Account Vault:** Encrypts stored tokens locally with Windows `CryptProtectData` (`CurrentUser` scope) in `%LOCALAPPDATA%\CordSwitch\accounts.json`.
- **Profile & Presence Controls:** Update Display Name (`global_name`), `@username` (with account password), Bio and Pronouns, Online Status (`online`, `idle`, `dnd`, `invisible`), Custom Status text, and Avatar directly from the Profile tab.
- **Session Lifecycle Manager:** View active browser PIDs, terminate individual or all launched sessions, and clean unused temporary session directories.
- **Native Dark Interface:** Compact PySide6 UI with Windows 11 DWM dark titlebar integration, sliding merged tab bar, and background worker threads so network or browser calls never block the interface.

## Project Structure

```text
CordSwitch/
├── main.py                  Application entry point
├── build.ps1                Generates icons and compiles CordSwitch.exe
├── requirements.txt         Python dependencies
├── assets/
│   ├── app.ico              Multi-resolution Windows application icon
│   └── logo.png             In-app header emblem
├── cordswitch/
│   ├── __init__.py
│   ├── api.py               Discord API v9 verification and profile updates
│   ├── browser.py           Chromium discovery, CDP injection, process control
│   ├── vault.py             Win32 DPAPI encryption, settings, and logging
│   ├── widgets.py           MergedSlidingTabBar, avatar painter, async worker
│   └── window.py            Main Qt6 window and views
└── launcher/
    └── Launcher.cs          Native silent WinExe launcher
```

## Requirements

- Windows 10 or Windows 11
- Python 3.11+
- Chromium-based browser (Chrome, Edge, Brave, Opera GX, Opera, Vivaldi, Thorium, or Chromium)

Install Python dependencies:

```powershell
pip install -r requirements.txt
```

## Usage

Run directly with Python:

```powershell
python main.py
```

Or compile the native Windows launcher (`CordSwitch.exe`):

```powershell
powershell -ExecutionPolicy Bypass -File .\build.ps1
```

Then double-click `CordSwitch.exe`.

## Notes on Discord Profile Changes

- **Display Name, Bio, Pronouns, Custom Status, Online Presence, and Avatar** can be updated directly with a valid session token.
- **Username (`@username`)** changes require your account password as enforced by Discord's `PATCH /users/@me` endpoint.

## Disclaimer

This tool is intended strictly for managing your own accounts and local browser profiles. Keep your tokens private and never share your `accounts.json` file.

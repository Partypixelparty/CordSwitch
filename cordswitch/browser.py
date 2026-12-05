import base64
import ctypes
import ctypes.wintypes
import json
import os
import shutil
import socket
import subprocess
import threading
import time
import uuid
import winreg
from datetime import datetime

import requests
import websocket

from cordswitch.api import TOKEN_SEARCH_RE, decode_user_id
from cordswitch.vault import PROFILES_DIR, SESSIONS_DIR, _kernel32, log


def _reg_app_path(exe_name: str) -> str:
    sub = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{exe_name}"
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, sub) as k:
                val, _ = winreg.QueryValueEx(k, None)
                p = str(val).strip('"')
                if os.path.isfile(p):
                    return p
        except Exception:
            pass
    return ""


def find_browsers() -> list:
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    pf86 = os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")
    local = os.environ.get("LOCALAPPDATA", "")
    appdata = os.environ.get("APPDATA", "")

    specs = [
        ("Chrome", "chrome", "chrome.exe", [
            rf"{pf}\Google\Chrome\Application\chrome.exe",
            rf"{pf86}\Google\Chrome\Application\chrome.exe",
            rf"{local}\Google\Chrome\Application\chrome.exe",
        ]),
        ("Edge", "edge", "msedge.exe", [
            rf"{pf}\Microsoft\Edge\Application\msedge.exe",
            rf"{pf86}\Microsoft\Edge\Application\msedge.exe",
        ]),
        ("Brave", "brave", "brave.exe", [
            rf"{pf}\BraveSoftware\Brave-Browser\Application\brave.exe",
            rf"{pf86}\BraveSoftware\Brave-Browser\Application\brave.exe",
            rf"{local}\BraveSoftware\Brave-Browser\Application\brave.exe",
        ]),
        ("Opera GX", "operagx", "", [
            rf"{local}\Programs\Opera GX\opera.exe",
        ]),
        ("Opera", "opera", "", [
            rf"{local}\Programs\Opera\opera.exe",
            rf"{appdata}\Opera Software\Opera Stable\opera.exe",
        ]),
        ("Vivaldi", "vivaldi", "", [
            rf"{local}\Vivaldi\Application\vivaldi.exe",
            rf"{pf}\Vivaldi\Application\vivaldi.exe",
        ]),
        ("Thorium", "thorium", "", [
            rf"{local}\Thorium\Application\thorium.exe",
            rf"{pf}\Thorium\Application\thorium.exe",
        ]),
        ("Chromium", "chromium", "", [
            rf"{local}\Chromium\Application\chrome.exe",
            rf"{pf}\Chromium\Application\chrome.exe",
        ]),
    ]

    found = []
    for name, key, reg_exe, paths in specs:
        exe = next((p for p in paths if p and os.path.isfile(p)), "")
        if not exe and reg_exe:
            exe = _reg_app_path(reg_exe)
        if exe:
            found.append({"name": name, "id": key, "exe": exe})
    return found


def get_free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def cdp_call(ws, call_id: int, method: str, params: dict) -> dict:
    ws.send(json.dumps({"id": call_id, "method": method, "params": params}))
    for _ in range(30):
        raw = ws.recv()
        try:
            msg = json.loads(raw)
            if msg.get("id") == call_id:
                return msg
        except Exception:
            pass
    return {}


def normalize_discord_start_url(start_url: str) -> str:
    raw = (start_url or "").strip()
    if not raw:
        return "https://discord.com/channels/@me"
    if raw.startswith(("https://discord.com/", "https://ptb.discord.com/", "https://canary.discord.com/")):
        return raw
    if raw.startswith("discord.com/"):
        return "https://" + raw
    if raw.startswith("/"):
        return "https://discord.com" + raw
    if raw.startswith("channels/") or raw.isdigit():
        return f"https://discord.com/channels/{raw}" if raw.isdigit() else f"https://discord.com/{raw}"
    return "https://discord.com/channels/@me"


def launch_browser_with_token(
    browser: dict,
    token: str,
    persistent: bool,
    uid: str = "",
    label: str = "",
    proxy: str = "",
    start_url: str = "",
    incognito: bool = False,
) -> dict:
    port = get_free_port()
    eff_uid = uid or decode_user_id(token)
    is_temp = (not persistent) or (not eff_uid)
    profile_dir = (SESSIONS_DIR / uuid.uuid4().hex[:10]) if is_temp else (PROFILES_DIR / f"acc_{eff_uid}")
    profile_dir.mkdir(parents=True, exist_ok=True)
    dest_url = normalize_discord_start_url(start_url)

    cmd = [
        browser["exe"],
        f"--remote-debugging-port={port}",
        "--remote-allow-origins=*",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    if incognito:
        cmd.append("--incognito")
    if proxy and proxy.strip():
        cmd.append(f"--proxy-server={proxy.strip()}")
    cmd.append("https://discord.com/login")

    proc = subprocess.Popen(cmd)
    log("INFO", f"Browser launched: {browser['name']} PID={proc.pid} Port={port} Dir={profile_dir}")

    ws_url = ""
    for _ in range(45):
        time.sleep(0.32)
        try:
            r = requests.get(f"http://127.0.0.1:{port}/json", timeout=1.5)
            if r.status_code == 200:
                for t in r.json():
                    if t.get("type") == "page" and "discord.com" in (t.get("url") or ""):
                        ws_url = t.get("webSocketDebuggerUrl") or ""
                        if ws_url:
                            break
            if ws_url:
                break
        except Exception:
            pass

    if not ws_url:
        raise RuntimeError("No DevTools target reachable (if this profile is already open, use Multi-Session).")

    ws = websocket.create_connection(ws_url, timeout=12)
    try:
        cdp_call(ws, 1, "Runtime.enable", {})
        for i in range(18):
            rs = cdp_call(ws, 10 + i, "Runtime.evaluate", {"expression": "document.readyState", "returnByValue": True})
            val = (((rs.get("result") or {}).get("result") or {}).get("value"))
            if val in ("interactive", "complete"):
                break
            time.sleep(0.2)

        b64_tok = base64.b64encode(token.encode("utf-8")).decode("ascii")
        dest_js = json.dumps(dest_url)
        js = (
            "(function(){"
            "try{window.localStorage.clear();}catch(e){}"
            f"var t=atob('{b64_tok}');"
            "var ok=false;"
            "try{window.localStorage.setItem('token',JSON.stringify(t));ok=true;}catch(e){}"
            "try{if(!ok&&document.body){var f=document.createElement('iframe');f.style.display='none';document.body.appendChild(f);f.contentWindow.localStorage.setItem('token',JSON.stringify(t));f.remove();ok=true;}}catch(e){}"
            "if(!ok)return 'ERR:storage';"
            f"setTimeout(function(){{window.location.replace({dest_js});}},140);"
            "return 'OK';"
            "})();"
        )
        ev = cdp_call(ws, 100, "Runtime.evaluate", {"expression": js, "returnByValue": True})
        ev_val = (((ev.get("result") or {}).get("result") or {}).get("value")) or ""
        log("INFO", f"CDP eval: {ev_val}")
        if str(ev_val).startswith("ERR:"):
            raise RuntimeError(f"Token injection error: {ev_val}")
    finally:
        try:
            ws.close()
        except Exception:
            pass

    return {
        "id": uuid.uuid4().hex[:8],
        "label": label or (f"ID {eff_uid}" if eff_uid else "Discord Session"),
        "browser": browser["name"],
        "pid": proc.pid,
        "profile_dir": str(profile_dir),
        "started_at": datetime.now().strftime("%H:%M:%S"),
        "is_temp": is_temp,
        "proxy": (proxy or "").strip(),
    }


def capture_token_interactive(
    browser: dict,
    stop_event: threading.Event | None = None,
    proxy: str = "",
    timeout_sec: int = 300,
) -> str:
    port = get_free_port()
    profile_dir = SESSIONS_DIR / f"auth_{uuid.uuid4().hex[:8]}"
    profile_dir.mkdir(parents=True, exist_ok=True)

    cmd = [
        browser["exe"],
        f"--remote-debugging-port={port}",
        "--remote-allow-origins=*",
        f"--user-data-dir={profile_dir}",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    if proxy and proxy.strip():
        cmd.append(f"--proxy-server={proxy.strip()}")
    cmd.append("https://discord.com/login")

    proc = subprocess.Popen(cmd)
    extract_js = (
        "(function(){"
        "try{var d=window.localStorage&&window.localStorage.getItem('token');if(d&&d!=='null')return d;}catch(e){}"
        "try{if(document.body){var f=document.createElement('iframe');f.style.display='none';document.body.appendChild(f);var v=f.contentWindow.localStorage.getItem('token');f.remove();return v||'';}}catch(e){}"
        "return '';"
        "})();"
    )

    deadline = time.time() + timeout_sec
    try:
        while time.time() < deadline:
            if stop_event and stop_event.is_set():
                raise RuntimeError("Browser login cancelled.")
            if proc.poll() is not None:
                raise RuntimeError("Browser window was closed before login finished.")

            try:
                r = requests.get(f"http://127.0.0.1:{port}/json", timeout=1.5)
                if r.status_code == 200:
                    for t in r.json():
                        if t.get("type") == "page" and "discord.com" in (t.get("url") or ""):
                            ws_url = t.get("webSocketDebuggerUrl") or ""
                            if not ws_url:
                                continue
                            ws = websocket.create_connection(ws_url, timeout=3)
                            try:
                                ev = cdp_call(ws, 1, "Runtime.evaluate", {"expression": extract_js, "returnByValue": True})
                            finally:
                                ws.close()
                            val = str((((ev.get("result") or {}).get("result") or {}).get("value")) or "").strip().strip("\"'")
                            m = TOKEN_SEARCH_RE.search(val)
                            if m:
                                time.sleep(0.4)
                                return m.group(0)
            except Exception:
                pass
            time.sleep(0.75)

        raise RuntimeError("Timed out waiting for Discord login.")
    finally:
        kill_pid(proc.pid)
        for _ in range(5):
            try:
                if profile_dir.exists():
                    shutil.rmtree(profile_dir)
                break
            except Exception:
                time.sleep(0.25)


def is_pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    h = _kernel32.OpenProcess(0x1000, False, pid)
    if not h:
        return False
    try:
        code = ctypes.wintypes.DWORD()
        if _kernel32.GetExitCodeProcess(h, ctypes.byref(code)):
            return code.value == 259
        return False
    finally:
        _kernel32.CloseHandle(h)


def kill_pid(pid: int) -> None:
    try:
        subprocess.run(
            ["taskkill", "/PID", str(pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=0x08000000,
        )
    except Exception:
        pass


def clean_temp_sessions(sessions: list) -> int:
    active_dirs = {
        os.path.normcase(s["profile_dir"])
        for s in sessions
        if is_pid_alive(s["pid"])
    }
    removed = 0
    for p in list(SESSIONS_DIR.iterdir()):
        if p.is_dir() and os.path.normcase(str(p)) not in active_dirs:
            try:
                shutil.rmtree(p)
                removed += 1
            except Exception:
                pass
    return removed

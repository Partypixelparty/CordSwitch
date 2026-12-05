import base64
import ctypes
import ctypes.wintypes
import json
import os
import secrets
import threading
from datetime import datetime
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC

APP_DIR = Path(os.environ.get("LOCALAPPDATA", ".")) / "CordSwitch"
SESSIONS_DIR = APP_DIR / "sessions"
PROFILES_DIR = APP_DIR / "profiles"
AVATARS_DIR = APP_DIR / "avatars"
ACCOUNTS_FILE = APP_DIR / "accounts.json"
SETTINGS_FILE = APP_DIR / "settings.json"
LOG_FILE = APP_DIR / "app.log"

for _d in (APP_DIR, SESSIONS_DIR, PROFILES_DIR, AVATARS_DIR):
    _d.mkdir(parents=True, exist_ok=True)

_log_lock = threading.Lock()


def log(level: str, msg: str) -> None:
    line = f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] [{level}] {msg}\n"
    with _log_lock:
        try:
            with open(LOG_FILE, "a", encoding="utf-8") as f:
                f.write(line)
        except Exception:
            pass


class DATA_BLOB(ctypes.Structure):
    _fields_ = [
        ("cbData", ctypes.wintypes.DWORD),
        ("pbData", ctypes.POINTER(ctypes.c_char)),
    ]


_crypt32 = ctypes.windll.crypt32
_kernel32 = ctypes.windll.kernel32

_kernel32.LocalFree.argtypes = [ctypes.c_void_p]
_kernel32.LocalFree.restype = ctypes.c_void_p
_kernel32.OpenProcess.argtypes = [ctypes.wintypes.DWORD, ctypes.wintypes.BOOL, ctypes.wintypes.DWORD]
_kernel32.OpenProcess.restype = ctypes.c_void_p
_kernel32.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.wintypes.DWORD)]
_kernel32.GetExitCodeProcess.restype = ctypes.wintypes.BOOL
_kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
_kernel32.CloseHandle.restype = ctypes.wintypes.BOOL


def dpapi_protect(plain_text: str) -> str:
    raw = plain_text.encode("utf-8")
    buf = ctypes.create_string_buffer(raw, len(raw))
    blob_in = DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    if not _crypt32.CryptProtectData(
        ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)
    ):
        raise RuntimeError("DPAPI CryptProtectData failed")
    try:
        enc = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        return base64.b64encode(enc).decode("ascii")
    finally:
        _kernel32.LocalFree(blob_out.pbData)


def dpapi_unprotect(b64_cipher: str) -> str:
    raw = base64.b64decode(b64_cipher)
    buf = ctypes.create_string_buffer(raw, len(raw))
    blob_in = DATA_BLOB(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))
    blob_out = DATA_BLOB()
    if not _crypt32.CryptUnprotectData(
        ctypes.byref(blob_in), None, None, None, None, 0x01, ctypes.byref(blob_out)
    ):
        raise RuntimeError("DPAPI CryptUnprotectData failed")
    try:
        dec = ctypes.string_at(blob_out.pbData, blob_out.cbData)
        return dec.decode("utf-8")
    finally:
        _kernel32.LocalFree(blob_out.pbData)


def enable_dark_titlebar(hwnd: int) -> None:
    try:
        dwmapi = ctypes.windll.dwmapi
        dark = ctypes.c_int(1)
        dwmapi.DwmSetWindowAttribute(ctypes.wintypes.HWND(hwnd), 20, ctypes.byref(dark), ctypes.sizeof(dark))
    except Exception:
        pass


def load_settings() -> dict:
    defaults = {
        "default_browser": "",
        "persistent_profile": False,
        "auto_paste": True,
        "incognito": False,
        "auto_clean_temp": True,
        "default_start_url": "",
        "bio_templates": [
            {"name": "Gaming", "bio": "Playing right now", "pronouns": "", "status": "dnd", "custom_status": "In Game"},
            {"name": "Focus", "bio": "Heads down coding", "pronouns": "", "status": "idle", "custom_status": "Busy"},
        ],
    }
    if SETTINGS_FILE.exists():
        try:
            defaults.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
        except Exception:
            pass
    return defaults


def save_settings(cfg: dict) -> None:
    try:
        SETTINGS_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    except Exception as ex:
        log("ERROR", f"save_settings: {ex}")


def load_accounts() -> list:
    if ACCOUNTS_FILE.exists():
        try:
            return json.loads(ACCOUNTS_FILE.read_text(encoding="utf-8"))
        except Exception as ex:
            log("ERROR", f"load_accounts: {ex}")
    return []


def save_accounts(items: list) -> None:
    try:
        tmp = ACCOUNTS_FILE.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, indent=2), encoding="utf-8")
        tmp.replace(ACCOUNTS_FILE)
    except Exception as ex:
        log("ERROR", f"save_accounts: {ex}")


def _derive_key(password: str, salt: bytes) -> bytes:
    kdf = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=480_000)
    return base64.urlsafe_b64encode(kdf.derive(password.encode("utf-8")))


def export_vault_backup(path: str, password: str, accounts: list) -> int:
    if not password:
        raise ValueError("Password cannot be empty.")
    portable = []
    for a in accounts:
        tok = ""
        if a.get("encrypted_token"):
            try:
                tok = dpapi_unprotect(a["encrypted_token"])
            except Exception:
                tok = ""
        if not tok:
            continue
        item = dict(a)
        item.pop("encrypted_token", None)
        item["token"] = tok
        portable.append(item)

    payload = json.dumps({"version": 2, "accounts": portable}).encode("utf-8")
    salt = secrets.token_bytes(16)
    enc = Fernet(_derive_key(password, salt)).encrypt(payload).decode("ascii")
    Path(path).write_text(
        json.dumps({"format": "cordswitch-backup", "version": 2, "salt": base64.b64encode(salt).decode("ascii"), "data": enc}, indent=2),
        encoding="utf-8",
    )
    return len(portable)


def import_vault_backup(path: str, password: str) -> list:
    if not password:
        raise ValueError("Password required.")
    env = json.loads(Path(path).read_text(encoding="utf-8"))
    if env.get("format") != "cordswitch-backup":
        raise ValueError("Invalid backup file format.")
    salt = base64.b64decode(env["salt"].encode("ascii"))
    try:
        raw = Fernet(_derive_key(password, salt)).decrypt(env["data"].encode("ascii"))
    except InvalidToken:
        raise ValueError("Wrong password or corrupted backup.")
    items = json.loads(raw.decode("utf-8")).get("accounts") or []
    restored = []
    for it in items:
        tok = it.pop("token", "")
        if not tok:
            continue
        it["encrypted_token"] = dpapi_protect(tok)
        restored.append(it)
    return restored


def export_tokens_txt(path: str, accounts: list) -> int:
    lines = []
    for a in accounts:
        if a.get("encrypted_token"):
            try:
                tok = dpapi_unprotect(a["encrypted_token"])
                if tok:
                    lines.append(tok)
            except Exception:
                pass
    Path(path).write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    return len(lines)

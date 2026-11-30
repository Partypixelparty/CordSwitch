import base64
import re
import requests

from cordswitch.vault import AVATARS_DIR

TOKEN_RE = re.compile(
    r"^(?:mfa\.[A-Za-z0-9_-]{60,}|[A-Za-z0-9_-]{24,32}\.[A-Za-z0-9_-]{6,10}\.[A-Za-z0-9_-]{27,128})$"
)
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
API_BASE = "https://discord.com/api/v9"


def clean_token(raw: str) -> str:
    if not raw:
        return ""
    return re.sub(r"\s+", "", raw).strip("\"'")


def decode_user_id(token: str) -> str:
    try:
        if not token or token.startswith("mfa."):
            return ""
        part = token.split(".")[0].replace("-", "+").replace("_", "/")
        part += "=" * ((4 - len(part) % 4) % 4)
        uid = base64.b64decode(part).decode("utf-8")
        return uid if re.match(r"^\d{15,22}$", uid) else ""
    except Exception:
        return ""


def get_avatar_path(user_id: str, avatar_hash: str) -> str:
    if not user_id or not avatar_hash:
        return ""
    try:
        cache_file = AVATARS_DIR / f"{user_id}_{avatar_hash}.png"
        if not cache_file.exists():
            url = f"https://cdn.discordapp.com/avatars/{user_id}/{avatar_hash}.png?size=128"
            r = requests.get(url, headers={"User-Agent": UA}, timeout=8)
            if r.status_code == 200 and r.content:
                cache_file.write_bytes(r.content)
        return str(cache_file) if cache_file.exists() else ""
    except Exception:
        return ""


def nitro_label(pt: int) -> str:
    if pt == 1:
        return "Nitro Classic"
    if pt == 2:
        return "Nitro"
    if pt == 3:
        return "Nitro Basic"
    return "Standard"


def _headers(token: str) -> dict:
    return {
        "Authorization": token,
        "User-Agent": UA,
        "Content-Type": "application/json",
    }


def _extract_api_error(resp) -> str:
    try:
        data = resp.json()
        msg = data.get("message") or f"HTTP {resp.status_code}"
        errors = data.get("errors")
        if isinstance(errors, dict):
            parts = []
            for k, v in errors.items():
                if isinstance(v, dict) and "_errors" in v and v["_errors"]:
                    parts.append(f"{k}: {v['_errors'][0].get('message', '')}")
            if parts:
                return f"{msg} ({'; '.join(parts)})"
        return msg
    except Exception:
        return f"HTTP {resp.status_code}"


def check_discord_token(token: str) -> dict:
    try:
        r = requests.get(f"{API_BASE}/users/@me", headers=_headers(token), timeout=10)
        if r.status_code == 200:
            u = r.json()
            uid = str(u.get("id") or "")
            av_hash = str(u.get("avatar") or "")
            av_path = get_avatar_path(uid, av_hash)
            return {
                "status": "OK",
                "code": 200,
                "id": uid,
                "username": str(u.get("username") or ""),
                "global_name": str(u.get("global_name") or ""),
                "bio": str(u.get("bio") or ""),
                "avatar": av_hash,
                "avatar_path": av_path,
                "mfa_enabled": bool(u.get("mfa_enabled")),
                "verified": bool(u.get("verified")),
                "premium_type": int(u.get("premium_type") or 0),
            }
        if r.status_code == 401:
            return {"status": "BAD", "code": 401, "error": "Invalid or expired token (401)."}
        if r.status_code == 403:
            return {"status": "LOCKED", "code": 403, "error": "Verification required (403)."}
        if r.status_code == 429:
            return {"status": "RATELIMIT", "code": 429, "error": "Discord API rate limit (429)."}
        return {"status": "ERR", "code": r.status_code, "error": f"API error (HTTP {r.status_code})."}
    except Exception as ex:
        return {"status": "ERR", "code": 0, "error": f"Network error: {ex}"}


def update_display_name(token: str, global_name: str) -> dict:
    try:
        payload = {"global_name": global_name.strip() or None}
        r = requests.patch(f"{API_BASE}/users/@me", headers=_headers(token), json=payload, timeout=10)
        if r.status_code == 200:
            return {"ok": True, "user": r.json()}
        return {"ok": False, "error": _extract_api_error(r)}
    except Exception as ex:
        return {"ok": False, "error": str(ex)}


def update_username(token: str, username: str, password: str = "") -> dict:
    try:
        payload = {"username": username.strip()}
        if password:
            payload["password"] = password
        r = requests.patch(f"{API_BASE}/users/@me", headers=_headers(token), json=payload, timeout=10)
        if r.status_code == 200:
            return {"ok": True, "user": r.json()}
        return {"ok": False, "error": _extract_api_error(r)}
    except Exception as ex:
        return {"ok": False, "error": str(ex)}


def update_profile_bio(token: str, bio: str, pronouns: str = "") -> dict:
    try:
        payload = {"bio": bio.strip()}
        if pronouns is not None:
            payload["pronouns"] = pronouns.strip()
        r = requests.patch(f"{API_BASE}/users/@me/profile", headers=_headers(token), json=payload, timeout=10)
        if r.status_code == 200:
            return {"ok": True}
        return {"ok": False, "error": _extract_api_error(r)}
    except Exception as ex:
        return {"ok": False, "error": str(ex)}


def update_presence_status(token: str, status: str, custom_text: str) -> dict:
    try:
        payload = {"status": status}
        if custom_text.strip():
            payload["custom_status"] = {"text": custom_text.strip()}
        else:
            payload["custom_status"] = None
        r = requests.patch(f"{API_BASE}/users/@me/settings", headers=_headers(token), json=payload, timeout=10)
        if r.status_code == 200:
            return {"ok": True}
        return {"ok": False, "error": _extract_api_error(r)}
    except Exception as ex:
        return {"ok": False, "error": str(ex)}


def update_avatar_file(token: str, image_path: str) -> dict:
    try:
        with open(image_path, "rb") as f:
            raw = f.read()
        ext = image_path.lower().rsplit(".", 1)[-1]
        mime = "image/gif" if ext == "gif" else ("image/jpeg" if ext in ("jpg", "jpeg") else "image/png")
        b64 = base64.b64encode(raw).decode("ascii")
        payload = {"avatar": f"data:{mime};base64,{b64}"}
        r = requests.patch(f"{API_BASE}/users/@me", headers=_headers(token), json=payload, timeout=12)
        if r.status_code == 200:
            return {"ok": True, "user": r.json()}
        return {"ok": False, "error": _extract_api_error(r)}
    except Exception as ex:
        return {"ok": False, "error": str(ex)}


def fetch_account_summary(token: str) -> dict:
    info = check_discord_token(token)
    if info.get("status") != "OK":
        return {"ok": False, "error": info.get("error", "Check failed")}
    guilds_count = 0
    friends_count = 0
    try:
        rg = requests.get(f"{API_BASE}/users/@me/guilds", headers=_headers(token), timeout=8)
        if rg.status_code == 200:
            guilds_count = len(rg.json())
    except Exception:
        pass
    try:
        rf = requests.get(f"{API_BASE}/users/@me/relationships", headers=_headers(token), timeout=8)
        if rf.status_code == 200:
            friends_count = sum(1 for x in rf.json() if x.get("type") == 1)
    except Exception:
        pass
    info["guilds_count"] = guilds_count
    info["friends_count"] = friends_count
    return {"ok": True, "info": info}

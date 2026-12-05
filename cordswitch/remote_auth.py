import base64
import hashlib
import io
import json
import threading
from typing import Optional

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from PySide6.QtCore import QThread, Signal
import qrcode
import requests
import websocket

REMOTE_AUTH_WS = "wss://remote-auth-gateway.discord.gg/?v=2"
REMOTE_AUTH_EXCHANGE = "https://discord.com/api/v9/users/@me/remote-auth/login"
DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
)


def make_qr_png_bytes(url: str, box_size: int = 8, border: int = 2) -> bytes:
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(url)
    qr.make(fit=True)
    img = qr.make_image(fill_color="#111116", back_color="#FFFFFF")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def generate_rsa_keypair():
    priv = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pub_der = priv.public_key().public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.SubjectPublicKeyInfo,
    )
    return priv, base64.b64encode(pub_der).decode("ascii")


def decrypt_oaep(private_key, b64_ciphertext: str) -> bytes:
    raw = base64.b64decode(b64_ciphertext)
    return private_key.decrypt(
        raw,
        padding.OAEP(
            mgf=padding.MGF1(algorithm=hashes.SHA256()),
            algorithm=hashes.SHA256(),
            label=None,
        ),
    )


def compute_nonce_proof(private_key, encrypted_nonce: str) -> str:
    decrypted = decrypt_oaep(private_key, encrypted_nonce)
    digest = hashlib.sha256(decrypted).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def parse_user_payload(raw_text: str) -> dict:
    parts = raw_text.split(":", 3)
    while len(parts) < 4:
        parts.append("")
    return {
        "id": parts[0],
        "discriminator": parts[1],
        "avatar": parts[2],
        "username": parts[3] or parts[0],
    }


class RemoteAuthThread(QThread):
    qr_ready = Signal(bytes, str, int)
    scanned = Signal(dict)
    token_received = Signal(str)
    cancelled = Signal(str)
    failed = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._stop_event = threading.Event()
        self._ws: Optional[websocket.WebSocket] = None
        self._ws_lock = threading.Lock()
        self._priv_key = None
        self._timeout_sec = 120

    def stop(self) -> None:
        self._stop_event.set()
        with self._ws_lock:
            if self._ws is not None:
                try:
                    self._ws.close()
                except Exception:
                    pass

    def _send_json(self, ws: websocket.WebSocket, payload: dict) -> None:
        with self._ws_lock:
            ws.send(json.dumps(payload))

    def _exchange_ticket(self, ticket: str) -> str:
        r = requests.post(
            REMOTE_AUTH_EXCHANGE,
            json={"ticket": ticket},
            headers={
                "Content-Type": "application/json",
                "Origin": "https://discord.com",
                "Referer": "https://discord.com/login",
                "User-Agent": DEFAULT_UA,
            },
            timeout=15,
        )
        if r.status_code != 200:
            raise RuntimeError(f"Ticket exchange failed (HTTP {r.status_code}).")
        enc = r.json().get("encrypted_token", "")
        if not enc:
            raise RuntimeError("Missing encrypted token in response.")
        return decrypt_oaep(self._priv_key, enc).decode("utf-8")

    def run(self) -> None:
        try:
            self._priv_key, pub_b64 = generate_rsa_keypair()
            ws = websocket.create_connection(
                REMOTE_AUTH_WS,
                header=[
                    "Origin: https://discord.com",
                    f"User-Agent: {DEFAULT_UA}",
                ],
                timeout=15,
            )
            with self._ws_lock:
                self._ws = ws

            while not self._stop_event.is_set():
                ws.settimeout(2.0)
                try:
                    raw = ws.recv()
                except websocket.WebSocketTimeoutException:
                    continue
                except websocket.WebSocketConnectionClosedException:
                    if not self._stop_event.is_set():
                        self.cancelled.emit("QR session expired or closed.")
                    return

                if not raw:
                    continue

                msg = json.loads(raw)
                op = msg.get("op", "")

                if op == "hello":
                    interval_sec = max(5.0, float(msg.get("heartbeat_interval", 41250)) / 1000.0)
                    timeout_ms = int(msg.get("timeout_ms", 120000))
                    self._timeout_sec = max(15, timeout_ms // 1000)

                    def _hb():
                        while not self._stop_event.wait(interval_sec):
                            try:
                                self._send_json(ws, {"op": "heartbeat"})
                            except Exception:
                                break

                    threading.Thread(target=_hb, daemon=True).start()
                    self._send_json(ws, {"op": "init", "encoded_public_key": pub_b64})

                elif op == "nonce_proof":
                    proof = compute_nonce_proof(self._priv_key, msg.get("encrypted_nonce", ""))
                    self._send_json(ws, {"op": "nonce_proof", "proof": proof})

                elif op == "pending_remote_init":
                    fp = msg.get("fingerprint", "")
                    if not fp:
                        raise RuntimeError("Missing QR fingerprint.")
                    url = f"https://discord.com/ra/{fp}"
                    self.qr_ready.emit(make_qr_png_bytes(url), url, self._timeout_sec)

                elif op == "pending_ticket":
                    raw_user = decrypt_oaep(
                        self._priv_key, msg.get("encrypted_user_payload", "")
                    ).decode("utf-8", errors="replace")
                    self.scanned.emit(parse_user_payload(raw_user))

                elif op == "pending_login":
                    token = self._exchange_ticket(msg.get("ticket", ""))
                    self.token_received.emit(token)
                    return

                elif op == "finish":
                    enc = msg.get("encrypted_token", "")
                    if enc:
                        self.token_received.emit(decrypt_oaep(self._priv_key, enc).decode("utf-8"))
                    return

                elif op == "cancel":
                    self.cancelled.emit("Cancelled from the mobile app.")
                    return

        except Exception as exc:
            if not self._stop_event.is_set():
                self.failed.emit(str(exc))
        finally:
            self._stop_event.set()
            with self._ws_lock:
                if self._ws is not None:
                    try:
                        self._ws.close()
                    except Exception:
                        pass
                    self._ws = None

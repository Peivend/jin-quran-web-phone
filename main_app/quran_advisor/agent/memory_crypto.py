from __future__ import annotations

import base64
import json
import os
from pathlib import Path


SCHEME = "jin-memory-v1"
KDF = "pbkdf2-sha256"
CIPHER = "aes-256-gcm"
PBKDF2_ITERATIONS = 310_000
SALT_BYTES = 16
NONCE_BYTES = 12


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(data: str) -> bytes:
    padded = data + ("=" * (-len(data) % 4))
    return base64.urlsafe_b64decode(padded.encode("ascii"))


def load_or_create_secret(path: Path) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        return base64.b64decode(path.read_text(encoding="utf-8").strip())
    secret = os.urandom(32)
    path.write_text(base64.b64encode(secret).decode("ascii"), encoding="utf-8")
    try:
        path.chmod(0o600)
    except OSError:
        pass
    return secret


def _derive_key(secret: bytes, salt: bytes) -> bytes:
    try:
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    except ImportError as exc:
        raise RuntimeError("cryptography is required for Jin memory encryption. Run: pip install -r requirements.txt") from exc

    return PBKDF2HMAC(
        algorithm=hashes.SHA256(),
        length=32,
        salt=salt,
        iterations=PBKDF2_ITERATIONS,
    ).derive(secret)


def encrypt_text(text: str, secret: bytes, aad: str = "jin-memory") -> str:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:
        raise RuntimeError("cryptography is required for Jin memory encryption. Run: pip install -r requirements.txt") from exc

    salt = os.urandom(SALT_BYTES)
    nonce = os.urandom(NONCE_BYTES)
    key = _derive_key(secret, salt)
    ciphertext = AESGCM(key).encrypt(nonce, text.encode("utf-8"), aad.encode("utf-8"))
    envelope = {
        "scheme": SCHEME,
        "kdf": KDF,
        "cipher": CIPHER,
        "iterations": PBKDF2_ITERATIONS,
        "salt": _b64(salt),
        "nonce": _b64(nonce),
        "aad": aad,
        "ciphertext": _b64(ciphertext),
    }
    return json.dumps(envelope, separators=(",", ":"), sort_keys=True)


def decrypt_text(envelope_json: str, secret: bytes) -> str:
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    except ImportError as exc:
        raise RuntimeError("cryptography is required for Jin memory encryption. Run: pip install -r requirements.txt") from exc

    envelope = json.loads(envelope_json)
    if envelope.get("scheme") != SCHEME or envelope.get("cipher") != CIPHER or envelope.get("kdf") != KDF:
        raise ValueError("Unsupported Jin memory encryption envelope.")
    if int(envelope.get("iterations", 0)) != PBKDF2_ITERATIONS:
        raise ValueError("Unsupported Jin memory KDF iteration count.")
    salt = _unb64(str(envelope["salt"]))
    nonce = _unb64(str(envelope["nonce"]))
    ciphertext = _unb64(str(envelope["ciphertext"]))
    aad = str(envelope.get("aad", "jin-memory")).encode("utf-8")
    key = _derive_key(secret, salt)
    plaintext = AESGCM(key).decrypt(nonce, ciphertext, aad)
    return plaintext.decode("utf-8")

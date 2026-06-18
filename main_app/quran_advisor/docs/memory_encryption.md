# Jin Memory Encryption

Jin memory uses a project-owned envelope named `jin-memory-v1`. The envelope is ours, but the cryptographic primitives are standard so the same encrypted memories can be read on Python, Android, and the web.

## Memory Domains

- Import UI exposes `personal` and `public`.
- `personal`: Jin classifies each item or book section into `user` or `warrior`.
- `public`: stored as `world_state`.
- `user`: encrypted locally; defines the physical and psychological environment of the consciousness communicating with the agent.
- `warrior`: encrypted locally; defines the user's fight for Allah and Allah's values.
- `world_state`: shared memory, stored as plaintext observations and summaries.

## Envelope

Encrypted memory rows store JSON in `content_ciphertext`:

```json
{
  "scheme": "jin-memory-v1",
  "kdf": "pbkdf2-sha256",
  "cipher": "aes-256-gcm",
  "iterations": 310000,
  "salt": "base64url",
  "nonce": "base64url",
  "aad": "jin-memory",
  "ciphertext": "base64url"
}
```

The `ciphertext` field is AES-GCM ciphertext with the authentication tag appended, matching WebCrypto and Android AES/GCM behavior.

## Platform Mapping

Python:

- `cryptography.hazmat.primitives.kdf.pbkdf2.PBKDF2HMAC`
- `cryptography.hazmat.primitives.ciphers.aead.AESGCM`

Web:

- `crypto.subtle.importKey("raw", secret, "PBKDF2", false, ["deriveKey"])`
- `crypto.subtle.deriveKey({ name: "PBKDF2", salt, iterations: 310000, hash: "SHA-256" }, key, { name: "AES-GCM", length: 256 }, false, ["encrypt", "decrypt"])`
- `crypto.subtle.encrypt({ name: "AES-GCM", iv: nonce, additionalData: aadBytes }, aesKey, plaintextBytes)`

Android:

- Store or wrap the 32-byte local secret with Android Keystore.
- Derive an AES key with `PBKDF2WithHmacSHA256`.
- Encrypt/decrypt with `Cipher.getInstance("AES/GCM/NoPadding")` and `GCMParameterSpec(128, nonce)`.
- Call `cipher.updateAAD(aadBytes)` before finalizing.

## Key Policy

The current local desktop prototype stores a randomly generated 32-byte secret at `memory/user/.user_memory.key` with `0600` permissions where supported. Mobile and browser ports should keep the same envelope but store the root secret in the platform secret store:

- Android: Android Keystore.
- Web: non-extractable WebCrypto key, optionally unlocked from a user passphrase or device credential.
- Desktop Python: local key file for now, later macOS Keychain.

Do not create new cryptographic primitives for this project. New Jin-owned behavior should live in the envelope format, key policy, memory taxonomy, access rules, and synchronization policy.

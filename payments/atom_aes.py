"""
AES-256-GCM encryption/decryption, matching the OTS v2 scheme used by
ntt-python-v2's atom_aes.py / corePHP-v2's AtomAES.php.

No salt / PBKDF2 key derivation: the key supplied by the Merchant Console is
a base64-encoded 256-bit AES key, used directly.

Wire format (base64 of the concatenation):
    IV (12 bytes) || ciphertext || GCM tag (16 bytes)
"""

import base64

from Crypto.Cipher import AES
from Crypto.Random import get_random_bytes

IV_LENGTH = 12          # standard GCM nonce size
GCM_TAG_LENGTH = 16     # 16-byte authentication tag


class AtomAES:

    def encrypt(self, plain_text, base64_key):
        """Encrypt plain_text (str) with a base64-encoded 256-bit AES key."""
        if not plain_text or not base64_key:
            raise ValueError("String to encrypt and Key is required.")

        key = base64.b64decode(base64_key)
        if len(key) != 32:
            raise ValueError(f"Invalid key length: expected 32 bytes, got {len(key)} bytes")

        iv = get_random_bytes(IV_LENGTH)
        cipher = AES.new(key, AES.MODE_GCM, nonce=iv)
        cipher_text, tag = cipher.encrypt_and_digest(plain_text.encode("utf-8"))

        out = iv + cipher_text + tag
        return base64.b64encode(out).decode("utf-8")

    def decrypt(self, enc_data, base64_key):
        """Decrypt a base64 (IV||ciphertext||tag) string with the base64 key."""
        if not enc_data or not base64_key:
            raise ValueError("Encrypted String to decrypt and Key is required.")

        key = base64.b64decode(base64_key)
        if len(key) != 32:
            raise ValueError(f"Invalid key length: expected 32 bytes, got {len(key)} bytes")

        raw = base64.b64decode(enc_data.strip().replace(" ", "+"))

        if len(raw) < IV_LENGTH + GCM_TAG_LENGTH:
            raise ValueError("Invalid encrypted data length")

        iv = raw[:IV_LENGTH]
        tag = raw[-GCM_TAG_LENGTH:]
        cipher_text = raw[IV_LENGTH:-GCM_TAG_LENGTH]

        if len(cipher_text) == 0:
            raise ValueError("No ciphertext found in encrypted data")

        cipher = AES.new(key, AES.MODE_GCM, nonce=iv)
        plain_text = cipher.decrypt_and_verify(cipher_text, tag)
        return plain_text.decode("utf-8")

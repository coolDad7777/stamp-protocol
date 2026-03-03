import base64
import hashlib
import secrets
from typing import Tuple, Optional
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives import serialization
import geohash2


class KeyManager:
    """Manages cryptographic key generation and operations"""

    @staticmethod
    def generate_ed25519_keypair() -> Tuple[bytes, bytes]:
        """Generate Ed25519 key pair"""
        private_key = ed25519.Ed25519PrivateKey.generate()
        public_key = private_key.public_key()

        private_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption(),
        )

        public_bytes = public_key.public_bytes(
            encoding=serialization.Encoding.Raw, format=serialization.PublicFormat.Raw
        )

        return private_bytes, public_bytes

    @staticmethod
    def generate_aes_key() -> bytes:
        """Generate 32-byte AES key"""
        return secrets.token_bytes(32)

    @staticmethod
    def load_ed25519_private_key(private_key_bytes: bytes) -> ed25519.Ed25519PrivateKey:
        """Load Ed25519 private key from bytes"""
        return ed25519.Ed25519PrivateKey.from_private_bytes(private_key_bytes)

    @staticmethod
    def load_ed25519_public_key(public_key_bytes: bytes) -> ed25519.Ed25519PublicKey:
        """Load Ed25519 public key from bytes"""
        return ed25519.Ed25519PublicKey.from_public_bytes(public_key_bytes)


class GeohashCrypto:
    """Geohash-based location cryptography"""

    def __init__(self, precision: int = 7):
        self.precision = precision

    def encode(self, lat: float, lng: float, precision: Optional[int] = None) -> str:
        """Encode lat/lng to geohash"""
        if precision is None:
            precision = self.precision
        return geohash2.encode(lat, lng, precision)

    def decode(self, geohash: str) -> Tuple[float, float]:
        """Decode geohash to lat/lng"""
        return geohash2.decode(geohash)

    def is_within_precision(
        self, geohash1: str, geohash2: str, tolerance: int = 1
    ) -> bool:
        """Check if two geohashes are within tolerance distance"""
        # Compare prefix matches
        min_len = min(len(geohash1), len(geohash2))
        match_len = 0
        for i in range(min_len):
            if geohash1[i] == geohash2[i]:
                match_len += 1
            else:
                break

        return match_len >= (min_len - tolerance)


class TokenCrypto:
    """Token encryption and decryption"""

    def __init__(self, key: Optional[bytes] = None):
        self.key = key or KeyManager.generate_aes_key()
        self.aesgcm = AESGCM(self.key)

    def encrypt(
        self, plaintext: bytes, associated_data: Optional[bytes] = None
    ) -> bytes:
        """Encrypt data with AES-GCM"""
        nonce = secrets.token_bytes(12)
        ciphertext = self.aesgcm.encrypt(nonce, plaintext, associated_data)
        return nonce + ciphertext

    def decrypt(
        self, ciphertext: bytes, associated_data: Optional[bytes] = None
    ) -> bytes:
        """Decrypt AES-GCM encrypted data"""
        nonce = ciphertext[:12]
        actual_ciphertext = ciphertext[12:]
        return self.aesgcm.decrypt(nonce, actual_ciphertext, associated_data)

    def encrypt_base64(
        self, plaintext: str, associated_data: Optional[str] = None
    ) -> str:
        """Encrypt string and return base64"""
        ad_bytes = associated_data.encode() if associated_data else None
        encrypted = self.encrypt(plaintext.encode(), ad_bytes)
        return base64.urlsafe_b64encode(encrypted).decode()

    def decrypt_base64(
        self, ciphertext_b64: str, associated_data: Optional[str] = None
    ) -> str:
        """Decrypt base64 encrypted string"""
        ad_bytes = associated_data.encode() if associated_data else None
        encrypted = base64.urlsafe_b64decode(ciphertext_b64)
        decrypted = self.decrypt(encrypted, ad_bytes)
        return decrypted.decode()


class StampSigner:
    """Digital signature for stamps"""

    def __init__(self, private_key_bytes: bytes):
        self.private_key = KeyManager.load_ed25519_private_key(private_key_bytes)
        self.public_key = self.private_key.public_key()

    def sign(self, message: bytes) -> bytes:
        """Sign message with Ed25519"""
        return self.private_key.sign(message)

    def sign_base64(self, message: str) -> str:
        """Sign string and return base64 signature"""
        signature = self.sign(message.encode())
        return base64.urlsafe_b64encode(signature).decode()

    def verify(self, message: bytes, signature: bytes) -> bool:
        """Verify Ed25519 signature"""
        from cryptography.exceptions import InvalidSignature
        try:
            self.public_key.verify(signature, message)
            return True
        except (InvalidSignature, ValueError, TypeError):
            return False

    def verify_base64(self, message: str, signature_b64: str) -> bool:
        """Verify base64 signature"""
        signature = base64.urlsafe_b64decode(signature_b64)
        return self.verify(message.encode(), signature)


def generate_stamp_keypair() -> Tuple[str, str]:
    """Generate stamp key pair and return as base64 strings"""
    private_bytes, public_bytes = KeyManager.generate_ed25519_keypair()
    private_b64 = base64.urlsafe_b64encode(private_bytes).decode()
    public_b64 = base64.urlsafe_b64encode(public_bytes).decode()
    return private_b64, public_b64

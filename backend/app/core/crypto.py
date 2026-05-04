from __future__ import annotations
import base64
import json
import hashlib
import re
import secrets
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.backends import default_backend
import jwt


class KeyManager:
    @staticmethod
    def generate_ed25519_keypair() -> Tuple[bytes, bytes]:
        private_key = ed25519.Ed25519PrivateKey.generate()
        public_key = private_key.public_key()
        
        private_bytes = private_key.private_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PrivateFormat.Raw,
            encryption_algorithm=serialization.NoEncryption()
        )
        
        public_bytes = public_key.public_bytes(
            encoding=serialization.Encoding.Raw,
            format=serialization.PublicFormat.Raw
        )
        
        return private_bytes, public_bytes
    
    @staticmethod
    def generate_aes_key() -> bytes:
        return secrets.token_bytes(32)


class GeohashCrypto:
    _BASE32 = "0123456789bcdefghjkmnpqrstuvwxyz"
    _GEOHASH_RE = re.compile(r'^[0-9b-hjkmnp-z]+$')

    # Neighbor lookup tables; index 0 = even-length hash, index 1 = odd-length hash.
    # Source: https://github.com/davetroy/geohash-js
    _NEIGHBOR: Dict[str, List[str]] = {
        'n': ['p0r21436x8zb9dcf5h7kjnmqesgutwvy', 'bc01fg45238967deuvhjyznpkmstqrwx'],
        's': ['14365h7k9dcfesgujnmqp0r2twvyx8zb', '238967debc01fg45kmstqrwxuvhjyznp'],
        'e': ['bc01fg45238967deuvhjyznpkmstqrwx', 'p0r21436x8zb9dcf5h7kjnmqesgutwvy'],
        'w': ['238967debc01fg45kmstqrwxuvhjyznp', '14365h7k9dcfesgujnmqp0r2twvyx8zb'],
    }
    _BORDER: Dict[str, List[str]] = {
        'n': ['prxz', 'bcfguvyz'],
        's': ['028b', '0145hjnp'],
        'e': ['bcfguvyz', 'prxz'],
        'w': ['0145hjnp', '028b'],
    }

    @staticmethod
    def encode(lat: float, lng: float, precision: int = 7) -> str:
        lat_range = [-90.0, 90.0]
        lng_range = [-180.0, 180.0]
        geohash = []
        bits = 0
        bit = 0
        even_bit = True

        while len(geohash) < precision:
            if even_bit:
                mid = (lng_range[0] + lng_range[1]) / 2
                if lng > mid:
                    bit |= (1 << (4 - bits))
                    lng_range[0] = mid
                else:
                    lng_range[1] = mid
            else:
                mid = (lat_range[0] + lat_range[1]) / 2
                if lat > mid:
                    bit |= (1 << (4 - bits))
                    lat_range[0] = mid
                else:
                    lat_range[1] = mid

            even_bit = not even_bit

            if bits < 4:
                bits += 1
            else:
                geohash.append(GeohashCrypto._BASE32[bit])
                bits = 0
                bit = 0

        return "".join(geohash)

    @staticmethod
    def decode(geohash: str) -> Tuple[float, float]:
        """Decode a geohash string to (lat, lng) center coordinates."""
        lat_range = [-90.0, 90.0]
        lng_range = [-180.0, 180.0]
        even_bit = True

        for char in geohash:
            idx = GeohashCrypto._BASE32.index(char)
            for bit_shift in range(4, -1, -1):
                bit_val = (idx >> bit_shift) & 1
                if even_bit:
                    mid = (lng_range[0] + lng_range[1]) / 2
                    if bit_val:
                        lng_range[0] = mid
                    else:
                        lng_range[1] = mid
                else:
                    mid = (lat_range[0] + lat_range[1]) / 2
                    if bit_val:
                        lat_range[0] = mid
                    else:
                        lat_range[1] = mid
                even_bit = not even_bit

        lat = (lat_range[0] + lat_range[1]) / 2
        lng = (lng_range[0] + lng_range[1]) / 2
        return lat, lng

    @staticmethod
    def is_valid(geohash: str, precision: int = 7) -> bool:
        """Return True if geohash has the expected length and only valid characters."""
        return len(geohash) == precision and bool(GeohashCrypto._GEOHASH_RE.match(geohash))

    @staticmethod
    def _adjacent(geohash: str, direction: str) -> str:
        """Return the geohash cell adjacent to *geohash* in *direction* (n/s/e/w)."""
        last = geohash[-1]
        parent = geohash[:-1]
        typ = len(geohash) % 2  # 0 = even-length, 1 = odd-length

        if last in GeohashCrypto._BORDER[direction][typ] and parent:
            parent = GeohashCrypto._adjacent(parent, direction)

        return parent + GeohashCrypto._BASE32[GeohashCrypto._NEIGHBOR[direction][typ].index(last)]

    @staticmethod
    def neighbors(geohash: str) -> Dict[str, str]:
        """Return a dict of the 8 surrounding geohash cells keyed by compass direction."""
        n = GeohashCrypto._adjacent(geohash, 'n')
        s = GeohashCrypto._adjacent(geohash, 's')
        e = GeohashCrypto._adjacent(geohash, 'e')
        w = GeohashCrypto._adjacent(geohash, 'w')
        return {
            'n':  n,
            'ne': GeohashCrypto._adjacent(n, 'e'),
            'e':  e,
            'se': GeohashCrypto._adjacent(s, 'e'),
            's':  s,
            'sw': GeohashCrypto._adjacent(s, 'w'),
            'w':  w,
            'nw': GeohashCrypto._adjacent(n, 'w'),
        }


class StampTokenGenerator:
    """Ed25519 stamp JWTs; keys are raw 32-byte seeds (see settings). PyJWT expects cryptography key objects."""

    def __init__(self, private_key: Optional[bytes] = None, public_key: Optional[bytes] = None):
        from app.core.config import settings
        priv_bytes = private_key if private_key is not None else settings.STAMP_PRIVATE_KEY
        pub_bytes = public_key if public_key is not None else settings.STAMP_PUBLIC_KEY
        self.private_key = ed25519.Ed25519PrivateKey.from_private_bytes(priv_bytes)
        self.public_key = ed25519.Ed25519PublicKey.from_public_bytes(pub_bytes)

    def generate_token(self, stamp_id: str, user_commitment: str, geohash_proof: str,
                       duration_verified: int, expiry_hours: int = 168) -> str:
        now = int(datetime.utcnow().timestamp())
        payload = {
            "stamp_id": stamp_id,
            "user_commitment": user_commitment,
            "geohash_proof": geohash_proof,
            "duration_verified": duration_verified,
            "iat": now,
            "exp": now + (expiry_hours * 3600),
            "iss": "stamp-protocol.com",
            "aud": "validator"
        }
        return jwt.encode(payload, self.private_key, algorithm="EdDSA")

    def verify_token(self, token: str) -> Optional[dict]:
        try:
            decoded = jwt.decode(token, self.public_key, algorithms=["EdDSA"])
            return decoded
        except jwt.InvalidTokenError:
            return None


class QRCodeGenerator:
    def __init__(self, token_generator: StampTokenGenerator = None):
        self.token_gen = token_generator or StampTokenGenerator()
    
    def generate_qr_payload(self, stamp_id: str, user_commitment: str, 
                           geohash_proof: str, duration_verified: int) -> str:
        rotation_index = int(datetime.utcnow().timestamp() // 60)
        token = self.token_gen.generate_token(
            stamp_id, user_commitment, geohash_proof, duration_verified, expiry_hours=168
        )
        decoded = jwt.decode(token, options={"verify_signature": False})
        decoded["rotation_index"] = rotation_index
        decoded["exp"] = decoded["iat"] + 300  # 5 minutes
        token = jwt.encode(decoded, self.token_gen.private_key, algorithm="EdDSA")
        return base64.b64encode(token.encode()).decode()
    
    def verify_qr_payload(self, payload_b64: str) -> Optional[dict]:
        try:
            token = base64.b64decode(payload_b64).decode()
            return self.token_gen.verify_token(token)
        except Exception:
            return None


class AESEncryption:
    @staticmethod
    def encrypt(plaintext: str, key: bytes) -> Dict[str, str]:
        iv = secrets.token_bytes(12)
        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(iv, plaintext.encode(), None)
        tag = ciphertext[-16:]
        actual_ciphertext = ciphertext[:-16]
        return {
            "iv": base64.b64encode(iv).decode(),
            "ciphertext": base64.b64encode(actual_ciphertext).decode(),
            "tag": base64.b64encode(tag).decode()
        }
    
    @staticmethod
    def decrypt(iv_b64: str, ciphertext_b64: str, tag_b64: str, key: bytes) -> str:
        iv = base64.b64decode(iv_b64)
        ciphertext = base64.b64decode(ciphertext_b64)
        tag = base64.b64decode(tag_b64)
        aesgcm = AESGCM(key)
        return aesgcm.decrypt(iv, ciphertext + tag, None).decode()


@dataclass
class CryptoManager:
    keys: KeyManager = KeyManager()
    geohash: GeohashCrypto = GeohashCrypto()
    tokens: StampTokenGenerator = StampTokenGenerator()
    qr: QRCodeGenerator = QRCodeGenerator()
    encryption: AESEncryption = AESEncryption()


# Shared instance for routes that verify QR / stamp tokens (validator, stamps).
crypto = CryptoManager()

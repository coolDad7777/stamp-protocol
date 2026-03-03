"""
Unit tests for app.core.crypto - KeyManager, GeohashCrypto, TokenCrypto, StampSigner.
"""

import base64
import pytest

from app.core.crypto import (
    GeohashCrypto,
    KeyManager,
    StampSigner,
    TokenCrypto,
    generate_stamp_keypair,
)


class TestKeyManager:
    def test_generate_ed25519_keypair_returns_bytes(self):
        priv, pub = KeyManager.generate_ed25519_keypair()
        assert isinstance(priv, bytes)
        assert isinstance(pub, bytes)

    def test_ed25519_key_lengths(self):
        priv, pub = KeyManager.generate_ed25519_keypair()
        assert len(priv) == 32, "Ed25519 private key must be 32 bytes"
        assert len(pub) == 32, "Ed25519 public key must be 32 bytes"

    def test_generated_keypair_is_unique(self):
        priv1, pub1 = KeyManager.generate_ed25519_keypair()
        priv2, pub2 = KeyManager.generate_ed25519_keypair()
        assert priv1 != priv2
        assert pub1 != pub2

    def test_generate_aes_key_length(self):
        key = KeyManager.generate_aes_key()
        assert len(key) == 32

    def test_generate_aes_key_uniqueness(self):
        assert KeyManager.generate_aes_key() != KeyManager.generate_aes_key()

    def test_load_ed25519_private_key_roundtrip(self):
        priv_bytes, _ = KeyManager.generate_ed25519_keypair()
        loaded = KeyManager.load_ed25519_private_key(priv_bytes)
        # Round-trip: export the loaded key and compare
        from cryptography.hazmat.primitives import serialization
        exported = loaded.private_bytes(
            serialization.Encoding.Raw,
            serialization.PrivateFormat.Raw,
            serialization.NoEncryption(),
        )
        assert exported == priv_bytes

    def test_load_ed25519_public_key_roundtrip(self):
        _, pub_bytes = KeyManager.generate_ed25519_keypair()
        loaded = KeyManager.load_ed25519_public_key(pub_bytes)
        from cryptography.hazmat.primitives import serialization
        exported = loaded.public_bytes(
            serialization.Encoding.Raw, serialization.PublicFormat.Raw
        )
        assert exported == pub_bytes

    def test_load_private_key_invalid_raises(self):
        with pytest.raises(Exception):
            KeyManager.load_ed25519_private_key(b"not_a_valid_key")

    def test_load_public_key_invalid_raises(self):
        with pytest.raises(Exception):
            KeyManager.load_ed25519_public_key(b"not_a_valid_key")


class TestGeohashCrypto:
    def setup_method(self):
        self.geo = GeohashCrypto(precision=7)

    def test_encode_returns_string(self):
        result = self.geo.encode(37.7749, -122.4194)
        assert isinstance(result, str)
        assert len(result) == 7

    def test_encode_decode_roundtrip(self):
        lat, lng = 51.5074, -0.1278  # London
        encoded = self.geo.encode(lat, lng, precision=7)
        decoded_lat, decoded_lng = self.geo.decode(encoded)
        # Geohash precision 7 is ~153m accuracy
        assert abs(decoded_lat - lat) < 0.01
        assert abs(decoded_lng - lng) < 0.01

    def test_custom_precision(self):
        result = self.geo.encode(0.0, 0.0, precision=5)
        assert len(result) == 5

    def test_is_within_precision_same_hash(self):
        assert self.geo.is_within_precision("dqcjqcp", "dqcjqcp", tolerance=0)

    def test_is_within_precision_adjacent_cells(self):
        # Hashes sharing 6 of 7 chars are adjacent
        assert self.geo.is_within_precision("dqcjqcp", "dqcjqcq", tolerance=1)

    def test_is_within_precision_distant_hashes(self):
        # Completely different geohashes should not match at low tolerance
        assert not self.geo.is_within_precision("dqcjqcp", "9q8yy12", tolerance=1)

    def test_encode_known_coordinates(self):
        # San Francisco ~9q8yy
        result = self.geo.encode(37.7749, -122.4194, precision=5)
        assert result.startswith("9q8y")


class TestTokenCrypto:
    def setup_method(self):
        self.crypto = TokenCrypto()

    def test_encrypt_returns_bytes(self):
        result = self.crypto.encrypt(b"hello world")
        assert isinstance(result, bytes)

    def test_encrypt_decrypt_roundtrip(self):
        plaintext = b"secret message"
        ciphertext = self.crypto.encrypt(plaintext)
        decrypted = self.crypto.decrypt(ciphertext)
        assert decrypted == plaintext

    def test_encrypt_with_associated_data(self):
        plaintext = b"data"
        ad = b"context"
        ciphertext = self.crypto.encrypt(plaintext, associated_data=ad)
        decrypted = self.crypto.decrypt(ciphertext, associated_data=ad)
        assert decrypted == plaintext

    def test_decrypt_wrong_associated_data_raises(self):
        ciphertext = self.crypto.encrypt(b"data", associated_data=b"correct")
        with pytest.raises(Exception):
            self.crypto.decrypt(ciphertext, associated_data=b"wrong")

    def test_encrypt_base64_roundtrip(self):
        plaintext = "hello stamp protocol"
        ciphertext_b64 = self.crypto.encrypt_base64(plaintext)
        assert isinstance(ciphertext_b64, str)
        decrypted = self.crypto.decrypt_base64(ciphertext_b64)
        assert decrypted == plaintext

    def test_encrypt_base64_with_associated_data(self):
        plaintext = "sensitive"
        ad = "meeting_id:abc123"
        ciphertext_b64 = self.crypto.encrypt_base64(plaintext, associated_data=ad)
        decrypted = self.crypto.decrypt_base64(ciphertext_b64, associated_data=ad)
        assert decrypted == plaintext

    def test_encrypt_produces_unique_ciphertexts(self):
        # AES-GCM uses a random nonce, so identical plaintexts produce different ciphertexts
        c1 = self.crypto.encrypt(b"same")
        c2 = self.crypto.encrypt(b"same")
        assert c1 != c2

    def test_nonce_prepended_to_ciphertext(self):
        # Ciphertext should be at least 12 (nonce) + 16 (tag) bytes longer than plaintext
        plaintext = b"x" * 10
        ciphertext = self.crypto.encrypt(plaintext)
        assert len(ciphertext) > len(plaintext) + 12


class TestStampSigner:
    def setup_method(self):
        priv_bytes, pub_bytes = KeyManager.generate_ed25519_keypair()
        self.signer = StampSigner(priv_bytes)
        self.pub_bytes = pub_bytes

    def test_sign_returns_bytes(self):
        sig = self.signer.sign(b"message")
        assert isinstance(sig, bytes)
        assert len(sig) == 64  # Ed25519 signature is always 64 bytes

    def test_verify_valid_signature(self):
        message = b"verify me"
        sig = self.signer.sign(message)
        assert self.signer.verify(message, sig) is True

    def test_verify_wrong_message_fails(self):
        sig = self.signer.sign(b"original")
        assert self.signer.verify(b"tampered", sig) is False

    def test_verify_wrong_signature_fails(self):
        sig = b"\x00" * 64
        assert self.signer.verify(b"message", sig) is False

    def test_sign_base64_roundtrip(self):
        message = "attendance:meeting_001:user_002"
        sig_b64 = self.signer.sign_base64(message)
        assert isinstance(sig_b64, str)
        assert self.signer.verify_base64(message, sig_b64) is True

    def test_verify_base64_wrong_message_fails(self):
        sig_b64 = self.signer.sign_base64("original")
        assert self.signer.verify_base64("tampered", sig_b64) is False


class TestGenerateStampKeypair:
    def test_returns_two_base64_strings(self):
        priv, pub = generate_stamp_keypair()
        assert isinstance(priv, str)
        assert isinstance(pub, str)

    def test_keys_are_valid_base64(self):
        priv, pub = generate_stamp_keypair()
        priv_bytes = base64.urlsafe_b64decode(priv)
        pub_bytes = base64.urlsafe_b64decode(pub)
        assert len(priv_bytes) == 32
        assert len(pub_bytes) == 32

    def test_keypair_is_functional(self):
        priv_b64, _ = generate_stamp_keypair()
        priv_bytes = base64.urlsafe_b64decode(priv_b64)
        signer = StampSigner(priv_bytes)
        sig = signer.sign(b"test")
        assert signer.verify(b"test", sig) is True

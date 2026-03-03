#!/usr/bin/env python3
"""
Generate cryptographic keys for STAMP Protocol
"""

import base64
from app.core.crypto import generate_stamp_keypair, KeyManager


def generate_keys():
    """Generate all required cryptographic keys"""

    print("Generating cryptographic keys for STAMP Protocol...")
    print("=" * 50)

    # Generate JWT key pair (Ed25519)
    print("\n1. JWT Keys (for authentication):")
    jwt_private_bytes, jwt_public_bytes = KeyManager.generate_ed25519_keypair()
    jwt_private_b64 = base64.urlsafe_b64encode(jwt_private_bytes).decode()
    jwt_public_b64 = base64.urlsafe_b64encode(jwt_public_bytes).decode()
    print(f"   JWT_PRIVATE_KEY={jwt_private_b64}")
    print(f"   JWT_PUBLIC_KEY={jwt_public_b64}")

    # Generate Stamp key pair (Ed25519)
    print("\n2. Stamp Keys (for stamp signatures):")
    stamp_private_b64, stamp_public_b64 = generate_stamp_keypair()
    print(f"   STAMP_PRIVATE_KEY={stamp_private_b64}")
    print(f"   STAMP_PUBLIC_KEY={stamp_public_b64}")

    # Generate secret key
    print("\n3. Secret Key (for general use):")
    secret_key = base64.urlsafe_b64encode(KeyManager.generate_aes_key()).decode()
    print(f"   SECRET_KEY={secret_key}")

    print("\n" + "=" * 50)
    print("\nCopy these values to your .env file:")
    print("\nJWT_PRIVATE_KEY=your-generated-private-key")
    print("JWT_PUBLIC_KEY=your-generated-public-key")
    print("STAMP_PRIVATE_KEY=your-generated-private-key")
    print("STAMP_PUBLIC_KEY=your-generated-public-key")
    print("SECRET_KEY=your-generated-secret-key")

    print(
        "\nIMPORTANT: Keep these keys secure and never commit them to version control!"
    )


if __name__ == "__main__":
    generate_keys()

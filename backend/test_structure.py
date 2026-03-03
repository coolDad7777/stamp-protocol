#!/usr/bin/env python3
"""
Test script to verify STAMP Protocol structure
"""

import os
import sys


def check_structure():
    """Check project structure"""

    base_dir = os.path.dirname(os.path.abspath(__file__))
    app_dir = os.path.join(base_dir, "app")

    required_files = [
        ("app/__init__.py", True),
        ("app/main.py", True),
        ("app/core/__init__.py", True),
        ("app/core/config.py", True),
        ("app/core/crypto.py", True),
        ("app/core/security.py", True),
        ("app/db/__init__.py", True),
        ("app/db/base.py", True),
        ("app/db/session.py", True),
        ("app/models/__init__.py", True),
        ("app/models/user.py", True),
        ("app/models/meeting.py", True),
        ("app/models/stamp.py", True),
        ("app/api/v1/__init__.py", True),
        ("app/api/v1/stamps.py", True),
        ("app/api/v1/meetings.py", True),
        ("app/api/v1/validator.py", True),
        ("requirements.txt", True),
        ("Dockerfile", True),
        (".env.example", True),
        ("alembic.ini", True),
        ("alembic/env.py", True),
        ("generate_keys.py", True),
        ("setup.sh", True),
    ]

    print("Checking STAMP Protocol structure...")
    print("=" * 50)

    all_good = True
    for rel_path, required in required_files:
        abs_path = os.path.join(base_dir, rel_path)
        exists = os.path.exists(abs_path)

        status = "✓" if exists else "✗"
        requirement = "(required)" if required else "(optional)"

        print(f"{status} {rel_path} {requirement}")

        if required and not exists:
            all_good = False

    print("=" * 50)

    if all_good:
        print("✅ All required files present!")
        return True
    else:
        print("❌ Some required files are missing!")
        return False


def check_python_imports():
    """Check Python imports (basic syntax check)"""

    print("\nChecking Python imports...")
    print("=" * 50)

    # Add app directory to path
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

    modules_to_check = [
        "app.core.config",
        "app.core.crypto",
        "app.core.security",
        "app.db.base",
        "app.models.user",
        "app.models.meeting",
        "app.models.stamp",
    ]

    all_good = True
    for module_name in modules_to_check:
        try:
            __import__(module_name)
            print(f"✓ {module_name}")
        except ImportError as e:
            print(f"✗ {module_name}: {e}")
            all_good = False
        except SyntaxError as e:
            print(f"✗ {module_name}: Syntax error - {e}")
            all_good = False

    print("=" * 50)

    if all_good:
        print("✅ All Python imports check out (dependencies may need installation)")
        return True
    else:
        print("❌ Some imports failed")
        return False


if __name__ == "__main__":
    structure_ok = check_structure()
    imports_ok = check_python_imports()

    if structure_ok and imports_ok:
        print("\n✅ STAMP Protocol structure verification passed!")
        print("\nNext steps:")
        print("1. Run: cd stamp-protocol/backend && chmod +x setup.sh")
        print("2. Run: ./setup.sh")
        print("3. Update .env file with generated keys")
        print("4. Run: docker-compose up -d")
        print("5. Access API at: http://localhost:8000/api/v1/docs")
        sys.exit(0)
    else:
        print("\n❌ Verification failed!")
        sys.exit(1)

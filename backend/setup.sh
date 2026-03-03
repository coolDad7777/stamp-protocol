#!/bin/bash

# STAMP Protocol Setup Script

set -e

echo "Setting up STAMP Protocol..."

# Check for system dependencies
echo "Checking system dependencies..."

if command -v apt-get > /dev/null 2>&1; then
    echo "Detected Debian/Ubuntu based system"
    # Check for libpq-dev and python3-dev
    if ! dpkg -l | grep -q libpq-dev; then
        echo "Warning: libpq-dev is not installed. It's required for psycopg2."
        echo "You can install it with: sudo apt-get install libpq-dev python3-dev"
    fi
elif command -v yum > /dev/null 2>&1; then
    echo "Detected RHEL/Fedora based system"
    if ! rpm -q postgresql-devel > /dev/null 2>&1; then
        echo "Warning: postgresql-devel is not installed. It's required for psycopg2."
        echo "You can install it with: sudo yum install postgresql-devel python3-devel"
    fi
else
    echo "Note: Please ensure PostgreSQL development headers are installed for psycopg2"
fi

echo ""
echo "Note: If you encounter errors installing psycopg2, you may need to install"
echo "system dependencies (libpq-dev, python3-dev) or use Docker instead."
echo "Docker is the recommended way to run STAMP Protocol."
echo ""

# Create virtual environment
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip

# Install dependencies
echo "Installing dependencies..."
pip install -r requirements.txt

# Generate cryptographic keys
echo "Generating cryptographic keys..."
python generate_keys.py

echo ""
echo "Setup complete!"
echo ""
echo "Next steps:"
echo "1. Copy the generated keys to backend/.env"
echo "2. Update DATABASE_URL and REDIS_URL in backend/.env"
echo "3. Run database migrations: alembic upgrade head"
echo "4. Start the services: docker-compose up -d"
echo "5. Access API docs at: http://localhost:8000/api/v1/docs"
# STAMP Protocol

Secure Tracking & Anonymous Meeting Protocol — a cryptographic attendance verification system for recovery meetings (AA/NA) that provides proof of presence without surveillance.

## Features

- **Privacy-First**: Cryptographic proof of attendance without personal identification
- **Geographic Verification**: Uses geohashing to verify meeting location
- **Time-Bound Tokens**: Cryptographic stamps valid only during meeting times
- **Sponsor Verification**: Proof of attendance for sponsor verification
- **No Surveillance**: No tracking of individuals, only anonymous tokens

## Architecture

### Backend (FastAPI + PostgreSQL + Redis)
- RESTful API for meeting discovery and stamp generation
- Ed25519 cryptography for digital signatures
- AES-256-GCM for token encryption
- Geohash-based location verification
- JWT-based authentication for sponsors

### Core Components
- **Stamp Generation**: Creates time-bound, location-bound attendance tokens
- **Meeting Discovery**: Finds nearby meetings based on location and time
- **Sponsor Verification**: Allows sponsors to verify sponsee attendance
- **Token Validation**: Validates stamps without revealing identity

## Quick Start

1. Clone the repository:
   ```bash
   git clone <repository-url>
   cd stamp-protocol
   ```

2. Set up environment variables:
   ```bash
   cp backend/.env.example backend/.env
   # Edit backend/.env with your values
   ```

3. Start the services:
   ```bash
   docker-compose up -d
   ```

4. Access the API:
   - API Documentation: http://localhost:8000/docs
   - API Base URL: http://localhost:8000/api/v1

## API Endpoints

### Meetings
- `GET /api/v1/meetings/nearby`: Discover nearby meetings
- `GET /api/v1/meetings/{meeting_id}`: Get meeting details
- `POST /api/v1/meetings/{meeting_id}/check-in`: Check into a meeting
- `POST /api/v1/meetings/{meeting_id}/check-out`: Check out of a meeting

### Stamps
- `POST /api/v1/stamps/generate`: Generate a stamp token
- `POST /api/v1/stamps/validate`: Validate a stamp token
- `GET /api/v1/stamps/{stamp_id}`: Get stamp details

### Sponsor Verification
- `POST /api/v1/validator/verify`: Verify sponsee attendance
- `GET /api/v1/validator/history`: Get verification history

## Security Features

- **Ed25519 Digital Signatures**: For stamp authenticity
- **AES-256-GCM Encryption**: For token confidentiality
- **Time-Bound Validity**: Stamps expire after meeting ends
- **Geographic Bounds**: Stamps only valid at meeting location
- **JWT Authentication**: For sponsor access
- **Rate Limiting**: Prevents abuse

## Development

### Prerequisites
- Docker and Docker Compose
- Python 3.11+
- PostgreSQL 15+
- Redis 7+

### Running Tests
```bash
docker-compose exec backend pytest
```

### Database Migrations
```bash
docker-compose exec backend alembic upgrade head
```

## License

MIT License - See LICENSE file for details

## Contributing

Please read CONTRIBUTING.md for details on our code of conduct and the process for submitting pull requests.

## Privacy Notice

STAMP Protocol is designed with privacy as a core principle. The system:
- Does not store personal identifying information
- Does not track individuals between meetings
- Only provides cryptographic proof of attendance
- All data is encrypted and anonymized
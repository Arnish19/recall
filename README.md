# MeetingMind

Privacy-first, self-hosted AI meeting intelligence platform.

## Current Architecture Status

This is the development foundation for MeetingMind. The system is structured as follows:

- **Backend**: FastAPI application (`apps/api/`) providing REST API and health endpoint
- **Frontend**: Next.js web application (`apps/web/`) with Tailwind CSS and App Router
- **Database**: PostgreSQL with pgvector extension for semantic search
- **Cache/Broker**: Redis for broker and caching
- **Object Storage**: MinIO for recording storage
- **Orchestration**: Docker Compose for local development

All services are designed to run together via `docker compose up`.

## Prerequisites

- Docker and Docker Compose
- Python 3.11+
- Node.js 18+ and npm
- Approximately 4GB free disk space

## Local Development Setup

### 1. Clone the repository

```bash
git clone <repository-url>
cd MeetingMind
```

### 2. Start all services with Docker Compose

```bash
docker compose up -d
```

This starts the following services:

| Service | Port | URL |
|---------|------|-----|
| API | 8000 | http://localhost:8000 |
| Web | 3000 | http://localhost:3000 |
| PostgreSQL | 5434 | localhost:5434 |
| Redis | 6380 | localhost:6380 |
| MinIO API | 9000 | http://localhost:9000 |
| MinIO Console | 9001 | http://localhost:9001 |

### 3. Environment variables

Copy `.env.example` to `.env` and adjust as needed:

```bash
cp .env.example .env
```

Edit `.env` to configure connection strings and secrets. Note: `.env` is gitignored and should never be committed with real credentials.

### 4. Verify services are healthy

```bash
# API health check
curl http://localhost:8000/healthz
# Expected: {"status":"ok"}

# API docs
open http://localhost:8000/docs

# MinIO console
open http://localhost:9001
```

## Service URLs

- **API**: http://localhost:8000
- **API documentation**: http://localhost:8000/docs
- **API health**: http://localhost:8000/healthz
- **Web application**: http://localhost:3000
- **MinIO API**: http://localhost:9000
- **MinIO Console**: http://localhost:9001

## Testing

### Backend tests

```bash
cd apps/api
python3 -m pytest
```

### Frontend checks

```bash
cd apps/web
npx eslint .
npx tsc --noEmit
```

## Docker Compose Services

- **api**: FastAPI application with hot-reload support
- **web**: Next.js development server
- **postgres**: PostgreSQL 16
- **redis**: Redis 7 for broker and caching
- **minio**: MinIO object storage with API (9000) and console (9001)

Volumes:
- `pg_data`: Persistent PostgreSQL data
- `minio_data`: Persistent MinIO data

## Development

- API code: `apps/api/` - FastAPI with SQLAlchemy 2.x and Alembic
- Web code: `apps/web/` - Next.js with TypeScript, Tailwind CSS
- Migrations: `apps/api/infra/` - Alembic migration directory
- Environment: `.env.example` documents required variables
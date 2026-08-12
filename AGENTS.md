# MeetingMind - Development Contract

## 1. Project Purpose
Privacy-first, self-hosted AI meeting intelligence platform. Chrome extension captures meeting audio (initially Google Meet). Backend processes audio into speaker-aware transcripts. AI produces summaries, action items, and decisions. Web console provides meetings, recordings, transcripts, search, and cited answers across meeting history. All ingestion paths (upload/import, browser capture, future methods) should eventually share the same processing pipeline.

## 2. Core Engineering Principles
- Privacy-first and self-hosted by default.
- Never hardcode secrets. Never commit real .env files or credentials.
- Expensive AI/audio processing must be asynchronous.
- API routes should remain thin; business logic belongs in services.
- Database changes require Alembic migrations.
- AI providers must be replaceable through interfaces/abstractions.
- Do not assume Google Meet is the only ingestion source.
- Upload/import, browser capture, and future ingestion methods should eventually use the same processing pipeline.
- Prefer small, focused changes.
- Important behavior must have meaningful tests.
- If requirements conflict, ask before implementing.
- Architecture documentation is not permission to implement every planned feature.
- Do not hardcode an embedding dimension; it depends on the selected model.
- Do not lock authentication to JWT yet; authentication architecture will be finalized before implementation.
- Do not assume a specific Chrome audio format until capture is validated.
- Do not impose arbitrary file-size or line-count rules.
- Do not impose arbitrary test coverage percentages as hard requirements.

## 3. Technology Stack
**Frontend:** Next.js, TypeScript, Tailwind CSS, shadcn/ui, TanStack Query
**Backend:** Python, FastAPI, Pydantic, SQLAlchemy 2.x, Alembic
**Infrastructure:** PostgreSQL, pgvector, Redis, Celery, MinIO, Docker / Docker Compose
**Extension:** Chrome Manifest V3, TypeScript, React where useful
**AI:** Self-hostable/local speech-to-text, speaker diarization, configurable LLM provider, embedding model, RAG / semantic search

## 4. High-Level Architecture
Chrome extension -> audio capture -> backend processing pipeline -> storage (PostgreSQL/MinIO) -> web console API -> frontend display. Ingestion paths (extension, upload/import, browser capture) converge into a shared processing pipeline: audio -> STT -> speaker diarization -> LLM processing -> embeddings -> pgvector storage -> search/answers.

## 5. Planned Repository Structure
```
apps/
  api/       # FastAPI backend
  web/       # Next.js web console
  extension/ # Chrome extension
workers/     # Celery tasks / background processing
packages/    # Shared types, utilities
infrastructure/  # Docker, Docker Compose, configs
docs/        # Architecture docs, guides
```

Do not create these directories yet.

## 6. Backend Conventions
- FastAPI app in `apps/api/`.
- Pydantic models for request/response validation.
- SQLAlchemy 2.x models in a dedicated module.
- Alembic for database migrations.
- Dependency injection via FastAPI dependencies.
- Service layer for business logic; routes delegate to services.
- Celery for background tasks (audio processing, AI calls).
- Redis as Celery broker and result backend.

## 7. Frontend Conventions
- Next.js app router.
- TypeScript throughout.
- Tailwind CSS for styling.
- shadcn/ui components.
- TanStack Query for data fetching and caching.
- React components for UI; keep components thin, move logic to custom hooks or services.

## 8. Database and Migration Rules
- All schema changes must be accompanied by an Alembic migration file.
- Migrations stored in `infra/Alembic/` or equivalent.
- Do not modify existing migration files to "fix" prior mistakes; create new migrations instead.
- pgvector column type must be specified in migrations.
- Keep migrations reversible (downward compatible where practical).

## 9. Background Processing Rules
- Audio ingestion, STT, diarization, LLM calls, and embedding generation must be asynchronous via Celery.
- Task results stored in Redis; failures must not block the API route (return accepted/processing status).
- Workers should be configured in `workers/`; startup script included in docs.
- Use `author_id` or similar to trace which user/origin requested a background task.

## 10. AI Provider Abstraction
- Define a provider interface (protocol/ABC) for LLM embeddings.
- Concrete implementations (OpenAI, Anthropic, local models) plugged in via config.
- Do not hardcode model names, endpoints, or credentials in source.
- Provider selection via environment variables.
- AI calls must be rate-limited and error-handled gracefully.

## 11. Audio Processing Architecture
- Extension captures audio as MediaRecorder chunks; format validated before upload.
- Backend receives WAV/MP3/WEBM; convert to consistent format before STT.
- STT via self-hosted Whisper (OpenAI API as fallback).
- Speaker diarization via pyannote or similar; results stored with transcript.
- Audio files stored in MinIO; paths referenced from PostgreSQL.
- Do not assume a specific Chrome audio format until capture is validated.

## 12. API Conventions
- RESTful routes under `/api/`.
- Request/response models defined with Pydantic.
- Error responses follow `{error: string, details?: any}` shape.
- Pagination uses `page` and `per_page` query params.
- Filtering and sorting via query parameters with explicit allowed fields.
- Public docs at `/docs` (Swagger); keep routes thin, delegate to services.

## 13. Testing Requirements
- Unit tests for models, services, and utilities.
- Integration tests for API routes (supertest or httpx).
- Mock AI providers in tests; do not require real LLM calls.
- Audio processing tests use fixtures/recordings, not live capture.
- CI runs test suite on every PR.
- Meaningful test names; test behavior, not implementation details.

## 14. Security and Privacy
- No real PII stored in logs; redact names, emails, meeting IDs.
- CSP and security headers configured for Next.js and FastAPI.
- MinIO access controlled; no public buckets by default.
- Environment variables for all secrets; never hardcode.
- Content security: validate uploaded file types and sizes.
- GDPR-friendly: ability to redact/delete user data on request.

## 15. Environment and Secrets
- All secrets via environment variables (DATABASE_URL, REDIS_URL, etc.).
- `.env` files listed in `.gitignore`; never commit real `.env`.
- Docker Compose sets defaults; overrides via env files.
- `docker-compose.yml` includes services: db, redis, minio, api, web, extension-build.
- Secrets rotation plan documented; no hardcoded keys.

## 16. Docker/Development Conventions
- `docker-compose up -d` starts all services.
- Local development: run API on port 8000, web on 3000, extension loaded via DevTools.
- Hot-reloading where possible; Docker sync for local edits.
- Scripts in `scripts/` for common tasks (db reset, migrate, etc.).
- Use `TBD` for commands not yet established; do not invent commands.

## 17. Git/GitHub Workflow
- `main` branch is production-ready; feature branches off `main`.
- PRs must pass CI (lint, typecheck, tests) before merge.
- Conventional commits recommended: `feat:`, `fix:`, `docs:`, `refactor:`.
- Squash merge or rebase; keep history clean.
- Tag releases from `main`; no direct commits to `main`.

## 18. AI Coding Agent Rules
- Follow the conventions in this file as binding.
- Do not assume features are implemented; verify before referencing.
- If a requirement is ambiguous, ask before proceeding.
- Prefer reading existing code over guessing patterns.
- Do not add dependencies without justification; check `package.json` and `requirements.txt` first.
- Make major architectural decisions only after discussion; do not silently reshape the stack.
- AI providers must be replaceable through interfaces/abstractions; do not tie code to a single provider.
- Do not hardcode embedding dimensions; query the model config or metadata.
- Authentication architecture will be finalized before implementation; do not lock to JWT yet.
- Do not assume Google Meet is the only ingestion source.
- Upload/import and browser capture should eventually share the same pipeline.
- Background processing for expensive AI/audio must be async; do not block requests.
- Database changes require Alembic migrations; do not alter schemas manually.
- Tests must be meaningful; coverage percentage is a guide, not a hard rule.
- If requirements conflict, ask before implementing.
- Architecture documentation is not permission to implement every planned feature.
- Do not hardcode an embedding dimension; it depends on the selected model.
- Do not lock authentication to JWT yet.
- Do not assume a specific Chrome audio format until capture is validated.
- Do not impose arbitrary file-size or line-count rules.
- Do not impose arbitrary test coverage percentages.

## 19. Required Checks (CI)
- `ruff` (Python lint)
- `pylint` or `ruff` for Python code
- `eslint` + `prettier` (frontend lint)
- `typecheck` (myPy for Python, TypeScript check for frontend)
- `pytest` test suite
- `docker compose config` validation
- Lint/typecheck must pass before PR merge; tests must pass.
# MeetingMind Architecture Document

This document defines the high-level system architecture for MeetingMind, a privacy-first,
self-hosted AI meeting intelligence platform. It distinguishes architectural decisions from
open questions and avoids hardcoded implementation details.

---

## 1. Overview

**MeetingMind** is a privacy-first, self-hosted AI meeting intelligence platform that captures
meeting audio, transcribes it, identifies speakers, and produces summaries, action items, and
decisions. Users can perform semantic search across meeting history with cited answers.

**Problem it solves:** Distributed teams lose track of meeting outcomes. MeetingMind captures
audio, makes it searchable, and surfaces key information so participants can focus on the
conversation rather than note-taking.

**Privacy/self-hosting philosophy:** All data resides on the user's infrastructure. No data
flows to third-party services by default. AI provider selection is configurable and replaceable.

**MVP versus future scope:** The MVP completes one full loop: upload → processing → search.
Real-time Google Meet capture, live streaming, multi-user collaboration, and enterprise features
are planned for later phases.

---

## 2. Product Goals

- Provide speaker-aware transcripts from meeting recordings
- Generate AI-powered summaries, action items, and decisions
- Enable semantic search across meeting history with citations
- Store data on user-controlled infrastructure (PostgreSQL + MinIO)
- Support multiple ingestion sources converging on one pipeline
- Maintain privacy through self-hosting

---

## 3. Non-Goals for MVP

The MVP does NOT initially include:

- Real-time Google Meet transcription
- Live streaming transcription
- Advanced multi-user collaboration
- Enterprise SSO
- Complex organizational RBAC
- Mobile applications
- Browser-based real-time audio capture

These capabilities can be future phases.

---

## 4. System Architecture

```mermaid
flowchart TB
    direction LR

    subgraph Ingestion
        CX[Chrome Extension]
        UL[Recording Upload]
        WC[Web Capture]
    end

    subgraph API
        FA[FastAPI]
    end

    subgraph Storage
        MS[MinIO]
        PS[PostgreSQL]
    end

    subgraph Processing
        RL[Redis]
        CW[Celery Worker]
    end

    subgraph AIiface
        direction TB
        ASR_Int[ASRProvider Interface]
        DIAR_Int[DiarizationProvider Interface]
        LLM_Int[LLMProvider Interface]
        EMBD_Int[EmbeddingProvider Interface]
    end

    subgraph AI
        ASR[ASR Provider]
        DIAR[Diarization Provider]
        LLM[LLM Provider]
        EMBD[Embedding Provider]
    end

    subgraph Data
        PS[PostgreSQL]
    end
    %% pgvector is a PostgreSQL extension, not a separate storage system
    PS -->|pgvector| DB[Vector store]

    CX -->|audio chunks| FA
    UL -->|recording| FA
    WC -->|audio| FA
    FA -->|metadata, recording_ref| PS
    FA -->|recordings| MS
    FA -->|tasks| RL
    RL -->|dispatch| CW
    CW -->|via interfaces| ASR_Int
    CW -->|via interfaces| DIAR_Int
    CW -->|via interfaces| LLM_Int
    CW -->|via interfaces| EMBD_Int
    ASR -->|transcript| PS
    DIAR -->|speaker labels| PS
    LLM -->|summaries/actions/dec| PS
    EMBD -->|embeddings| DB
    DB -->|semantic search, queries| PS
    PS -->|answers, citations| FA
    FA -->|API responses| WebConsole[Web Console]
    WebConsole -->|UI| User

    style FA fill:#e3f2fd,stroke:#1976d2,stroke-width:2px
    style PS fill:#e8f5e9,stroke:#388e3c,stroke-width:2px
    style MS fill:#fff3e0,stroke:#f57c00,stroke-width:2px
    style CW fill:#ffebee,stroke:#c62828,stroke-width:2px
```

---

## 5. Core Components

| Component | Responsibility | Data Handled | Why It Exists |
|-----------|---------------|--------------|--------------|
| **Web application** (Next.js) | Dashboard, meeting browser, search, settings | UI state, user preferences, meeting lists | User-facing console for accessing meeting intelligence |
| **FastAPI backend** | API layer, request validation, orchestration | Meeting metadata, transcript references, AI results | Thin API layer; business logic in services; dependency injection |
| **PostgreSQL** | Metadata, structured data, transcripts, AI results, embeddings | Meeting records, participant data, summaries, action items, decisions, embeddings | Relational data with the **pgvector extension** for semantic search; ACID guarantees |
| **pgvector** | Vector similarity search (PostgreSQL extension) | Embedding vectors | Enables semantic search across meetings via PostgreSQL |
| **Redis** | Celery broker, result backend, caching | Task queue, job status, results metadata | Decouples API from background processing; stores task results |
| **Celery workers** | Execute expensive tasks asynchronously | Audio processing, AI calls, embedding generation | Moves STT, diarization, LLM, embedding off the critical request path |
| **MinIO** | Object storage for recordings and audio | WAV/MP3/WEBM files, audio chunks, generated artifacts | Large binary storage; S3-compatible; keeps PostgreSQL lean |
| **Chrome extension** | Audio capture from Google Meet | None (capture only); sends to backend | MVP: recording/upload path; future: real-time capture |
| **AI provider layer** | Configurable LLM/STT/diarization backends | Model-specific inputs/outputs | Abstracts ASR, diarization, LLM, and embedding providers; local or external |

---

## 6. Meeting Lifecycle

```mermaid
stateDiagram-v2
    [*] --> CREATED
    CREATED --> UPLOADING
    UPLOADING --> UPLOADED
    UPLOADED --> QUEUED
    QUEUED --> PROCESSING
    PROCESSING --> COMPLETED
    PROCESSING --> FAILED
    FAILED --> RETRYING
    RETRYING --> PROCESSING
    COMPLETED --> REPROCESSING --> COMPLETED

    note right of CREATED
        Initial state after upload record creation
    end
    note right of UPLOADING
        Recording is being uploaded or imported
    end
    note right of UPLOADED
        Recording received and stored in MinIO
    end
    note right of QUEUED
        Waiting for Celery worker to pick up
    end
    note right of PROCESSING
        ASR, diarization, LLM running
    end
    note right of FAILED
        Permanent error; requires manual intervention
    end
    note right of REPROCESSING
        User-initiated re-run (e.g., after fixing diarization)
    end
```

**Why explicit lifecycle states matter:**
- Auditable state transitions for debugging
- Clear signals for retry logic and alerting
- Prevents duplicate processing
- Supports re-processing after fixes

## 6.2 MeetingProcessingJob

The **MeetingProcessingJob** is the conceptual unit that tracks the overall processing state
of a meeting recording. It is distinct from individual Celery tasks (ASR, diarization, LLM,
embedding) but aggregates their status.

**Attributes:**
- `status` – one of: QUEUED, PROCESSING, COMPLETED, FAILED
- `current_step` – the step currently being executed (e.g., ASR, DIAR, SUMMARY, EMBED)
- `progress` – optional percentage or step-level granularity (e.g., "ASR 73% complete")
- `retry_attempts` – count of retry attempts for the current or most recent step
- `error_information` – structured error type and message if a step failed permanently

**Behavior:**
- When a meeting enters the PROCESSING lifecycle state, a MeetingProcessingJob is created
  in PostgreSQL with initial status QUEUED.
- As each Celery task completes, the job updates its `current_step`, `progress`, and `status`.
- If a task exceeds the maximum retry attempts, the job transitions to FAILED with
  `error_information` populated.
- Re-processing (e.g., after fixing diarization) creates a new job instance or resets
  the existing job's counters, depending on the configured strategy.

This job model provides a single source of truth for meeting processing status, enabling
the web console to display real-time progress and enabling alerting on repeated failures.

**Note on RECORDING state:** The RECORDING state is a future/live-capture concept (real-time Google Meet streaming). For the MVP, the lifecycle begins at CREATED after the upload/import record is created, passes through UPLOADING/UPLOADED, and does not require a mandatory RECORDING state.

---

## 7. Audio Ingestion Architecture

```mermaid
flowchart LR
    direction LR

    subgraph Sources
        GS[Google Meet via Extension]
        RU[Recording Upload]
        WC[Web Capture]
    end

    IS[Audio Ingestion Service] -->|validated audio metadata| FA

    GS --> IS
    RU --> IS
    WC --> IS

    IS -->|audio reference + format note| MS[MinIO]
    IS -->|metadata (meeting_id, format, duration)| PS[PostgreSQL]

    style IS fill:#e3f2fd,stroke:#1976d2,stroke-width:2px
    style MS fill:#fff3e0,stroke:#f57c00,stroke-width:2px
    style PS fill:#e8f5e9,stroke:#388e3c,stroke-width:2px
```

**Common ingestion abstraction:** All sources (Chrome extension, recording upload, web capture) feed an **Audio Ingestion Service** that validates format, stores the recording object in MinIO, and persistently records metadata (meeting ID, format, duration, storage path) in PostgreSQL. The service does not presume a specific browser audio format until capture is validated.

**Downstream convergence:** Regardless of source, all audio enters the same processing pipeline: the Celery worker reads the audio from MinIO, performs format normalization (producing the internal format required by the selected processing pipeline), then proceeds through voice activity detection, STT, diarization, and transcript assembly.

**PostgreSQL stores:** recording reference, format, duration, storage path, and ingestion state. **MinIO stores:** the actual recording file and any audio chunks. Large audio binaries are not embedded in PostgreSQL.

---

## 8. Audio Processing Pipeline

1. **Validation** – Verify uploaded file type and size; reject unsupported formats
2. **Normalization** – Convert to the internal format required by the selected processing
   pipeline (e.g., mono, sample rate consistent with the ASR model). The exact format
   is determined by the configured ASR provider and is not hardcoded architecturally.
3. **Voice activity detection** – Optional pre-filter to remove silence
4. **Speech-to-text** – ASR via configured provider (local Whisper or external API)
5. **Speaker diarization** – Identify "who spoke when" via pyannote or similar
6. **Transcript assembly** – Combine ASR output with diarization into speaker-aware transcript

**Chunking for long recordings:** Recordings longer than a configurable threshold are split
into manageable chunks (e.g., 10–30 minute segments). Each chunk undergoes the full pipeline,
and results are stitched together by meeting ID and timestamps.

**Retryability:** Each processing step is a separate Celery task. If a step fails, it can be
retried independently without re-processing completed steps.

---

## 9. AI Intelligence Pipeline

The transcript is fed to AI providers configured via environment variables.

### Provider Abstractions

| Provider | Interface | Local Implementation | External Implementation |
|----------|-----------|----------------------|------------------------|
| **ASRProvider** | `transcribe(audio_chunk) → text` | Self-hosted Whisper model | OpenAI Whisper API, AssemblyAI |
| **DiarizationProvider** | `diarize(audio) → speaker_labels` | Pyannote with local model | Speaker diarization service |
| **LLMProvider** | `generate(prompt, context) → text` | Ollama, local model | OpenAI GPT-4, Anthropic Claude |
| **EmbeddingProvider** | `embed(text) → vector[float]` | Sentence-transformers local model | OpenAI embeddings, Cohere |

**Provider replaceability:** Concrete implementations are plugged in via config. The API code
depends only on the interface/abc, not on specific model names or endpoints.

### AI Provider Integration

```mermaid
flowchart TB
    direction TB

    CW[Celery Worker] -->|dispatch| PS[Processing Services]
    PS -->|via| ASR_Int[ASRProvider Interface]
    PS -->|via| DIAR_Int[DiarizationProvider Interface]
    PS -->|via| LLM_Int[LLMProvider Interface]
    PS -->|via| EMBD_Int[EmbeddingProvider Interface]

    ASR_Int -->|Local ASR| ASR_L[Self-hosted Whisper]
    ASR_Int -->|External ASR| ASR_X[OpenAI Whisper API, AssemblyAI]

    DIAR_Int -->|Local diarization| DIAR_L[Pyannote local model]
    DIAR_Int -->|External diarization| DIAR_X[Diarization service]

    LLM_Int -->|Local LLM| LLM_L[Ollama, local model]
    LLM_Int -->|External LLM| LLM_X[OpenAI GPT-4, Anthropic Claude]

    EMBD_Int -->|Local embeddings| EMBD_L[Sentence-transformers]
    EMBD_Int -->|External embeddings| EMBD_X[OpenAI embeddings, Cohere]

    style CW fill:#ffebee,stroke:#c62828,stroke-width:2px
    style PS fill:#fff3e0,stroke:#f57c00,stroke-width:2px
    style ASR_Int fill:#e3f2fd,stroke:#1976d2,stroke-width:2px
    style DIAR_Int fill:#e3f2fd,stroke:#1976d2,stroke-width:2px
    style LLM_Int fill:#e3f2fd,stroke:#1976d2,stroke-width:2px
    style EMBD_Int fill:#e3f2fd,stroke:#1976d2,stroke-width:2px
```

## 10. Knowledge / RAG Architecture

```mermaid
flowchart LR
    direction TB

    TS[Transcript Segment] -->|chunk| CH[Chunks]
    CH -->|embed| EM[Embedding Vector]
    EM -->|store| DB[(PostgreSQL)]
    DB -->|pgvector similarity search| RET[Retrieval]
    RET -->|context| LLM[LLM]
    LLM -->|answer + citations| User

    style CH fill:#bbdefb,stroke:#1976d2,stroke-width:1px,stroke-dasharray: 5 5
    style EM fill:#90caf9,stroke:#1976d2,stroke-width:1px,stroke-dasharray: 5 5
```

**Transcript segment metadata required:**
- `meeting_id` – links segment to its source meeting
- `timestamp` – start time of the segment in the recording
- `speaker` – identified speaker label
- `segment_id` – unique identifier within the meeting
- `text` – the transcript text

**Why metadata matters:** Citations must reference the meeting, speaker, and timestamp so
users can verify the answer against the original recording. Without structured metadata, RAG
cannot produce meaningful citations.

**Metadata filtering:** During semantic retrieval, metadata filters (meeting ID, speaker,
timestamp range) can narrow the search scope. This is an optimization supported by the
pgvector and PostgreSQL query layer, but is not an MVP requirement; the MVP performs
unrestricted similarity search across all segments.

**Optional future reranking:** After initial similarity retrieval, reranking models can reorder
results based on relevance, recency, or other factors. This is a planned enhancement beyond
the MVP, which uses simple similarity ranking.

**Do not hardcode embedding dimension:** The dimension depends on the selected embedding model
and is read from model metadata or configuration.

---

## 11. Citation Architecture

Search answers reference four levels of provenance:

| Level | Example |
|-------|---------|
| **Meeting** | "Based on meeting 2024-01-15 Engineering Sync" |
| **Transcript segment** | "In segment 3 of the transcript..." |
| **Speaker** | "As John noted..." |
| **Timestamp** | "At 15:32..." |

**Conceptual example:**
> **Answer:** The decision was to upgrade the API version.
> **Citation:** Meeting "2024-01-15 Engineering Sync", speaker "Alice", timestamp "15:32".

The backend constructs the citation by querying PostgreSQL for the meeting record, the
relevant transcript segment, the speaker label, and the segment's start timestamp.

---

## 12. Data Architecture

```mermaid
erDiagram
    USER ||--|{ MEETING : "owns"
    MEETING ||--|{ RECORDING : "has"
    MEETING ||--|{ TRANSCRIPT_SEGMENT : "contains"
    MEETING ||--|{ SUMMARY : "has"
    MEETING ||--|{ ACTION_ITEM : "generates"
    MEETING ||--|{ DECISION : "records"
    MEETING ||--|{ PROCESSING_JOB : "triggers"
    PARTICIPANT ||--|{ SPEAKER : "is"
    SPEAKER ||--|{ TRANSCRIPT_SEGMENT : "labels"
    RECORDING ||--|{ PROCESSING_JOB : "processes"

    USER {
        int id
        string email
        string name
    }

    MEETING {
        int id
        uuid meeting_id
        date created_at
        string status
        uuid recording_id
    }

    RECORDING {
        int id
        uuid recording_id
        string path MinIO
        date uploaded_at
        string format
    }

    SPEAKER {
        int id
        string label
    }

    PARTICIPANT {
        int id
        int meeting_id
        int user_id
        string name
    }

    TRANSCRIPT_SEGMENT {
        int id
        uuid segment_id
        int meeting_id
        int speaker_id
        float start_timestamp
        float end_timestamp
        text content
    }

    SUMMARY {
        int id
        int meeting_id
        text content
    }

    ACTION_ITEM {
        int id
        int meeting_id
        text content
        string status
    }

    DECISION {
        int id
        int meeting_id
        text content
    }

    PROCESSING_JOB {
        int id
        string type ASR/DIAR/LLM/EMBED
        string status
        date started_at
        date completed_at
        int meeting_id
    }
```

---

## 13. Storage Architecture

**PostgreSQL** stores:
- Metadata (meetings, recordings, participants, speakers)
- Structured application data (summaries, action items, decisions)
- Transcript text (via transcript_segments table)
- AI-generated results (summaries, action items, decisions)
- Embedding vectors (via pgvector extension – PostgreSQL's vector type, stored within the database alongside metadata)

**MinIO** stores:
- Raw recordings (uploaded files)
- Audio chunks processed during STT
- Generated binary artifacts

**Why large binaries are not in PostgreSQL:** Audio recordings can be hundreds of MB to GBs.
Storing them as BYTEA would bloat the database, degrade backup performance, and increase
costs. MinIO provides S3-compatible object storage that is purpose-built for large files.

pgvector is a PostgreSQL extension that stores embedding vectors within PostgreSQL itself;
the vector data is lightweight (a few hundred to a few thousand floats per segment) and
does not cause the bloat associated with storing large audio files.

---

## 14. Background Processing Architecture

```mermaid
flowchart TB
    direction LR

    API[FastAPI] -->|HTTP request| Redis[(Redis)]
    Redis -->|Celery task dispatch| CW[Celery Worker]
    CW -->|execute| STT[ASR Task]
    CW -->|execute| DIA[Diarization Task]
    CW -->|execute| LLM[LLM Generation Task]
    CW -->|execute| EMB[Embedding Task]

    style API fill:#e3f2fd,stroke:#1976d2,stroke-width:2px
    style Redis fill:#fff3e0,stroke:#f57c00,stroke-width:2px
    style CW fill:#ffebee,stroke:#c62828,stroke-width:2px
```

**Why expensive processing should not happen inside HTTP requests:**
- Latency: STT, diarization, and LLM calls can take seconds to minutes
- Timeouts: HTTP frameworks have request time limits
- Resource contention: AI models consume CPU/GPU; blocking the worker pool
- Failure handling: Background tasks can retry; HTTP requests cannot easily retry partial work

**Task boundaries:**
- ASR task: receives audio path, returns transcript text
- Diarization task: receives audio path, returns speaker labels per segment
- LLM generation task: receives transcript, returns summary/actions/decisions
- Embedding task: receives chunk text, returns embedding vector

**Retryability:** Each task can be retried independently via Celery's retry mechanism. Failed
tasks are stored in Redis; manual re-trigger is available via the web console.

---

## 15. Web Application Architecture

The future web console (Next.js app router) will provide:

- **Dashboard:** Overview of all meetings, status badges, recent activity
- **Meetings list:** Paginated table with search, filter by status, date
- **Meeting detail page:** Topics panel showing summary, action items, decisions
- **Transcript page:** Speaker-aware transcript with timestamps, search within meeting
- **Summary page:** Full AI-generated summary with speaker attribution
- **Action items page:** List of action items with owners (if identified) and due dates
- **Decisions page:** Recorded decisions with context and timestamps
- **Search page:** Semantic search across all meetings with cited answers
- **Settings page:** AI provider configuration, ingestion options, retention policies

UI details are not implemented yet; this section defines the conceptual feature set.

---

## 16. Chrome Extension Architecture

```mermaid
flowchart LR
    direction LR

    GM[Google Meet] -->|audio stream| CE[Chrome Extension]
    CE -->|audio chunks| BE[Backend API]
    BE -->|ingestion| Processing Pipeline
```

**MVP:**
- Recording/upload path: user initiates capture or upload from extension UI;
- audio chunks sent to FastAPI backend; processing begins asynchronously
- Extension does NOT perform real-time transcription in MVP

**Future:**
- Real-time capture: extension streams audio to backend as it's captured
- Live transcription: extension receives interim transcript tokens
- Streaming protocol: defined once real-time capture is validated

**Do not assume the exact browser audio implementation yet:** Capture format, container,
and codec are validated before the backend handles them. The extension currently supports
the upload/import path for the MVP.

---

## 17. Security and Privacy Architecture

| Area | Approach |
|------|----------|
| **Self-hosting** | All data on user infrastructure; no third-party by default |
| **User-owned data** | Users control their recordings, transcripts, and AI provider choices |
| **Secrets** | All via environment variables; never hardcode in source |
| **Authentication** | Future implementation decision; not locked to JWT yet |
| **Authorization** | Per-user/meeting access controls; defined after authentication |
| **Private recordings** | Stored in MinIO with user-controlled access |
| **Private transcripts** | Stored in PostgreSQL; access limited to meeting owner/participants |
| **Encryption considerations** | At-rest encryption via PostgreSQL/MinIO features; in-transit via TLS |
| **Retention policies** | Configurable; user can delete recordings and associated data |
| **External AI provider consent** | Explicit opt-in when using external providers (OpenAI, Anthropic, etc.); local models have no external data leakage |

---

## 18. Local Development Architecture

The planned Docker Compose environment includes six services:

- **db** – PostgreSQL (with pgvector extension for vector search)
- **redis** – Redis for Celery broker and result backend
- **minio** – MinIO for object storage
- **api** – FastAPI application
- **web** – Next.js development server
- **worker** – Celery worker for background processing

Services communicate via Docker networks; volumes persist data between runs. Local dev
uses `docker-compose up -d` to start all services; individual services can be run directly
for rapid iteration (e.g., `uvicorn app.main:app` for the API).

*Docker Compose file not created yet; this section defines the intended composition.*

---

## 19. Deployment Direction

MeetingMind is designed for **self-hosted deployment** on user-controlled infrastructure.
Typical deployment models:

- **Docker Compose** – Single-host development or small deployment; all services in one file
- **Kubernetes** – Production multi-host deployment; each component as a Deployment/StatefulSet
- **System services** – PostgreSQL, Redis, MinIO running as system services; API and worker
  as systemd services pointing at the services

The API and worker scale horizontally; multiple worker instances consume from the same Redis
queue. MinIO scales as a distributed cluster if needed. PostgreSQL may be replaced with a
managed service in some deployments, but the pgvector extension and schema must remain compatible.

---

## 20. Architectural Decisions and Open Questions

### DECIDED

- **MeetingMind name** – approved
- **MVP scope** – upload/import → processing → search loop
- **Local-first/provider-configurable AI** – all AI providers configurable via environment
- **PostgreSQL + pgvector** – vector storage and semantic search (pgvector is a PostgreSQL extension)
- **Redis + Celery** – background task broker and result backend
- **MinIO** – object storage for recordings and audio
- **FastAPI** – backend API framework
- **Next.js** – web frontend framework
- **Chrome extension** – Chrome Manifest V3 extension
- **Asynchronous processing** – all expensive ops via Celery workers
- **Unified ingestion pipeline** – all sources converge on same downstream processing

### OPEN QUESTIONS

- **Exact ASR model** – local Whisper variant or external API; to be selected
- **Exact diarization implementation** – pyannote version, model, or alternative
- **Exact LLM provider(s)** – open-source local model or external API; configurable
- **Exact embedding model** – sentence-transformers variant or external provider; dimension not hardcoded
- **Authentication architecture** – method, provider, flow; not yet finalized
- **Exact Chrome audio capture mechanism** – format, codec, container; validate before assuming
- **Real-time streaming protocol** – once real-time capture is a phase
- **Production deployment topology** – Kubernetes vs. Docker Compose vs. hybrid

---

## 21. Future Evolution

```mermaid
flowchart TD
    direction TB

    MVP -->|Recording upload| MVP
    MVP -->|Google Meet capture| GC
    GC -->|Real-time capture| RTC
    RTC -->|Live transcription| LT
    LT -->|Advanced collaboration| AC
    AC -->|More ingestion sources| IS

    style MVP fill:#e3f2fd,stroke:#1976d2,stroke-width:2px
    style GC fill:#bbdefb,stroke:#1976d2,stroke-width:1px,stroke-dasharray: 5 5
    style RTC fill:#a5d8a7,stroke:#388e3c,stroke-width:2px
    style LT fill:#c8e6c9,stroke:#388e3c,stroke-width:2px
    style AC fill:#ffecb3,stroke:#f57c00,stroke-width:2px
    style IS fill:#ffe0b2,stroke:#f57c00,stroke-width:2px
```

**Progression:**
1. **MVP** – upload/import recordings, full processing pipeline, semantic search
2. **Google Meet recording capture** – extension captures audio from recorded meetings
3. **Real-time capture** – extension streams audio from live meetings
4. **Live transcription** – real-time transcript display in extension/web console
5. **Advanced collaboration** – multi-user, shared meetings, comments, editing
6. **More ingestion sources** – uploaded Zoom recordings, phone-in audio, API imports

Each phase builds on the unified pipeline; no phase requires rewriting prior integration.

---
# Cenes Python AI Service
Reviewable backend implementation, Python 3.12 / FastAPI. No mobile changes. OpenAI Responses API and OpenAI embeddings via HTTPX; bounded tool loop rather than LangGraph, raw psycopg rather than SQLAlchemy. Model is configurable.

## Local smoke test (no paid accounts)
```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest
cp .env.example .env
python -m pytest -q
uvicorn app.main:app --port 8088
```
Open http://localhost:8088/docs and authorize with `local-demo` (Swagger adds Bearer). Or:
```sh
curl -H 'Authorization: Bearer local-demo' -H 'Content-Type: application/json' -d '{"message":"What is my schedule?","timezone":"Asia/Kolkata"}' http://localhost:8088/api/v1/ai/chat
```
Mock mode returns canned text and empty upstream data; does not simulate model reasoning. Never enable mock mode on a shared or deployed environment. For local PostgreSQL use `docker compose up --build` after copying .env. The migration runs on first DB initialization only.

## Live setup
Set MOCK_MODE=false, OPENAI_MODEL (default gpt-4.1-mini; verify project access), OPENAI_API_KEY, DATABASE_URL (TLS required on AWS), JWT_ISSUER, JWT_AUDIENCE if issued, JWKS_URL. Verify token issuer and audience against Auth Service; do not use refresh tokens. Configure upstream URLs for actual ECS service aliases. Apply migrations/001.sql to a dedicated AI database with a migration role; grant runtime role only table access. Use Secrets Manager ECS secret injection, not committed .env. Do not send production personal data to external providers until client approves privacy/retention arrangements.

## API
All POST routes use existing Cenes bearer access token. `/api/v1/ai/chat` accepts message, optional event_id, timezone (IANA). Returns answer, optional draft (guest names require user resolution), sources and provider token usage. `/chat/stream` sends SSE processing and final result, not token-by-token. `/search` returns authorized current event details for indexed candidates. `/index/refresh` indexes user's visible non-private events (bounded pagination); unchanged content skipped. Draft never writes to Java; app should prefill form, resolve guest IDs and confirm via existing invitation preview. No persistent chat sessions yet. Chat summary is limited to latest 30 messages; historical chat RAG is not implemented. Availability checks only verified friends/self, not arbitrary IDs. Live event authorization is checked again before sending retrieved content to model. Search uses exact vector ranking plus PostgreSQL keyword search and reciprocal rank fusion. No reranker model. Data minimization and authorization of upstream APIs must be validated before deployment.

## Kafka
`python -m app.worker` runs separate invalidation consumer. Proposed topic `cenes.ai.event.invalidate.v1` with JSON `{ "eventId": "UUID" }`. Java producer not included: publish after event edits/deletes and membership/visibility changes. Worker deletes cached event documents for all users, commits after DB transaction; reindex via authenticated refresh. No privileged background ingestion, retry/DLT or automatic re-embedding yet. Add retention/purge job and reliable producer before production. Index stores per-user text and vectors; revoke access immediately through upstream checks, purge copies via invalidation. Do not index MeTime/private events. Verify Java event read permissions and friend response schema in staging.

## Budget
Database serializes conservative reservations globally; default 2M reserved tokens/month, 20 requests/day/user. Chat reserves 250k, refresh 1M, search 5k; this intentionally allows very few calls until tuned. Not actual billing or a guaranteed monetary cap; no refunds, provider usage reconciliation or admin dashboard. Configure provider spend limits too. Tool outputs bounded; refresh max 250 events. Set max_pages and limits conservatively. No Redis required initially.

## AWS deployment prerequisites (not provisioned)
- ECR `cenes-staging-ai-service`; ECS task `cenes-staging-ai-task`, container `ai-service`, port 8088, service `cenes-staging-ai-service`, existing cluster `cenes-staging-cluster`, us-west-1. Start with 0.5 vCPU/1GB and load test. Separate worker task optional until Kafka producer exists.
- Create dedicated AI database, verify pgvector availability, apply SQL migration. Secret `cenes/staging/ai/config` with individual env keys. Configure task execution IAM, logs, private subnet, NAT HTTPS, SG ingress 8088 from gateway and upstream SG access, RDS and Kafka if worker enabled. Configure Service Connect client access to upstream services. Gateway `/api/v1/ai/**` route; `/actuator/health` internal health check. Health is liveness only; verify real API readiness separately. Restrict public access to Swagger in production.
- GitHub environment Stage, branch master, repository variable AWS_DEPLOY_ROLE_ARN; OIDC role must allow ECR push and ECS deployment. Workflow assumes existing task and service; it does not provision them. Disable automatic deploy until infrastructure ready.

## Verification status
Seven local mock/unit tests pass. Python syntax checked. No live OpenAI, PostgreSQL, Kafka, AWS or Java integration tests run. API paths were checked against supplied Event, Availability, Calendar and Chat archives; actual deployed contracts may differ. Review JWT claims, friend DTO and privacy checks with current Java sources. No claim of production readiness. No LangGraph/LangChain dependency: bounded tool orchestration implemented directly for clarity. Add persistent conversation, chat indexing, token streaming, integration tests and reliable Kafka reindex before full production rollout.

## LangChain / LangGraph staging upgrade
Uses ChatOpenAI, OpenAIEmbeddings, LangChain Document and a bounded LangGraph model/tool workflow. Existing SQL hybrid retrieval (RRF) and per-user authorization remain intact. Index refresh is authenticated and on demand; the existing Kafka worker invalidates records only and is not started by the web container. No privileged background indexing, MCP transport, persistent conversation checkpoints, credit wallet, or write actions are implemented in this revision. SSE emits status and final result, not token deltas. Existing conservative token reservations remain; tune only after measuring usage. Mock tests do not exercise live model or graph dependencies.

Stage workflow deploys updates to an already bootstrapped ECS service/task. Run migrations and initial infrastructure setup per deploy/DEPLOY.md first; verify service discovery and JWT settings. Configure Stage variable AWS_DEPLOY_ROLE_ARN and repository OIDC trust for environment Stage. Never commit API keys.

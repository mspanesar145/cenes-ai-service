CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS ai_documents (
 user_id uuid NOT NULL, event_id uuid NOT NULL, body text NOT NULL,
 embedding vector(1536) NOT NULL, updated_at timestamptz NOT NULL DEFAULT now(),
 PRIMARY KEY(user_id,event_id));
CREATE INDEX IF NOT EXISTS ai_documents_fts ON ai_documents USING gin(to_tsvector('simple',body));
CREATE TABLE IF NOT EXISTS ai_usage (user_id uuid NOT NULL, day date NOT NULL, requests integer NOT NULL DEFAULT 0, reserved_tokens bigint NOT NULL DEFAULT 0, PRIMARY KEY(user_id,day));

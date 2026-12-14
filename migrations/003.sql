CREATE TABLE IF NOT EXISTS ai_provider_usage (
 id BIGSERIAL PRIMARY KEY, user_id UUID NOT NULL, created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
 model TEXT NOT NULL, feature TEXT NOT NULL, input_tokens BIGINT NOT NULL,
 output_tokens BIGINT NOT NULL, cached_tokens BIGINT NOT NULL DEFAULT 0,
 estimated_usd NUMERIC(18,9));
CREATE INDEX IF NOT EXISTS ai_provider_usage_user_time ON ai_provider_usage(user_id,created_at);

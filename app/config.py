from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')
    mock_mode: bool = False
    openai_model: str = 'gpt-4.1-mini'
    openai_api_key: str = ''
    embedding_model: str = 'text-embedding-3-small'
    database_url: str = ''
    jwks_url: str = 'http://auth-service:8081/.well-known/jwks.json'
    jwt_issuer: str = ''
    jwt_audience: str = ''
    event_url: str = 'http://event-service:8083'
    calendar_url: str = 'http://calendar-service:8086'
    availability_url: str = 'http://availability-service:8084'
    chat_url: str = 'http://chat-service:8085'
    user_url: str = 'http://user-service:8082'
    kafka_bootstrap_servers: str = 'localhost:9092'
    kafka_topic: str = 'cenes.ai.event.invalidate.v1'
    daily_requests: int = 20
    monthly_token_budget: int = 2000000
    max_output_tokens: int = 800
    max_pages: int = 5
    input_usd_per_million: float | None = None
    output_usd_per_million: float | None = None
    cached_usd_per_million: float | None = None
    embedding_usd_per_million: float | None = None

settings = Settings()

import random

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    postgres_connection_string: str = (
        "postgresql+asyncpg://postgres:postgres@localhost:5432/rankflow"
    )
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_topic: str = "rankflow.events.v1"
    kafka_dead_letter_topic: str = "rankflow.events.dead-letter"
    kafka_group_id: str = "rankflow-consumer-v1"
    redis_connection_string: str = "localhost:6379"
    consumer_poll_timeout: float = 1.0
    consumer_max_retries: int = 3
    consumer_retry_backoff_ms: int = 1000
    consumer_retry_max_backoff_ms: int = 30000
    consumer_commit_interval: int = 100
    consumer_max_pending: int = 10000

    model_config = SettingsConfigDict(
        env_prefix="",
        env_nested_delimiter="__",
        extra="ignore",
    )


settings = Settings()


def compute_backoff(attempt: int, base_ms: int = 1000, max_ms: int = 30000) -> float:
    delay = base_ms * (2**attempt) + random.uniform(0, base_ms)
    return min(delay, max_ms) / 1000.0

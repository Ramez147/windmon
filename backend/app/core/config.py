"""Application settings, loaded from environment variables / `.env`.

All thresholds and connection parameters live here; domain code receives them
as explicit arguments and never reads the environment itself.
"""

from functools import lru_cache
from pathlib import Path
from urllib.parse import quote

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    log_level: str = "INFO"

    postgres_user: str
    postgres_password: str
    postgres_db: str
    postgres_host: str = "postgres"
    postgres_port: int = 5432

    db_connect_max_attempts: int = 10
    db_connect_initial_backoff_s: float = 1.0
    db_connect_max_backoff_s: float = 10.0

    seed_dir: Path = Path("/seed")

    rabbitmq_user: str
    rabbitmq_password: str
    rabbitmq_vhost: str = "/"
    rabbitmq_host: str = "rabbitmq"
    rabbitmq_port: int = 5672
    rabbitmq_management_port: int = 15672

    amqp_exchange: str = "telemetry"
    amqp_queue: str = "telemetry.raw"
    amqp_dlx: str = "telemetry.dlx"
    amqp_dlq: str = "telemetry.dlq"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+psycopg://{quote(self.postgres_user, safe='')}:"
            f"{quote(self.postgres_password, safe='')}@"
            f"{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    @property
    def amqp_url(self) -> str:
        return (
            f"amqp://{quote(self.rabbitmq_user, safe='')}:"
            f"{quote(self.rabbitmq_password, safe='')}@"
            f"{self.rabbitmq_host}:{self.rabbitmq_port}/{quote(self.rabbitmq_vhost, safe='')}"
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()

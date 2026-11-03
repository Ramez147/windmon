import pytest

from app.core.config import Settings

BASE_ENV = {
    "POSTGRES_USER": "user",
    "POSTGRES_PASSWORD": "secret",
    "POSTGRES_DB": "windmon",
    "POSTGRES_HOST": "db",
    "POSTGRES_PORT": "5433",
    "RABBITMQ_USER": "rabbit",
    "RABBITMQ_PASSWORD": "carrot",
    "RABBITMQ_HOST": "mq",
    "RABBITMQ_PORT": "5673",
}


@pytest.fixture
def env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for key, value in BASE_ENV.items():
        monkeypatch.setenv(key, value)
    return monkeypatch


def test_database_url_is_built_from_parts(env: pytest.MonkeyPatch) -> None:
    settings = Settings(_env_file=None)

    assert settings.database_url == "postgresql+psycopg://user:secret@db:5433/windmon"


def test_amqp_url_uses_default_vhost(env: pytest.MonkeyPatch) -> None:
    settings = Settings(_env_file=None)

    assert settings.amqp_url == "amqp://rabbit:carrot@mq:5673/%2F"


def test_amqp_url_encodes_credentials_and_vhost(env: pytest.MonkeyPatch) -> None:
    env.setenv("RABBITMQ_PASSWORD", "p@ss/word")
    env.setenv("RABBITMQ_VHOST", "windmon")

    settings = Settings(_env_file=None)

    assert settings.amqp_url == "amqp://rabbit:p%40ss%2Fword@mq:5673/windmon"


def test_queue_names_have_spec_defaults(env: pytest.MonkeyPatch) -> None:
    settings = Settings(_env_file=None)

    assert settings.amqp_exchange == "telemetry"
    assert settings.amqp_queue == "telemetry.raw"
    assert settings.amqp_dlx == "telemetry.dlx"
    assert settings.amqp_dlq == "telemetry.dlq"


def test_missing_credentials_fail_fast(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in BASE_ENV:
        monkeypatch.delenv(key, raising=False)

    with pytest.raises(ValueError):
        Settings(_env_file=None)

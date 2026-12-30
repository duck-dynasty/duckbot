import pytest

from duckbot.cogs.ai.groq_api import ai_client


@pytest.fixture(autouse=True)
def clear_client_cache():
    ai_client.cache_clear()
    yield
    ai_client.cache_clear()


def test_ai_client_shares_one_client_without_retries(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake_key")
    assert ai_client() is ai_client()
    assert ai_client().max_retries == 0

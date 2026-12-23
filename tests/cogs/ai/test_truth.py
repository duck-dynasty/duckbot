from datetime import datetime
from unittest import mock

import discord
import groq
import httpx
import pytest
from discord.ext import commands
from groq.types import Model

from duckbot.cogs.ai import Truth
from tests.discord_test_ext import bind_commands


def model(id, created, **fields):
    return Model(id=id, created=created, object="model", owned_by="test", **fields)


def chat_model(id, created):
    return model(id, created, active=True, output_modalities=["text"], supported_features=["tools"])


def rate_limited(*model_ids):
    def create(model, **kwargs):
        if model in model_ids:
            raise groq.RateLimitError("rate limited", response=httpx.Response(429, request=httpx.Request("POST", "https://api.groq.com")), body=None)
        return mock.DEFAULT

    return create


def completion_call(model):
    return mock.call(model=model, max_tokens=2000, temperature=0, messages=[{"role": "user", "content": mock.ANY}])


@pytest.fixture
@mock.patch("groq.Groq")
def mock_ai_client(mock_groq):
    instance = mock_groq.return_value
    instance.models.list.return_value.data = [chat_model("chat", 1)]
    instance.chat.completions.create.return_value = mock.Mock(choices=[mock.Mock(message=mock.Mock(content="Fact-checked response."))])
    return instance


@pytest.fixture
def truth(mock_ai_client):
    clazz = bind_commands(Truth())
    clazz._ai_client = mock_ai_client
    return clazz


@pytest.fixture
def ctx():
    context = mock.MagicMock(spec=commands.Context)
    context.message = mock.MagicMock(spec=discord.Message)
    context.message.reference = None
    context.message.reply = mock.AsyncMock()
    context.message.channel = mock.MagicMock()
    context.message.channel.fetch_message = mock.AsyncMock()
    context.send = mock.AsyncMock()

    class AsyncContextManagerMock:
        async def __aenter__(self):
            return None

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return None

    context.typing.return_value = AsyncContextManagerMock()
    return context


@pytest.fixture
def message():
    msg = mock.Mock(content="This is a message.")
    msg.created_at = datetime(2024, 1, 15, 12, 0, 0)
    msg.edited_at = None
    msg.author.display_name = "TestUser"
    return msg


@pytest.fixture(autouse=True)
async def mock_get_message_reference():
    async def mock_ref(message):
        if message.reference:
            return await message.channel.fetch_message(message.reference.message_id)
        return None

    with mock.patch("duckbot.util.messages.get_message_reference", side_effect=mock_ref):
        yield


def test_create_client(monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "fake_key")
    clazz = Truth()
    assert clazz._ai_client is None
    assert clazz.ai_client == clazz._ai_client
    assert clazz._ai_client is not None
    assert clazz.ai_client.max_retries == 0


def test_reuse_client(truth, mock_ai_client):
    truth._ai_client = mock_ai_client
    assert truth.ai_client == mock_ai_client


async def test_fact_check_response(truth, message):
    response = await truth.fact_check(message)
    assert response == "Fact-checked response."


async def test_fact_check_uses_newest_chat_model(truth, message):
    truth.ai_client.models.list.return_value.data = [
        chat_model("old-chat", 1),
        chat_model("new-chat", 2),
        model("whisper", 3, active=True, output_modalities=["transcription"]),
        model("guard", 4, active=True, output_modalities=["text"]),
        model("allam", 5, active=True, output_modalities=["text"], supported_features=["json_mode"]),
        model("inactive", 6, active=False, output_modalities=["text"], supported_features=["tools"]),
    ]
    await truth.fact_check(message)
    truth.ai_client.chat.completions.create.assert_called_once_with(model="new-chat", max_tokens=2000, temperature=0, messages=[{"role": "user", "content": mock.ANY}])


async def test_fact_check_falls_back_to_next_model_when_rate_limited(truth, message):
    truth.ai_client.models.list.return_value.data = [chat_model("old-chat", 1), chat_model("new-chat", 2)]
    truth.ai_client.chat.completions.create.side_effect = rate_limited("new-chat")
    assert await truth.fact_check(message) == "Fact-checked response."
    truth.ai_client.chat.completions.create.assert_has_calls([completion_call("new-chat"), completion_call("old-chat")])


async def test_fact_check_raises_when_every_model_is_rate_limited(truth, message):
    truth.ai_client.models.list.return_value.data = [chat_model("old-chat", 1), chat_model("new-chat", 2)]
    truth.ai_client.chat.completions.create.side_effect = rate_limited("old-chat", "new-chat")
    with pytest.raises(RuntimeError, match="every Groq chat model is rate limited or unavailable"):
        await truth.fact_check(message)


async def test_truth_no_reference(truth, ctx):
    await truth.truth(ctx)
    ctx.send.assert_called_once_with("⚠️ Please use this command as a reply to the message you want to fact-check. For example:\n`Reply to a message → !truth`")


async def test_truth_with_reference(truth, ctx):
    # Setup referenced message
    referenced_message = mock.MagicMock(spec=discord.Message)
    referenced_message.content = "Test content"
    referenced_message.author.display_name = "TestUser"
    referenced_message.created_at = datetime(2024, 1, 15, 12, 0, 0)
    referenced_message.edited_at = None
    referenced_message.reply = mock.AsyncMock()

    # Mock get_message_reference directly with the referenced message
    with mock.patch("duckbot.cogs.ai.truth.get_message_reference", new=mock.AsyncMock(return_value=referenced_message)):
        await truth.truth(ctx)

    # Verify only that the referenced message got the reply
    referenced_message.reply.assert_called_once_with("Fact-checked response.")
    ctx.message.delete.assert_called()


async def test_fact_check_uses_edited_timestamp_when_available(truth):
    # Create a message with both created and edited timestamps
    message = mock.MagicMock(spec=discord.Message)
    message.content = "This is an edited message."
    message.author.display_name = "TestUser"
    message.created_at = datetime(2024, 1, 15, 12, 0, 0)
    message.edited_at = datetime(2024, 1, 16, 14, 30, 0)

    await truth.fact_check(message)

    # Verify the AI client was called with the edited date
    call_args = truth.ai_client.chat.completions.create.call_args
    prompt_text = call_args.kwargs["messages"][0]["content"]
    assert "January 16, 2024" in prompt_text  # Should use edited date, not created date

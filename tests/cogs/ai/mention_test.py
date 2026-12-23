from unittest import mock

import pytest
from groq.types import Model

from duckbot.cogs.ai import Explain, Mention
from duckbot.util.messages import MAX_MESSAGE_LENGTH
from tests import list_as_async_generator


@pytest.fixture
def ai_client():
    with mock.patch("duckbot.cogs.ai.groq_api.ai_client") as get_client:
        client = get_client.return_value
        client.models.list.return_value.data = [Model(id="chat", created=1, object="model", owned_by="test", active=True, output_modalities=["text"], supported_features=["tools"])]
        client.chat.completions.create.return_value = mock.Mock(choices=[mock.Mock(message=mock.Mock(content="I am a program."))])
        yield client


@pytest.fixture
def clazz(bot, ai_client):
    return Mention(bot, Explain())


@pytest.fixture
def mention(bot, message):
    message.content = message.clean_content = "I'm in love with @DuckBot"
    message.author.display_name = "Human1"
    message.mentions = [bot.user]
    message.reference = None
    message.channel.history.return_value = list_as_async_generator([])
    return message


def chat_message(name, content):
    msg = mock.Mock(clean_content=content)
    msg.author.display_name = name
    return msg


def prompt(ai_client):
    return ai_client.chat.completions.create.call_args.kwargs["messages"][0]["content"]


async def test_respond_to_mention_bot_message(clazz, bot, bot_message):
    bot_message.mentions = [bot.user]
    await clazz.respond_to_mention(bot_message)
    bot_message.reply.assert_not_called()


async def test_respond_to_mention_not_mentioned(clazz, mention):
    mention.mentions = []
    await clazz.respond_to_mention(mention)
    mention.reply.assert_not_called()


async def test_respond_to_mention_left_to_explain(clazz, mention):
    mention.content = "what?"
    await clazz.respond_to_mention(mention)
    mention.reply.assert_not_called()


async def test_respond_to_mention_replies_with_response(clazz, mention):
    await clazz.respond_to_mention(mention)
    mention.reply.assert_called_once_with("I am a program.", allowed_mentions=mock.ANY)


async def test_respond_to_mention_truncates_long_response(clazz, ai_client, mention):
    ai_client.chat.completions.create.return_value.choices[0].message.content = "a" * 5000
    await clazz.respond_to_mention(mention)
    mention.reply.assert_called_once_with("a" * MAX_MESSAGE_LENGTH, allowed_mentions=mock.ANY)


async def test_respond_includes_conversation_oldest_first(clazz, ai_client, mention):
    mention.channel.history.return_value = list_as_async_generator([chat_message("Bob", "second"), chat_message("Alice", "first")])
    await clazz.respond(mention)
    assert 'Alice: first\nBob: second\n\nMessage to respond to, from Human1:\n"I\'m in love with @DuckBot"' in prompt(ai_client)


async def test_respond_includes_replied_to_message(clazz, ai_client, mention):
    mention.reference = mock.Mock(cached_message=chat_message("DuckBot", "it is Tuesday"))
    mention.channel.history.return_value = list_as_async_generator([chat_message("Alice", "hello")])
    await clazz.respond(mention)
    assert "DuckBot: it is Tuesday\nAlice: hello" in prompt(ai_client)

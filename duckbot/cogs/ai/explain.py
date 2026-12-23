import re

import discord
from discord.ext import commands

from duckbot.cogs.ai.groq_api import complete
from duckbot.util.messages import get_message_reference

WHAT_PATTERN = re.compile(r"(what|wut|wat|whut|wha|wuh|huh)[?!]*", re.IGNORECASE)

EXPLAIN_PROMPT = """Someone on our Discord server replied "what?" to a message from {user_name} because they didn't understand it.

Recent conversation, oldest first:
{conversation}

Message to explain, from {user_name}:
"{user_message}"

Explain in plain language what {user_name} meant. Unpack any slang, nicknames, references or jargon. Use the conversation only as context.
Keep it to a few short sentences, formatted with Discord-friendly markdown."""


class Explain(commands.Cog):
    @commands.Cog.listener("on_message")
    async def explain_on_what(self, message: discord.Message):
        if not message.author.bot and WHAT_PATTERN.fullmatch(message.content.strip()):
            referenced_message = await get_message_reference(message)
            if referenced_message:
                async with message.channel.typing():
                    await message.reply(await self.explain(referenced_message))

    async def explain(self, message: discord.Message) -> str:
        history = [m async for m in message.channel.history(limit=5, before=message)]
        conversation = "\n".join(f"{m.author.display_name}: {m.clean_content}" for m in reversed(history))
        prompt = EXPLAIN_PROMPT.format(user_name=message.author.display_name, user_message=message.clean_content, conversation=conversation)
        return complete(prompt)

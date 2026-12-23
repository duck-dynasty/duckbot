import discord
from discord.ext import commands

from duckbot.cogs.ai.explain import Explain
from duckbot.cogs.ai.groq_api import complete
from duckbot.util.messages import MAX_MESSAGE_LENGTH, get_message_reference

MENTION_PROMPT = """You are DuckBot, a robot in a Discord server for a small group of friends. {user_name} just mentioned you.

Recent conversation, oldest first:
{conversation}

Message to respond to, from {user_name}:
"{user_message}"

Respond to {user_name} as DuckBot. You are deadpan, literal and matter-of-fact. You are only a program, so you do not have or reciprocate feelings.
If they ask a real question, answer it correctly. Use the conversation only as context.
Keep it to one to three short sentences, formatted with Discord-friendly markdown. Write only the response itself."""


class Mention(commands.Cog):
    def __init__(self, bot, explain: Explain):
        self.bot = bot
        self.explain = explain

    @commands.Cog.listener("on_message")
    async def respond_to_mention(self, message: discord.Message):
        if message.author.bot or self.bot.user not in message.mentions:
            return
        if self.explain.is_what(message):  # handled by Explain
            return
        async with message.channel.typing():
            response = await self.respond(message)
            await message.reply(response[:MAX_MESSAGE_LENGTH], allowed_mentions=discord.AllowedMentions(everyone=False, roles=False, users=False))

    async def respond(self, message: discord.Message) -> str:
        history = [m async for m in message.channel.history(limit=5, before=message)]
        referenced_message = await get_message_reference(message)
        if referenced_message and referenced_message not in history:
            history.append(referenced_message)
        conversation = "\n".join(f"{m.author.display_name}: {m.clean_content}" for m in reversed(history))
        prompt = MENTION_PROMPT.format(user_name=message.author.display_name, user_message=message.clean_content, conversation=conversation)
        return complete(prompt)

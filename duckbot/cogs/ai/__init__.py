from .explain import Explain
from .mention import Mention
from .truth import Truth


async def setup(bot):
    await bot.add_cog(Truth())
    explain = Explain()
    await bot.add_cog(explain)
    await bot.add_cog(Mention(bot, explain))

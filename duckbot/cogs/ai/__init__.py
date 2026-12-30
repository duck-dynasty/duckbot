from .explain import Explain
from .mention import Mention
from .truth import Truth


async def setup(bot):
    await bot.add_cog(Truth())
    await bot.add_cog(Explain())
    await bot.add_cog(Mention(bot))

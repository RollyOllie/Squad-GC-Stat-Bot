import random
from datetime import time, timedelta, timezone
import asyncio

from config import *
from Commands import leaderboards, user_stats
from discord.ext import tasks

bot = commands.Bot(command_prefix="!", intents=discord.Intents.all())

@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    if isinstance(error, app_commands.CheckFailure):
        # We've already handled this in the predicate
        return
    # Handle other errors or raise them
    raise error

utc_tz = timezone(timedelta(hours=0))

@tasks.loop(time=time(hour=LEADERBORD_TIME, minute=0, second=0, tzinfo=utc_tz))
async def daily_leaderboard_task():
    await leaderboards.leaderboards(bot, OVERALL_CHANNEL_ID, MONTHLY_CHANNEL_ID, DAILY_CHANNEL_ID)

async def load():
    # Loads /Commands files
    try:
        leaderboards.setup(bot)
        if not daily_leaderboard_task.is_running():
            daily_leaderboard_task.start()
    except Exception as e:
        print(f"Failed to load extension: {e}")

@bot.event
async def on_ready():
    # Readies bot, counts commands to make sure they are loaded.
    print(f'We have logged in as {bot.user}')
    await load()
    try:
        synced = await bot.tree.sync()
        print(f"Synced {len(synced)} command(s)")
    except Exception as e:
        print(f"Failed to sync commands: {e}")

bot.run(DISCORD_TOKEN)
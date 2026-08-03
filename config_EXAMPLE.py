import discord
from discord import app_commands
from discord.ext import commands
from discord.app_commands import CheckFailure
from typing import Callable, TypeVar, ParamSpec, Awaitable
import aiomysql
import os
import inspect
import mysql.connector
from datetime import datetime, timedelta, timezone

# Discord Bot Token
DISCORD_TOKEN = 'Discord Login Token'

# API Keys. Used to get username/profile pic of users. 
STEAM_API_KEY = 'Steam API Key'
BATTLEMETRICS_TOKEN = 'Battlemetrics Token'

# Seconds between BattleMetrics API calls. Must be a float or integer.
RATE_LIMIT_SECONDS = 0.5 


# Time to run leaderboards (Hour of day in UTC). Must be an integer.
LEADERBORD_TIME = 13

# Channel IDs for Leaderbords. Must be an integer.
OVERALL_CHANNEL_ID = 1300000000000000000
MONTHLY_CHANNEL_ID = 1300000000000000000
DAILY_CHANNEL_ID   = 1300000000000000000

# Leaderboard Description 
LEADERBOARD_DESCRIPTION = "Squad Stats on Our Servers."

# MySQL DB info
HOST = '192.168.1.1'
USER = 'mysqlusername'
PASSWORD = 'password123'
DB = 'squadjs'
PORT = '3306'

# DB Connection made here to reduce number of connections 
async def get_database_connection():
    connection = await aiomysql.connect(
        host=HOST,
        user=USER,
        password=PASSWORD,
        db=DB,
        port=PORT,
        charset='utf8mb4',
        cursorclass=aiomysql.DictCursor
    )
    return connection
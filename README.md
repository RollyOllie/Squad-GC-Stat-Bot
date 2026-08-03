# Squad-GC-Stat-Bot

A Discord bot for tracking Squad GC stats, built with love by RollyOllie.

Repo: [RollyOllie/Squad-GC-Stat-Bot](https://github.com/RollyOllie/Squad-GC-Stat-Bot)

## Requirements

- Python 3.9+ and all modules in requirements.txt
- Access to a MySQL Database with [SquadJS](https://github.com/Team-Silver-Sphere/SquadJS) Data

## Prerequisite: MySQL DB + SquadJS

The queries in `Commands/stats.py` and `Commands/daily_stats.py` pull from `DBLog_Deaths`, `DBLog_Wounds`, `DBLog_Revives`, and `DBLog_Matches`. These tables are **not created by this repo**! [SquadJS](https://github.com/Team-Silver-Sphere/SquadJS)'s built-in `DBLog` plugin creates the tables and logs live match data from your Squad server into MySQL.

Before setting up this bot, you need:

1. **SquadJS installed and running** against your Squad server. See the [SquadJS repo](https://github.com/Team-Silver-Sphere/SquadJS) for install instructions.
2. **The `DBLog` plugin enabled** in SquadJS's `config.json`:
   ```json
   {
     "plugin": "DBLog",
     "enabled": true,
     "database": "mysql",
     "overrideServerID": null
   }
   ```
3. **A `mysql` connector configured** in that same `config.json`, pointing at the database you'll also use for this bot (this is the `HOST`/`USER`/`PASSWORD`/`DB` you'll set in `config.py` below).

Once SquadJS is logging matches into MySQL, come back here and continue with the setup below. This repo only adds one additional table on top of what SquadJS creates: `discord_link` (for the `/link-steam` command).

## Setup

### 1. Set up the database

With SquadJS's `DBLog` plugin already logging into this database (see [Prerequisite](#prerequisite-squadjs--dblog) above), add one more table for the `/link-steam` command:

```sql
CREATE TABLE discord_link (
    discord_id VARCHAR(100) PRIMARY KEY,
    steam64_id VARCHAR(100)
);
```

> Run this against the database configured in `config.py`

### 2. (Optional) Create minimum permission MySQL User

While this bot is read only for all stats logged by SquadJS, it does require write privilages on the table `DB.discord_link` for the `/link-steam` command. To create a MySQL user with the minimum permissions, first create the user:

```sql
CREATE USER 'USER'@'HOST' IDENTIFIED BY 'PASSWORD';
GRANT SELECT ON DB.* TO 'USER'@'HOST';
GRANT INSERT, UPDATE ON DB.discord_link TO 'USER'@'HOST';
FLUSH PRIVILEGES;
```

### 3. Configure config.py

This bot can be configured in a python file names `config.py` by changing variable values. 

A Discord Application/Bot must be created on the [Discord Developer Portal](https://discord.com/developers/applications) and invited to your intended server with its Token being saved to `DISCORD_TOKEN`. 

You must also have a [Steam API key](https://steamcommunity.com/dev/apikey) and a [Battlemetrics Personal Access Token](https://www.battlemetrics.com/developers) which will be saved to `STEAM_API_KEY` and `BATTLEMETRICS_TOKEN`. We have included a setting to rate limit the battlemetrics requests which we have found prevents issues for the leaderboard when many usernames are being gathered. 

`LEADERBORD_TIME` can be set to choose the time in UTC for the leaderboards to be sent at. Three discord channels must be created for the leaderboards: **The Overall Leaderboard** (`OVERALL_CHANNEL_ID`), **The Monthly Leaderboard** (`MONTHLY_CHANNEL_ID`), and **The Daily Leaderboard** (`DAILY_CHANNEL_ID`). Make sure the bot has permissions to send messages in these channels as well. 

## License

GPL-3.0 - see [LICENSE](https://github.com/RollyOllie/Squad-GC-Stat-Bot/blob/main/LICENSE).
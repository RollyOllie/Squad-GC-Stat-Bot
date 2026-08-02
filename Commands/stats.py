from config import *
import re
import time
import aiohttp
import asyncio
import requests
from aiohttp import ClientTimeout
from datetime import datetime, timedelta, timezone

_last_call_time = 0
_username_cache = {}
_USERNAME_CACHE_TTL_SECONDS = 6 * 60 * 60

async def insert_discord_link(discord_id, steam64_id):
    """
    Insert a new discord-steam link or update the steam_id if discord_id exists

    Args:
        discord_id (str): Discord ID (17-20 digits)
        steam64_id (str): Steam64 ID (17 digits)
    """
    if steam64_id is None:
        return False

    try:
        async with await get_database_connection() as connection:
            async with connection.cursor() as cursor:
                # Insert new record or update steam_id if discord_id exists
                sql = """INSERT INTO discord_link (discord_id, steam64_id) 
                         VALUES (%s, %s) AS new_record
                         ON DUPLICATE KEY UPDATE steam64_id = new_record.steam64_id"""
                values = (discord_id, steam64_id)

                await cursor.execute(sql, values)
                await connection.commit()

        return True

    except aiomysql.Error as e:
        print(f"Error: {e}")
        return False


def get_steam_avatar_url(steam_id, interaction):
    try:
        url = f"http://api.steampowered.com/ISteamUser/GetPlayerSummaries/v0002/?key={STEAM_API_KEY}&steamids={steam_id}"
        response = requests.get(url)
        data = response.json()
        if data["response"]["players"]:
            return data["response"]["players"][0]["avatarfull"]
        else:
            return None

    except:
        return interaction.user.display_avatar


def _escape_username(username: str) -> str:
    escaped_text = username.replace('\\', '\\\\')
    for char in ['*', '~', '|']:
        escaped_text = re.sub(re.escape(char), f'\\\\{char}', escaped_text)
    return escaped_text


async def get_battlemetrics_username(steam_id: str, session: aiohttp.ClientSession = None) -> str:
    if steam_id is None:
        return "Unknown User"

    steam_id = str(steam_id)
    now = time.time()
    cached = _username_cache.get(steam_id)
    if cached and cached["expires_at"] > now:
        return cached["username"]

    headers = {
        "Authorization": f"Bearer {BATTLEMETRICS_TOKEN}",
        "Accept": "application/json"
    }
    bm_search_url = f"https://api.battlemetrics.com/players?filter[search]={steam_id}"
    steam_search_url = (
        f"http://api.steampowered.com/ISteamUser/GetPlayerSummaries/v0002/"
        f"?key={STEAM_API_KEY}&steamids={steam_id}"
    )

    own_session = session is None
    if own_session:
        timeout = ClientTimeout(total=8, connect=3, sock_read=5)
        session = aiohttp.ClientSession(timeout=timeout)

    username = None
    try:
        try:
            async with session.get(bm_search_url, headers=headers) as response:
                if response.status == 200:
                    data = await response.json()
                    results = data.get("data", [])
                    if results:
                        username = results[0].get("attributes", {}).get("name")
        except Exception:
            pass

        if not username:
            try:
                async with session.get(steam_search_url) as response:
                    if response.status == 200:
                        data = await response.json()
                        players = data.get("response", {}).get("players", [])
                        if players:
                            username = players[0].get("personaname")
            except Exception:
                pass

        if not username:
            username = f"Steam ID {steam_id}"

        escaped_username = _escape_username(username)
        _username_cache[steam_id] = {
            "username": escaped_username,
            "expires_at": now + _USERNAME_CACHE_TTL_SECONDS
        }
        return escaped_username
    finally:
        if own_session:
            await session.close()


def convert_to_steam64(input_id: str):
    """
    Convert various Steam ID formats to Steam64 ID.
    Returns tuple of (steam64_id, error_message).
    If conversion fails, steam64_id will be None and error_message will contain the reason.

    Supported formats:
    - Steam64 ID (e.g., 76561197960287930)
    - Steam ID (e.g., STEAM_0:0:11101)
    - Steam ID v3 (e.g., [U:1:22202])
    - Steam Community URL (e.g., https://steamcommunity.com/profile/username)
    """
    if not input_id:
        return None, "Steam ID cannot be empty"

    # Clean the input
    cleaned_id = str(input_id).strip()

    if not cleaned_id:
        return None, "Steam ID cannot be empty"

    # Try direct Steam64 ID first
    if cleaned_id.isdigit():
        steam64 = int(cleaned_id)
        if 76561197960265728 <= steam64 <= 76561199999999999:  # Valid Steam64 range
            return steam64, None

    # Handle Steam ID format (STEAM_X:Y:Z)
    steam_id_match = re.match(r'^STEAM_[0-5]:([0-1]):([0-9]+)$', cleaned_id)
    if steam_id_match:
        y, z = map(int, steam_id_match.groups())
        steam64 = 76561197960265728 + y + (z * 2)
        return steam64, None

    # Handle Steam ID v3 format ([U:1:X])
    steam_id3_match = re.match(r'^\[U:1:([0-9]+)]$', cleaned_id)
    if steam_id3_match:
        account_id = int(steam_id3_match.group(1))
        steam64 = 76561197960265728 + account_id
        return steam64, None

    # Handle Steam Community URL format
    community_url_match = re.match(r'https?://steamcommunity\.com/(id|profiles)/([^/]+)', cleaned_id)
    if community_url_match:
        profile_type, identifier = community_url_match.groups()

        if profile_type == "profiles" and identifier.isdigit():
            # Directly return Steam64 ID from profiles URL
            return int(identifier), None
        elif profile_type == "id":
            # Resolve vanity URL using the Steam API
            if not STEAM_API_KEY:
                return None, "API key is required to resolve custom URLs."
            response = requests.get(
                f'http://api.steampowered.com/ISteamUser/ResolveVanityURL/v0001/',
                params={'key': STEAM_API_KEY, 'vanityurl': identifier}
            )
            if response.ok:
                data = response.json()
                if data['response']['success'] == 1:
                    steam64_id = data['response']['steamid']
                    return int(steam64_id), None
                else:
                    return None, "Failed to resolve custom URL. User may not exist."
            else:
                return None, "Error contacting Steam API."

    # Remove potential 'STEAM_ID:' prefix
    if cleaned_id.upper().startswith('STEAM_ID:'):
        cleaned_id = cleaned_id[9:]
        return convert_to_steam64(cleaned_id)

    return None, (
        "Invalid Steam ID format. Please provide one of the following:\n"
        "- Steam64 ID (e.g., 76561198811233966)\n"
        "- Steam ID (e.g., STEAM_0:0:425484119)\n"
        "- Steam ID v3 (e.g., [U:1:850968238]) \n"
        "- Steam Community URL (e.g., https://steamcommunity.com/profile/username)"
    )


# Updated Discord interaction handler
async def handle_steam_id(interaction, steam_id: str):
    """
    Handle Steam ID conversion and validation for Discord interaction.
    """
    try:
        steam64_id, error = convert_to_steam64(steam_id)

        if error:
            if interaction.response.is_done():
                await interaction.followup.send(
                    f"❌ {error}",
                    ephemeral=True
                )
            else:
                await interaction.response.send_message(
                    f"❌ {error}",
                    ephemeral=True
                )
            return None

    except Exception as e:
        if interaction.response.is_done():
            await interaction.followup.send(
                "❌ An error occurred while processing your Steam ID. Please try again.",
                ephemeral=True
            )
        else:
            await interaction.response.send_message(
                "❌ An error occurred while processing your Steam ID. Please try again.",
                ephemeral=True
            )
        return None
    else:
        return steam64_id


async def stats_embed(interaction: discord.Interaction, player_data, steam_id, default_title):
    # Resolve all usernames in one pooled pass to reduce /stats wall-clock time.
    def _sid_key(value):
        return str(value) if value is not None else None

    def _display_name(value):
        key = _sid_key(value)
        if not key:
            return "Unknown User"
        return usernames.get(key, f"Steam ID {key}")

    ids_to_resolve = [
        steam_id,
        player_data.get('most_killed'),
        player_data.get('most_killed_by'),
        player_data.get('most_tked'),
        player_data.get('most_tked_by'),
        player_data.get('most_melee'),
        player_data.get('most_melee_by'),
    ]

    unique_ids = []
    seen_ids = set()
    for sid in ids_to_resolve:
        key = _sid_key(sid)
        if key and key not in seen_ids:
            seen_ids.add(key)
            unique_ids.append(key)

    usernames = {}
    if unique_ids:
        timeout = ClientTimeout(total=8, connect=3, sock_read=5)
        semaphore = asyncio.Semaphore(4)

        async with aiohttp.ClientSession(timeout=timeout) as session:
            async def _resolve_username(one_sid: str):
                async with semaphore:
                    return one_sid, await get_battlemetrics_username(one_sid, session=session)

            results = await asyncio.gather(
                *[_resolve_username(one_sid) for one_sid in unique_ids],
                return_exceptions=True
            )

        for result in results:
            if isinstance(result, Exception):
                continue
            sid, username = result
            usernames[sid] = usernameandle_steam_id

    embed = discord.Embed(
        title=f"{_display_name(steam_id)}",
        description=f"Squad Stats on [ACE] Servers{default_title}",
        color=0xff0000
    )

    # Set the user's avatar as the thumbnail
    # embed.set_thumbnail(url=interaction.user.display_avatar.url)
    embed.set_thumbnail(url=get_steam_avatar_url(steam_id, interaction))

    # Combine the stats into the three columns
    column1 = (f"Kills: {'{:,}'.format(player_data['kills'])} \n"
               f"({player_data['kills_per_game']:.1f}/game)\n"
               f"Deaths: {'{:,}'.format(player_data['deaths'])}\n"
               f"({player_data['deaths_per_game']:.1f}/game)")

    column2 = (f"Revives: {'{:,}'.format(player_data['revives'])}\n"
               f"({player_data['revives_per_game']:.1f}/game)\n"
               f"Times Revived: {'{:,}'.format(player_data['times_revived'])}")

    column3 = (f"TKs: {'{:,}'.format(player_data['teamkills'])}\n"
               f"({player_data['teamkills_per_game']:.1f}/game)\n")

    embed.add_field(name="__**Offensive**__", value=column1, inline=True)
    embed.add_field(name="__**Defensive**__", value=column2, inline=True)
    embed.add_field(name="__**Negative**__", value=column3, inline=True)

    embed.add_field(name="\u200b", value=f"__**K/D:**__ {player_data['kd']:.2f}", inline=False)

    column4 = (f"<#{OVERALL_CHANNEL_ID}>\n"
               f"<#{MONTHLY_CHANNEL_ID}>\n"
               f"<#{DAILY_CHANNEL_ID}>\n"
               f"\n \u200b"
               f"__**Server-Wide:**__\n"
               f"ServerKills: {'{:,}'.format(player_data['tot_kills'])}\n"
               f"ServerRevives: {'{:,}'.format(player_data['tot_revives'])}\n"
               f"ServerMatches: {'{:,}'.format(player_data['tot_matches'])}")

    best_game_time_match = re.search(r'\d{2}-\d{2} ', player_data['best_game_time'])

    column5 = (f"**Best Game**:\n"
            f"{player_data['best_game_kills']} kills on\n"
            f"{player_data['best_game'].replace('GC_', '').replace('_', ' ')}\n"
            f"date {best_game_time_match.group(0) if best_game_time_match else 'None'}\n"
            f"**Most Used Weapon**:\n"
            f"{'{:,}'.format(player_data['best_weap_kills'])} kills with\n"
            f"{player_data['best_weap'].replace('BP', '').replace('_', ' ').replace('GC', '')}\n "
            f"\n \u200b"
            f"__**Matches Played:**__\n"
            f"{player_data['matches']}\n")

    most_killed_name = _display_name(player_data['most_killed'])
    most_killed_by_name = _display_name(player_data['most_killed_by'])
    most_tked_name = _display_name(player_data['most_tked'])
    most_tked_by_name = _display_name(player_data['most_tked_by'])
    most_melee_name = _display_name(player_data['most_melee'])
    most_melee_by_name = _display_name(player_data['most_melee_by'])

    column6 = (f"**Most Killed:**\n"
               f"{most_killed_name} : {player_data['most_killed_count']} kills\n"
               f"**Most Killed By:**\n"
               f"{most_killed_by_name} : {player_data['most_killed_by_count']} kills \n"
               f"**Most TK'd:**\n"
               f"{most_tked_name} : {player_data['most_tked_count']} kills\n"
               f"**Most TK'd By:**\n"
               f"{most_tked_by_name} : {player_data['most_tked_by_count']} kills \n"
               f"**Most Meleed:**\n"
               f"{most_melee_name} : {player_data['most_melee_count']} kills\n"
               f"**Most Meleed by:**\n"
               f"{most_melee_by_name} : {player_data['most_melee_by_count']} kills\n")

    embed.add_field(name="__**Leaderboards:**__", value=column4, inline=True)
    embed.add_field(name="__**Best Of:**__", value=column5, inline=True)
    embed.add_field(name="__**Player Specific:**__", value=column6, inline=True)

    embed.add_field(name="\u200b", value="Made by <@395655724354502657>", inline=False)

    return embed


@app_commands.command(name="stats", description="Get player stats by Steam ID.")
async def player_stats(
        interaction: discord.Interaction,
        steam_id: str = None,
        monthly: bool = None,
        daily: bool = None):

    now = datetime.now(timezone.utc)

    if daily:
        startTime = now - timedelta(days=1)
        default_title = f": Past 24-Hours"
    elif monthly:
        # Start of the current month
        startTime = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        default_title = f": {startTime.strftime('%B %Y')}"
    else:
        # Use a very early start time to capture all-time stats
        startTime = datetime.min.replace(tzinfo=timezone.utc)
        default_title = ""

    # Defer the response right at the start
    await interaction.response.defer()

    # If no steam_id provided, try to get it from database
    if steam_id is None:
        try:
            # Connect to database
            async with await get_database_connection() as connection:
                async with connection.cursor() as cursor:
                    # Get steam_id for this discord user
                    await cursor.execute(
                        "SELECT steam64_id FROM discord_link WHERE discord_id = %s",
                        (str(interaction.user.id),)
                    )
                    result = await cursor.fetchone()

                    if result is None:
                        await interaction.followup.send(
                            "❌ To use the `/stats` command you must either:\n "
                            "- Link your steam to discord with `/link-steam`.\n"
                            "- Choose the Steam ID option for `/stats`. (e.g. `/stats steam_id: https://steamcommunity.com/id/RollyOllie`.)",
                            ephemeral=True
                        )
                        return

                    steam_id = result['steam64_id']

        except Exception as e:
            await interaction.followup.send(
                f"❌ Database error while fetching Steam ID: {e}",
                ephemeral=True
            )
            return

    # Steam ID validation
    steam_id = await handle_steam_id(interaction, steam_id)

    if steam_id == None:
        return

    # try:
    async with await get_database_connection() as connection:
        async with connection.cursor() as cursor:
            await cursor.execute("""
            WITH
            deaths_by_attacker AS (
                SELECT `match`, victim, teamkill, weapon
                FROM squadjs.DBLog_Deaths
                WHERE attacker = %s
                AND time >= %s
            ),
            deaths_by_victim AS (
                SELECT attacker, teamkill, weapon
                FROM squadjs.DBLog_Deaths
                WHERE victim = %s
                AND time >= %s
            ),
            wounds_by_attacker AS (
                SELECT `match`, victim, teamkill, weapon
                FROM squadjs.DBLog_Wounds
                WHERE attacker = %s
                AND time >= %s
            ),
            wounds_by_victim AS (
                SELECT `match`, attacker, teamkill, weapon
                FROM squadjs.DBLog_Wounds
                WHERE victim = %s
                AND time >= %s
            ),
            revives_by_reviver AS (
                SELECT 1
                FROM squadjs.DBLog_Revives
                WHERE reviver = %s
                AND time >= %s
            ),
            revives_by_victim AS (
                SELECT 1
                FROM squadjs.DBLog_Revives
                WHERE victim = %s
                AND time >= %s
            ),
            match_count AS (
                SELECT COUNT(DISTINCT m_id) as match_count
                FROM (
                    SELECT `match` as m_id
                    FROM wounds_by_attacker
                    UNION ALL
                    SELECT `match` as m_id
                    FROM wounds_by_victim
                ) match_union
            ),
            kills_data AS (
                SELECT COUNT(*) as kills
                FROM deaths_by_attacker
                WHERE teamkill = 0
            ),
            deaths_data AS (
                SELECT COUNT(*) as deaths
                FROM deaths_by_victim
            ),
            revives_data AS (
                SELECT COUNT(*) as revives
                FROM revives_by_reviver
            ),
            times_revived_data AS (
                SELECT COUNT(*) as times_revived
                FROM revives_by_victim
            ),
            teamkills_data AS (
                SELECT COUNT(*) as teamkills
                FROM deaths_by_attacker
                WHERE teamkill = 1
            ),
            best_game_data AS (
                SELECT m.layerClassName, COUNT(*) as kill_count, m.startTime
                FROM deaths_by_attacker d
                JOIN squadjs.DBLog_Matches m ON d.`match` = m.id
                WHERE d.teamkill = 0
                GROUP BY d.`match`, m.layerClassName, m.startTime
                ORDER BY kill_count DESC
                LIMIT 1
            ),
            best_weapon_data AS (
                SELECT
                    weapon,
                    COUNT(*) AS weapon_count
                FROM (
                    SELECT weapon
                    FROM wounds_by_attacker
                    UNION ALL
                    SELECT weapon
                    FROM deaths_by_attacker
                    WHERE weapon IN (
                        'BP_AK74Bayonet', 'BP_AKMBayonet', 'BP_Bayonet2000', 'BP_G3Bayonet', 'BP_M9Bayonet',
                        'BP_OKC-3S', 'BP_QNL-95_Bayonet', 'BP_SA80Bayonet', 'BP_SKS_Bayonet',
                        'BP_SKS_Optic_Bayonet', 'BP_SOCP_Knife_AUS', 'BP_SOCP_Knife_ADF',
                        'BP_VibroBlade_Knife_GC', 'BP_SOCP_Knife_ADF_C', 'BP_SA80Bayonet_C',
                        'BP_Bayonet2000_C', 'BP_AKMBayonet_C', 'BP_G3Bayonet_C', 'BP_M9Bayonet_C',
                        'BP_SKS_Bayonet_C', 'BP_OKC-3S_C', 'BP_VibroBlade_Knife_GC_C', 'BP_MeleeUbop',
                        'BP_BananaClub', 'BP_Droid_Punch', 'BP_MagnaGuard_Punch', 'BP_FAMAS_Bayonet_C',
                        'BP_FAMAS_BayonetRifle_C', 'BP_HK416_Bayonet_C'
                    )
                ) AS subquery
                GROUP BY subquery.weapon
                ORDER BY weapon_count DESC
                LIMIT 1
            ),
            most_killed_data AS (
                SELECT victim, COUNT(*) as kill_count
                FROM deaths_by_attacker
                WHERE teamkill = 0
                GROUP BY victim
                ORDER BY kill_count DESC
                LIMIT 1
            ),
            most_killed_by_data AS (
                SELECT attacker, COUNT(*) as kill_count
                FROM deaths_by_victim
                WHERE teamkill = 0
                GROUP BY attacker
                ORDER BY kill_count DESC
                LIMIT 1
            ),
            most_tked_data AS (
                SELECT victim, COUNT(*) as kill_count
                FROM deaths_by_attacker
                WHERE teamkill = 1
                GROUP BY victim
                ORDER BY kill_count DESC
                LIMIT 1
            ),
            most_tked_by_data AS (
                SELECT attacker, COUNT(*) as kill_count
                FROM deaths_by_victim
                WHERE teamkill = 1
                GROUP BY attacker
                ORDER BY kill_count DESC
                LIMIT 1
            ),
            melee_kills_data AS (
                SELECT
                    victim,
                    COUNT(*) as melee_kills
                FROM (
                    SELECT victim
                    FROM wounds_by_attacker
                    WHERE teamkill = 0
                    AND weapon IN (
                        'BP_AK74Bayonet', 'BP_AKMBayonet', 'BP_Bayonet2000', 'BP_G3Bayonet', 'BP_M9Bayonet',
                        'BP_OKC-3S', 'BP_QNL-95_Bayonet', 'BP_SA80Bayonet', 'BP_SKS_Bayonet',
                        'BP_SKS_Optic_Bayonet', 'BP_SOCP_Knife_AUS', 'BP_SOCP_Knife_ADF',
                        'BP_VibroBlade_Knife_GC', 'BP_SOCP_Knife_ADF_C', 'BP_SA80Bayonet_C',
                        'BP_Bayonet2000_C', 'BP_AKMBayonet_C', 'BP_G3Bayonet_C', 'BP_M9Bayonet_C',
                        'BP_SKS_Bayonet_C', 'BP_OKC-3S_C', 'BP_VibroBlade_Knife_GC_C', 'BP_MeleeUbop',
                        'BP_BananaClub', 'BP_Droid_Punch', 'BP_MagnaGuard_Punch', 'BP_FAMAS_Bayonet_C',
                        'BP_FAMAS_BayonetRifle_C', 'BP_HK416_Bayonet_C'
                    )
                    UNION ALL
                    SELECT victim
                    FROM deaths_by_attacker
                    WHERE teamkill = 0
                    AND weapon IN (
                        'BP_AK74Bayonet', 'BP_AKMBayonet', 'BP_Bayonet2000', 'BP_G3Bayonet', 'BP_M9Bayonet',
                        'BP_OKC-3S', 'BP_QNL-95_Bayonet', 'BP_SA80Bayonet', 'BP_SKS_Bayonet',
                        'BP_SKS_Optic_Bayonet', 'BP_SOCP_Knife_AUS', 'BP_SOCP_Knife_ADF',
                        'BP_VibroBlade_Knife_GC', 'BP_SOCP_Knife_ADF_C', 'BP_SA80Bayonet_C',
                        'BP_Bayonet2000_C', 'BP_AKMBayonet_C', 'BP_G3Bayonet_C', 'BP_M9Bayonet_C',
                        'BP_SKS_Bayonet_C', 'BP_OKC-3S_C', 'BP_VibroBlade_Knife_GC_C', 'BP_MeleeUbop',
                        'BP_BananaClub', 'BP_Droid_Punch', 'BP_MagnaGuard_Punch', 'BP_FAMAS_Bayonet_C',
                        'BP_FAMAS_BayonetRifle_C', 'BP_HK416_Bayonet_C'
                    )
                ) combined
                GROUP BY victim
                ORDER BY melee_kills DESC
                LIMIT 1
            ),
            melee_kills_by_data AS (
                SELECT
                    attacker,
                    COUNT(*) as melee_kills
                FROM (
                    SELECT attacker
                    FROM wounds_by_victim
                    WHERE teamkill = 0
                    AND weapon IN (
                        'BP_AK74Bayonet', 'BP_AKMBayonet', 'BP_Bayonet2000', 'BP_G3Bayonet', 'BP_M9Bayonet',
                        'BP_OKC-3S', 'BP_QNL-95_Bayonet', 'BP_SA80Bayonet', 'BP_SKS_Bayonet',
                        'BP_SKS_Optic_Bayonet', 'BP_SOCP_Knife_AUS', 'BP_SOCP_Knife_ADF',
                        'BP_VibroBlade_Knife_GC', 'BP_SOCP_Knife_ADF_C', 'BP_SA80Bayonet_C',
                        'BP_Bayonet2000_C', 'BP_AKMBayonet_C', 'BP_G3Bayonet_C', 'BP_M9Bayonet_C',
                        'BP_SKS_Bayonet_C', 'BP_OKC-3S_C', 'BP_VibroBlade_Knife_GC_C', 'BP_MeleeUbop',
                        'BP_BananaClub', 'BP_Droid_Punch', 'BP_MagnaGuard_Punch', 'BP_FAMAS_Bayonet_C',
                        'BP_FAMAS_BayonetRifle_C', 'BP_HK416_Bayonet_C'
                    )
                    UNION ALL
                    SELECT attacker
                    FROM deaths_by_victim
                    WHERE teamkill = 0
                    AND weapon IN (
                        'BP_AK74Bayonet', 'BP_AKMBayonet', 'BP_Bayonet2000', 'BP_G3Bayonet', 'BP_M9Bayonet',
                        'BP_OKC-3S', 'BP_QNL-95_Bayonet', 'BP_SA80Bayonet', 'BP_SKS_Bayonet',
                        'BP_SKS_Optic_Bayonet', 'BP_SOCP_Knife_AUS', 'BP_SOCP_Knife_ADF',
                        'BP_VibroBlade_Knife_GC', 'BP_SOCP_Knife_ADF_C', 'BP_SA80Bayonet_C',
                        'BP_Bayonet2000_C', 'BP_AKMBayonet_C', 'BP_G3Bayonet_C', 'BP_M9Bayonet_C',
                        'BP_SKS_Bayonet_C', 'BP_OKC-3S_C', 'BP_VibroBlade_Knife_GC_C', 'BP_MeleeUbop',
                        'BP_BananaClub', 'BP_Droid_Punch', 'BP_MagnaGuard_Punch', 'BP_FAMAS_Bayonet_C',
                        'BP_FAMAS_BayonetRifle_C', 'BP_HK416_Bayonet_C'
                    )
                ) combined
                GROUP BY attacker
                ORDER BY melee_kills DESC
                LIMIT 1
            ),
            global_stats AS (
                SELECT
                    (SELECT COUNT(*) FROM squadjs.DBLog_Deaths WHERE teamkill = 0 AND time >= %s) as tot_kills,
                    (SELECT COUNT(*) FROM squadjs.DBLog_Revives WHERE time >= %s) as tot_revs,
                    (SELECT COUNT(*) FROM squadjs.DBLog_Matches WHERE startTime >= %s) as tot_match
            )
            SELECT
                (SELECT match_count FROM match_count) as matches,
                (SELECT kills FROM kills_data) as kills,
                (SELECT deaths FROM deaths_data) as deaths,
                (SELECT revives FROM revives_data) as revives,
                (SELECT times_revived FROM times_revived_data) as times_revived,
                (SELECT teamkills FROM teamkills_data) as teamkills,
                (SELECT layerClassName FROM best_game_data) as best_game,
                (SELECT kill_count FROM best_game_data) as best_game_kills,
                (SELECT startTime FROM best_game_data) as best_game_time,
                (SELECT weapon FROM best_weapon_data) as best_weap,
                (SELECT weapon_count FROM best_weapon_data) as best_weap_kills,
                (SELECT victim FROM most_killed_data) as most_killed,
                (SELECT kill_count FROM most_killed_data) as most_killed_count,
                (SELECT attacker FROM most_killed_by_data) as most_killed_by,
                (SELECT kill_count FROM most_killed_by_data) as most_killed_by_count,
                (SELECT victim FROM most_tked_data) as most_tked,
                (SELECT kill_count FROM most_tked_data) as most_tked_count,
                (SELECT attacker FROM most_tked_by_data) as most_tked_by,
                (SELECT kill_count FROM most_tked_by_data) as most_tked_by_count,
                (SELECT victim FROM melee_kills_data) as most_melee,
                (SELECT melee_kills FROM melee_kills_data) as most_melee_count,
                (SELECT attacker FROM melee_kills_by_data) as most_melee_by,
                (SELECT melee_kills FROM melee_kills_by_data) as most_melee_by_count,
                (SELECT tot_kills FROM global_stats) as tot_kills,
                (SELECT tot_revs FROM global_stats) as tot_revs,
                (SELECT tot_match FROM global_stats) as tot_match
            """, (
                steam_id, startTime,  # deaths_by_attacker
                steam_id, startTime,  # deaths_by_victim
                steam_id, startTime,  # wounds_by_attacker
                steam_id, startTime,  # wounds_by_victim
                steam_id, startTime,  # revives_by_reviver
                steam_id, startTime,  # revives_by_victim
                startTime, startTime, startTime  # global stats
            ))

        # Fetch the results
        player_data = await cursor.fetchone()

        # Calculate additional derived stats
        matches = player_data.get('matches') or 0
        player_stats_inner = {
            'steam_id': steam_id,
            'kills': player_data.get('kills') or 0,
            'deaths': player_data.get('deaths') or 0,
            'kills_per_game': (player_data.get('kills') or 0) / (matches if matches > 0 else 1),
            'deaths_per_game': (player_data.get('deaths') or 0) / (matches if matches > 0 else 1),
            'kd': (player_data.get('kills') or 0) / (player_data.get('deaths') if player_data.get('deaths') > 0 else 1),
            'revives': player_data.get('revives') or 0,
            'revives_per_game': (player_data.get('revives') or 0) / (matches if matches > 0 else 1),
            'times_revived': player_data.get('times_revived') or 0,
            'teamkills': player_data.get('teamkills'),
            'teamkills_per_game': (player_data.get('teamkills') or 0) / (matches if matches > 0 else 1),
            'best_game': player_data.get('best_game') or 'None',
            'best_game_kills': player_data.get('best_game_kills') or 0,
            'best_game_time': str(player_data.get('best_game_time')) or 'None',
            'best_weap': player_data.get('best_weap') or 'None',
            'best_weap_kills': player_data.get('best_weap_kills') or 0,
            'most_killed': player_data.get('most_killed'),
            'most_killed_count': player_data.get('most_killed_count') or 0,
            'most_killed_by': player_data.get('most_killed_by'),
            'most_killed_by_count': player_data.get('most_killed_by_count') or 0,
            'most_tked': player_data.get('most_tked'),
            'most_tked_count': player_data.get('most_tked_count') or 0,
            'most_tked_by': player_data.get('most_tked_by'),
            'most_tked_by_count': player_data.get('most_tked_by_count') or 0,
            'most_melee': player_data.get('most_melee'),
            'most_melee_count': player_data.get('most_melee_count') or 0,
            'most_melee_by': player_data.get('most_melee_by'),
            'most_melee_by_count': player_data.get('most_melee_by_count') or 0,
            'matches': matches,
            'tot_kills': player_data.get('tot_kills'),
            'tot_revives': player_data.get('tot_revs'),
            'tot_matches': player_data.get('tot_match')
        }

        embed = await stats_embed(interaction, player_stats_inner, steam_id, default_title)
        await interaction.followup.send(embed=embed)

    # except Exception as err:
    #     await interaction.followup.send(f"Error occurred: {err}", ephemeral=True)


@app_commands.command(name="link-steam", description="Link /stats to Steam ID, copy and paste steam profile URL in!")
async def link_stats(interaction: discord.Interaction, steam_id: str):
    await interaction.response.defer()

    # Steam ID check, no SQL injections here plz
    steam_id = await handle_steam_id(interaction, steam_id)

    if await insert_discord_link(str(interaction.user.id), steam_id):
        await interaction.followup.send(
            f"Your SteamID, {str(steam_id)}, has been linked to your discord! Please try `/stats` with no other input to make sure it works.",
            ephemeral=True)
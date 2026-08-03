import json
from config import *
from .user_stats import *

NO_DATA_TEXT = "No data for this period."

def _list_or_empty(value):
    return value if isinstance(value, list) else []

def _dict_or_empty(value):
    return value if isinstance(value, dict) else {}

async def generate_leaderboard_embed(time_range='daily'):
    """
    Generate a leaderboard embed with flexible time range options.

    Args:
        time_range (str): Options are 'daily', 'monthly', or 'overall'
        title (str, optional): Custom title for the leaderboard.
                                If None, a default title will be used.

    Returns:
        dict: Leaderboard statistics
    """
    # Get current time in UTC
    now = datetime.now(timezone.utc)

    # Determine start time based on time_range
    if time_range == 'daily':
        start_time = now - timedelta(days=1)
        default_title = f"24-Hour Leaderboard"
    elif time_range == 'monthly':
        # Start of the current month
        start_time = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        default_title = f"Monthly Leaderboard ({start_time.strftime('%B %Y')})"
    elif time_range == 'overall':
        # Use a very early start time to capture all-time stats
        start_time = datetime.min.replace(tzinfo=timezone.utc)
        default_title = "All-Time Leaderboard"
    else:
        raise ValueError("Invalid time_range. Must be 'daily', 'monthly', or 'overall'.")

    connection = None

    try:
        # Await the database connection
        connection = await get_database_connection()

        async with connection.cursor() as cursor:
            # Create a comprehensive query for MySQL with time filtering
            await cursor.execute("""
                        WITH
                        kills_data AS (
                            SELECT
                                attacker,
                                COUNT(*) AS kills
                            FROM squadjs.DBLog_Deaths
                            WHERE teamkill = 0
                            AND time >= %s
                            GROUP BY attacker
                            ORDER BY kills DESC
                            LIMIT 10
                        ),
                        deaths_data AS (
                            SELECT
                                victim,
                                COUNT(*) AS deaths
                            FROM squadjs.DBLog_Deaths
                            WHERE teamkill = 0
                            AND time >= %s
                            GROUP BY victim
                            ORDER BY deaths DESC
                            LIMIT 10
                        ),
                        revives_data AS (
                            SELECT
                                reviver,
                                COUNT(*) AS revives
                            FROM squadjs.DBLog_Revives
                            WHERE time >= %s
                            GROUP BY reviver
                            ORDER BY revives DESC
                            LIMIT 10
                        ),
                        teamkills_data AS (
                            SELECT
                                attacker,
                                COUNT(*) AS tkills
                            FROM squadjs.DBLog_Deaths
                            WHERE teamkill = 1
                            AND time >= %s
                            GROUP BY attacker
                            ORDER BY tkills DESC
                            LIMIT 10
                        ),
                        melee_kills_data AS (
                            SELECT
                                attacker,
                                COUNT(*) as melee_kills
                            FROM (
                                SELECT attacker
                                FROM squadjs.DBLog_Wounds
                                WHERE teamkill = 0
                                AND time >= %s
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
                                FROM squadjs.DBLog_Deaths
                                WHERE teamkill = 0
                                AND time >= %s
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
                            LIMIT 11
                        ),
                        overall_stats AS (
                            SELECT
                                COUNT(*) as tot_kills
                            FROM squadjs.DBLog_Deaths
                            WHERE teamkill = 0
                            AND time >= %s
                        ),
                        teamkill_stats AS (
                            SELECT
                                COUNT(*) as tot_tkills
                            FROM squadjs.DBLog_Deaths
                            WHERE teamkill = 1
                            AND time >= %s
                        ),
                        melee_stats AS (
                            SELECT
                                COUNT(*) as tot_mkills
                            FROM (
                                SELECT attacker
                                FROM squadjs.DBLog_Wounds
                                WHERE teamkill = 0
                                AND time >= %s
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
                                FROM squadjs.DBLog_Deaths
                                WHERE teamkill = 0
                                AND time >= %s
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
                        ),
                        revive_stats AS (
                            SELECT
                                COUNT(*) as tot_revs
                            FROM squadjs.DBLog_Revives
                            WHERE time >= %s
                        ),
                        match_stats AS (
                            SELECT
                                COUNT(*) as tot_match
                            FROM squadjs.DBLog_Matches
                            WHERE startTime >= %s
                        ),
                        player_stats AS (
                            SELECT COUNT(DISTINCT player_id) as tot_players
                            FROM (
                                SELECT attacker as player_id FROM DBLog_Deaths
                                WHERE time >= %s
                                UNION ALL
                                SELECT victim FROM DBLog_Deaths
                                WHERE time >= %s
                            ) t
                        ),
                        discord_link_stats AS (
                            SELECT
                                COUNT(*) as disc_links
                            FROM squadjs.discord_link
                        )
                        SELECT
                            JSON_OBJECT(
                                'kills_data', (
                                    SELECT JSON_ARRAYAGG(
                                        JSON_OBJECT(
                                            'attacker', attacker,
                                            'kills', kills
                                        )
                                    )
                                    FROM kills_data
                                ),
                                'deaths_data', (
                                    SELECT JSON_ARRAYAGG(
                                        JSON_OBJECT(
                                            'victim', victim,
                                            'deaths', deaths
                                        )
                                    )
                                    FROM deaths_data
                                ),
                                'revives_data', (
                                    SELECT JSON_ARRAYAGG(
                                        JSON_OBJECT(
                                            'reviver', reviver,
                                            'revives', revives
                                        )
                                    )
                                    FROM revives_data
                                ),
                                'teamkills_data', (
                                    SELECT JSON_ARRAYAGG(
                                        JSON_OBJECT(
                                            'attacker', attacker,
                                            'tkills', tkills
                                        )
                                    )
                                    FROM teamkills_data
                                ),
                                'melee_kills_data', (
                                    SELECT JSON_ARRAYAGG(
                                        JSON_OBJECT(
                                            'attacker', attacker,
                                            'melee_kills', melee_kills
                                        )
                                    )
                                    FROM melee_kills_data
                                ),
                                'overall_stats', (
                                    SELECT JSON_OBJECT(
                                        'tot_kills', tot_kills
                                    )
                                    FROM overall_stats
                                ),
                                'teamkill_stats', (
                                    SELECT JSON_OBJECT(
                                        'tot_tkills', tot_tkills
                                    )
                                    FROM teamkill_stats
                                ),
                                'melee_stats', (
                                    SELECT JSON_OBJECT(
                                        'tot_mkills', tot_mkills
                                    )
                                    FROM melee_stats
                                ),
                                'revive_stats', (
                                    SELECT JSON_OBJECT(
                                        'tot_revs', tot_revs
                                    )
                                    FROM revive_stats
                                ),
                                'match_stats', (
                                    SELECT JSON_OBJECT(
                                        'tot_match', tot_match
                                    )
                                    FROM match_stats
                                ),
                                'player_stats', (
                                    SELECT JSON_OBJECT(
                                        'tot_players', tot_players
                                    )
                                    FROM player_stats
                                ),
                                'discord_link_stats', (
                                    SELECT JSON_OBJECT(
                                        'disc_links', disc_links
                                    )
                                    FROM discord_link_stats
                                )
                            ) as stats
                        """, tuple([start_time] * 14))

            # Fetch the results
            row = await cursor.fetchone()
            stats_json = row.get('stats') if row else None
            result = json.loads(stats_json) if stats_json else {}

            # Create the embed
            embed = discord.Embed(
                title=f"Leaderboard: {default_title}",
                description=LEADERBOARD_DESCRIPTION,
                color=0xff0000
            )

            # Kills column
            column1 = ""
            for i, kill_data in enumerate(_list_or_empty(result.get('kills_data')), 1):
                if kill_data['attacker'] != "None":
                    column1 += f"**#{i}** {await get_battlemetrics_username(kill_data['attacker'])} : {'{:,}'.format(kill_data['kills'])}\n"
            column1 = column1 or NO_DATA_TEXT

            # Deaths column
            column2 = ""
            for i, death_data in enumerate(_list_or_empty(result.get('deaths_data')), 1):
                if death_data['victim'] != "None":
                    column2 += f"**#{i}** {await get_battlemetrics_username(death_data['victim'])} : {'{:,}'.format(death_data['deaths'])}\n"
            column2 = column2 or NO_DATA_TEXT

            # Revives column
            column3 = ""
            for i, revive_data in enumerate(_list_or_empty(result.get('revives_data')), 1):
                if revive_data['reviver'] != "None":
                    column3 += f"**#{i}** {await get_battlemetrics_username(revive_data['reviver'])} : {'{:,}'.format(revive_data['revives'])}\n"
            column3 = column3 or NO_DATA_TEXT

            # Add these first three fields
            embed.add_field(name="__**Kills**__", value=column1, inline=True)
            embed.add_field(name="__**Deaths**__", value=column2, inline=True)
            embed.add_field(name="__**Revives**__", value=column3, inline=True)

            # Add a blank field
            embed.add_field(name="\u200b", value="\u200b", inline=False)

            # Teamkills column
            column4 = ""
            for i, tk_data in enumerate(_list_or_empty(result.get('teamkills_data')), 1):
                if tk_data['attacker'] != "None":
                    column4 += f"**#{i}** {await get_battlemetrics_username(tk_data['attacker'])} : {'{:,}'.format(tk_data['tkills'])}\n"
            column4 = column4 or NO_DATA_TEXT

            # Melee kills column
            column5 = ""
            for i, melee_data in enumerate(_list_or_empty(result.get('melee_kills_data'))[:10], 1):
                if melee_data['attacker'] != "None":
                    column5 += f"**#{i}** {await get_battlemetrics_username(melee_data['attacker'])} : {'{:,}'.format(melee_data['melee_kills'])}\n"
            column5 = column5 or NO_DATA_TEXT

            # Server stats column
            overall_stats = _dict_or_empty(result.get('overall_stats'))
            teamkill_stats = _dict_or_empty(result.get('teamkill_stats'))
            melee_stats = _dict_or_empty(result.get('melee_stats'))
            revive_stats = _dict_or_empty(result.get('revive_stats'))
            match_stats = _dict_or_empty(result.get('match_stats'))
            player_stats_data = _dict_or_empty(result.get('player_stats'))
            discord_link_stats = _dict_or_empty(result.get('discord_link_stats'))

            column6 = ""
            column6 += f"Total Kills: {'{:,}'.format(overall_stats.get('tot_kills', 0))}\n"
            column6 += f"Total TKs: {'{:,}'.format(teamkill_stats.get('tot_tkills', 0))}\n"
            column6 += f"Total Melees: {'{:,}'.format(melee_stats.get('tot_mkills', 0))}\n"
            column6 += f"Total Revives: {'{:,}'.format(revive_stats.get('tot_revs', 0))}\n"
            column6 += f"Total Matches: {'{:,}'.format(match_stats.get('tot_match', 0))}\n"
            column6 += f"Unique Players: {'{:,}'.format(player_stats_data.get('tot_players', 0))}\n"
            column6 += f"/link-steam Users: {'{:,}'.format(discord_link_stats.get('disc_links', 0))}\n"

            # Add remaining fields
            embed.add_field(name="__**TKS**__", value=column4, inline=True)
            embed.add_field(name="__**Melee Kills**__", value=column5, inline=True)
            embed.add_field(name="__**Server Stats**__", value=column6, inline=True)

            embed.add_field(name="\u200b", value="Made by <@395655724354502657>", inline=False)

            return embed

    except Exception as e:
        print(f"Error in generate_leaderboard_embed ({time_range}): {e}")
        return discord.Embed(title="Error", description=f"Could not generate {time_range} leaderboard.")
    finally:
        # Always close the connection
        if connection:
            connection.close()

async def leaderboards(bot: discord.Client, overall_channel, monthly_channel, daily_channel):
    print("Leaderboard Starting")

    # Run leaderboard generations concurrently
    overall_embed, monthly_embed, daily_embed = await asyncio.gather(
        generate_leaderboard_embed(time_range='overall'),
        generate_leaderboard_embed(time_range='monthly'),
        generate_leaderboard_embed(time_range='daily')
    )

    channel1 = bot.get_channel(overall_channel)
    channel2 = bot.get_channel(monthly_channel)
    channel3 = bot.get_channel(daily_channel)

    await channel1.send(embed=overall_embed)
    await channel2.send(embed=monthly_embed)
    await channel3.send(embed=daily_embed)
    print(f"Leaderboard Printed")

def setup(bot):
    bot.tree.add_command(player_stats)
    bot.tree.add_command(link_stats)

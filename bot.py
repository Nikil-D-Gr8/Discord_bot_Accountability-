import os
import asyncio
from datetime import datetime, timedelta, timezone

import discord
from supabase import create_client

from dotenv import load_dotenv
load_dotenv()

# =========================
# ENV
# =========================
BOT_TOKEN = os.environ["BOT_TOKEN"]
CHANNEL_ID = int(os.environ["CHANNEL_ID"])
SUPABASE_URL = os.environ["SUPABASE_URL"]
SUPABASE_KEY = os.environ["SUPABASE_KEY"]
MODE = os.environ["MODE"]

IST = timezone(timedelta(hours=5, minutes=30))

# =========================
# INIT
# =========================
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)

intents = discord.Intents.default()
intents.messages = True
intents.message_content = True

client = discord.Client(intents=intents)


# =========================
# TIME RANGE
# =========================
def get_yesterday_range():
    now_ist = datetime.now(IST)
    today_midnight = now_ist.replace(hour=0, minute=0, second=0, microsecond=0)
    yesterday_midnight = today_midnight - timedelta(days=1)

    return (
        yesterday_midnight.astimezone(timezone.utc),
        today_midnight.astimezone(timezone.utc),
    )


# =========================
# DB FUNCTIONS
# =========================
def fetch_users():
    return supabase.table("users").select("*").execute().data


def insert_user(user_id):
    today = datetime.now(IST).date().isoformat()

    supabase.table("users").insert({
        "discord_id": user_id,
        "current_streak": 1,
        "max_streak": 1,
        "total_misses": 0,
        "last_active_date": today
    }).execute()


def update_active_user(user):
    new_streak = user["current_streak"] + 1
    today = datetime.now(IST).date().isoformat()

    supabase.table("users").update({
        "current_streak": new_streak,
        "max_streak": max(user["max_streak"], new_streak),
        "last_active_date": today
    }).eq("discord_id", user["discord_id"]).execute()


def update_missed_user(user):
    supabase.table("users").update({
        "current_streak": 0,
        "total_misses": user["total_misses"] + 1
    }).eq("discord_id", user["discord_id"]).execute()


# =========================
# DISCORD LOGIC
# =========================
async def get_active_users(channel):
    start, end = get_yesterday_range()
    active = set()

    async for msg in channel.history(after=start, before=end, limit=None):
        if msg.author.bot:
            continue
        active.add(str(msg.author.id))

    return active


async def reminder(channel):
    users = fetch_users()
    if not users:
        return

    mentions = " ".join([f"<@{u['discord_id']}>" for u in users])

    await channel.send(
        f"📚 Reminder!\n\nReport what DSA topics you studied today.\n\n{mentions}"
    )


async def midnight(channel):
    active_users = await get_active_users(channel)
    db_users = fetch_users()

    # Insert new users
    for user_id in active_users:
        if not any(u["discord_id"] == user_id for u in db_users):
            insert_user(user_id)

    db_users = fetch_users()
    missed = []

    for user in db_users:
        if user["discord_id"] in active_users:
            update_active_user(user)
        else:
            update_missed_user(user)
            missed.append(user["discord_id"])

    updated = fetch_users()
    leaderboard = sorted(updated, key=lambda x: x["current_streak"], reverse=True)

    streak_table = "\n".join([
        f"<@{u['discord_id']}> — 🔥 {u['current_streak']} (Max: {u['max_streak']})"
        for u in leaderboard
    ])

    if missed:
        missed_mentions = " ".join([f"<@{uid}>" for uid in missed])
        await channel.send(
            f"⏰ Midnight Check Complete\n\nMissed Today:\n{missed_mentions}\n\n📊 Streaks:\n{streak_table}"
        )
    else:
        await channel.send(
            f"🎉 Everyone reported yesterday!\n\n📊 Streaks:\n{streak_table}"
        )


# =========================
# MAIN
# =========================
@client.event
async def on_ready():
    channel = client.get_channel(CHANNEL_ID)

    if MODE == "reminder":
        await reminder(channel)
    elif MODE == "midnight":
        await midnight(channel)

    await client.close()


if __name__ == "__main__":
    asyncio.run(client.start(BOT_TOKEN))

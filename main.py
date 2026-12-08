import os
import discord
from discord.ext import commands
import google.generativeai as genai
from PIL import Image
import io
import asyncio
import wavelink
import re
import datetime

TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=GEMINI_KEY)

chat_model = genai.GenerativeModel("gemini-2.5-flash")
image_model = genai.GenerativeModel("gemini-2.5-flash-image")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True
intents.presences = True

bot = commands.Bot(command_prefix="!", intents=intents)
memory = {}
warns_db = {}
BAD_WORDS = ["bkl", "mc", "bc", "chutiya", "madarchod"]

def get_history(user_id):
    return memory.setdefault(user_id, [])

def is_immune(member):
    if not isinstance(member, discord.Member):
        return False
    guild = member.guild
    if member.id == guild.owner_id:
        return True
    owner = guild.owner
    if owner is None:
        return False
    owner_top = max(owner.roles, key=lambda r: r.position)
    member_top = max(member.roles, key=lambda r: r.position)
    if member_top.position >= owner_top.position:
        return True
    return False

def parse_time(s: str):
    m = re.match(r"(\d+)([smhd])", s.lower())
    if not m:
        return None
    val, unit = int(m.group(1)), m.group(2)
    mult = {"s": 1, "m": 60, "h": 3600, "d": 86400}[unit]
    return val * mult

async def add_warn(member, reason, channel):
    warns_db[member.id] = warns_db.get(member.id, 0) + 1
    count = warns_db[member.id]
    await channel.send(f"⚠️ {member.mention} got Warn {count}/3 - Reason: {reason}")
    if count >= 3:
        warns_db[member.id] = 0
        try:
            await member.timeout(datetime.timedelta(minutes=30), reason="3 Warns - Auto Mute")
            await channel.send(f"🔇 {member.mention} has been auto-muted for **30 min** for 3 Warns.")
        except Exception as e:
            await channel.send(f"Could not mute: {e}")

@bot.event
async def on_ready():
    print(f"STARK ONLINE - {bot.user}")
    await bot.change_presence(activity=discord.Game(name="!help | STARK AI"))
    nodes = [
        wavelink.Node(uri="http://lavalink.jirayu.net:1355", password="youshallnotpass"),
    ]
    try:
        await wavelink.Pool.connect(client=bot, nodes=nodes)
        print("LAVALINK CONNECTED")
    except Exception as e:
        print(f"Lavalink fail: {e}")

@bot.event
async def on_message(message):
    if message.author.bot:
        return
    if not is_immune(message.author):
        low = message.content.lower()
        if any(w in low for w in BAD_WORDS):
            try:
                await message.delete()
            except:
                pass
            await add_warn(message.author, "Bad word / Abuse", message.channel)
            return
    is_reply_to_bot = False
    if message.reference and message.reference.message_id:
        try:
            replied = await message.channel.fetch_message(message.reference.message_id)
            if replied.author == bot.user:
                is_reply_to_bot = True
        except:
            pass
    if bot.user in message.mentions or is_reply_to_bot or message.content.startswith("!ask"):
        async with message.channel.typing():
            prompt = message.content.replace("!ask", "").strip()
            if not prompt and message.attachments:
                prompt = "Tell me about this image"
            if not prompt:
                prompt = "Hi"
            hist = get_history(message.author.id)
            hist.append(f"User: {prompt}")
            full_prompt = "You are STARK, a cool friend who replies in English. Give short, funny and fast replies.\n" + "\n".join(hist[-10:])
            try:
                if message.attachments:
                    img_data = await message.attachments[0].read()
                    img = Image.open(io.BytesIO(img_data))
                    res = chat_model.generate_content([full_prompt, img])
                else
                bot.run(TOKEN)

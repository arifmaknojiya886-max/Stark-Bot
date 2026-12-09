import os
import discord
from discord.ext import commands
import google.generativeai as genai
from PIL import Image
import io
import re
import datetime
import requests
import urllib.parse

TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=GEMINI_KEY)

# LATEST GEMINI - Meta AI jaisa fast + sahi
chat_model = genai.GenerativeModel("gemini-3.5-flash-lite")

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

async def send_long_reply(target, text):
    text = str(text)
    for i in range(0, len(text), 1900):
        await target.reply(text[i:i+1900]) if hasattr(target, 'reply') else await target.send(text[i:i+1900])
        if i + 1900 < len(text):
            import asyncio
            await asyncio.sleep(0.5)

# LIVE SEARCH - Wikipedia Summary wala - isme date pakki hoti hai, 409 / 404 safe
def search_web(query):
    try:
        q = query.lower()
        for w in ["release", "date", "kab", "movie", "film", "ka", "ki", "kya", "hai", "avengers", "when", "is", "the"]:
            q = re.sub(r"\b" + w + r"\b", "", q)
        q = re.sub(r"\s+", " ", q).strip()
        if not q:
            q = query
        s_url = f"https://en.wikipedia.org/w/api.php?action=query&format=json&list=search&srsearch={urllib.parse.quote(q)}&srlimit=1"
        s_r = requests.get(s_url, headers={"User-Agent": "STARK-Bot"}, timeout=8)
        if s_r.status_code == 200:
            results = s_r.json().get("query", {}).get("search", [])
            if results:
                title = results[0].get("title", "")
                if title:
                    sum_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(title)}"
                    sum_r = requests.get(sum_url, headers={"User-Agent": "STARK-Bot"}, timeout=8)
                    if sum_r.status_code == 200:
                        extract = sum_r.json().get("extract", "")
                        if extract:
                            return extract[:1000]
        # Fallback - DuckDuckGo
        url = f"https://api.duckduckgo.com/?q={urllib.parse.quote(query)}&format=json&no_html=1&skip_disambig=1"
        r = requests.get(url, headers={"User-Agent": "STARK-Bot"}, timeout=8)
        if r.status_code == 200:
            text = r.json().get("AbstractText", "")
            if text:
                return text
    except:
        pass
    return ""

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
            await channel.send(f"Could not mute: {str(e)[:500]}")

@bot.event
async def on_ready():
    print(f"STARK ONLINE - {bot.user}")
    await bot.change_presence(activity=discord.Game(name="!help | STARK AI"))
    print("LAVALINK DISABLED - Music off for now")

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
            prompt = re.sub(r"<@!?\d+>", "", prompt).strip().replace("@STARK", "").replace("@Stark", "").replace("@stark", "").strip()
            if not prompt and message.attachments:
                prompt = "Tell me about this image"
            if not prompt:
                prompt = "Hi"
            hist = get_history(message.author.id)
            hist.append(f"User: {prompt}")

            # LIVE SEARCH - date / news / score / price pe live info lao
            live_keywords = ["release", "date", "kab", "news", "score", "price", "latest", "abhi", "today", "aaj", "kal", "hoga", "kab hai", "kya hai", "kaun", "kitne", "kahan", "when", "doomsday", "avengers"]
            live_info = ""
            if any(k in prompt.lower() for k in live_keywords):
                live_info = search_web(prompt)

            full_prompt = (
                "You are STARK, exactly like Meta AI living inside Discord. "
                "You are helpful, intelligent, friendly, honest and a bit funny. "
                "Answer every question correctly like Meta AI does - coding, study, tech, life, jokes, motivation, English/Hindi, movies, sports, news, anything. "
                "If user asks in Hindi/Hinglish, reply in same Hinglish. If user asks in English, reply in English. "
                "Give clear, correct and complete answers in under 2000 words, not just 1 line. Use examples when needed. "
                "Use this LIVE INFO if available, do not guess old dates: " + live_info + " "
                "NEVER GUESS: If LIVE INFO is empty and you are not 100% sure about a date, news, score or recent event, clearly say 'I am not sure, my knowledge may be old, please check official source' - DO NOT invent a date or fact. "
                "Be direct, no extra bakwaas, no long error messages. "
                "If user sends code, fix it and explain in simple words. "
                "If user sends an image, describe it and answer about it. "
                "Remember previous chat and reply in context, so user can reply to your reply and continue talking like a real conversation. "
                "Keep tone like a smart best friend, not like a robot. "
                "Chat history:\n" + "\n".join(hist[-15:])
            )
            try:
                if message.attachments:
                    img_data = await message.attachments[0].read()
                    img = Image.open(io.BytesIO(img_data))
                    res = chat_model.generate_content([full_prompt, img])
                else:
                    res = chat_model.generate_content(full_prompt)
                reply = res.text
                hist.append(f"STARK: {reply}")
                await send_long_reply(message, reply)
            except Exception as e:
                if "429" in str(e) or "quota" in str(e).lower():
                    await message.reply("Chat limit for today is over, try again after some time.")
                elif "404" in str(e):
                    await message.reply("Model update ho raha hai, thodi der baad try karo.")
                else:
                    await message.reply(f"Error: {str(e)[:200]}")
        # DOUBLE REPLY FIX - !ask ko yahi handle kiya, dobara command me mat bhejo
        if message.content.startswith("!ask"):
            return
    await bot.process_commands(message)

@bot.command()
async def ping(ctx):
    await ctx.send(f"Pong! {round(bot.latency*1000)}ms - STARK is ready.")

@bot.command()
@commands.has_permissions(kick_members=True)
async def kick(ctx, member: discord.Member, *, reason="No reason"):
    if is_immune(member):
        return await ctx.send("This user is Owner / equal to Owner, cannot use power on them.")
    await member.kick(reason=reason)
    await ctx.send(f"👢 {member.mention} kicked - {reason}")

@bot.command()
@commands.has_permissions(ban_members=True)
async def ban(ctx, member: discord.Member, *, reason="No reason"):
    if is_immune(member):
        return await ctx.send("This user is Owner / equal to Owner, cannot use power on them.")
    await member.ban(reason=reason)
    await ctx.send(f"🔨 {member.mention} banned - {reason}")

@bot.command()
@commands.has_permissions(moderate_members=True)
async def mute(ctx, member: discord.Member, duration="10m", *, reason="No reason"):
    if is_immune(member):
        return await ctx.send("This user is Owner / equal to Owner, cannot use power on them.")
    secs = parse_time(duration)
    if secs is None:
        return await ctx.send("Write time like this: `!mute @user 10m reason` / `1h` / `1d` / `30s`")
    await member.timeout(datetime.timedelta(seconds=secs), reason=reason)
    await ctx.send(f"🔇 {member.mention} muted for **{duration}** - {reason}")

@bot.command()
@commands.has_permissions(moderate_members=True)
async def unmute(ctx, member: discord.Member):
    await member.timeout(None)
    await ctx.send(f"🔊 {member.mention} unmuted.")

@bot.command()
@commands.has_permissions(moderate_members=True)
async def warn(ctx, member: discord.Member, *, reason="No reason"):
    if is_immune(member):
        return await ctx.send("This user is Owner / equal to Owner, cannot use power on them.")
    await add_warn(member, reason, ctx.channel)

@bot.command()
async def play(ctx, *, query):
    await ctx.send("🎵 Music is currently under maintenance. Please try again later.")

@bot.command()
async def skip(ctx):
    await ctx.send("🎵 Music is currently under maintenance.")

@bot.command()
async def stop(ctx):
    await ctx.send("🎵 Music is currently under maintenance.")

@bot.command()
async def queue(ctx):
    await ctx.send("🎵 Music is currently under maintenance.")

@bot.command()
async def online(ctx):
    total = len(ctx.guild.members)
    online_c = sum(1 for m in ctx.guild.members if m.status != discord.Status.offline)
    await ctx.send(f"🟢 **Online:** {online_c} / {total}\n👥 Total Members: {total}")

bot.run(TOKEN)

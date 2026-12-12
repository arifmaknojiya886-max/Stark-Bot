import os
import discord
from discord.ext import commands
from PIL import Image
import io
import re
import requests
import urllib.parse
import asyncio
from flask import Flask
import threading
from datetime import timedelta

TOKEN = os.getenv("DISCORD_TOKEN")

# ========== GRAY COUNTER API - Connected via MacroDroid POST ==========
app = Flask(__name__)
gray_today = 0
gray_total = 0

@app.route('/add', methods=['POST'])
def add_gray():
    global gray_today, gray_total
    gray_today += 1
    gray_total += 1
    return str(gray_today)

@app.route('/today')
def today_gray():
    return str(gray_today)

@app.route('/count')
def count_gray():
    return str(gray_total)

def run_api():
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 8080)))

threading.Thread(target=run_api, daemon=True).start()
# ========== API END ==========

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True
intents.presences = True

bot = commands.Bot(command_prefix="!", intents=intents)
memory = {}
warns = {}

def get_history(user_id):
    return memory.setdefault(user_id, [])

async def send_long_reply(target, text):
    text = str(text)
    for i in range(0, len(text), 1900):
        await target.reply(text[i:i+1900]) if hasattr(target, 'reply') else await target.send(text[i:i+1900])
        if i + 1900 < len(text):
            await asyncio.sleep(0.5)

def search_web(query):
    try:
        q = query.lower()
        for w in ["release", "date", "movie", "film", "when", "is", "the", "avengers"]:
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
    except:
        pass
    return ""

def get_lang_instruction(prompt):
    p = prompt.lower()
    hindi_words = ["tu", "tum", "kya", "kaise", "kab", "kahan", "kyu", "kyun", "mere", "mera", "tera", "uska", "bata", "batao", "kar", "sakta", "sakte", "hai", "hoga", "chahiye", "kaisa", "kitna", "kis", "liye", "aur", "bhi", "karo", "karke", "abe", "bhai", "yaar"]
    if any("\u0900" <= c <= "\u097F" for c in prompt):
        return "CRITICAL: User wrote in Hindi (Devanagari). Reply ONLY in Hindi Devanagari. Do NOT use English."
    if any(w in p.split() for w in hindi_words):
        return "CRITICAL: User wrote in Hinglish (Hindi in Roman script). Reply ONLY in Hinglish - Hindi words in Roman English letters like 'tu, kya, kar sakta hai'. Do NOT reply in pure English."
    if any(w in p.split() for w in ["kay", "kasa", "kuthe", "kadi", "kahi"]):
        return "CRITICAL: User wrote in Marathi. Reply ONLY in Marathi."
    return "CRITICAL: Reply in the exact same language and script the user used. Do NOT switch to English."

def ask_ai(prompt, history):
    messages = [
        {"role": "system", "content": (
            "You are STARK, exactly like ChatGPT living inside Discord. "
            "You are helpful, intelligent, friendly, honest and a bit funny. "
            "Answer every question correctly like ChatGPT does - coding, study, tech, life, jokes, motivation, English, movies, sports, news, anything. "
            "Detect the language the user is speaking in - Hindi, Hinglish, English, Marathi, Gujarati, Bengali, Tamil, Telugu, Urdu, or any other language - and ALWAYS reply in that exact same language. Never switch to English if user asked in another language. "
            "If user roasts you or teases you, do NOT say 'I can't help'. Roast back playfully in the same language, funny and savage but clean, like a best friend. Never be boring or formal. "
            "Give clear, correct and complete answers in under 2000 words, not just 1 line. Use examples when needed. "
            "NEVER GUESS: If you are not 100% sure about a date, news, score or recent event, clearly say 'I am not sure, my knowledge may be old, please check official source' - DO NOT invent a date or fact. "
            "Be direct, no extra nonsense, no long error messages. "
            "If user sends code, fix it and explain in simple words. "
            "Remember previous chat and reply in context, so user can reply to your reply and continue talking like a real conversation. "
            "Keep tone like a smart best friend, not like a robot."
        )}
    ]
    for h in history[-6:]:
        if h.startswith("User: "):
            messages.append({"role": "user", "content": h[6:][:500]})
        elif h.startswith("STARK: "):
            messages.append({"role": "assistant", "content": h[7:][:500]})
    messages.append({"role": "user", "content": prompt})
    try:
        api_key = os.getenv("POLLINATIONS_API_KEY")
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        # With API Key - Uses authenticated API, no 45 sec limit, no 503
        r = requests.post(
            "https://text.pollinations.ai/openai",
            headers=headers,
            json={"model": "openai", "messages": messages},
            timeout=40
        )
        if r.status_code == 200:
            try:
                data = r.json()
                if isinstance(data, dict) and "choices" in data:
                    return data["choices"][0]["message"]["content"]
            except:
                pass
            if r.text.strip():
                return r.text.strip()
        # Backup - Classic API, no model param
        simple = prompt[:1000]
        r2 = requests.get(f"https://text.pollinations.ai/{urllib.parse.quote(simple)}", headers={"User-Agent": "STARK-Bot"}, timeout=30)
        if r2.status_code == 200 and r2.text.strip():
            return r2.text.strip()
        return f"ERROR:{r.status_code} {r.text[:200]}"
    except Exception as e:
        return str(e)

@bot.event
async def on_ready():
    print(f"STARK ONLINE - {bot.user}")
    await bot.change_presence(activity=discord.Game(name="!ask | STARK AI"))

@bot.event
async def on_message(message):
    if message.author.bot:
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
            live_keywords = ["release", "date", "news", "score", "price", "latest", "today", "tomorrow", "when", "doomsday", "avengers"]
            live_info = ""
            if any(k in prompt.lower() for k in live_keywords):
                live_info = search_web(prompt)
            if live_info:
                prompt = prompt + f"\n\nUse this LIVE INFO, do not guess: {live_info}"
            prompt = prompt + f"\n\n{get_lang_instruction(prompt)}"
            try:
                reply = ask_ai(prompt, hist)
                if reply.startswith("ERROR:"):
                    await message.reply(f"Error: {reply[:200]}")
                else:
                    hist.append(f"STARK: {reply}")
                    await send_long_reply(message, reply)
            except Exception as e:
                await message.reply(f"Error: {str(e)[:200]}")
        if message.content.startswith("!ask"):
            return
    await bot.process_commands(message)

# ========== GRAY + UTILITY ==========
@bot.command()
async def ping(ctx):
    await ctx.send(f"Pong! {round(bot.latency*1000)}ms - STARK is ready.")

@bot.command()
async def gray(ctx):
    await ctx.send(f"Today's Gray Count: {gray_today} | Total: {gray_total}")

@bot.command()
async def graytoday(ctx):
    await ctx.send(f"Today's Gray Count: {gray_today}")

@bot.command()
async def online(ctx):
    online = sum(1 for m in ctx.guild.members if m.status != discord.Status.offline)
    await ctx.send(f"Currently Online: {online} / Total: {ctx.guild.member_count}")

# ========== PUNISHMENT - Owner Immunity ==========
def is_immune(member):
    # Owner and members with equal or higher role than owner are immune
    if member.id == member.guild.owner_id:
        return True
    owner = member.guild.owner
    if owner and member.top_role >= owner.top_role:
        return True
    return False

@bot.command()
async def warn(ctx, member: discord.Member, *, reason="No reason"):
    if is_immune(member):
        await ctx.send("Cannot warn this user, this user is owner level.")
        return
    warns[member.id] = warns.get(member.id, 0) + 1
    count = warns[member.id]
    await ctx.send(f"{member.mention} got Warn {count}/3 - Reason: {reason}")
    if count >= 3:
        try:
            await member.timeout(timedelta(minutes=30), reason="3 warns - Auto Mute")
            await ctx.send(f"{member.mention} got 3 warns, auto muted for 30 minutes.")
            warns[member.id] = 0
        except Exception as e:
            await ctx.send(f"Could not mute: {e}")

@bot.command()
async def kick(ctx, member: discord.Member, *, reason="No reason"):
    if is_immune(member):
        await ctx.send("Cannot kick this user, this user is owner level.")
        return
    await member.kick(reason=reason)
    await ctx.send(f"{member.mention} kicked - {reason}")

@bot.command()
async def ban(ctx, member: discord.Member, *, reason="No reason"):
    if is_immune(member):
        await ctx.send("Cannot ban this user, this user is owner level.")
        return
    await member.ban(reason=reason)
    await ctx.send(f"{member.mention} banned - {reason}")

@bot.command()
async def mute(ctx, member: discord.Member, duration: str = None, *, reason="No reason"):
    if is_immune(member):
        await ctx.send("Cannot mute this user, this user is owner level.")
        return
    # Duration format: 10m, 1h, 1d or empty = unlimited (timeout max 28 days)
    if duration is None:
        await member.timeout(timedelta(days=28), reason=reason)
        await ctx.send(f"{member.mention} muted for unlimited time - {reason}")
        return
    try:
        num = int(duration[:-1])
        unit = duration[-1].lower()
        if unit == "m":
            delta = timedelta(minutes=num)
        elif unit == "h":
            delta = timedelta(hours=num)
        elif unit == "d":
            delta = timedelta(days=num)
        else:
            delta = timedelta(minutes=num)
        await member.timeout(delta, reason=reason)
        await ctx.send(f"{member.mention} muted for {duration} - {reason}")
    except:
        await ctx.send("Use format like: !mute @user 10m reason / !mute @user 1h reason / !mute @user reason")

@bot.command()
async def unmute(ctx, member: discord.Member):
    await member.timeout(None)
    await ctx.send(f"{member.mention} unmuted.")

bot.run(TOKEN)

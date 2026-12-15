import os
import discord
from discord.ext import commands
import re
import requests
import urllib.parse
import asyncio
from flask import Flask, jsonify
import threading
from datetime import timedelta, datetime, date
import edge_tts
import imageio_ffmpeg
import yt_dlp

FFMPEG_EXE = imageio_ffmpeg.get_ffmpeg_exe()
print(f"FFMPEG PATH: {FFMPEG_EXE}")

TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")

app = Flask(__name__)
gray_today = 0
gray_total = 0
last_reset_date = date.today()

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

@app.route('/status')
def status_gray():
    return jsonify({"today": gray_today, "week_total": gray_total})

@app.route('/reset_today', methods=['POST'])
def reset_today_api():
    global gray_today
    gray_today = 0
    return jsonify({"today": gray_today, "week_total": gray_total})

@app.route('/reset_week', methods=['POST'])
def reset_week_api():
    global gray_today, gray_total
    gray_today = 0
    gray_total = 0
    return jsonify({"today": gray_today, "week_total": gray_total})

def auto_reset_gray():
    global gray_today, gray_total, last_reset_date
    while True:
        now_ist = datetime.utcnow() + timedelta(hours=5, minutes=30)
        today = now_ist.date()
        if today != last_reset_date:
            if today.weekday() == 6:
                gray_today = 0
                gray_total = 0
                print(f"WEEKLY RESET - {today}")
            else:
                gray_today = 0
                print(f"DAILY RESET - {today}, week_total={gray_total}")
            last_reset_date = today
        threading.Event().wait(60)

threading.Thread(target=auto_reset_gray, daemon=True).start()

def run_api():
    app.run(host='0.0.0.0', port=int(os.environ.get("PORT", 8080)))

threading.Thread(target=run_api, daemon=True).start()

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
        return "CRITICAL: User wrote in Hindi (Devanagari). Reply ONLY in Hindi Devanagari."
    if any(w in p.split() for w in hindi_words):
        return "CRITICAL: User wrote in Hinglish. Reply ONLY in Hinglish."
    return "CRITICAL: Reply in the exact same language and script the user used."

def ask_ai(prompt, history):
    if not GEMINI_KEY:
        return "ERROR: GEMINI_API_KEY is not set."
    system_prompt = "You are STARK, exactly like ChatGPT living inside Discord. You are helpful, intelligent, friendly, honest and a bit funny. Detect the language the user is speaking in and ALWAYS reply in that exact same language. If user roasts you, roast back playfully in same language, clean. Give clear, correct answers. NEVER GUESS dates or facts, say you are not sure if unsure."
    contents = []
    contents.append({"role": "user", "parts": [{"text": system_prompt + "\n\nNow you are STARK."}]})
    contents.append({"role": "model", "parts": [{"text": "Understood, I am STARK."}]})
    for h in history[-6:]:
        if h.startswith("User: "):
            contents.append({"role": "user", "parts": [{"text": h[6:][:500]}]})
        elif h.startswith("STARK: "):
            contents.append({"role": "model", "parts": [{"text": h[7:][:500]}]})
    contents.append({"role": "user", "parts": [{"text": prompt}]})
    for model in ["gemini-4-hydrogen", "gemini-2.0-flash", "gemini-1.5-flash"]:
        try:
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={GEMINI_KEY}"
            r = requests.post(url, headers={"Content-Type": "application/json"}, json={"contents": contents, "generationConfig": {"temperature": 0.8, "maxOutputTokens": 2000}}, timeout=40)
            if r.status_code == 200:
                return r.json()["candidates"][0]["content"]["parts"][0]["text"]
            if r.status_code == 503:
                continue
            return f"ERROR:{r.status_code} {r.text[:300]}"
        except:
            continue
    return "Sorry Sir, I am a bit busy right now, try again in a minute."

@bot.event
async def on_ready():
    print(f"STARK ONLINE - {bot.user} - GEMINI HYDROGEN")
    print(f"LOADED COMMANDS: {[c.name for c in bot.commands]}")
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
            prompt = re.sub(r"<@!?\d+>", "", prompt).strip()
            if not prompt and message.attachments:
                prompt = "Tell me about this image"
            if not prompt:
                prompt = "Hi"
            hist = get_history(message.author.id)
            hist.append(f"User: {prompt}")
            live_info = ""
            if any(k in prompt.lower() for k in ["release", "date", "news", "score", "price", "latest", "today", "tomorrow", "when"]):
                live_info = search_web(prompt)
            if live_info:
                prompt = prompt + f"\n\nUse this LIVE INFO: {live_info}"
            prompt = prompt + f"\n\n{get_lang_instruction(prompt)}"
            try:
                reply = ask_ai(prompt, hist)
                if reply.startswith("ERROR:"):
                    await message.reply(f"Error: {reply[:400]}")
                else:
                    hist.append(f"STARK: {reply}")
                    await send_long_reply(message, reply)
            except Exception as e:
                await message.reply(f"Error: {str(e)[:200]}")
        if message.content.startswith("!ask"):
            return
    await bot.process_commands(message)

@bot.command()
async def ping(ctx):
    await ctx.send(f"Pong! {round(bot.latency*1000)}ms - STARK is ready.")

@bot.command()
async def gray(ctx):
    await ctx.send(f"Today Gray: {gray_today} | This Week Total: {gray_total} (Resets Saturday Night)")

@bot.command()
async def graytoday(ctx):
    await ctx.send(f"Today Gray: {gray_today}")

@bot.command()
async def grayreset(ctx, mode: str = "today"):
    global gray_today, gray_total
    mode = mode.lower()
    if mode == "week":
        gray_today = 0
        gray_total = 0
        await ctx.send("Done. Today and This Week Total both reset to 0.")
    else:
        gray_today = 0
        await ctx.send(f"Done. Today reset to 0. This Week Total is still {gray_total}.")

@bot.command()
async def online(ctx):
    online_count = sum(1 for m in ctx.guild.members if m.status != discord.Status.offline)
    await ctx.send(f"Online Now: {online_count} / Total: {ctx.guild.member_count}")

def is_immune(member):
    if member.id == member.guild.owner_id:
        return True
    owner = member.guild.owner
    if owner and member.top_role >= owner.top_role:
        return True
    return False

@bot.command()
async def warn(ctx, member: discord.Member, *, reason="No reason"):
    if is_immune(member):
        await ctx.send("Warn will not work on this user, owner level.")
        return
    warns[member.id] = warns.get(member.id, 0) + 1
    count = warns[member.id]
    await ctx.send(f"{member.mention} Warn {count}/3 - Reason: {reason}")
    if count >= 3:
        try:
            await member.timeout(timedelta(minutes=30), reason="3 warns - Auto Mute")
            await ctx.send(f"{member.mention} got 3 warns, auto muted for 30 min.")
            warns[member.id] = 0
        except Exception as e:
            await ctx.send(f"Could not mute: {e}")

@bot.command()
async def kick(ctx, member: discord.Member, *, reason="No reason"):
    if is_immune(member):
        await ctx.send("Cannot kick this user, owner level.")
        return
    await member.kick(reason=reason)
    await ctx.send(f"{member.mention} kicked - {reason}")

@bot.command()
async def ban(ctx, member: discord.Member, *, reason="No reason"):
    if is_immune(member):
        await ctx.send("Cannot ban this user, owner level.")
        return
    await member.ban(reason=reason)
    await ctx.send(f"{member.mention} banned - {reason}")

@bot.command()
async def mute(ctx, member: discord.Member, duration: str = None, *, reason="No reason"):
    if is_immune(member):
        await ctx.send("Cannot mute this user, owner level.")
        return
    if duration is None:
        await member.timeout(timedelta(days=28), reason=reason)
        await ctx.send(f"{member.mention} muted unlimited - {reason}")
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
        await ctx.send("Write time like this: !mute @user 10m reason")

@bot.command()
async def unmute(ctx, member: discord.Member):
    await member.timeout(None)
    await ctx.send(f"{member.mention} unmuted.")

@bot.command()
async def purge(ctx, amount: int = 10):
    if not ctx.author.guild_permissions.manage_messages:
        await ctx.send("You don't have permission.")
        return
    await ctx.channel.purge(limit=amount+1)
    await ctx.send(f"{amount} messages deleted.", delete_after=3)

@bot.command()
async def clearall(ctx):
    if not ctx.author.guild_permissions.manage_messages:
        await ctx.send("You don't have permission.")
        return
    await ctx.send("Clearing all chat... Please wait.")
    total = 0
    while True:
        deleted = await ctx.channel.purge(limit=100)
        total += len(deleted)
        if len(deleted) < 100:
            break
        await asyncio.sleep(1)
    await ctx.send(f"Done. {total} messages deleted. Note: Messages older than 14 days cannot be deleted by Discord, use !nuke for those.")

@bot.command()
async def lock(ctx):
    if not ctx.author.guild_permissions.manage_channels:
        await ctx.send("You don't have permission.")
        return
    await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=False)
    await ctx.send("Channel locked 🔒")

@bot.command()
async def unlock(ctx):
    if not ctx.author.guild_permissions.manage_channels:
        await ctx.send("You don't have permission.")
        return
    await ctx.channel.set_permissions(ctx.guild.default_role, send_messages=True)
    await ctx.send("Channel unlocked 🔓")

@bot.command()
async def slowmode(ctx, seconds: int = 0):
    if not ctx.author.guild_permissions.manage_channels:
        await ctx.send("You don't have permission.")
        return
    await ctx.channel.edit(slowmode_delay=seconds)
    await ctx.send(f"Slowmode set to {seconds} seconds.")

@bot.command()
async def userinfo(ctx, member: discord.Member = None):
    member = member or ctx.author
    await ctx.send(f"**{member.name}** | Joined: {member.joined_at.date()} | Roles: {len(member.roles)-1} | Top Role: {member.top_role} | ID: {member.id}")

@bot.command()
async def serverinfo(ctx):
    g = ctx.guild
    await ctx.send(f"**{g.name}** | Members: {g.member_count} | Channels: {len(g.channels)} | Owner: {g.owner} | Created: {g.created_at.date()}")

@bot.command()
async def nuke(ctx):
    if not ctx.author.guild_permissions.manage_channels:
        await ctx.send("You don't have permission.")
        return
    channel = ctx.channel
    new_channel = await channel.clone(reason="Nuke by STARK")
    await channel.delete()
    await new_channel.send("Channel nuked 💥, new channel created. All chat cleared.")

# ========== VC STARK - VOICE ASSISTANT ==========
@bot.command()
async def join(ctx):
    if not ctx.author.voice:
        await ctx.send("First join a Voice Channel, then call me.")
        return
    channel = ctx.author.voice.channel
    if ctx.voice_client:
        await ctx.voice_client.move_to(channel)
    else:
        await channel.connect()
    try:
        await ctx.guild.me.edit(mute=False, deafen=False)
    except:
        pass
    await ctx.send(f"STARK joined {channel.name}. I am ready, Sir.")

@bot.command()
async def leave(ctx):
    if ctx.voice_client:
        await ctx.voice_client.disconnect()
        await ctx.send("STARK left the VC. Bye Sir.")
    else:
        await ctx.send("I am not in any VC.")

async def speak_in_vc(ctx, text):
    if not ctx.voice_client:
        await ctx.send("First use !join, I need to be in VC to speak.")
        return
    clean = text[:400].replace("*", "").replace("#", "").replace("_", "").strip()
    if not clean:
        clean = "Hello Sir"
    def make_voice():
        import asyncio
        async def _make():
            communicate = edge_tts.Communicate(clean, "en-US-GuyNeural")
            await communicate.save("/tmp/stark.mp3")
        asyncio.run(_make())
    try:
        await asyncio.to_thread(make_voice)
        if ctx.voice_client.is_playing():
            ctx.voice_client.stop()
        source = discord.FFmpegOpusAudio("/tmp/stark.mp3", executable=FFMPEG_EXE)
        ctx.voice_client.play(source)
        await ctx.send(f"STARK: {text[:500]}")
    except:
        await ctx.send("STARK: Sorry Sir, voice issue, try again.")

@bot.command()
async def stark(ctx, *, question: str = None):
    if question is None:
        await ctx.send("Yes Sir? Ask me anything. Example: !stark aaj ka gray count kya hai?")
        return
    if "gray" in question.lower():
        await speak_in_vc(ctx, f"Today Gray count is {gray_today}, and this week total is {gray_total}, Sir.")
        return
    hist = get_history(ctx.author.id)
    reply = ask_ai(question, hist)
    if reply.startswith("ERROR:") or "Sorry Sir, I am a bit busy" in reply:
        await ctx.send(f"STARK: {reply[:400]}")
        return
    await speak_in_vc(ctx, reply)

@bot.command()
async def speak(ctx, *, text: str = None):
    if text is None:
        await ctx.send("Usage: !speak Hello Sir, how are you?")
        return
    await speak_in_vc(ctx, text)

@bot.command()
async def voicetest(ctx):
    if not ctx.voice_client:
        await ctx.send("First !join kar")
        return
    try:
        import subprocess
        subprocess.run([FFMPEG_EXE, "-y", "-f", "lavfi", "-i", "sine=frequency=1000:duration=3", "/tmp/test.mp3"], capture_output=True)
        if ctx.voice_client.is_playing():
            ctx.voice_client.stop()
        source = discord.FFmpegOpusAudio("/tmp/test.mp3", executable=FFMPEG_EXE)
        ctx.voice_client.play(source)
        await ctx.send("Test beep baj raha hai, sunai diya?")
    except Exception as e:
        await ctx.send(f"Test fail: {e}")

# ========== MUSIC - YOUTUBE ==========
music_queue = []
is_playing_music = False

YTDL_OPTS = {
    'format': 'bestaudio/best',
    'restrictfilenames': True,
    'noplaylist': True,
    'nocheckcertificate': True,
    'ignoreerrors': False,
    'logtostderr': False,
    'quiet': True,
    'no_warnings': True,
    'default_search': 'auto',
    'source_address': '0.0.0.0',
}

FFMPEG_OPTS = {
    'before_options': '-reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5',
    'options': '-vn',
}

ytdl = yt_dlp.YoutubeDL(YTDL_OPTS)

async def play_next(ctx):
    global is_playing_music
    if len(music_queue) == 0:
        is_playing_music = False
        return
    is_playing_music = True
    url, title = music_queue.pop(0)
    try:
        source = await discord.FFmpegOpusAudio.from_probe(url, executable=FFMPEG_EXE, **FFMPEG_OPTS)
        ctx.voice_client.play(source, after=lambda e: asyncio.run_coroutine_threadsafe(play_next(ctx), bot.loop))
        await ctx.send(f"🎵 Now Playing: **{title}**")
    except Exception as e:
        await ctx.send(f"Music error: {e}")
        await play_next(ctx)

@bot.command()
async def play(ctx, *, search: str = None):
    if search is None:
        await ctx.send("Usage: !play hanuman chalisa")
        return
    if not ctx.author.voice:
        await ctx.send("Pehle VC me aa, fir !play kar.")
        return
    if not ctx.voice_client:
        await ctx.author.voice.channel.connect()
        try:
            await ctx.guild.me.edit(mute=False, deafen=False)
        except:
            pass
    await ctx.send(f"🔍 Searching: **{search}**...")
    try:
        if "youtube.com" in search or "youtu.be" in search:
            query = search
        else:
            query = f"ytsearch1:{search}"
        data = await asyncio.to_thread(lambda: ytdl.extract_info(query, download=False))
        if 'entries' in data:
            data = data['entries'][0]
        url = data.get('url')
        title = data.get('title', search)
        music_queue.append((url, title))
        if not ctx.voice_client.is_playing() and not is_playing_music:
            await play_next(ctx)
        else:
            await ctx.send(f"➕ Added to Queue: **{title}** | Queue me: {len(music_queue)} gaane")
    except Exception as e:
        await ctx.send(f"Gaana nahi mila: {str(e)[:200]}")

@bot.command()
async def skip(ctx):
    if ctx.voice_client and ctx.voice_client.is_playing():
        ctx.voice_client.stop()
        await ctx.send("⏭️ Skipped, agla gaana baj raha hai...")
    else:
        await ctx.send("Kuch baj hi nahi raha.")

@bot.command()
async def queue(ctx):
    if len(music_queue) == 0:
            if len(music_queue) == 0:
        await ctx.send("Queue khali hai.")
        return
    msg = "Queue:\n"
    for i, (url, title) in enumerate(music_queue[:10], 1):
        msg += f"{i}. {title}\n"
    await ctx.send(msg)

@bot.command()
async def stop(ctx):
    global music_queue, is_playing_music
    music_queue = []
    is_playing_music = False
    if ctx.voice_client and ctx.voice_client.is_playing():
        ctx.voice_client.stop()
    await ctx.send("Music stopped, queue clear.")

@bot.command()
async def pause(ctx):
    if ctx.voice_client and ctx.voice_client.is_playing():
        ctx.voice_client.pause()
        await ctx.send("Paused.")

@bot.command()
async def resume(ctx):
    if ctx.voice_client and ctx.voice_client.is_paused():
        ctx.voice_client.resume()
        await ctx.send("Resumed.")

bot.run(TOKEN)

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
    await channel.send(f"⚠️ {member.mention} ko Warn {count}/3 - Reason: {reason}")
    if count >= 3:
        warns_db[member.id] = 0
        try:
            await member.timeout(datetime.timedelta(minutes=30), reason="3 Warns - Auto Mute")
            await channel.send(f"🔇 {member.mention} ko 3 Warns pe **30 min** ke liye auto-mute kar diya.")
        except Exception as e:
            await channel.send(f"Mute nahi kar paya: {e}")

@bot.event
async def on_ready():
    print(f"STARK ONLINE - {bot.user}")
    await bot.change_presence(activity=discord.Game(name="!help | STARK AI"))
    nodes = [
        wavelink.Node(uri="http://free-lava.heavencloud.in:4000", password="heavencloud.in"),
        wavelink.Node(uri="http://lavalink.jirayu.net:1355", password="youshallnotpass"),
    ]
    try:
        await wavelink.Pool.connect(client=bot, nodes=nodes)
        print("LAVALINK CONNECTED")
    except Exception as e:
        print(f"Lavalink fail: {e}")
        await wavelink.Pool.connect(client=bot, nodes=[node])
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
            await add_warn(message.author, "Gali / Bad word", message.channel)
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
                prompt = "Is image ke baare me batao"
            if not prompt:
                prompt = "Hi"
            hist = get_history(message.author.id)
            hist.append(f"User: {prompt}")
            full_prompt = "Tu STARK hai, ek cool Hinglish me baat karne wala dost. Short, funny aur fast reply de.\n" + "\n".join(hist[-10:])
            try:
                if message.attachments:
                    img_data = await message.attachments[0].read()
                    img = Image.open(io.BytesIO(img_data))
                    res = chat_model.generate_content([full_prompt, img])
                else:
                    res = chat_model.generate_content(full_prompt)
                reply = res.text
                hist.append(f"STARK: {reply}")
                await message.reply(reply[:2000])
            except Exception as e:
                await message.reply(f"Hi, have patience error found: {e}")
    await bot.process_commands(message)

@bot.command()
async def imagine(ctx, *, prompt):
    await ctx.send(f"🎨 Bana raha hu: **{prompt}**...")
    try:
        if ctx.message.attachments:
            img_data = await ctx.message.attachments[0].read()
            img = Image.open(io.BytesIO(img_data))
            res = image_model.generate_content([f"Is image ko edit karo: {prompt}", img])
        else:
            res = image_model.generate_content(f"Generate a high quality image: {prompt}")
        for part in res.candidates[0].content.parts:
            if hasattr(part, 'inline_data') and part.inline_data:
                file = discord.File(io.BytesIO(part.inline_data.data), filename="stark.png")
                await ctx.send("Ho gaya! 🔥", file=file)
                return
        await ctx.send("Try Again Please")
    except Exception as e:
        await ctx.send(f"Image Not Found: {e}")

@bot.command()
async def ask(ctx, *, q):
    await ctx.send("don't use !ask, just tag me or reply my massage, I will respond you directly.")

@bot.command()
async def ping(ctx):
    await ctx.send(f"Pong! {round(bot.latency*1000)}ms - STARK ready hai.")

@bot.command()
@commands.has_permissions(kick_members=True)
async def kick(ctx, member: discord.Member, *, reason="No reason"):
    if is_immune(member):
        return await ctx.send("Ye Owner / Owner ke equal hai, ispe power nahi chalegi.")
    await member.kick(reason=reason)
    await ctx.send(f"👢 {member.mention} kicked - {reason}")

@bot.command()
@commands.has_permissions(ban_members=True)
async def ban(ctx, member: discord.Member, *, reason="No reason"):
    if is_immune(member):
        return await ctx.send("Ye Owner / Owner ke equal hai, ispe power nahi chalegi.")
    await member.ban(reason=reason)
    await ctx.send(f"🔨 {member.mention} banned - {reason}")

@bot.command()
@commands.has_permissions(moderate_members=True)
async def mute(ctx, member: discord.Member, duration="10m", *, reason="No reason"):
    if is_immune(member):
        return await ctx.send("Ye Owner / Owner ke equal hai, ispe power nahi chalegi.")
    secs = parse_time(duration)
    if secs is None:
        return await ctx.send("Time aise likh: `!mute @user 10m reason` / `1h` / `1d` / `30s`")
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
        return await ctx.send("Ye Owner / Owner ke equal hai, ispe power nahi chalegi.")
    await add_warn(member, reason, ctx.channel)

@bot.command()
async def play(ctx, *, query):
    if not ctx.author.voice:
        return await ctx.send("Pehle VC me ghus!")
    if not wavelink.Pool.nodes:
        return await ctx.send("Lavalink connect nahi hua, 10 sec baad try kar.")
    player = ctx.guild.voice_client
    if not player:
        player = await ctx.author.voice.channel.connect(cls=wavelink.Player)
    tracks = await wavelink.Playable.search(query)
    if not tracks:
        return await ctx.send("Gaana nahi mila.")
    track = tracks[0]
    await player.queue.put_wait(track)
    if not player.playing:
        await player.play(player.queue.get())
    await ctx.send(f"🎵 Ab baj raha hai: **{track.title}**")

@bot.command()
async def skip(ctx):
    vc = ctx.guild.voice_client
    if vc and vc.playing:
        await vc.skip()
        await ctx.send("⏭️ Skip kar diya.")
    else:
        await ctx.send("Kuch baj hi nahi raha.")

@bot.command()
async def stop(ctx):
    vc = ctx.guild.voice_client
    if vc:
        await vc.disconnect()
        await ctx.send("⏹️ Music band, VC se nikal gaya.")

@bot.command()
async def queue(ctx):
    vc = ctx.guild.voice_client
    if not vc or not vc.queue:
        return await ctx.send("Queue khaali hai.")
    msg = "\n".join([f"{i+1}. {t.title}" for i, t in enumerate(list(vc.queue)[:10])])
    await ctx.send(f"**Queue:**\n{msg}")

@bot.command()
async def online(ctx):
    total = len(ctx.guild.members)
    online_c = sum(1 for m in ctx.guild.members if m.status != discord.Status.offline)
    await ctx.send(f"🟢 **Online:** {online_c} / {total}\n👥 Total Members: {total}")

bot.run(TOKEN)

import discord
import wavelink
import asyncio
import os
from discord.ext import commands
import google.generativeai as genai

genai.configure(api_key=os.getenv("GEMINI_API_KEY"))
model = genai.GenerativeModel("gemini-4-hydrogen")
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True

bot = commands.Bot(command_prefix="!", intents=intents)

stark_count = 0

@bot.event
async def on_ready():
    print(f"STARK is Online: {bot.user}")
    node = wavelink.Node(uri="http://free-lava.heavencloud.in:4000", password="heavencloud.in")
    await wavelink.Pool.connect(client=bot, nodes=[node])

@bot.event
async def on_member_join(member):
    channel = discord.utils.get(member.guild.text_channels, name="general")
    if channel:
        await channel.send(f"Welcome {member.mention} to the server! STARK is here! 🔥")

@bot.command()
async def hello(ctx):
    await ctx.send("Hello! STARK is Online... 🔥")

@bot.command()
async def stark(ctx):
    await ctx.send("STARK is Here! 💪")

@bot.command()
async def count(ctx):
    global stark_count
    stark_count += 1
    await ctx.send(f"STARK Count: {stark_count}")
@bot.command()
async def ask(ctx, *, question):
    await ctx.send("Thinking... 🤔")
    try:
        response = await asyncio.to_thread(model.generate_content, "Answer in short, under 800 characters, in Hinglish: " + question)
        await ctx.send(response.text[:1900])
    except Exception as e:
        await ctx.send(f"Error: {e}")
@bot.event
async def on_message(message):
    print(f"Message aaya: {message.content} from {message.author}")
    if message.author == bot.user:
        return
    if message.content == "!ping":
        await message.channel.send("PONG! STARK sun raha hai 🔥")
    await bot.process_commands(message)
@bot.command()
async def play(ctx, *, query: str):
        await ctx.send("Searching... mil gaya to bajata hu")
    if not ctx.author.voice:
        return await ctx.send("Join the voice chat first!")
    vc = ctx.guild.voice_client
    if not vc:
        vc = await ctx.author.voice.channel.connect(cls=wavelink.Player)
    track = await wavelink.Playable.search(query)
    if not track:
        return await ctx.send("Song not found!")
    track = track[0]
    await vc.queue.put_wait(track)
    if not vc.playing:
        await vc.play(vc.queue.get())
    await ctx.send(f"Added: **{track.title}**")

@bot.command()
async def skip(ctx):
    vc = ctx.voice_client
    if vc:
        await vc.skip()
        await ctx.send("Skipped!")

@bot.command()
async def stop(ctx):
    vc = ctx.voice_client
    if vc:
        await vc.disconnect()
        await ctx.send("Stopped!")
bot.run(os.getenv("TOKEN"))

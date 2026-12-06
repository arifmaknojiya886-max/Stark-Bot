import discord
from discord.ext import commands
import os

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)
count = 0

@bot.event
async def on_ready():
    print(f"STARK is Online: {bot.user}")

@bot.event
async def on_member_join(member):
    channel = discord.utils.get(member.guild.text_channels, name="welcome")
    if channel:
        await channel.send(f"Welcome {member.mention} ! Welcome to STARK Server")

@bot.command()
async def count(ctx):
    global count
    count += 1
    await ctx.send(f"STARK Count: {count}")

@bot.command()
async def hello(ctx):
    await ctx.send(f"Hello {ctx.author.mention} ! I am STARK, How can I help?")

@bot.command()
async def stark(ctx):
    await ctx.send(f"Yes Boss? STARK is ready")

bot.run(os.getenv("TOKEN"))

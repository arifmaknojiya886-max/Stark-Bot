import discord
import os
from discord.ext import commands

intents = discord.Intents.default()
intents.message_content = True
intents.members = True

bot = commands.Bot(command_prefix="!", intents=intents)

stark_count = 0

@bot.event
async def on_ready():
    print(f"STARK is Online: {bot.user}")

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

bot.run(os.getenv("TOKEN"))

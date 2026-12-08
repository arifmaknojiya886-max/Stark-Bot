import os
import discord
from discord.ext import commands
import google.generativeai as genai
from PIL import Image
import io
import asyncio

TOKEN = os.getenv("DISCORD_TOKEN")
GEMINI_KEY = os.getenv("GEMINI_API_KEY")
genai.configure(api_key=GEMINI_KEY)

# Fast wala model - Gemini 2.5 Flash
chat_model = genai.GenerativeModel("gemini-2.5-flash")
image_model = genai.GenerativeModel("gemini-2.5-flash-image")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True
intents.presences = True

bot = commands.Bot(command_prefix="!", intents=intents)

# Memory - har user ki last 10 baat yaad rahegi
memory = {}

def get_history(user_id):
    return memory.setdefault(user_id, [])

@bot.event
async def on_ready():
    print(f"STARK ONLINE - {bot.user}")
    await bot.change_presence(activity=discord.Game(name="!help | STARK AI"))

@bot.event
async def on_message(message):
    if message.author.bot:
        return

    # Agar bot ko tag kiya YA bot ke reply pe reply kiya - to AI bolega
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
                # Agar image bheji hai to usko bhi padhega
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
                await message.reply(f"Arre ruk, thoda error aa gaya: {e}")

    await bot.process_commands(message)

@bot.command()
async def imagine(ctx, *, prompt):
    """!imagine ek cat with sunglasses"""
    await ctx.send(f"🎨 Bana raha hu: **{prompt}**...")
    try:
        # Agar koi photo attach ki hai to usko edit karega
        if ctx.message.attachments:
            img_data = await ctx.message.attachments[0].read()
            img = Image.open(io.BytesIO(img_data))
            res = image_model.generate_content([f"Is image ko edit karo: {prompt}", img])
        else:
            res = image_model.generate_content(f"Generate a high quality image: {prompt}")

        # Image nikal ke bhejo
        for part in res.candidates[0].content.parts:
            if hasattr(part, 'inline_data') and part.inline_data:
                file = discord.File(io.BytesIO(part.inline_data.data), filename="stark.png")
                await ctx.send(f"Ho gaya! 🔥", file=file)
                return
        await ctx.send("Image bani par bhej nahi paya, fir se try kar.")
    except Exception as e:
        await ctx.send(f"Image me error: {e}")

@bot.command()
async def ask(ctx, *, q):
    await ctx.send("!ask use mat kar, mujhe tag kar ya mere reply pe reply kar, seedha baat karunga.")

@bot.command()
async def ping(ctx):
    await ctx.send(f"Pong! {round(bot.latency*1000)}ms - STARK ready hai.")

bot.run(TOKEN)

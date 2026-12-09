import os
import discord
from discord.ext import commands
from PIL import Image
import io
import re
import requests
import urllib.parse

TOKEN = os.getenv("DISCORD_TOKEN")
OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY")

intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.voice_states = True
intents.presences = True

bot = commands.Bot(command_prefix="!", intents=intents)
memory = {}

def get_history(user_id):
    return memory.setdefault(user_id, [])

async def send_long_reply(target, text):
    text = str(text)
    for i in range(0, len(text), 1900):
        await target.reply(text[i:i+1900]) if hasattr(target, 'reply') else await target.send(text[i:i+1900])
        if i + 1900 < len(text):
            import asyncio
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
    hindi_words = ["tu", "tum", "kya", "kaise", "kab", "kahan", "kyu", "kyun", "mere", "mera", "tera", "uska", "bata", "batao", "kar", "sakta", "sakte", "hai", "hoga", "chahiye", "kaisa", "kitna", "kis", "liye", "aur", "bhi", "karo", "karke", "abe", "bhai", "yaar", "saale"]
    if any("\u0900" <= c <= "\u097F" for c in prompt):
        return "CRITICAL: User wrote in Hindi (Devanagari). Reply ONLY in Hindi Devanagari. Do NOT use English."
    if any(w in p.split() for w in hindi_words):
        return "CRITICAL: User wrote in Hinglish (Hindi in Roman script). Reply ONLY in Hinglish - Hindi words in Roman English letters like 'tu, kya, kar sakta hai'. Do NOT reply in pure English. Example: 'Haan bhai, main ye kar sakta hu' - like this."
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
    for h in history[-15:]:
        if h.startswith("User: "):
            messages.append({"role": "user", "content": h[6:]})
        elif h.startswith("STARK: "):
            messages.append({"role": "assistant", "content": h[7:]})
    messages.append({"role": "user", "content": prompt})

    # AUTO-FALLBACK - Free models, ek band ho to dusra try karega, 404 / 402 pe bhi rukega nahi
    MODELS = ["openai/gpt-oss-20b:free", "qwen/qwen3-235b-a22b:free", "google/gemma-3-27b-it:free", "mistralai/mistral-small-3.1-24b-instruct:free"]
    last_error = ""
    for model in MODELS:
        try:
            r = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json", "HTTP-Referer": "https://discord.com", "X-Title": "STARK-Bot"},
                json={"model": model, "messages": messages, "temperature": 0.8, "max_tokens": 2000},
                timeout=30
            )
            if r.status_code == 200:
                return r.json()["choices"][0]["message"]["content"]
            last_error = f"ERROR:{r.status_code} {r.text[:200]}"
            # 404 ya 402 aaya to agla model try karo, rukna mat
            if r.status_code in [404, 402, 429]:
                continue
            else:
                return last_error
        except Exception as e:
            last_error = str(e)
            continue
    return last_error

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
            # FORCE LANGUAGE - Code khud detect karega, model ko zabardasti bolega
            prompt = prompt + f"\n\n{get_lang_instruction(prompt)}"

            try:
                reply = ask_ai(prompt, hist)
                if reply.startswith("ERROR:"):
                    if "429" in reply:
                        await message.reply("Chat limit for today is over, try again after some time.")
                    else:
                        await message.reply(f"Error: {reply[:200]}")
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

bot.run(TOKEN)

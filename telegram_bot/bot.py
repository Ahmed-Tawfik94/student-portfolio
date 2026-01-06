import logging
import os
import requests
from telegram import Update
from telegram.ext import ApplicationBuilder, ContextTypes, CommandHandler
from dotenv import load_dotenv

load_dotenv()

# Enable logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)

API_BASE_URL = os.getenv("API_BASE_URL", "http://localhost:8000")
TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await context.bot.send_message(
        chat_id=update.effective_chat.id,
        text="Welcome! Use /generate <student_id> to build a portfolio."
    )

async def generate(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.args:
        await context.bot.send_message(
            chat_id=update.effective_chat.id,
            text="Please provide a student ID. Usage: /generate <student_id>"
        )
        return

    student_id = context.args[0]
    chat_id = update.effective_chat.id
    
    await context.bot.send_message(chat_id=chat_id, text=f"🔨 Generating portfolio for {student_id}...")

    try:
        # Call Backend API
        response = requests.post(f"{API_BASE_URL}/generate/{student_id}")
        
        if response.status_code == 200:
            data = response.json()
            url = data.get("url")
            name = data.get("student_name", student_id)
            
            # Markdown formatting
            # Note: We escape special characters if using MarkdownV2, but 'Markdown' (V1) is simpler for basic usage.
            # Using basic Markdown here.
            
            message_text = (
                f"🎓 *Portfolio Ready: {name}*\n\n"
                f"🔗 [Open Portfolio]({url})\n\n"
                f"👇 *Tap to copy link:*\n"
                f"`{url}`"
            )
            
            await context.bot.send_message(
                chat_id=chat_id,
                text=message_text,
                parse_mode='Markdown'
            )
        else:
            await context.bot.send_message(
                chat_id=chat_id,
                text=f"❌ Error: {response.text}"
            )
    except Exception as e:
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"❌ Failed to connect to backend: {str(e)}"
        )

if __name__ == '__main__':
    if not TELEGRAM_BOT_TOKEN:
        print("Error: TELEGRAM_BOT_TOKEN not found in environment variables.")
        exit(1)
        
    application = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()
    
    start_handler = CommandHandler('start', start)
    generate_handler = CommandHandler('generate', generate)
    
    application.add_handler(start_handler)
    application.add_handler(generate_handler)
    
    print("Bot is polling...")
    application.run_polling()

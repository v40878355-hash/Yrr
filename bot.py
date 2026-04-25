import os
import asyncio
import re
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, filters, ContextTypes
from telegram.constants import ParseMode
from telegram.error import BadRequest
import qrcode
from io import BytesIO
import json
import logging

logging.basicConfig(format='%(asctime)s - %(name)s - %(levelname)s - %(message)s', level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = "8568924857:AAE6GBTgU-lrfxcbK_45lmGc5a3FESI6gA8"  # BotFather se
DATA_FILE = "bot_data.json"

class GroupManagerBot:
    def __init__(self):
        self.owner_id = None
        self.approved_admins = set()
        self.upi_base_config = {}  # keyword: {"upi_id": "", "default_amount": 0}
        self.load_data()
    
    def load_data(self):
        try:
            if os.path.exists(DATA_FILE):
                with open(DATA_FILE, 'r') as f:
                    data = json.load(f)
                    self.owner_id = data.get('owner_id')
                    self.approved_admins = set(data.get('approved_admins', []))
                    self.upi_base_config = data.get('upi_base_config', {})
        except:
            pass
    
    def save_data(self):
        data = {
            'owner_id': self.owner_id,
            'approved_admins': list(self.approved_admins),
            'upi_base_config': self.upi_base_config
        }
        with open(DATA_FILE, 'w') as f:
            json.dump(data, f)

bot = GroupManagerBot()

async def generate_upi_qr(upi_id: str, amount: float):
    upi_string = f"upi://pay?pa={upi_id}&am={amount}&cu=INR"
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(upi_string)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white")
    bio = BytesIO()
    img.save(bio, 'PNG')
    bio.seek(0)
    return bio

async def handle_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    message = update.message
    if not message or not message.text:
        return
    
    text = message.text.strip()
    chat_id = message.chat_id
    
    # UPI Command Handler: /vanshxpay 123 OR vanshxpay 123
    upi_match = re.match(r'(?:/)?(\w+)\s*(\d+)?', text.lower())
    if upi_match:
        keyword = upi_match.group(1)
        amount_str = upi_match.group(2)
        
        if keyword in bot.upi_base_config:
            config = bot.upi_base_config[keyword]
            amount = float(amount_str) if amount_str else config.get("default_amount", 0)
            
            if amount > 0:
                qr_bio = await generate_upi_qr(config["upi_id"], amount)
                caption = f"**Pay ₹{amount}**\n\nPay safely\nDon't pay in DM\nSend screenshot after payment ✅"
                await message.reply_photo(photo=qr_bio, caption=caption, parse_mode=ParseMode.MARKDOWN)
                return

async def ban_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not (bot.owner_id == user_id or user_id in bot.approved_admins):
        return
    await process_ban(update, context, True)

async def unban_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if not (bot.owner_id == user_id or user_id in bot.approved_admins):
        return
    await process_ban(update, context, False)

async def process_ban(update: Update, context: ContextTypes.DEFAULT_TYPE, is_ban: bool):
    message = update.message
    chat_id = message.chat_id
    text = message.text
    
    target_id = None
    
    # Reply target
    if message.reply_to_message:
        reply_user = message.reply_to_message.from_user
        if reply_user:
            target_id = reply_user.id
    
    # Direct ID
    match = re.search(r'(?:/ban|/unban)\s+(\d+)', text)
    if match:
        target_id = int(match.group(1))
    
    if target_id:
        try:
            if is_ban:
                await context.bot.ban_chat_member(chat_id, target_id)
                await message.reply_text("🧹 **The dust has cleaned**")
            else:
                await context.bot.unban_chat_member(chat_id, target_id)
                await message.reply_text("✅ **User Unbanned**")
        except Exception as e:
            await message.reply_text(f"❌ Error: {str(e)}")

async def promote_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if bot.owner_id != update.effective_user.id:
        return
    
    message = update.message
    if not message.reply_to_message:
        await message.reply_text("❌ Reply to user!")
        return
    
    target_id = message.reply_to_message.from_user.id
    try:
        await context.bot.promote_chat_member(message.chat_id, target_id, can_manage_chat=True)
        await message.reply_text("✅ **Promoted**")
    except Exception as e:
        await message.reply_text(f"❌ Error: {str(e)}")

async def demote_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if bot.owner_id != update.effective_user.id:
        return
    
    message = update.message
    if not message.reply_to_message:
        await message.reply_text("❌ Reply to admin!")
        return
    
    target_id = message.reply_to_message.from_user.id
    try:
        await context.bot.promote_chat_member(message.chat_id, target_id, can_manage_chat=False)
        await message.reply_text("✅ **Demoted**")
    except Exception as e:
        await message.reply_text(f"❌ Error: {str(e)}")

# ========== OWNER MANAGEMENT COMMANDS ==========
async def add_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if bot.owner_id != update.effective_user.id:
        return
    if not context.args:
        return await update.message.reply_text("❌ `/addadmin 123456789`")
    
    try:
        admin_id = int(context.args[0])
        bot.approved_admins.add(admin_id)
        bot.save_data()
        await update.message.reply_text(f"✅ Admin `{admin_id}` added!")
    except:
        await update.message.reply_text("❌ Invalid ID!")

async def del_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if bot.owner_id != update.effective_user.id:
        return
    if not context.args:
        return await update.message.reply_text("❌ `/deladmin 123456789`")
    
    try:
        admin_id = int(context.args[0])
        bot.approved_admins.discard(admin_id)
        bot.save_data()
        await update.message.reply_text(f"✅ Admin `{admin_id}` removed!")
    except:
        await update.message.reply_text("❌ Invalid ID!")

async def list_admins(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if bot.owner_id != update.effective_user.id:
        return
    
    admins = "\n".join([f"• `{aid}`" for aid in sorted(bot.approved_admins)])
    await update.message.reply_text(f"**Admins:**\n{admins or 'None'}")

async def add_upi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if bot.owner_id != update.effective_user.id:
        return
    if len(context.args) < 3:
        return await update.message.reply_text("❌ `/addupi vanshxpay vanshx44@airtel 68`")
    
    keyword = context.args[0].lower()
    upi_id = " ".join(context.args[1:-1])
    default_amount = float(context.args[-1])
    
    bot.upi_base_config[keyword] = {
        "upi_id": upi_id,
        "default_amount": default_amount
    }
    bot.save_data()
    
    await update.message.reply_text(
        f"✅ **UPI Added!**\n"
        f"`{keyword}` → `{upi_id}` (₹{default_amount})\n"
        f"Use: `{keyword}` or `{keyword} 123`"
    )

async def del_upi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if bot.owner_id != update.effective_user.id:
        return
    if not context.args:
        return await update.message.reply_text("❌ `/delupi vanshxpay`")
    
    keyword = context.args[0].lower()
    if keyword in bot.upi_base_config:
        del bot.upi_base_config[keyword]
        bot.save_data()
        await update.message.reply_text(f"✅ `{keyword}` deleted!")
    else:
        await update.message.reply_text("❌ Not found!")

async def list_upi(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if bot.owner_id != update.effective_user.id:
        return
    
    upi_list = []
    for k, v in bot.upi_base_config.items():
        upi_list.append(f"• `{k}` → `{v['upi_id']}` (₹{v['default_amount']})")
    
    await update.message.reply_text(f"**UPI Configs:**\n" + "\n".join(upi_list) or "None")

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if bot.owner_id is None:
        bot.owner_id = update.effective_user.id
        bot.save_data()
        await update.message.reply_text(
            "🚀 **Bot Ready!**\n\n"
            "**Owner Commands:**\n"
            "• `/addadmin ID`\n"
            "• `/addupi keyword upi amount`\n"
            "• `/listadmins` `/listupi`\n\n"
            "**Group Commands:**\n"
            "• `/ban` (reply/ID) - Admins\n"
            "• `/unban` (reply/ID) - Admins\n"
            "• `/promote` (reply) - Owner\n"
            "• `/demote` (reply) - Owner\n"
            "• `vanshxpay 123` → ₹123 QR"
        )

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    
    # Commands
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("ban", ban_handler))
    app.add_handler(CommandHandler("unban", unban_handler))
    app.add_handler(CommandHandler("promote", promote_handler))
    app.add_handler(CommandHandler("demote", demote_handler))
    
    # Owner commands
    app.add_handler(CommandHandler("addadmin", add_admin))
    app.add_handler(CommandHandler("deladmin", del_admin))
    app.add_handler(CommandHandler("listadmins", list_admins))
    app.add_handler(CommandHandler("addupi", add_upi))
    app.add_handler(CommandHandler("delupi", del_upi))
    app.add_handler(CommandHandler("listupi", list_upi))
    
    # Message handler (UPI detection)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_message))
    
    print("🤖 Bot Started!")
    app.run_polling()

if __name__ == '__main__':
    main()
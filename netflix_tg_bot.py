import io
import json
import os
import re
import requests
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# ══════════════════════════════════════════════════════════════
# 1. COOKIE PARSERS
# ══════════════════════════════════════════════════════════════

def parse_netscape(content: str) -> list[dict]:
    cookies = []
    for line in content.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) >= 7:
            domain, flag, path, secure, expiry, name, value = parts[:7]
            cookies.append({
                "domain": domain, "path": path, "secure": secure.upper() == "TRUE",
                "expirationDate": int(expiry) if expiry.isdigit() else 0, "name": name, "value": value,
            })
    return cookies

def parse_json_cookies(content: str) -> list[dict]:
    data = json.loads(content)
    if isinstance(data, list):
        return data
    raise ValueError("JSON must be a list of cookie objects.")

def parse_raw_header(content: str) -> list[dict]:
    content = re.sub(r"^Cookie:\s*", "", content.strip(), flags=re.I)
    cookies = []
    for pair in content.split(";"):
        if "=" not in pair:
            continue
        name, value = pair.split("=", 1)
        cookies.append({
            "domain": ".netflix.com", "path": "/", "secure": True,
            "expirationDate": 0, "name": name.strip(), "value": value.strip(),
        })
    return cookies

def parse_cookies(raw: str) -> list[dict]:
    raw = raw.strip()
    if not raw:
        raise ValueError("Empty cookie input.")
    if raw.startswith("[") or raw.startswith("{"):
        try:
            return parse_json_cookies(raw)
        except Exception:
            pass
    if "Cookie:" in raw or ("=" in raw and ";" in raw and "\t" not in raw):
        try:
            return parse_raw_header(raw)
        except Exception:
            pass
    return parse_netscape(raw)

# ══════════════════════════════════════════════════════════════
# 2. SESSION & ACCOUNT INFO EXTRACTOR
# ══════════════════════════════════════════════════════════════

def build_session(cookies: list[dict]) -> requests.Session:
    sess = requests.Session()
    sess.headers.update({
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        )
    })
    for c in cookies:
        sess.cookies.set(
            c.get("name"), c.get("value"),
            domain=c.get("domain", ".netflix.com"), path=c.get("path", "/"),
        )
    return sess

def get_account_info(sess: requests.Session) -> dict:
    """Checks if cookies are valid and extracts plan/country if possible."""
    try:
        r = sess.get("https://www.netflix.com/account", timeout=15, allow_redirects=True)
        
        # If we get redirected to login, cookies are dead
        if "/login" in r.url.lower() or "signup" in r.url.lower():
            return {"valid": False}
            
        # If we see account markers, it's valid
        html = r.text.lower()
        if not any(k in html for k in ["account", "membership", "profile"]):
            return {"valid": False}

        # Try to extract the Plan name (e.g., Premium, Standard)
        plan = "Unknown Plan"
        plan_match = re.search(r'(basic|standard|premium)', html)
        if plan_match:
            plan = plan_match.group(1).capitalize()

        # Try to extract Country (Netflix often puts this in a script or meta tag)
        country = "Unknown Country"
        country_match = re.search(r'"country":"([A-Z]{2})"', html)
        if country_match:
            country = country_match.group(1)

        return {"valid": True, "plan": plan, "country": country}

    except Exception as e:
        print(f"❌ Check Failed: {e}")
        return {"valid": False}

# ══════════════════════════════════════════════════════════════
# 3. TELEGRAM BOT HANDLERS
# ══════════════════════════════════════════════════════════════

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "👋 Send me your Netflix cookies and I'll check if they are valid and extract the account details.\n\n"
        "You can send:\n"
        "• 📄 A **.txt** file (Netscape format)\n"
        "• 📄 A **.json** file (Cookie array)\n"
        "• 💬 A **raw Cookie header** as text",
        parse_mode="Markdown",
    )

async def handle_document(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    doc = update.message.document
    if doc.file_size and doc.file_size > 20 * 1024 * 1024:
        await update.message.reply_text("❌ File too large. Max 20 MB.")
        return

    await update.message.reply_text("📥 Downloading file...")
    try:
        tg_file = await doc.get_file()
        buf = io.BytesIO()
        await tg_file.download_to_memory(buf)
        buf.seek(0)
        raw = buf.read().decode("utf-8", errors="replace")
    except Exception as e:
        await update.message.reply_text(f"❌ Failed to download file: {e}")
        return
    await process_cookie_input(update, raw)

async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    raw = update.message.text
    if not raw or len(raw) < 10:
        await update.message.reply_text("❌ Please send a valid cookie string or upload a file.")
        return
    await process_cookie_input(update, raw)

async def process_cookie_input(update: Update, raw: str) -> None:
    status_msg = await update.message.reply_text("🔍 Parsing cookies...")

    try:
        cookies = parse_cookies(raw)
    except Exception as e:
        await status_msg.edit_text(f"❌ Parse error: {e}")
        return

    await status_msg.edit_text(f"🔐 {len(cookies)} cookie(s) parsed. Checking account...")

    sess = build_session(cookies)
    info = get_account_info(sess)

    if not info["valid"]:
        await status_msg.edit_text(
            "❌ **Cookies are expired or invalid.**\n"
            "Please export fresh cookies from a logged-in session.",
            parse_mode="Markdown",
        )
        return

    # Success! Display the info
    response = (
        "**✅ ACCOUNT IS VALID**\n\n"
        f"📦 **Plan:** {info['plan']}\n"
        f"🌍 **Country:** {info['country']}\n"
        "🍪 **Cookies:** Valid\n\n"
        "*Note: Netflix has blocked direct link generation, but you can use these cookies in a browser extension to log in.*"
    )
    await status_msg.edit_text(response, parse_mode="Markdown")

# ══════════════════════════════════════════════════════════════
# 4. MAIN — RUN POLLING
# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
    if not BOT_TOKEN:
        raise SystemExit("Set the TELEGRAM_BOT_TOKEN environment variable first.")

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    print("🤖 Checker Bot is running...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

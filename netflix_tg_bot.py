# ============================================================
# Netflix Cookie → Direct Login Link Generator (Telegram Bot)
# ============================================================

import io
import json
import os
import re
import urllib.parse
import requests
from telegram import Update
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
)

# Load Proxy from Environment Variable
PROXY_URL = os.getenv("PROXY_URL")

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
                "domain": domain,
                "path": path,
                "secure": secure.upper() == "TRUE",
                "expirationDate": int(expiry) if expiry.isdigit() else 0,
                "name": name,
                "value": value,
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
            "domain": ".netflix.com",
            "path": "/",
            "secure": True,
            "expirationDate": 0,
            "name": name.strip(),
            "value": value.strip(),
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
# 2. SESSION & VALIDATION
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
    
    # Apply the proxy to the session if it exists
    if PROXY_URL:
        sess.proxies.update({
            "http": PROXY_URL,
            "https": PROXY_URL
        })

    for c in cookies:
        sess.cookies.set(
            c.get("name"),
            c.get("value"),
            domain=c.get("domain", ".netflix.com"),
            path=c.get("path", "/"),
        )
    return sess


def is_cookie_valid(sess: requests.Session) -> bool:
    try:
        r = sess.get("https://www.netflix.com/account", timeout=15, allow_redirects=True)
        if "/login" in r.url.lower():
            return False
        return any(k in r.text.lower() for k in ["account", "membership", "profile"])
    except Exception as e:
        print(f"❌ Validation Request Failed: {e}")
        return False


# ══════════════════════════════════════════════════════════════
# 3. NFTOKEN FETCH (iOS endpoint)
# ══════════════════════════════════════════════════════════════

NFTOKEN_URL = "https://ios.prod.ftl.netflix.com/iosui/user/15.48"
NFTOKEN_PARAMS = {
    "appVersion": "15.48.1",
    "config": '{"gamesInTrailersEnabled":false,"isManualQrCodeFlowEnabled":true}',
    "device_type": "phone",
    "esn": "NFANDROID2-PR-00000000-0000-0000-0000-0000000000000000000000000000000000000000000000000000",
    "flow": "login",
    "locale": "en-US",
    "progressive": "false",
    "responseFormat": "json",
}
NFTOKEN_HEADERS = {
    "User-Agent": "Argo/15.48.1 (iPhone; iOS 15.8.5; Scale/2.00)",
    "x-netflix.request.attempt": "1",
    "x-netflix.context.form-factor": "phone",
    "x-netflix.context.app-version": "15.48.1",
}


def fetch_nftoken(sess: requests.Session) -> str | None:
    try:
        original = dict(sess.headers)
        sess.headers.update(NFTOKEN_HEADERS)

        nfid = sess.cookies.get("NetflixId")
        if nfid:
            sess.cookies.set("NetflixId", urllib.parse.unquote(nfid), domain=".netflix.com")

        r = sess.get(NFTOKEN_URL, params=NFTOKEN_PARAMS, timeout=20, verify=False)
        sess.headers.clear()
        sess.headers.update(original)

        if r.status_code == 200:
            data = r.json()
            token = data.get("value", {}).get("account", {}).get("token")
            if not token:
                print(f"❌ Response JSON missing token: {data}")
            return token
        else:
            print(f"❌ Netflix API Error {r.status_code}: {r.text}")
            return None
    except Exception as e:
        print(f"❌ Request Failed: {e}")
        return None


# ══════════════════════════════════════════════════════════════
# 4. GENERATE LINKS
# ══════════════════════════════════════════════════════════════

def generate_links(token: str) -> dict[str, str]:
    return {
        "🖥️ PC / Browser": f"https://netflix.com/?nftoken={token}",
        "📺 TV (Smart TV / Streaming Stick)": f"https://netflix.com/tv2?nftoken={token}",
        "📱 Mobile (iPhone & Android)": f"https://netflix.com/unsupported?nftoken={token}",
    }


# ══════════════════════════════════════════════════════════════
# 5. TELEGRAM BOT HANDLERS
# ══════════════════════════════════════════════════════════════

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text(
        "👋 Send me your Netflix cookies and I'll generate direct login links for PC, TV, and Mobile.\n\n"
        "You can send:\n"
        "• 📄 A **.txt** file (Netscape format)\n"
        "• 📄 A **.json** file (Cookie array)\n"
        "• 💬 A **raw Cookie header** as text (e.g. `Cookie: name=value; name2=value2`)\n\n"
        "⚠️ Only use cookies you own.",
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

    await status_msg.edit_text(f"🔐 {len(cookies)} cookie(s) parsed. Validating session...")

    sess = build_session(cookies)
    if not is_cookie_valid(sess):
        await status_msg.edit_text(
            "❌ **Cookies are expired or invalid.**\n"
            "Please export fresh cookies from a logged-in Netflix session.",
            parse_mode="Markdown",
        )
        return

    await status_msg.edit_text("✅ Cookies are valid. Fetching nftoken...")

    token = fetch_nftoken(sess)
    if not token:
        await status_msg.edit_text("⚠️ Valid cookies, but nftoken could not be generated.")
        return

    links = generate_links(token)
    lines = ["**✅ LOGIN LINKS GENERATED**\n"]
    for platform, link in links.items():
        lines.append(f"{platform}:\n`{link}`\n")

    await status_msg.edit_text("\n".join(lines), parse_mode="Markdown")


# ══════════════════════════════════════════════════════════════
# 6. MAIN — RUN POLLING
# ══════════════════════════════════════════════════════════════

if __name__ == "__main__":
    BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
    if not BOT_TOKEN:
        raise SystemExit("Set the TELEGRAM_BOT_TOKEN environment variable first.")

    app = ApplicationBuilder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(MessageHandler(filters.Document.ALL, handle_document))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    print(f"🤖 Bot is running... (Proxy loaded: {bool(PROXY_URL)})")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

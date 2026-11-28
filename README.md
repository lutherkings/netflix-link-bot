# 🎬 Netflix Link Bot — Telegram Edition

A lightweight Telegram bot that takes Netflix cookie files and returns **direct instant-login links** for PC, TV, and mobile devices. Runs entirely on **GitHub Actions** — no server, no local installation.

> ⚠️ **Educational use only.** Use only with cookies from your own Netflix account.

## ✨ Features

- 📂 Supports Netscape `.txt`, JSON `.json`, and raw `Cookie:` header strings
- 🔍 Auto-detects cookie format
- ✅ Validates cookies before generating links
- 🎟️ Generates `nftoken` instant-login tokens
- 🔗 Returns three device-specific login links per request
- ☁️ Runs 24/7 on GitHub Actions (free)
- 🔒 Bot token stored as GitHub Secret

## 🚀 Setup

1. Fork or clone this repo
2. Talk to [@BotFather](https://t.me/BotFather) on Telegram → `/newbot` → copy token
3. **Settings → Secrets and variables → Actions → New repository secret**
   - Name: `TELEGRAM_BOT_TOKEN`
   - Value: your token
4. **Actions tab → Netflix Link Bot → Run workflow**

## 💬 Usage

Send your bot one of:
- A `.txt` file (Netscape format)
- A `.json` file (cookie array)
- A raw `Cookie: name=value; ...` message

The bot replies with login links for PC, TV, and mobile.

## ⚠️ Disclaimer

Educational use only. Use only with cookies from your own account. Misuse violates Netflix's Terms of Service.

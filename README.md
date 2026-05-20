# Vara Signal Monitor Bot

Telegram bot that monitors Vara Signals group and tracks Win/Loss automatically.

## Railway Deploy Steps

### 1. Environment Variables (Railway Dashboard-ல் set பண்ணு)

| Variable | Value | எங்கே கிடைக்கும் |
|---|---|---|
| `BOT_TOKEN` | `1234567:ABCdef...` | @BotFather |
| `SIGNAL_GROUP_ID` | `-1001234567890` | Group-ல் bot add பண்ணி getUpdates |
| `MY_CHAT_ID` | `987654321` | @userinfobot |

### 2. Group ID கண்டுபிடிக்கும் முறை

1. Bot-ஐ Vara Signals group-ல் add பண்ணு
2. Group-ல் ஒரு message அனுப்பு
3. Browser-ல் திற: `https://api.telegram.org/bot<TOKEN>/getUpdates`
4. `"chat":{"id":-100XXXXXXX}` — இந்த negative number-தான் Group ID

### 3. Railway Deploy

```bash
# GitHub repo create பண்ணி இந்த files push பண்ணு
git init
git add .
git commit -m "Vara signal monitor bot"
git push origin main
```

Railway.app → New Project → Deploy from GitHub → Repo select → 
Variables tab-ல் 3 values add பண்ணு → Deploy!

## Bot Commands

| Command | Description |
|---|---|
| `/start` | Bot status check |
| `/stats` | Win/Loss statistics |
| `/active` | Current active signals |
| `/history` | Last 10 signals |

## Auto Notifications

- 📊 New signal detected → உடனே alert
- ✅ TP Hit → WIN notification + running score
- ❌ SL Hit → LOSS notification + running score  
- ⚠️ Trade cancelled → Alert

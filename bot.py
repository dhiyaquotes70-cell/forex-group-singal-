import os
import re
import logging
from datetime import datetime
import telebot

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

# ── Railway Environment Variables ──────────────────────────────────
BOT_TOKEN  = os.environ.get("BOT_TOKEN", "")
MY_CHAT_ID = int(os.environ.get("MY_CHAT_ID", "0"))
CHANNEL    = "@United_Kings_Signals_official"   # hardcoded — no ID needed

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN set பண்ணவில்லை!")

bot = telebot.TeleBot(BOT_TOKEN)

# ── In-memory store ────────────────────────────────────────────────
trades = {}
stats  = {"total": 0, "wins": 0, "losses": 0}

# ══════════════════════════════════════════════════════════════════
# Signal Parser
# ══════════════════════════════════════════════════════════════════
def parse_signal(text):
    s = {}

    pair = re.search(r'\b([A-Z]{2,10}[/\-]?USDT?)\b', text)
    if pair:
        s['pair'] = pair.group(1).replace('/', '').replace('-', '')
    else:
        p2 = re.search(r'[#$]([A-Z]{2,8})', text)
        s['pair'] = (p2.group(1) + "USDT") if p2 else None

    if not s['pair']:
        return None

    if re.search(r'\bLONG\b|\bBUY\b', text, re.IGNORECASE):
        s['direction'] = '🟢 LONG'
    elif re.search(r'\bSHORT\b|\bSELL\b', text, re.IGNORECASE):
        s['direction'] = '🔴 SHORT'
    else:
        s['direction'] = '❓ Unknown'

    entry = re.search(r'(?:Entry|Enter|Buy\s*@|@)[:\s]*(\d+[\.,]?\d*)', text, re.IGNORECASE)
    if entry:
        s['entry'] = float(entry.group(1).replace(',', ''))

    tps = re.findall(r'TP\s*\d*[:\s]+(\d+[\.,]?\d*)', text, re.IGNORECASE)
    s['tp_levels'] = [float(t.replace(',', '')) for t in tps] if tps else []

    sl = re.search(r'(?:SL|S\.L|Stop\s*Loss)[:\s]+(\d+[\.,]?\d*)', text, re.IGNORECASE)
    if sl:
        s['sl'] = float(sl.group(1).replace(',', ''))

    s['status'] = 'ACTIVE'
    s['time']   = datetime.now().strftime('%d/%m %H:%M')
    return s

def close_latest(status):
    for tid in sorted(trades.keys(), reverse=True):
        if trades[tid]['status'] == 'ACTIVE':
            trades[tid]['status']     = status
            trades[tid]['close_time'] = datetime.now().strftime('%d/%m %H:%M')
            break

# ══════════════════════════════════════════════════════════════════
# Channel Monitor — username-based, no bot-add needed
# ══════════════════════════════════════════════════════════════════
@bot.channel_post_handler(func=lambda msg: True)
def on_channel_post(message):
    """Public channel posts — bot channel-ல் add பண்ணாமலே படிக்கும்"""
    text = message.text or message.caption or ""
    if not text.strip():
        return

    logger.info(f"Channel post: {text[:60]}")

    # ── New Signal ─────────────────────────────────────────────
    is_signal = any(kw in text.upper() for kw in
                    ['ENTRY', 'TP1', 'TP 1', 'TAKE PROFIT', 'BUY @', 'LONG', 'SHORT', 'SL'])

    if is_signal and re.search(r'\d{3,}', text):
        sig = parse_signal(text)
        if sig:
            stats['total'] += 1
            trades[message.message_id] = sig
            tp_str = " | ".join(map(str, sig.get('tp_levels', ['?']))) or '?'
            bot.send_message(MY_CHAT_ID,
                f"📊 *புதிய Signal!*\n"
                f"━━━━━━━━━━━━━━\n"
                f"🪙 Pair: `{sig.get('pair','?')}`\n"
                f"📈 Direction: {sig.get('direction','?')}\n"
                f"🎯 Entry: `{sig.get('entry','?')}`\n"
                f"✅ TP: `{tp_str}`\n"
                f"🛑 SL: `{sig.get('sl','?')}`\n"
                f"⏰ Time: {sig['time']}",
                parse_mode='Markdown')
            return

    # ── TP Hit ─────────────────────────────────────────────────
    if re.search(r'TP\s*\d*\s*(?:HIT|DONE|REACHED|✅)|TARGET\s*HIT|PROFIT\s*BOOKED', text, re.IGNORECASE):
        close_latest('TP_HIT')
        stats['wins'] += 1
        wr = (stats['wins'] / stats['total'] * 100) if stats['total'] else 0
        bot.send_message(MY_CHAT_ID,
            f"✅ *TP HIT! — WIN* 🎉\n"
            f"━━━━━━━━━━━━━━\n"
            f"{text[:250]}\n"
            f"━━━━━━━━━━━━━━\n"
            f"📊 {stats['wins']}W / {stats['losses']}L ({wr:.1f}% win rate)",
            parse_mode='Markdown')
        return

    # ── SL Hit ─────────────────────────────────────────────────
    if re.search(r'SL\s*(?:HIT|DONE|REACHED|❌)|STOP\s*(?:LOSS\s*)?HIT', text, re.IGNORECASE):
        close_latest('SL_HIT')
        stats['losses'] += 1
        wr = (stats['wins'] / stats['total'] * 100) if stats['total'] else 0
        bot.send_message(MY_CHAT_ID,
            f"❌ *SL HIT! — LOSS*\n"
            f"━━━━━━━━━━━━━━\n"
            f"{text[:250]}\n"
            f"━━━━━━━━━━━━━━\n"
            f"📊 {stats['wins']}W / {stats['losses']}L ({wr:.1f}% win rate)",
            parse_mode='Markdown')
        return

    # ── Cancel ─────────────────────────────────────────────────
    if re.search(r'CANCEL|CLOSE\s*TRADE|AVOID|IGNORE', text, re.IGNORECASE):
        close_latest('CANCELLED')
        bot.send_message(MY_CHAT_ID, f"⚠️ *Trade Cancelled*\n{text[:200]}", parse_mode='Markdown')

# ══════════════════════════════════════════════════════════════════
# Personal Chat Commands
# ══════════════════════════════════════════════════════════════════
def is_me(m):
    return m.chat.id == MY_CHAT_ID

@bot.message_handler(commands=['start'], func=is_me)
def cmd_start(m):
    bot.send_message(MY_CHAT_ID,
        "🤖 *United Kings Signal Monitor*\n\n"
        "Channel monitor பண்றேன்!\n\n"
        "/stats — Win/Loss பார்\n"
        "/active — Active signals\n"
        "/history — Last 10 signals",
        parse_mode='Markdown')

@bot.message_handler(commands=['stats'], func=is_me)
def cmd_stats(m):
    t = stats['total']
    w = stats['wins']
    l = stats['losses']
    a = sum(1 for x in trades.values() if x['status'] == 'ACTIVE')
    wr = (w / t * 100) if t else 0
    bar = "🟢" * int(wr / 10) + "⬜" * (10 - int(wr / 10))
    bot.send_message(MY_CHAT_ID,
        f"📊 *Signal Stats*\n"
        f"━━━━━━━━━━━━━━\n"
        f"📨 Total  : {t}\n"
        f"✅ Wins   : {w}\n"
        f"❌ Losses : {l}\n"
        f"⏳ Active : {a}\n"
        f"━━━━━━━━━━━━━━\n"
        f"🎯 Win Rate: {wr:.1f}%\n{bar}",
        parse_mode='Markdown')

@bot.message_handler(commands=['active'], func=is_me)
def cmd_active(m):
    active = [(k, v) for k, v in trades.items() if v['status'] == 'ACTIVE']
    if not active:
        bot.send_message(MY_CHAT_ID, "⏳ Active signals இல்லை.")
        return
    msg = f"⏳ *Active ({len(active)})*\n━━━━━━━━━━━━━━\n"
    for _, t in active:
        msg += f"🪙 {t.get('pair')} {t.get('direction')} | Entry: {t.get('entry','?')} | SL: {t.get('sl','?')} | {t.get('time')}\n"
    bot.send_message(MY_CHAT_ID, msg, parse_mode='Markdown')

@bot.message_handler(commands=['history'], func=is_me)
def cmd_history(m):
    closed = [(k, v) for k, v in trades.items() if v['status'] != 'ACTIVE']
    last10 = sorted(closed, key=lambda x: x[0], reverse=True)[:10]
    if not last10:
        bot.send_message(MY_CHAT_ID, "📜 History இல்லை.")
        return
    msg = "📜 *Last 10 Signals*\n━━━━━━━━━━━━━━\n"
    for _, t in last10:
        icon = "✅" if t['status'] == 'TP_HIT' else ("❌" if t['status'] == 'SL_HIT' else "⚠️")
        msg += f"{icon} {t.get('pair','?')} {t.get('direction','?')} — {t.get('close_time', t.get('time','?'))}\n"
    bot.send_message(MY_CHAT_ID, msg, parse_mode='Markdown')

# ══════════════════════════════════════════════════════════════════
# Start
# ══════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    logger.info("🤖 Bot starting — monitoring @United_Kings_Signals_official")
    try:
        bot.send_message(MY_CHAT_ID, "🟢 *Bot Online!*\n@United_Kings_Signals_official monitor பண்றேன்...", parse_mode='Markdown')
    except Exception as e:
        logger.warning(f"Startup msg failed: {e}")
    bot.infinity_polling(logger_level=logging.WARNING)

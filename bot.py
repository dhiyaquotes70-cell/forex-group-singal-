import os
import re
import logging
from datetime import datetime
import telebot

logging.basicConfig(level=logging.INFO, format='%(asctime)s [%(levelname)s] %(message)s')
logger = logging.getLogger(__name__)

BOT_TOKEN  = os.environ.get("BOT_TOKEN", "")
MY_CHAT_ID = int(os.environ.get("MY_CHAT_ID", "0"))

if not BOT_TOKEN:
    raise ValueError("BOT_TOKEN set பண்ணவில்லை!")

bot    = telebot.TeleBot(BOT_TOKEN)
trades = {}
stats  = {"total": 0, "wins": 0, "losses": 0}

# ══════════════════════════════════════════════════════════════════
# Parser — United Kings Signal Format
# Example:
#   Sell Gold @4539.5-4549.5
#   Sl :4553.5
#   Tp1:4535.5
#   Tp2:4533
# ══════════════════════════════════════════════════════════════════
def parse_signal(text):
    s = {}

    # ── Direction + Pair ──────────────────────────────────────
    # "Buy Gold", "Sell Gold", "Buy BTCUSDT", "Sell EURUSD" etc.
    dm = re.search(
        r'\b(Buy|Sell|Long|Short)\s+([A-Za-z0-9/]+)',
        text, re.IGNORECASE
    )
    if dm:
        direction_raw = dm.group(1).upper()
        pair_raw      = dm.group(2).upper()

        s['direction'] = '🟢 BUY'  if direction_raw in ('BUY',  'LONG')  else '🔴 SELL'
        s['direction_raw'] = direction_raw

        # Normalize common names
        pair_map = {
            'GOLD': 'XAUUSD', 'SILVER': 'XAGUSD',
            'OIL': 'XTIUSD',  'BTC': 'BTCUSDT',
            'ETH': 'ETHUSDT',
        }
        s['pair'] = pair_map.get(pair_raw, pair_raw)
    else:
        return None

    # ── Entry (single or range "4539.5-4549.5") ───────────────
    entry_m = re.search(
        r'@\s*([\d.]+)\s*[-–]\s*([\d.]+)',   # range
        text
    )
    if entry_m:
        e1 = float(entry_m.group(1))
        e2 = float(entry_m.group(2))
        s['entry']       = f"{e1} - {e2}"
        s['entry_mid']   = round((e1 + e2) / 2, 2)
    else:
        single = re.search(r'@\s*([\d.]+)', text)
        if single:
            s['entry']     = float(single.group(1))
            s['entry_mid'] = float(single.group(1))

    # ── Stop Loss  "Sl :4553.5" ────────────────────────────────
    sl_m = re.search(r'\bS[lL]\s*:?\s*([\d.]+)', text)
    if sl_m:
        s['sl'] = float(sl_m.group(1))

    # ── Take Profit levels  "Tp1:4535.5"  "Tp2:4533" ──────────
    tps = re.findall(r'\bTp\s*\d*\s*:?\s*([\d.]+)', text, re.IGNORECASE)
    s['tp_levels'] = [float(t) for t in tps]
    s['tp_hit']    = [False] * len(s['tp_levels'])

    s['status'] = 'ACTIVE'
    s['time']   = datetime.now().strftime('%d/%m %H:%M')
    s['raw']    = text[:300]
    return s


def close_latest(status):
    for tid in sorted(trades.keys(), reverse=True):
        if trades[tid]['status'] == 'ACTIVE':
            trades[tid]['status']     = status
            trades[tid]['close_time'] = datetime.now().strftime('%d/%m %H:%M')
            return trades[tid]
    return None


def win_rate_str():
    t = stats['total']
    if t == 0:
        return "0W / 0L (0%)"
    wr = stats['wins'] / t * 100
    return f"{stats['wins']}W / {stats['losses']}L ({wr:.1f}%)"


# ══════════════════════════════════════════════════════════════════
# Channel Post Handler
# ══════════════════════════════════════════════════════════════════
@bot.channel_post_handler(func=lambda msg: True)
def on_post(message):
    text = message.text or message.caption or ""
    if not text.strip():
        return

    logger.info(f"Post: {text[:80].strip()}")

    # ── 1. New Signal detect ──────────────────────────────────
    has_direction = re.search(r'\b(Buy|Sell|Long|Short)\s+\w', text, re.IGNORECASE)
    has_price     = re.search(r'@\s*[\d.]+', text)
    has_sl        = re.search(r'\bS[lL]\s*:', text)

    if has_direction and (has_price or has_sl):
        sig = parse_signal(text)
        if sig:
            stats['total'] += 1
            trades[message.message_id] = sig

            tp_lines = ""
            for i, tp in enumerate(sig.get('tp_levels', []), 1):
                tp_lines += f"  TP{i}: `{tp}`\n"
            if not tp_lines:
                tp_lines = "  `?`\n"

            notify = (
                f"📊 *புதிய Signal!*\n"
                f"━━━━━━━━━━━━━━━━\n"
                f"🪙 Pair      : `{sig.get('pair','?')}`\n"
                f"📈 Direction : {sig.get('direction','?')}\n"
                f"🎯 Entry     : `{sig.get('entry','?')}`\n"
                f"🛑 SL        : `{sig.get('sl','?')}`\n"
                f"✅ TPs:\n{tp_lines}"
                f"━━━━━━━━━━━━━━━━\n"
                f"⏰ {sig['time']} | 📊 {win_rate_str()}"
            )
            bot.send_message(MY_CHAT_ID, notify, parse_mode='Markdown')
            return

    # ── 2. TP Hit ─────────────────────────────────────────────
    tp_hit = re.search(
        r'TP\s*\d*\s*(?:HIT|DONE|REACHED|✅|🎯)'
        r'|TARGET\s*(?:HIT|DONE)'
        r'|PROFIT\s*BOOKED'
        r'|CLOSED\s*IN\s*PROFIT',
        text, re.IGNORECASE
    )
    if tp_hit:
        trade = close_latest('TP_HIT')
        stats['wins'] += 1
        pair = trade.get('pair', '?') if trade else '?'
        bot.send_message(MY_CHAT_ID,
            f"✅ *TP HIT! WIN* 🎉\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"🪙 {pair}\n"
            f"{text[:200]}\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"📊 Running: {win_rate_str()}",
            parse_mode='Markdown')
        return

    # ── 3. SL Hit ─────────────────────────────────────────────
    sl_hit = re.search(
        r'SL\s*(?:HIT|DONE|REACHED|❌)'
        r'|STOP\s*(?:LOSS\s*)?HIT'
        r'|CLOSED\s*IN\s*LOSS',
        text, re.IGNORECASE
    )
    if sl_hit:
        trade = close_latest('SL_HIT')
        stats['losses'] += 1
        pair = trade.get('pair', '?') if trade else '?'
        bot.send_message(MY_CHAT_ID,
            f"❌ *SL HIT! LOSS*\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"🪙 {pair}\n"
            f"{text[:200]}\n"
            f"━━━━━━━━━━━━━━━━\n"
            f"📊 Running: {win_rate_str()}",
            parse_mode='Markdown')
        return

    # ── 4. Cancel / Update ────────────────────────────────────
    if re.search(r'\bCANCEL\b|\bAVOID\b|\bIGNORE\b|\bCLOSE\s*TRADE\b', text, re.IGNORECASE):
        trade = close_latest('CANCELLED')
        pair  = trade.get('pair', '?') if trade else '?'
        bot.send_message(MY_CHAT_ID,
            f"⚠️ *Trade Cancelled — {pair}*\n{text[:150]}",
            parse_mode='Markdown')


# ══════════════════════════════════════════════════════════════════
# Personal Commands
# ══════════════════════════════════════════════════════════════════
def is_me(m):
    return m.chat.id == MY_CHAT_ID

@bot.message_handler(commands=['start'], func=is_me)
def cmd_start(m):
    bot.send_message(MY_CHAT_ID,
        "🤖 *United Kings Signal Monitor*\n\n"
        "Channel: @United\\_Kings\\_Signals\\_official\n\n"
        "Commands:\n"
        "/stats — Win/Loss statistics\n"
        "/active — Active signals இப்போ\n"
        "/history — Last 10 signals",
        parse_mode='Markdown')

@bot.message_handler(commands=['stats'], func=is_me)
def cmd_stats(m):
    t  = stats['total']
    w  = stats['wins']
    l  = stats['losses']
    a  = sum(1 for x in trades.values() if x['status'] == 'ACTIVE')
    wr = (w / t * 100) if t else 0
    bar = "🟢" * int(wr / 10) + "⬜" * (10 - int(wr / 10))
    bot.send_message(MY_CHAT_ID,
        f"📊 *Signal Stats*\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"📨 Total Signals : {t}\n"
        f"✅ Wins (TP Hit) : {w}\n"
        f"❌ Losses (SL)   : {l}\n"
        f"⏳ Active now    : {a}\n"
        f"━━━━━━━━━━━━━━━━\n"
        f"🎯 Win Rate: {wr:.1f}%\n"
        f"{bar}",
        parse_mode='Markdown')

@bot.message_handler(commands=['active'], func=is_me)
def cmd_active(m):
    active = [(k, v) for k, v in trades.items() if v['status'] == 'ACTIVE']
    if not active:
        bot.send_message(MY_CHAT_ID, "⏳ Active signals இல்லை இப்போ.")
        return
    msg = f"⏳ *Active Signals ({len(active)})*\n━━━━━━━━━━━━━━━━\n"
    for _, t in active:
        tps = " | ".join(map(str, t.get('tp_levels', []))) or '?'
        msg += (
            f"🪙 *{t.get('pair','?')}* {t.get('direction','?')}\n"
            f"   Entry: `{t.get('entry','?')}` | SL: `{t.get('sl','?')}`\n"
            f"   TP: `{tps}`\n"
            f"   🕐 {t.get('time','?')}\n\n"
        )
    bot.send_message(MY_CHAT_ID, msg, parse_mode='Markdown')

@bot.message_handler(commands=['history'], func=is_me)
def cmd_history(m):
    closed = [(k, v) for k, v in trades.items() if v['status'] != 'ACTIVE']
    last10 = sorted(closed, key=lambda x: x[0], reverse=True)[:10]
    if not last10:
        bot.send_message(MY_CHAT_ID, "📜 History இல்லை இன்னும்.")
        return
    msg = "📜 *Last 10 Signals*\n━━━━━━━━━━━━━━━━\n"
    for _, t in last10:
        icon = {"TP_HIT": "✅", "SL_HIT": "❌", "CANCELLED": "⚠️"}.get(t['status'], "❓")
        closed_t = t.get('close_time', t.get('time', '?'))
        msg += f"{icon} *{t.get('pair','?')}* {t.get('direction','?')} — {closed_t}\n"
    bot.send_message(MY_CHAT_ID, msg, parse_mode='Markdown')

# ══════════════════════════════════════════════════════════════════
# Run
# ══════════════════════════════════════════════════════════════════
if __name__ == "__main__":
    logger.info("🤖 Bot starting — @United_Kings_Signals_official")
    try:
        bot.send_message(MY_CHAT_ID,
            "🟢 *Bot Online!*\n"
            "@United\\_Kings\\_Signals\\_official monitor பண்றேன்...\n\n"
            "Signal வந்தால் உடனே notify பண்றேன் 📊",
            parse_mode='Markdown')
    except Exception as e:
        logger.warning(f"Startup msg failed: {e}")
    bot.infinity_polling(logger_level=logging.WARNING)

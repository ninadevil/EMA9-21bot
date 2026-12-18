"""CMC EMA 9/21 Crossback – Signal-Bot

TradingView (Pine-Strategie, Webhook-Alarm)  →  Railway (dieser Server)  →  Telegram

Start lokal:   python main.py            (oder: uvicorn main:app --port 8000)
Start Railway: wird automatisch erkannt (FastAPI + uvicorn)
"""
import asyncio
import csv
import html
import io
import json
import logging
import math
import os
from contextlib import asynccontextmanager
from datetime import datetime
from zoneinfo import ZoneInfo

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse

import calendar_guard
import config
import db
import execution
import stats

log = logging.getLogger("cmc")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
TZ = ZoneInfo(config.TIMEZONE)

tg_app = None              # telegram.ext.Application, falls Token gesetzt
_background: set = set()   # laufende Hintergrundaufgaben (gegen Garbage Collection)


# ════════════════════════════════════════════════════════════════════════════
#  Hilfsfunktionen
# ════════════════════════════════════════════════════════════════════════════
def fnum(x) -> str:
    if x is None:
        return "–"
    try:
        x = float(x)
    except (TypeError, ValueError):
        return str(x)
    s = f"{x:.8f}".rstrip("0").rstrip(".")
    return s or "0"


def to_float(x):
    """Zahl aus JSON-Wert; None bei fehlend, unersetztem Platzhalter, NaN oder Unendlich."""
    try:
        if x is None or isinstance(x, bool) or (isinstance(x, str) and ("{{" in x or not x.strip())):
            return None
        v = float(x)
        return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None


def tf_label(tf: str) -> str:
    tf = str(tf or "")
    if tf.isdigit():
        m = int(tf)
        return f"{m // 60}h" if m >= 60 and m % 60 == 0 else f"{m}m"
    return tf


def berlin_now() -> datetime:
    return datetime.now(TZ)


def day_start_ms() -> int:
    n = berlin_now()
    return int(n.replace(hour=0, minute=0, second=0, microsecond=0).timestamp() * 1000)


def in_trading_window(now: datetime) -> bool:
    minutes = now.hour * 60 + now.minute
    for part in config.TRADING_WINDOWS.split(","):
        part = part.strip()
        if not part or "-" not in part:
            continue
        a, b = part.split("-", 1)
        try:
            ah, am = map(int, a.split(":"))
            bh, bm = map(int, b.split(":"))
        except ValueError:
            continue
        start, end = ah * 60 + am, bh * 60 + bm
        if start <= end and start <= minutes < end:
            return True
        if start > end and (minutes >= start or minutes < end):   # über Mitternacht
            return True
    return False


def is_admin(chat_id: int) -> bool:
    return chat_id in config.ADMIN_IDS


def in_background(coro) -> None:
    """Telegram-Versand nach der Webhook-Antwort: TradingView bricht nach 3 Sekunden ab."""
    task = asyncio.create_task(coro)
    _background.add(task)
    task.add_done_callback(_background.discard)


# ════════════════════════════════════════════════════════════════════════════
#  Telegram-Versand
# ════════════════════════════════════════════════════════════════════════════
async def send(chat_id: int, text: str) -> None:
    if tg_app is None:
        log.info("[TELEGRAM AUS] an %s:\n%s", chat_id, text)
        return
    from telegram.error import BadRequest, Forbidden, RetryAfter
    for _ in range(3):
        try:
            await tg_app.bot.send_message(chat_id=chat_id, text=text, parse_mode="HTML", disable_web_page_preview=True)
            return
        except RetryAfter as e:
            await asyncio.sleep(float(e.retry_after) + 0.5)
        except Forbidden:
            db.remove_subscriber(chat_id)
            return
        except BadRequest as e:
            log.warning("Telegram BadRequest an %s: %s", chat_id, e)
            return
        except Exception as e:  # Netzwerkfehler: kurz warten und erneut versuchen
            log.error("Telegram-Fehler an %s: %s", chat_id, e)
            await asyncio.sleep(2)


async def broadcast(text: str) -> None:
    subs = db.active_subscribers()
    if tg_app is None:
        log.info("[BROADCAST an %d Abonnenten]\n%s", len(subs), text)
        return
    for cid in subs:
        await send(cid, text)
        await asyncio.sleep(0.05)   # Telegram-Ratelimit schonen


async def send_chunked(send_fn, text: str, limit: int = 3800) -> None:
    """Lange Antworten zeilenweise teilen (Telegram-Limit 4096 Zeichen, HTML-Tags bleiben ganz)."""
    chunk = ""
    for line in text.split("\n"):
        if chunk and len(chunk) + len(line) + 1 > limit:
            await send_fn(chunk)
            chunk = ""
        chunk = f"{chunk}\n{line}" if chunk else line
    if chunk:
        await send_fn(chunk)


async def notify_admins(text: str) -> None:
    for cid in config.ADMIN_IDS:
        await send(cid, text)


# ════════════════════════════════════════════════════════════════════════════
#  Nachrichtentexte
# ════════════════════════════════════════════════════════════════════════════
def signal_text(p: dict) -> str:
    long_ = p["side"] == "long"
    e, sl = to_float(p.get("entry_price")), to_float(p.get("stop_loss"))
    tp, tp1 = to_float(p.get("take_profit")), to_float(p.get("take_profit_1"))
    risk = abs(e - sl) if e is not None and sl is not None else None
    crv = abs(tp - e) / risk if tp is not None and risk else None
    valid = to_float(p.get("valid_until"))
    valid_txt = datetime.fromtimestamp(valid / 1000, TZ).strftime("%d.%m. %H:%M") if valid else "–"
    esc = lambda k: html.escape(str(p.get(k) or "–"))
    lines = [
        f"{'🟢 LONG' if long_ else '🔴 SHORT'} · <b>{html.escape(str(p.get('ticker') or p['symbol']))}</b> · {tf_label(p.get('timeframe'))}",
        "",
        f"Entry ({esc('order_type')}): <code>{fnum(e)}</code>",
        f"Stop-Loss: <code>{fnum(sl)}</code>  (Abstand {fnum(risk)})",
        f"Take-Profit: <code>{fnum(tp)}</code>" + (f"  (CRV {crv:.2f})" if crv else "  (dynamischer Exit)"),
    ]
    if tp1 is not None:
        lines.append(f"TP1 (Teilgewinn): <code>{fnum(tp1)}</code>")
    lines += [
        f"Größe: {fnum(p.get('qty'))} · Risiko: {fnum(p.get('risk_amount'))} {esc('currency')} ({fnum(p.get('risk_pct'))} %)",
        f"Gültig bis: {valid_txt} Uhr",
        "",
        f"<i>Variante: {esc('sweep_mode')} · {esc('entry_trigger')} · SL {esc('sl_model')[:1]} · {esc('tp_model')}</i>",
        f"<i>Session: {esc('session')} · Volatilität: {esc('vol_regime')} · Phase: {esc('phase')}</i>",
        "",
        "🧪 Test-Signal (CMC Crossback) – keine Anlageberatung, Live-Handel ist deaktiviert.",
    ]
    return "\n".join(lines)


# ════════════════════════════════════════════════════════════════════════════
#  Webhook-Verarbeitung
# ════════════════════════════════════════════════════════════════════════════
REQUIRED_SIGNAL = ("signal_id", "symbol", "side", "timeframe", "timestamp", "entry_price", "stop_loss", "qty")


def validate_signal(p: dict) -> str:
    missing = [k for k in REQUIRED_SIGNAL if p.get(k) in (None, "")]
    if missing:
        return "Pflichtfelder fehlen: " + ", ".join(missing)
    if p["side"] not in ("long", "short"):
        return "Ungültige Richtung"
    e, sl, q, ts = to_float(p["entry_price"]), to_float(p["stop_loss"]), to_float(p["qty"]), to_float(p["timestamp"])
    tp = to_float(p.get("take_profit"))
    if e is None or sl is None or q is None or q <= 0 or ts is None:
        return "Ungültige Zahlenwerte"
    if (p["side"] == "long" and sl >= e) or (p["side"] == "short" and sl <= e):
        return "Stop-Loss auf falscher Seite"
    if tp is not None and ((p["side"] == "long" and tp <= e) or (p["side"] == "short" and tp >= e)):
        return "Take-Profit auf falscher Seite"
    return ""


async def handle_signal(p: dict) -> dict:
    err = validate_signal(p)
    if err:
        db.log_event("invalid_signal", p.get("signal_id"), p)
        raise HTTPException(400, err)
    if db.get_trade(p["signal_id"]):
        db.log_event("duplicate", p["signal_id"], p)
        return {"status": "duplicate"}

    # Eine Pine-Instanz eröffnet nur bei flacher Position. Ist auf dem Server für dieselbe Instanz
    # (Symbol + TF + Variante) noch ein Trade offen, fehlt dessen Exit-Alarm: als "unbekannt"
    # abschließen (zählt nicht zur Statistik). Andere Varianten auf demselben Chart bleiben unberührt.
    orphans = db.open_trades_for(p["symbol"], p["timeframe"], str(p.get("variant") or ""))
    for o in orphans:
        db.update_trade(o["signal_id"], status="unknown", status_reason="Exit-Alarm fehlt", closed_at=db.now_ms())
    if orphans:
        in_background(notify_admins(f"⚠️ {len(orphans)} Test-Trade(s) ohne Exit-Alarm auf {html.escape(p['symbol'])} "
                                    f"{tf_label(p['timeframe'])} als 'unbekannt' geschlossen. Alarm-Einstellung prüfen."))

    now_ms = db.now_ms()
    ts, valid = int(to_float(p["timestamp"])), to_float(p.get("valid_until"))
    reason, status = "", "pending"
    news = calendar_guard.blocked(berlin_now())
    if db.is_paused():
        reason, status = "Kill-Switch aktiv", "rejected"
    elif now_ms - ts > config.MAX_SIGNAL_AGE_SEC * 1000 or (valid is not None and now_ms > valid):
        reason, status = "Signal veraltet", "stale"
    elif config.ALLOWED_SYMBOLS and p["symbol"] not in config.ALLOWED_SYMBOLS and p.get("ticker") not in config.ALLOWED_SYMBOLS:
        reason, status = "Symbol nicht freigegeben", "rejected"
    elif not in_trading_window(berlin_now()):
        reason, status = "Außerhalb der Server-Handelszeit", "rejected"
    elif news:
        reason, status = news, "rejected"
    elif config.MAX_SIGNALS_PER_DAY and db.count_today_signals(day_start_ms()) >= config.MAX_SIGNALS_PER_DAY:
        reason, status = "Tageslimit Signale erreicht", "rejected"
    elif config.MAX_OPEN_TRADES and len(db.open_trades()) >= config.MAX_OPEN_TRADES:
        reason, status = "Max. offene Trades erreicht", "rejected"

    if not db.insert_signal(p, status, reason):
        return {"status": "duplicate"}
    db.log_event("signal", p["signal_id"], p)

    if status != "pending":
        in_background(notify_admins(f"⛔ Signal abgelehnt: {html.escape(reason)}\n\n" + signal_text(p)))
        return {"status": status, "reason": reason}

    try:
        mode = execution.submit(p)
    except execution.ExecutionDisabled as e:
        mode = "paper"
        in_background(notify_admins(f"⚠️ {html.escape(str(e))}"))
    in_background(broadcast(signal_text(p)))
    return {"status": "accepted", "mode": mode}


async def handle_fill(p: dict) -> dict:
    sid = p.get("signal_id")
    db.log_event("fill", sid, p)
    t = db.get_trade(sid) if sid else None
    if not t:
        return {"status": "unknown_signal"}
    if t["status"] != "pending":
        return {"status": "ignored"}
    fill = to_float(p.get("fill_price")) or to_float(p.get("price")) or t["entry_price"]
    db.update_trade(sid, status="open", fill_price=fill)
    if t["entry_type"] == "limit":
        in_background(broadcast(f"📥 Limit gefüllt · {html.escape(str(t['ticker']))} {tf_label(t['timeframe'])} "
                                f"{t['side'].upper()} @ <code>{fnum(fill)}</code>"))
    return {"status": "filled"}


def _portion(raw, remaining: float) -> float:
    if raw in (None, "", "rest"):
        return remaining
    v = to_float(raw)
    return remaining if v is None else max(0.0, min(v, remaining))


async def handle_exit(p: dict) -> dict:
    sid = p.get("signal_id")
    t = db.get_trade(sid) if sid else None
    if not t:
        db.log_event("exit_unknown", sid, p)
        return {"status": "unknown_signal"}
    if t["status"] not in ("pending", "open"):
        db.log_event("exit_ignored", sid, p)
        return {"status": "ignored"}
    db.log_event("exit", sid, p)

    entry = t["fill_price"] if t["fill_price"] is not None else t["entry_price"]
    risk = abs(t["entry_price"] - t["stop_loss"])
    price = to_float(p.get("fill_price")) or to_float(p.get("price"))
    if price is None or not risk:
        in_background(notify_admins(f"⚠️ Exit ohne Preis für {html.escape(str(sid))}"))
        return {"status": "no_price"}
    d = 1 if t["side"] == "long" else -1
    r_leg = d * (price - entry) / risk
    portion = _portion(p.get("portion"), t["remaining"])
    remaining = round(t["remaining"] - portion, 6)
    r_total = t["r_total"] + portion * r_leg
    reason = str(p.get("reason", "EXIT"))
    fields = dict(remaining=remaining, r_total=r_total, exit_reasons=(t["exit_reasons"] + " " + reason).strip(),
                  fill_price=entry, status="open")
    closed = remaining <= 1e-6
    if closed:
        fields.update(status="closed", closed_at=db.now_ms())
    db.update_trade(sid, **fields)

    icon = {"TP": "✅", "TP1": "💰", "SL": "❌", "BE": "➖"}.get(reason, "🔚")
    head = f"{icon} {html.escape(reason)} · {html.escape(str(t['ticker']))} {tf_label(t['timeframe'])} {t['side'].upper()}"
    body = f"Exit @ <code>{fnum(price)}</code> · Teil {portion * 100:.0f} % · {r_leg:+.2f} R"
    tail = f"\n<b>Trade abgeschlossen: {r_total:+.2f} R</b>" if closed else f"\nRest offen: {remaining * 100:.0f} %"
    in_background(broadcast(f"{head}\n{body}{tail}"))
    return {"status": "closed" if closed else "partial", "r_total": r_total}


async def handle_cancel(p: dict) -> dict:
    sid = p.get("signal_id")
    db.log_event("cancel", sid, p)
    t = db.get_trade(sid) if sid else None
    if t and t["status"] == "pending":
        db.update_trade(sid, status="cancelled", status_reason=str(p.get("reason", "")), closed_at=db.now_ms())
        in_background(broadcast(f"🚫 Order verfallen · {html.escape(str(t['ticker']))} {tf_label(t['timeframe'])} "
                                f"{t['side'].upper()}: {html.escape(str(p.get('reason', '')))} – kein Trade."))
        return {"status": "cancelled"}
    return {"status": "ignored"}


HANDLERS = {"signal": handle_signal, "fill": handle_fill, "exit": handle_exit, "cancel": handle_cancel}


# ════════════════════════════════════════════════════════════════════════════
#  Telegram-Befehle
# ════════════════════════════════════════════════════════════════════════════
HELP = (
    "<b>CMC EMA 9/21 Crossback – Signal-Bot</b>\n\n"
    "/start – Signale abonnieren\n"
    "/stop – Abo beenden\n"
    "/stats – Auswertung je Testvariante\n"
    "/details – je Variante nach Symbol, TF, Richtung, Session, Volatilität\n"
    "/offen – offene Test-Trades\n"
    "/letzte – letzte 10 abgeschlossene Trades\n"
    "/hilfe – diese Übersicht\n\n"
    "<i>Admin: /pause (Kill-Switch), /resume, /status, /export, "
    "/sperre YYYY-MM-DD HH:MM [Notiz], /sperren, /sperre_weg ID</i>\n\n"
    "Alle Signale sind Test-Signale zur Strategieauswertung – keine Anlageberatung."
)


def build_telegram():
    from telegram import Update
    from telegram.ext import Application, CommandHandler, ContextTypes

    async def reply_long(u: Update, text: str):
        await send_chunked(u.message.reply_html, text)

    async def start(u: Update, c: ContextTypes.DEFAULT_TYPE):
        if not config.OPEN_REGISTRATION and not is_admin(u.effective_chat.id):
            await u.message.reply_text("Anmeldung ist derzeit geschlossen.")
            return
        new = db.add_subscriber(u.effective_chat.id, u.effective_user.full_name if u.effective_user else "")
        await u.message.reply_html(("✅ Abonniert!\n\n" if new else "Du bist bereits angemeldet.\n\n") + HELP)

    async def stop(u: Update, c):
        db.remove_subscriber(u.effective_chat.id)
        await u.message.reply_text("Abo beendet. Mit /start jederzeit wieder anmelden.")

    async def hilfe(u: Update, c):
        await u.message.reply_html(HELP)

    async def stats_cmd(u: Update, c):
        rows = db.trades("status='closed'")
        if not rows:
            await u.message.reply_text("Noch keine abgeschlossenen Test-Trades.")
            return
        parts = ["<i>Jede Testvariante wird getrennt ausgewertet.</i>"]
        for key, grp in stats.by_variant(rows).items():
            parts.append(stats.render(f"📊 {html.escape(key)}", stats.summarize([r["r_total"] for r in grp])))
        await reply_long(u, "\n\n".join(parts))

    async def details(u: Update, c):
        rows = db.trades("status='closed'")
        if not rows:
            await u.message.reply_text("Noch keine abgeschlossenen Test-Trades.")
            return
        out = []
        for key, grp in stats.by_variant(rows).items():
            out.append(f"<b>▶ {html.escape(key)}</b>")
            for col, title in (("ticker", "Symbol"), ("timeframe", "Timeframe"), ("side", "Richtung"),
                               ("session", "Session"), ("vol_regime", "Volatilität")):
                out.append(f"<u>{title}</u>")
                for k, s in stats.breakdown(grp, col).items():
                    out.append(f"• {html.escape(k)}: {s['n']} Tr · WR {stats.fmt(s['winrate'], '{:.0f}%')} · "
                               f"Exp {stats.fmt(s['exp_r'])} R · PF {stats.fmt(s['pf'])}")
            out.append("")
        out.append("<i>Gruppen unter 30 Trades sind statistisch kaum belastbar.</i>")
        await reply_long(u, "\n".join(out))

    async def offen(u: Update, c):
        rows = db.open_trades()
        if not rows:
            await u.message.reply_text("Keine offenen Test-Trades.")
            return
        await reply_long(u, "\n".join(
            f"• {html.escape(str(r['ticker']))} {tf_label(r['timeframe'])} {r['side'].upper()} · {r['status']} · "
            f"E {fnum(r['fill_price'] or r['entry_price'])} · SL {fnum(r['stop_loss'])} · TP {fnum(r['take_profit'])}"
            for r in rows))

    async def letzte(u: Update, c):
        rows = db.trades("status='closed'")[-10:]
        if not rows:
            await u.message.reply_text("Noch keine abgeschlossenen Test-Trades.")
            return
        await reply_long(u, "\n".join(
            f"• {datetime.fromtimestamp(r['closed_at'] / 1000, TZ):%d.%m. %H:%M} {html.escape(str(r['ticker']))} "
            f"{tf_label(r['timeframe'])} {r['side'].upper()} → <b>{r['r_total']:+.2f} R</b> ({html.escape(r['exit_reasons'])})"
            for r in rows))

    async def pause(u: Update, c):
        if not is_admin(u.effective_chat.id):
            return
        db.set_setting("paused", "1")
        await u.message.reply_text("🛑 Kill-Switch AKTIV – neue Signale werden abgelehnt.")

    async def resume(u: Update, c):
        if not is_admin(u.effective_chat.id):
            return
        db.set_setting("paused", "0")
        await u.message.reply_text("▶️ Signalbetrieb wieder aktiv.")

    async def status(u: Update, c):
        if not is_admin(u.effective_chat.id):
            return
        await u.message.reply_html(
            f"Kill-Switch: {'AKTIV' if db.is_paused() else 'aus'}\n"
            f"Live-Trading: {'AN' if config.LIVE_TRADING else 'aus (Papierhandel)'}\n"
            f"Abonnenten: {len(db.active_subscribers())}\n"
            f"Offene Test-Trades: {len(db.open_trades())}\n"
            f"Handelsfenster (Server): {html.escape(config.TRADING_WINDOWS)}\n"
            f"Wirtschaftskalender: {html.escape(calendar_guard.status())}\n"
            f"Aktuelle News-Sperre: {html.escape(calendar_guard.blocked(berlin_now()) or 'keine')}")

    async def sperre(u: Update, c):
        if not is_admin(u.effective_chat.id):
            return
        args = c.args or []
        dt = calendar_guard.parse_local(" ".join(args[:2])) if len(args) >= 2 else None
        if not dt:
            await u.message.reply_text("Format: /sperre 2026-12-18 14:30 US-CPI\n"
                                       f"Gesperrt wird {calendar_guard.BEFORE_MIN} Min. davor bis {calendar_guard.AFTER_MIN} Min. danach.")
            return
        bid = db.add_blackout(int(dt.timestamp() * 1000), " ".join(args[2:]))
        await u.message.reply_text(f"News-Sperre #{bid} gespeichert: {dt:%d.%m.%Y %H:%M} Uhr.")

    async def sperren(u: Update, c):
        if not is_admin(u.effective_chat.id):
            return
        rows = db.blackouts()
        await u.message.reply_text("\n".join(
            f"#{r['id']} {datetime.fromtimestamp(r['at_ms'] / 1000, TZ):%d.%m.%Y %H:%M} {r['note'] or ''}" for r in rows)
            or "Keine manuellen Sperren.")

    async def sperre_weg(u: Update, c):
        if not is_admin(u.effective_chat.id):
            return
        ok = bool(c.args) and c.args[0].isdigit() and db.delete_blackout(int(c.args[0]))
        await u.message.reply_text("Sperre gelöscht." if ok else "Format: /sperre_weg ID (siehe /sperren)")

    async def export(u: Update, c):
        if not is_admin(u.effective_chat.id):
            return
        rows = db.trades()
        buf = io.StringIO()
        cols = [k for k in rows[0].keys() if k != "payload"] if rows else ["signal_id"]
        w = csv.writer(buf, delimiter=";")
        w.writerow(cols)
        for r in rows:
            w.writerow([r[k] for k in cols])
        await u.message.reply_document(document=io.BytesIO(buf.getvalue().encode("utf-8-sig")),
                                       filename=f"cmc_crossback_trades_{berlin_now():%Y%m%d_%H%M}.csv")

    app_ = Application.builder().token(config.TELEGRAM_BOT_TOKEN).build()
    for name, fn in (("start", start), ("stop", stop), ("hilfe", hilfe), ("help", hilfe), ("stats", stats_cmd),
                     ("details", details), ("offen", offen), ("letzte", letzte), ("pause", pause),
                     ("resume", resume), ("status", status), ("export", export), ("sperre", sperre),
                     ("sperren", sperren), ("sperre_weg", sperre_weg)):
        app_.add_handler(CommandHandler(name, fn))
    return app_


# ════════════════════════════════════════════════════════════════════════════
#  FastAPI
# ════════════════════════════════════════════════════════════════════════════
@asynccontextmanager
async def lifespan(_app: FastAPI):
    global tg_app
    db.init()
    if not config.WEBHOOK_SECRET:
        log.warning("WEBHOOK_SECRET ist leer – Webhook ist deaktiviert!")
    if config.TELEGRAM_BOT_TOKEN:
        tg_app = build_telegram()
        await tg_app.initialize()
        await tg_app.start()
        await tg_app.updater.start_polling(drop_pending_updates=True)
        log.info("Telegram-Bot gestartet")
    else:
        log.warning("TELEGRAM_BOT_TOKEN fehlt – Nachrichten werden nur geloggt.")
    if calendar_guard.CALENDAR_URL:
        in_background(calendar_guard.refresh_feed(notify_admins))
    yield
    for t in list(_background):
        t.cancel()
    if tg_app is not None:
        await tg_app.updater.stop()
        await tg_app.stop()
        await tg_app.shutdown()


app = FastAPI(title="CMC Crossback Signal-Bot", lifespan=lifespan)


@app.get("/")
async def health():
    return PlainTextResponse("CMC Crossback Signal-Bot läuft.")


@app.post("/tv/{secret}")
async def tradingview(secret: str, request: Request):
    if not config.WEBHOOK_SECRET or secret != config.WEBHOOK_SECRET:
        raise HTTPException(404)
    if config.TV_IP_ALLOWLIST:
        ip = (request.headers.get("x-forwarded-for", "").split(",")[0].strip()
              or (request.client.host if request.client else ""))
        if ip not in config.TV_IPS:
            log.warning("Webhook von nicht freigegebener IP %s", ip)
            raise HTTPException(403)
    raw = (await request.body()).decode("utf-8", errors="replace")
    try:
        p = json.loads(raw)
        if not isinstance(p, dict):
            raise ValueError
    except ValueError:
        db.log_event("invalid_json", None, raw[:2000])
        raise HTTPException(400, "Kein gültiges JSON")
    if p.get("strategy_id") != config.STRATEGY_ID:
        db.log_event("wrong_strategy", p.get("signal_id"), p)
        raise HTTPException(400, "Unbekannte strategy_id")
    handler = HANDLERS.get(p.get("type"))
    if not handler:
        db.log_event("unknown_type", p.get("signal_id"), p)
        raise HTTPException(400, "Unbekannter Typ")
    return JSONResponse(await handler(p))


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=int(os.getenv("PORT", "8000")))

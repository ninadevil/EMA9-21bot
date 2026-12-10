"""
CMC EMA-9/21-Bot
================
Empfängt Alarme von TradingView (Webhook) und schickt sie dir per Telegram.
Der Bot handelt NICHT selbst – er meldet nur Setups, die du am Chart prüfst.

Umgebungsvariablen (bei Railway unter "Variables"):
  TELEGRAM_TOKEN    Token von @BotFather
  TELEGRAM_CHAT_ID  Deine Chat-ID (der Bot verrät sie dir nach /start)
  WEBHOOK_SECRET    Selbst ausgedachtes Passwort, gleich wie im TradingView-Indikator
  PORT              Setzt Railway automatisch
"""

import hmac
import html
import json
import logging
import os
import threading
import time
from collections import deque
from datetime import datetime
from zoneinfo import ZoneInfo

import requests
from flask import Flask, request
from waitress import serve

TOKEN = os.getenv("TELEGRAM_TOKEN", "").strip()
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "").strip()
SECRET = os.getenv("WEBHOOK_SECRET", "").strip()
PORT = int(os.getenv("PORT", "8080"))
TZ = ZoneInfo(os.getenv("TZ_NAME", "Europe/Berlin"))
API = f"https://api.telegram.org/bot{TOKEN}"
DRY_RUN = not TOKEN  # ohne Token: Nachrichten nur ins Log schreiben (zum Testen)

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ema-bot")

app = Flask(__name__)
lock = threading.Lock()
status = {"pausiert": False, "start": datetime.now(TZ), "empfangen": 0, "stumm": 0}
signale = deque(maxlen=20)


# ── Hilfsfunktionen ──────────────────────────────────────────────────────────
def zahl(text: str) -> str:
    """'43250.5' -> '43.250,5' (deutsches Format, Nachkommastellen bleiben)."""
    text = str(text).strip()
    wert = float(text)
    stellen = len(text.split(".")[1]) if "." in text else 0
    s = f"{wert:,.{stellen}f}"
    return s.replace(",", "X").replace(".", ",").replace("X", ".")


def komma(x: float, stellen: int = 2) -> str:
    return f"{x:.{stellen}f}".replace(".", ",")


def zeiteinheit(tf: str) -> str:
    if tf.isdigit():
        minuten = int(tf)
        if minuten % 60 == 0:
            return f"{minuten // 60}h"
        return f"{minuten}m"
    return tf  # z. B. D, W


def senden(text: str, chat_id: str | None = None) -> None:
    ziel = chat_id or CHAT_ID
    if DRY_RUN or not ziel:
        log.info("TELEGRAM (nicht gesendet):\n%s", text)
        return
    try:
        r = requests.post(
            f"{API}/sendMessage",
            json={"chat_id": ziel, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=15,
        )
        if not r.ok:
            log.warning("Telegram-Fehler %s: %s", r.status_code, r.text[:200])
    except requests.RequestException as e:
        log.warning("Telegram nicht erreichbar: %s", e)


def signal_lesen(d: dict) -> dict:
    richtung = str(d["richtung"]).upper()
    if richtung not in ("LONG", "SHORT"):
        raise ValueError("richtung muss LONG oder SHORT sein")
    e, s, z = float(d["einstieg"]), float(d["stop"]), float(d["ziel"])
    risiko = abs(e - s)
    if risiko <= 0:
        raise ValueError("Stop gleich Einstieg")
    return {
        "zeit": datetime.now(TZ),
        "richtung": richtung,
        "symbol": html.escape(str(d.get("symbol", "?"))),
        "boerse": html.escape(str(d.get("boerse", ""))),
        "tf": zeiteinheit(str(d.get("tf", "?"))),
        "gefiltert": bool(d.get("gefiltert", True)),
        "einstieg": e, "stop": s, "ziel": z,
        "einstieg_txt": zahl(d["einstieg"]), "stop_txt": zahl(d["stop"]), "ziel_txt": zahl(d["ziel"]),
        "stop_pct": risiko / e * 100,
        "crv": abs(z - e) / risiko,
    }


def signal_text(sig: dict, test: bool = False) -> str:
    farbe = "🟢" if sig["richtung"] == "LONG" else "🔴"
    filt = "gefiltert" if sig["gefiltert"] else "⚠️ UNGEFILTERT"
    kopf = "🧪 TEST – " if test else ""
    return "\n".join([
        f"{kopf}{farbe} <b>{sig['richtung']}-Setup · EMA 9/21</b> ({filt})",
        f"{sig['symbol']} · {sig['tf']} · {sig['zeit']:%d.%m. %H:%M} Uhr",
        "",
        f"Einstieg (Retest): <b>{sig['einstieg_txt']}</b>",
        f"Stop (hinter EMA 21): {sig['stop_txt']}  ({komma(sig['stop_pct'])} % entfernt)",
        f"Ziel: {sig['ziel_txt']}  (CRV 1:{komma(sig['crv'], 1)})",
        "",
        "<b>Vor dem Einstieg am Chart prüfen:</b>",
        "• Tieferes Tief → impulsives höheres Hoch → erster Retest? (Short gespiegelt)",
        "• Keine Seitwärtsphase, kein News- oder Fed-Tag?",
        "• Externe Liquidität als Ziel realistisch?",
        "• Größe berechnen: /groesse KONTO RISIKO%",
        "",
        "<i>Kein Auto-Trade. Erst prüfen, dann entscheiden.</i>",
    ])


HILFE = "\n".join([
    "<b>CMC EMA-9/21-Bot</b>",
    "Ich melde dir gefilterte EMA-9/21-Setups aus TradingView.",
    "",
    "/status – läuft der Bot, wie viele Signale?",
    "/letzte – die letzten 5 Signale",
    "/groesse 10000 1 – Positionsgröße fürs letzte Signal (Konto, Risiko in %)",
    "/pause – keine Meldungen mehr (Signale werden trotzdem gespeichert)",
    "/weiter – Meldungen wieder an",
    "/test – Beispielsignal schicken",
    "/hilfe – diese Übersicht",
])


# ── Telegram-Befehle ─────────────────────────────────────────────────────────
def befehl(text: str) -> str:
    teile = text.strip().split()
    cmd = teile[0].split("@")[0].lower() if teile else ""
    args = teile[1:]

    if cmd in ("/start", "/hilfe", "/help"):
        return HILFE

    if cmd == "/status":
        with lock:
            letzte = signale[0] if signale else None
            zeilen = [
                "<b>Status</b>",
                f"Meldungen: {'⏸ pausiert' if status['pausiert'] else '▶️ aktiv'}",
                f"Läuft seit: {status['start']:%d.%m. %H:%M} Uhr",
                f"Signale empfangen: {status['empfangen']} (davon stumm wegen Pause: {status['stumm']})",
            ]
        if letzte:
            zeilen.append(f"Letztes: {letzte['richtung']} {letzte['symbol']} {letzte['tf']} am {letzte['zeit']:%d.%m. %H:%M}")
        return "\n".join(zeilen)

    if cmd == "/pause":
        with lock:
            status["pausiert"] = True
        return "⏸ Pausiert. Signale werden gespeichert, aber nicht gemeldet. /weiter schaltet wieder ein."

    if cmd in ("/weiter", "/resume"):
        with lock:
            status["pausiert"] = False
        return "▶️ Meldungen sind wieder an."

    if cmd == "/letzte":
        with lock:
            liste = list(signale)[:5]
        if not liste:
            return "Noch keine Signale empfangen."
        return "<b>Letzte Signale</b>\n" + "\n".join(
            f"{'🟢' if s['richtung'] == 'LONG' else '🔴'} {s['zeit']:%d.%m. %H:%M} · {s['symbol']} {s['tf']} · "
            f"E {s['einstieg_txt']} / SL {s['stop_txt']}"
            for s in liste
        )

    if cmd == "/groesse":
        with lock:
            letzte = signale[0] if signale else None
        if not letzte:
            return "Noch kein Signal da. Erst wenn ein Signal kam, kann ich die Größe berechnen."
        try:
            konto = float(args[0].replace(".", "").replace(",", "."))
            prozent = float(args[1].replace(",", ".")) if len(args) > 1 else 1.0
        except (IndexError, ValueError):
            return "So geht’s: /groesse 10000 1  (Kontogröße, Risiko in %)"
        risiko = konto * prozent / 100
        positionswert = risiko / (letzte["stop_pct"] / 100)
        warnung = "\n⚠️ Mathias: maximal 1 % Risiko pro Trade." if prozent > 1 else ""
        return "\n".join([
            f"<b>Positionsgröße für {letzte['richtung']} {letzte['symbol']}</b>",
            f"Konto: {konto:,.0f} · Risiko {prozent:g} % = {risiko:,.2f}".replace(",", "X").replace(".", ",").replace("X", "."),
            f"Stop-Distanz: {komma(letzte['stop_pct'])} %",
            f"Positionswert: <b>{positionswert:,.0f}</b>".replace(",", "."),
            "",
            "<i>Position = Risiko ÷ Stop-Distanz. Gilt für lineare Produkte vor Kosten – "
            "bei Futures Kontraktwert/Tickwert, bei Hebel Margin beachten.</i>" + warnung,
        ])

    if cmd == "/test":
        beispiel = signal_lesen({
            "richtung": "LONG", "symbol": "BTCUSD", "tf": "60", "gefiltert": True,
            "einstieg": "43250.5", "stop": "42800.0", "ziel": "44151.5",
        })
        return signal_text(beispiel, test=True)

    return "Unbekannter Befehl. /hilfe zeigt alle Befehle."


def telegram_abfragen() -> None:
    """Holt neue Telegram-Nachrichten ab (Long Polling)."""
    offset = None
    while True:
        try:
            r = requests.get(f"{API}/getUpdates", params={"timeout": 50, "offset": offset}, timeout=60)
            daten = r.json()
            if not daten.get("ok"):
                log.warning("getUpdates: %s", daten)
                time.sleep(10)
                continue
            for upd in daten.get("result", []):
                offset = upd["update_id"] + 1
                msg = upd.get("message") or {}
                chat = str(msg.get("chat", {}).get("id", ""))
                text = msg.get("text", "")
                if not chat or not text.startswith("/"):
                    continue
                if not CHAT_ID:
                    senden(f"Deine Chat-ID ist <code>{chat}</code>.\nTrage sie bei Railway als TELEGRAM_CHAT_ID ein.", chat)
                    continue
                if chat != CHAT_ID:
                    log.info("Nachricht von fremdem Chat %s ignoriert", chat)
                    continue
                senden(befehl(text), chat)
        except Exception as e:  # Netzwerkfehler sollen den Bot nicht beenden
            log.warning("Polling-Fehler: %s", e)
            time.sleep(5)


# ── Webserver für TradingView ────────────────────────────────────────────────
@app.get("/")
def gesund():
    return "EMA-Bot läuft ✔"


@app.post("/webhook")
def webhook():
    if not SECRET:
        log.error("WEBHOOK_SECRET fehlt – alle Alarme werden abgelehnt.")
        return {"ok": False, "fehler": "kein Passwort eingerichtet"}, 503
    try:
        daten = json.loads(request.get_data(as_text=True))
    except json.JSONDecodeError:
        return {"ok": False, "fehler": "kein JSON"}, 400
    if not hmac.compare_digest(str(daten.get("secret", "")), SECRET):
        log.warning("Alarm mit falschem Passwort abgelehnt")
        return {"ok": False, "fehler": "falsches Passwort"}, 403
    try:
        sig = signal_lesen(daten)
    except (KeyError, ValueError) as e:
        return {"ok": False, "fehler": f"ungültige Daten: {e}"}, 400

    with lock:
        signale.appendleft(sig)
        status["empfangen"] += 1
        pausiert = status["pausiert"]
        if pausiert:
            status["stumm"] += 1
    log.info("Signal: %s %s %s", sig["richtung"], sig["symbol"], sig["tf"])
    if not pausiert:
        senden(signal_text(sig))
    return {"ok": True, "gemeldet": not pausiert}


if __name__ == "__main__":
    if DRY_RUN:
        log.warning("Kein TELEGRAM_TOKEN – Testmodus: Nachrichten erscheinen nur im Log.")
    else:
        threading.Thread(target=telegram_abfragen, daemon=True).start()
        if CHAT_ID:
            senden("✅ EMA-9/21-Bot gestartet. /hilfe zeigt alle Befehle.")
    serve(app, host="0.0.0.0", port=PORT)

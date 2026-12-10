"""
CMC EMA-9/21-Bot
================
Empfängt Alarme von TradingView (Webhook) und schickt sie per Telegram an dich
und an alle freigegebenen Abonnenten. Der Bot handelt NICHT selbst.

Umgebungsvariablen (bei Railway unter "Variables"):
  TELEGRAM_TOKEN    Token von @BotFather
  TELEGRAM_CHAT_ID  DEINE Chat-ID – du bist der Admin (der Bot verrät sie dir nach /start)
  WEBHOOK_SECRET    Selbst ausgedachtes Passwort, gleich wie im TradingView-Indikator
  FREIGABE          "manuell" (Standard: du gibst jeden frei) oder "automatisch" (jeder mit /start)
  DATA_DIR          Ordner für die Abonnentenliste, bei Railway mit Volume: /data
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
FREIGABE = os.getenv("FREIGABE", "manuell").strip().lower()
DATA_DIR = os.getenv("DATA_DIR", "data").strip()
PORT = int(os.getenv("PORT", "8080"))
TZ = ZoneInfo(os.getenv("TZ_NAME", "Europe/Berlin"))
API = f"https://api.telegram.org/bot{TOKEN}"
DRY_RUN = not TOKEN  # ohne Token: Nachrichten nur ins Log schreiben (zum Testen)
DATEI = os.path.join(DATA_DIR, "abonnenten.json")

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("ema-bot")

app = Flask(__name__)
lock = threading.Lock()
status = {"pausiert": False, "start": datetime.now(TZ), "empfangen": 0, "stumm": 0}
signale = deque(maxlen=20)


# ── Abonnenten speichern ─────────────────────────────────────────────────────
def abos_laden() -> dict:
    try:
        with open(DATEI, encoding="utf-8") as f:
            d = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        d = {}
    return {"aktiv": d.get("aktiv", {}), "wartend": d.get("wartend", {})}


def abos_speichern() -> None:
    os.makedirs(DATA_DIR, exist_ok=True)
    tmp = DATEI + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(abos, f, ensure_ascii=False, indent=1)
    os.replace(tmp, DATEI)


abos = abos_laden()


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


def senden(text: str, chat_id: str | None = None) -> str:
    """Schickt eine Nachricht. Rückgabe: 'ok', 'blockiert' oder 'fehler'."""
    ziel = chat_id or CHAT_ID
    if DRY_RUN or not ziel:
        log.info("TELEGRAM an %s (nicht gesendet):\n%s", ziel or "-", text)
        return "ok"
    try:
        r = requests.post(
            f"{API}/sendMessage",
            json={"chat_id": ziel, "text": text, "parse_mode": "HTML", "disable_web_page_preview": True},
            timeout=15,
        )
        if r.ok:
            return "ok"
        if r.status_code in (400, 403):  # Bot blockiert oder Chat existiert nicht mehr
            log.info("Chat %s nicht erreichbar: %s", ziel, r.text[:120])
            return "blockiert"
        log.warning("Telegram-Fehler %s: %s", r.status_code, r.text[:200])
    except requests.RequestException as e:
        log.warning("Telegram nicht erreichbar: %s", e)
    return "fehler"


def rundsenden(text: str) -> int:
    """Schickt an dich und alle aktiven Abonnenten. Gibt die Anzahl Empfänger zurück."""
    with lock:
        empfaenger = [CHAT_ID] + [cid for cid in abos["aktiv"] if cid != CHAT_ID]
    gesendet, weg = 0, []
    for cid in empfaenger:
        if not cid:
            continue
        ergebnis = senden(text, cid)
        if ergebnis == "ok":
            gesendet += 1
        elif ergebnis == "blockiert" and cid != CHAT_ID:
            weg.append(cid)
        time.sleep(0.05)  # Telegram-Limit schonen
    if weg:
        with lock:
            for cid in weg:
                abos["aktiv"].pop(cid, None)
            abos_speichern()
        log.info("%d Abonnenten entfernt (Bot blockiert)", len(weg))
    return gesendet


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
        "<i>Kein Auto-Trade, keine Anlageberatung. Erst prüfen, dann selbst entscheiden.</i>",
    ])


def name_von(msg: dict) -> str:
    absender = msg.get("from", {})
    name = " ".join(x for x in (absender.get("first_name"), absender.get("last_name")) if x) or "Unbekannt"
    if absender.get("username"):
        name += f" (@{absender['username']})"
    return html.escape(name)


HILFE_NUTZER = "\n".join([
    "<b>CMC EMA-9/21-Bot</b>",
    "Du bekommst gefilterte EMA-9/21-Setups aus TradingView.",
    "",
    "/letzte – die letzten 5 Signale",
    "/groesse 10000 1 – Positionsgröße fürs letzte Signal (Konto, Risiko in %)",
    "/test – Beispielsignal ansehen",
    "/stop – Signale abbestellen",
    "/hilfe – diese Übersicht",
    "",
    "<i>Lern- und Beobachtungssignale, keine Anlageberatung. Jeder entscheidet selbst.</i>",
])

HILFE_ADMIN = "\n".join([
    "<b>CMC EMA-9/21-Bot · Admin</b>",
    "",
    "/status – läuft der Bot, wie viele Signale und Abonnenten?",
    "/letzte – die letzten 5 Signale",
    "/groesse 10000 1 – Positionsgröße fürs letzte Signal",
    "/pause – Meldungen an alle aus · /weiter – wieder an",
    "/test – Beispielsignal (nur an dich)",
    "",
    "<b>Abonnenten</b>",
    "/abonnenten – Liste aller Abonnenten und offenen Anfragen",
    "/freigeben ID – Anfrage annehmen",
    "/ablehnen ID – Anfrage ablehnen",
    "/entfernen ID – Abonnent entfernen",
    f"Freigabe-Modus: <b>{FREIGABE}</b>",
])


# ── Telegram-Befehle ─────────────────────────────────────────────────────────
def neuer_nutzer(chat: str, name: str) -> str:
    with lock:
        if chat in abos["aktiv"]:
            return HILFE_NUTZER
        if FREIGABE == "automatisch":
            abos["aktiv"][chat] = {"name": name, "seit": f"{datetime.now(TZ):%d.%m.%Y}"}
            abos["wartend"].pop(chat, None)
            abos_speichern()
            senden(f"👤 Neuer Abonnent: {name} (<code>{chat}</code>)\nEntfernen: /entfernen {chat}")
            return "✅ Du bist angemeldet und bekommst ab jetzt die Signale.\n\n" + HILFE_NUTZER
        if chat in abos["wartend"]:
            return "⏳ Deine Anfrage liegt schon vor. Du bekommst Bescheid, sobald sie freigegeben ist."
        abos["wartend"][chat] = {"name": name, "seit": f"{datetime.now(TZ):%d.%m.%Y}"}
        abos_speichern()
    senden(
        f"🔔 <b>Neue Anfrage</b> von {name} (<code>{chat}</code>)\n"
        f"Annehmen: /freigeben {chat}\nAblehnen: /ablehnen {chat}"
    )
    return "📨 Anfrage gesendet. Du bekommst Bescheid, sobald du freigeschaltet bist."


def admin_befehl(cmd: str, args: list[str]) -> str | None:
    if cmd == "/status":
        with lock:
            letzte = signale[0] if signale else None
            zeilen = [
                "<b>Status</b>",
                f"Meldungen: {'⏸ pausiert' if status['pausiert'] else '▶️ aktiv'}",
                f"Läuft seit: {status['start']:%d.%m. %H:%M} Uhr",
                f"Signale empfangen: {status['empfangen']} (davon stumm wegen Pause: {status['stumm']})",
                f"Abonnenten: {len(abos['aktiv'])} · offene Anfragen: {len(abos['wartend'])}",
                f"Freigabe: {FREIGABE}",
            ]
        if letzte:
            zeilen.append(f"Letztes: {letzte['richtung']} {letzte['symbol']} {letzte['tf']} am {letzte['zeit']:%d.%m. %H:%M}")
        return "\n".join(zeilen)

    if cmd == "/pause":
        with lock:
            status["pausiert"] = True
        return "⏸ Pausiert – niemand bekommt Meldungen. Signale werden gespeichert. /weiter schaltet wieder ein."

    if cmd in ("/weiter", "/resume"):
        with lock:
            status["pausiert"] = False
        return "▶️ Meldungen sind wieder an."

    if cmd == "/abonnenten":
        with lock:
            aktiv = dict(abos["aktiv"])
            wartend = dict(abos["wartend"])
        zeilen = [f"<b>Abonnenten ({len(aktiv)})</b>"]
        zeilen += [f"• {v['name']} · <code>{k}</code> · seit {v['seit']}" for k, v in aktiv.items()] or ["– keine –"]
        zeilen += ["", f"<b>Offene Anfragen ({len(wartend)})</b>"]
        zeilen += [f"• {v['name']} · <code>{k}</code> → /freigeben {k}" for k, v in wartend.items()] or ["– keine –"]
        return "\n".join(zeilen)

    if cmd in ("/freigeben", "/ablehnen", "/entfernen"):
        if not args:
            return f"So geht’s: {cmd} CHAT-ID  (die ID steht in /abonnenten)"
        ziel = args[0]
        with lock:
            if cmd == "/freigeben":
                eintrag = abos["wartend"].pop(ziel, None) or {"name": "?", "seit": ""}
                eintrag["seit"] = f"{datetime.now(TZ):%d.%m.%Y}"
                abos["aktiv"][ziel] = eintrag
            elif cmd == "/ablehnen":
                eintrag = abos["wartend"].pop(ziel, None)
            else:
                eintrag = abos["aktiv"].pop(ziel, None)
            abos_speichern()
        if cmd == "/freigeben":
            senden("✅ Du bist freigeschaltet und bekommst ab jetzt die Signale.\n\n" + HILFE_NUTZER, ziel)
            return f"✅ {eintrag['name']} freigegeben."
        if eintrag is None:
            return "Diese ID gibt es in der Liste nicht. /abonnenten zeigt alle."
        if cmd == "/ablehnen":
            senden("Deine Anfrage wurde leider nicht angenommen.", ziel)
            return f"❌ Anfrage von {eintrag['name']} abgelehnt."
        senden("Du bekommst keine Signale mehr von diesem Bot.", ziel)
        return f"🗑 {eintrag['name']} entfernt."

    return None


def befehl(text: str, chat: str, name: str = "Unbekannt") -> str:
    teile = text.strip().split()
    cmd = teile[0].split("@")[0].lower() if teile else ""
    args = teile[1:]
    ist_admin = chat == CHAT_ID
    with lock:
        ist_abo = chat in abos["aktiv"]

    if cmd == "/start":
        return HILFE_ADMIN if ist_admin else neuer_nutzer(chat, name)

    if not ist_admin and not ist_abo:
        return "Du bist noch nicht angemeldet. Sende /start, um die Signale anzufragen."

    if cmd in ("/hilfe", "/help"):
        return HILFE_ADMIN if ist_admin else HILFE_NUTZER

    if cmd == "/stop" and not ist_admin:
        with lock:
            abos["aktiv"].pop(chat, None)
            abos_speichern()
        senden(f"👋 {name} hat die Signale abbestellt.")
        return "👋 Abgemeldet. Mit /start kannst du dich wieder anmelden."

    if ist_admin:
        antwort = admin_befehl(cmd, args)
        if antwort is not None:
            return antwort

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
            f"Konto: {zahl(f'{konto:.0f}')} · Risiko {komma(prozent, 1)} % = {zahl(f'{risiko:.2f}')}",
            f"Stop-Distanz: {komma(letzte['stop_pct'])} %",
            f"Positionswert: <b>{zahl(f'{positionswert:.0f}')}</b>",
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
                if msg.get("chat", {}).get("type") != "private":
                    continue  # nur Einzelchats, keine Gruppen
                if not CHAT_ID:
                    senden(f"Deine Chat-ID ist <code>{chat}</code>.\nTrage sie bei Railway als TELEGRAM_CHAT_ID ein.", chat)
                    continue
                senden(befehl(text, chat, name_von(msg)), chat)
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
    if pausiert:
        return {"ok": True, "gemeldet": 0}
    # Senden im Hintergrund, damit TradingView sofort eine Antwort bekommt
    threading.Thread(target=rundsenden, args=(signal_text(sig),), daemon=True).start()
    return {"ok": True, "gemeldet": "läuft"}


if __name__ == "__main__":
    log.info("Freigabe-Modus: %s · Abonnenten: %d · Datei: %s", FREIGABE, len(abos["aktiv"]), DATEI)
    if DRY_RUN:
        log.warning("Kein TELEGRAM_TOKEN – Testmodus: Nachrichten erscheinen nur im Log.")
    else:
        threading.Thread(target=telegram_abfragen, daemon=True).start()
        if CHAT_ID:
            senden("✅ EMA-9/21-Bot gestartet. /hilfe zeigt alle Befehle.")
    serve(app, host="0.0.0.0", port=PORT)

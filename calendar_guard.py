"""News-Sperren für den Live-Betrieb (zusätzliche Risikokontrolle zum Pine-Filter).

Quellen:
  1. Manuell: Telegram-Befehl /sperre oder Variable NEWS_BLACKOUTS
     ("2026-12-18 14:30;2026-12-19 16:00", Zeit Europe/Berlin)
  2. Optional: externer Wirtschaftskalender als JSON-Liste (CALENDAR_URL).
     Erwartetes Format je Eintrag: {"title": ..., "country": "USD", "date": ISO-8601 mit Zeitzone,
     "impact": "High"}. Gefiltert wird nach CALENDAR_IMPACT und CALENDAR_CURRENCIES.
     Ist die Quelle nicht erreichbar, läuft der Bot ohne sie weiter und meldet das dem Admin.
"""
import asyncio
import json
import logging
import urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import db
from config import env

log = logging.getLogger("cmc.calendar")
TZ = ZoneInfo("Europe/Berlin")


def _env_int(name: str, default: int) -> int:
    try:
        return int(env(name, str(default)))
    except ValueError:
        return default


BEFORE_MIN = _env_int("NEWS_BEFORE_MIN", 30)
AFTER_MIN = _env_int("NEWS_AFTER_MIN", 30)
CALENDAR_URL = env("CALENDAR_URL")
CALENDAR_IMPACT = {x.strip().lower() for x in env("CALENDAR_IMPACT", "High").split(",") if x.strip()}
CALENDAR_CURRENCIES = {x.strip().upper() for x in env("CALENDAR_CURRENCIES", "USD").split(",") if x.strip()}
REFRESH_SEC = max(_env_int("CALENDAR_REFRESH_SEC", 3600), 60)

_feed_events: list[tuple[datetime, str]] = []
_feed_status = "nicht konfiguriert" if not CALENDAR_URL else "noch nicht geladen"


def parse_local(text: str) -> datetime | None:
    """'YYYY-MM-DD HH:MM' in Zeit Berlin."""
    try:
        return datetime.strptime(text.strip(), "%Y-%m-%d %H:%M").replace(tzinfo=TZ)
    except ValueError:
        return None


def env_blackouts() -> list[tuple[datetime, str]]:
    out = []
    for part in env("NEWS_BLACKOUTS").replace("\n", ";").split(";"):
        dt = parse_local(part)
        if dt:
            out.append((dt, "NEWS_BLACKOUTS"))
    return out


def parse_feed(payload) -> list[tuple[datetime, str]]:
    events = []
    if not isinstance(payload, list):
        return events
    for e in payload:
        if not isinstance(e, dict):
            continue
        if CALENDAR_IMPACT and str(e.get("impact", "")).lower() not in CALENDAR_IMPACT:
            continue
        if CALENDAR_CURRENCIES and str(e.get("country", "")).upper() not in CALENDAR_CURRENCIES:
            continue
        try:
            dt = datetime.fromisoformat(str(e.get("date")))
        except ValueError:
            continue
        if dt.tzinfo is None:
            continue
        events.append((dt.astimezone(TZ), f"{e.get('country', '')} {e.get('title', '')}".strip()))
    return events


async def refresh_feed(notify) -> None:
    """Lädt den externen Kalender periodisch neu (läuft als Hintergrundaufgabe)."""
    global _feed_events, _feed_status
    while CALENDAR_URL:
        try:
            def _get():
                req = urllib.request.Request(CALENDAR_URL, headers={"User-Agent": "cmc-crossback-bot"})
                with urllib.request.urlopen(req, timeout=20) as r:
                    return json.loads(r.read().decode("utf-8"))
            data = await asyncio.to_thread(_get)
            _feed_events = parse_feed(data)
            _feed_status = f"{len(_feed_events)} Termine, Stand {datetime.now(TZ):%d.%m. %H:%M}"
        except Exception as exc:  # Netzwerk-/Formatfehler: Bot läuft weiter
            _feed_status = f"Fehler: {exc}"
            log.warning("Kalender nicht ladbar: %s", exc)
            await notify(f"⚠️ Wirtschaftskalender nicht ladbar: {exc}")
        await asyncio.sleep(REFRESH_SEC)


def all_events() -> list[tuple[datetime, str]]:
    manual = [(datetime.fromtimestamp(r["at_ms"] / 1000, TZ), r["note"] or "manuell") for r in db.blackouts()]
    return sorted(manual + env_blackouts() + _feed_events, key=lambda x: x[0])


def blocked(now: datetime) -> str:
    """Grund der Sperre oder leerer String."""
    for at, note in all_events():
        if at - timedelta(minutes=BEFORE_MIN) <= now <= at + timedelta(minutes=AFTER_MIN):
            return f"News-Sperre ({note} um {at:%H:%M})"
    return ""


def status() -> str:
    return _feed_status

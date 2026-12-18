"""Konfiguration ausschließlich über Umgebungsvariablen (Railway → Variables).

Keine Secrets im Code, im Pine Script oder im Webhook-Payload.
"""
import os


def env(name: str, default: str = "") -> str:
    """Wert einer Variablen ohne Leerzeichen und ohne angehängten Kommentar (" # ...")."""
    raw = os.getenv(name)
    if raw is None:
        return default
    return raw.split(" #", 1)[0].split("\t#", 1)[0].strip()


def _bool(name: str, default: bool = False) -> bool:
    return env(name, str(default)).lower() in ("1", "true", "yes", "ja", "on")


def _int(name: str, default: int) -> int:
    try:
        return int(env(name, str(default)))
    except ValueError:
        return default


def _list(name: str) -> list[str]:
    return [x.strip() for x in env(name).split(",") if x.strip()]


# Telegram
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN")          # leer = Telegram aus (lokaler Test)
ADMIN_IDS = {int(x) for x in _list("ADMIN_IDS") if x.lstrip("-").isdigit()}
OPEN_REGISTRATION = _bool("OPEN_REGISTRATION", True)               # /start ohne Freigabe

# Webhook
WEBHOOK_SECRET = env("WEBHOOK_SECRET")                   # Teil der URL: /tv/<secret>
TV_IP_ALLOWLIST = _bool("TV_IP_ALLOWLIST", False)
TV_IPS = set(_list("TV_IPS") or ["52.89.214.238", "34.212.75.30", "54.218.53.128", "52.32.178.7"])

# Signalprüfung (zusätzlich zur Pine-Logik, unabhängig davon)
MAX_SIGNAL_AGE_SEC = _int("MAX_SIGNAL_AGE_SEC", 300)
MAX_SIGNALS_PER_DAY = _int("MAX_SIGNALS_PER_DAY", 0)               # 0 = aus
MAX_OPEN_TRADES = _int("MAX_OPEN_TRADES", 0)                       # 0 = aus (je Symbol+TF ist sowieso max. 1)
ALLOWED_SYMBOLS = set(_list("ALLOWED_SYMBOLS"))                    # leer = alle
TRADING_WINDOWS = env("TRADING_WINDOWS", "00:00-24:00") or "00:00-24:00"      # Berlin, z. B. "08:00-12:00,14:30-22:00"
TIMEZONE = "Europe/Berlin"

# Ausführung
LIVE_TRADING = _bool("LIVE_TRADING", False)                        # standardmäßig AUS

# Speicher (Railway-Volume unter /data mounten)
DB_PATH = env("DB_PATH", "/data/cmc_crossback.db") or "/data/cmc_crossback.db"

STRATEGY_ID = "CMC_EMA_CROSSBACK"

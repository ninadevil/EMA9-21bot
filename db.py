"""SQLite-Speicher für Abonnenten, Signale (Test-Trades) und Rohereignisse."""
import json
import os
import sqlite3
import threading
import time
from contextlib import contextmanager

import config

_lock = threading.Lock()

SCHEMA = """
CREATE TABLE IF NOT EXISTS subscribers (
    chat_id    INTEGER PRIMARY KEY,
    name       TEXT,
    joined_at  INTEGER,
    active     INTEGER DEFAULT 1
);
CREATE TABLE IF NOT EXISTS trades (
    signal_id     TEXT PRIMARY KEY,
    received_at   INTEGER,
    signal_ts     INTEGER,
    symbol        TEXT,
    ticker        TEXT,
    timeframe     TEXT,
    side          TEXT,
    entry_type    TEXT,
    entry_price   REAL,
    stop_loss     REAL,
    take_profit   REAL,
    take_profit_1 REAL,
    qty           REAL,
    risk_amount   REAL,
    fill_price    REAL,
    remaining     REAL DEFAULT 1.0,
    r_total       REAL DEFAULT 0.0,
    status        TEXT,     -- pending | open | closed | cancelled | rejected | stale | unknown
    status_reason TEXT,
    closed_at     INTEGER,
    exit_reasons  TEXT DEFAULT '',
    session       TEXT,
    phase         TEXT,
    regime        TEXT,
    sweep_mode    TEXT,
    entry_trigger TEXT,
    sl_model      TEXT,
    tp_model      TEXT,
    rr            REAL,
    version       TEXT,
    order_type    TEXT,
    currency      TEXT,
    vol_regime    TEXT,
    adx           REAL,
    ema_spread    REAL,
    trend_bars    INTEGER,
    variant       TEXT,     -- Variantenkürzel aus Pine (inkl. Instanz-Kennung)
    instance      TEXT,
    payload       TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    received_at INTEGER,
    type        TEXT,
    signal_id   TEXT,
    payload     TEXT
);
CREATE TABLE IF NOT EXISTS blackouts (
    id     INTEGER PRIMARY KEY AUTOINCREMENT,
    at_ms  INTEGER,
    note   TEXT
);
CREATE TABLE IF NOT EXISTS settings (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""

_conn: sqlite3.Connection | None = None


def init() -> None:
    global _conn
    d = os.path.dirname(config.DB_PATH)
    if d:
        os.makedirs(d, exist_ok=True)
    _conn = sqlite3.connect(config.DB_PATH, check_same_thread=False)
    _conn.row_factory = sqlite3.Row
    _conn.executescript(SCHEMA)
    have = {r["name"] for r in _conn.execute("PRAGMA table_info(trades)")}
    for col, typ in (("order_type", "TEXT"), ("currency", "TEXT"), ("vol_regime", "TEXT"), ("adx", "REAL"),
                     ("ema_spread", "REAL"), ("trend_bars", "INTEGER"), ("variant", "TEXT"), ("instance", "TEXT")):
        if col not in have:
            _conn.execute(f"ALTER TABLE trades ADD COLUMN {col} {typ}")
    _conn.commit()


@contextmanager
def tx():
    with _lock:
        try:
            yield _conn
            _conn.commit()
        except Exception:
            _conn.rollback()
            raise


def now_ms() -> int:
    return int(time.time() * 1000)


# ── Einstellungen / Kill-Switch ──────────────────────────────────────────────
def get_setting(key: str, default: str = "") -> str:
    with tx() as c:
        row = c.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_setting(key: str, value: str) -> None:
    with tx() as c:
        c.execute("INSERT INTO settings(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, value))


def is_paused() -> bool:
    return get_setting("paused", "0") == "1"


# ── Abonnenten ───────────────────────────────────────────────────────────────
def add_subscriber(chat_id: int, name: str) -> bool:
    with tx() as c:
        row = c.execute("SELECT active FROM subscribers WHERE chat_id=?", (chat_id,)).fetchone()
        if row and row["active"]:
            return False
        c.execute("INSERT INTO subscribers(chat_id,name,joined_at,active) VALUES(?,?,?,1) "
                  "ON CONFLICT(chat_id) DO UPDATE SET active=1, name=excluded.name", (chat_id, name, now_ms()))
    return True


def remove_subscriber(chat_id: int) -> None:
    with tx() as c:
        c.execute("UPDATE subscribers SET active=0 WHERE chat_id=?", (chat_id,))


def active_subscribers() -> list[int]:
    with tx() as c:
        return [r["chat_id"] for r in c.execute("SELECT chat_id FROM subscribers WHERE active=1")]


# ── Ereignisse & Trades ──────────────────────────────────────────────────────
def log_event(etype: str, signal_id: str | None, payload: dict | str) -> None:
    raw = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False)
    with tx() as c:
        c.execute("INSERT INTO events(received_at,type,signal_id,payload) VALUES(?,?,?,?)", (now_ms(), etype, signal_id, raw))


def insert_signal(p: dict, status: str, reason: str = "") -> bool:
    """Legt einen Test-Trade an. False, falls signal_id schon existiert (Duplikat)."""
    with tx() as c:
        cur = c.execute(
            """INSERT OR IGNORE INTO trades(signal_id,received_at,signal_ts,symbol,ticker,timeframe,side,entry_type,
               entry_price,stop_loss,take_profit,take_profit_1,qty,risk_amount,status,status_reason,session,phase,regime,
               sweep_mode,entry_trigger,sl_model,tp_model,rr,version,order_type,currency,vol_regime,adx,ema_spread,
               trend_bars,variant,instance,payload)
               VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (p["signal_id"], now_ms(), p.get("timestamp"), p.get("symbol"), p.get("ticker"), p.get("timeframe"),
             p.get("side"), p.get("entry_type"), p.get("entry_price"), p.get("stop_loss"), p.get("take_profit"),
             p.get("take_profit_1"), p.get("qty"), p.get("risk_amount"), status, reason, p.get("session"),
             p.get("phase"), p.get("regime"), p.get("sweep_mode"), p.get("entry_trigger"), p.get("sl_model"),
             p.get("tp_model"), p.get("rr"), p.get("version"), p.get("order_type") or p.get("entry_type"),
             p.get("currency"), p.get("vol_regime"), p.get("adx"), p.get("ema_spread_atr"), p.get("trend_bars"),
             p.get("variant") or "", p.get("instance") or "", json.dumps(p, ensure_ascii=False)))
        return cur.rowcount == 1


def get_trade(signal_id: str):
    with tx() as c:
        return c.execute("SELECT * FROM trades WHERE signal_id=?", (signal_id,)).fetchone()


def update_trade(signal_id: str, **fields) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k}=?" for k in fields)
    with tx() as c:
        c.execute(f"UPDATE trades SET {cols} WHERE signal_id=?", (*fields.values(), signal_id))


def trades(where: str = "1=1", args: tuple = ()) -> list[sqlite3.Row]:
    with tx() as c:
        return list(c.execute(f"SELECT * FROM trades WHERE {where} ORDER BY received_at", args))


def count_today_signals(day_start_ms: int) -> int:
    with tx() as c:
        return c.execute("SELECT COUNT(*) n FROM trades WHERE received_at>=? "
                         "AND status IN ('pending','open','closed','cancelled','unknown')",
                         (day_start_ms,)).fetchone()["n"]


def open_trades() -> list[sqlite3.Row]:
    return trades("status IN ('pending','open')")


def open_trades_for(symbol: str, timeframe: str, variant: str) -> list[sqlite3.Row]:
    """Offene Trades derselben Strategie-Instanz (Symbol + Timeframe + Variante inkl. Instanz-Kennung)."""
    return trades("status IN ('pending','open') AND symbol=? AND timeframe=? AND COALESCE(variant,'')=?",
                  (symbol, timeframe, variant or ""))


# ── News-Sperren ─────────────────────────────────────────────────────────────
def add_blackout(at_ms: int, note: str) -> int:
    with tx() as c:
        return c.execute("INSERT INTO blackouts(at_ms,note) VALUES(?,?)", (at_ms, note)).lastrowid


def blackouts() -> list[sqlite3.Row]:
    with tx() as c:
        return list(c.execute("SELECT * FROM blackouts ORDER BY at_ms"))


def delete_blackout(bid: int) -> bool:
    with tx() as c:
        return c.execute("DELETE FROM blackouts WHERE id=?", (bid,)).rowcount == 1

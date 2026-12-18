# CMC EMA 9/21 Crossback – Signal-Bot v1.1.0

TradingView-Strategie (Pine Script v6) → Webhook → Railway → Telegram.
Papierhandel mit Auswertung jedes Signals in R, getrennt je Testvariante. Live-Trading ist deaktiviert.

```
pine/cmc_crossback_v1.pine   Backtest- und Signalstrategie (in TradingView einfügen)
main.py                      Webhook-Server + Telegram-Bot (Railway)
config.py · db.py · stats.py · execution.py · calendar_guard.py
analysis/analyse.py          Statistik: Aufschlüsselungen, Split, Walk-forward, Monte Carlo, Kosten
docs/SPEC.md                 Offene Fragen, Abgleich mit dem Masterprompt, Spezifikation,
                             Entscheidungsbaum, Pseudocode, Parameter, Testmatrix, Auswertungsschema
docs/ANLEITUNG.md            Einrichtung Schritt für Schritt
```

Start: **docs/ANLEITUNG.md**.

Railway erkennt das Projekt automatisch (Python, FastAPI); eine `railway.json` ist nicht nötig.

Alle Signale sind Test-Signale zur Strategieauswertung und keine Anlageberatung.

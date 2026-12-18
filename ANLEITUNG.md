# Anleitung – CMC Crossback Signal-Bot v1.1.0 einrichten

Reihenfolge: **Telegram-Bot → GitHub → Railway → TradingView → Test**.
Dieser Bot bekommt einen **eigenen** Telegram-Token und einen eigenen Railway-Service. Andere Bots laufen unverändert weiter.

---

## 1. Telegram-Bot anlegen
1. In Telegram **@BotFather** öffnen → `/newbot` → Name z. B. „CMC Crossback Signale“.
2. Den Token kopieren (sieht aus wie `123456789:AA...`). Nicht weitergeben.
3. Deine Chat-ID holen: **@userinfobot** anschreiben → Zahl unter „Id“ notieren (für `ADMIN_IDS`).
4. Optional bei BotFather `/setcommands` und einfügen:
   ```
   start - Signale abonnieren
   stop - Abo beenden
   stats - Auswertung je Testvariante
   details - Auswertung nach Gruppen
   offen - Offene Test-Trades
   letzte - Letzte 10 Trades
   hilfe - Hilfe
   ```

## 2. Code auf GitHub
1. Neues **privates** Repository anlegen, z. B. `cmc-crossback-bot`.
2. Den gesamten Ordnerinhalt hochladen: `main.py`, `config.py`, `db.py`, `stats.py`, `execution.py`, `calendar_guard.py`, `requirements.txt`, `.python-version`, `.gitignore`, `.env.example` und die Ordner `pine/`, `docs/`, `analysis/`.
3. **Keine** `.env`-Datei mit echten Werten hochladen.

## 3. Railway
1. railway.com → **New Project → Deploy from GitHub repo** → Repository wählen. Railway erkennt Python und FastAPI automatisch (Railpack, keine Konfigurationsdatei nötig).
   Falls der Start fehlschlägt: Service → **Settings → Deploy → Custom Start Command** = `python main.py`.
2. Service → **Variables**:

   | Variable | Pflicht | Wert |
   |---|---|---|
   | `TELEGRAM_BOT_TOKEN` | ja | Token aus Schritt 1 |
   | `WEBHOOK_SECRET` | ja | langer Zufallstext, z. B. 32 Zeichen, nur Buchstaben und Ziffern |
   | `ADMIN_IDS` | ja | deine Chat-ID (mehrere mit Komma) |
   | `DB_PATH` | ja | `/data/cmc_crossback.db` |
   | `MAX_OPEN_TRADES` | nein | gleichzeitig offene Test-Trades über alle Symbole, 0 = aus |
   | `MAX_SIGNALS_PER_DAY` | nein | 0 = aus |
   | `MAX_SIGNAL_AGE_SEC` | nein | ältere Signale werden verworfen (Standard 300) |
   | `ALLOWED_SYMBOLS` | nein | leer = alle, sonst z. B. `BTCUSDT,NQ1!` |
   | `TRADING_WINDOWS` | nein | Zeit Berlin, z. B. `08:00-12:00,14:30-22:00` (Standard ganztägig) |
   | `NEWS_BLACKOUTS` | nein | feste News-Zeiten `YYYY-MM-DD HH:MM` (Berlin), mit `;` getrennt |
   | `NEWS_BEFORE_MIN` / `NEWS_AFTER_MIN` | nein | Sperre davor/danach in Minuten (Standard 30/30) |
   | `CALENDAR_URL` | nein | externer Wirtschaftskalender als JSON (Format siehe `calendar_guard.py`) |
   | `CALENDAR_IMPACT` / `CALENDAR_CURRENCIES` | nein | Standard `High` / `USD` |
   | `CALENDAR_REFRESH_SEC` | nein | Standard 3600 |
   | `TV_IP_ALLOWLIST` | nein | `true` = nur TradingView-Server zulassen |
   | `OPEN_REGISTRATION` | nein | `true` = jeder kann `/start` |
   | `LIVE_TRADING` | nein | bleibt `false` – v1.1 hat keine Brokeranbindung |

3. **Volume** anlegen (im Projekt über **+ New → Volume** oder Rechtsklick auf den Service → **Attach Volume**), Mount Path `/data`. Ohne Volume gehen Trades bei jedem Deploy verloren.
4. Service → **Settings → Networking → Generate Domain**. Du bekommst z. B. `https://cmc-crossback-bot-production.up.railway.app`.
5. Diese Adresse im Browser öffnen → Text „CMC Crossback Signal-Bot läuft.“
6. Im Telegram-Bot `/start` senden → „✅ Abonniert!“.

Deine Webhook-URL lautet:
```
https://<deine-domain>.up.railway.app/tv/<WEBHOOK_SECRET>
```

## 4. TradingView
Voraussetzung: TradingView-Abo mit Webhook-Alarmen und aktivierte Zwei-Faktor-Authentifizierung. Der Bar Magnifier ist laut TradingView eine Premium-Funktion.

### 4.1 Strategie laden
1. **Pine-Editor** → Inhalt von `pine/cmc_crossback_v1.pine` komplett einfügen → **Speichern** → **Zum Chart hinzufügen**.
2. Der Code kompiliert ohne Fehler und Warnungen. Erscheint beim Laden auf dem Chart trotzdem eine rote Meldung: Text und Zeilennummer an mich schicken.
3. Meldung „Trend-Timeframe muss mindestens so groß wie der Chart-Timeframe sein“: in den Eingaben ① den Trend-Timeframe erhöhen oder einen kleineren Chart-Timeframe wählen.

### 4.2 Einstellungen je Markt
Gebühren stehen an **zwei** Stellen: Strategie-Eigenschaften (wirken auf das Ergebnis) und Eingaben ⑨ (wirken auf die Positionsgröße). Beide müssen zusammenpassen.

| | Krypto (BTCUSDT, ETHUSDT) | Futures (NQ, ES, YM, FDAX, GC und Mikros) |
|---|---|---|
| Eigenschaften → Kommission | Prozent je Seite laut Börse (Standard 0,05 %) | **Cash pro Kontrakt** laut Broker |
| Eigenschaften → Slippage | in Ticks (BTCUSDT: 1 Tick = 0,01) | 1–2 Ticks |
| Eigenschaften → Margin Long/Short | 10 % (bei Spot ohne Hebel: 100 %) | 10 % |
| Eingaben ⑨ → Gebühr Roundturn % | 2 × Kommission, z. B. 0,10 | 0 |
| Eingaben ⑨ → Gebühr je Kontrakt Roundturn | 0 | 2 × Gebühr je Seite |
| Eingaben ⑨ → Max. Hebel | 10 (bei Margin 100 %: 1) | 10 |
| Eingaben ⑨ → Mindestgröße/Schritt automatisch | an (0,001) | an (1 Kontrakt) |
| Chart | — | fortlaufender Kontrakt `1!`, Kontraktwechsel-Anpassung an |

Hebel = 100 / Margin-Prozent. Passen Margin und Hebel nicht zusammen, führt TradingView Orders nicht aus (Ablehnung „Order nicht ausgeführt (Margin prüfen)“).

Mit 0,5 % Risiko und 100 000 Anfangskapital reichen die Mengen für Krypto und Mikro-Futures. Große Kontrakte (NQ, ES, FDAX, GC) brauchen meist mehr Kapital; sonst steht im Chart „Positionsgröße unter Minimum“.

### 4.3 Varianten wählen
Eingaben ⑤–⑧ legen die Testvariante fest (Sweep-Zeitpunkt, Entry-Trigger, Ordertyp, Stop- und Exit-Modell). Empfohlene Reihenfolge: `docs/SPEC.md`, Kapitel 6. Für jede Variante einen eigenen Backtest bzw. Alarm verwenden.
Laufen zwei Alarme mit **gleicher** Variante, aber anderen Parametern auf demselben Symbol und Timeframe, unter ⑮ je eine eigene **Instanz-Kennung** eintragen (z. B. `p5`).

### 4.4 Live-Signalbetrieb
1. „Testzeitraum Ende“ (⑬) liegt standardmäßig in 2035, „Handeln in Phase“ = *Alle*.
2. **Alarm anlegen** – je Symbol, Timeframe und Variante ein eigener Alarm:
   - Bedingung: die Strategie (Name „CMC EMA 9/21 Crossback v1.1.0“, Kurzname „CMC 9/21“) → **Order-Ausführungen und alert()-Funktionsaufrufe**
   - Nachricht: exakt
     ```
     {{strategy.order.alert_message}}
     ```
   - Benachrichtigungen: **Webhook-URL** = URL aus Schritt 3
   - Ablauf: unbegrenzt, sofern dein Abo das erlaubt
3. Wichtig: Ein Alarm speichert die Eingaben zum Zeitpunkt des Anlegens. Nach jeder Änderung der Einstellungen den Alarm löschen und neu anlegen.

## 5. Test ohne TradingView
Im Terminal (Domain und Secret ersetzen):
```bash
NOW=$(($(date +%s)*1000))
curl -X POST "https://<domain>/tv/<secret>" -H "Content-Type: application/json" -d '{
 "type":"signal","strategy_id":"CMC_EMA_CROSSBACK","version":"1.1.0",
 "signal_id":"TEST_'$NOW'","symbol":"BINANCE:BTCUSDT","ticker":"BTCUSDT","side":"long",
 "timeframe":"60","timestamp":'$NOW',"entry_type":"market","entry_price":100,
 "stop_loss":95,"take_profit":110,"qty":1,"risk_amount":5,"risk_pct":0.5,
 "valid_until":'$((NOW+3600000))',"variant":"TEST"}'
```
Im Telegram-Bot sollte das Test-Signal erscheinen. Danach mit `/pause` und `/resume` den Kill-Switch prüfen.

## 6. Bedienung im Telegram
| Befehl | Wer | Wirkung |
|---|---|---|
| `/start`, `/stop` | alle | Abo an/aus |
| `/stats` | alle | Auswertung in R, getrennt je Testvariante |
| `/details` | alle | je Variante nach Symbol, Timeframe, Richtung, Session, Volatilität |
| `/offen`, `/letzte` | alle | offene / letzte 10 Trades |
| `/pause`, `/resume` | Admin | Kill-Switch: neue Signale werden abgelehnt |
| `/status` | Admin | Betriebszustand, Kalender, aktuelle News-Sperre |
| `/sperre 2026-12-18 14:30 US-CPI` | Admin | News-Sperre anlegen (Zeit Berlin) |
| `/sperren`, `/sperre_weg ID` | Admin | Sperren anzeigen / löschen |
| `/export` | Admin | alle Trades als CSV (für `analysis/analyse.py`) |

## 7. Auswertung
```bash
cd analysis
pip install -r requirements.txt
python analyse.py cmc_crossback_trades_*.csv                          # Bot-Export
python analyse.py "NQ1!_60_rr2.csv" "NQ1!_60_rr3.csv" --labels RR2 RR3   # TradingView-Exporte vergleichen
```
TradingView-Export: Strategietester → **Liste der Trades** → Export. Dateiname am besten `SYMBOL_TIMEFRAME_….csv`.
Ergebnis: `out/report.md` mit Aufschlüsselungen, 60/20/20-Split, Walk-forward (bei mehreren Dateien), Monte Carlo und Kostenrobustheit.

## 8. Häufige Meldungen im Chart
| Meldung | Bedeutung |
|---|---|
| Positionsgröße unter Minimum | Risiko pro Trade reicht nicht für 1 Einheit → Kapital/Risiko erhöhen oder Mikro-Kontrakt |
| Hebel- oder Margin-Limit | Nominalwert über Equity × Max. Hebel |
| Order nicht ausgeführt (Margin prüfen) | Margin in den Eigenschaften passt nicht zu „Max. Hebel“ |
| Kein Sweep / Sweep zu lange her | Setup ohne passenden Liquiditätssweep |
| Kein bullisches/bärisches Regime | nur sichtbar, wenn ⑭ „Auch verworfene Setups ohne passendes Regime“ an ist |
| FED-Sperrtag, News-Sperre, Außerhalb Session | Zeitfilter aus ⑩ |

## 9. Sicherheit
- `LIVE_TRADING` bleibt `false`. v1.1 führt keine Orders bei einem Broker aus; alle Signale sind Test-Signale.
- Keine API-Schlüssel ins Pine Script, in Alarme oder ins Repository.
- Wenn das Secret bekannt geworden ist: `WEBHOOK_SECRET` in Railway ändern und Alarme mit neuer URL anlegen.

# CMC EMA 9/21 Crossback – Spezifikation v1.1.0

Stand: 18.12.2026 · Grundlage: Masterprompt CMC | CryptoMindCapital (Mathias Töpfer)

Dieses Dokument enthält, in der Reihenfolge des Arbeitsauftrags (Masterprompt Kapitel 20): offene Fragen, Spezifikation, Entscheidungsbaum, Pseudocode, Parameterliste, Testmatrix, Auswertungsschema, bekannte Einschränkungen und das Prüfprotokoll.

---

## 0. Status der Regeln

| Punkt | Status | Festlegung in v1.1 |
|---|---|---|
| Crossback-Definition | **verbindlich** (Antwort vom 18.12.2026) | Voller EMA-Cross: EMA 9 kreuzt EMA 21 gegen den Trend (Korrektur) und danach wieder zurück in Trendrichtung |
| Sweep-Zeitpunkt | **Testvarianten** (Antwort vom 18.12.2026) | vor dem ersten Cross · während der Korrektur · vor oder während (Fenster) |
| Entry-Trigger | **Testvarianten** (Antwort vom 18.12.2026) | Crossback-Kerze · zusätzlicher Strukturbruch (BOS) · korrektiver Retest |
| Kerzenschluss | **verbindlich** (Masterprompt Kap. 3) | nur bestätigte Kerzen, Ausführung zur Eröffnung der Folgekerze |
| Stop-Loss-Modell | **offen** | A, B, C als Testvarianten, Standard B (Masterprompt Kap. 9: muss bestätigt werden) |
| Entry auf kleinerem Timeframe | **offen** | v1.1 steigt auf dem Chart-Timeframe ein (siehe Frage 2) |
| BOS-Level, Retest-Zone | **Testparameter, offen** | BOS = letztes bestätigtes internes Swing-Hoch/-Tief · Retest = Berührung EMA schnell oder EMA langsam mit Schluss auf der Trendseite |
| Regime-, Sweep- und Zeitschwellen | **Testparameter** | alle Werte in Kapitel 5, keine bestätigten CMC-Regeln |
| CRV 1:1 bis 1:5 | **Testparameter** | keine CMC-Zielvorgabe |

### Offene Fragen an Mathias (bevor eine Variante als „CMC-Regel“ gilt)
1. **Stop-Loss:** exakt am Sweep-Extrem, mit Puffer (wie viele Ticks oder welcher ATR-Anteil?) oder ATR-Stop?
2. **Entry-Timeframe:** Einstieg direkt auf H1 oder Präzisierung auf M5/M15? Falls Präzisierung: Welche Bedingung auf dem kleinen Timeframe löst den Einstieg aus und wie lange ist das H1-Setup gültig?
3. **Strukturbruch:** Welches Hoch (Long) bzw. Tief (Short) muss gebrochen werden – das letzte Swing-Hoch der Korrektur oder das Hoch vor der Korrektur?
4. **Retest:** Retest an EMA 9, an EMA 21 oder an der Sweep-Zone? Reicht eine Berührung mit Schluss auf der Trendseite?
5. **Abstand Sweep → Crossback:** Wie viele Kerzen maximal? (v1.1: 30)
6. **Sweep auf der Cross-Kerze:** Ein Sweep, der auf derselben Kerze wie der erste Cross bestätigt wird, zählt in v1.1 als „vor dem Cross“. Richtig so?
7. **Liquidität:** Muss der Sweep externe Liquidität (größeres Swing-Tief) treffen oder reicht interne?
8. **Regime:** Gibt es feste Werte für Mindestdauer des Trends, EMA-Abstand und Seitwärtsfilter?

---

## 1. Abgleich mit dem Masterprompt

✅ umgesetzt · ⚠️ teilweise umgesetzt oder bewusst offen (Grund steht dabei)

| Kap. | Anforderung | Umsetzung | Status |
|---|---|---|---|
| 1 | Regelwerk objektiv, reproduzierbar, keine erfundenen Regeln, Rückfragen | Rückfragen gestellt (Crossback, Sweep, Entry, Architektur); alles Nicht-Bestätigte ist als Testparameter/-variante markiert | ✅ |
| 2 | Kein klassischer MA-Cross; Trend + Struktur + Sweep + Korrektur + Wiederaufnahme | Zustandsautomat: Regime → Gegen-Cross → Sweep → Rück-Cross → Trigger | ✅ |
| 3 | H1 primär; M1–H4 testbar; Trend-, Setup- und Entry-TF unabhängig; nur bestätigte Kerzen; kein Look-ahead | Trend-TF separat einstellbar (Standard H1), nur abgeschlossene HTF-Kerzen. **Setup- und Entry-TF sind beide der Chart-TF** | ⚠️ Getrennter Entry-TF braucht eine Präzisierungsregel, die im Masterprompt fehlt (Frage 2) |
| 4 | EMA 9/21 auf Close, einstellbar; 9 optionale Filter, einzeln schaltbar; Basis ohne Filter testbar | alle 9 Filter vorhanden, standardmäßig aus | ✅ |
| 5 | Bull/Bear/Neutral messbar, Schwellen als Testparameter | Trendbein, EMA-Spreizung, Seitwärtsfilter, Struktur, HTF (Kap. 2.3) | ✅ |
| 6 | Swing/Equal/intern/extern; Sweep-Parameter; Pivots erst ab Bestätigung; nicht rückwirkend | alle 7 Parameter vorhanden (Kap. 5, Gruppe ④) | ✅ |
| 7 | Long/Short-Sequenz; Interpretationen als getrennte Varianten, nicht gemischt | Sweep-Zeitpunkt und Trigger als Varianten; Variantenkennung trennt die Auswertung (Kap. 2.12) | ✅ |
| 8 | 5 Entry-Varianten; kein Mehrfachsignal, kein Re-Entry ohne neue Struktur, kein Pyramiding, keine unbestätigten Kerzen, keine Entries außerhalb der Zeiten | Crossback · BOS · Retest · Limit (EMA 9, EMA 21, Retracement) · Market; ein Sweep wird nur einmal verwendet; pyramiding = 0 | ✅ |
| 9 | SL-Modelle A/B/C; verbindliches Modell bestätigen; kein Erweitern | A/B/C vorhanden; Stop wird nur in Gewinnrichtung verschoben | ⚠️ verbindliches Modell offen (Frage 1) |
| 10 | Exit-Modelle, CRV 1–5, BE nach R und Struktur, Gebühren im BE, Haltedauer, Sessionende | alle vorhanden | ✅ |
| 11 | Größe über monetäres Risiko inkl. Tick, Tickwert, Multiplikator, Währung, Gebühren, Slippage, Minimum, Schritte; abrunden | Formel in Kap. 2.9; Hebelgrenze zusätzlich | ✅ |
| 12 | 5 Sessions, Europe/Berlin mit Sommerzeit, Wochentage, Wochenende, Eröffnungssperren, News manuell, FED-Tag + Vortag; kein Kalender in Pine behaupten; externer Kalender für den Bot | Sessions in ihrer eigenen Zeitzone (Tokio, Berlin, New York), Tagesgrenzen in Berlin; FOMC-Termine 2024–2027 laut Fed (2027 revidiert am 12.11.2026); Server: manuelle Sperren + optionaler Kalender-Feed | ✅ |
| 13 | 8 Risikogrenzen, unabhängig von der Signalgenerierung | in Pine getrennt berechnet + zusätzlich im Server (Kill-Switch, Tageslimit, offene Trades) | ✅ |
| 14 | strategy(), Märkte getrennt testen, Kosten, Slippage, Spread, Limit-Fills, Rollover, Volatilitätsregime, Datenqualität, Bar Magnifier | alles einstellbar bzw. dokumentiert (Kap. 6, 8); Bar Magnifier ist laut TradingView eine Premium-Funktion | ✅ |
| 15 | 17 Kennzahlen, 10 Aufschlüsselungen, kleine Stichproben kennzeichnen | Dashboard + `analysis/analyse.py` | ✅ |
| 16 | 60/20/20 konfigurierbar, Walk-forward, Sensitivität, Monte Carlo, Kosten, Regime; Python wo nötig | Phasenfilter in Pine; Rest in Python | ✅ |
| 17 | 12 Chart-Elemente, Dashboard, Ablehnungsgründe | alle vorhanden | ✅ |
| 18 | JSON mit 14 Pflichtfeldern; Prüfungen der Ausführungssoftware; Kill-Switch; keine Schlüssel in Pine/Payload; Live aus | Pflichtfelder vollständig; Server prüft Duplikat, Alter, Kill-Switch, Symbol, Zeiten, News, Limits, fehlerhafte Werte; Telegram-Wiederholversuche. **Broker-Prüfungen (Position, Kontostand, Margin, Orderbestätigung, Teilfüllungen) nicht umgesetzt**, weil v1.1 ein Signal-Bot ohne Brokeranbindung ist; Liste in `execution.py` | ⚠️ bewusst: Live-Trading ist aus |
| 19 | v6, vollständig, kompilierbar, modular, kommentiert, kein Look-ahead/Repainting, Parameter dokumentiert, keine erfundenen Backtests | Kompiliert ohne Fehler und ohne Warnungen (Kap. 9); keine Backtest-Ergebnisse behauptet | ✅ |
| 20 | Reihenfolge Fragen → Spezifikation → … → Bot | dieses Dokument + Code | ✅ |

---

## 2. Spezifikation

### 2.1 Datenfluss
```
TradingView (Pine v6 strategy, je Symbol + Timeframe + Variante ein Alarm)
   │  JSON per Webhook: signal · fill · exit · cancel
   ▼
Railway (FastAPI) ─► Prüfung: Secret in der URL, Schema, Werte, Duplikat, Alter, Kill-Switch,
   │                 Symbol, Handelsfenster, News-Sperre, Tageslimit, offene Trades
   ├─► SQLite auf dem Volume /data: Test-Trades, Ereignisse, Abonnenten, Sperren
   └─► Telegram-Bot: Signal an alle Abonnenten, Ergebnis je Trade in R, Statistik je Variante
```

### 2.2 Indikatoren
EMA schnell/langsam auf dem Schlusskurs (Standard 9/21). ATR (Standard 14). Optionale Filter, einzeln schaltbar, **nicht** Teil der CMC-Basis: EMA 200 Daily (Vortageswert), Daily VWAP, Weekly VWAP, ADX, ATR in Prozent vom Kurs, relative Volatilität (ATR / SMA100 der ATR), Volumen > SMA × Faktor, Steigung EMA langsam (ATR über X Kerzen), EMA-Abstand beim Signal (ATR).

### 2.3 Marktregime [Testparameter]
- **Trendbein bullisch:** EMA schnell liegt seit mindestens `minTrendBars` Kerzen über EMA langsam, und die größte EMA-Spreizung in diesem Trendbein ist mindestens `minSpreadATR` × ATR.
- **Seitwärts (neutral):** mehr als `maxCrosses` EMA-Kreuzungen in `regLookback` Kerzen.
- **Struktur:** HH + HL (bullisch) bzw. LH + LL (bärisch) aus bestätigten externen Pivots, wahlweise auf dem Trend-TF, dem Chart-TF oder aus.
- **Trendfilter:** EMA schnell über/unter EMA langsam auf dem Trend-TF (nur abgeschlossene Kerzen).
- **Bullisch** = nicht seitwärts + Trendbein bullisch + Struktur bullisch + Trendfilter bullisch. **Bärisch** spiegelbildlich. Sonst **neutral**.
- Geprüft wird das Regime der Kerze **vor** dem Gegen-Cross, also der Trend vor der Korrektur. Auf der Crossback-Kerze selbst kann das Regime per Definition noch nicht wieder bullisch sein (EMA 9 hat gerade erst zurückgekreuzt); dort wird es deshalb nicht erneut verlangt.

### 2.4 Liquidität und Sweep [Testparameter]
- Interne Pivots (`intLeft`/`intRight`) und externe Pivots (`extLeft`/`extRight`). Ein Level existiert erst ab der Bestätigungskerze.
- Equal Highs/Lows: Level im Abstand ≤ `eqTolATR` × ATR werden markiert.
- Welche Level zählen: intern + extern, nur intern, nur extern oder nur Equal (`liqType`).
- **Bullischer Sweep:** Ein Tief unterschreitet ein aktives Sell-Side-Level um mehr als `max(minPenTicks × Tick, minPenATR × ATR)`. Bleibt die Überschreitung ≤ `maxOverTicks`/`maxOverATR` und schließt eine Kerze innerhalb von `reclaimBars` Kerzen wieder über dem Level, ist der Sweep bestätigt. Sweep-Extrem = tiefstes Tief bis zur Rückeroberung.
- Bärisch spiegelbildlich. Durchstoßene Level werden verbraucht, Level älter als `maxAge` Kerzen verfallen.
- Ein Sweep zählt erst ab der Kerze, auf der er bestätigt ist – nie rückwirkend.

### 2.5 Crossback-Zustandsautomat (je Richtung, Long beschrieben)
| Zustand | Ereignis | Folge |
|---|---|---|
| 0 wartet | EMA 9 kreuzt unter EMA 21 und Regime der Vorkerze = bullisch | → 1; Sweep der letzten `sweepBeforeBars` Kerzen (inkl. dieser Kerze) gilt als „vor dem Cross“ |
| 1 Korrektur | Sweep bestätigt (ab der Folgekerze) | als „während der Korrektur“ merken |
| 1 Korrektur | EMA 9 kreuzt zurück über EMA 21 | Sweep passt zur Variante? Abstand ≤ `maxSweepToCross`? Sweep noch nicht verwendet? → Trigger Crossback: Signal · Trigger BOS: Signal, falls Schluss schon über dem BOS-Level, sonst → 2 · Trigger Retest: → 3 |
| 1 Korrektur | länger als `maxCorrBars` | verwerfen |
| 2 BOS | Schluss über BOS-Level | Signal |
| 2 BOS | erneuter Gegen-Cross oder `bosBars` Kerzen ohne Bruch | verwerfen |
| 3 Retest | Tief ≤ Retest-Zone und Schluss darüber | Signal |
| 3 Retest | Sweep-Extrem unterschritten, erneuter Gegen-Cross oder `retestBars` Kerzen ohne Retest | verwerfen |

Bei „vor und während“ gilt der jüngere Sweep als Bezug und das tiefere Extrem als Sweep-Extrem. Jeder Abbruch erzeugt einen Ablehnungsgrund im Chart.

### 2.6 Entry-Varianten
Trigger (Crossback-Kerze, BOS, Retest) × Ordertyp:
- **Market:** Ausführung zur Eröffnung der Folgekerze. Wird sie nicht ausgeführt (z. B. Margin), wird sie nach 1 Kerze storniert.
- **Limit im Rücklaufbereich:** an EMA schnell, EMA langsam oder einem Retracement zwischen Sweep-Extrem und Signalkurs (`limitRetrPct`), nie über dem Signalkurs (Long). Gültig `limitValid` Kerzen, sonst storniert; storniert wird auch, sobald eine Zeit- oder Verlustsperre greift.

### 2.7 Prüfreihenfolge nach einem Signal (jeweils mit Ablehnungsgrund)
Richtung freigegeben → Zusatzfilter → Zeitfilter (Testphase, Wochentag, FED-Tag, News, Eröffnungssperre, Session) → Risikosperren (Tagesverlust, Wochenverlust, Verlustserie, Trades pro Tag) → keine offene Position oder Order → Orderplan gültig (Währungsumrechnung, Stop-Abstand ≥ `minRiskTick`, Größe ≥ Minimum, Hebelgrenze, Liquiditätsziel vorhanden und Ziel-CRV ≥ `minTargetRR`).

### 2.8 Stop, Ziel, Management
- **Stop A:** Sweep-Extrem − 1 Tick · **B:** Sweep-Extrem − Puffer (Ticks oder ATR) · **C:** Entry − `slATR` × ATR (Short spiegelbildlich).
- Der Stop wird nie erweitert, nur in Gewinnrichtung verschoben (Break-even, Trailing).
- **Exit-Modelle:** fixes CRV (1 / 1,5 / 2 / 3 / 4 / 5) · nächstes internes oder externes Liquiditätslevel · letztes externes Swing-Hoch/-Tief · Trailing (ATR, ab R) · EMA-Exit (Schluss jenseits EMA langsam) · zeitbasiert.
- **Optional:** TP1-Teilgewinn bei R (braucht mindestens 2 Kontrakte, sonst entsteht ein Bruchteil), Break-even ab R oder bei Erreichen der nächsten Liquidität, mit Gebühren und Slippage, maximale Haltedauer, Schließen im Schließfenster (Zeit Berlin).

### 2.9 Positionsgröße
```
Verlust je Einheit = (Stopabstand × Punktwert + Entry × Punktwert × Gebühr % + Slippage-Ticks × Tick × Punktwert) × Wechselkurs + Gebühr je Einheit
Menge (Risiko)     = Equity × Risiko % / Verlust je Einheit
Menge (Hebel)      = Equity × Max. Hebel / (Entry × Punktwert × Wechselkurs)
Menge              = abrunden( min(Risiko, Hebel) / Schritt ) × Schritt;   unter Mindestgröße → kein Trade
```
Mindestgröße und Schritt: automatisch (Krypto 0,001, alle anderen 1) oder manuell.

### 2.10 Handelszeiten
Asien 09:00–15:00 Tokio, Europa 09:00–17:30 Berlin, US-Premarket 04:00–09:30 New York, US 09:30–16:00 New York, individuell (Berlin). Weil jede Session in ihrer eigenen Zeitzone gerechnet wird, stimmen die Zeiten auch in den Wochen, in denen Europa und die USA die Uhr zu unterschiedlichen Terminen umstellen. Wochentage, Kalendertage, FED-Sperrtage und News-Zeiten gelten in Zeit Berlin. Geprüft wird der Einstiegszeitpunkt (Schluss der Signalkerze). Pine Script hat keinen Zugriff auf einen Wirtschaftskalender: News- und FED-Termine werden manuell gepflegt.

### 2.11 Risikomanagement
Risiko pro Trade, Tagesverlust, Wochenverlust (Woche ab Montag), Trades pro Tag (zählt platzierte Orders), Verlustserie (Sperre bis zum Folgetag), offene Positionen (je Chart 1, symbolübergreifend `MAX_OPEN_TRADES` im Server), Long-only/Short-only. Die Sperren werden unabhängig von den Signalen berechnet und im Dashboard angezeigt.

### 2.12 Variantenkennung
Jedes Signal trägt eine Kennung, damit der Server und die Auswertung Varianten nie mischen. Aufbau: Sweep + Trigger + Order + Stop + Exit (+ `-Instanz`).

| Teil | Werte |
|---|---|
| Sweep | `V` vor dem Cross · `K` während der Korrektur · `F` Fenster |
| Trigger | `C` Crossback-Kerze · `B` BOS · `RF` Retest an EMA schnell · `RS` Retest an EMA langsam |
| Order | `M` Market · `LF` Limit EMA schnell · `LS` Limit EMA langsam · `LR` Limit Retracement |
| Stop | `A` · `B` · `C` |
| Exit | `RR2` (CRV) · `INT` · `EXT` · `SWG` · `TRL` · `EMA` · `TIME` |

Beispiel: `FCMBRR2`. Laufen zwei Instanzen mit gleicher Kennung, aber anderen Parametern (z. B. Pivot-Längen, Filter, Stop-Puffer) auf demselben Symbol und Timeframe, bekommt jede eine eigene **Instanz-Kennung** (Eingabe ⑮), z. B. `p5`.

### 2.13 Webhook-Format
Das Secret steht ausschließlich in der Webhook-URL (`/tv/<WEBHOOK_SECRET>`), nie im Pine Script und nie im Payload.

```json
{"type":"signal","strategy_id":"CMC_EMA_CROSSBACK","version":"1.1.0",
 "signal_id":"BTCUSDT_60_FCMBRR2_L12_1766052000000","symbol":"BINANCE:BTCUSDT","ticker":"BTCUSDT",
 "side":"long","timeframe":"60","timestamp":1766055600000,"entry_type":"market","order_type":"Market",
 "entry_price":44250.5,"stop_loss":43810,"take_profit":45131.5,"take_profit_1":null,
 "qty":1.031,"risk_amount":499.8,"currency":"USDT","risk_pct":0.5,"valid_until":1766059200000,
 "regime":"bull","vol_regime":"normal","adx":24.3,"ema_spread_atr":0.41,"trend_bars":17,
 "session":"US","phase":"OOS","sweep_mode":"Vor oder während (Fenster)","entry_trigger":"Crossback-Kerze",
 "sl_model":"B – Sweep-Extrem + Puffer","tp_model":"Fixes CRV","rr":2,"sweep_extreme":43810.02,
 "variant":"FCMBRR2","instance":""}
```
Die Zahlen sind ein Formatbeispiel, kein Ergebnis. Pflichtfelder laut Masterprompt: Strategie-ID `strategy_id`, Signal-ID `signal_id`, Symbol `symbol`, Richtung `side`, Timeframe `timeframe`, Zeitstempel `timestamp`, Entry-Typ `entry_type`, Entry-Preis `entry_price`, Stop `stop_loss`, Ziel `take_profit`, Größe `qty`, maximales Risiko `risk_amount`, Gültigkeit `valid_until`, Version `version`.

Weitere Typen: `fill` (Order ausgeführt), `exit` (`reason` = TP, TP1, SL, BE, EMA, TIME, MAXHOLD, SESSION; `portion` = Anteil oder `rest`), `cancel` (Order verfallen oder wegen Sperre storniert).

### 2.14 Prüfungen im Server
Secret (falsch → 404), optional TradingView-IP-Liste, gültiges JSON, `strategy_id`, Typ, Zahlenwerte (keine Platzhalter, kein NaN), Stop und Ziel auf der richtigen Seite, Duplikat (`signal_id`), Alter (`MAX_SIGNAL_AGE_SEC`, `valid_until`), Kill-Switch, erlaubte Symbole, Handelsfenster, News-Sperre (manuell, `NEWS_BLACKOUTS`, Kalender-Feed), Signale pro Tag, offene Trades. Der Webhook antwortet sofort; Telegram-Nachrichten laufen im Hintergrund mit Wiederholversuchen. Fehlt ein Exit-Alarm, wird ein verwaister Trade derselben Variante beim nächsten Signal als „unbekannt“ markiert und nicht in die Statistik gezählt.

---

## 3. Entscheidungsbaum (Long, Short spiegelbildlich)

```mermaid
flowchart TD
    A[Kerze bestätigt] --> B{EMA 9 kreuzt unter EMA 21?}
    B -- nein --> Z[weiter warten]
    B -- ja --> C{Regime der Vorkerze bullisch?<br/>Trendbein + Struktur + Trend-TF, nicht seitwärts}
    C -- nein --> Z
    C -- ja --> D[Korrektur aktiv<br/>Sweep vor dem Cross merken]
    D --> E{Sell-Side-Sweep bestätigt?}
    E -- ja --> F[Sweep während der Korrektur merken]
    E -- nein --> G
    F --> G{EMA 9 kreuzt zurück über EMA 21?}
    G -- nein --> H{Korrektur zu lang?}
    H -- ja --> X[verwerfen + Grund]
    H -- nein --> E
    G -- ja --> I{Sweep passt zur Variante,<br/>frisch genug, nicht verwendet?}
    I -- nein --> X
    I -- ja --> J{Entry-Trigger}
    J -- Crossback-Kerze --> K[Signal]
    J -- BOS --> L{Schluss über letztem<br/>internen Swing-Hoch in X Kerzen?}
    L -- nein --> X
    L -- ja --> K
    J -- Retest --> R{Berührung der Retest-EMA mit<br/>Schluss darüber in X Kerzen,<br/>Sweep-Extrem hält?}
    R -- nein --> X
    R -- ja --> K
    K --> M{Richtung, Filter, Zeiten,<br/>Risikosperren, keine Position}
    M -- nein --> X
    M -- ja --> N{Orderplan gültig?<br/>Stop, Größe, Hebel, Ziel}
    N -- nein --> X
    N -- ja --> O[Order + Webhook-Signal]
```

## 4. Pseudocode
```
für jede bestätigte Kerze:
    EMA, ATR, Regime; Werte des Trend-TF nur von abgeschlossenen Kerzen
    neu bestätigte Pivots als Level hinzufügen (intern/extern, Equal markieren)
    Sweep je Seite: Durchstich → Rückeroberung innerhalb N Kerzen → bestätigt (Extrem merken)
    Zustandsautomat je Richtung (Kap. 2.5) → Signal oder Ablehnungsgrund
    abgeschlossene Trades → R je Setup, Statistik, Sperren (unabhängig von Signalen)
    offene Order: Füllung erkennen, sonst nach Ablauf oder bei Sperre stornieren (+ cancel-Alarm)
    offene Position: Break-even/Trailing nur in Gewinnrichtung; EMA-, Zeit-, Haltedauer-,
                     Schließfenster-Exit zur nächsten Eröffnung
    Signal: Prüfreihenfolge (Kap. 2.7) → Orderplan → strategy.entry + signal-Alarm
    Exit-Orders (Stop, Ziel, TP1) bei jeder Kerze mit aktuellem Stop erneuern → exit-Alarme
```

---

## 5. Parameterliste (alle Eingaben der Pine-Strategie)

Alle Werte sind Testparameter, sofern in Kapitel 0 nicht anders angegeben.

**Strategie-Eigenschaften (strategy()):** Anfangskapital 100 000 · Kommission 0,05 % je Seite · Slippage 1 Tick · Margin Long/Short 10 % · Limit-Füllung erst 1 Tick jenseits des Limits · Bar Magnifier an · Pyramiding 0 · Berechnung nur bei Kerzenschluss.

| Gruppe | Eingabe | Standard | Bedeutung |
|---|---|---|---|
| ① Timeframes | Trend-Timeframe | 60 | Trend und Struktur; muss ≥ Chart-TF sein |
| | Trendfilter | an | EMA schnell über/unter langsam auf dem Trend-TF |
| ② EMAs | EMA schnell / langsam | 9 / 21 | Schlusskurs |
| ③ Regime | Trendbein: min. Kerzen | 5 | Kerzen mit EMA-Lage in Trendrichtung |
| | Trendbein: min. maximale Spreizung | 0,2 ATR | größter EMA-Abstand im Trendbein |
| | Seitwärtsfilter Lookback / max. Kreuzungen | 50 / 4 | mehr Kreuzungen = neutral |
| | Marktstruktur prüfen auf | Trend-TF | Trend-TF, Chart-TF oder aus |
| ④ Liquidität | Interne Pivots links / rechts | 3 / 3 | |
| | Externe Pivots links / rechts | 10 / 10 | |
| | Relevante Liquidität | intern + extern | oder nur intern, nur extern, nur Equal |
| | Equal-Toleranz | 0,10 ATR | |
| | Mindestüberschreitung Ticks / ATR | 1 / 0 | größerer Wert gilt |
| | Max. Überschreitung Ticks / ATR | 0 (aus) / 1,0 | kleinerer aktiver Wert gilt |
| | Kerzen für Rückeroberung | 3 | 0 = gleiche Kerze |
| | Max. Alter Level | 200 Kerzen | |
| | Max. aktive Level je Seite | 30 | |
| ⑤ Crossback | Sweep-Zeitpunkt | Fenster | vor · während · Fenster |
| | Sweep max. Kerzen vor dem Cross | 20 | |
| | Max. Kerzen Sweep → Crossback | 30 | |
| | Max. Dauer der Korrektur | 60 | |
| ⑥ Entry | Entry-Trigger | Crossback-Kerze | Crossback · BOS · Retest |
| | Strukturbruch: max. Kerzen | 10 | |
| | Retest: Zone / max. Kerzen | EMA schnell / 10 | |
| | Ordertyp | Market | Market · Limit |
| | Limit: Rücklaufbereich / Retracement / gültig | EMA schnell / 50 % / 5 Kerzen | |
| ⑦ Stop | Stop-Modell | B | A · B · C |
| | Puffer-Typ / Ticks / ATR | Ticks / 2 / 0,1 | für Modell B |
| | ATR-Multiplikator Modell C / ATR-Länge | 1,5 / 14 | |
| | Min. Stop-Abstand | 4 Ticks | |
| ⑧ Ziel | Exit-Modell | fixes CRV | 7 Modelle |
| | CRV | 2 | 1 · 1,5 · 2 · 3 · 4 · 5 |
| | Liquiditätsziele: Mindest-CRV | 1,0 | |
| | Trailing: ab R / Abstand | 1,0 / 2,0 ATR | |
| | Zeitbasiert: Kerzen | 24 | |
| | TP1: an/aus, bei R, Anteil | aus, 1,0, 50 % | |
| | Break-even nach R / ab R | aus / 1,0 | |
| | Break-even nach strukturellem Ziel | aus | |
| | Break-even mit Kosten / Offset | an / 0 Ticks | |
| | Max. Haltedauer | 0 (aus) | |
| | Schließfenster an/aus, Zeit | aus, 21:45–22:00 Berlin | |
| ⑨ Größe | Risiko pro Trade | 0,5 % | |
| | Gebühr je Einheit Roundturn | 0 | Kontowährung, für Futures setzen |
| | Gebühr Roundturn % | 0,10 % | für Krypto; bei Futures 0 |
| | Slippage Roundturn | 2 Ticks | |
| | Mindestgröße/Schritt automatisch | an | Krypto 0,001, sonst 1 |
| | Mindestgröße / Schritt manuell | 1 / 1 | nur bei Automatik aus |
| | Max. Hebel | 10 | = 100 / Margin-% |
| ⑩ Zeiten | Session-Filter | aus | |
| | Asien / Europa / US-Pre / US / individuell | an / an / aus / an / aus | Zeiten wie Kap. 2.10 |
| | Wochenende, Mo–Fr ausschließen | aus | |
| | Eröffnungssperre davor / danach | 0 / 0 Min. | 0 = aus |
| | Sperre um Eröffnung Asien / Europa / US-Pre / US | aus / an / aus / an | wirkt erst mit Minuten > 0 |
| | News-Sperrzeiten | leer | `YYYY-MM-DD HH:MM` Berlin |
| | News davor / danach | 30 / 30 Min. | |
| | FED-Tag + Vortag sperren | an | Termine 2024–2027 vorbelegt |
| ⑪ Risiko | Richtung | Long + Short | |
| | Max. Tagesverlust / Wochenverlust | 2 % / 5 % | 0 = aus |
| | Max. Trades pro Tag | 3 | 0 = aus |
| | Max. Verlusttrades in Folge | 3 | Sperre bis Folgetag |
| ⑫ Filter | 9 Filter | alle aus | Schwellen siehe Eingaben |
| | Volatilitätsregime niedrig / hoch | 0,8 / 1,2 | nur Auswertung |
| ⑬ Validierung | Testzeitraum | 2015 bis 2035 | |
| | Entwicklung / Validierung | 60 % / 20 % | Rest = Out-of-Sample |
| | Handeln in Phase | alle | DEV · VAL · OOS · DEV+VAL |
| ⑭ Darstellung | 8 Schalter | an (außer verworfene Regime-Setups) | |
| ⑮ Webhook | Instanz-Kennung | leer | Kap. 2.12 |

---

## 6. Testmatrix

Jede Zeile ist ein eigener Backtest mit eigener Auswertung. Varianten werden **nicht** in einer Statistik gemischt.

| Dimension | Ausprägungen |
|---|---|
| Märkte | NQ1!/MNQ1!, ES1!/MES1!, YM1!/MYM1!, FDAX1!/FDXM1!, GC1!/MGC1!, BTCUSDT, ETHUSDT |
| Chart-TF | M1, M5, M15, M30, H1, H4 (Schwerpunkt H1, dann M15/M30) |
| Trend-TF | = Chart-TF, H1, H4 (immer ≥ Chart-TF) |
| Sweep-Zeitpunkt | vor · während · Fenster |
| Entry-Trigger | Crossback-Kerze · BOS · Retest EMA schnell · Retest EMA langsam |
| Ordertyp | Market · Limit EMA schnell · Limit EMA langsam · Limit Retracement 50 % |
| Stop | A · B (2 Ticks / 0,1 ATR) · C (1,0 / 1,5 / 2,0 ATR) |
| Exit | CRV 1 · 1,5 · 2 · 3 · 4 · 5 · intern · extern · Swing · Trailing · EMA · Zeit |
| Kosten | Basis · +50 % · +100 % |

Empfohlene Reihenfolge:
1. **Basis:** H1, Trend-TF H1, Sweep Fenster, Crossback-Kerze, Market, Stop B, CRV 2, alle Filter aus → je Markt.
2. **Sweep- und Entry-Varianten** (3 × 4 = 12 Läufe je Markt), Rest wie Basis.
3. **Stop-Modelle** mit der besten *robusten* Kombination aus Schritt 2.
4. **Exit-Modelle** und Ordertypen.
5. **Zusatzfilter einzeln** – nur behalten, wenn sie in DEV **und** VAL helfen.
6. **Out-of-Sample einmalig** mit eingefrorenen Parametern.
7. Die Märkte nicht nur mit derselben Parameterkombination testen (Masterprompt Kap. 14).

Kontraktwechsel: Futures als fortlaufende Kontrakte (`1!`) mit aktivierter Rückadjustierung testen (Chart-Einstellungen → Symbol → „Kontraktwechsel anpassen“).

---

## 7. Auswertungsschema

**Pro Lauf festhalten:** Markt, Chart-TF, Trend-TF, Variantenkennung, Zeitraum, Phase, Kommission, Slippage, Bar Magnifier an/aus, Pine-Version, Datenquelle.

**Kennzahlen:** Trades, Gewinner, Verlierer, Break-even (|R| < 0,05), Trefferquote, Ø Gewinn und Ø Verlust (R), Profit Factor, Expectancy (R), Netto nach Kosten, Max. Drawdown (Geld und R), Recovery Factor, Ø Haltedauer, max. Verlustserie, Ø MAE und Ø MFE (R).

**Aufschlüsselung** (`analysis/analyse.py`): Asset, Timeframe, Long/Short, Wochentag, Stunde, Session, Volatilitätsregime, ADX-Bereich, Trendstärke (EMA-Spreizung), Phase; Entry-, Sweep-, Stop- und Exit-Variante über die Variantenkennung. Ein Marktregime „bullisch/bärisch“ ist bei dieser Strategie mit Long/Short identisch, deshalb wird das Regime über Volatilität, ADX und Trendstärke unterschieden.

**Bewertungsregeln:**
- unter 30 Trades: kaum belastbar · unter 100: eingeschränkt belastbar (Dashboard und Bericht kennzeichnen das).
- Keine Optimierung allein auf Nettogewinn oder Trefferquote. Primär: Expectancy (R), Max-DD (R), Profit Factor – und ihre Stabilität von DEV zu VAL.
- Robuster Parameterbereich vor Einzel-Bestwert: Nachbarwerte müssen ähnlich abschneiden.
- Walk-forward-Effizienz unter 0,5 = Warnsignal für Überanpassung.
- Monte Carlo: P95-Drawdown und P95-Verlustserie als Grundlage für das Risiko pro Trade.
- Die Strategie sollte auch mit +100 % Kosten noch eine positive Expectancy haben.

---

## 8. Bekannte Einschränkungen

- **Historische Füllungen sind eine Annäherung.** Der Bar Magnifier verbessert die Reihenfolge von Stop und Ziel innerhalb einer Kerze (laut TradingView-Hilfe eine Funktion für Premium-Konten). Limitorders gelten 1 Tick jenseits des Limits als gefüllt, eine Orderbuch-Warteschlange gibt es nicht, Slippage ist pauschal. Spreads werden nur über Slippage und Gebühren angenähert.
- **Gebühren stehen an zwei Stellen:** Strategie-Eigenschaften (Kommission, wirkt auf das Ergebnis) und Eingaben ⑨ (wirkt auf die Positionsgröße). Beide passend zum Markt einstellen (Tabelle in der Anleitung).
- **Kapital und Futures:** Mit 0,5 % Risiko reicht das Anfangskapital von 100 000 für Mikro-Kontrakte; große Kontrakte (NQ, ES, FDAX, GC) brauchen meist mehr Kapital, sonst lehnt die Strategie mit „Positionsgröße unter Minimum“ ab.
- **Margin:** Strategie-Eigenschaft Margin und Eingabe „Max. Hebel“ müssen zusammenpassen (Hebel = 100 / Margin-%), sonst führt TradingView Orders nicht aus („Order nicht ausgeführt (Margin prüfen)“).
- **Equity-basierte Sperren** (Tag, Woche) nutzen `strategy.equity` inklusive offener Gewinne und Verluste.
- **Testphasen** hängen von den geladenen Daten ab: Wenn neue Kerzen dazukommen, verschieben sich die Grenzen von DEV, VAL und OOS leicht.
- **Swing-Punkte im Chart** werden an der Pivot-Kerze gezeichnet, erscheinen aber erst nach Bestätigung (`intRight` Kerzen später). Die Logik nutzt immer den Bestätigungszeitpunkt.
- **VWAP-Filter** wirken nur bei Symbolen mit Volumendaten; ohne Volumen blockieren sie nicht.
- **Datenqualität:** fehlende Kerzen, abweichende Sessions je Datenanbieter und Kontraktwechsel beeinflussen Pivots, Sweeps und Ergebnisse. Je Markt die Datenquelle festhalten.
- **Server-Tracking** rechnet R anhand der gemeldeten Preise. Ersetzt TradingView `{{strategy.order.price}}` im Text nicht, wird der geplante Stop- bzw. Zielpreis verwendet.
- **Kein Brokerhandel:** v1.1 sendet Signale und führt Test-Trades. `LIVE_TRADING` bleibt aus; die nötigen Broker-Prüfungen sind in `execution.py` aufgelistet.

---

## 9. Prüfprotokoll (18.12.2026)

| Prüfung | Ergebnis |
|---|---|
| Pine-Script im TradingView-Pine-Editor kompiliert (vollständige Datei, 1083 Zeilen) | **0 Fehler, 0 Warnungen**. Gegenprobe: eine absichtlich fehlerhafte Testzeile wurde als einziges Problem gemeldet – der Compiler hat also tatsächlich geprüft |
| Laufzeit auf einem Chart („Zum Chart hinzufügen“) | **nicht geprüft** – braucht ein TradingView-Konto. Bitte beim ersten Laden auf Laufzeitfehler achten |
| Server-Test (FastAPI, Datenbank, Telegram-Logik) | 34 von 34 Prüfungen bestanden |
| Auswertungsskript mit synthetischen Testdaten | läuft durch (Aufschlüsselungen, Split, Walk-forward, Monte Carlo, Kostenrobustheit) |
| Backtests auf echten Marktdaten | **nicht durchgeführt** – es werden keine Backtest-Ergebnisse behauptet |

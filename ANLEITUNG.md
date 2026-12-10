# EMA-9/21-Bot – Anleitung Schritt für Schritt

So funktioniert der Bot:

```
TradingView (Indikator erkennt Setup)
      │  Alarm per Webhook
      ▼
Railway (bot.py läuft rund um die Uhr)
      │  prüft Passwort, formatiert Meldung
      ▼
Telegram (du bekommst das Signal und steuerst den Bot)
```

Der Bot **handelt nicht selbst**. Er meldet dir Setups, die du am Chart prüfst.
Genau so beschreibt Mathias seine Bots.

---

## Was der Indikator macht (Mathias’ Regeln vom 09.12.)

**Long** (Short ist gespiegelt):

| Schritt | Regel | Im Chart |
|---|---|---|
| 1 | Signifikantes **tieferes Tief** | Label „1 · tieferes Tief“ |
| 2 | **Impulsive** Bewegung, die das vorherige Hoch übersteigt (höheres Hoch) | Label „2 · Impuls ✓ – warte auf Retest“ |
| 3 | **Erster Retest** der EMA-Zone, während EMA 9 über EMA 21 liegt | Grünes Label „LONG“ + Alarm |

- **Stop:** hinter der EMA 21, mit kleinem Puffer
- **Ziel:** 2R (CRV 1:2, Mathias’ Minimum). Die externe Liquidität prüfst du selbst.
- **Setup verfällt,** wenn der Kurs unter das tiefere Tief fällt, wenn der Impuls zu lange dauert (dann ist er korrektiv) oder wenn die EMAs nach dem Ausbruch wieder gegeneinander kreuzen.

> Mathias hat „signifikant“ und „impulsiv“ nicht in Zahlen definiert. Ich habe deshalb
> einstellbare Werte genommen (Swing-Stärke 5 Kerzen, Impuls mindestens 2 × ATR in höchstens
> 15 Kerzen). Schau dir die Labels auf alten Charts an und pass die Werte an, bis sie zu dem
> passen, was du selbst als signifikant und impulsiv siehst.

---

## Teil A – Telegram-Bot anlegen (5 Minuten)

1. In Telegram **@BotFather** öffnen und `/newbot` senden.
2. Einen Namen eingeben (z. B. „Patrick EMA Bot“), dann einen Benutzernamen, der auf `bot` endet (z. B. `patrick_ema921_bot`).
3. BotFather schickt dir einen **Token** (sieht so aus: `7123456789:AAH…`). Kopieren und geheim halten.

> ⚠️ Nimm einen **neuen** Bot, nicht den Token deines Meme-Coin-Bots. Zwei Programme können
> nicht gleichzeitig Nachrichten vom selben Bot abholen.

---

## Teil B – Code auf GitHub (5 Minuten)

1. Auf github.com: **New repository** → Name z. B. `ema-bot` → **Private** auswählen → Create.
2. **Add file → Upload files** → diese Dateien hochziehen:
   - `bot.py`
   - `requirements.txt`
   - `Procfile`
   - `.python-version`
   - `.gitignore`
   - (optional) den Ordner `tradingview/` und diese Anleitung
3. **Commit changes** klicken.

> Niemals den Token oder das Passwort in eine Datei auf GitHub schreiben.
> Die kommen nur in Railway (Teil C).

---

## Teil C – Auf Railway starten (5 Minuten)

1. railway.app → **New Project → Deploy from GitHub repo** → `ema-bot` auswählen.
2. Im Service auf **Variables** gehen und eintragen:

   | Name | Wert |
   |---|---|
   | `TELEGRAM_TOKEN` | Token von BotFather |
   | `WEBHOOK_SECRET` | Ein langes, selbst ausgedachtes Passwort, z. B. `ema-Xk29-pq7-Gold` |

   `TELEGRAM_CHAT_ID` lässt du erst einmal leer.
3. **Settings → Networking → Generate Domain**. Du bekommst eine Adresse wie
   `ema-bot-production.up.railway.app`.
4. Die Adresse im Browser öffnen. Dort muss **„EMA-Bot läuft ✔“** stehen.

---

## Teil D – Chat-ID holen (2 Minuten)

1. In Telegram deinen neuen Bot öffnen und `/start` senden.
2. Er antwortet: „Deine Chat-ID ist 123456789“.
3. In Railway unter Variables `TELEGRAM_CHAT_ID` = diese Zahl eintragen. Railway startet den Bot neu.
4. Du bekommst „✅ EMA-9/21-Bot gestartet“. Mit `/test` prüfst du, ob die Meldung ankommt.

Ab jetzt reagiert der Bot **nur noch auf dich**. Nachrichten von anderen Chats ignoriert er.

---

## Teil E – TradingView einrichten (10 Minuten)

1. Unten **Pine-Editor** öffnen → alles löschen → Inhalt von `tradingview/ema921_cmc.pine` einfügen
   → **Speichern** → **Zum Chart hinzufügen**.
2. Zahnrad am Indikator → **Alarm / Telegram** → bei „Webhook-Passwort“ **dasselbe Passwort wie
   `WEBHOOK_SECRET`** eintragen → OK.
3. Zeiteinheit **H1 oder H4** wählen (Mathias: Swing-Trades auf dem Stunden-Chart oder höher).
4. **Alarm erstellen** (Wecker-Symbol oder Alt + A):
   - **Bedingung:** „CMC · EMA 9/21 gefiltert (Mathias)“ → **„Jeder alert()-Funktionsaufruf“**
   - **Ablauf:** unbegrenzt / so lang wie möglich
   - **Benachrichtigungen → Webhook-URL** anhaken:
     `https://DEINE-RAILWAY-ADRESSE.up.railway.app/webhook`
   - Das Nachrichtenfeld bleibt, wie es ist. Der Indikator schickt die Daten selbst.
   - **Erstellen.**
5. **Pro Asset und Zeiteinheit ein eigener Alarm.** Mathias hat die Strategie auf Bitcoin, Nasdaq,
   Gold, Dow und DAX getestet. Also Chart wechseln, Indikator drauf, Alarm erstellen, für jedes Asset.

> Webhooks gibt es nur in einem bezahlten TradingView-Plan. Eventuell verlangt TradingView
> dafür auch die Zwei-Faktor-Anmeldung.
> **Änderst du später Einstellungen am Indikator, musst du den Alarm neu erstellen.**
> Ein Alarm speichert die Einstellungen vom Moment, in dem du ihn angelegt hast.

---

## Teil F – Den Bot über Telegram benutzen

| Befehl | Was passiert |
|---|---|
| `/hilfe` | Zeigt alle Befehle |
| `/status` | Läuft der Bot? Pausiert? Wie viele Signale? Welches zuletzt? |
| `/letzte` | Die letzten 5 Signale mit Einstieg und Stop |
| `/groesse 10000 1` | Positionsgröße fürs letzte Signal: Konto 10.000, Risiko 1 % |
| `/pause` | Keine Meldungen mehr (z. B. am Fed-Tag). Signale werden trotzdem gespeichert. |
| `/weiter` | Meldungen wieder an |
| `/test` | Schickt ein Beispielsignal |

### Wenn ein Signal kommt – dein Ablauf

1. **Chart öffnen**, gleiche Zeiteinheit. Siehst du die Folge „1 · tieferes Tief“ → „2 · Impuls ✓“ → „LONG“?
2. **Mathias’ Ausschlussgründe prüfen:**
   - Seitwärtsphase? → nicht handeln (dort produziert die Strategie Fehlsignale)
   - News, Fed-Vortag oder Fed-Tag? → nicht handeln (am besten vorher `/pause`)
   - Liegt die externe Liquidität weit genug weg für mindestens 1:2?
3. **Größe berechnen:** `/groesse KONTO 1`. Position = Risiko ÷ Stop-Distanz, maximal 1 % Risiko.
4. **Stop und Ziel setzen und laufen lassen** (Set and forget). Den Stop nicht aus Angst verschieben.
5. **Dokumentieren:** Screenshot, Ergebnis in R, regelkonform ja/nein. Das gehört zum Backtesting.

> Erst beobachten, dann handeln: Lass den Bot ein paar Wochen nur melden, und schreib auf,
> was aus jedem Signal geworden wäre. Erst wenn die Zahlen passen, mit kleinem Risiko echt handeln.

---

## Fehlersuche

| Problem | Lösung |
|---|---|
| Browser zeigt nicht „EMA-Bot läuft ✔“ | Railway → Deployments → Logs ansehen. Domain generiert? |
| `/start` bringt keine Antwort | `TELEGRAM_TOKEN` richtig? Läuft der Token noch in einem anderen Programm? |
| Alarm feuert, aber keine Telegram-Nachricht | In den Railway-Logs nach „falschem Passwort“ suchen → Passwort im Indikator und `WEBHOOK_SECRET` vergleichen, danach Alarm neu erstellen |
| Bot reagiert nicht auf Befehle | `TELEGRAM_CHAT_ID` stimmt nicht → leeren, `/start` senden, neue ID eintragen |
| Nach Neustart ist `/pause` weg | Normal. Der Bot merkt sich Pause und Signale nur, solange er läuft. |

**Lokal testen** (ohne Telegram): `pip install -r requirements.txt`, dann
`WEBHOOK_SECRET=test python bot.py`. Die Meldungen erscheinen dann nur im Terminal.

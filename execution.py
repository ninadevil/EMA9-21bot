"""Ausführungsschicht – absichtlich NUR Papierhandel.

Live-Trading ist standardmäßig deaktiviert (LIVE_TRADING=false) und in dieser
Version nicht implementiert. Bevor hier ein Broker angebunden wird, müssen
mindestens folgende Prüfungen umgesetzt und getestet sein:

  1. Doppelte Signale        → signal_id idempotent (bereits im Webhook umgesetzt)
  2. Veraltete Signale       → valid_until / MAX_SIGNAL_AGE_SEC (bereits umgesetzt)
  3. Tatsächliche Brokerposition vor jeder Order abfragen (kein Doppel-Entry)
  4. Kontostand und freie Margin abfragen
  5. Risikolimits (Tag/Woche/Serie/offene Positionen) gegen echte Brokerdaten
  6. Handelszeiten der Börse + eigene Sperrzeiten + externer Wirtschaftskalender
  7. Brokerseitige Orderbestätigung abwarten, Order-ID speichern
  8. Teilfüllungen erkennen und SL/TP auf die tatsächliche Menge anpassen
  9. Verbindungsabbrüche: Reconnect + Abgleich offener Orders/Positionen
 10. Fehlerhafte Orders: abbrechen, protokollieren, Admin benachrichtigen
 11. Kill-Switch (/pause) muss auch offene Orders stornieren können

API-Schlüssel ausschließlich als Railway-Variablen – nie im Pine Script,
nie im Webhook-Payload, nie im Repository.
"""
import config


class ExecutionDisabled(Exception):
    pass


def submit(signal: dict) -> str:
    if not config.LIVE_TRADING:
        return "paper"
    raise ExecutionDisabled(
        "LIVE_TRADING ist gesetzt, aber in dieser Version ist keine Brokeranbindung implementiert. "
        "Signal wurde nur als Test-Trade erfasst."
    )

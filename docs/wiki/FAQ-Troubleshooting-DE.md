[🇬🇧 English](FAQ-Troubleshooting) · 🇩🇪 Deutsch

# FAQ / Fehlersuche

Erst Einrichtungsprobleme und allgemeine Fehlersuche, dann praktische Verhaltensfragen, die aufkommen, sobald die [automatische evcc-Modus-Steuerung](Automatic-evcc-Mode-Control-DE) läuft.

Debug-Logging aktivieren für mehr Detail, als Panel/Sensoren zeigen:

```yaml
logger:
  logs:
    custom_components.ev_assistant: debug
```

## Stabilitätszusage (seit 1.0.0)

Version 1.0.0 ist die erste stabile Version (funktional gleich 0.99.94). Innerhalb von 1.x ändern sich nur mit der nächsten Hauptversion inkompatibel, und jede solche Änderung wird im [CHANGELOG](https://github.com/weskona/ev_assistant/blob/main/custom_components/ev_assistant/CHANGELOG.md) angekündigt:

- die **Dienste** und ihre Parameter (außer den Testwerkzeugen `simulate_event` und `simulate_trip`),
- die **Unique-IDs und dokumentierten Attribute** der Sensoren und Binärsensoren,
- die **Config-Flow- und Optionsschlüssel**,
- die **WebSocket-Befehle** `ev_assistant/*` und die `api_version` der Panel-Konfiguration.

Veränderlich bleiben die Zahlen hinter der automatischen Steuerung (Schwellen, Schätzungen, Empfehlungen), neue Sensoren, Attribute und Dienste (additiv) und das Panel (die Karte aus glow-dashboard). Die vollständige Liste wird aus dem Code erzeugt: [docs/stable-interfaces.de.md](https://github.com/weskona/ev_assistant/blob/main/docs/stable-interfaces.de.md); der README-Abschnitt heißt „Status & Known Limitations“.

## Einrichtung & Allgemeines

**Jeder SoC-Anstieg wird als Fremdladung erkannt, sogar beim Laden zuhause.** Die Wallbox-Ladeleistungs-Entität (siehe [Konfiguration](Configuration-DE), Schritt 3) fehlt oder meldet nicht korrekt — ohne sie kann EV Assistant Heimladen nicht von Fremdladung unterscheiden.

**Die Seite „Profil & Analyse" / der Sensor `usage_profile` bleibt `unknown` oder leer.** Braucht mindestens 7 Tage Fahrtenbuch-Historie, bevor irgendetwas angezeigt wird, damit jeder Wochentag mindestens einmal beobachtet wurde — siehe [Sensoren & Entitäten](Sensors-and-Entities-DE). Weiter Fahrten bestätigen (oder manuell erfassen), und es füllt sich von selbst.

**`evcc_mode_control` setzt den Lademodus, aber nicht Min-/Ziel-SoC, oder ein Repair-Issue `evcc_soc_scope_failed` erscheint.** evcc konnte nicht auf seinen SoC-Scope geprüft werden (Ladepunkt- vs. Fahrzeug-Ebene — variiert je evcc-Version, und beide können sogar voneinander abweichen, siehe [Automatische evcc-Modus-Steuerung](Automatic-evcc-Mode-Control-DE)). Der Modus wird trotzdem weiter gesetzt; nur das betroffene SoC-Limit wird bis zur nächsten erfolgreichen Prüfung übersprungen.

**Alle Energie-Schätzungen wirken um einen konstanten Faktor daneben.** Die in [Konfiguration](Configuration-DE) Schritt 1 eingetragene nutzbare Akkukapazität prüfen — es ist die *netto* nutzbare kWh, die das Auto tatsächlich laden/entladen kann, nicht die größere Brutto-/Werksangabe mancher Hersteller. Jede SoC-basierte kWh-Schätzung in der Integration skaliert direkt mit dieser einen Zahl.

**Heimladen-kWh/Verbrauch (kWh/100km) wirkt plötzlich absurd hoch, oder ein Repair-Issue `evcc_vehicle_match_fallback` erscheint.** Die automatische Zuordnung zwischen konfiguriertem Hersteller/Modell und evccs eigenem Fahrzeug-Titel ist fehlgeschlagen (unterschiedlich formatierte Namen, z.B. "ID.3" vs. "iD3" — dieser konkrete Fall ist seit 0.99.5 behoben, jeder andere Formatierungs-Unterschied hat aber denselben Effekt), wodurch Heimladen-kWh stillschweigend auf evccs standortweite Lifetime-Ladestatistik zurückgefallen ist statt die Session-Historie dieses Fahrzeugs zu nutzen. Fix: "evcc Fahrzeugname" in den Optionen exakt auf den evcc-Anzeigetitel dieses Fahrzeugs setzen, danach `reset_lifetime_kpis` (siehe [Services](Services-DE)) nutzen, um den jetzt korrigierten Wert neu zu baselinen.

**Eine Fahrt zerfällt in mehrere kurze Fahrten mit absurden Durchschnittsgeschwindigkeiten (Cloud-Odometer).** Meldet der Kilometerstand-Sensor nur in Schüben (z. B. Tronity, Updates alle 8 bis 13 Minuten), wird eine Fahrt zwischen zwei Schüben beendet, weil die „Standzeit bis Fahrtende“ (`trip_idle_timeout_s`) kürzer ist als das Update-Intervall. Die Fahrt zerfällt dann in Teilfahrten, und da die Dauer aus den Update-Zeiten abgeleitet wird, wirken deren Durchschnittsgeschwindigkeiten absurd. Abhilfe: „Standzeit bis Fahrtende“ deutlich über das Update-Intervall setzen (z. B. 900 bis 1200 s; dafür wird das Fahrtende später erkannt), und/oder eine Motor-/Fahr-Entität (`motor_entity`) als Bewegungssignal eintragen, z. B. einen abgeleiteten Bewegungssensor, der erst nach 10 bis 15 Minuten ohne Änderung auf „aus“ geht (siehe [Konfiguration](Configuration-DE), Schritt 7). Beispiel aus Issue #101.

**Der Optionsdialog zeigt `home_includes_wallbox` statt einer Beschriftung.** Starte Home Assistant nach einem Update vollständig neu; der Übersetzungs-Cache behält sonst den Rohnamen (siehe [Hausverbrauch inklusive Auto](Configuration-DE#hausverbrauch-inklusive-auto-seit-09990)).

**Ein Tag wurde versehentlich als Urlaub rückwirkend angewendet.** `urlaub_rueckgaengig` aufrufen (Entwicklerwerkzeuge → Aktionen, Fahrzeug wählen). Der Dienst stellt wieder her, was die letzte rückwirkende Anwendung (`urlaub_seit` oder Setzen von Kalendertagen in der Vergangenheit) entfernt oder markiert hat. Nur die letzte Anwendung lässt sich zurücknehmen (seit 0.99.87).

**Wird mein Urlaubs-Kalender gelesen?** Im Ereignisprotokoll nach `urlaub_kalender_aktualisiert` suchen (zeigt die Zahl der Zeitfenster). Die genauen Zeiten stehen in der Antwort von `ev_assistant/urlaub` (`kalender_termine`, siehe [Dienste](Services-DE#websocket-befehle)). Seit 0.99.88.

## Verhalten der automatischen evcc-Modus-Steuerung

### „Warum lädt mein Auto gerade?"

Zustand und Attribute des `evcc_mode_control`-Sensors prüfen:

- **Zustand `minpv`**: dieser Modus pausiert nie — er lädt durchgehend mit mindestens `wallbox_min_power_w`, PV hin oder her, weil `verfuegbare_kwh` unter dem komfortablen `target_kwh`-Puffer liegt. `verfuegbare_kwh` gegen `min_kwh`/`target_kwh` vergleichen, um den Grund zu sehen. Ist die PV gerade niedrig, kommt der Großteil der Leistung aus dem Netz — das ist für diese Stufe erwartet, kein Bug.
- **Zustand `now`**: `verfuegbare_kwh` liegt sogar unter `min_kwh` (morgiger Bedarf) — ein dringendes volles Netzladen.
- **Zustand `pv`, zieht aber trotzdem etwas Netzstrom**: das ist die [Echtzeit-Übersteuerung](Automatic-evcc-Mode-Control-DE#die-echtzeit-ebene-kleinen-überschuss-einfangen), die einen kleinen, echten Überschuss unterhalb der Mindestladeleistung auffängt — `pv_ueberschuss_w` und `pv_override_mischpreis_kwh` prüfen.

### „Es hat nachts aus dem Netz geladen, obwohl für heute reichlich PV vorhergesagt war"

Das waren tatsächlich zwei Produktionsvorfälle hintereinander — die ganze Geschichte steht im Abschnitt [PV-Überschuss-Anrechnung](Automatic-evcc-Mode-Control-DE#die-pv-überschuss-anrechnung). Sicherstellen, dass `pv_forecast_today_remaining_entity` tatsächlich konfiguriert ist; ohne sie kann die heutige PV nichts ausgleichen, und der Puffer stammt nur aus historischen Schnitten. Ist sie konfiguriert, `pv_ueberschuss_puffer_kwh` am `evcc_mode_control`-Sensor prüfen — es zeigt genau, wie viel Überschuss an diesem Morgen angerechnet wurde.

### „Der Mischpreis wirkt hoch, obwohl das Auto aus PV lädt"

Die `pv_override_mischpreis_kwh`/die Live-Skala „Wirtschaftlichkeit Netz-Zuschuss" wird aus dem **gesamten** Netzbezug des Hauses (`gridPower`) berechnet, nicht aus der Ladesession des Autos allein. Das Auto kann gerade bevorzugt Sonne bekommen, während der Rest des Hauses (Grundlast, ein ebenfalls ladender Heimspeicher) das gesamte Haus trotzdem in den Netto-Netzbezug drückt. Es ist eine Echtzeit-Momentaufnahme und schwankt mit Wolken und Hausverbrauch — ein kurzzeitig hoher Wert heißt nicht, dass das Auto aufgehört hat, Sonne zu nutzen.

### „Sollte ich die wirtschaftliche Kappung (Mindest-Solaranteil) setzen, und welchen Wert?"

Standardmäßig aus (jeder positive Überschuss unter `wallbox_min_power_w` wird bedingungslos durch Netzstrom ergänzt). Ein sinnvoller Startwert ist **50 %** — genau die Mitte zwischen Einspeisevergütung und Netzpreis. Darunter wäre mehr als die Hälfte des Zuschusses netzbasiert, zu eurem (meist deutlich höheren) Netzpreis. Es gibt keinen universell „richtigen" Wert — es ist ein Kompromiss zwischen „nie einen Tropfen Sonne verschenken" (0 %, aktuelles Standardverhalten) und „nur reines PV-Laden minimal anschieben" (hoher Anteil, nahe am Einspeisepreis). `pv_override_mischpreis_kwh` eine Weile ohne gesetzte Kappung beobachten, um ein Gefühl für die eigenen typischen Werte zu bekommen, bevor einer gewählt wird.

### „evccs eigene Oberfläche zeigt `smart` statt `pv`/`minpv` an — ist das ein Bug?"

Nein — evcc 0.316.0 hat `pv` in `smart` umbenannt und `minpv` durch ein separates Feld `alwaysCharge` (`on`/`once`/`off`) ersetzt. ev_assistant übersetzt transparent in beide Richtungen: es **schreibt** weiterhin `pv`/`minpv` (evcc bildet das automatisch ab) und **liest** `smart` + `alwaysCharge` zurück und übersetzt es für eigene Vergleiche und die Panel-Anzeige zurück zu `pv`/`minpv`. In ev_assistants eigenen Sensoren und im Panel seht ihr unabhängig von eurer evcc-Version immer nur `pv`/`minpv`/`now`.

### „Der Fahrzeug-eigene SoC-Sensor und evcc widersprechen sich"

Das ist fast immer eine Frage der Aktualität der Quelle, kein Bug in einem der beiden Systeme — prüft, ob die eigene Fahrzeug-Telemetrie-Verbindung (Cloud-API, OBD-Dongle, MQTT-Brücke) tatsächlich online ist und sich kürzlich gemeldet hat. Ein eingefrorener Wert auf einer Seite (z.B. eine WiCAN/MQTT-Brücke, die nach einem Netzwerk-Aussetzer offline gegangen ist) zeigt einen stehenden Wert, während die andere Seite live weiterläuft.

### „Speicher-Priorität ist aktiviert, aber `prioritySoc` scheint sich nicht zu ändern"

Prüfen, ob das Fahrzeug von evccs Ladepunkt tatsächlich als `connected` gemeldet wird — die Übersteuerung greift nur, solange angesteckt ist, und nur wenn `evcc_battery_priority_enabled` an ist. Sie stellt beim Abstecken die zuvor beobachtete eigene `prioritySoc` wieder her statt eines festen Werts — hattet ihr vor dem Aktivieren nie eine eigene gesetzt, prüft, ob `evcc_battery_priority_baseline_soc` in den gespeicherten Daten der Integration nicht auf einem unerwarteten Wert aus einer früheren Session hängen geblieben ist.

### „Mein Nutzungsprofil hat sich nach dem Update zurückgesetzt / sieht anders aus"

Zwei Änderungen sind hier relevant:

- **0.98.2**: das Fahrzeug-Nutzungsprofil fällt für einen Wochentag ohne Live-SoC-Daten nicht mehr auf das (ungenauere) Fahrtenbuch zurück — eine frische Installation braucht jetzt tatsächlich ~1-2 Wochen, um ein vollständiges Profil aufzubauen, ohne ungenaueren Fallback in der Zwischenzeit.
- **0.98.3**: sowohl Fahrzeug- als auch Hausprofil wechselten von einem Lebenszeit-Durchschnitt zu einem gleitenden Fenster der letzten 8 Beobachtungen je Wochentag. Bestehende Installationen wurden automatisch migriert (der alte Lebenszeit-Schnitt wurde ein einzelner Startwert, niemandes Profil ist also auf leer zurückgefallen) — aber das Profil passt sich jetzt innerhalb von Wochen an ein geändertes Verhalten an statt erst nach Jahren, was wie eine „andere" Zahl aussehen kann, obwohl nichts falsch ist.

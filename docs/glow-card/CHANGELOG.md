# Changelog der Glow-Karte

Alle Änderungen der Karte (`custom_components/ev_assistant/frontend/mg-car-dashboard.js`). Neue Einträge kommen oben dazu. Die Karte wird mit der Integration ausgeliefert; ihre Versionsnummer steht oben in der Datei (`VERSION`), die Version der Integration im CHANGELOG der Integration.

## Übernahme in dieses Repository

Die Karte entstand im Repository [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard) (Autor: **deepblue120**, dort die vollständige Geschichte bis v4.0.14) und wurde bis 1.1.3-beta.7 von dort in dieses Repository kopiert. Seit 1.1.3-beta.8 liegt sie hier und wird hier gepflegt, von **deepblue120** und weskona gemeinsam. Der automatische Abgleich entfällt. Beim Übernehmen war die Datei unverändert der Stand v4.0.14. Die Lizenz der Karte (MIT) steht in `custom_components/ev_assistant/frontend/LICENSE-glow-card.txt`, die der eingebetteten Schrift Outfit in `OFL-Outfit.txt`.

## [4.1.2]

- Das Ereignisprotokoll (Einstellungen) erscheint nur noch für Administratoren; ev_assistant liefert es nur noch an Administratoren.

## [4.1.1]

- Export (Backup, Fahrtenbuch-CSV, Ereignisprotokoll): die Karte nimmt den Inhalt aus der Antwort des Dienstes und speichert ihn selbst als Datei, statt einen Link auf `/local/` zu öffnen (dort lag eine ohne Anmeldung abrufbare Datei). Braucht ev_assistant ab 1.1.3-beta.11.
- Sicherung, Wiederherstellung und „Kennzahlen zurücksetzen“ erscheinen nur noch für Administratoren.

## [4.1.0]

- Einstellungen: neuer Block „Dashboard-Karte“ (nur für Administratoren). Mit „An“ lädt ev_assistant die Karte auf jeder Home-Assistant-Seite, sodass `type: custom:mg-car-dashboard` auf normalen Dashboards ohne Lovelace-Ressource funktioniert. Nutzt die WebSocket-Befehle `ev_assistant/settings_get` und `ev_assistant/settings_set`.

## [4.0.14]

Stand bei der Übernahme, siehe den Verlauf von glow-dashboard bis v4.0.14.

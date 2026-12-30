🇩🇪 Deutsch · [🇬🇧 English](Panel-Tour)

# Panel-Rundgang

EV Assistant registriert automatisch **ein Seitenleisten-Panel** — keine zusätzliche Einrichtung über die Integration hinaus. Der Seitenleisten-Eintrag **„EV Assistant"** (`/ev-assistant`, Icon `mdi:ev-station`) zeigt die **Glow-Karte** (`mg-car-dashboard`) aus [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard). Seit 0.99.76 ist es das **einzige** Panel; das frühere klassische Panel wurde entfernt (siehe [Was aus dem klassischen Panel wurde](#was-aus-dem-klassischen-panel-wurde)).

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/uebersicht.png" alt="Übersicht des Glow-Panels" width="100%">
</p>

Bei mehr als einem Fahrzeug (mehr als ein EV-Assistant-Integrations-Eintrag) öffnet ein Pfeil neben dem Fahrzeugnamen die Fahrzeugauswahl; jede Seite zeigt die Daten des gewählten Fahrzeugs. Bei einem einzigen Fahrzeug bleibt sie unauffällig.

Die Karte hat vier Seiten, umgeschaltet in der Leiste oben:

| Seite | Wofür |
|---|---|
| [Übersicht](#übersicht) | Das Fahrzeug jetzt: Ladestand, Reichweite, Status, Laden live, Verlauf, Lademanagement, Fahrtenbuch, Leasing/Nutzung. |
| [Profil & Analyse](#profil--analyse) | Deine Woche, was morgen gebraucht wird und längerfristige Auswertungen. |
| [Laden & Kosten](#laden--kosten) | Alle Ladungen eines gewählten Zeitraums mit Summen, Aufschlüsselung und Vergleich mit einem Verbrenner. |
| [Einstellungen](#einstellungen) | Wartung, Ladekarten, Urlaub, Fahrzeugbild, Datensicherung, Ereignisprotokoll. |

## Übersicht

- **Fahrzeug**: Name, Ladestand mit Balken und Reichweite, der Status (fährt / angesteckt / lädt), letzte Fahrt, letzte Ladung und Kennzahlen (Ø Verbrauch, Kilometerstand, Kosten im Jahr, Ersparnis gesamt).
- **Laden**: die laufende Ladung — bisher geladene kWh, Leistung, Strom je Phase, Dauer, Solaranteil (Ring), Aufteilung PV/Netz, Kosten und Preis. Ein Menü-Knopf daneben öffnet das Lademodus-Menü.
- **Verlauf**: Balken der geladenen Energie je Tag/Stunde (6 h, 24 h, 3 d, 7 d, 30 d), aufgeteilt in PV/Akku und Netz, mit der Ladestandskurve darüber.
- **Lademanagement** (braucht evcc, siehe [Automatische evcc-Modus-/SoC-Steuerung](Automatic-evcc-Mode-Control-DE)): der Modus — *Automatisch* (EV Assistant steuert evcc aus deinem Nutzungsprofil), *Manuell* (Smart · aus / 1x / immer oder Schnell), *Vollladen* (die wöchentliche Balancing-Ladung) — dazu das **Ladelimit**, der **Mindest-Solaranteil** der wirtschaftlichen Kappung, der **Puffer** (in km, wenn der Verbrauch bekannt ist, siehe [Puffer in km](Automatic-evcc-Mode-Control-DE#puffer-in-km)) und der **Ladeplan**: ein Ziel (in % oder km) und eine Zeit, direkt in der Karte gesetzt und gelöscht. Solange der Verbrauch bekannt ist, zeigt die Karte das Ladeziel mit „≈ km“ und darunter Mindestens / Ziel / Rest heute / PV fürs Auto (ohne bekannten Verbrauch bleibt es bei % bzw. kWh); bei aktivem sanften Nachladen zeigt sie zusätzlich dessen Zustand mit Grund und Zeiten.
- **Fahrtenbuch**: die letzten Fahrten; der Pfeil öffnet die vollständige Liste mit Bearbeiten, Löschen und manuellem Eintragen einer Fahrt. Seit 0.99.84 (Karte v4.0.8) hat der Bearbeiten-Dialog einen Schalter **„Sonderfahrt“**; Sonderfahrten tragen in der Liste ein goldenes Kennzeichen „Sonderfahrt“ (siehe `sonderfahrt` auf [Dienste](Services-DE)). Der Schalter erscheint nur, wenn ev_assistant den Dienst `sonderfahrt` anbietet. Beim Speichern ruft die Karte `edit_trip` und danach `sonderfahrt`, aber nur, wenn der Schalter geändert wurde.

  Schematische Skizze (kein Screenshot):

  ```
  Fahrt bearbeiten
  ┌──────────────────────────────────────┐
  │ Start-Ort   [ Zuhause            ]   │
  │ End-Ort     [ Arbeit             ]   │
  │ km          [ 43                 ]   │
  │ …                                    │
  │ Sonderfahrt                  ( ●  )  │  ← neu (nur wenn Dienst vorhanden)
  │                                      │
  │        [ Abbrechen ]  [ Speichern ]  │
  └──────────────────────────────────────┘
  Fahrtenbuch-Liste:  Di 17.11.  Zuhause → Arbeit  43 km  [Sonderfahrt]
  ```
- **Leasing / Nutzung**: mit Leasing-Vertrag das Kilometerbudget (noch erlaubte Kilometer, verbleibendes Tagesbudget, eine Markierung, wo laut linearem Plan heute der Stand sein sollte); sonst die Nutzungswerte. Ohne Vertrag bleibt der Leasing-Teil ausgeblendet (siehe `leasing_km_vor_ruecklauf` auf [Sensoren & Entitäten](Sensors-and-Entities-DE)).

**Offene Ladungen und Fahrten.** Wartet eine Ladung oder Fahrt auf Bestätigung, weist die Karte darauf hin, und ein Dialog lässt dich sie bestätigen (mit den echten kWh/dem echten Preis vom Beleg, Ladekarte und Anbieter) oder verwerfen. „Alle Ladungen" listet jede Ladung; dort lassen sie sich später bearbeiten oder löschen.

## Profil & Analyse

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/profil-analyse.png" alt="Profil & Analyse" width="100%">
</p>

- **Deine Woche**: je Wochentag das durchschnittliche Fahren (Reichweite in km, kWh im Tooltip), der Hausverbrauch, die Stunden, die das Fahrzeug typischerweise angesteckt ist, und die typische **Abfahrt** am Morgen (`HH:MM`; `n/4`, solange weniger als 4 gültige Messungen vorliegen; `?` bei uneinheitlichen Zeiten (an so einem Wochentag zeigt die Karte neben dem Fragezeichen die früheste gemessene Abfahrt, seit Glow-Karte v4.0.5); `–` ohne Messung; wurden frühere Messungen als Ausreißer verworfen, steht an diesem Wochentag ein Hinweis mit der frühesten Messung). Morgen und heute sind hervorgehoben. Siehe [Nutzungsprofil im Detail](Usage-Profile-Deep-Dive-DE) und die Sensoren `usage_profile`, `house_usage_profile`, `plug_window`, `morning_departure` auf [Sensoren & Entitäten](Sensors-and-Entities-DE). Das Fahrzeugprofil braucht mindestens 7 Tage Fahrtenbuch, bis etwas erscheint; das Hausprofil füllt sich Tag für Tag, ein nie beobachteter Wochentag bleibt leer statt 0 zu zeigen.
- **Morgen**: eine Empfehlung in Klartext („Laden kann warten"), was verfügbar ist, was morgen gebraucht wird, der Puffer, wie viel vom prognostizierten PV-Ertrag für das Auto übrig bleibt (braucht `pv_forecast_entity`, siehe [Konfiguration](Configuration-DE); seit 0.99.79 rechnet die Empfehlung genau mit dieser PV, die dem Auto bleibt (Prognose minus erwarteter Hausverbrauch), nicht mit der rohen Prognose, und stimmt damit mit der Ladesteuerung überein) und wie lange die Energie laut Profil reicht.
- **Analyse** (Kachel antippen für Details): Batteriekapazität und Vollzyklen, Verbrauch nach Außentemperatur (braucht `outside_temp_entity`; seit 1.1.1, Karte v4.0.14, mit Glow v4.0.13: unter jedem Balken die Zahl der Fahrten und die Kilometer, z. B. „14 Fahrten“ und darunter „212 km“, bei einer Fahrt „1 Fahrt“; Bänder mit weniger als 3 Fahrten erscheinen grau statt mit einem Verbrauchswert, mit Hinweis „Noch zu wenige Fahrten (mind. 3) für einen Durchschnitt“, so sieht man, dass dort schon Daten gesammelt werden; eine gestrichelte Linie zeigt den Durchschnitt über alle Temperaturen, „Ø x kWh/100 km“, nach km gewichtet über die Bänder mit Wert, sonst der Ø-Verbrauch von EV Assistant; braucht EV Assistant ab 1.1.0 wegen des Attributs `fahrten_nach_temperatur`, ohne bleibt die Karte wie bisher; Vorschlag von @deepblue120, #121), Kosten je 100 km, Autarkie (der Dialog zeigt den PV-Anteil deines Heimladens und dessen Ersparnis), die Ladeorte (Heim gegen Fremd, mit AC/DC-Aufteilung), Schnellladen und der Top-Anbieter (`charging_location_breakdown`).
- **Netz-Zuschuss**: die [wirtschaftliche Kappung](Automatic-evcc-Mode-Control-DE) als Skala von der Einspeisevergütung bis zum Netzpreis, mit dem aktuellen Mischpreis und der Schwelle — sichtbar, sobald evcc Live-Tarife meldet.

## Laden & Kosten

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/laden-kosten.png" alt="Laden & Kosten" width="100%">
</p>

- **Zeitraum**: Tag, Woche, Monat, Jahr oder Gesamt, mit Vor/Zurück-Navigation.
- **Geladen**: Balken je Tag nach Quelle (Heim PV, Heim Netz, Fremd AC, Fremd DC) sowie Energie, Kosten, Ø Preis, Strecke, Verbrauch und EUR/100 km — jeweils im Vergleich zum Vorzeitraum.
- **Aufschlüsselung**: kWh, Kosten und Preis je Quelle, inklusive Ladekarten-Gebühren. Heim-PV wird mit der Einspeisevergütung bewertet, der Rest der Heimkosten zählt als Netz.
- **Ladungen im Zeitraum**: sortierbar nach Datum, Menge oder Kosten; antippen öffnet die Ladung. Heimladen ohne evcc (generische Wallbox-Methode) wird seit 1.1.3 ebenfalls aufgeführt; Sitzungen, die nach dem Update beginnen, zeigen auch Startzeit, Dauer und SoC bei Start und Ende (frühere nur die Endzeit).
- **Vergleich Verbrenner**: Ersparnis im Zeitraum und seit Einrichtung, EUR/100 km gegen den Verbrenner, eingesparte Liter und CO₂ (aus den Einstellungen des Vergleichs, siehe [Konfiguration](Configuration-DE)).

## Einstellungen

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/einstellungen.png" alt="Einstellungen und Wartung" width="100%">
</p>

- **Wartung**: wiederkehrende Punkte (HU/TÜV, Inspektion, Reifenwechsel oder frei benannt) mit Status (OK / bald fällig / überfällig), dem zuerst fälligen Kriterium, dem letzten Service und optionalen Kosten; als erledigt markieren, bearbeiten, löschen. Siehe den Sensor `wartung_faellig` und die `*_maintenance`-Dienste auf [Dienste](Services-DE).
- **Ladekarten**: Abo-Karten von Fremdlade-Anbietern mit monatlicher Gebühr, Startdatum und optionalem Enddatum, Preisstufen (z. B. wenn ein reduzierter Einführungspreis endet) und den aufgelaufenen Kosten. Eine Karte ist *womit du bezahlt hast*; das Feld **Anbieter** einer Ladung ist *wo du geladen hast*, und eine Ladung kann eines, beides oder keines haben (siehe `anbieter` bei `charging_location_breakdown`).
- **Urlaub**: startet einen Urlaub (auch rückwirkend), damit die Tage nicht ins Nutzungsprofil zählen und die evcc-Steuerung pausiert (`urlaub_entity`, siehe [Konfiguration](Configuration-DE)).

  **Urlaubskalender** (seit 0.99.85, Karte v4.0.8): eine Kachel unter der Urlaubskarte, nur sichtbar, wenn ev_assistant `set_urlaub_zeitraum` anbietet. Monatsansicht, Wochenstart Montag, Blättern in Vergangenheit und Zukunft; gesetzte Urlaubstage sind markiert, heute ist umrandet. Erst den Starttag antippen, dann den Endtag; zweimal derselbe Tag setzt einen einzelnen Tag. Ob Tage gesetzt oder entfernt werden, hängt vom Starttag ab (liegt er schon in einem Urlaubszeitraum, wird entfernt). Beim Entfernen von Tagen bis einschließlich heute fragt die Karte nach und warnt, dass bereits entfernte Verbrauchswerte nicht zurückkommen. Darunter eine Liste der aktuellen und kommenden Zeiträume mit je einem Entfernen-Knopf. Ist der Urlaubsschalter an, erscheint ein Hinweis. Seit 0.99.90 (Karte v4.0.9) zeigt der Kalender zusätzlich die Termine des Urlaubs-Kalenders (`urlaub_kalender_entity`, seit 0.99.88): **nur lesbar**, gestreift, mit der Uhrzeit bei Teiltagen; in der Liste haben sie keinen Entfernen-Knopf, und die Legende unterscheidet „von Hand“ und „aus Kalender (nur Anzeige)“. Die Karte fragt beim Öffnen der Einstellungen neu ab. Seit 0.99.92 ist die Karte v4.0.11 (nur Sync). Nach `urlaub_seit` meldet die Karte weiterhin nur „Urlaub rückwirkend angewendet“; neu ist die Benachrichtigung in Home Assistant mit den Tagen (0.99.87, siehe `urlaub_rueckgaengig` auf [Dienste](Services-DE)).

  Schematische Skizze (kein Screenshot):

  ```
  Einstellungen › Urlaub
  ┌──────────────────────────────────────┐
  │  ‹   Dezember 2026   ›               │
  │  Mo  Di  Mi  Do  Fr  Sa  So          │
  │  .   1   2   3   4   5   6           │
  │  7   8   9  10  11  12  13           │
  │ 14  15  16  17  18  19  20           │
  │ 21  22  23 [24][25][26][27]          │  ← gesetzte Urlaubstage
  │[28][29][30][31]  .   .   .           │
  │                                      │
  │  Zeiträume                           │
  │  24.12.2026 – 31.12.2026 [Entfernen] │
  └──────────────────────────────────────┘
  Tippen: Starttag, dann Endtag. Derselbe Tag zweimal = ein einzelner Tag.
  ```

  Schematische Skizze (kein Screenshot), von Hand gesetzte Urlaubstage und Termine aus dem Urlaubs-Kalender:

  ```
  Einstellungen › Urlaub                 ‹  Dezember 2026  ›
   Mo  Di  Mi  Do  Fr  Sa  So
   …  22  23 [24][25][26][27]      [..] = von Hand gesetzt (voll)
  [28]{29}{30}{31}  .   .   .       {..} = aus Kalender (gestreift)
        ab 14:00                     „ab 14:00“ = Teiltag, nur Zeit ab Startzeit zählt
   ■ von Hand   ▨ aus Kalender (nur Anzeige)
   Aktuelle und kommende Zeiträume
    24.12.2026 – 28.12.2026            [Entfernen]
    29.12.2026 14:00 – 31.12.2026   ▨ aus Kalender
  ```
- **Fahrzeugbild**: ein optionales Bild hochladen (JPEG/PNG/WebP, bis 10 MB); Metadaten wie GPS werden entfernt. Das Bild läuft über den Standard-Upload von Home Assistant und die Dienste `set_vehicle_image` / `clear_vehicle_image` (siehe [Dienste](Services-DE); der Vertrag für externe Karten steht auf [Sensoren und Entitäten](Sensors-and-Entities-DE#fahrzeugbild-für-externe-karten)).
- **Daten**: *Backup* (nur für Administratoren) lädt den kompletten persistenten Datenstand (Fahrtenbuch, Ladehistorie, Ladekarten, Wartungsplan, alle „seit Einrichtung"-Anker, Ereignisprotokoll — nie die Konfiguration) als JSON-Datei; *Wiederherstellen* liest eine solche Datei zurück und ersetzt alles (vorher wird automatisch ein Sicherheits-Backup erstellt, danach lädt die Integration neu, siehe `export_backup` / `restore_backup` auf [Dienste](Services-DE)). Das **Fahrtenbuch** lässt sich als CSV/JSON exportieren und importieren. Die **Kennzahlen seit Einrichtung** lassen sich zurücksetzen oder von Hand korrigieren, falls schlechte Sensordaten sie verfälscht haben (nicht umkehrbar, siehe `reset_lifetime_kpis`).
- **Ereignisprotokoll**: die letzten ca. 14 Tage des persistenten Ereignisprotokolls (Moduswechsel, erkannte/bestätigte/verworfene Ladungen und Fahrten, Repair-Issue-Übergänge) als Live-Ansicht und als Download für Fehlerberichte (siehe `export_event_log` auf [Dienste](Services-DE)). Seit 1.1.3 nur für Administratoren; andere Benutzer sehen diesen Block nicht.
- **Dashboard-Karte** (nur für Administratoren, seit 1.1.3): siehe unten.

## Dashboard-Karte und wer was sieht

Das Panel ist die Glow-Karte, die jetzt in diesem Repository liegt (Autor: [deepblue120](https://github.com/deepblue120), der sie hier gemeinsam mit weskona pflegt; die Geschichte bis v4.0.14 bleibt in `glow-dashboard`). Unter *Einstellungen → Dashboard-Karte* kann ein Administrator die Karte **einschalten**: EV Assistant lädt sie dann auf jeder Home-Assistant-Seite, sodass `type: custom:mg-car-dashboard` auf normalen Dashboards ohne Lovelace-Ressource funktioniert (mit `car: {ev_assistant_entry: <Config-Entry-ID>}` oder den Karten-Optionen, wie in den Einstellungen der Karte). Der Schalter ist **standardmäßig aus** und gilt für die ganze Instanz; das Ausschalten wirkt ab dem nächsten Laden der Seite. Wer die Karte schon als Ressource aus `glow-dashboard`, HACS oder `/config/www` lädt, lässt den Schalter aus oder entfernt diese Ressource (zwei Kopien schaden nicht, die zuerst geladene gilt). Die Einstellung liegt in `.storage/ev_assistant.settings`.

**Wer was sieht:** Jeder angemeldete Home-Assistant-Benutzer kann das Panel bedienen, daher sieht jeder darin das Fahrtenbuch (mit Start- und Zielorten) und die Ladehistorie. Nur für Administratoren: Sicherung, Wiederherstellung, Zurücksetzen der Kennzahlen, das Ereignisprotokoll und der Schalter der Dashboard-Karte (die Dienste `export_backup`, `restore_backup`, `reset_lifetime_kpis`, `export_event_log` und der Ereignisprotokoll-Befehl verweigern andere Benutzer; Automationen und Skripte ohne Benutzer funktionieren weiter). Exporte werden nie nach `/config/www` geschrieben, weil Home Assistant diesen Ordner ohne Anmeldung ausliefert; das Panel speichert sie über die angemeldete Verbindung.

## Was aus dem klassischen Panel wurde

Das klassische Panel „EV Assistant (klassisch)" wurde in **0.99.76** entfernt (Issue #12). Wohin seine Tabs gewandert sind:

| Früherer Tab | Jetzt |
|---|---|
| Übersicht (Beta) | Übersicht |
| Fahrzeug (Heim-/Fremdladen, Fahrtenbuch) | Übersicht (Fahrtenbuch, Ladehistorie) und Laden & Kosten |
| Nutzungsprofil | Profil & Analyse |
| Analyse | Profil & Analyse und Laden & Kosten |
| Leasing | Leasing-Kachel auf der Übersicht |
| Ladekarten, Wartung | Einstellungen |
| Einstellungen | Einstellungen |

Ersatzlos entfallen sind die Möglichkeiten, **Tabs auszublenden** und die **Karten umzusortieren** (die Dienste `set_hidden_tabs` und `set_panel_layout` wurden entfernt; Automationen, die sie aufrufen, müssen diese Aufrufe loswerden). Drei Anzeigen des klassischen Panels sind mit der Glow-Karte v4.0.4 (EV Assistant 0.99.77) zurückgekehrt: die Reichweite in km an der Ladesteuerung (Ziel sowie Mindestens / Ziel / Rest heute / PV fürs Auto), Zustand und Grund des [sanften Nachladens](Automatic-evcc-Mode-Control-DE#sanftes-nachladen) und ein Hinweis an der typischen Morgen-Abfahrt, wenn frühere Messungen als Ausreißer verworfen wurden.

## Technische Details

- **Konfiguration**: das Panel reicht seine Konfiguration (Fahrzeugauswahl, Entitäten, Config-Entry, evcc-Fahrzeugname) an die Karte weiter, zusammen mit `api_version` (derzeit `1`). Die Karte vergleicht sie mit der Version, die sie erwartet, und warnt bei Abweichung.
- **Sprache**: die Karte folgt der Home-Assistant-Benutzersprache (`hass.locale.language`): `en…` zeigt Englisch, alles andere Deutsch. Zahlen und Datumsformate folgen deiner HA-Ländereinstellung.
- **Schrift**: die Karte bringt ihre Schrift („Outfit") mit; sie fragt Google Fonts nicht an und sieht auch ohne Internet gleich aus.
- **Kopie der Karte**: die Integration liefert die Kartendatei mit. Die Version steht in `frontend/GLOW_VERSION`; die Datei wird aus glow-dashboard synchronisiert und in diesem Repository nie von Hand bearbeitet (siehe [Architektur & Mitwirken](Architecture-and-Contributing-DE)). Die Karte funktioniert auch eigenständig als Lovelace-Karte aus glow-dashboard.
- **Wenn es nicht erscheint**: im Home-Assistant-Log steht „EV Assistant Panel konnte nicht registriert werden" (eine Warnung mit Grund). Nach einem Update die Seite hart neu laden (Strg+Umschalt+R) oder die Companion-App neu starten; das Panel hängt der URL einen Cache-Schlüssel aus der Änderungszeit der Kartendatei an.

_Demodaten aus dem Glow-Karten-Projekt; einige Screenshots zeigen die deutsche Oberfläche._

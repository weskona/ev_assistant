[🇬🇧 English](Usage-Profile-Deep-Dive) · 🇩🇪 Deutsch

# Nutzungsprofil & Recency-Weighting — Tiefer Einblick

Wie ev_assistant den typischen Tagesbedarf des Fahrzeugs (und optional des Hauses) lernt, und warum er sich jetzt innerhalb von Wochen statt Jahren anpasst. Die Sensor-Referenz steht auf [Sensoren & Entitäten](Sensors-and-Entities-DE#nutzungsprofil); diese Seite erklärt das Modell dahinter.

## Zwei Quellen, ein Zweck

- **`usage_profile()`** — aus dem Fahrtenbuch abgeleitet (`verbrauch_kwh` je Fahrt, oder `km × vehicle_avg_consumption` als Schätzung). Das zeigen die Karte „Deine Woche" auf der Seite Profil & Analyse des Panels und die Sensoren `usage_profile`/`usage_profile_tomorrow` — eine einfache, rein fahrtbasierte Sicht.
- **`vehicle_discharge_usage_profile()`** — aus einem **Live-SoC-Ratchet**, der den *gesamten* Netto-Verbrauch des Fahrzeugs (Fahren **und** Standby-Verbrauch, z.B. Klimatisierung im Stand) fortlaufend aus jedem SoC-Messwert verfolgt. Das ist das Profil, das tatsächlich die [automatische evcc-Modus-Steuerung](Automatic-evcc-Mode-Control-DE) speist — reine Fahrtwerte würden Standby-Verbrauch und kurze Fahrten übersehen, deren SoC-Abfall erst später, im Stand zwischen den Fahrten, gemeldet wird.

Bis zum 24.09.2026 fiel das Steuerungs-Profil für jeden Wochentag, den der Live-Tracker noch nicht beobachtet hatte (hauptsächlich die ersten 1-2 Wochen nach Einrichtung), auf den Fahrtenbuch-Wert zurück. Dieser Fallback wurde komplett entfernt (0.98.2) statt repariert, weil er Urlaubstage nicht ausschloss wie der Live-Tracker es tut, und dafür eine eigene Urlaubs-Korrekturlogik gebraucht hätte — eine frische Installation behandelt einen noch nicht beobachteten Wochentag jetzt einfach als 0 kWh Bedarf, bis der Tracker aufgeholt hat, was etwa zwei Wochen dauert.

## Das gleitende Fenster (0.98.3)

Sowohl das Fahrzeug- als auch das optionale Hausprofil waren früher ein Lebenszeit-Durchschnitt: `Gesamt-kWh ÷ Anzahl beobachteter Tage` seit Einrichtung. Das passt sich extrem langsam an — ein tatsächlich geändertes Nutzungsverhalten (neuer Arbeitsweg, ein Jahreszeitwechsel) bewegt einen Mehrjahres-Schnitt kaum.

Das Datenmodell ist jetzt ein **gleitendes Fenster der letzten `USAGE_PROFILE_WINDOW_DAYS` (8) beobachteten Kalendertage je Wochentag**:

```
{"0": [{"date": "2026-09-01", "kwh": 5.2}, {"date": "2026-09-08", "kwh": 6.1}, ...],
 "1": [...], ..., "6": [...]}
```

Der überall angezeigte Durchschnitt (`usage_profile`, die Puffer-Berechnung von `evcc_mode_control` usw.) ist einfach der Mittelwert dessen, was gerade in der Liste dieses Wochentags steht — die Liste selbst ist Summe UND Nenner zugleich, was auch die Urlaubskorrektur unten trivial macht. Ein noch nicht beobachteter Tag fehlt einfach in seiner Liste (statt als 0 kWh angenommen zu werden), und sobald das Fenster 8 Einträge für einen Wochentag hat, verdrängt ein neunter den ältesten — genau diese Verdrängung IST die Recency-Gewichtung, nichts Exotischeres als „die letzten N behalten".

**Konkret**: ändert sich euer Arbeitsweg und kommen ab sofort jeden Dienstag 5 kWh dazu, spiegelt das gleitende Fenster den neuen Normalzustand nach 8 Dienstagen (etwa zwei Monate) vollständig wider. Ein Lebenszeit-Schnitt über zwei Jahre Historie hätte sich bis dahin kaum bewegt.

### Nächtlicher Rollover füllt die Nullen auf

Ein Tag, an dem das Fahrzeug wirklich nicht genutzt wurde, muss trotzdem als „0 kWh beobachtet" für diesen Wochentag zählen, sonst würde der Schnitt nach oben verzerrt, weil nur Tage mit echtem Verbrauch je erfasst würden. Ein nächtlicher Rollover-Hook (`_update_vehicle_discharge_profile()`) geht jeden Kalendertag seit dem letzten Rollover durch und legt einen Null-kWh-Fenster-Eintrag für jeden Tag an, der noch keine echte Buchung hat — `append_recent_weekday_day(..., kwh=0.0, ...)` addiert nur, ist also ein No-op, falls für dieses Datum schon eine echte Buchung existiert, keine Doppelzählung.

### Urlaubs-Ausschluss

Ein korrekt als Urlaub ausgeschlossener Tag (`urlaub_entity` aktiv) bekommt gar keinen Fenster-Eintrag — er zählt nicht als „0-kWh-Tag", was den Schnitt sonst nach unten ziehen würde. Wurde der Urlaubsschalter erst NACH Abfahrt umgelegt (ein dokumentierter Produktionsvorfall), entfernt der Service `urlaub_seit` diesen Tages-Eintrag rückwirkend aus dem Fenster. Weil das gleitende Fenster einen aufsummierten Eintrag pro Kalendertag speichert statt eines Logs einzelner Ereignisse, wirkt diese Korrektur kalendertag-genau — sie entfernt den ganzen Tag, nicht nur den Anteil nach dem exakten Umschalt-Zeitpunkt. In der Praxis ist das ohnehin der relevante Fall („ich habe vergessen, den Urlaubsmodus vor der Abfahrt heute Morgen umzulegen").

### Ausreißer-Dämpfung (unverändert, unabhängig)

`clamp_weekday_contribution()` deckelt, wie stark der Beitrag eines einzelnen Tages den aktuellen Fenster-Schnitt verschieben darf, bevor er addiert wird — das ist unabhängig vom Fenster-Mechanismus selbst und wirkt genau wie zuvor, nur gegen den aktuellen Fenster-Schnitt statt einen Lebenszeit-Schnitt.

## Typische Morgen-Abfahrt (0.99.48)

Seit 0.99.53 ist die früheste Abfahrt (`frueh_roh`) die Frist für das [sanfte Nachladen](Automatic-evcc-Mode-Control-DE#sanftes-nachladen) (seit 1.1.3 setzt ein einzelner früher Ausreißer sie nicht mehr: ab 10 gültigen Messungen bleiben die frühesten 10 % der Messungen — eine von 10 bis 19 — außen vor, wenn es frühe Ausreißer sind; zwei oder mehr frühe Tage oder weniger als 10 Messungen zählen wie bisher); seit 0.99.61 geht eine optionale Entität oder ein Kalender vor, und die Rückfallzeit lässt sich je Wochentag setzen oder ausschalten (siehe [Automatische evcc-Modus-Steuerung](Automatic-evcc-Mode-Control-DE#sanftes-nachladen)). Mit Ladeplänen ist nichts davon verbunden. Das Steckerprofil (`plug_window`) leitet zusätzlich die **typische Morgen-Abfahrt (Abstecken) je Wochentag** ab, und zwar nur für DIESES Fahrzeug (evcc `vehicleName`; ein anderes Fahrzeug am selben Ladepunkt gilt als abgesteckt).

- **Erfassung:** Eine Flanke „abgesteckt“ legt einen Kandidaten an (Zeit = Beginn des Abgesteckt-Zustands, Genauigkeit ±15 s Poll). Bestätigt wird er erst, wenn das Fahrzeug 10 Minuten durchgehend abgesteckt blieb; Wiederanstecken davor verwirft ihn. **Seit 0.99.61 wird der ganze Tag gemessen** (vorher nur die erste Abfahrt zwischen 04:00 und 12:00, Mittags-, Spät- und Nachtschicht lieferten also nie eine Messung). Alle bestätigten Abfahrten eines Kalendertags werden gespeichert (bis zu 6), `erste_abfahrt` bleibt die erste, und die **2. und 3. Abfahrt jedes Wochentags bekommen eine eigene Statistik** (`folge`), damit die Frist die nächste Abfahrt ab jetzt sein kann (mittags zu Hause, um 12:30 wieder los). Eine Abfahrt kurz vor Mitternacht, die erst nach Mitternacht bestätigt wird, geht in den Tag, an dem sie stattfand. Nächte ohne Anstecken und Tage ganz ohne Abstecken liefern **keine Messung** (nicht 0).
- **Unsichere Zeiten:** Ist beim Erkennen der Flanke die Lücke zum vorigen erfolgreichen evcc-Poll größer als 3 Poll-Intervalle (evcc nicht erreichbar, HA-Neustart), wird der Eintrag mit `abfahrt_unsicher` markiert. Er bleibt in den Rohdaten, geht aber nicht in die Statistik.
- **Urlaub:** Das Urlaub-Flag (`urlaub`) wird am Tageseintrag eingefroren; der Service `urlaub_seit` markiert Steckeinträge rückwirkend (es wird nichts gelöscht). Markierte Tage zählen nicht.
- **Statistik je Wochentag** (Minuten seit Mitternacht; Uhrzeiten werden nie gemittelt): Median und MAD; Ausreißer ist `|t − Median| > max(3 × MAD, 45 Min)`; **typisch** = Median der Nicht-Ausreißer; **frühestens** = frühester Nicht-Ausreißer (ab 10 Werten das 10. Perzentil); **Konfidenz** = Anteil der Messungen innerhalb von 45 Minuten um den Median — unter 0,6 gilt der Wochentag als „uneinheitlich“ (keine Zeit), unter 4 gültigen Messungen als „noch nicht belastbar“ (keine Zeit). **Seit 0.99.49 eine zweite, getrennte Regel:** Sind mehr als 25 % der gültigen Messungen Ausreißer (`PLUG_DEPARTURE_MAX_OUTLIER_SHARE`), gilt der Wochentag ebenfalls als „uneinheitlich“. Beispiel: 5 × 07:00 + 3 × 05:30 hat Konfidenz 0,625 (wäre „ok“ gewesen), aber einen Ausreißeranteil von 0,375 — das Auto fuhr an 3 von 8 Tagen früh, also gibt es keine typische Zeit. Die beiden Regeln bleiben bewusst getrennt: Bei einem MAD bis 15 Minuten ist der Ausreißeranteil gleich 1 − Konfidenz, bei größerem MAD nur noch kleiner; ein Zusammenlegen würde auch breit streuende Wochentage ohne Ausreißer verwerfen. **`frueh_roh` (0.99.49):** der früheste gültige Wert INKLUSIVE Ausreißer (ab 4 gültigen Messungen, auch bei „uneinheitlich“), dazu `n_ausreisser_frueh` (Ausreißer früher als der Median). `frueh` blendet Ausreißer aus und dient nur der Anzeige der typischen Zeit — **für eine spätere Ladeplanung gilt `frueh_roh`, nicht `frueh`.** Die Rohdaten bleiben erhalten, Ausreißer werden nur gezählt.
- **Fenster:** 12 Einträge je Wochentag für das Steckerprofil (`PLUG_WINDOW_ENTRIES`), unabhängig von den 8 der Nutzungsprofile. Die durchschnittliche Steckdauer wird wie bisher berechnet, jetzt über bis zu 12 Einträge. Einträge von vor 0.99.48 bleiben gültig, liefern aber keine Abfahrtsmessung.

**Rückfüllung (0.99.61):** Der Service `rebuild_departure_profile` ([Services](Services-DE)) baut die Abfahrten aus dem Fahrtenbuch nach: Eine Fahrt, die am Heim-Ort startet, beginnt wenige Minuten nach dem Abstecken (gegen die Wallbox geprüft: ±2 Minuten). Übersprungen werden Tage mit gemessener Abfahrt, heute, Urlaubstage und verspätet erfasste Fahrten (mehr als 30 Minuten nach ihrem Ende, z. B. nach einem Odometer-Ausfall); Abfahrten unter 45 Minuten Abstand zählen als eine. Solche Tage sind mit `quelle: fahrtenbuch` markiert und zählen nicht in die durchschnittliche Steckdauer. Der Recorder (7 Tage) und evccs `/api/sessions` (`finished` ist das Ladeende, nicht das Abstecken) taugen dafür nicht.

Grenzen: Bis eine Zeit erscheint, braucht es etwa 4 gültige Messungen je Wochentag (und je Abfahrtsnummer), sofern man nicht aus dem Fahrtenbuch auffüllt; das alte `letzter_disconnect` wird bei jeder Flanke überschrieben und ist keine Abfahrt. Abstecken ist nicht exakt die Abfahrtszeit. Der Sensor heißt `morning_departure` ([Sensoren & Entitäten](Sensors-and-Entities-DE)), die Anzeige ist der Abschnitt „Typische Abfahrt“ in der Karte Steckerprofil ([Panel-Tour](Panel-Tour-DE)).

## Migration

Bestehende Installationen wurden bei der Einführung nicht auf leer zurückgesetzt. Eine einmalige, idempotente Migration wandelt die alte Lebenszeit-Summe/-Zähler je Wochentag in einen einzelnen synthetischen Fenster-Eintrag um (datiert auf „gestern", damit er als Erstes verdrängt wird, sobald echte Daten hereinkommen) — der bisherige Schnitt bleibt als Tag 1 des neuen Fensters erhalten, statt zu verschwinden.

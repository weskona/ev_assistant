[🇬🇧 English](Automatic-evcc-Mode-Control) · 🇩🇪 Deutsch

# Automatische evcc-Modus-Steuerung — Tiefer Einblick

Diese Seite ist die vollständige Erklärung dessen, was `evcc_mode_control_enabled` tut, Schritt für Schritt mit durchgerechneten Beispielen — die [Konfiguration](Configuration-DE)-Seite und die Einträge `evcc_mode_control`/`evcc_charge_plan` auf [Sensoren & Entitäten](Sensors-and-Entities-DE) decken nur die Kurzreferenz ab. Diese Seite erklärt, *warum* an einem bestimmten Tag ein bestimmter Modus gewählt wurde.

> **Bildhafter Rundgang:** [Ladesteuerung: ein Tag in Diagrammen](Charge-Control-Day-Walkthrough-DE) zeigt dieselbe Logik als Zeitleisten.

## Die Tages-Basis-Entscheidung

`engine.determine_evcc_mode(available_kwh, min_kwh, target_kwh)` ist ein reiner Vergleich:

- `available_kwh >= target_kwh` → **`pv`** — der Akku deckt bereits den Rest von heute plus den typischen Bedarf von morgen, reine Solarladung, keine Eile.
- `available_kwh < min(min_kwh, target_kwh)` → **`now`** — das ist nicht der Fall, erzwingt volles Netzladen.

`available_kwh` ist einfach aktueller SoC × nutzbare Akkukapazität.

Das war früher eine dreistufige Entscheidung mit einer eigenen `minpv`-Zwischenstufe, gesteuert über einen rollierenden 1-2-Tage-Puffer (Vergleich gegen morgen UND übermorgen). Ein Produktionsvorfall zeigte, warum das problematisch war: es erzwang vorsorgliches nächtliches Netzladen für einen Fehlbetrag, der ausschließlich gegen die Übermorgen-Prognose bestand, obwohl der Bedarf von morgen selbst schon gedeckt war — und diese zweite Prognose wird ohnehin mit frischeren, genaueren Daten neu bewertet, sobald der Tag wirklich ansteht, wodurch die frühe Reaktion meist verschwendeter Netzstrom war. Das Puffer-Fenster (`EVCC_MODE_TARGET_DAYS`) wurde von 2 auf 1 reduziert, wodurch `min_kwh` und `target_kwh` genau dasselbe Ein-Tages-Fenster abdecken und zusammenfallen — die Entscheidung reduziert sich auf die zweiwertige Wahl oben. `minpv` als Modus, der an evcc geschrieben wird, gibt es weiterhin — nur eben aus anderer Quelle: der Echtzeit-PV-Überschuss-Übersteuerung unten, der wöchentlichen Vollladung, oder einem aktiven [Ladeplan](#ladeplan).

## Den Bedarf aufbauen: `min_kwh` / `target_kwh`

Beide werden aus demselben Wochentags-Nutzungsprofil gebildet (ein recency-gewichtetes gleitendes Fenster über die letzten 8 beobachteten Tage je Wochentag, aus dem Live-SoC-Ratchet — siehe [Sensoren & Entitäten](Sensors-and-Entities-DE)):

```
roh        = rest_heute + profil[morgen]   # profil[morgen] nur am Abend, siehe unten
min_kwh    = roh + puffer_km * verbrauch / 100
target_kwh = roh + puffer_km * verbrauch / 100   # identisch zu min_kwh, siehe oben
```

(Seit 0.99.52 ist der Puffer ein fester km-Zuschlag, siehe [Puffer in km](#puffer-in-km); vorher `roh * (1 + puffer_pct / 100)`.)

**Der Bedarf von morgen zählt erst am Abend (seit 0.99.83).** `profil[morgen]` gehört nur dann zum Soll, wenn die Sonne unter dem Horizont steht **und** es nicht vor 12:00 Uhr ist (ohne bekannten Sonnenstand: ab 18:00 Uhr). Tagsüber und nach Mitternacht zählt nur `rest_heute` plus Puffer, das Auto lädt also nicht mehr gleich nach Mitternacht aus dem Netz für den nächsten Tag (z. B. Sonntag 00:43 für Montag). Um Mitternacht bleibt das Soll stetig: Der Rest des neuen Tages ersetzt das „morgen“ vom Vorabend.

`rest_heute` ist der heutige Rest-Eigenbedarf — der Wochentags-Schnitt, proportional zum bereits vergangenen Tagesanteil heruntergerechnet (`remaining_today_kwh()`), minus dem heute schon Verbrauchten (die „heute verbraucht“-Basis von Fahrzeug und Haus wird seit 0.99.66 um 00:00:03 zurückgesetzt; vorher um 00:05, bis dahin war der Bedarf fünf Minuten zu niedrig und sprang dann), minus dem heute noch prognostizierten PV-Überschuss (`pv_forecast_today_remaining_entity`, netto nach dem Rest-Eigenbedarf des Hauses, falls `home_consumption_entity` konfiguriert ist).

### Die PV-Überschuss-Anrechnung

Das ist der Teil, der uns in der Produktion überrascht hat, damals als das Puffer-Fenster noch 2 Tage war: die heutige PV-Prognose gleicht nicht nur den *heutigen* Bedarf aus — jeder Überschuss darüber hinaus reduziert zusätzlich den Bedarf von morgen, weil dieser Überschuss (sobald er durch eine normale `pv`-Ladung tatsächlich eingefangen wird) auch den Akkustand für morgen anhebt. Der Mechanismus selbst ist durch die Puffer-Fenster-Reduzierung unverändert — er rechnet jetzt nur noch enger gefasst, ausschließlich gegen morgen an:

```
pv_ueberschuss_nach_heute = max(0, pv_fuer_auto - rest_heute_roh)
roh = max(0, (rest_heute + profil[morgen]) - pv_ueberschuss_nach_heute)
```

**Der Vorfall, der das motivierte (24.09.2026, Puffer-Fenster damals noch 2 Tage):** Donnerstag, 06:00 Uhr, `available_kwh = 21,5`, Puffer 30 %. Wochentags-Profil: Freitag (morgen) 9,75 kWh, Samstag (übermorgen) 16,5 kWh — ein großer Wochenendausflugs-Tag. Der heutige Eigenbedarf war durch die heutige Prognose schon komplett gedeckt, und es blieben noch `32,5 kWh` PV für heute übrig.

Ohne die Anrechnung: `target_raw = 9,75 + 16,5 = 26,25` → `target_kwh = 34,1`. `available_kwh (21,5) < target_kwh (34,1)` → **`minpv`**, lädt um 6 Uhr aus dem Netz, obwohl es ein sonniger Tag ist.

Mit der Anrechnung: der übrige Überschuss `28,8 kWh` (32,5 minus dem kleinen heutigen Restbedarf) deckt das komplette `26,25 kWh`-Fenster locker ab → `target_raw = 0` → **`pv`**. Das Auto wartet wie intuitiv erwartet auf Sonne.

**Der zweite Vorfall, später am selben Tag, der zur Reduzierung des Puffers auf 1 Tag führte:** selbst mit behobener Anrechnung lud das Auto an einem anderen Abend trotzdem wieder aus dem Netz durch — diesmal weil die Prognose knapp nicht reichte (32,5 kWh prognostiziert gegen ein 34,12-kWh-Zwei-Tage-Ziel), obwohl der Bedarf von morgen selbst (12,68 kWh) für sich genommen bereits komfortabel gedeckt war. Der Fehlbetrag bestand rein gegen die Übermorgen-Schätzung. Da dieser Tag eine frischere, genauere Prognose bekommt, sobald er wirklich ansteht, tauschte das vorsorgliche Laden einen ganzen Tag zu früh eine kleine, noch unsichere Lücke gegen echten, sofortigen Netzverbrauch — kein guter Tausch. Daher die oben beschriebene Reduzierung des Puffer-Fensters.

**Ein aktuelles, einfaches Beispiel:** Nutzungsprofil sagt 8 kWh/Tag, Puffer 30 km bei 20 kWh/100 km (6 kWh), 45 kWh nutzbar, 40 % SoC (18 kWh) verfügbar. Benötigt = 8 + 6 = 14 kWh → 18 kWh decken das bereits, evcc bekommt also `pv`.

Das Attribut `pv_ueberschuss_puffer_kwh` am `evcc_mode_control`-Sensor zeigt genau, wie viel Überschuss so angerechnet wurde — damit lässt sich dieser Mechanismus an jedem Morgen live nachvollziehen.

## Die Echtzeit-Ebene: kleinen Überschuss einfangen

Die Tages-Basis-Entscheidung oben wird etwa minütlich neu berechnet — bewusst träge, Tages-Ebene. Darüber liegt eine schnellere Ebene, die auf den AKTUELLEN PV-Überschuss reagiert (Netzeinspeisung, seit 0.99.60 auf die echte PV-Erzeugung gedeckelt) und `pv` in Echtzeit auf `minpv` hochstufen kann (niemals umgekehrt):

- Überschuss unter `wallbox_min_power_w` (Standard 1380 W = 6 A × 230 V), aber noch positiv → im reinen `pv`-Modus würde die Wallbox gar nichts ziehen (ein Ladegerät kann nicht unterhalb seines Mindeststroms modulieren), der Überschuss ginge also einfach in die Einspeisung. Die Übersteuerung hebt auf `minpv` an, damit er genutzt wird, ergänzt um einen kleinen Netz-Zuschuss bis zur Mindestleistung.
- Eine 100-W-Hysterese verhindert Flattern, sobald `minpv` aktiv ist: Rücksprung auf `pv` erst, wenn der Überschuss die Schwelle um diese Marge übersteigt.
- **Zwei Schutzbedingungen (seit 0.99.55):** Hochgestuft wird nur bei echter PV-Erzeugung (evcc `pvPower` > 0 W) und einem Überschuss von mindestens **15 %** von `wallbox_min_power_w` (210 W bei 1400 W). Winzige Überschüsse in der Dämmerung oder nachts (Bilanzrauschen von wenigen Watt) werden eingespeist statt mit Netzstrom aufgefüllt. Einmal in `minpv`, bleibt es, bis der Überschuss unter diese Schwelle minus das 100-W-Band fällt. Ohne PV-Messung in evcc (`pvPower` fehlt) gilt nur der Mindestanteil. Die wirtschaftliche Kappung unten gilt zusätzlich; die strengere Bedingung gewinnt.
- **Speicherexport ist kein PV-Überschuss (seit 0.99.60):** Der Überschuss wird aus der Netzleistung abgeleitet, die auch Energie enthält, die der Hausspeicher ins Netz exportiert. Er wird deshalb vor den obigen Prüfungen und vor der wirtschaftlichen Kappung auf die echte PV-Erzeugung gedeckelt (`min(Überschuss, pvPower)`). Beispiel: 700 W Export bei nur 38 W PV (Dämmerung, der Speicher entlädt mehr, als das Haus braucht) zählt als 38 W und stuft `pv` nie auf `minpv` hoch. Vor der Deckelung löste solcher Export kurze Ladeschübe aus Speicher und Netz aus. Ohne PV-Messung wird nichts gedeckelt.

### Die wirtschaftliche Kappung

Mit überwiegendem Netz-Zuschuss einen kleinen Sonnen-Tropfen einzufangen, ist nicht automatisch ein gutes Geschäft: auch PV-Strom fürs Laden ist nicht kostenlos — jede nicht eingespeiste kWh kostet die entgangene Einspeisevergütung. `evcc_realtime_override_min_solar_share` (ein Prozentsatz, standardmäßig aus) gattert die Hochstufung: sie passiert nur, wenn der resultierende Mischpreis mindestens diesen Solaranteil bedeutet.

```
mischpreis = (überschuss_w × einspeiseverg. + netzanteil_w × netzpreis) / wallbox_min_power_w
```

Die passende Preis-Obergrenze für den konfigurierten Anteil wird **bei jedem Zyklus frisch** aus evccs eigenen Live-Tarifen (`tariffFeedIn`/`tariffGrid`) berechnet, nicht als fester Wert gespeichert — bleibt also automatisch korrekt, wenn sich der Tarif ändert. Ein sinnvoller Startwert ist 50 % (genau die Mitte zwischen Einspeisevergütung und Netzpreis): `obergrenze = (einspeiseverg. + netzpreis) / 2`. Der Analyse-Tab im Panel zeigt das live als Karte „Wirtschaftlichkeit Netz-Zuschuss" (siehe [Panel-Rundgang](Panel-Tour-DE)).

## Max. Ziel-SoC

Das tägliche, profilbasierte Ziel-SoC, das an evcc geschrieben wird, ist auf einen einstellbaren Prozentwert begrenzt (`evcc_mode_control_target_soc_max`, Standard **80 %**), damit das Auto nicht jeden Tag auf 100 % geladen wird — was nach Aussage vieler Hersteller die Batteriealterung beschleunigt. Die Grenze gilt auch, wenn das Ziel angehoben wird, um echten PV-Überschuss aufzunehmen, der sonst ungenutzt bliebe: es wird bis zur Grenze angehoben statt immer auf 100 %. Die separate, opt-in wöchentliche Vollladung (siehe „Alles, was den profilbasierten Modus übersteuern kann") für den Zellausgleich begrenzt sie bewusst **nicht**, sie erreicht bei Fälligkeit weiterhin echte 100 %. Die aktive Grenze zeigt das Attribut `target_soc_max` des Sensors „evcc Modus-Steuerung"; einstellbar ist sie im Lademanagement der Seite „Übersicht" des Panels und in den Optionen.

**Ausnahme: das [sanfte Nachladen](#sanftes-nachladen) (seit 0.99.63).** Wird der Bedarf selbst sanft geladen (`minpv`, `nachladen_sanft` / `sofort_sanft`), steht evccs Min-SoC auf 0 und der Bedarf wird über das Ladeziel (`limitSoc`) erreicht. Das Ziel fällt dort deshalb nie unter den Mindest-Bedarf, auch wenn die Grenze niedriger ist. Grund: Bei einer Grenze von 20 % und einem Auto, das schon bei 24 % steht, hat evcc nichts zu laden, `minpv` lieferte stundenlang keine Energie, und die Steuerung eskalierte erst auf `now` mit voller Leistung, als die Frist-Prüfung keine Zeit mehr hatte (Issue #65). Die Grenze begrenzt weiter das Komfort-Ziel und die Überschuss-Anhebung, in `pv` und `now` hat sich nichts geändert (`now` erreicht den Bedarf über den Min-SoC). Bei einer Grenze über dem Bedarf (z. B. dem Standard 80 %) macht das keinen Unterschied. Eine Grenze weit unter dem Tagesbedarf ist widersprüchlich: Der Bedarf will mehr, als die Grenze erlaubt.

## Reichweite (km) zuerst

Seit 0.99.50 zeigt das Panel die Ladesteuerung **zuerst als Reichweite in km**, SoC und kWh klein als zweite Zeile. Umgerechnet wird nur auf dem Server: `usable_kwh` (die konfigurierte nutzbare Kapazität, dieselbe wie bei `available_kwh`) und ein Verbrauch in kWh/100 km — seit 0.99.89 aus dem Live-SoC und den gefahrenen Kilometern (siehe [Woher der Verbrauch kommt](#woher-der-verbrauch-kommt-seit-09989) unten), sonst der Lebenszeit-Schnitt. Derselbe Verbrauch steckt im Reichweiten-Sensor, in der km-Umrechnung des Ladeplans und im Rückmeldetext („Erreichbar: +90 km (12,5 kWh), fertig ca. 07:20"). Die Attribute stehen bei `evcc_mode_control` in [Sensoren und Entitäten](Sensors-and-Entities-DE) (Vertrag für die Glow-Karte). An evcc geschriebene Werte haben sich nicht geändert; die Slider bleiben SoC.

Ehrliche Grenzen: km ist eine **Schätzung** nach deinem realen Verbrauch der letzten 60 Tage, gewichtet zu Tagen mit einer Temperatur nahe der aktuellen (seit 0.99.89), und kann von der Bordanzeige abweichen; zur Zielzeit kann anderes Wetter (und damit ein anderer Verbrauch) herrschen; die Einheit ist immer km (`odo_unit` „mi" betrifft nur die Kilometerstand-Anzeige). Ohne bekannten Verbrauch bleibt es bei % / kWh.

### Woher der Verbrauch kommt (seit 0.99.89)

Bis 0.99.88 kam der Verbrauch hinter „Geschätzte Reichweite“ und allen km-Werten der Ladesteuerung (Mindestens, Ziel, Rest heute, Puffer, km-Ladeplan) aus dem Fahrtenbuch: dem Temperaturband, sonst den letzten 30 Tagen. Viele Kurzstrecken (Heizen, SoC auf ganze Prozent gerundet) trieben diesen Schnitt hoch, und an einer Bandgrenze (z. B. 10,0 °C) sprang die Reichweite.

- **Tageslog:** Seit 0.99.89 führt EV Assistant einen Tageslog aus dem Live-SoC-Zähler (`vehicle_discharge_kwh_total`) und dem Kilometerstand (gespeicherte Schlüssel `range_snap`, `range_tage`, `range_temp_acc`; er füllt sich ab der ersten Mitternacht nach dem Update).
- **Verbrauch:** die Energie je Kilometer der **letzten 60 Tage**, nach Alter gewichtet (Halbwertszeit 30 Tage) und danach, wie nah die mittlere Außentemperatur des Tages an der aktuellen liegt (**glatte Glockenkurve von 4 °C statt harter Bänder**, also kein Sprung mehr an einer Bandgrenze). Nur **Tage ab 15 km** zählen; Tage mit unplausiblem Verbrauch (außerhalb 8 bis 40 kWh/100 km) werden ignoriert. Ohne Außentemperatur, oder solange kein Tag nahe der aktuellen Temperatur existiert, zählt nur das Alter.
- **Rückfall:** Solange weniger als **80 km** solcher Tage im Log stehen, gilt der **Lebenszeit-Schnitt** (geladene kWh geteilt durch gefahrene km seit der Einrichtung). Er ist im Winter oft zu optimistisch (Sommerwerte), bis genug Tage vorliegen.
- **Fahrtenbuch:** Es geht nicht mehr in Reichweite und km-Umrechnung der Ladesteuerung ein, sondern dient nur noch dem Fahrtenbuch selbst und seiner Statistik (`verbrauch_nach_temperatur` und das Temperaturband bleiben am Sensor als Fahrtenbuch-Statistik).
- **Attribute:** Der Sensor „Geschätzte Reichweite“ (`range_estimate`) zeigt `verbrauch_quelle` (`live_soc` oder `lebenszeit`) und bei `live_soc` die Zahl `live_soc_tage` (verwendete Tage).
- **Folge für die Ladesteuerung:** Ein km-Puffer oder km-Ziel rechnet sich in andere kWh um als vorher. Beispiel (aus dem CHANGELOG): 20 km bei 26 statt 33 kWh/100 km sind 5,2 statt 6,6 kWh. Die kWh-Ziele selbst kommen weiter aus den Live-SoC-Profilen.

## Speicher-Priorität (separater Mechanismus)

`evcc_battery_priority_enabled` hat nichts mit der Modus-Entscheidung oben zu tun — es geht um evccs eigene `prioritySoc`-Einstellung (wie viel PV-Überschuss der Heimspeicher bekommt, bevor das Fahrzeug etwas abbekommt). Eine fest auf 100 % stehende `prioritySoc` bedeutet, dass der Speicher an jedem PV-Überschuss-Tag immer zuerst komplett volllädt; fährt das Fahrzeug genau dann los, bekommt es praktisch keine Solarladung ab. Aktiviert, senkt ev_assistant `prioritySoc`, während das Fahrzeug angesteckt ist (gibt ihm Vorrang vor dem Speicher), und stellt die eigene Einstellung wieder her, sobald es abgesteckt wird. Das betrifft nur, wie *Lade*-Überschuss verteilt wird — kein Einfluss auf das *Entlade*-Verhalten des Speichers.

## Ladeplan

Eine separate, nach Bedarf nutzbare Ergänzung zu allem oben: setzt evccs eigenen Ladeplan (Zielzeit-Laden) über den Service `set_evcc_charge_plan` (`config_entry_id`, `target_soc`, `target_time` als Unix-Zeitstempel) oder den Ladeplan im Lademanagement der Seite „Übersicht" des Panels — „das Auto soll morgen früh um 7 Uhr bei 80 % sein." evcc entscheidet danach selbst, WANN (tarif-/PV-optimiert) geladen wird, um diese Deadline zu erreichen — derselbe Mechanismus wie evccs eigener Ladeplan in der Oberfläche. Braucht nur einen konfigurierten `evcc_host`, keine aktivierte `evcc_mode_control_enabled`.

Das löst einen Fall, den die Tages-Basis-Entscheidung oben nicht abdeckt: eine harte Deadline. Die `pv`/`now`-Entscheidung schaut nur auf den typischen Bedarf von morgen, nie auf eine konkrete Uhrzeit.

**Solange ein Plan aktiv ist** (der Sensor `evcc_charge_plan` hat einen Zustand), tritt die automatische Modus-/SoC-Steuerung oben komplett zurück und schreibt nichts — unabhängig davon, ob der Plan über ev_assistant oder direkt in evccs eigener Oberfläche gesetzt wurde, damit sich die beiden Mechanismen nie um den Ladepunkt streiten. Sie greift automatisch wieder, sobald der Plan gelöscht wird (Service `clear_evcc_charge_plan`, oder das Löschen des Plans im Panel), oder sobald evccs eigener Plan von selbst abläuft.

## Alles, was den profilbasierten Modus übersteuern kann

In ungefährer Prioritätsreihenfolge:

1. **Urlaub** (`urlaub_entity` aktiv) — die komplette Steuerung pausiert, es wird nichts geschrieben. Seit 0.99.85 wirkt zusätzlich zum Schalter der Urlaubskalender (Dienst `set_urlaub_zeitraum`) mit denselben Folgen: Die Nutzungsprofile schließen die Tage aus, die Steuerung pausiert. Das Attribut `urlaub_aktiv` des Sensors `evcc_mode_control` ist wahr, wenn der Schalter an ist, heute in einem von Hand gesetzten Zeitraum liegt oder (seit 0.99.88) gerade ein Termin des Urlaubs-Kalenders läuft, siehe [unten](#urlaubs-kalender-als-quelle-seit-09988).
2. **Wöchentliche Vollladung** (`weekly_full_charge_enabled`) — sobald sie fällig ist (Intervall seit der letzten Vollladung ≥ 98 % abgelaufen), wird das Ziel-SoC auf **100 %** angehoben; das tägliche maximale Ziel-SoC gilt dafür nicht. Seit 0.99.64 lädt die Vollladung **bis 100 % durch**: Bei 98 % gilt sie als erledigt (der Wochenzähler startet neu), das Ziel bleibt aber auf 100 %, bis das Auto 99,5 % erreicht, nach 90 Minuten (manche Autos hören bei 99 % auf) oder beim Abstecken (`balancing_nachlauf`, Ereignisprotokoll `vollladung_nachlauf` / `vollladung_nachlauf_ende`). Er startet nur, wenn die Vollladung beim Erreichen der 98 % fällig war, eine manuelle Ladung bis 98 % löst ihn nicht aus. Zwei Stufen:
   - **Stufe 1 — fällig:** Ziel 100 %, Modus unverändert (`pv`). Überschuss (Sonne, voller Hausspeicher) geht sofort ins Auto, ohne Netzstrom zu erzwingen. Die Echtzeit-PV-Übersteuerung kann bei wirtschaftlich passendem Netzzuschuss weiterhin `minpv` ergänzen.
   - **Stufe 2 — erzwungen:** `minpv` + 100 %, also Netzstrom erlaubt. Das passiert, wenn die noch kommende PV die Ladung nicht mehr schafft: die PV, die dem Auto bleibt (Heute-Restprognose minus Resthausverbrauch), ist kleiner als der Bedarf bis 100 % × 1,2, oder der Solartag ist vorbei (Prognose ≤ 0,3 kWh) **und** die Prognose für morgen (`pv_forecast_entity`) deckt den Bedarf ebenfalls nicht. So wird im Winter mit kaum PV eine Vollladung trotzdem erreicht. Reicht die PV, wird *nicht* erzwungen, auch nachts nicht: die Ladung darf nachts pausieren und morgens per Überschuss fertig werden (um 0 Uhr springt die Heute-Restprognose auf die Prognose des neuen Tages).
   - Ohne konfigurierte Heute-Restprognose-Entität gilt als Fallback die Nacht, 23 bis 6 Uhr lokal.
   Attribute des `evcc_mode_control`-Sensors: `balancing_faellig` und `balancing_aktiv` (Override wirksam, Ziel 100 % — die Glow-Karte pulsiert ihren Knopf, solange das Auto lädt) sind ab Stufe 1 wahr, `balancing_erzwungen` nur in Stufe 2.
3. **Manueller Modus oder Schreib-Pause** (`set_evcc_manual_mode`, `set_evcc_mode_control_pause`) — das Panel zeigt weiterhin die berechnete Empfehlung, es wird aber nichts an evcc geschrieben, bis das aufgehoben wird.
4. **Aktiver Ladeplan** (`set_evcc_charge_plan`) — die automatische Steuerung tritt komplett zurück; evccs eigene Tarif-/PV-optimierte Planung übernimmt.
5. Die `pv`/`now`-Tages-Basis-Entscheidung + PV-Überschuss-Anrechnung (oben).
6. Die Echtzeit-Übersteuerung + wirtschaftliche Kappung (oben), immer nur `pv` → `minpv`.
7. Die Überschuss-Zielanhebung (`target_soc` → maximales Ziel-SoC, solange echter Überschuss anliegt und der Modus schon `pv` ist). **Seit 0.99.56 ist im Basismodus `pv` das geschriebene Ziel immer das maximale Ziel-SoC** (ein höheres Balancing-Ziel gewinnt); `min_soc` wird nur noch bei einer Änderung ab 5 Prozentpunkten neu geschrieben. Das im Folgenden beschriebene Halten bei Wolken ist damit Teil dieser Regel. Sie schaltet nach 5 Minuten durchgehendem Überschuss und echter PV-Leistung ein. Seit 0.99.56 **bleibt sie bei Wolken** (Überschuss ≤ 0) an, solange der Basismodus `pv` ist und echte PV-Leistung anliegt — im Modus `pv` lädt evcc ohne Überschuss ohnehin nicht, und ein Absenken des Ziels würde nur eine laufende Ladung stoppen. Sie schaltet ab nach 5 Minuten ohne PV-Leistung, sofort bei Sonnenuntergang (Sonne unter dem Horizont) oder sobald der Basismodus nicht mehr `pv` ist. Der Wechsel steht im Event-Log als `ziel_anhebung_geaendert` mit Grund (`ueberschuss_da`, `pv_weg`, `sonne_unten`, `modus_nicht_pv`). Eine kleine Restgefahr in der Dämmerung besteht nur noch bei einem Überschuss von mindestens 15 % der Wallbox-Mindestleistung (Schutz des Echtzeit-Overrides). Ihr Zustand wird bis zu 15 Minuten lang gespeichert, damit ein Reload der Integration (z. B. nach Änderung des maximalen Ziel-SoC) oder ein Home-Assistant-Neustart eine laufende PV-Ladung nicht unterbricht; nach längerem Ausfall startet sie wieder "inaktiv".

## Urlaubs-Kalender als Quelle (seit 0.99.88)

Die optionale Einstellung **„Urlaubs-Kalender“** (`urlaub_kalender_entity`, eine `calendar`-Entität wie `calendar.familien_urlaub`) wirkt **zusätzlich** zum Urlaubs-Schalter (`urlaub_entity`) und zu den im Panel gesetzten Urlaubstagen (`urlaub_zeitraeume`). Ohne die Einstellung ändert sich nichts.

- **Zeitfenster ab der Startzeit:** Ein Termin gilt von seiner Startzeit bis zu seinem Ende als Urlaub, nicht als ganzer Tag. Fahrten und Verbrauch in diesem Fenster werden aus den Wochentags-Nutzungsprofilen (Live-SoC, Fahrtenbuch, Haus, Steckerprofil) ausgeschlossen, und die automatische evcc-Steuerung pausiert. Alles davor zählt normal: z. B. ein halber Arbeitstag mit Hin- und Rückfahrt, bevor der Urlaub um 14 Uhr beginnt; die Fahrt zum Flughafen danach zählt nicht. **Ganztägige Termine** decken ganze Tage ab (das Ende ist wie bei Home Assistant exklusiv).
- **Abruf:** kurz nach dem Start und danach alle 30 Minuten per `calendar.get_events` (35 Tage zurück bis 400 Tage voraus). Jeder Abruf ersetzt den gespeicherten Stand, gelöschte oder geänderte Termine folgen. Ist der Kalender nicht erreichbar, bleibt der letzte Stand, und das Ereignisprotokoll bekommt einen Eintrag (`urlaub_kalender_fehler`, beim Wiederlesen `urlaub_kalender_wieder_lesbar`). Bei einer Änderung steht `urlaub_kalender_aktualisiert` mit der Zahl der Zeitfenster im Ereignisprotokoll.
- **Grenzen:**
  - Die Zeitfenster gelten zum Zeitpunkt der Buchung, **nicht rückwirkend**. Wird ein Termin erst nach der Fahrt angelegt, bleibt der Verbrauch gebucht. Dafür gibt es den Urlaubskalender im Panel und `urlaub_seit`.
  - Profile, die einen ganzen Tag als Summe führen (Hausverbrauch, leere Tageseinträge des Fahrzeugprofils), kennen keine Uhrzeit. Dort gilt ein Tag als Urlaub, wenn die Termine mindestens die Hälfte (12 Stunden) davon abdecken. Ein Start um 14 Uhr lässt den Starttag im Hausprofil, ein Start um 10 Uhr nimmt ihn heraus.
  - Das Steckerprofil (Morgen-Abfahrt) markiert einen Tag ganz als Urlaub, sobald er irgendwann im Urlaub liegt, wie beim Schalter.
  - Alle Termine des Kalenders zählen, es gibt keinen Filter nach Titel. Am besten ein eigener Urlaubskalender.
- **`urlaub_aktiv`:** Das Attribut des Sensors `evcc_mode_control` ist wahr, wenn der Schalter an ist, heute in einem von Hand gesetzten Zeitraum liegt oder gerade ein Kalendertermin läuft.
- **`urlaub_kalender_termine` (seit 0.99.89):** Derselbe Sensor listet die gelesenen Termine des Urlaubs-Kalenders mit `start`, `ende`, `von`, `bis`, neben `urlaub_zeitraeume` (die von Hand gesetzten Tage). Nur heutige und künftige Termine (zurück bis gestern), höchstens 10. Sichtbar unter Entwicklerwerkzeuge → Zustände, z. B. um zu prüfen, dass der Kalender gelesen wird und wann ein Termin beginnt.

## Puffer in km

Seit 0.99.52 ist der Sicherheitspuffer ein **fester Zuschlag in km** (Option, Standard 30 km, 0–300), keine Prozentzahl mehr. Er wird mit dem aktuell genutzten Verbrauch (`verbrauch_kwh_100km`, siehe [Woher der Verbrauch kommt](#woher-der-verbrauch-kommt-seit-09989)) in kWh umgerechnet und **nach** dem PV-Abzug auf den Bedarf aufgeschlagen. Er bleibt damit als Mindestreserve auch an sonnigen Tagen erhalten und wird nicht von der PV-Prognose gekürzt. Er gilt für `min_kwh`, `target_kwh` und den Wert „morgen benötigt" (also auch „Laden vor PV"). Ist der Bedarf komplett durch PV gedeckt, ist `min_kwh` deshalb der Puffer selbst und nicht 0.

- Auflösung: Laufzeit-Override (Service `set_usage_profile_buffer_km`, `null` setzt zurück; die Puffer-Einstellung im Panel arbeitet in km) vor der Option.
- Unbekannter Verbrauch: Rückfall auf den alten Prozentwert (Option/Override, Standard 20 %); das Attribut `puffer_art` (`km` | `prozent`) zeigt, was gilt. `puffer_km`, `puffer_kwh`, `puffer_prozent` stehen an `usage_profile_tomorrow` und `evcc_mode_control`.
- Bestehende Installationen wechseln von 20 % Aufschlag auf 30 km (die km-Option hat einen eigenen Schlüssel). Der gespeicherte Prozentwert bleibt unberührt.

## Sanftes Nachladen

Seit 0.99.53 (Option, Standard an; aus = exakt das bisherige Verhalten) wird ein `now` aus der Basis-Entscheidung oben entschärft, solange die Mindestladeleistung das Ziel noch rechtzeitig schafft. Alles andere (Bedarfsrechnung, `determine_evcc_mode()`, Wochen-Balancing, Echtzeit-PV-Override, Überschuss-Zielanhebung, manueller Modus, Urlaub-Pause, Ladeplan) bleibt unverändert; die Entschärfung sitzt direkt nach der Basis-Entscheidung und fasst nur ein `now` an.

- *Rest heute (netto PV) plus Puffer* ist der „sofort"-Teil (nie über `min_kwh`). Schafft die Mindestleistung dessen Rückstand nicht innerhalb von 2 h (plus 0,5 h Reserve), bleibt es `now` (`sofort_zu_langsam`), sonst `minpv` (`sofort_sanft`). **Seit 0.99.62:** Liegt die nächste Abfahrt noch *heute* vor uns, gilt die Zeit bis dahin (höchstens 8 h) statt der 2 h. Grund: Um 0:00 beginnt der Rest-Bedarf des Tages wieder mit dem vollen Wochentags-Schnitt, das Auto „fehlte“ plötzlich Tagesbedarf plus Puffer und schaltete mit voller Leistung (z. B. 11 kW) auf `now`, obwohl die Abfahrt noch Stunden entfernt war. **Seit 0.99.93:** Die 2-Stunden-Grenze (`sofort_zu_langsam`, „das Auto wird heute noch gebraucht“) gilt **tagsüber**. **Abends** (Sonne unten und nicht vor 12 Uhr, ohne Sonnenstand ab 18 Uhr — dieselbe Regel wie beim Bedarf von morgen) zählt die Zeit bis zur nächsten Abfahrt (höchstens 8 Stunden), genau wie nach Mitternacht bei Abfahrt heute. Das Auto lädt dann sanft (`minpv`, `sofort_sanft`), solange die Mindestleistung den Bedarf rechtzeitig deckt, nur sonst bleibt es auf `now`. Beispiel (aus dem CHANGELOG): Am 28.11. um 20:01 Uhr (SoC 18 %, nächste Abfahrt am nächsten Tag um 09:21, 13 h später) ließen sich die fehlenden 6,5 kWh bis zum Puffer in 2 h nicht mit Mindestleistung laden, das Auto lud mit 10 kW; jetzt zählen die 8 h Horizont, der Modus ist `minpv`. **Seit 1.1.2** gilt die 2-Stunden-Grenze tagsüber nur noch, solange heute noch Bedarf offen ist (`rest_heute_kwh` größer als 0,05 kWh). Ist der Tagesbedarf schon gefahren (Rest heute = 0), zählt auch tagsüber die Zeit bis zur nächsten Abfahrt (höchstens 8 Stunden), und die Reserve (Puffer) wird sanft mit `minpv` aufgefüllt statt mit `now` (Fall 2026-12-28: 51 km gefahren, Reserve mit 10 kW aufgefüllt). **Gewollte Reserveregel (tagsüber, solange heute noch Bedarf offen ist):** Liegt der Akku unter „Rest heute + Puffer“, bleibt es auch ohne Frist bei `now` (`sofort_zu_langsam`), solange die Reserve nicht in den nächsten rund zwei Stunden mit der Mindestleistung erreichbar ist.
- Sonst, unter `min_kwh`: Sonne oben und genug Zeit bis zur nächsten Abfahrt → `pv` (`wartet_auf_sonnenuntergang`); nach Sonnenuntergang → `minpv` (`nachladen_sanft`). Es wird zuerst mit `minpv` geladen und erst **gegen Ende** auf `now` (`frist`) gewechselt, wenn auch `now` es gerade noch bis zur Abfahrt schafft (seit 0.99.66; `minpv` lädt immer einphasig, also 1,38 kW). Die Leistung von `now` ist maximaler Strom × Phasen des Ladepunkts, um 15 % gekürzt, dazu 0,5 h Reserve. Beispiel: 12 kWh fehlen, Abfahrt 05:30, 11-kW-Wallbox → den Abend und die Nacht über `minpv`, `now` ab etwa 03:45 für das letzte Stück (vor 0.99.66: `now` ab etwa 20:25). Ohne bekannte Maximalleistung von evcc gilt die alte Regel (Mindestleistung als Maßstab).
- Haltezeit: Ein `now` wegen `frist` oder `sofort_zu_langsam` bleibt, bis die verfügbare Energie seine Schwelle erreicht (kein Flattern an der Grenze); sie überlebt einen Neustart und wird bei Pause, manuellem Modus, Urlaub oder aktivem Ladeplan gelöscht. **Seit 0.99.81 endet die Haltezeit bei `frist` mit ihrer Frist:** Sie merkt sich die Frist, für die sie gesetzt wurde (`evcc_now_halt.frist`), und endet, sobald diese Abfahrt vorbei ist oder die Frist auf einen anderen Tag wandert; danach rechnet die Steuerung neu und setzt `now` nur noch bei echtem Fristdruck. Vorher blieb „Schnell“ bei einem nie angesteckten Auto auch nach der Abfahrt stehen. Die Haltezeit für `sofort_zu_langsam` ist unverändert. **Seit 0.99.93** wird ein `now`, das der Tagesschutz hielt, einmal neu bewertet, sobald der Abend-Horizont gilt: Die Haltezeit merkt sich, unter welchem Horizont sie gesetzt wurde (neuer Schlüssel `lang` in `evcc_now_halt`; ein Halt aus einer älteren Version hat keinen und wird einmal neu bewertet). Tagsüber ändert sich nichts. **Seit 1.1.2** gleicht die Haltezeit die SoC-Rundung aus: Ein Defizit innerhalb eines halben SoC-Schritts (0,5 % der nutzbaren Kapazität, bei 50 kWh also 0,25 kWh) gilt als erreicht. Vorher löste sie erst einen ganzen SoC-Schritt später (Fall 2026-12-28: 14,0 von 14,04 kWh, `now` blieb stehen, obwohl das Ziel von 28 % erreicht war).
- Frist = nächste Abfahrt (`abfahrt_frist`, Quelle in `frist_quelle`). Reihenfolge seit 0.99.61: (1) **Entität oder Kalender** (optional `evcc_departure_entity`: `input_datetime`, Zeitstempel-Sensor, Kalender — Beginn des nächsten Termins — oder „nächster Wecker“ des Handys; ein Zeitpunkt in den nächsten 36 Stunden wird genommen und geht vor, `entitaet`), (2) **Statistik des Wochentags**: die nächste Abfahrt, die heute noch bevorsteht, sonst die erste von morgen — die 1. Abfahrt mit ihrer frühesten gültigen Zeit (`frueh_roh`, vorsichtig auch bei „uneinheitlich“), die 2. und 3. nur bei Status `ok` und mit der frühesten Nicht-Ausreißer-Zeit (`frueh`; seit 0.99.62, damit eine seltene Besorgung keine harte Frist setzt) (`profil`; ein belastbarer Wert braucht etwa 4 Messungen, gemessen wird der ganze Tag, siehe [Nutzungsprofil im Detail](Usage-Profile-Deep-Dive-DE#typische-morgen-abfahrt-09948)), (3) **Rückfallzeit je Wochentag** (Optionen `evcc_departure_fallback_mon` … `_sun`, ein leeres Feld nimmt die allgemeine `evcc_departure_fallback_time`, Standard 06:00; `fallback`), (4) **keine Frist** (Option `evcc_departure_fallback_enabled` aus): Ohne Statistik und Entität gibt es keinen Zeitdruck, nur der PV-Überschuss entscheidet (`keine`; unregelmäßige Abfahrten, Zweitwagen). Wechsel der Quelle stehen als `abfahrt_frist_quelle_geaendert` im Ereignisprotokoll. Bei Wechselschicht ist ein Wochentag „uneinheitlich“, dann gilt der früheste Wert (vorsichtig); für genaue Zeiten die Entität oder den Kalender nutzen. Mindestleistung = Mindeststrom × Phasen × 0,23 kW, Phasen = konfigurierte Phasen, sonst 1 (niedrigste Annahme).
- **`min_soc` 0 im entschärften Fall:** evccs eigener Min-SoC lädt unabhängig vom Modus sofort mit voller Leistung, deshalb wird genau dann `min_soc = 0` geschrieben. evccs eigenes Sicherheitsnetz bei einem HA-Ausfall ist in diesem Fall schwächer.
- Ohne `sun.sun` wird sanft geladen (`minpv`), nie `now` deswegen.

Attribute an `evcc_mode_control`: `nachladen_status`, `nachladen_grund`, `nachladen_ab`, `abfahrt_frist`, `frist_quelle`, `sofort_kwh`, `sofort_km`. Das Event-Log hat `evcc_nachladen_status` bei jedem Statuswechsel. Das klassische Panel zeigte das als Statuszeile („Nachladen ab Sonnenuntergang (ca. 18:40)", „Lädt sanft, fertig ca. 03:10" oder „Dringend: Frist 06:30"); die Glow-Karte zeigt es als Zeile im Lademanagement mit Zustand, Grund und den lokalen Zeiten (`nachladen_ab`, `abfahrt_frist`), nur bei aktiver Option.

Ehrliche Grenzen: Sanftes Laden dauert länger (4,8 kWh bei 1,4 kW etwa 3,4 h); die Mindestleistung ist eine Schätzung, die jede Minute neu bewertet wird; vor Sonnenuntergang wird für morgen nichts aus dem Netz geladen, außer die Frist rückt nah.

## Beispiel: Benachrichtigung bei erzwungenem Netzladen

Wenn du auf Solar setzt und diese Funktion aktiviert hast, feuert diese Automatisierung, sobald der berechnete Modus ganz auf `now` fällt — das Nutzungsprofil hat entschieden, dass der aktuelle Akkustand plus erwartete Sonne morgen nicht reicht, also wird Netzladen erzwungen. Die genaue `entity_id` unten hängt vom Gerätenamen deines Fahrzeugs ab.

```yaml
automation:
  - alias: "EV Assistant: erzwungenes Netzladen"
    trigger:
      - platform: state
        entity_id: sensor.dein_fahrzeug_evcc_mode_control
        to: "now"
    action:
      - service: notify.notify
        data:
          title: "E-Auto-Ladung aus dem Netz erzwungen"
          message: >
            evcc-Modus auf "now" gewechselt — {{ state_attr('sensor.dein_fahrzeug_evcc_mode_control', 'rest_heute_kwh') }} kWh heute noch benötigt, nicht genug Solar/Speicher, um das zu decken.
```

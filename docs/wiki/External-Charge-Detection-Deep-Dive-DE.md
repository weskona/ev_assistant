[🇬🇧 English](External-Charge-Detection-Deep-Dive) · 🇩🇪 Deutsch

# Fremdladungserkennung — Tiefer Einblick

Das Prinzip in einem Satz: **steigt der Akku-SoC, während das Heimlade-Signal aus ist, muss das Auto woanders laden.** Kein GPS, keine Hersteller-API, keine Ladesäulenliste nötig. Diese Seite geht genau durch, wie `ChargeDetector` (engine.py) aus dieser einen Idee einen rohen Strom von SoC-Messwerten in bestätigte Fremdladungs-Sessions verwandelt, samt aller Sonderfälle.

## Die Kern-Parameter

| Parameter | Standard | Rolle |
|---|---|---|
| `start_delta` | 1,0 (Config-Standard; die reine `ChargeDetector`-Klasse selbst hat als Default 3,0, aber der Config-Flow setzt immer 1,0) | Mindest-SoC-Anstieg über den letzten Ruhewert, um eine Sitzung zu starten. |
| `noise` | 0,5 | Rausch-Toleranz beim Verfolgen des Sitzungs-Höchststands. Muss kleiner sein als `start_delta` — im Config-Flow erzwungen — sonst könnte Rauschen allein schon `start_delta` erreichen und jede Messung sähe wie ein Ladestart aus. |
| `idle_timeout_s` | 600 (10 Min.) | Beendet eine Sitzung, wenn lange kein neuer Höchststand erreicht wird — aber nur, wenn kein Stecker-Signal konfiguriert ist (siehe unten). |
| `drop_ends` | 1,0 | Beendet eine Sitzung sofort, sobald der SoC um so viele Punkte unter den erreichten Höchststand fällt. |

## Eine Sitzung starten

Eine Sitzung startet, wenn `soc - anker_soc >= start_delta`. Der „Anker" ist der letzte Ruhe-SoC-Wert — dort, wo das Fahrzeug stand, bevor dieser Anstieg begann.

Ein Anstieg startet **keine** Sitzung, solange das Heimlade-Signal an ist — und seit 0.99.32 auch nicht, solange das Fahrzeug nachweislich am **eigenen Ladepunkt** angesteckt ist (siehe nächster Abschnitt). In beiden Fällen folgt der Anker einfach dem SoC.

## Nicht am eigenen Ladepunkt (`home_connected`)

Nach Ende einer Heimladung kann der SoC über Stunden weiter ansteigen (BMS-Zellausgleich, „Rebalancing": 60 → 61 → 62 %), während das Auto noch an der Wallbox hängt und die Ladeleistung längst 0 W ist. Sobald „Heimladen" aus ist, sähe so ein Anstieg genau aus wie eine Ladung an einer fremden Säule. Deshalb bekommt die Erkennung ein weiteres Signal, `home_connected` — „das Fahrzeug ist am eigenen Ladepunkt angesteckt". Solange es wahr ist, startet keine Fremdladung, egal wie groß der Anstieg ist; der Anker folgt einfach dem SoC.

Das Signal stammt in dieser Reihenfolge aus:

1. dem optionalen **Wallbox-„verbunden"-Sensor** (`wallbox_connected_entity`, siehe [Konfiguration](Configuration-DE)), falls konfiguriert;
2. sonst evccs Ladepunkt-Feld `connected` des konfigurierten Ladepunkts — meldet evcc dort ein *anderes* Fahrzeug (Mehr-Fahrzeug-Haushalt), wird es für dieses Fahrzeug nicht verwendet.

**Wirkt nur mit einem der beiden.** Ohne beide bleibt `home_connected` unbekannt, das Verhalten ist unverändert. Der optionale Stecker-Sensor (`plug_entity`) wird dafür bewusst **nicht** verwendet: er ist auch an einer fremden Ladesäule „an", und genau dort soll der Anstieg als Fremdladung erkannt werden.
## Den Höchststand verfolgen — was `noise` wirklich steuert

Während eine Sitzung aktiv ist, aktualisiert jeder neue Messwert den verfolgten Höchststand nur, wenn er `hoechststand + noise` übersteigt. Ein Wert, der diese Hürde nicht nimmt, ist ansonsten inert — er hebt weder den Höchststand an noch setzt er den „letzter Anstieg"-Zeitstempel (relevant für den Idle-Timeout) zurück, und er löst auch die Abfall-Prüfung nicht aus. Das macht `noise` zu einem reinen *Stabilitäts*-Filter auf den Höchststand, getrennt von `start_delta` (das nur steuert, OB überhaupt eine Sitzung startet).

## Eine Sitzung beenden — drei verschiedene Wege

1. **Ein echter Abfall**: `soc < hoechststand - drop_ends` → die Sitzung wird sofort abgeschlossen. Das ist der schnelle, sichere Pfad — das Fahrzeug hat tatsächlich wieder angefangen zu entladen (ist losgefahren).
2. **Idle-Timeout** — *nur*, wenn kein Stecker-Sensor konfiguriert ist (`plugged_in` ist bei jedem Messwert `None`): lange kein neuer Höchststand für `idle_timeout_s` Sekunden → Abschluss. Das ist eine zeitbasierte Vermutung, da ohne Stecker-Signal keine andere Möglichkeit besteht zu wissen, dass die Sitzung wirklich vorbei ist.
3. **Bestätigt ausgesteckt** (`plug_entity` konfiguriert, entprellt): beendet die Sitzung *sofort*, unabhängig von `idle_timeout_s`. Deshalb lohnt sich `plug_entity` bei einem Fahrzeug mit grob/selten meldendem SoC — ein bestätigtes „eingesteckt" **unterdrückt** den Idle-Timeout-Pfad komplett, sodass eine Sitzung einfach nie in den Timeout läuft, solange das Auto noch verbunden ist, egal wie lange zwischen echten SoC-Updates vergeht.

## Der Rekuperations-Schutz

Ohne Stecker-Signal könnte jeder SoC-Anstieg während der Fahrt (z.B. durch Rekuperation) wie der Beginn einer Fremdladung aussehen. Mit konfiguriertem `plug_entity` wird ein SoC-Anstieg bei *bestätigt ausgestecktem* Fahrzeug gegen `IMPLAUSIBLE_REGEN_DELTA_PCT` (15 Prozentpunkte) geprüft: darunter gilt er als normale Rekuperation und verschiebt nur den verfolgten Anker nach oben, ohne eine Sitzung zu starten; ab diesem Wert wird er als zu groß für Rekuperation gewertet und als echte, während einer Telemetrie-Lücke verpasste Ladung behandelt — eine Sitzung startet trotzdem.

## Eine fälschlich aufgeteilte Sitzung zusammenführen

Auch mit vernünftigen Einstellungen kann eine grobe/seltene SoC-Quelle gelegentlich den Idle-Timeout mitten in der Ladung auslösen, eine Sitzung beenden, die dann Momente später als zweite „neu startet". Bevor ein neuer offener Eintrag angelegt wird, wird eine soeben abgeschlossene Ladung gegen den zuletzt noch offenen Eintrag geprüft: liegt ihr `soc_start` auf oder über dem `soc_end` des vorherigen Eintrags (minus einer kleinen Toleranz, 0,5 Punkte) — d.h. **dazwischen gab es keinen echten SoC-Abfall**, es wurde also nicht gefahren —, wird sie in den bestehenden Eintrag zusammengeführt, statt einen zweiten, getrennten offenen Eintrag anzulegen.

## Die Plausibilitätsprüfung (`MAX_PLAUSIBLE_CHARGE_KW = 150`)

Drei unabhängige Sicherungen, die jeweils nur das unplausible *Stück* verwerfen, nicht den gesamten Erkennungs-Zustand:

- **Beim Startschritt**: der Anstieg, der eine Sitzung *starten* würde, wird genauso geprüft (SoC-Anstieg gegenüber der Zeit seit dem Anker). Ein kurzer Einbruch mit sofortiger Erholung — z.B. 79 % → 74 % für 2,5 s (Wach-Fenster-Glitch) und gleich zurück — würde sonst den Anker nach unten ziehen und die Rückkehr wie eine Ladung 74 → 79 % aussehen lassen; vier Punkte in 2,5 s sind physikalisch unmöglich, also wird nur der Anker nachgeführt und nichts gestartet. Echte Ladungen, auch über lange Telemetrie-Lücken verpasste, bleiben unberührt (ihr Anstieg erstreckt sich über genug Zeit).

- **Mitten in der Sitzung, je Anstiegs-Schritt**: impliziert ein einzelner Anstieg mehr als 150 kW (rein aus SoC-Delta und vergangener Zeit berechnet), wird genau dieser Messwert ignoriert — Höchststand und „letzter Anstieg"-Zeitstempel rücken dafür nicht vor, die Sitzung läuft ansonsten normal weiter. Das fängt einen kurzzeitigen Sensor-Ausrutscher (z.B. ein Sprung um mehrere Prozentpunkte innerhalb von Millisekunden) ab, ohne eine sonst echte Sitzung zu verwerfen.
- **Ganze Sitzung, beim Abschluss**: übersteigt die durchschnittliche implizierte Laderate der *gesamten* Sitzung 150 kW, wird die komplette Sitzung verworfen statt als unplausible Fremdladung protokolliert. Eine echte, lange Sitzung (z.B. über eine mehrtägige Telemetrie-Lücke hinweg) bleibt unberührt, da ihre lange echte Dauer die Durchschnittsrate auch bei einem großen SoC-Sprung niedrig hält.

Keine dieser Prüfungen betrifft einen SoC-*Abfall* — der läuft über einen komplett getrennten Pfad (Fahren/Standby-Verbrauch), den diese Sicherungen gar nicht beobachten.

## Welcher Energiewert verwendet wird

Ist eine Fahrzeug-Leistungsentität konfiguriert und hat während der Sitzung echte Leistung gemeldet, wird dieser leistungsintegrierte Wert verwendet — er ist genauer als eine reine SoC-Delta-Schätzung. Er wird aber zuerst auf Plausibilität geprüft: ist der leistungsbasierte Energiewert unplausibel niedrig gegenüber dem, was allein das SoC-Delta impliziert (unter 60 % der SoC-basierten Schätzung — z.B. ein Leistungssensor, der mitten in der Sitzung stillschweigend aufgehört hat zu melden), fällt die Berechnung stattdessen auf die SoC-Delta-Schätzung zurück, statt einem offensichtlich zu niedrigen Leistungswert zu vertrauen. Ganz ohne Leistungsentität gilt immer die SoC-Delta-Schätzung (`soc_delta% × nutzbare kWh`).

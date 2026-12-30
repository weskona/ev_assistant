[🇬🇧 English](Charge-Control-Day-Walkthrough) · 🇩🇪 Deutsch

# Ladesteuerung: ein Tag in Diagrammen

Diese Seite zeigt in Diagrammen, wie die [Automatische evcc-Modus-Steuerung](Automatic-evcc-Mode-Control-DE) über einen Tag entscheidet. Sie ergänzt den Text des Tiefen Einblicks: Die Diagramme zeigen, *wann* der Modus wechselt und *warum*.

## So liest man die Diagramme

- Der senkrechte Balken ist die Zeitachse. Seine Farbe ist der Modus, den evcc genannt bekommt: grün `pv` (die Sonne lädt, kein Netzstrom), gelb `minpv` (Mindeststrom plus PV), rot `now` (volle Leistung aus dem Netz).
- Ein Kreis auf dem Balken markiert einen Moduswechsel, der graue Kasten daneben nennt den Auslöser. Ein Chip wie `nachladen_status: sanft` zeigt den passenden Attributwert von `sensor.*evcc_mode_control`.
- Alle Zahlen sind Beispielwerte und die Zeitleisten sind schematisch. Die Logik entspricht Version 0.99.53.
- Jedes Diagramm gibt es in einer hellen und einer dunklen Variante. Dein GitHub-Theme wählt automatisch.

## Die Reihenfolge der Entscheidungen

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-0-pipeline-de-dark.png">
  <img alt="Ablauf der Entscheidungen in sieben Schritten" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-0-pipeline-de-light.png" width="760">
</picture>

Die Schritte laufen in jedem Zyklus von oben nach unten. Nur Schritt 3 entscheidet, ob ein `now` aus dem Basismodus ein `now` bleibt.

## Alle Moduswechsel auf einen Blick

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-0b-mode-changes-de-dark.png">
  <img alt="Tabelle aller Moduswechsel mit Auslöser, Haltezeit und Version" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-0b-mode-changes-de-light.png" width="760">
</picture>

Wer wissen will, warum der Modus zu einer bestimmten Zeit gewechselt hat, findet hier die passende Zeile.

## 1 · Normaler Tag

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-1-normal-day-de-dark.png">
  <img alt="Normaler Tag: PV-Tag, Sonnenuntergang, sanftes Nachladen, Ruhe" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-1-normal-day-de-light.png" width="760">
</picture>

Bei einem echten Defizit wird nach Sonnenuntergang sanft nachgeladen. Tagsüber hat die Sonne Vorrang.

## 2 · Sonniger Tag

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-2-sunny-day-de-dark.png">
  <img alt="Sonniger Tag: Modus bleibt pv, nur das Ziel wechselt" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-2-sunny-day-de-light.png" width="760">
</picture>

Ist der Bedarf gedeckt, wechselt der Modus nie. Es bewegt sich nur das Ziel.

## 3 · Wechselhafter Tag

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-3-changeable-day-de-dark.png">
  <img alt="Wechselhafter Tag: Echtzeit-Override zwischen pv und minpv mit Totband" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-3-changeable-day-de-light.png" width="760">
</picture>

Der Echtzeit-Override überbrückt kleinen Überschuss mit Mindeststrom und nutzt ein Totband gegen Flattern.

## 4 · Defizit zu groß: Fristdruck

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-4-deadline-now-de-dark.png">
  <img alt="Fristdruck: now nur, wenn das Ziel sonst nicht erreichbar wäre" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-4-deadline-now-de-light.png" width="760">
</picture>

`now` erscheint nur, wenn der Mindeststrom die Frist nicht schafft. Die Haltezeit hält es dann bis zum Ziel.

## 5 · Sofort-Bedarf

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-5-immediate-need-de-dark.png">
  <img alt="Sofort-Bedarf: erst sanft, now nur bei zu großem Rückstand" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-5-immediate-need-de-light.png" width="760">
</picture>

Für den heute fälligen Teil des Bedarfs gilt ein kurzer Horizont. Eine Unterdeckung wird deshalb zuerst sanft nachgeladen.

## 6 · Wochen-Vollladung

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-6-weekly-full-charge-de-dark.png">
  <img alt="Wochen-Vollladung: Ziel 100 %, am Abend minpv, Ende bei 98 %" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-6-weekly-full-charge-de-light.png" width="760">
</picture>

Die Wochen-Vollladung setzt Ziel und Modus. Sie nutzt nie `now`.

## 7 · Wenn die Steuerung nicht eingreift

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-7-pauses-de-dark.png">
  <img alt="Wenn die Steuerung nicht eingreift: Urlaub, manueller Modus, abgesteckt, aus, evcc weg" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/charge-control/charge-control-7-pauses-de-light.png" width="760">
</picture>

Pausen und manuelle Eingriffe werden respektiert.

## Siehe auch

- [Automatische evcc-Modus-Steuerung](Automatic-evcc-Mode-Control-DE), besonders [Puffer in km](Automatic-evcc-Mode-Control-DE#puffer-in-km) und [Sanftes Nachladen](Automatic-evcc-Mode-Control-DE#sanftes-nachladen)
- [Sensoren & Entitäten](Sensors-and-Entities-DE) für die Attribute in den Chips
- [Nutzungsprofil & Recency-Weighting](Usage-Profile-Deep-Dive-DE)

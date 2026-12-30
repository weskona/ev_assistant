[🇬🇧 English](How-It-Works) · 🇩🇪 Deutsch

# So funktioniert EV Assistant: die Diagramme

Sieben Diagramme erklären, wie EV Assistant aus wenigen Home-Assistant-Entitäten Erkennung, Fahrtenbuch, Kostenkennzahlen und eine evcc-Empfehlung macht. Jedes Diagramm ergänzt eine Textseite, die darunter verlinkt ist. Die Logik der Ladesteuerung über einen Tag zeigt [Ladesteuerung: ein Tag in Diagrammen](Charge-Control-Day-Walkthrough-DE).

Alle Diagramme gibt es in einer hellen und einer dunklen Variante, dein GitHub-Theme wählt automatisch. Die Logik entspricht Version 0.99.53.

## Überblick

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-1-overview-de-dark.png">
  <img alt="Überblick: was gelesen wird, was im Inneren passiert und was du bekommst" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-1-overview-de-light.png" width="760">
</picture>

Von oben nach unten lesen: was hineingeht, was im Inneren passiert, was herauskommt. Mehr zum Aufbau des Codes: [Architektur & Mitwirken](Architecture-and-Contributing-DE).

## Fremdladungs-Erkennung

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-2-external-charge-de-dark.png">
  <img alt="Fremdladungs-Erkennung als Ablauf aus fünf Zuständen" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-2-external-charge-de-light.png" width="760">
</picture>

Jeder Parameter steht im [Tiefen Einblick zur Fremdladungserkennung](External-Charge-Detection-Deep-Dive-DE).

## Fahrtenbuch

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-3-trip-log-de-dark.png">
  <img alt="Fahrtenbuch-Erkennung: von Stehen über Fahrt zum Eintrag" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-3-trip-log-de-light.png" width="760">
</picture>

Die zugehörigen Sensoren stehen unter [Sensoren & Entitäten](Sensors-and-Entities-DE).

Seit 1.1.3 beginnt eine Fahrt mit dem SoC vom Ende der vorigen Fahrt (nach einer eventuellen Korrektur) oder nach der letzten Ladung dazwischen, statt mit dem SoC in dem Moment, in dem die erste Kilometerstand-Änderung bemerkt wurde (Fahrzeuge, die den SoC spät oder gebündelt melden, starteten eine kurze Fahrt sonst mit einem Wert, der ihre ersten Kilometer schon enthielt, sodass sie 0 kWh zeigte). Ein SoC-Abfall im Stand zählt zur neuen Fahrt, wenn er jünger als 2 Stunden ist (Vorklimatisierung, erste Strecke); ein älterer Abfall gilt als Standby-Verlust. Die späte SoC-Korrektur am Fahrtende (ein Abfall bis 1,5 Prozentpunkte) greift nur noch innerhalb von 45 Minuten nach der Fahrt (vorher 24 Stunden). Schon falsch erfasste Fahrten werden nicht automatisch repariert.

## Nutzungsprofil

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-4-usage-profile-de-dark.png">
  <img alt="Nutzungsprofil: Quellen, Live-SoC-Verfolgung, gleitendes Fenster und Steckerprofil" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-4-usage-profile-de-light.png" width="760">
</picture>

Das Modell steht ausführlich im [Tiefen Einblick zum Nutzungsprofil](Usage-Profile-Deep-Dive-DE), die Verwendung in der [Modus-Steuerung](Automatic-evcc-Mode-Control-DE).

## Von den Messdaten zu den Kennzahlen

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-5-key-figures-de-dark.png">
  <img alt="Von Eingaben über laufende Summen zu den Kennzahlen" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-5-key-figures-de-light.png" width="760">
</picture>

Alle Kennzahlen mit Attributen findest du in [Sensoren & Entitäten](Sensors-and-Entities-DE).

## Speicherung

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-6-storage-de-dark.png">
  <img alt="Speicherung: Hauptspeicher, Archiv, laufende Summen, Protokoll, Bild und Backup" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/how-it-works/how-it-works-6-storage-de-light.png" width="760">
</picture>

Mehr zur Aufbewahrung unter [Datenhaltung](Sensors-and-Entities-DE), zum Backup beim Dienst `export_backup` in [Dienste](Services-DE).

## Das Panel

<img alt="Das Glow-Panel: vier Seiten (Übersicht, Profil & Analyse, Laden & Kosten, Einstellungen)" src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/uebersicht.png" width="760">

Jede Seite ausführlich: [Panel-Rundgang](Panel-Tour-DE).

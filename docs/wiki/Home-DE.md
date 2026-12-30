[🇬🇧 English](Home) · 🇩🇪 Deutsch

# EV Assistant Wiki

Die vollständige Dokumentation für EV Assistant lebt hier. Die [README](https://github.com/weskona/ev_assistant/blob/main/README.de.md#readme) bleibt bewusst schlank — Funktionen, Installation, und ein kurzer Verweis auf diese Seiten. Am besten mit **Konfiguration** starten, wenn ihr die Integration zum ersten Mal einrichtet.

**Status:** stabil seit 1.0.0 — Dienste, Sensor-IDs und -Attribute, Konfigurationsschlüssel und WebSocket-Befehle ändern sich nur mit der nächsten Hauptversion inkompatibel, siehe [FAQ / Fehlersuche](FAQ-Troubleshooting-DE#stabilitätszusage-seit-100).

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/uebersicht.png" alt="Übersicht des Glow-Panels" width="100%">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/profil-analyse.png" alt="Profil & Analyse" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/laden-kosten.png" alt="Laden & Kosten" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/einstellungen.png" alt="Einstellungen und Wartung" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/menu-lademodus.png" alt="Lademodus-Menü" width="49%">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/dlg-ladungen.png" alt="Dialog Alle Ladungen" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/dlg-fahrten.png" alt="Dialog Alle Fahrten" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/dlg-autarkie.png" alt="Dialog Autarkie" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/dlg-bestaetigen.png" alt="Fremdladung bestätigen" width="49%">
</p>

<p align="center">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/handy.png" alt="Handy-Ansicht" width="49%">
  <img src="https://raw.githubusercontent.com/wiki/weskona/ev_assistant/images/glow/handy-kosten.png" alt="Kosten auf dem Handy" width="49%">
</p>

_Demodaten aus dem Projekt der Glow-Karte._

## Referenz

- **[Konfiguration](Configuration-DE)** — der komplette 9-Schritte-Einrichtungs-Flow, jede Option erklärt.
- **[Sensoren & Entitäten](Sensors-and-Entities-DE)** — jeder Sensor/Binärsensor dieser Integration, mit allen Attributen.
- **[Dienste](Services-DE)** — jeder Service-Aufruf, mit Parametern.
- **[Panel-Rundgang](Panel-Tour-DE)** — ein Rundgang durch das Seitenleisten-Panel (die Glow-Karte): ihre vier Seiten und was aus dem klassischen Panel wurde.
- **[So funktioniert es (Diagramme)](How-It-Works-DE)** — sieben Diagramme: Überblick, Lade- und Fahrterkennung, Nutzungsprofil, Kennzahlen, Speicherung und Panel.

## Tiefere Einblicke

- **[Automatische evcc-Modus-Steuerung](Automatic-evcc-Mode-Control-DE)** — wie die `pv`/`now`-Tages-Basis-Entscheidung, die PV-Überschuss-Anrechnung, die Echtzeit-Übersteuerung samt wirtschaftlicher Kappung, die Speicher-Priorität und der Ladeplan zusammenspielen, mit durchgerechneten Beispielen.
- **[Ladesteuerung: ein Tag in Diagrammen](Charge-Control-Day-Walkthrough-DE)** — dieselbe Logik als Zeitleisten: ein Diagramm je Situation, mit allen Moduswechseln.
- **[Fremdladungserkennung](External-Charge-Detection-Deep-Dive-DE)** — die exakte Zustandsmaschine hinter `ChargeDetector`: Sitzung starten/beenden, der Rekuperations-Schutz, das Zusammenführen fälschlich aufgeteilter Sitzungen und die Plausibilitätsprüfungen.
- **[Nutzungsprofil & Recency-Weighting](Usage-Profile-Deep-Dive-DE)** — Live-SoC-Ratchet vs. Fahrtenbuch, das gleitende 8-Tage-Fenster-Modell, Urlaubs-Ausschluss und die Migration bestehender Installationen.
- **[Tipps und Tricks](Tips-and-Tricks-DE)** — Home-Assistant-Kniffe, die eine echte Grenze von EV Assistant umgehen, z.B. mehrere mögliche Fahrer bei der Fahrt-Ortserkennung ohne jede Code-Änderung.
- **[Architektur & Mitwirken](Architecture-and-Contributing-DE)** — die Modul-Struktur, warum die Trennung engine/coordinator wichtig ist, und eine Schritt-für-Schritt-Anleitung zum Hinzufügen eines neuen Sensors.
- **[FAQ / Fehlersuche](FAQ-Troubleshooting-DE)** — Einrichtungsprobleme sowie Verhaltensfragen, die aufkommen, sobald die automatische evcc-Steuerung läuft, z.B. „warum lädt das Auto gerade", „warum wurde nachts aus dem Netz geladen statt auf PV zu warten", „evcc zeigt `smart` statt `pv` an, ist das ein Bug".

## Weitere Ressourcen

- [CHANGELOG](https://github.com/weskona/ev_assistant/blob/main/CHANGELOG.md) — was sich in welcher Version geändert hat.
- [Issues](https://github.com/weskona/ev_assistant/issues) — Bug-Reports und Feature-Wünsche.
- [README (Deutsch)](https://github.com/weskona/ev_assistant/blob/main/README.de.md) — die deutsche Spiegelung der Haupt-README.

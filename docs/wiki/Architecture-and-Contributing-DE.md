[🇬🇧 English](Architecture-and-Contributing) · 🇩🇪 Deutsch

# Architektur & Mitwirken

Eine Tour durch die Struktur der Codebase, für alle, die den Code lesen oder etwas beitragen möchten. Für PR-Mechanik und die beiden Kern-Code-Konventionen (Docstrings erklären das *Warum*, externe Abhängigkeiten degradieren graziös) zuerst [CONTRIBUTING.md](https://github.com/weskona/ev_assistant/blob/main/CONTRIBUTING.md) lesen — diese Seite geht tiefer darauf ein, *warum* die Codebase so aufgebaut ist, und zeigt Schritt für Schritt, wie man etwas Neues hinzufügt.

## Die Modul-Struktur

| Datei | Rolle |
|---|---|
| `engine.py` | **Ausschließlich reine Logik.** Keine Home-Assistant-Importe, kein I/O. Jede Berechnung — Ladungserkennung, Modus-Entscheidungen, Kostenrechnung, Nutzungsprofil-Fenster — lebt hier als reine Funktionen/Klassen auf reinen Werten. Das macht sie erschöpfend unit-testbar, ohne eine echte Home-Assistant-Instanz hochzufahren. |
| `coordinator.py` | **Die HA-Anbindung.** `EvAssistantCoordinator` liest konfigurierte Entitäten, ruft für jede Entscheidung `engine.py` auf, speichert Zustand (`homeassistant.helpers.storage.Store`) und stellt Services bereit. Mit Abstand die größte Datei, auch wenn Teile ausgelagert sind (nächste Zeile) — der einzige Ort, der tatsächlich mit Home Assistant, evcc und der Festplatte spricht. |
| `data_transfer.py` / `maintenance.py` / `charge_cards.py` / `leasing.py` / `notifications.py` | **Aus `coordinator.py` ausgelagert** (vor 1.0): Fahrtenbuch-Import/-Export und Backup/Wiederherstellen (`DataTransfer`), Wartungsplan (`Maintenance`), Ladekarten (`ChargeCards`), Leasing-Kilometerbudget (`Leasing`), Push- und persistente Benachrichtigungen (`Notifications`). Jede Klasse hält keinen eigenen Zustand, nur einen Verweis auf den Coordinator („host“); der Zustand bleibt im Coordinator, der alle diese Methoden mit gleichem Namen und gleicher Signatur behält und nur durchreicht. |
| `sensor.py` / `binary_sensor.py` | Dünne `SensorEntity`/`BinarySensorEntity`-Unterklassen. Ein Sensor tut fast immer nur „eine Sache vom Coordinator lesen und formatieren" — die eigentliche Logik steckt im Coordinator, nicht in der Sensor-Klasse. |
| `entity.py` | Die gemeinsame `EvAssistantEntity`-Basisklasse (Geräte-Gruppierung über `DeviceInfo`). |
| `config_flow.py` | Der 9-schrittige Einrichtungs-Flow und sein identisches Options-Flow-Gegenstück. |
| `const.py` | Jede `CONF_*`/`DEFAULT_*`-Konstante, jeweils mit einem Kommentar, was sie steuert und warum sie ggf. standardmäßig aus/optional ist. |
| `evcc_client.py` | Ein minimaler REST-Client für evccs eigene `/api/state`/`/api/sessions` — keine evcc-spezifische Logik über das reine Abrufen hinaus, degradiert bei jedem Fehler auf `None`/`[]`. |
| `diagnostics.py` / `websocket_api.py` | Unterstützung für den Diagnose-Download bzw. die Websocket-Befehle des Panels. |
| `frontend/ev-assistant-glow-panel.js` / `frontend/mg-car-dashboard.js` | Das Seitenleisten-Panel: ein kleines Wrapper-Custom-Element, das die Glow-Karte einbettet. Die Kartendatei ist eine Kopie eines gepinnten Releases von [glow-dashboard](https://github.com/deepblue120/glow-dashboard) (`frontend/GLOW_VERSION`), wird per Workflow synchronisiert und nie von Hand bearbeitet; der Wrapper reicht die Panel-Konfiguration (`api_version`) an sie weiter. |

## Warum die Trennung engine/coordinator in der Praxis wichtig ist

Beim Beheben eines Bugs oder Hinzufügen eines Features zuerst fragen: *ist das eine Entscheidung, oder ist das Verrohrung?* Eine Entscheidung (soll der Modus `pv` oder `minpv` sein, ist dieses SoC-Delta plausibel, was ist der typische Bedarf für morgen) gehört als reine Funktion mit eigenen Unit-Tests in `tests/test_engine.py` nach `engine.py`. Verrohrung (welche Entität gelesen wird, wann die Entscheidungsfunktion aufgerufen wird, was gespeichert wird) gehört nach `coordinator.py`, getestet auf HA-Ebene in `tests/ha/*.py`.

Diese Trennung sauber zu halten ist, was `tests/test_engine.py` erlaubt, Hunderte Randfälle in Millisekunden zu testen, ganz ohne HA-Instanz — und ist das Erste, wogegen ein Code-Review Einspruch erhebt, wenn ein PR echte Entscheidungslogik direkt in `coordinator.py` einbaut statt sie auszulagern.

## Tests

- **`tests/test_engine.py`** — reine `engine.py`-Logik. Kein `hass`-Fixture nötig, läuft als reines Python.
- **`tests/ha/*.py`** — HA-Anbindung, eine Datei je Themenbereich (z.B. `test_evcc_mode_control.py`, `test_urlaub_ausreisser.py`). Nutzt `pytest-homeassistant-custom-component` mit `MockConfigEntry`; fast jede Datei hat oben ihren eigenen kleinen `_make_coordinator(hass, coordinators, entry_id, options=None)`-Helfer.

**Wichtig:** alles, was `custom_components.ev_assistant.*` per Punkt-Pfad importiert, ist erst importierbar, NACHDEM das `hass`-Fixture gelaufen ist (das macht die Custom-Integration in der Testumgebung erst auffindbar) — dieser Import gehört immer in eine Testfunktion, niemals auf Modulebene. Ein Import auf Modulebene funktioniert lokal zufällig (falls das Arbeitsverzeichnis zufällig einen echten `custom_components/`-Ordner enthält), schlägt aber in der CI fehl.

Alles zusammen laufen lassen mit:

```bash
ruff check .
pytest tests -q
```

**End-to-End in einer echten HA-Instanz (kein Auto nötig):**
- Fremdladung: `ev_assistant.simulate_event` mit `config_entry_id`, `soc_start: 32`, `soc_end: 74` aufrufen. Erwartet eine Benachrichtigung und `binary_sensor ... External Charge Detection Open` schaltet ein. Über das Panel bestätigen.
- Fahrt: `ev_assistant.simulate_trip` mit `config_entry_id`, `km: 12.5` aufrufen. Über das Panel bestätigen, dann `export_fahrtenbuch` aufrufen (Entwicklerwerkzeuge → Aktionen, mit Antwort) und den CSV-Text in der Antwort prüfen.

## Schritt für Schritt: einen neuen Sensor hinzufügen

1. **Entscheiden, wo die Logik lebt.** Ist es eine echte neue Berechnung, zuerst eine reine Funktion in `engine.py` mit Tests in `tests/test_engine.py` hinzufügen.
2. **Eine Coordinator-Methode** in `coordinator.py` ergänzen, die die benötigten Entitäten/Zustände sammelt und `engine.py` aufruft. HA-Level-Tests in der passenden `tests/ha/*.py`-Datei (oder einer neuen) ergänzen. Wer eine ausgelagerte Methode ändert (siehe Modultabelle), ändert sie in der Klasse; der Durchreicher im Coordinator bleibt unverändert, `tests/ha/test_split_delegates.py` prüft Signatur und Weiterleitung.
3. **Die Sensor-Klasse** in `sensor.py` hinzufügen: Unterklasse von `EvAssistantEntity, SensorEntity`, `_attr_translation_key` setzen, `__init__(self, coordinator, entry): super().__init__(coordinator, entry, "euer_key")` und eine `native_value`-Property implementieren (sowie `extra_state_attributes`, falls nötig). Die Instanz in der Liste in `async_setup_entry` registrieren.
4. **Übersetzungen ergänzen**: denselben `"euer_key": {"name": "..."}`-Eintrag unter `entity.sensor` in `strings.json`, `translations/de.json` UND `translations/en.json` — alle drei, sonst zeigt die Entität nur ihren rohen Key als Namen.
5. **Dokumentieren**: eine Zeile auf der Wiki-Seite [Sensoren & Entitäten](Sensors-and-Entities-DE) (Englisch UND Deutsch), und ein `CHANGELOG.md`-Eintrag (Root **und** die Kopie unter `custom_components/ev_assistant/CHANGELOG.md` — dieses Projekt hält bewusst zwei synchrone Kopien, da HACS die verschachtelte liest).
6. **`ruff check .` und `pytest tests -q`** vor dem Öffnen des PRs laufen lassen.

## Stabile Schnittstellen (seit 1.0.0)

Seit 1.0.0 ändern sich die Dienste und ihre Parameter, die Unique-IDs und dokumentierten Attribute der Sensoren, die Config-Flow- und Optionsschlüssel und die WebSocket-Befehle `ev_assistant/*` nur mit der nächsten Hauptversion inkompatibel. [docs/stable-interfaces.de.md](https://github.com/weskona/ev_assistant/blob/main/docs/stable-interfaces.de.md) wird von `.github/scripts/gen_interfaces.py` aus dem Code erzeugt, und ein Test schlägt fehl, wenn Code und diese Seite voneinander abweichen. Wer einen Dienst, ein Feld oder eine Entität hinzufügt, umbenennt oder entfernt, führt das Skript aus und prüft den Diff: Ein entfernter oder umbenannter Eintrag ist ein inkompatibler Bruch und braucht eine Hauptversion und einen CHANGELOG-Eintrag. Additive Änderungen (neue Dienste, optionale Felder, Entitäten, Attribute, Konfigurationsschlüssel mit Standardwert) sind erlaubt. Siehe auch [FAQ / Fehlersuche](FAQ-Troubleshooting-DE#stabilitätszusage-seit-100).

## Deployment-Hinweis (nur für den Maintainer, für einen PR nicht relevant)

Releases werden per Tag ausgelöst (`vX.Y.Z` → GitHub Actions baut `ev_assistant.zip` und legt ein Release an). Seit 0.99.60 wird der Tag automatisch angelegt: Nach einem Merge auf `main`, der die Version in `manifest.json` erhöht, wartet `auto-tag.yml` auf ein grünes `Validate` für diesen Commit, prüft, dass beide `CHANGELOG.md` einen Abschnitt `## [X.Y.Z]` haben, setzt den Tag (nur stabile Versionen `X.Y.Z`) und startet `release.yml` per `workflow_dispatch` auf dem Tag (ein mit dem eingebauten Token gepushter Tag löst andere Workflows nicht von selbst aus). Merges ohne Versionsbump, etwa die Glow-Karten-Syncs, erzeugen nichts. Die Version erhöhen und den CHANGELOG-Eintrag schreiben bleibt Handarbeit; ein von Hand gepushter Tag funktioniert wie bisher. Bei einem Release, das mehrere Versionen gebündelt enthält, wird der GitHub-Release-Body danach per Patch um alle gebündelten `CHANGELOG.md`-Abschnitte ergänzt, da das automatisch angelegte Release standardmäßig nur die eine Version des gepushten Tags enthält.

**Release-Guard:** Vor dem Veröffentlichen prüft `.github/scripts/check_release.py`, dass `manifest.json` existiert, nicht leer und valides JSON mit `domain`/`name`/`version` ist, dass `version` dem Tag ohne `v` entspricht (Suffix-Tags wie `v0.99.42-glow.2` werden komplett verglichen), dass `hacs.json` gültig ist und dass `CHANGELOG.md` einen Abschnitt für die Version hat (Fehler bei stabilen Tags, Warnung bei Pre-Releases). `release.yml` ruft es gegen den Checkout und nochmals gegen die fertige `ev_assistant.zip` auf, nach hassfest, Ruff und pytest (`validate.yml` wird wiederverwendet; die HACS-Prüfung entfällt im Tag-Kontext, weil sie ohnehin bei jedem Push auf `main` läuft). Seit 0.99.59 schlägt es außerdem fehl, wenn in der Zip ein Panel-Modul, die Glow-Karte oder `GLOW_VERSION` fehlt, und es verlangt, dass die beiden `CHANGELOG.md` identisch sind. Tests: `tests/test_check_release.py`.

**Kopie der Glow-Karte:** `frontend/mg-car-dashboard.js` ist eine unveränderte Kopie aus [deepblue120/glow-dashboard](https://github.com/deepblue120/glow-dashboard) beim Tag in `frontend/GLOW_VERSION`; sie wird hier nie bearbeitet (Änderungen gehören ins Upstream). `sync-glow.yml` öffnet einen Pull Request, wenn es einen neueren `v*`-Tag gibt (täglich und auf Abruf), und `glow-sync-check.yml` lässt einen Pull Request scheitern, dessen Kartendatei vom Tag abweicht. Seit 0.99.65 erhöht der PR zugleich die Patch-Version im Manifest und legt in beiden `CHANGELOG.md` einen Abschnitt `## [X.Y.Z]` an, sodass sein Merge das Release selbst erzeugt (`auto-tag.yml`); der CHANGELOG-Text ist nur die Kartenversion und kann im PR vor dem Merge ergänzt werden. Der Bump passiert nur, wenn die aktuelle Version schon getaggt ist. Bewegt sich `main`, während ein Sync-PR offen ist (Konflikt in Manifest und CHANGELOG), baut ein erneuter Lauf von `Sync Glow card` den PR aus dem aktuellen `main` neu.

"""Konstanten fuer die ev_assistant Integration."""

DOMAIN = "ev_assistant"
PLATFORMS = ["sensor", "binary_sensor", "image"]

# Config / Options Keys
# Pro Signal: eine HA-Entitaet, optional per Template umgerechnet (z.B. andere
# Einheit). Templates bleiben nuetzlich unabhaengig von der Quelle, MQTT-Topics
# als Alternative wurden entfernt (siehe CHANGELOG). Die *_TEMPLATE-Keys sind
# absichtlich in keinem der 7 Config-Flow-Schritte als Feld vorhanden (wie
# z.B. EFF_MIN_SOC_DELTA unten, um die Formulare nicht mit Nischen-Reglern zu
# ueberladen) -- nur per direkter entry.data-Bearbeitung erreichbar, fuer den
# seltenen Fall einer Quell-Entitaet mit unpassender Einheit/Skalierung.
# Ohne gesetztes Template greift ueberall DEFAULT_TEMPLATE ("{{ value }}").
CONF_SOC_ENTITY = "soc_entity"
CONF_SOC_TEMPLATE = "soc_template"
CONF_HOME_ENTITY = "home_entity"
CONF_HOME_TEMPLATE = "home_template"
CONF_POWER_ENTITY = "power_entity"
CONF_POWER_TEMPLATE = "power_template"
CONF_WALLBOX_ENERGY_ENTITY = "wallbox_energy_entity"
CONF_WALLBOX_ENERGY_TEMPLATE = "wallbox_energy_template"
# Optional, nur fuer den generischen (nicht-evcc) Live-Status der Wallbox-
# Karte (siehe coordinator.py::home_generic_live_attrs()): eigene Status-
# Sensoren der Wallbox selbst, falls vorhanden -- ersetzen dann die sonst
# aus CONF_HOME_ENTITY/CONF_PLUG_ENTITY abgeleitete Heuristik (Nutzerwunsch
# 2026-09-28: "im schritt wallbox, sensoren auswaehlbar machen die den
# status zeigen"). Beide rein optional, unabhaengig voneinander nutzbar.
CONF_WALLBOX_CONNECTED_ENTITY = "wallbox_connected_entity"
CONF_WALLBOX_CHARGING_ENTITY = "wallbox_charging_entity"
# Optional, nur fuer das Haus-Nutzungsprofil der evcc-Modus-/SoC-Steuerung
# (siehe coordinator.py::_update_house_usage_profile()/_evcc_mode_targets()):
# kumulative Energiezaehler (kWh, state_class: total_increasing), analog
# CONF_WALLBOX_ENERGY_ENTITY. CONF_HOME_CONSUMPTION_ENTITY = Hausverbrauch
# OHNE Auto und OHNE Speicherladung (Pflicht, damit das Haus-Nutzungsprofil
# ueberhaupt aufgebaut wird). CONF_BATTERY_CHARGE_ENTITY = zusaetzlich, NUR
# falls ein Hausspeicher vorhanden ist UND dessen Ladeenergie NICHT bereits
# im Hausverbrauchszaehler enthalten ist (typischer Fall -- der Speicher
# haengt direkt am PV-/Netz-Pfad) -- rein additiv-optional.
CONF_HOME_CONSUMPTION_ENTITY = "home_consumption_entity"
CONF_BATTERY_CHARGE_ENTITY = "battery_charge_entity"
# Optional (Standard aus): Der Hausverbrauchszaehler misst den GESAMTverbrauch
# INKLUSIVE Wallbox. Dann wird die Wallbox-Energie (CONF_WALLBOX_ENERGY_ENTITY)
# vom Hausverbrauch abgezogen (Haus-Nutzungsprofil und Live-Tick der
# Heimladung). NICHT setzen, wenn der Zaehler nur den Netzbezug misst.
CONF_HOME_INCLUDES_WALLBOX = "home_includes_wallbox"
# Optional, fuer die Solaranteil-/Kosten-Schaetzung von Heim-Ladesessions OHNE
# evcc (siehe coordinator.py::_process_home_tick()/_set_home()) -- kumulativer
# kWh-Zaehlerstand der PV-ERZEUGUNG (NICHT Momentanleistung, Konsistenz mit
# CONF_HOME_CONSUMPTION_ENTITY/CONF_BATTERY_CHARGE_ENTITY oben), NICHT zu
# verwechseln mit CONF_PV_FORECAST_TODAY_REMAINING_ENTITY (Prognose fuer den
# Rest des Tages, evcc-Balancing) oder CONF_PV_FORECAST_ENTITY (Prognose fuer
# morgen, Reichweitenschaetzung) -- diese hier ist die tatsaechliche, bereits
# erzeugte Energie bis jetzt.
CONF_PV_GENERATION_ENTITY = "pv_generation_entity"
# Optional: Entitaet (input_boolean/switch/binary_sensor), die "an" waehrend
# Urlaub/laengerer Abwesenheit anzeigt (siehe coordinator.py::
# _urlaub_aktiv()). Betrifft NUR die Wochentags-Nutzungsprofile (Fahrzeug
# UND Haus) -- waehrend aktiv werden betroffene Tage GANZ ausgeschlossen
# (nicht als 0 gezaehlt) statt den Schnitt zu verzerren, und die evcc-
# Modus-/SoC-Schreibsteuerung pausiert (kein neues now/minpv erzwungen,
# bestehender evcc-/manueller Zustand bleibt unangetastet). Leer (Default)
# = Feature komplett inaktiv, heutiges Verhalten unveraendert. Unknown/
# unavailable wird als "nicht im Urlaub" behandelt (fail-safe, normal
# buchen) -- siehe _urlaub_aktiv().
CONF_URLAUB_ENTITY = "urlaub_entity"
# Optionaler Urlaubs-Kalender (calendar.*): jeder Termin gilt von seiner
# Startzeit bis zu seinem Ende als Urlaub (Zeitfenster, nicht ganze Tage --
# Fahrten VOR dem Start, z.B. ein halber Arbeitstag, zaehlen normal).
# Ganztaegige Termine decken ganze Tage ab. Wirkt zusaetzlich zum Schalter
# (CONF_URLAUB_ENTITY) und zu den im Panel gesetzten Urlaubstagen
# ("urlaub_zeitraeume"). Siehe coordinator.py::async_refresh_urlaub_kalender().
CONF_URLAUB_KALENDER_ENTITY = "urlaub_kalender_entity"
# Wie oft der Urlaubs-Kalender abgefragt wird, und das Abfragefenster
# (Tage zurueck/voraus): zurueck, weil Fahrten und Verbrauch Tage spaeter
# gebucht/bestaetigt werden koennen und dann das Zeitfenster kennen muessen.
URLAUB_KALENDER_REFRESH_MIN = 30
URLAUB_KALENDER_BACK_DAYS = 35
URLAUB_KALENDER_AHEAD_DAYS = 400
# Push-Benachrichtigungen: Zielgeraete (notify.*-Entitaeten der modernen,
# entity-basierten Notify-Plattform statt der alten "notify.<service>"-
# Aufrufe per Freitext) + welche Ereignisse ueberhaupt einen Push ausloesen
# sollen. Die persistent_notification im HA-Bereich "Benachrichtigungen"
# erscheint davon unabhaengig immer (siehe coordinator.py::_push()).
CONF_NOTIFY_ENTITIES = "notify_entities"
CONF_NOTIFY_EVENTS = "notify_events"

NOTIFY_EVENT_FREMDLADUNG = "fremdladung"
NOTIFY_EVENT_SOC_SCHWELLE = "soc_schwelle"
NOTIFY_EVENT_FAHRT = "fahrt"
NOTIFY_EVENT_TANKERKOENIG = "tankerkoenig"
NOTIFY_EVENT_LEASING = "leasing"
NOTIFY_EVENT_WARTUNG = "wartung"
NOTIFY_EVENTS = [
    NOTIFY_EVENT_FREMDLADUNG, NOTIFY_EVENT_SOC_SCHWELLE,
    NOTIFY_EVENT_FAHRT, NOTIFY_EVENT_TANKERKOENIG, NOTIFY_EVENT_LEASING,
    NOTIFY_EVENT_WARTUNG,
]
# Verhaelt sich wie vor Einfuehrung der Auswahl: nur Fremdladung loeste einen
# Push aus. Tupel statt Liste: DEFAULT_NOTIFY_EVENTS wird an vielen Stellen
# (mehrere Config Entries, jedes Mal derselbe Objektverweis) als Fallback-
# Wert zurueckgegeben -- ein Tupel schliesst aus, dass eine versehentliche
# In-Place-Mutation (z.B. .append()) diesen Fallback fuer alle Entries
# gleichzeitig verfaelscht. NOTIFY_EVENT_LEASING/NOTIFY_EVENT_WARTUNG bewusst
# NICHT enthalten -- jeder, der Leasing/Wartung einrichtet, soll die
# Benachrichtigung aktiv dazuwaehlen.
DEFAULT_NOTIFY_EVENTS = (NOTIFY_EVENT_FREMDLADUNG,)

# SoC-Schwellenwerte (%) fuer eine Benachrichtigung waehrend eines laufenden
# Ladevorgangs (Heim- ODER Fremdladung, siehe coordinator.py::
# _check_soc_thresholds()). Feste Auswahl statt Freitext, um krumme/
# widersinnige Werte auszuschliessen. Werte kommen als Strings aus dem
# SelectSelector zurueck und werden erst beim Auswerten zu int.
CONF_SOC_THRESHOLDS = "soc_thresholds"
SOC_THRESHOLD_OPTIONS = [50, 60, 70, 80, 90, 100]
# Tupel statt Liste: siehe Kommentar bei DEFAULT_NOTIFY_EVENTS.
DEFAULT_SOC_THRESHOLDS = ()
CONF_USABLE_KWH = "usable_kwh"
CONF_EFFICIENCY = "charge_efficiency"
CONF_POWER_IS_AC = "power_is_ac"
CONF_START_DELTA = "start_delta"
CONF_NOISE = "noise"
CONF_IDLE_TIMEOUT = "idle_timeout_s"
CONF_DROP_ENDS = "drop_ends"
# Optional: binaerer Stecker-/Connectivity-Sensor (device_class "plug" oder
# "connectivity"). Bestaetigt "ausgesteckt" beendet eine Fremdladung sofort
# statt ueber idle_timeout_s zu warten -- bestaetigt "eingesteckt" verhindert
# umgekehrt, dass idle_timeout_s eine durchgehende Ladung bei grob/langsam
# gemeldetem SoC faelschlich splittet (siehe engine.py::SignalDebouncer).
CONF_PLUG_ENTITY = "plug_entity"
CONF_PLUG_DEBOUNCE = "plug_debounce_s"
# Rekuperation (Bremsenergie-Rueckgewinnung waehrend der Fahrt) kann den SoC
# realistisch nur um wenige Prozentpunkte anheben. Ein SoC-Sprung ab dieser
# Groesse bei "bestaetigt ausgestecktem" Fahrzeug (siehe CONF_PLUG_ENTITY)
# ist mit ueberwiegender Wahrscheinlichkeit KEINE Rekuperation, sondern eine
# waehrend einer Erkennungsluecke (z.B. Telemetrie-Ausfall der Quell-
# Integration) VERPASSTE Fremdladung -- wird deshalb trotzdem als
# Ladungs-Start gewertet statt stillschweigend verworfen (siehe
# engine.py::ChargeDetector._update_idle()). Interne Heuristik, kein
# Config-Flow-Feld, analog TRIP_CONSUMPTION_MIN_KWH_100KM weiter unten.
IMPLAUSIBLE_REGEN_DELTA_PCT = 15.0
# Bei grober/lueckenhafter Leistungsmeldung (z.B. Stellantis-App: seltene,
# unregelmaessige Leistungs- UND SoC-Updates) integriert _integrate_power()
# ueber weite Luecken hinweg linear zwischen zwei zufaellig niedrigen
# Messpunkten -- das kann die tatsaechliche Ladeleistung um ein Vielfaches
# unterschaetzen (siehe engine.py::ChargeDetector._energy()), waehrend ein
# grosses SoC-Delta die Ladung plausibel belegt. Ab dieser Rate (Leistungs-
# Schaetzung / SoC-Schaetzung, beide in Batterie-kWh) gilt die Leistung als
# unplausibel niedrig und die SoC-Schaetzung wird stattdessen verwendet.
# 0.6 laesst der Leistungsmessung grosszuegig bis zu 40% Abweichung nach
# unten (z.B. durch eine ungenaue usable_kwh-Annahme), bevor sie verworfen
# wird -- der reale Feldfall (2.45 statt ~26 kWh, Verhaeltnis ca. 0.09)
# liegt weit darunter. Faellt NIE ein, wenn Leistung >= SoC-Schaetzung (der
# Fall "SoC grob, Leistung zuverlaessig" bleibt unveraendert). Interne
# Heuristik, kein Config-Flow-Feld, analog IMPLAUSIBLE_REGEN_DELTA_PCT.
IMPLAUSIBLE_POWER_RATIO = 0.6
# Deckel fuer die Trapez-Integration in _integrate_power(): eine Luecke
# zwischen zwei Leistungssamples, die laenger als dieser Wert ist, wird
# NICHT linear ueberbrueckt (Beitrag = 0 statt Trapezflaeche) -- eine derart
# lange Luecke ist keine verlaessliche Grundlage fuer eine Leistungsannahme
# ueber den gesamten Zeitraum. Grosszuegig gewaehlt (1h), um normal-grobe,
# aber noch brauchbare Meldefrequenzen (z.B. alle 15-20 Min.) nicht zu
# treffen -- wirkt nur bei echten Ausfaellen/sehr seltenen Updates.
MAX_POWER_GAP_S = 3600.0
# Rohe SoC-Werte mancher Fahrzeug-Quellen (z.B. WiCAN/CAN-Bus, siehe
# packages/eauto/soc.yaml) spiken gelegentlich (Wach-Fenster-Glitches,
# DC-Schnellladen zerlegt das Signal zeitweise) -- diese Spikes werden dort
# BEWUSST NICHT gefiltert, mit dem Kommentar "Die Absicherung gegen falsche
# Fremdladung passiert in ev_assistant (Anstiegsraten-Pruefung)". Bisher gab
# es diese allgemeine Pruefung tatsaechlich nicht -- nur den Spezialfall
# IMPLAUSIBLE_REGEN_DELTA_PCT (nur bei bestaetigt ausgestecktem Fahrzeug).
# Produktionsfall 2026-09-23: ein SoC-Sprung von 3 Prozentpunkten in 12
# Millisekunden und einer von 23 Prozentpunkten in 7 Sekunden wurden beide
# als abgeschlossene Fremdladung gewertet -- physikalisch unmoeglich (siehe
# engine.py::ChargeDetector._finalize()). Ab dieser impliziten Ladeleistung
# (kWh der erkannten Ladung / Dauer in Stunden) gilt eine Ladung als
# unplausibel und wird verworfen statt als Fremdladung gemeldet. 150 kW ist
# grosszuegig ueber jeder realistischen AC/DC-Ladeleistung fuer die hier
# unterstuetzten Fahrzeuge gewaehlt (>10x der schnellsten heute ueblichen
# DC-Ladeleistung), um KEINE echte, nur ungewoehnlich schnelle Ladung
# faelschlich zu verwerfen -- insbesondere nicht den in
# IMPLAUSIBLE_REGEN_DELTA_PCT dokumentierten Fall einer waehrend einer
# echten (Stunden langen) Telemetrie-Luecke verpassten, aber realen
# Fremdladung (dort ist die Dauer groß genug, dass die implizite Rate klein
# bleibt). Interne Heuristik, kein Config-Flow-Feld, analog
# IMPLAUSIBLE_REGEN_DELTA_PCT.
MAX_PLAUSIBLE_CHARGE_KW = 150.0
# Karenzzeit (s) nach dem Setup, in der eine fehlende Tankerkoenig-Preisquelle
# NICHT gemeldet wird und auf neue Registry-Eintraege/erste States gewartet
# wird (siehe coordinator.py::_wire_tankerkoenig_price()) -- beim HA-Start sind
# die Sensoren oft noch ohne State. Danach einmalige Meldung wie bisher.
TANKERKOENIG_GRACE_S = 600

# Fahrzeug-Eckdaten
CONF_VEHICLE_HERSTELLER = "vehicle_hersteller"
CONF_VEHICLE_MODELL = "vehicle_modell"
CONF_ERSTZULASSUNG = "erstzulassung"
CONF_ODO_ENTITY = "odo_entity"

# Lade-Modus: steuert NUR Sichtbarkeit (Panel-Tabs/Karten, welche Config-Flow-
# Schritte erscheinen) -- NICHT die Rechenlogik in engine.py. Ein reiner
# Fremdlader ist rechnerisch einfach der Fall, in dem die Heim-Aggregate 0
# sind (siehe coordinator.py::lade_modus()). "gemischt" ist Default UND der
# Wert, der fuer Bestandsinstallationen ohne gespeicherten CONF_LADE_MODUS
# ueberall gilt (siehe resolve_lade_modus() unten) -- fuer die aendert sich
# dadurch nichts.
CONF_LADE_MODUS = "lade_modus"
LADE_MODUS_NUR_ZUHAUSE = "nur_zuhause"
LADE_MODUS_GEMISCHT = "gemischt"
LADE_MODUS_NUR_AUSWAERTS = "nur_auswaerts"
LADE_MODUS_OPTIONS = (LADE_MODUS_NUR_ZUHAUSE, LADE_MODUS_GEMISCHT, LADE_MODUS_NUR_AUSWAERTS)
DEFAULT_LADE_MODUS = LADE_MODUS_GEMISCHT


def resolve_lade_modus(value) -> str:
    """Liefert einen gueltigen Lade-Modus fuer `value` (Rohwert aus
    entry.options/-.data). Fehlt er (Bestandsinstallationen vor Einfuehrung
    dieses Feldes) oder ist er kein bekannter Modus, gilt defensiv
    LADE_MODUS_GEMISCHT -- identisch zum bisherigen (impliziten) Verhalten,
    also keine Aenderung fuer Bestandsnutzer. Bewusst eine reine Funktion
    ohne HA-Import (wie der Rest von const.py), damit sie ohne HomeAssistant-
    Installation per pytest testbar ist -- anders als coordinator.py/
    config_flow.py, die HA-Importe ziehen. Zentral hier statt an jeder
    Lesestelle einzeln dupliziert, damit nur eine Stelle den Default kennen
    muss (siehe coordinator.py::lade_modus())."""
    return value if value in LADE_MODUS_OPTIONS else DEFAULT_LADE_MODUS


# Wie zuhause geladen wird -- steuert NUR, welcher Options-Flow-Schritt
# erscheint (Schritt "evcc" vs. neuer Schritt "heimladen"), NICHT die
# Rechenlogik selbst (die evcc-Modus-/SoC-Steuerung bleibt an
# CONF_EVCC_MODE_CONTROL_ENABLED haengen, unabhaengig davon). Jederzeit
# umschaltbar (Nutzerwunsch: "falls man mal von evcc weg will") -- Daten des
# jeweils inaktiven Pfads bleiben unter denselben CONF_-Schluesseln
# gespeichert, nur der Options-Flow zeigt sie nicht mehr an (ausblenden
# statt loeschen).
CONF_HOME_CHARGING_METHOD = "home_charging_method"
HOME_CHARGING_METHOD_EVCC = "evcc"
HOME_CHARGING_METHOD_GENERISCH = "generisch"
HOME_CHARGING_METHOD_OPTIONS = (HOME_CHARGING_METHOD_EVCC, HOME_CHARGING_METHOD_GENERISCH)


def resolve_home_charging_method(stored_value, evcc_host) -> str:
    """Liefert die aktive Heimladen-Methode. Bereits gespeicherter, gueltiger
    Wert hat Vorrang. Sonst (Bestandsinstallation vor Einfuehrung dieses
    Feldes, oder Erstinstallation) wird ein sinnvoller Default aus dem
    bereits vorhandenen CONF_EVCC_HOST abgeleitet: ist evcc bereits
    konfiguriert, war die Installation offensichtlich schon ein evcc-Nutzer
    (aendert sich dadurch nichts); ohne evcc_host gilt "generisch" (deckt
    Bestandsinstallationen OHNE evcc ab, ohne dass dort aktiv etwas
    umgestellt werden muss). Bewusst eine reine Funktion ohne HA-Import
    (analog resolve_lade_modus() oben)."""
    if stored_value in HOME_CHARGING_METHOD_OPTIONS:
        return stored_value
    return HOME_CHARGING_METHOD_EVCC if evcc_host else HOME_CHARGING_METHOD_GENERISCH


# Fahrtenbuch: Feinjustierung der Fahrten-Erkennung (engine.py::TripDetector),
# basiert auf derselben Kilometerstand-Entitaet (CONF_ODO_ENTITY oben).
CONF_TRIP_MIN_KM = "trip_min_km"
CONF_TRIP_IDLE_TIMEOUT = "trip_idle_timeout_s"
# Optional: person-/device_tracker-Entitaet (liefert eine Zonen-Objekt-ID,
# z.B. "home") ODER eine beliebige sensor-Entitaet (Zustand wird direkt als
# Ortsname verwendet, wenn er keiner Zone entspricht -- z.B. ein Fahrzeug-
# eigener Standort-/Adress-Sensor). Wird bei Fahrtbeginn/-ende als Start-/
# Ziel-Ort-VORSCHLAG gespeichert (log_trip bestaetigt/korrigiert weiterhin
# manuell -- siehe coordinator.py::_run_trip_detection).
CONF_GPS_ENTITY = "gps_entity"
# Optional: binaerer Motor-/Fahr-Sensor ("Ready"/Zuendung/Motorlauf). Ergaenzt
# die odometerbasierte Fahrterkennung um ein zweites Signal fuer manche
# Hersteller-APIs, deren Kilometerstand zu grob/selten aktualisiert wird, um
# Fahrtbeginn/-ende daraus abzuleiten -- der Odometer bleibt trotzdem die
# einzige Quelle fuer die gefahrene Strecke (siehe engine.py::TripDetector).
CONF_MOTOR_ENTITY = "motor_entity"
CONF_MOTOR_DEBOUNCE = "motor_debounce_s"
# Optional: eine erkannte Fahrt wird sofort ins Fahrtenbuch uebernommen statt
# als "pending_trips"-Eintrag auf eine manuelle Bestaetigung mit Start-/
# Zielort zu warten (siehe coordinator.py::_handle_pending_trip). Start-/
# Zielort kommen dabei aus dem GPS-Ortsvorschlag (CONF_GPS_ENTITY), falls
# konfiguriert, sonst bleiben sie leer (spaeter per edit_trip nachtragbar).
CONF_TRIP_AUTO_CONFIRM = "trip_auto_confirm"
# Optional: Puffer (%) auf den historischen Wochentags-kWh-Bedarf beim
# Nutzungsprofil (siehe engine.py::weekday_usage_profile(),
# coordinator.py::usage_profile_tomorrow()) -- soll verhindern, dass ein
# leicht ueberdurchschnittlicher Tag den Akku knapp werden laesst.
CONF_USAGE_PROFILE_BUFFER_PCT = "usage_profile_buffer_pct"
# Seit 0.99.52 der eigentliche Puffer: FESTER km-Zuschlag (in kWh umgerechnet
# mit dem aktuellen Verbrauch, siehe engine.apply_usage_buffer()). Der %-Wert
# oben bleibt nur als Rueckfall bei unbekanntem Verbrauch erhalten.
CONF_USAGE_PROFILE_BUFFER_KM = "usage_profile_buffer_km"
# Optional: beliebige Sensor-Entitaet mit der PV-Ertragsprognose fuer morgen
# (kWh oder Wh, z.B. Solcast "Forecast Tomorrow" oder Forecast.Solar
# "Estimated Energy Production - Tomorrow") -- siehe
# coordinator.py::_pv_forecast_tomorrow_kwh(). Ohne sie vergleicht
# charge_before_pv_recommended() nur den aktuellen Akkustand gegen den
# morgigen Bedarf; mit ihr darf die morgen erwartete PV-Erzeugung eine
# Luecke schliessen, auch wenn der Akku allein nicht reicht.
CONF_PV_FORECAST_ENTITY = "pv_forecast_entity"
# Eigene, unabhaengige Entitaet fuer die evcc-Modus-/SoC-Steuerung (siehe
# coordinator.py::_pv_forecast_today_remaining_kwh()/_evcc_mode_targets()) --
# bewusst GETRENNT von CONF_PV_FORECAST_ENTITY: jenes liefert die Prognose
# fuer MORGEN (fuer die unveraenderte charge_before_pv_recommended()-
# Empfehlung), dieses hier die Rest-Prognose fuer HEUTE (z.B. Solcast
# "Forecast Remaining Today"). Unterschiedliche Zeitraeume, unterschiedliche
# Werte, nicht austauschbar.
CONF_PV_FORECAST_TODAY_REMAINING_ENTITY = "pv_forecast_today_remaining_entity"

# Optionale Aussentemperatur-Entitaet (Wetter-Integration oder beliebiger
# Temperatursensor) fuer temperaturabhaengige Verbrauchs-/Reichweiten-
# Auswertung -- siehe engine.temperature_bucket()/consumption_by_temp_bucket()
# sowie coordinator.py::_extract_temp()/range_estimate_km().
CONF_OUTSIDE_TEMP_ENTITY = "outside_temp_entity"
# Vorklimatisierung (Wunsch aus #92): drei optionale Verweise auf Entitaeten, die
# eine Hersteller-/Cloud-Integration des Fahrzeugs bereitstellt. ev_assistant
# fuehrt nichts selbst aus und liest nichts davon -- die Entity-IDs gehen nur in
# die Panel-Konfiguration (siehe __init__.py::_PANEL_SOURCE_ENTITY_KEYS), die
# Glow-Karte zeigt damit Status und Start-/Stopp-Buttons und loest die Buttons
# selbst ueber Home Assistant aus. Ohne diese Felder bleibt der Bereich in der
# Karte ausgeblendet (analog Leasing).
CONF_PRECONDITION_STATUS_ENTITY = "precondition_status_entity"
CONF_PRECONDITION_START_ENTITY = "precondition_start_entity"
CONF_PRECONDITION_STOP_ENTITY = "precondition_stop_entity"
# Baender in °C: (0, 10, 20) -> "<0°C", "0-10°C", "10-20°C", ">20°C".
TEMP_BUCKET_BOUNDARIES = (0.0, 10.0, 20.0)
# Hysterese (°C) um die Bandgrenzen: eine um die Grenze schwankende Aussentemperatur schaltet das
# Verbrauchsband nicht bei jeder Messung um (siehe engine.temperature_bucket_stable()).
TEMP_BUCKET_HYSTERESIS_C = 1.0
# Wie viele Fahrten mit bekannter Start-Temperatur mindestens in einem Band
# liegen muessen, bevor dessen Durchschnitt als verlaesslich gilt.
TEMP_BUCKET_MIN_SAMPLES = 3

# Leasing-Kilometerbudget (alle optional -- Leasing gilt als eingerichtet,
# sobald CONF_LEASING_INKL_KM und CONF_LEASING_END_DATUM beide gesetzt sind,
# siehe coordinator.py::leasing_stats()/engine.leasing_status()). Kein
# einzelnes Feld bekommt einen DEFAULT_-Wert: ein Vertrags-Kilometerstand,
# -datum oder -preis laesst sich nicht sinnvoll raten, anders als z.B.
# DEFAULT_TRIP_MIN_KM (eine Erkennungsschwelle mit vernuenftigem
# Universalwert). Datumsfelder als ISO-String (wie CONF_ERSTZULASSUNG).
CONF_LEASING_START_KM = "leasing_start_km"
CONF_LEASING_START_DATUM = "leasing_start_datum"
CONF_LEASING_END_DATUM = "leasing_end_datum"
CONF_LEASING_INKL_KM = "leasing_inkl_km"
CONF_LEASING_PREIS_MEHR_KM = "leasing_preis_mehr_km"
CONF_LEASING_PREIS_MINDER_KM = "leasing_preis_minder_km"
# Vertragliche Toleranz als FREIBETRAG (Issue #9): die ersten X km Abweichung
# vom Vertrags-km sind kostenfrei, berechnet wird nur der Teil darueber.
# Getrennt fuer Mehr- und Minderkilometer (wie das Preis-Paar), leer = 0 =
# bisheriges Verhalten. NICHT zu verwechseln mit LEASING_TOLERANZ_PCT unten
# (interner Rundungspuffer, kein Nutzerfeld). Freigrenzen-Vertraege (ab
# Ueberschreitung ALLE Mehr-km berechnet) werden nicht abgebildet.
CONF_LEASING_TOLERANZ_MEHR_KM = "leasing_toleranz_mehr_km"
CONF_LEASING_TOLERANZ_MINDER_KM = "leasing_toleranz_minder_km"
# Interne Schwellwerte fuer engine.leasing_status() -- keine Config-Flow-
# Felder, analog TEMP_BUCKET_MIN_SAMPLES/BATTERY_CAPACITY_MIN_SOC_DELTA.
LEASING_KNAPP_SCHWELLE_PCT = 90.0
LEASING_TOLERANZ_PCT = 2.0

# Kostenvergleich gegenueber einem Verbrenner (alle optional -- ohne sie
# bleiben die Ersparnis-Sensoren unbekannt statt einen Fehler zu werfen).
# Heimstrompreis UND Kraftstoffpreis: jeweils fester Wert ODER live-Entitaet
# (z.B. ein dynamischer Tarif- bzw. ein Tankstellenpreis-Sensor) -- die
# Entitaet hat Vorrang, wenn beides gesetzt ist. CONF_TANKERKOENIG_FUEL_TYPE
# hat wiederum Vorrang vor CONF_VERBRENNER_PRICE_ENTITY: ist eine Kraftstoff-
# sorte gewaehlt, ermittelt der Coordinator selbst die guenstigste offene
# Tankerkoenig-Station (siehe coordinator.py::_wire_tankerkoenig_price()) statt
# eine einzelne, manuell konfigurierte Preis-Entitaet zu lesen -- Nutzer koennen
# so zwischen "eigene Entitaet/fester Preis" und "automatisch aus Tankerkoenig"
# waehlen, je nachdem, ob das Feld gesetzt ist.
CONF_HOME_PRICE_KWH = "home_price_kwh"
CONF_HOME_PRICE_ENTITY = "home_price_entity"
# Einspeiseverguetung -- fester Wert ODER live-Entitaet, gleiches Muster/
# gleiche Prioritaet wie CONF_HOME_PRICE_KWH/-_ENTITY oben. Nur fuer die
# Solaranteil-/Kosten-Schaetzung von Heim-Ladesessions OHNE evcc gebraucht
# (siehe coordinator.py::_home_feedin_price()) -- mit evcc kommt der
# entsprechende Tarif stattdessen live aus evccs eigenem "tariffFeedIn".
CONF_HOME_FEEDIN_PRICE_KWH = "home_feedin_price_kwh"
CONF_HOME_FEEDIN_PRICE_ENTITY = "home_feedin_price_entity"
CONF_VERBRENNER_L_100KM = "verbrenner_l_100km"
CONF_VERBRENNER_PRICE_PER_LITER = "verbrenner_price_per_liter"
CONF_VERBRENNER_PRICE_ENTITY = "verbrenner_price_entity"
CONF_TANKERKOENIG_FUEL_TYPE = "tankerkoenig_fuel_type"
# Optional: Netzstrom-CO2-Intensitaet (g/kWh) fuer den CO2-Vergleich gegen
# den Verbrenner (siehe engine.py::calculate_co2_savings()). Fester Wert
# statt Live-Entitaet, anders als beim Kraftstoff-/Heimstrompreis -- die
# CO2-Intensitaet schwankt fuer die Zwecke dieses Vergleichs deutlich
# weniger stark als Preise und eine Live-Quelle (z.B. eine CO2-Signal-
# Integration) waere ein weiterer optionaler Konfigurationsschritt fuer
# einen Wert, der ohnehin nur eine grobe Schaetzung sein kann.
CONF_CO2_PER_KWH = "co2_per_kwh_g"

# Evcc-Fahrzeugname (String, kein Entity — muss dem "vehicle"-Feld in evcc's
# Ladelogbuch entsprechen), zum Filtern der Heimladen-Historie bei mehreren
# Fahrzeugen in evcc.
CONF_EVCC_VEHICLE_NAME      = "evcc_vehicle_name"

# Direkter evcc-Addon-Zugriff (REST-API, siehe evcc_client.py) statt der
# frueheren evcc_intg-Entity-Discovery: CONF_EVCC_HOST ist optional (evcc
# war schon vorher nur eine Anreicherung, kein Hard-Requirement fuer
# Heimladen -- siehe CONF_HOME_ENTITY), ohne ihn bleiben alle evcc-
# abgeleiteten Felder schlicht unavailable. Gesetzt sind alle Live-/
# Statistik-Felder (Ladeleistung, Modus, Tarife, PV/Netz/Batterie-Leistung,
# ...) feste JSON-Pfade in /api/state, keine konfigurierbaren Entity-IDs
# mehr. CONF_EVCC_LOADPOINT_TITLE waehlt den Loadpoint nur, wenn
# evcc mehr als einen konfiguriert hat (sonst wird der einzige automatisch
# verwendet) -- siehe coordinator.py::_current_loadpoint().
CONF_EVCC_HOST              = "evcc_host"
CONF_EVCC_LOADPOINT_TITLE   = "evcc_loadpoint_title"
# Optional, Default aus (siehe DEFAULT_EVCC_MODE_CONTROL_ENABLED): schaltet
# die automatische Steuerung von evccs Lademodus (pv/minpv/now) sowie Min-/
# Ziel-SoC anhand des Nutzungsprofils frei (siehe coordinator.py::
# _async_apply_evcc_mode_control()/_evcc_mode_targets()) -- rein additiv,
# ohne sie aendert sich am bisherigen Verhalten (nur Lese-/Anzeige-
# Empfehlungen wie charge_before_pv_recommended()) nichts.
CONF_EVCC_MODE_CONTROL_ENABLED = "evcc_mode_control_enabled"
# Optional, nur relevant bei aktiver evcc-Steuerung oben: Obergrenze fuer
# das taeglich profilbasierte Ziel-SoC (siehe coordinator.py::
# _evcc_mode_targets()), in Prozent (0-100) -- schuetzt die Fahrzeug-
# batterie vor taeglichem Vollladen, das laut vielen Herstellerempfehlungen
# die Batteriealterung beschleunigt (Nutzerwunsch 2026-09-29: "feld
# hinzufuegen mit der sich das soc ziel setzen laesst", Standard 80%).
# Wirkt auf das profilbasierte Tages-Ziel UND die Ueberschuss-Zielanhebung
# (siehe engine.apply_opportunistic_surplus_target()/ceiling_soc) -- NICHT
# auf die woechentliche Balancing-Vollladung (siehe CONF_WEEKLY_FULL_
# CHARGE_ENABLED/engine.apply_weekly_balancing_override()), die bewusst
# separat opt-in ist und genau deswegen gelegentlich eine echte
# 100%-Vollladung braucht (Zellbalancing).
CONF_EVCC_MODE_CONTROL_TARGET_SOC_MAX = "evcc_mode_control_target_soc_max"
# Sanftes Nachladen (0.99.53): "now" aus determine_evcc_mode() nur noch, wenn
# das Ziel sonst nicht erreichbar waere; der Bedarf "bis morgen" wird erst nach
# Sonnenuntergang mit minpv nachgeladen (siehe engine.evcc_now_entschaerfen()).
# Aus = exakt das bisherige Verhalten.
CONF_EVCC_SOFT_RECHARGE_ENABLED = "evcc_soft_recharge_enabled"
# Rueckfall-Abfahrtszeit ("HH:MM"), solange fuer den Wochentag keine
# belastbare Abfahrtsstatistik (plug_departure_profile frueh_roh) vorliegt.
CONF_EVCC_DEPARTURE_FALLBACK_TIME = "evcc_departure_fallback_time"
# Seit 0.99.61: Rueckfall ausschaltbar ("keine Frist" -- nur der PV-Ueberschuss
# entscheidet), Rueckfallzeit je Wochentag (leer = globale Zeit) und eine
# optionale Entitaet mit der naechsten Abfahrt (input_datetime, Zeitstempel-
# Sensor, Kalender, naechster Wecker). Reihenfolge der Quellen siehe
# engine.next_departure_deadline().
CONF_EVCC_DEPARTURE_FALLBACK_ENABLED = "evcc_departure_fallback_enabled"
CONF_EVCC_DEPARTURE_ENTITY = "evcc_departure_entity"
CONF_EVCC_DEPARTURE_FALLBACK_WEEKDAY = (
    "evcc_departure_fallback_mon", "evcc_departure_fallback_tue", "evcc_departure_fallback_wed",
    "evcc_departure_fallback_thu", "evcc_departure_fallback_fri", "evcc_departure_fallback_sat",
    "evcc_departure_fallback_sun",
)
DEFAULT_EVCC_DEPARTURE_FALLBACK_ENABLED = True
# Optional, nur relevant bei aktiver evcc-Steuerung oben: Mindestladeleistung
# der Wallbox, gegen die engine.apply_realtime_pv_override() den aktuellen
# PV-Ueberschuss (siehe coordinator.py::_evcc_realtime_pv_surplus_w()) prueft,
# um "pv" in Echtzeit auf "minpv" hochzustufen, wenn der Ueberschuss real,
# aber zu klein fuer reinen PV-Modus ist (sonst ungenutzt ins Netz). Default
# = 6A x 230V einphasig (die in evcc/IEC 61851 uebliche technische Mindest-
# ladeleistung); 3-phasig waere es 6A x 3 x 230V ~= 4140W -- je nachdem, ob
# die Wallbox (z.B. Warp3 Pro/e-Rifter) ein- oder dreiphasig angeschlossen
# ist. Rein additiv, wirkt nur ueber apply_realtime_pv_override(), aendert
# nichts, solange CONF_EVCC_MODE_CONTROL_ENABLED aus ist.
CONF_WALLBOX_MIN_POWER_W = "wallbox_min_power_w"
# Optional, nur relevant bei aktiver evcc-Steuerung UND gesetztem
# CONF_WALLBOX_MIN_POWER_W oben: wirtschaftliche Kappung fuer genau diese
# Echtzeit-Hochstufung auf "minpv" (siehe engine.apply_realtime_pv_
# override()/blended_charge_price()/min_solar_share_price_ceiling()) --
# als Mindest-Solaranteil in Prozent (0-100), NICHT als fester EUR/kWh-
# Wert. Nutzerwunsch 2026-09-24: "ich würde schon netzstrom dazu nehmen,
# aber nur wenn wirtschaftlich passt", dann praezisiert: "wenn doch die
# einspeiseverguetung und netzbezugskosten vorhanden sind, dann kann es
# doch automatisch berechnet werden ... bleibt es dynamisch, wenn man den
# netzkostensensor zentral aendert" -- die Mischpreis-Obergrenze wird
# daher bei JEDEM Zyklus live aus evccs eigenen Tarifen (tariffFeedIn/
# tariffGrid aus /api/state) neu berechnet, statt einmalig als Preis
# eingetragen zu werden; aendert sich der Tarif (z.B. Anbieterwechsel,
# dynamischer Tarif), passt sich die Schwelle automatisch mit an. Ohne
# diese Option (Default: nicht gesetzt) wird JEDER positive PV-
# Ueberschuss unter der Mindestladeleistung durch einen Netz-Zuschuss
# ergaenzt, unabhaengig vom Mischpreis -- PV-Strom ist dabei NICHT
# kostenlos, er kostet die entgangene Einspeiseverguetung. Braucht evccs
# eigene Live-Tarife -- fehlen die, bleibt die reine Watt-Schwelle von
# CONF_WALLBOX_MIN_POWER_W unveraendert wirksam.
CONF_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE = "evcc_realtime_override_min_solar_share"
# Optional, Default aus (siehe DEFAULT_EVCC_BATTERY_PRIORITY_ENABLED):
# schaltet die dynamische Steuerung von evccs "prioritySoc" (Speicher-
# Vorrang-Schwelle beim PV-Ueberschuss) anhand der Steckpraesenz des
# Fahrzeugs frei (siehe coordinator.py::_apply_battery_priority_for_
# vehicle_presence()). Nutzerbeobachtung 2026-09-23 (Vorfall Montag):
# mit fest prioritySoc=100 laedt evcc den Heimspeicher im PV-Modus IMMER
# zuerst komplett voll, bevor das Auto ueberhaupt Ueberschuss bekommt --
# fuhr das Auto (wie an dem Tag) genau dann los, wenn der Speicher voll
# wurde, bekam es praktisch nichts ab, und der Rest-Ueberschuss ging
# danach ungenutzt ins Netz. Nutzerentscheidung: waehrend das Auto
# angesteckt ist, soll ES Vorrang vor dem Speicher bekommen ("der
# speicher nimmt ja eh dann alles auf") -- rein additiv, ohne diese
# Option aendert sich am bisherigen (statischen) evcc-Verhalten nichts.
CONF_EVCC_BATTERY_PRIORITY_ENABLED = "evcc_battery_priority_enabled"
# Optional, Default aus (siehe DEFAULT_WEEKLY_FULL_CHARGE_ENABLED): woechentliche
# Vollladung fuers Zellbalancing -- ist sie aktiv und seit der letzten erreichten
# Vollladung (siehe VOLLLADUNG_SOC_THRESHOLD, coordinator.py::_maybe_mark_
# vollladung_erreicht()) mindestens CONF_WEEKLY_FULL_CHARGE_INTERVAL_DAYS
# vergangen, ueberstimmt _evcc_mode_targets() das profilbasierte Ziel mit
# Ziel-SoC=100/Modus=minpv (siehe engine.apply_weekly_balancing_override()).
# Steuert NUR Ziel-SoC + Modus -- WOHER der Ladestrom kommt (PV/Netz/Speicher)
# entscheidet weiterhin evcc selbst (Mindestladeleistung im "minpv"-Modus,
# Speicher-Entladesperre als evcc-eigene, vom Nutzer gesetzte Einstellung).
# Zusaetzlich per Panel-Schalter umschaltbar (siehe coordinator.py::
# async_set_weekly_full_charge_enabled()) -- ANDERS als der Puffer-Regler
# (CONF_USAGE_PROFILE_BUFFER_PCT/_usage_profile_buffer_pct(), reiner
# Laufzeit-Override) schreibt der Panel-Schalter hier direkt nach
# entry.data, damit der Options-Flow nie einen anderen Wert zeigt als
# zuletzt per Schalter gesetzt (Produktionsfeedback 2026-09-17) -- dafuer
# in Kauf genommen: ein kurzer Reload bei jeder Umschaltung, unkritisch
# fuer einen selten genutzten Schalter. Daher bewusst kein CONF_ fuers
# Intervall im Panel, nur dieser Schalter.
CONF_WEEKLY_FULL_CHARGE_ENABLED = "weekly_full_charge_enabled"
# Seltene Einstellung, nur im Options-Flow (nicht im Panel) -- wie oft eine
# faellige Balancing-Ladung wiederkehrt.
CONF_WEEKLY_FULL_CHARGE_INTERVAL_DAYS = "weekly_full_charge_interval_days"

DEFAULT_TEMPLATE = "{{ value }}"
DEFAULT_USABLE_KWH = 45.0
DEFAULT_EFFICIENCY = 0.88
DEFAULT_POWER_IS_AC = True
DEFAULT_START_DELTA = 1.0
DEFAULT_NOISE = 0.5
# Bestaetigungsfenster fuer engine.vehicle_discharge_update() -- ein SoC-
# Rueckgang wird erst gebucht, wenn ein zweiter, naher Messwert nach
# mindestens dieser Zeitspanne folgt (Schutz gegen kurzzeitige, stark
# abweichende SoC-Ausreisser mancher Fahrzeug-APIs, siehe dortigen
# Docstring). Nutzer-unsichtbar, keine Config-Option -- 60s liegt deutlich
# ueber den in der Praxis beobachteten Ausreissern (wenige Sekunden), aber
# weit unter der Dauer eines echten Standby-Rueckgangs.
VEHICLE_DISCHARGE_CONFIRM_SECONDS = 60.0

# Fenstergroesse (Anzahl letzter Vorkommen JE Wochentag) fuer das
# Nutzungsprofil (Fahrzeug: engine.py::append_recent_weekday_day()/
# weekday_profile_from_recent_days(), analog fuers Haus) -- Nutzerwunsch
# 2026-09-23: "recency-gewichtung ... passt sich schneller an geaendertes
# fahrverhalten an" statt eines traege reagierenden Lebenszeit-Durchschnitts.
# 8 (~2 Monate je Wochentag) gewaehlt statt z.B. 4 (~1 Monat): bei nur 4
# macht ein einzelner ungewoehnlicher Tag schon 25% des Schnitts aus,
# spuerbar wackelig -- 8 glaettet das deutlich, reagiert aber immer noch
# innerhalb weniger Wochen auf eine echte Verhaltensaenderung.
USAGE_PROFILE_WINDOW_DAYS = 8

# Steckerprofil / typische Morgen-Abfahrt (siehe coordinator.py::_update_plug_
# window(), engine.py::plug_departure_profile()). Reine Beobachtung, KEINE
# Anbindung an die Steuerung.
# Eintraege je Wochentag im Steckerprofil (eigenes Fenster, unabhaengig von
# USAGE_PROFILE_WINDOW_DAYS): ~3 Monate je Wochentag, damit die Statistik
# der Abfahrtszeit genug Messungen sieht.
PLUG_WINDOW_ENTRIES = 12
# So lange (Sekunden) muss das Fahrzeug durchgehend abgesteckt bleiben, bevor
# die Abfahrt bestaetigt wird (Wiederanstecken davor verwirft sie).
PLUG_DEPARTURE_CONFIRM_S = 600
# Nur Abfahrten in diesem Lokalzeit-Fenster zaehlen als Messung. Seit 0.99.61
# der ganze Tag (frueher 04-12 Uhr "Morgenabfahrt"): Mittags-, Spaet- und
# Nachtschicht lieferten sonst nie eine Messung und blieben beim Rueckfall.
# Sicher, weil fuer die Frist der FRUEHESTE gueltige Wert zaehlt.
PLUG_DEPARTURE_WINDOW_START_H = 0
PLUG_DEPARTURE_WINDOW_END_H = 24
# Ist die Luecke zwischen zwei erfolgreichen Ticks groesser als dieser Faktor
# mal das Poll-Intervall (evcc nicht erreichbar, HA-Neustart), gilt die dabei
# erkannte Flanke als unsicher.
PLUG_TICK_GAP_FACTOR = 3
# Ausreisser: |t - Median| > max(K * MAD, MIN_DEV_MIN Minuten).
PLUG_DEPARTURE_OUTLIER_K = 3.0
PLUG_DEPARTURE_MIN_DEV_MIN = 45
# Unter so vielen gueltigen Messungen je Wochentag: keine Zeit ("noch nicht
# belastbar"); Konfidenz (Anteil innerhalb MIN_DEV_MIN um den Median) darunter:
# "uneinheitlich".
PLUG_DEPARTURE_MIN_SAMPLES = 4
PLUG_DEPARTURE_CONSISTENCY_MIN = 0.6
# Ab so vielen Nicht-Ausreissern gilt als "frueh" das 10. Perzentil statt des
# fruehesten Einzelwerts.
PLUG_DEPARTURE_P10_MIN_N = 10
# Ist der Anteil der Ausreisser an den gueltigen Messungen eines Wochentags
# groesser als das, gilt er als "uneinheitlich" (keine typische Zeit): ein
# systematisch fruehes (oder spaetes) Drittel darf nicht hinter einem "ok" und
# einer typischen Zeit verschwinden. Bewusst EINE EIGENE Regel neben
# PLUG_DEPARTURE_CONSISTENCY_MIN (siehe engine.plug_departure_stats()).
PLUG_DEPARTURE_MAX_OUTLIER_SHARE = 0.25
DEFAULT_IDLE_TIMEOUT = 600.0
DEFAULT_DROP_ENDS = 1.0

# Plausibilitaetsband fuer aus SoC-Delta geschaetzten Fahrt-Verbrauch (siehe
# engine.is_plausible_trip_consumption) -- bewusst kein Config-Flow-Feld,
# analog EFF_MIN_SOC_DELTA: grobe interne Heuristik, keine Nutzer-Einstellung.
# Reichweite aus dem Live-SoC-Zaehler (siehe engine.live_soc_consumption_kwh_100km(),
# coordinator.py::_update_range_log()): Tage zaehlen ab RANGE_MIN_DAY_KM, ein
# Tag gilt fuer RANGE_WINDOW_DAYS Tage mit Halbwertszeit RANGE_HALF_LIFE_DAYS,
# die Aussentemperatur wirkt als glatter Kern (Breite RANGE_TEMP_SIGMA_C) statt
# in harten Baendern, unter RANGE_KERNEL_MIN_KM gewichteten km bei der aktuellen
# Temperatur entfaellt der Kern, unter RANGE_MIN_TOTAL_KM insgesamt gilt der
# Lebenszeit-Durchschnitt aus der Energiebilanz.
RANGE_MIN_DAY_KM = 15.0
RANGE_WINDOW_DAYS = 60
RANGE_HALF_LIFE_DAYS = 30.0
RANGE_TEMP_SIGMA_C = 4.0
RANGE_KERNEL_MIN_KM = 30.0
RANGE_MIN_TOTAL_KM = 80.0
RANGE_LOG_MAX_DAYS = 90
TRIP_CONSUMPTION_MIN_KWH_100KM = 8.0
TRIP_CONSUMPTION_MAX_KWH_100KM = 40.0
TRIP_CONSUMPTION_CHECK_MIN_KM = 5.0

# Nachtraegliche Fahrtende-SoC-Korrektur (siehe engine.trip_end_soc_
# correction()) -- aus echten Produktionsdaten kalibriert (Diagnose
# 2026-09-10): 47 von 54 beobachteten Ruecknahmen zwischen zwei Fahrten
# lagen bei maximal 1,5 Prozentpunkten, UNABHAENGIG von der Luecken-Dauer
# (5 Minuten bis ueber 20 Stunden) -- der SoC-Sensor meldet den finalen
# Wert am Fahrtende teils erst deutlich verzoegert. Echte, groessere
# Ereignisse (SoC-Glitch, unerkannte zweite Fahrt) zeigten sich klar
# getrennt ab 2,0 Prozentpunkten. Bewusst KEINE bestehende Config-Option
# (CONF_NOISE/CONF_TRIP_IDLE_TIMEOUT) wiederverwendet -- beide sind fuer
# einen anderen Zweck kalibriert: CONF_TRIP_IDLE_TIMEOUT (typisch 300s)
# haette nur 1 der 47 legitimen Faelle als Zeitfenster ueberstanden,
# CONF_NOISE (typisch 0.5) haette die Haelfte (alle mit genau -1.0)
# faelschlich ausgeschlossen. Das Zeitfenster bestimmt nur die Abdeckung
# (wie viele echte Faelle erwischt werden), NICHT die Sicherheit -- die
# liefert allein die Prozentpunkt-Schwelle, unabhaengig von der Dauer.
TRIP_END_SOC_CORRECTION_MAX_DELTA = 1.5
TRIP_END_SOC_CORRECTION_WINDOW_S = 2700.0
# Seit 1.1.3-beta.5 (Issue #135) nur noch 45 Minuten statt 24 Stunden: ein
# Rueckgang, der Stunden nach Fahrtende eintrifft, ist bei Sensoren mit
# gebuendelten Meldungen (ganze Prozent, ~15 Minuten, SoC und Kilometerstand im
# selben Paket) meist der Beginn der NAECHSTEN Fahrt (Vorkonditionierung, erstes
# Stueck der Fahrt) und gehoert dorthin -- siehe engine.trip_start_soc().
# Rueckschau fuer den Start-SoC einer Fahrt: Rueckgaenge im Stand, die juenger
# sind, zaehlen zur neuen Fahrt; aeltere (Standby-Verlust) nicht.
TRIP_START_SOC_LOOKBACK_S = 7200.0
# Laenge des gemerkten SoC-Verlaufs (Eintraege) fuer engine.trip_start_soc().
SOC_HISTORY_MAX_ENTRIES = 60

# AC/DC-Einordnung von Fremdladungen (siehe engine.ac_dc_breakdown()): es
# gibt kein direktes AC/DC-Signal im Fahrtenbuch, daher abgeleitet aus der
# Durchschnittsleistung je Ladung (kWh / Ladedauer). 3-phasiges AC-Laden
# erreicht realistisch nicht mehr als diesen Wert -- darueber gilt eine
# Ladung als DC (Schnellladen). Bewusst kein Config-Flow-Feld, analog
# TRIP_CONSUMPTION_MIN_KWH_100KM: grobe interne Heuristik. Nur fuer
# Fremdladungen -- Heimladen ist baulich praktisch immer AC.
AC_MAX_KW = 22.0

# Ab wann Detail-Eintraege aus "fahrten"/"history" in ein separates,
# unbegrenzt wachsendes Archiv wandern statt in der haeufig (bei praktisch
# jeder Coordinator-Aktualisierung) gespeicherten .storage-Datei zu bleiben
# (siehe coordinator.py::_async_truncate_lifetime_lists()) -- ueber mehrere
# Jahre Leasing wuerden sonst sowohl diese Datei als auch jeder ungecachte
# Voll-Scan unbegrenzt weiterwachsen. Bewusst konservativ hoch gewaehlt und
# kein Config-Flow-Feld (analog AC_MAX_KW). WICHTIG: kein Datenverlust --
# archivierte Eintraege bleiben vollstaendig erhalten und fliessen weiter
# in async_export_fahrtenbuch() ein; alle kumulativen Kennzahlen
# (Vollzyklen, Verbrauchs-/Temperaturband-/Wochentags-Schnitt, AC/DC-/
# Anbieter-Aufschluesselung) haengen NICHT an dieser Schwelle, sondern an
# separaten Lebenszeit-Baselines (siehe die *_totals-Felder in
# coordinator._empty_data()), die von der Kuerzung unberuehrt bleiben.
FAHRTEN_MAX_MONATE = 24
# Wie oft ein zunaechst als unplausibel verworfener Kilometerstand (Sprung
# > 1500 km oder Ruecksprung > 10 km) in Folge wiederkehren muss, bis er als
# neuer Stand uebernommen wird (siehe coordinator.py::_set_odo()).
ODO_ACCEPT_REPEATS = 3
HISTORY_MAX_MONATE = 24

# Wie lange das Ereignisprotokoll (coordinator._log_event()/self.data
# ["event_log"]) zurueckreicht, bevor die aeltesten Eintraege beim naechsten
# Schreibvorgang rausfallen -- bewusst kurz (Tage/Wochen, nicht Monate wie
# FAHRTEN_MAX_MONATE/HISTORY_MAX_MONATE oben): anders als Fahrten/Ladungen
# ist das hier ein reines Diagnose-Log fuer Bug-Reports (siehe
# async_export_event_log()), kein Datensatz mit eigenem Wert -- unbegrenztes
# Wachstum waere nur Speicher-Ballast ohne Nutzen. Nutzerwunsch 2026-09-26:
# "logs, die alles wiederspiegeln was zb zwei wochen lang passiert ist",
# "und einen restart überleben".
EVENT_LOG_MAX_AGE_DAYS = 14

# Naeherung fuer die Umrechnung "monatliche Grundgebuehr" -> laufende
# Tagesrate (siehe engine.ladekarte_accrued_cost()): eine echte
# Kartenabrechnung erfolgt in monatlichen Spruengen, nicht stetig -- hier
# bewusst als laufende Summe behandelt (Tage aktiv / Ø Monatslaenge *
# Gebuehr), damit sie sich wie jede andere Kostensumme in dieser App
# kontinuierlich mitzieht statt in Spruengen. 365.25/12 = Ø Kalendermonat
# inkl. Schaltjahren. Bewusst kein Config-Flow-Feld, analog AC_MAX_KW.
LADEKARTE_AVG_DAYS_PER_MONTH = 365.25 / 12

# Geschaetzte Akkukapazitaet aus Fremdladungen (siehe engine.battery_capacity_
# samples/estimate_battery_capacity_kwh) -- ebenfalls interne Heuristik, kein
# Config-Flow-Feld.
BATTERY_CAPACITY_MIN_SOC_DELTA = 20.0
BATTERY_CAPACITY_MAX_SAMPLES = 5
BATTERY_CAPACITY_MIN_SAMPLES = 2
# Wie viele Heim-Session-Kapazitaets-Stichproben dauerhaft aufbewahrt werden
# (mehr als BATTERY_CAPACITY_MAX_SAMPLES, damit auch bei laengerer Pause
# ohne Fremdladung noch genug Historie fuer den rollierenden Schnitt da ist).
BATTERY_CAPACITY_HOME_MAX_STORED = 10
# Grosszuegig, da Hersteller-/Dongle-APIs den Steckerstatus teils verzoegert
# oder kurzzeitig unzuverlaessig melden (siehe engine.py::SignalDebouncer).
DEFAULT_PLUG_DEBOUNCE = 300.0
DEFAULT_TRIP_MIN_KM = 0.5
DEFAULT_TRIP_IDLE_TIMEOUT = 300.0
# Kuerzer als DEFAULT_PLUG_DEBOUNCE: filtert nur kurze Sensor-Fehlmeldungen --
# die eigentliche Kulanzzeit fuer normale Fahrpausen (Ampel, Stopp-Start-
# Automatik) liefert bereits DEFAULT_TRIP_IDLE_TIMEOUT.
DEFAULT_MOTOR_DEBOUNCE = 60.0
DEFAULT_TRIP_AUTO_CONFIRM = False
DEFAULT_USAGE_PROFILE_BUFFER_PCT = 20.0
DEFAULT_USAGE_PROFILE_BUFFER_KM = 30.0
DEFAULT_EVCC_SOFT_RECHARGE_ENABLED = True
USAGE_PROFILE_BUFFER_KM_MAX = 300.0
# Mindestanzahl Kalendertage Fahrtenbuch-Historie, bevor ein Nutzungsprofil
# gezeigt wird (siehe engine.py::weekday_usage_profile()) -- 7 Tage
# garantieren, dass jeder Wochentag mindestens einmal vorkommt.
MIN_USAGE_PROFILE_DAYS = 7
# Feature komplett deaktiviert, bis aktiv per CONF_EVCC_MODE_CONTROL_ENABLED
# freigeschaltet (siehe coordinator.py::_async_apply_evcc_mode_control()).
DEFAULT_EVCC_MODE_CONTROL_ENABLED = False
DEFAULT_EVCC_MODE_CONTROL_TARGET_SOC_MAX = 80
# Siehe CONF_WALLBOX_MIN_POWER_W-Kommentar oben: 6A x 230V einphasig.
DEFAULT_WALLBOX_MIN_POWER_W = 1380.0
# Feature komplett deaktiviert, bis aktiv per CONF_EVCC_BATTERY_PRIORITY_
# ENABLED freigeschaltet (siehe dortigen Kommentar).
DEFAULT_EVCC_BATTERY_PRIORITY_ENABLED = False
# prioritySoc-Wert, den _apply_battery_priority_for_vehicle_presence()
# waehrend das Auto angesteckt ist setzt: 0 gibt dem Auto vollen Vorrang
# vor dem Speicher (siehe CONF_EVCC_BATTERY_PRIORITY_ENABLED-Kommentar) --
# sobald der Ladebedarf des Autos gedeckt ist (Modus-/SoC-Ziel erreicht),
# fliesst ungenutzter Ueberschuss ohnehin ganz normal weiter in den
# Speicher, ein hoeherer Wert wuerde also keinen zusaetzlichen Nutzen
# bringen, nur die Auto-Ladung unnoetig bremsen.
EVCC_BATTERY_PRIORITY_VEHICLE_SOC = 0
# Wie viele Tage (ab dem Tag NACH heute) der evcc-Ziel-SoC abdeckt (siehe
# engine.py::determine_evcc_mode()/coordinator.py::_evcc_mode_targets()) --
# der Mindest-SoC deckt (bei diesem Wert von 1) denselben Zeitraum ab, d.h.
# min_kwh und target_kwh fallen praktisch zusammen und die "minpv"-
# Zwischenstufe verschwindet faktisch (nur noch "now" vs. "pv").
# War frueher 2 (Puffer gegen einen verbrauchsstarken Tag UEBERMORGEN),
# wurde aber am selben Tag wieder auf 1 zurueckgenommen (Nutzerentscheidung
# 2026-09-24 abends, Produktionsvorfall): ein 2-Tage-Vorlauf loeste
# vorsorgliches Netzladen HEUTE NACHT allein wegen des Bedarfs von UEBERMORGEN
# aus, obwohl dessen PV-Prognose morgen ohnehin mit aktuelleren Daten neu
# bewertet wird -- der Vorteil (fruehere Reaktion auf einen schlechten PV-Tag)
# ueberwog nicht den Nachteil (unnoetiges Netzladen bei einer knappen, sich
# oft noch aendernden Prognose fuer einen Tag, der noch gar nicht ansteht).
EVCC_MODE_TARGET_DAYS = 1
# Standard fuer CONF_EVCC_DEPARTURE_FALLBACK_TIME (bewusst frueh: lieber
# etwas zu frueh unter Zeitdruck als zu spaet).
EVCC_DEPARTURE_FALLBACK_TIME = "06:00"
# Horizont fuer den "sofort"-Teil (Rest-Bedarf heute): reicht der Mindeststrom
# dafuer nicht innerhalb dieser Stunden, bleibt es bei "now".
EVCC_SOFORT_HORIZON_H = 2.0
# Liegt die naechste Abfahrt noch heute vor uns, darf der Horizont bis zu so viele
# Stunden reichen (siehe engine.evcc_now_entschaerfen()): nach 0:00 liegt die
# Abfahrt Stunden entfernt.
EVCC_SOFORT_HORIZON_MAX_H = 8.0
# Rest heute (kWh) bis zu dem der Tagesbedarf als erledigt gilt (kurzer Tageshorizont entfaellt).
EVCC_REST_HEUTE_ERLEDIGT_KWH = 0.05
# Reserve (h) auf die Mindestleistungs-Ladedauer in zu_langsam().
EVCC_NACHLADEN_RESERVE_H = 0.5
# Abschlag auf die geschaetzte Leistung von "now" (Loadpoint-Maximum) fuer den spaetesten
# Start von "now" (siehe engine.evcc_now_entschaerfen(), p_now_kw): evcc erreicht die volle
# Leistung nicht sofort (Anlauf, Phasenumschaltung, Hausverbrauch am Netzanschluss).
EVCC_NOW_POWER_FACTOR = 0.85
# Spannungsannahme wie DEFAULT_WALLBOX_MIN_POWER_W (kW je A und Phase).
EVCC_PHASE_KW_PER_A = 0.23
EVCC_MIN_CURRENT_FALLBACK_A = 6.0

# Mindest-Haltezeit (Sekunden) fuer engine.apply_opportunistic_surplus_target()
# bevor ein Aktiv/Inaktiv-Wechsel der PV-Ueberschuss-Zielanhebung uebernommen
# wird. 5 Minuten: lang genug, um kurze Wolken-Ausschlaege (Produktionsdaten
# 2026-09-19: mehrere kW Sprung innerhalb einer Minute) nicht durchschlagen
# zu lassen, kurz genug, um laengere echte Ueberschussphasen noch sinnvoll
# zu nutzen.
# Mindestanteil (in % der Wallbox-Mindestleistung), den der Ueberschuss haben
# muss, damit der Echtzeit-Override pv -> minpv hochstuft (siehe engine.
# apply_realtime_pv_override()). Diagnose 2026-10-16: reale Wolkenfaelle >= ~400 W,
# Bilanzrauschen 4..119 W; 15 % von 1400 W = 210 W.
EVCC_REALTIME_OVERRIDE_MIN_SURPLUS_PCT_DEFAULT = 15
EVCC_UEBERSCHUSS_ZIEL_HOLD_S = 300.0
# Wie alt der persistierte Zustand der Ueberschuss-Zielanhebung (siehe
# engine.restore_surplus_target_active()) beim Start hoechstens sein darf, um
# wiederhergestellt zu werden (Issue #27). Der Zeitstempel wird im Betrieb
# jeden Zyklus (~1 Min.) aufgefrischt; ein Reload dauert Sekunden, ein HA-
# Neustart/Core-Update typisch 2-10 Minuten. 900 s = 3 x Hold-Zeit deckt das
# ab; bei laengerem Ausfall ist die Lage unklar -> konservativ "nicht aktiv".
EVCC_UEBERSCHUSS_ZIEL_RESTORE_MAX_AGE_S = 900.0
# Mindestabstand (s) zwischen zwei Heartbeat-Speicherungen des Zeitstempels
# oben, solange die Anhebung aktiv ist (Absturzschutz ohne Schreibflut).
EVCC_UEBERSCHUSS_ZIEL_HEARTBEAT_SAVE_S = 300.0
# Feature komplett deaktiviert, bis aktiv per CONF_WEEKLY_FULL_CHARGE_ENABLED
# (oder dem Panel-Laufzeit-Override) freigeschaltet.
DEFAULT_WEEKLY_FULL_CHARGE_ENABLED = False
DEFAULT_WEEKLY_FULL_CHARGE_INTERVAL_DAYS = 7
# Nutzer-unsichtbar, keine Config-Option (analog VEHICLE_DISCHARGE_CONFIRM_
# SECONDS) -- viele Fahrzeuge melden nie exakt 100%, ein Schwellwert knapp
# darunter statt exakter Gleichheit verhindert, dass eine Vollladung nie als
# "erreicht" erkannt wird (siehe engine.py::soc_reached_full_charge()).
VOLLLADUNG_SOC_THRESHOLD = 98.0
# Wie lange der SoC durchgehend >= VOLLLADUNG_SOC_THRESHOLD bleiben muss, bevor
# die Vollladung als erreicht gilt (siehe engine.vollladung_confirm()). Ohne
# diese Bestaetigung genuegte ein einzelner Ausreisser (Produktionsvorfall
# 2026-10-12: SoC 87 -> 98 -> 85 -> 87 innerhalb von 4 s) und die faellige
# Vollladung wurde faelschlich als erledigt verbucht. Ein echter Abschluss
# bleibt deutlich laenger auf 98-100 %.
VOLLLADUNG_CONFIRM_SECONDS = 120.0
# Nachlauf der Balancing-Vollladung (seit 0.99.64): Mit VOLLLADUNG_SOC_THRESHOLD gilt die
# Vollladung als erledigt (der Wochenzaehler startet neu), das Auto laedt aber bis 100 %
# weiter, statt bei ~98 % zu enden. Der Nachlauf endet bei SoC >= VOLLLADUNG_NACHLAUF_SOC_DONE,
# nach VOLLLADUNG_NACHLAUF_MAX_S Sekunden (Fahrzeuge, die bei 99 % aufhoeren) oder beim Abstecken.
VOLLLADUNG_NACHLAUF_SOC_DONE = 99.5
VOLLLADUNG_NACHLAUF_MAX_S = 5400.0
# Nutzer-unsichtbar, keine Config-Option (siehe engine.py::
# weekly_balancing_time_ok()) -- ab wann eine faellige woechentliche
# Balancing-Vollladung tatsaechlich erzwungen wird, statt noch den Rest des
# heutigen Solartags abzuwarten. Produktionsfeedback 2026-09-27: eine
# mittags faellig gewordene Vollladung schnitt bislang sofort den Rest des
# Solartags ab.
# Schwelle statt exakt 0 kWh, gegen Prognose-Rundungsrauschen.
WEEKLY_BALANCING_PV_REST_THRESHOLD_KWH = 0.3
# Fallback-Stunde (lokale Zeit, 0-23) ohne konfigurierte PV-Restprognose
# (CONF_PV_FORECAST_TODAY_REMAINING_ENTITY) -- Nutzerentscheidung
# 2026-09-27: "ansonsten ab 23 uhr".
WEEKLY_BALANCING_FALLBACK_HOUR = 23
# Ab wann der Bedarf von MORGEN zum Soll (min_kwh/target_kwh) dazukommt: am
# Abend, wenn die Sonne unten ist UND es nicht mehr Vormittag ist
# (EVCC_TOMORROW_NEED_EARLIEST_HOUR); ohne bekannten Sonnenstand ab der
# Rueckfallstunde. Vorher (seit Mitternacht) zaehlt nur der Rest von heute plus
# Puffer -- sonst lud das Auto schon um 00:43 fuer den naechsten Tag (Nutzer-
# feedback 2026-11-15). Um Mitternacht bleibt der Bedarf stetig: der Rest des
# neuen Tages ersetzt dann "morgen" des Vorabends.
EVCC_TOMORROW_NEED_EARLIEST_HOUR = 12
EVCC_TOMORROW_NEED_FALLBACK_HOUR = 18
# Ende der Nacht (lokale Stunde) fuer den Fallback ohne PV-Prognose: von
# WEEKLY_BALANCING_FALLBACK_HOUR bis hierhin bleibt die Vollladung erzwungen,
# damit sie um Mitternacht nicht abbricht.
WEEKLY_BALANCING_NIGHT_END_HOUR = 6
# Sicherheitsfaktor auf den kWh-Bedarf bis 100 % beim Vergleich mit der PV, die
# dem Auto noch bleibt (siehe engine.weekly_balancing_time_ok()): Prognosen
# sind optimistisch, Speicher und Haus konkurrieren um dieselbe PV.
WEEKLY_BALANCING_PV_MARGIN = 1.2
# Automatische Ausreisser-Daempfung (siehe engine.py::
# clamp_weekday_contribution()) fuer alle drei Wochentags-Profil-
# Buchungsstellen (Fahrtenbuch, Haus, Live-SoC-Fahrzeug) -- ein Beitrag,
# der mehr als das Faktor-fache des bisherigen Schnitts fuer diesen
# Wochentag betraegt, wird auf genau dieses Vielfache gekappt, statt den
# Schnitt fuer Wochen zu verzerren. Ohne bestehenden Schnitt (Anlaufphase)
# kein Daempfen -- siehe dort. Nutzer-unsichtbar, keine Config-Option.
OUTLIER_DAMPING_FACTOR = 3.0
# Deutscher Strommix-Durchschnitt (grobe Schaetzung, schwankt je nach Jahr/
# Versorger/Tarif) -- Nutzer mit einer praeziseren Quelle (z.B. Oekostrom-
# Vertrag) sollten den Wert anpassen.
DEFAULT_CO2_PER_KWH_G = 380.0
# Direkte Verbrennungs-CO2-Faktoren (kg/Liter, Tank-to-Wheel, ohne
# Vorkette) je Kraftstoffsorte -- dieselben Werte, die CONF_TANKERKOENIG_
# FUEL_TYPE bereits zur Auswahl anbietet. "super" ist der Fallback fuer
# Verbrenner-Vergleiche ohne gewaehlte Kraftstoffsorte (die meisten reinen
# Kostenvergleiche ohne Tankerkoenig-Integration).
CO2_PER_LITER_KG = {"super": 2.33, "super_e10": 2.24, "diesel": 2.65}
DEFAULT_CO2_PER_LITER_KG = CO2_PER_LITER_KG["super"]

STORAGE_VERSION = 1
STORAGE_KEY = "ev_assistant_data"

MILES_TO_KM = 1.60934

# Ladewirkungsgrad-Kalibrierung aus echten Heim-Ladesessions (siehe
# engine.py::EfficiencyCalibrator). Nicht ueber den Config Flow einstellbar,
# um die Erkennungs-Feinjustierung nicht mit Nischen-Reglern zu ueberladen.
EFF_MIN_SOC_DELTA = 5.0
EFF_MIN_SAMPLES = 3
EFF_MAX_SAMPLES = 10
EFF_MIN_EFFICIENCY = 0.5
EFF_MAX_EFFICIENCY = 1.0

EVENT_PENDING = "ev_assistant_pending"
EVENT_LOGGED = "ev_assistant_logged"
EVENT_EDITED = "ev_assistant_edited"
EVENT_DELETED = "ev_assistant_deleted"
EVENT_TRIP_PENDING = "ev_assistant_trip_pending"
EVENT_TRIP_LOGGED = "ev_assistant_trip_logged"
EVENT_TRIP_EDITED = "ev_assistant_trip_edited"
EVENT_TRIP_DELETED = "ev_assistant_trip_deleted"
EVENT_TRIP_IMPORTED = "ev_assistant_trip_imported"
EVENT_VEHICLE_DISCHARGE_URLAUB_APPLIED = "ev_assistant_vehicle_discharge_urlaub_applied"

SERVICE_LOG = "log_charge"
SERVICE_DISCARD = "discard_pending"
SERVICE_SIMULATE = "simulate_event"
SERVICE_EDIT = "edit_charge"
SERVICE_DELETE = "delete_charge"
SERVICE_LOG_TRIP = "log_trip"
SERVICE_DISCARD_TRIP = "discard_pending_trip"
SERVICE_EXPORT_TRIPS = "export_fahrtenbuch"
SERVICE_EXPORT_EVENT_LOG = "export_event_log"
SERVICE_SIMULATE_TRIP = "simulate_trip"
SERVICE_EDIT_TRIP = "edit_trip"
SERVICE_DELETE_TRIP = "delete_trip"
SERVICE_SONDERFAHRT = "sonderfahrt"
SERVICE_SET_URLAUB_ZEITRAUM = "set_urlaub_zeitraum"
SERVICE_IMPORT_TRIPS = "import_fahrtenbuch"
SERVICE_ADD_LADEKARTE = "add_ladekarte"
SERVICE_EDIT_LADEKARTE = "edit_ladekarte"
SERVICE_DELETE_LADEKARTE = "delete_ladekarte"
SERVICE_ADD_LADEKARTE_PREISSTUFE = "add_ladekarte_preisstufe"
SERVICE_DELETE_LADEKARTE_PREISSTUFE = "delete_ladekarte_preisstufe"
SERVICE_ADD_MAINTENANCE = "add_maintenance"
SERVICE_EDIT_MAINTENANCE = "edit_maintenance"
SERVICE_DELETE_MAINTENANCE = "delete_maintenance"
SERVICE_MARK_MAINTENANCE_DONE = "mark_maintenance_done"
SERVICE_SET_USAGE_PROFILE_BUFFER_KM = "set_usage_profile_buffer_km"
SERVICE_SET_WEEKLY_FULL_CHARGE_ENABLED = "set_weekly_full_charge_enabled"
SERVICE_SET_VEHICLE_IMAGE = "set_vehicle_image"
SERVICE_CLEAR_VEHICLE_IMAGE = "clear_vehicle_image"
SERVICE_SET_EVCC_MODE_CONTROL_TARGET_SOC_MAX = "set_evcc_mode_control_target_soc_max"
SERVICE_SET_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE = "set_evcc_realtime_override_min_solar_share"
SERVICE_SET_EVCC_MODE_CONTROL_PAUSE = "set_evcc_mode_control_pause"
SERVICE_SET_EVCC_CHARGE_PLAN = "set_evcc_charge_plan"
SERVICE_CLEAR_EVCC_CHARGE_PLAN = "clear_evcc_charge_plan"
SERVICE_SET_EVCC_CHARGE_PLAN_RANGE_KM = "set_evcc_charge_plan_range_km"
SERVICE_SET_EVCC_MANUAL_MODE = "set_evcc_manual_mode"
SERVICE_CLEAR_EVCC_MANUAL_MODE = "clear_evcc_manual_mode"
SERVICE_URLAUB_SEIT = "urlaub_seit"
SERVICE_URLAUB_RUECKGAENGIG = "urlaub_rueckgaengig"
SERVICE_REBUILD_DEPARTURE_PROFILE = "rebuild_departure_profile"
SERVICE_RECONCILE_HOME_SESSIONS = "reconcile_home_sessions"
SERVICE_RESET_LIFETIME_KPIS = "reset_lifetime_kpis"
SERVICE_EXPORT_BACKUP = "export_backup"
SERVICE_RESTORE_BACKUP = "restore_backup"

NOTIFY_TAG = "ev_assistant"

# Interne Schwellwerte fuer engine.wartung_status() -- keine Config-Flow-
# Felder, analog LEASING_KNAPP_SCHWELLE_PCT/TEMP_BUCKET_MIN_SAMPLES.
# bald_faellig_km ist nur der FALLBACK, wenn keine Datums-Prognose moeglich
# ist (kein rollierendes Tempo bekannt, siehe wartung_status()) -- normal
# entscheidet bald_faellig_tage.
WARTUNG_BALD_FAELLIG_TAGE = 30.0
WARTUNG_BALD_FAELLIG_KM = 1000.0

# Eigenes, von _LEASING_ROLLING_WINDOW_DAYS (leasing.py) isoliertes
# Rolling-Fenster fuer km_pro_tag in wartung_status() -- bewusst NICHT
# wiederverwendet/umbenannt, um den bestehenden, getesteten Leasing-Code
# nicht anzufassen, auch wenn der Wert identisch ist.
WARTUNG_ROLLING_WINDOW_DAYS = 30

# Durchschnittliche Monatslaenge fuer die EINMALIGE Migration alter
# zeit_intervall_tage-Werte auf zeit_intervall_monate (siehe
# coordinator.py::_migrate_wartung_zeit_einheiten()) sowie fuer die
# Umrechnung von reminder_monate (Service-/Panel-Ebene) auf das intern
# gespeicherte reminder_tage (siehe async_add_maintenance()/
# async_edit_maintenance()). Bewusst approximativ -- Tage lassen sich nicht
# exakt auf Kalendermonate abbilden -- fuer glatte Alt-Presets (730 Tage)
# ergibt das aber exakt 24 Monate.
WARTUNG_TAGE_PRO_MONAT = 30.44

# Wartungs-Vorlagen (siehe coordinator.py::async_add_maintenance()/Panel-Tab
# "Wartung") -- reine Startwerte fuer km_intervall/zeit_intervall_monate,
# beim Anlegen frei ueberschreibbar (auch der Name). Intervalle sind grobe,
# gaengige Herstellerfaustregeln -- im Einzelfall (Fahrzeug-Handbuch/
# Vertragswerkstatt) koennen sie abweichen, siehe CHANGELOG. Bewusst auf
# HU/TUEV und Inspektion reduziert (vormals auch Reifenwechsel/
# Innenraumfilter/Bremsfluessigkeit/Reifenalter) -- NUR aus der
# Auswahlliste entfernt, bereits angelegte Wartungspunkte aus einem
# entfernten Preset bleiben unveraendert (Presets werden nur beim Anlegen
# gelesen, nie danach referenziert).
WARTUNG_PRESETS = {
    "tuev": {"name": "HU", "zeit_intervall_monate": 24},
    "inspektion": {"name": "Inspektion", "km_intervall": 30000.0, "zeit_intervall_monate": 24},
}

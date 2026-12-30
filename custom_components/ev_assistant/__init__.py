"""ev_assistant — Fremdladung: Setup, Services, Unload."""
from __future__ import annotations

import inspect
import logging
from pathlib import Path

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError, Unauthorized
from homeassistant.helpers import config_validation as cv

from . import data_transfer, glow_card, images
from . import websocket_api as ev_websocket_api
from .const import (
    CONF_EVCC_VEHICLE_NAME,
    CONF_GPS_ENTITY,
    CONF_HOME_ENTITY,
    CONF_MOTOR_ENTITY,
    CONF_ODO_ENTITY,
    CONF_OUTSIDE_TEMP_ENTITY,
    CONF_PLUG_ENTITY,
    CONF_POWER_ENTITY,
    CONF_PRECONDITION_START_ENTITY,
    CONF_PRECONDITION_STATUS_ENTITY,
    CONF_PRECONDITION_STOP_ENTITY,
    CONF_SOC_ENTITY,
    CONF_VEHICLE_HERSTELLER,
    CONF_VEHICLE_MODELL,
    CONF_WALLBOX_CHARGING_ENTITY,
    CONF_WALLBOX_CONNECTED_ENTITY,
    CONF_WALLBOX_ENERGY_ENTITY,
    DOMAIN,
    PLATFORMS,
    SERVICE_ADD_LADEKARTE,
    SERVICE_ADD_LADEKARTE_PREISSTUFE,
    SERVICE_ADD_MAINTENANCE,
    SERVICE_CLEAR_EVCC_CHARGE_PLAN,
    SERVICE_CLEAR_EVCC_MANUAL_MODE,
    SERVICE_CLEAR_VEHICLE_IMAGE,
    SERVICE_DELETE,
    SERVICE_DELETE_LADEKARTE,
    SERVICE_DELETE_LADEKARTE_PREISSTUFE,
    SERVICE_DELETE_MAINTENANCE,
    SERVICE_DELETE_TRIP,
    SERVICE_DISCARD,
    SERVICE_DISCARD_TRIP,
    SERVICE_EDIT,
    SERVICE_EDIT_LADEKARTE,
    SERVICE_EDIT_MAINTENANCE,
    SERVICE_EDIT_TRIP,
    SERVICE_EXPORT_BACKUP,
    SERVICE_EXPORT_EVENT_LOG,
    SERVICE_EXPORT_TRIPS,
    SERVICE_IMPORT_TRIPS,
    SERVICE_LOG,
    SERVICE_LOG_TRIP,
    SERVICE_MARK_MAINTENANCE_DONE,
    SERVICE_REBUILD_DEPARTURE_PROFILE,
    SERVICE_RECONCILE_HOME_SESSIONS,
    SERVICE_RESET_LIFETIME_KPIS,
    SERVICE_RESTORE_BACKUP,
    SERVICE_SET_EVCC_CHARGE_PLAN,
    SERVICE_SET_EVCC_CHARGE_PLAN_RANGE_KM,
    SERVICE_SET_EVCC_MANUAL_MODE,
    SERVICE_SET_EVCC_MODE_CONTROL_PAUSE,
    SERVICE_SET_EVCC_MODE_CONTROL_TARGET_SOC_MAX,
    SERVICE_SET_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE,
    SERVICE_SET_URLAUB_ZEITRAUM,
    SERVICE_SET_USAGE_PROFILE_BUFFER_KM,
    SERVICE_SET_VEHICLE_IMAGE,
    SERVICE_SET_WEEKLY_FULL_CHARGE_ENABLED,
    SERVICE_SIMULATE,
    SERVICE_SIMULATE_TRIP,
    SERVICE_SONDERFAHRT,
    SERVICE_URLAUB_RUECKGAENGIG,
    SERVICE_URLAUB_SEIT,
)
from .coordinator import EvAssistantCoordinator

_LOGGER = logging.getLogger(__name__)

_PANEL_URL_PATH = "ev-assistant"
_PANEL_STATIC_PATH = "/ev_assistant_static"
# Seit 0.99.76 ist die Glow-Karte (frontend/ev-assistant-glow-panel.js, Karte aus
# deepblue120/glow-dashboard) das einzige Panel (siehe weskona/ev_assistant#12,
# Phase 5). Sie liegt unter dem bisherigen URL-Pfad "ev-assistant", damit
# Lesezeichen, Dashboard-Links und die Suche der Karte nach dem Panel weiter
# funktionieren. Der fruehere Pfad des Glow-Panels wird nur noch aufgeraeumt.
_PANEL_TITLE = "EV Assistant"
_PANEL_ICON = "mdi:ev-station"
_PANEL_WEBCOMPONENT = "ev-assistant-glow-panel"
_PANEL_MODULE = "ev-assistant-glow-panel.js"
_OLD_PANEL_URL_PATHS = ("ev-assistant-glow",)
# Version der Panel-Konfiguration/WebSocket-Schnittstelle, die Frontends (Glow-Karte)
# pruefen. Bei inkompatiblen Aenderungen an "entities"/"vehicles" erhoehen.
_PANEL_API_VERSION = 1
_STATIC_REGISTERED = "_ev_panel_static"
_PANEL_REGISTERED = "_ev_panel"
_WEBSOCKET_REGISTERED = "_ev_websocket"

# Alte, seit Migration auf direkten evcc-Addon-Zugriff (CONF_EVCC_HOST)
# unbenutzte Entity-ID-Config-Keys aus evcc_intg-Bestandsinstallationen --
# siehe async_migrate_entry(). Absichtlich als Literale statt aus const.py
# importiert: die Konstanten selbst wurden dort entfernt (sie waren reine
# Discovery-Ergebnisse, keine Nutzereingaben), die Migration muss ihre
# frueheren String-Werte aber weiterhin kennen, um sie sauber zu entfernen.
_LEGACY_EVCC_ENTITY_KEYS = (
    "evcc_charge_power", "evcc_charge_status", "evcc_mode", "evcc_phases_active",
    "evcc_vehicle_soc", "evcc_limit_soc", "evcc_session_energy", "evcc_session_solar_pct",
    "evcc_session_price", "evcc_charge_duration", "evcc_tariff_grid", "evcc_tariff_feedin",
    "evcc_stat_total_kwh", "evcc_stat_solar_pct", "evcc_stat_avg_price",
    "evcc_pv_power", "evcc_grid_power", "evcc_battery_power",
)


def _vehicle_display_name(ev_entry: ConfigEntry) -> str:
    """Hersteller + Modell, exakt dieselbe Berechnung wie entity.py's
    DeviceInfo.name -- damit das Panel den Fahrzeugnamen direkt aus der
    Konfiguration bezieht statt ihn aus entry.title herzuleiten. entry.title
    (z.B. "EV Assistant (Peugeot eRifter)" oder aelter "EV Assistant Peugeot
    eRifter" ohne Klammern, je nach dem Code-Stand beim Anlegen) wird nur
    EINMAL bei der Erstellung gesetzt und nie automatisch aktualisiert --
    ein Parsen dieses Titels im Panel ist daher fragil gegenueber
    Formatwechseln zwischen Versionen."""
    hersteller = ev_entry.options.get(CONF_VEHICLE_HERSTELLER) or ev_entry.data.get(CONF_VEHICLE_HERSTELLER)
    modell = ev_entry.options.get(CONF_VEHICLE_MODELL) or ev_entry.data.get(CONF_VEHICLE_MODELL)
    fahrzeug = f"{hersteller or ''} {modell or ''}".strip()
    return fahrzeug or ev_entry.title


# Konfigurierte Quell-Entitaeten, die zusaetzlich zur SoC-Entitaet in die
# Panel-Konfiguration gehen -- unter ihrem Options-Schluessel, analog
# "soc_entity". Die Panel-Konfiguration ist per `get_panels` fuer jedes
# Frontend lesbar; eigene Dashboard-Karten (z. B. glow-dashboard) koennen so
# Fahrstatus, Stecker, Ladeleistung usw. aus derselben Quelle zeigen, der auch
# die Erkennung vertraut, statt dass jeder Nutzer alles ein zweites Mal von
# Hand eintragen muss. Bewusst nur Entity-IDs (keine Templates, keine
# Benachrichtigungsziele) -- reine Verweise, keine Werte oder Zugangsdaten.
_PANEL_SOURCE_ENTITY_KEYS = (
    CONF_HOME_ENTITY,               # Wallbox-Ladeleistung
    CONF_POWER_ENTITY,              # Fahrzeug-Ladeleistung
    CONF_WALLBOX_ENERGY_ENTITY,     # Wallbox-Energiezaehler (kWh)
    CONF_WALLBOX_CONNECTED_ENTITY,
    CONF_WALLBOX_CHARGING_ENTITY,
    CONF_PLUG_ENTITY,
    CONF_MOTOR_ENTITY,
    CONF_ODO_ENTITY,
    CONF_GPS_ENTITY,
    CONF_OUTSIDE_TEMP_ENTITY,
    CONF_PRECONDITION_START_ENTITY,
    CONF_PRECONDITION_STATUS_ENTITY,
    CONF_PRECONDITION_STOP_ENTITY,
)


def _build_entity_map(ent_reg, ev_entry) -> dict:
    """Entity-Map für einen einzelnen Config-Entry aufbauen."""
    from homeassistant.helpers import entity_registry as er_mod
    entries = er_mod.async_entries_for_config_entry(ent_reg, ev_entry.entry_id)
    entity_map: dict = {}
    prefix = ev_entry.entry_id + "_"
    for e in entries:
        if e.unique_id.startswith(prefix):
            entity_map[e.unique_id[len(prefix):]] = e.entity_id
    # Fahrzeugkarte im Panel soll den SoC von DIESER Entitaet zeigen (Schritt 1,
    # immer konfiguriert, dieselbe Quelle, der auch die Erkennung vertraut) --
    # nicht von evcc_vehicle_soc, das evcc-Namensschema-abhaengig und optional ist.
    soc_eid = ev_entry.options.get(CONF_SOC_ENTITY) or ev_entry.data.get(CONF_SOC_ENTITY)
    if soc_eid:
        entity_map["soc_entity"] = soc_eid
    # Weitere Quell-Entitaeten (siehe _PANEL_SOURCE_ENTITY_KEYS) -- nur gesetzte,
    # leere/nicht konfigurierte Felder fehlen einfach (Leser pruefen auf Vorhandensein).
    for key in _PANEL_SOURCE_ENTITY_KEYS:
        eid = ev_entry.options.get(key) or ev_entry.data.get(key)
        if isinstance(eid, str) and eid:
            entity_map[key] = eid
    return entity_map


def _primary_entry(hass: HomeAssistant, fallback: ConfigEntry) -> ConfigEntry:
    """Der Eintrag, der als Top-Level-Kontext der Panel-Konfiguration dient
    (Startansicht beider Panels): der ERSTE geladene Eintrag in der Reihenfolge
    der Config-Entries -- unabhaengig davon, welcher Eintrag das Panel zuletzt
    (neu) registriert. Frueher war es der jeweils aufrufende Eintrag, damit
    entschied beim Neustart die zufaellige Setup-Reihenfolge, welches Fahrzeug
    das Panel zeigt (Vorfall 2026-10-10: nach einem Neustart zeigte das
    Glow-Panel einen TEST-Eintrag ohne Daten statt des Hauptfahrzeugs).
    `fallback` (der aufrufende Eintrag) gilt nur, wenn noch keiner geladen ist.
    Gleiches Kriterium wie beim Neuregistrieren nach einem Unload."""
    geladen = hass.data.get(DOMAIN, {})
    for candidate in hass.config_entries.async_entries(DOMAIN):
        if candidate.entry_id in geladen:
            return candidate
    return fallback


async def _async_register_panel(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Sidebar-Panel registrieren. Fehler blockieren nie den Setup."""
    try:
        from homeassistant.components import frontend, panel_custom
        from homeassistant.components.http import StaticPathConfig
        from homeassistant.helpers import entity_registry as er

        domain_data = hass.data.setdefault(DOMAIN, {})
        frontend_dir = Path(__file__).parent / "frontend"

        if not domain_data.get(_STATIC_REGISTERED):
            await hass.http.async_register_static_paths(
                [StaticPathConfig(_PANEL_STATIC_PATH, str(frontend_dir), cache_headers=False)]
            )
            domain_data[_STATIC_REGISTERED] = True

        # Cache-Buster: der Wrapper reicht seine "?v=..."-Query an die Karte
        # (mg-car-dashboard.js) weiter, die per Sync-PR aktualisiert wird, ohne
        # dass sich der Wrapper aendert -- deshalb zaehlt die juengste Aenderung
        # beider Dateien, sonst zeigt der Browser nach einem Karten-Update die
        # alte Karte.
        try:
            cache_bust = str(int(max(
                (frontend_dir / name).stat().st_mtime for name in (_PANEL_MODULE, "mg-car-dashboard.js")
            )))
        except OSError:
            cache_bust = "1"

        ent_reg = er.async_get(hass)

        # Alle ev_assistant-Entries sammeln → vehicles-Array für das Panel
        vehicles = []
        for ev_entry in hass.config_entries.async_entries(DOMAIN):
            ev_map = _build_entity_map(ent_reg, ev_entry)
            vehicle: dict = {
                "config_entry_id": ev_entry.entry_id,
                "title": ev_entry.title,
                "name": _vehicle_display_name(ev_entry),
                "entities": ev_map,
            }
            evcc_vname = ev_entry.options.get(CONF_EVCC_VEHICLE_NAME) or ev_entry.data.get(CONF_EVCC_VEHICLE_NAME)
            if evcc_vname:
                vehicle["evcc_vehicle_name"] = evcc_vname
            vehicles.append(vehicle)

        # Top-Level-Kontext (Rückwärtskompatibilität, Startansicht): bewusst
        # NICHT der aufrufende Entry, sondern der erste geladene -- ab hier
        # steht `entry` dafuer (siehe _primary_entry()).
        entry = _primary_entry(hass, entry)
        entity_map = _build_entity_map(ent_reg, entry)
        panel_config: dict = {
            "title": entry.title,
            "name": _vehicle_display_name(entry),
            "entities": entity_map,
            "config_entry_id": entry.entry_id,
            "vehicles": vehicles,
            "api_version": _PANEL_API_VERSION,
        }
        evcc_vehicle_name = entry.options.get(CONF_EVCC_VEHICLE_NAME) or entry.data.get(CONF_EVCC_VEHICLE_NAME)
        if evcc_vehicle_name:
            panel_config["evcc_vehicle_name"] = evcc_vehicle_name

        for url_path in (_PANEL_URL_PATH, *_OLD_PANEL_URL_PATHS):
            try:
                frontend.async_remove_panel(hass, url_path, warn_if_unknown=False)
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Panel %s konnte nicht entfernt werden: %s", url_path, err)

        register_kwargs = {
            "frontend_url_path": _PANEL_URL_PATH,
            "webcomponent_name": _PANEL_WEBCOMPONENT,
            "module_url": f"{_PANEL_STATIC_PATH}/{_PANEL_MODULE}?v={cache_bust}",
            "sidebar_title": _PANEL_TITLE,
            "sidebar_icon": _PANEL_ICON,
            "require_admin": False,
            "config": panel_config,
        }
        # HA 2026.8+ umhuellt eigene Panels standardmaessig mit einem Safe-Area-
        # Abstand (Statusleiste/Notch). Die Glow-Karte braucht ihn: ihre eigene
        # Messung griff in der iOS-App nicht, die Tabs lagen unter Uhr und
        # Kamera. `handle_safe_area` gibt es nur in neueren Cores (HACS-Minimum
        # ist 2024.4), also nur uebergeben, wenn unterstuetzt.
        if "handle_safe_area" in inspect.signature(panel_custom.async_register_panel).parameters:
            register_kwargs["handle_safe_area"] = False

        await panel_custom.async_register_panel(hass, **register_kwargs)
        domain_data[_PANEL_REGISTERED] = True
        _LOGGER.info("EV Assistant Panel registriert (v=%s, %d Fahrzeuge)", cache_bust, len(vehicles))
    except Exception as exc:  # noqa: BLE001
        _LOGGER.warning(
            "EV Assistant Panel konnte nicht registriert werden: %s", exc,
            exc_info=_LOGGER.isEnabledFor(logging.DEBUG),  # Traceback nur mit Debug-Log
        )


def _async_unregister_panel(hass: HomeAssistant) -> None:
    """Panel beim Entladen des letzten Entries entfernen."""
    if not hass.data.get(DOMAIN, {}).get(_PANEL_REGISTERED):
        return
    try:
        from homeassistant.components import frontend
        frontend.async_remove_panel(hass, _PANEL_URL_PATH, warn_if_unknown=False)
        hass.data[DOMAIN].pop(_PANEL_REGISTERED, None)
    except Exception as exc:  # noqa: BLE001
        _LOGGER.debug("Fehler beim Entfernen des Panels: %s", exc)

LOG_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("kwh"): vol.Coerce(float),
    vol.Required("price_kwh"): vol.Coerce(float),
    vol.Optional("start_ts"): vol.Coerce(float),
    vol.Optional("end_ts"): vol.Coerce(float),
    vol.Optional("soc_start"): vol.Coerce(float),
    vol.Optional("soc_end"): vol.Coerce(float),
    vol.Optional("start_fee", default=0.0): vol.Coerce(float),
    vol.Optional("block_fee", default=0.0): vol.Coerce(float),
    vol.Optional("time_fee", default=0.0): vol.Coerce(float),
    vol.Optional("karte_id"): vol.Coerce(int),
    vol.Optional("anbieter"): str,
})

DISCARD_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Optional("start_ts"): vol.Coerce(float),
})

SIMULATE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("soc_start"): vol.Coerce(float),
    vol.Required("soc_end"): vol.Coerce(float),
    vol.Optional("energy_source", default="soc"): str,
})

EDIT_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("erfasst_ts"): vol.Coerce(int),
    vol.Optional("kwh"): vol.Coerce(float),
    vol.Optional("price_kwh"): vol.Coerce(float),
    vol.Optional("start_fee"): vol.Coerce(float),
    vol.Optional("block_fee"): vol.Coerce(float),
    vol.Optional("time_fee"): vol.Coerce(float),
    vol.Optional("start_ts"): vol.Coerce(float),
    vol.Optional("end_ts"): vol.Coerce(float),
    vol.Optional("soc_start"): vol.Coerce(float),
    vol.Optional("soc_end"): vol.Coerce(float),
    vol.Optional("karte_id"): vol.Coerce(int),
    # Leerer String loescht einen zuvor gesetzten Anbieter wieder, siehe
    # coordinator.py::async_edit_charge().
    vol.Optional("anbieter"): str,
})

DELETE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("erfasst_ts"): vol.Coerce(int),
})

LOG_TRIP_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("start_ort"): str,
    vol.Required("end_ort"): str,
    vol.Optional("start_ts"): vol.Coerce(float),
})

DISCARD_TRIP_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Optional("start_ts"): vol.Coerce(float),
})

EXPORT_TRIPS_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
})

EXPORT_EVENT_LOG_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
})

REBUILD_DEPARTURE_PROFILE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Optional("home_ort"): str,
})

RECONCILE_HOME_SESSIONS_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Optional("apply", default=False): bool,
})

RESET_LIFETIME_KPIS_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Optional("home_kwh_since_setup"): vol.Coerce(float),
    vol.Optional("home_cost_since_setup"): vol.Coerce(float),
    vol.Optional("km_driven"): vol.Coerce(float),
})

EXPORT_BACKUP_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
})

RESTORE_BACKUP_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("backup_data"): str,
})

SIMULATE_TRIP_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("km"): vol.Coerce(float),
})

EDIT_TRIP_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("erfasst_ts"): vol.Coerce(int),
    vol.Optional("start_ort"): str,
    vol.Optional("end_ort"): str,
    vol.Optional("start_ts"): vol.Coerce(float),
    vol.Optional("end_ts"): vol.Coerce(float),
    vol.Optional("km"): vol.Coerce(float),
    vol.Optional("odo_start"): vol.Coerce(float),
    vol.Optional("odo_end"): vol.Coerce(float),
    vol.Optional("soc_start"): vol.Coerce(float),
    vol.Optional("soc_end"): vol.Coerce(float),
    vol.Optional("verbrauch_kwh"): vol.Coerce(float),
})

DELETE_TRIP_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("erfasst_ts"): vol.Coerce(int),
})

SET_URLAUB_ZEITRAUM_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("von"): cv.date,
    vol.Optional("bis"): cv.date,
    vol.Optional("aktiv", default=True): bool,
})

SONDERFAHRT_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("erfasst_ts"): vol.Coerce(int),
    vol.Optional("aktiv", default=True): bool,
})

IMPORT_TRIPS_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    # Akzeptiert sowohl eine reine Liste als auch versehentlich die komplette
    # Quelldatei inkl. ihres umschliessenden "trips"-Schluessels (haeufiger
    # Copy-Paste-Fehler in Entwicklertools -> Aktionen).
    vol.Required("trips"): vol.Any([dict], vol.Schema({vol.Required("trips"): [dict]}, extra=vol.ALLOW_EXTRA)),
})

ADD_LADEKARTE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("name"): str,
    vol.Required("monatliche_gebuehr"): vol.Coerce(float),
    vol.Required("start_datum"): str,
    vol.Optional("end_datum"): str,
})

EDIT_LADEKARTE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("karte_id"): vol.Coerce(int),
    vol.Optional("name"): str,
    vol.Optional("monatliche_gebuehr"): vol.Coerce(float),
    vol.Optional("start_datum"): str,
    # Leerer String loescht ein zuvor gesetztes Enddatum, siehe
    # coordinator.py::async_edit_ladekarte().
    vol.Optional("end_datum"): str,
})

DELETE_LADEKARTE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("karte_id"): vol.Coerce(int),
})

ADD_LADEKARTE_PREISSTUFE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("karte_id"): vol.Coerce(int),
    vol.Required("gebuehr"): vol.Coerce(float),
    vol.Required("ab_datum"): str,
})

DELETE_LADEKARTE_PREISSTUFE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("karte_id"): vol.Coerce(int),
    vol.Required("ab_datum"): str,
})

ADD_MAINTENANCE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Optional("name"): str,
    vol.Optional("preset"): str,
    vol.Optional("km_intervall"): vol.Coerce(float),
    vol.Optional("zeit_intervall_monate"): vol.Coerce(int),
    vol.Optional("festes_datum"): str,
    vol.Optional("kosten"): vol.Coerce(float),
    vol.Optional("last_done_km"): vol.Coerce(float),
    vol.Optional("last_done_datum"): str,
    vol.Optional("reminder_monate"): vol.Coerce(float),
    vol.Optional("reminder_km"): vol.Coerce(float),
    vol.Optional("erst_km_intervall"): vol.Coerce(float),
    vol.Optional("erst_zeit_intervall_monate"): vol.Coerce(int),
})

EDIT_MAINTENANCE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("wartung_id"): vol.Coerce(int),
    vol.Optional("name"): str,
    # Leerer String entfernt das jeweilige Kriterium/die Kosten/den
    # Reminder-Override wieder, siehe coordinator.py::async_edit_maintenance().
    vol.Optional("km_intervall"): vol.Any("", vol.Coerce(float)),
    vol.Optional("zeit_intervall_monate"): vol.Any("", vol.Coerce(int)),
    vol.Optional("festes_datum"): str,
    vol.Optional("kosten"): vol.Any("", vol.Coerce(float)),
    vol.Optional("last_done_km"): vol.Coerce(float),
    vol.Optional("last_done_datum"): str,
    vol.Optional("aktiv"): bool,
    vol.Optional("reminder_monate"): vol.Any("", vol.Coerce(float)),
    vol.Optional("reminder_km"): vol.Any("", vol.Coerce(float)),
    vol.Optional("erst_km_intervall"): vol.Any("", vol.Coerce(float)),
    vol.Optional("erst_zeit_intervall_monate"): vol.Any("", vol.Coerce(int)),
    vol.Optional("erledigt_anzahl"): vol.All(vol.Coerce(int), vol.Range(min=0)),
})

DELETE_MAINTENANCE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("wartung_id"): vol.Coerce(int),
})

MARK_MAINTENANCE_DONE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("wartung_id"): vol.Coerce(int),
    vol.Optional("km"): vol.Coerce(float),
    vol.Optional("datum"): str,
})

# buffer_km absichtlich optional OHNE Default: fehlt es, wird der
# Laufzeit-Override zurueckgesetzt (siehe coordinator.py::async_set_
# usage_profile_buffer_km()), statt versehentlich auf 0 zu klemmen.
# vol.Any(None, ...) zusaetzlich zum blossen vol.Optional: ein explizit
# mitgegebenes null/None (z.B. per REST-API statt einfach das Feld
# wegzulassen) wuerde sonst an vol.Coerce(float) scheitern (float(None)
# wirft) und die gesamte Anfrage mit 400 ablehnen, statt wie beabsichtigt
# den Override zurueckzusetzen -- gefundener Vorfall 2026-09-17.
SET_USAGE_PROFILE_BUFFER_KM_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Optional("buffer_km"): vol.Any(None, vol.Coerce(float)),
})

URLAUB_SEIT_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("seit_ts"): vol.Coerce(float),
})

URLAUB_RUECKGAENGIG_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
})

# enabled absichtlich optional OHNE Default: fehlt es (oder explizit
# null), wird CONF_WEEKLY_FULL_CHARGE_ENABLED aus entry.data entfernt
# (zurueck auf DEFAULT_WEEKLY_FULL_CHARGE_ENABLED, siehe coordinator.py::
# async_set_weekly_full_charge_enabled()) -- ANDERS als
# SET_USAGE_PROFILE_BUFFER_KM_SCHEMA (reiner Laufzeit-Override statt
# Persistenz, siehe dortigen coordinator.py-Docstring), aber mit demselben
# vol.Any(None, ...)-Fix fuer ein explizit mitgegebenes null.
SET_WEEKLY_FULL_CHARGE_ENABLED_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Optional("enabled"): vol.Any(None, bool),
})

# Gleiches Muster wie SET_WEEKLY_FULL_CHARGE_ENABLED_SCHEMA oben (entry.data-
# Persistenz statt Laufzeit-Override, siehe coordinator.py::async_set_evcc_
# mode_control_target_soc_max()-Docstring) -- vol.Range(1, 100) statt reinem
# vol.Coerce(int), da 0/negative/>100 keine sinnvollen SoC-Prozentwerte sind.
SET_EVCC_MODE_CONTROL_TARGET_SOC_MAX_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Optional("target_soc_max"): vol.Any(None, vol.All(vol.Coerce(int), vol.Range(min=1, max=100))),
})

# Mindest-Solaranteil fuer den Netz-Zuschuss (Issue #49): None/fehlend entfernt
# die Option, sonst 0..100 (siehe coordinator.py::async_set_evcc_realtime_
# override_min_solar_share()).
SET_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Optional("min_solar_share"): vol.Any(None, vol.All(vol.Coerce(float), vol.Range(min=0, max=100))),
})

# Einfacher Dauer-Schalter (siehe coordinator.py::async_set_evcc_mode_
# control_pause()) statt Zeitfenster -- beide Zustaende sind immer explizit
# gewollt, kein "Feld weglassen"-Reset-Fall wie bei den anderen Laufzeit-
# Overrides noetig.
SET_EVCC_MODE_CONTROL_PAUSE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("paused"): bool,
})

SET_EVCC_CHARGE_PLAN_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("target_soc"): vol.All(vol.Coerce(int), vol.Range(min=0, max=100)),
    vol.Required("target_time"): vol.Coerce(float),
})

CLEAR_EVCC_CHARGE_PLAN_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
})

SET_EVCC_CHARGE_PLAN_RANGE_KM_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("target_range_km"): vol.All(vol.Coerce(float), vol.Range(min=0)),
    vol.Required("target_time"): vol.Coerce(float),
})

SET_EVCC_MANUAL_MODE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("mode"): vol.In(["pv", "minpv", "now"]),
})

CLEAR_EVCC_MANUAL_MODE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
})

SET_VEHICLE_IMAGE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
    vol.Required("file_id"): str,
})

CLEAR_VEHICLE_IMAGE_SCHEMA = vol.Schema({
    vol.Required("config_entry_id"): str,
})


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Version 1 -> 2: evcc_intg-Entity-Discovery entfernt (siehe
    config_flow.py) -- die damals automatisch ermittelten CONF_EVCC_*-
    Entity-IDs (_LEGACY_EVCC_ENTITY_KEYS) sind seitdem unbenutzte
    Karteileichen, die neuen evcc-Felder (CONF_EVCC_HOST/
    CONF_EVCC_LOADPOINT_TITLE) haben eigene, davon unabhaengige Keys. Kein
    Datenverlust bei Bestandsnutzern: sie muessen lediglich einmalig
    CONF_EVCC_HOST in den Integrationseinstellungen nachtragen, um die
    evcc-Anbindung zu reaktivieren -- ohne ihn bleiben die evcc-Felder
    schlicht unavailable, identisch zum bisherigen "evcc_intg nicht
    installiert"-Fall (evcc war schon vorher optional)."""
    if entry.version == 1:
        new_data = {k: v for k, v in entry.data.items() if k not in _LEGACY_EVCC_ENTITY_KEYS}
        new_options = {k: v for k, v in entry.options.items() if k not in _LEGACY_EVCC_ENTITY_KEYS}
        hass.config_entries.async_update_entry(entry, data=new_data, options=new_options, version=2)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    # Backfill fuer Entries von vor Einfuehrung der unique_id (siehe
    # EvAssistantConfigFlow.async_step_fahrzeug) -- ohne das wuerde der
    # Duplikat-Schutz fuer bereits bestehende Fahrzeuge nie greifen, weil sie
    # schlicht keine unique_id haben, mit der eine neu angelegte kollidieren
    # koennte.
    if entry.unique_id is None:
        soc_entity = entry.options.get(CONF_SOC_ENTITY) or entry.data.get(CONF_SOC_ENTITY)
        if soc_entity:
            hass.config_entries.async_update_entry(entry, unique_id=soc_entity)
    coordinator = EvAssistantCoordinator(hass, entry)
    await coordinator.async_setup()
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    # Verwaiste Fahrzeugbilder (Entry geloescht, waehrend HA nicht lief o. Ae.)
    # aufraeumen; Unload loescht nie, nur async_remove_entry.
    valid_ids = {e.entry_id for e in hass.config_entries.async_entries(DOMAIN)}
    await hass.async_add_executor_job(images.cleanup_orphans, images.image_dir(hass.config.config_dir), valid_ids)
    # Exporte frueherer Versionen lagen in www/ (ohne Anmeldung unter /local/ abrufbar): wegraeumen
    moved = await hass.async_add_executor_job(
        data_transfer.move_legacy_public_exports,
        hass.config.path("www"), hass.config.path("ev_assistant_exports"),
    )
    if moved:
        _LOGGER.warning(
            "EV Assistant: %d alte Exportdatei(en) aus www/ nach %s verschoben (waren ohne Anmeldung abrufbar): %s",
            len(moved), hass.config.path("ev_assistant_exports"), ", ".join(moved),
        )
    entry.async_on_unload(entry.add_update_listener(_async_reload))
    _register_services(hass)
    domain_data = hass.data.setdefault(DOMAIN, {})
    if not domain_data.get(_WEBSOCKET_REGISTERED):
        ev_websocket_api.async_register(hass)
        domain_data[_WEBSOCKET_REGISTERED] = True
    await _async_register_panel(hass, entry)
    await glow_card.async_setup_glow_card(hass, glow_card.integration_version(hass))
    return True


async def _async_reload(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def _coordinator_for(hass: HomeAssistant, config_entry_id: str) -> EvAssistantCoordinator | None:
    coordinator = hass.data.get(DOMAIN, {}).get(config_entry_id)
    if not isinstance(coordinator, EvAssistantCoordinator):
        # auch die internen Flag-Schluessel (_ev_panel, ...) liegen in hass.data[DOMAIN]
        _LOGGER.warning("ev_assistant: unbekannte config_entry_id %s", config_entry_id)
        return None
    return coordinator


def _register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_LOG):
        return

    async def _handle_log(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_log_charge(
                call.data["kwh"], call.data["price_kwh"], call.data.get("start_ts"),
                call.data.get("start_fee", 0.0), call.data.get("block_fee", 0.0),
                call.data.get("time_fee", 0.0), call.data.get("end_ts"),
                call.data.get("soc_start"), call.data.get("soc_end"),
                call.data.get("karte_id"), call.data.get("anbieter"),
            )

    async def _handle_discard(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_discard(call.data.get("start_ts"))

    async def _handle_simulate(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_simulate(
                call.data["soc_start"], call.data["soc_end"], call.data.get("energy_source", "soc")
            )

    async def _handle_edit(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_edit_charge(
                call.data["erfasst_ts"],
                call.data.get("kwh"),
                call.data.get("price_kwh"),
                call.data.get("start_fee"),
                call.data.get("block_fee"),
                call.data.get("time_fee"),
                call.data.get("start_ts"),
                call.data.get("end_ts"),
                call.data.get("soc_start"),
                call.data.get("soc_end"),
                call.data.get("karte_id"),
                call.data.get("anbieter"),
            )

    async def _handle_delete(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_delete_charge(call.data["erfasst_ts"])

    async def _handle_log_trip(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_log_trip(
                call.data["start_ort"], call.data["end_ort"], call.data.get("start_ts")
            )

    async def _handle_discard_trip(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_discard_trip(call.data.get("start_ts"))

    async def _require_admin(call: ServiceCall) -> None:
        """Dienste, die den ganzen Zustand lesen/ersetzen/loeschen, nur fuer Administratoren.
        Aufrufe ohne Benutzer (Automationen, Skripte, YAML) bleiben erlaubt."""
        if not call.context.user_id:
            return
        user = await hass.auth.async_get_user(call.context.user_id)
        if user is not None and not user.is_admin:
            raise Unauthorized(context=call.context, permission="admin")

    async def _handle_export_trips(call: ServiceCall) -> dict:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        return await coordinator.async_export_fahrtenbuch() if coordinator else {}

    async def _handle_reconcile_home_sessions(call: ServiceCall) -> dict:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            return await coordinator.async_reconcile_home_sessions(call.data["apply"])
        return {}

    async def _handle_rebuild_departure_profile(call: ServiceCall) -> dict:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            return await coordinator.async_rebuild_departure_profile(call.data.get("home_ort"))
        return {}

    async def _handle_export_event_log(call: ServiceCall) -> dict:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        return await coordinator.async_export_event_log() if coordinator else {}

    async def _handle_reset_lifetime_kpis(call: ServiceCall) -> None:
        await _require_admin(call)
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_reset_lifetime_kpis(
                home_kwh_since_setup=call.data.get("home_kwh_since_setup"),
                home_cost_since_setup=call.data.get("home_cost_since_setup"),
                km_driven=call.data.get("km_driven"),
            )

    async def _handle_export_backup(call: ServiceCall) -> dict:
        await _require_admin(call)
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        return await coordinator.async_export_backup() if coordinator else {}

    async def _handle_restore_backup(call: ServiceCall) -> None:
        await _require_admin(call)
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_restore_backup(call.data["backup_data"])

    async def _handle_simulate_trip(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_simulate_trip(call.data["km"])

    async def _handle_edit_trip(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_edit_trip(
                call.data["erfasst_ts"],
                start_ort=call.data.get("start_ort"),
                end_ort=call.data.get("end_ort"),
                start_ts=call.data.get("start_ts"),
                end_ts=call.data.get("end_ts"),
                km=call.data.get("km"),
                odo_start=call.data.get("odo_start"),
                odo_end=call.data.get("odo_end"),
                soc_start=call.data.get("soc_start"),
                soc_end=call.data.get("soc_end"),
                verbrauch_kwh=call.data.get("verbrauch_kwh"),
            )

    async def _handle_delete_trip(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_delete_trip(call.data["erfasst_ts"])

    async def _handle_set_urlaub_zeitraum(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_set_urlaub_zeitraum(call.data["von"], call.data.get("bis"), call.data["aktiv"])

    async def _handle_sonderfahrt(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_set_sonderfahrt(call.data["erfasst_ts"], call.data["aktiv"])

    async def _handle_import_trips(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            trips = call.data["trips"]
            if isinstance(trips, dict):
                trips = trips.get("trips", [])
            await coordinator.async_import_fahrtenbuch(trips)

    async def _handle_add_ladekarte(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_add_ladekarte(
                call.data["name"], call.data["monatliche_gebuehr"],
                call.data["start_datum"], call.data.get("end_datum"),
            )

    async def _handle_edit_ladekarte(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_edit_ladekarte(
                call.data["karte_id"],
                call.data.get("name"),
                call.data.get("monatliche_gebuehr"),
                call.data.get("start_datum"),
                call.data.get("end_datum"),
            )

    async def _handle_delete_ladekarte(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_delete_ladekarte(call.data["karte_id"])

    async def _handle_add_ladekarte_preisstufe(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_add_ladekarte_preisstufe(
                call.data["karte_id"], call.data["gebuehr"], call.data["ab_datum"],
            )

    async def _handle_delete_ladekarte_preisstufe(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_delete_ladekarte_preisstufe(call.data["karte_id"], call.data["ab_datum"])

    async def _handle_add_maintenance(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_add_maintenance(
                name=call.data.get("name"),
                preset=call.data.get("preset"),
                km_intervall=call.data.get("km_intervall"),
                zeit_intervall_monate=call.data.get("zeit_intervall_monate"),
                festes_datum=call.data.get("festes_datum"),
                kosten=call.data.get("kosten"),
                last_done_km=call.data.get("last_done_km"),
                last_done_datum=call.data.get("last_done_datum"),
                reminder_monate=call.data.get("reminder_monate"),
                reminder_km=call.data.get("reminder_km"),
                erst_km_intervall=call.data.get("erst_km_intervall"),
                erst_zeit_intervall_monate=call.data.get("erst_zeit_intervall_monate"),
            )

    async def _handle_edit_maintenance(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_edit_maintenance(
                call.data["wartung_id"],
                name=call.data.get("name"),
                km_intervall=call.data.get("km_intervall"),
                zeit_intervall_monate=call.data.get("zeit_intervall_monate"),
                festes_datum=call.data.get("festes_datum"),
                kosten=call.data.get("kosten"),
                last_done_km=call.data.get("last_done_km"),
                last_done_datum=call.data.get("last_done_datum"),
                aktiv=call.data.get("aktiv"),
                reminder_monate=call.data.get("reminder_monate"),
                reminder_km=call.data.get("reminder_km"),
                erst_km_intervall=call.data.get("erst_km_intervall"),
                erst_zeit_intervall_monate=call.data.get("erst_zeit_intervall_monate"),
                erledigt_anzahl=call.data.get("erledigt_anzahl"),
            )

    async def _handle_delete_maintenance(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_delete_maintenance(call.data["wartung_id"])

    async def _handle_mark_maintenance_done(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_mark_maintenance_done(
                call.data["wartung_id"], call.data.get("km"), call.data.get("datum"),
            )

    async def _handle_set_usage_profile_buffer_km(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_set_usage_profile_buffer_km(call.data.get("buffer_km"))

    async def _handle_set_weekly_full_charge_enabled(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_set_weekly_full_charge_enabled(call.data.get("enabled"))

    async def _handle_set_evcc_mode_control_target_soc_max(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_set_evcc_mode_control_target_soc_max(call.data.get("target_soc_max"))

    async def _handle_set_evcc_realtime_override_min_solar_share(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_set_evcc_realtime_override_min_solar_share(call.data.get("min_solar_share"))

    async def _handle_urlaub_seit(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_apply_vehicle_discharge_urlaub_since(call.data["seit_ts"])

    async def _handle_urlaub_rueckgaengig(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_urlaub_rueckgaengig()

    async def _handle_set_evcc_mode_control_pause(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_set_evcc_mode_control_pause(call.data["paused"])

    def _raise_if_evcc_blocked(coordinator, **needs) -> None:
        """Wirft VOR einem evcc-Schreib-Service mit konkretem Grund, statt
        still "erfolgreich" zu enden (Karte/Automation erfuhr bisher nichts,
        siehe glow-dashboard#19): ServiceValidationError, wenn der Nutzer es
        beheben kann (evcc nicht konfiguriert, Fahrzeug nicht zuordenbar,
        Loadpoint fehlt, kein Verbrauchswert), sonst HomeAssistantError (evcc
        nicht erreichbar). Die Texte stehen im "exceptions"-Block der
        Uebersetzungen. Die Coordinator-Methoden selbst werfen bewusst nicht
        (zyklische Hintergrundautomatik)."""
        blocker = coordinator.evcc_write_blocker(**needs)
        if blocker is None:
            return
        art, key, placeholders = blocker
        exc = ServiceValidationError if art == "validation" else HomeAssistantError
        raise exc(translation_domain=DOMAIN, translation_key=key, translation_placeholders=placeholders)

    def _evcc_write_rejected() -> HomeAssistantError:
        return HomeAssistantError(translation_domain=DOMAIN, translation_key="evcc_write_rejected")

    async def _handle_set_evcc_charge_plan(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            _raise_if_evcc_blocked(coordinator, need_vehicle=True)
            if not await coordinator.async_set_evcc_charge_plan(call.data["target_soc"], call.data["target_time"]):
                raise _evcc_write_rejected()

    async def _handle_clear_evcc_charge_plan(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            _raise_if_evcc_blocked(coordinator, need_vehicle=True)
            if not await coordinator.async_clear_evcc_charge_plan():
                raise _evcc_write_rejected()

    async def _handle_set_evcc_charge_plan_range_km(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            _raise_if_evcc_blocked(coordinator, need_vehicle=True, need_consumption=True)
            if not await coordinator.async_set_evcc_charge_plan_range_km(
                call.data["target_range_km"], call.data["target_time"]
            ):
                raise _evcc_write_rejected()

    async def _handle_set_evcc_manual_mode(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            _raise_if_evcc_blocked(coordinator, need_loadpoint=True)
            if not await coordinator.async_set_evcc_manual_mode(call.data["mode"]):
                raise _evcc_write_rejected()

    async def _handle_clear_evcc_manual_mode(call: ServiceCall) -> None:
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator:
            await coordinator.async_clear_evcc_manual_mode()

    def _vehicle_image_coordinator(call: ServiceCall) -> EvAssistantCoordinator:
        """Wie _coordinator_for(), wirft bei unbekannter config_entry_id aber
        (ServiceValidationError) statt still nichts zu tun -- Lehre aus
        glow-dashboard#19: kein stilles Scheitern."""
        coordinator = _coordinator_for(hass, call.data["config_entry_id"])
        if coordinator is None:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_config_entry")
        return coordinator

    async def _refresh_vehicle_image_entity(entry_id: str) -> None:
        from .image import IMAGE_ENTITIES_KEY

        entity = hass.data.get(IMAGE_ENTITIES_KEY, {}).get(entry_id)
        if entity is not None:
            await entity.async_refresh_from_disk()

    async def _handle_set_vehicle_image(call: ServiceCall) -> None:
        from homeassistant.components.file_upload import process_uploaded_file

        coordinator = _vehicle_image_coordinator(call)
        entry_id = call.data["config_entry_id"]
        file_id = call.data["file_id"]
        directory = images.image_dir(hass.config.config_dir)

        def _process() -> tuple[bytes, str]:
            # process_uploaded_file() loescht die Upload-Datei am Ende des
            # Blocks und gehoert zusammen mit der Verarbeitung in EINEN
            # Executor-Aufruf (siehe dessen Docstring).
            with process_uploaded_file(hass, file_id) as path:
                return images.process_image(path)

        try:
            data, ext = await hass.async_add_executor_job(_process)
        except ValueError as err:  # unbekannte/abgelaufene file_id
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unknown_file_id") from err
        except images.ImageProcessingError as err:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key=err.key, translation_placeholders=err.placeholders
            ) from err
        except OSError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="image_io_error") from err
        try:
            await hass.async_add_executor_job(images.store_image, directory, entry_id, data, ext)
        except OSError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="image_io_error") from err
        coordinator._log_event("fahrzeugbild", "gesetzt")
        coordinator._save_soon()
        await _refresh_vehicle_image_entity(entry_id)

    async def _handle_clear_vehicle_image(call: ServiceCall) -> None:
        coordinator = _vehicle_image_coordinator(call)
        entry_id = call.data["config_entry_id"]
        directory = images.image_dir(hass.config.config_dir)
        try:
            removed = await hass.async_add_executor_job(images.remove_images, directory, entry_id)
        except OSError as err:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="image_io_error") from err
        if removed:
            coordinator._log_event("fahrzeugbild", "entfernt")
            coordinator._save_soon()
        await _refresh_vehicle_image_entity(entry_id)

    hass.services.async_register(DOMAIN, SERVICE_LOG, _handle_log, schema=LOG_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_DISCARD, _handle_discard, schema=DISCARD_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_SIMULATE, _handle_simulate, schema=SIMULATE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_EDIT, _handle_edit, schema=EDIT_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_DELETE, _handle_delete, schema=DELETE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_LOG_TRIP, _handle_log_trip, schema=LOG_TRIP_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_DISCARD_TRIP, _handle_discard_trip, schema=DISCARD_TRIP_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_EXPORT_TRIPS, _handle_export_trips, schema=EXPORT_TRIPS_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_EXPORT_EVENT_LOG, _handle_export_event_log, schema=EXPORT_EVENT_LOG_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_REBUILD_DEPARTURE_PROFILE, _handle_rebuild_departure_profile,
        schema=REBUILD_DEPARTURE_PROFILE_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_RECONCILE_HOME_SESSIONS, _handle_reconcile_home_sessions,
        schema=RECONCILE_HOME_SESSIONS_SCHEMA, supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_RESET_LIFETIME_KPIS, _handle_reset_lifetime_kpis, schema=RESET_LIFETIME_KPIS_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_EXPORT_BACKUP, _handle_export_backup, schema=EXPORT_BACKUP_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_RESTORE_BACKUP, _handle_restore_backup, schema=RESTORE_BACKUP_SCHEMA
    )
    hass.services.async_register(DOMAIN, SERVICE_SIMULATE_TRIP, _handle_simulate_trip, schema=SIMULATE_TRIP_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_EDIT_TRIP, _handle_edit_trip, schema=EDIT_TRIP_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_DELETE_TRIP, _handle_delete_trip, schema=DELETE_TRIP_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_SONDERFAHRT, _handle_sonderfahrt, schema=SONDERFAHRT_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_SET_URLAUB_ZEITRAUM, _handle_set_urlaub_zeitraum, schema=SET_URLAUB_ZEITRAUM_SCHEMA
    )
    hass.services.async_register(DOMAIN, SERVICE_ADD_LADEKARTE, _handle_add_ladekarte, schema=ADD_LADEKARTE_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_EDIT_LADEKARTE, _handle_edit_ladekarte, schema=EDIT_LADEKARTE_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE_LADEKARTE, _handle_delete_ladekarte, schema=DELETE_LADEKARTE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_ADD_LADEKARTE_PREISSTUFE, _handle_add_ladekarte_preisstufe,
        schema=ADD_LADEKARTE_PREISSTUFE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE_LADEKARTE_PREISSTUFE, _handle_delete_ladekarte_preisstufe,
        schema=DELETE_LADEKARTE_PREISSTUFE_SCHEMA,
    )
    hass.services.async_register(DOMAIN, SERVICE_IMPORT_TRIPS, _handle_import_trips, schema=IMPORT_TRIPS_SCHEMA)
    hass.services.async_register(DOMAIN, SERVICE_ADD_MAINTENANCE, _handle_add_maintenance, schema=ADD_MAINTENANCE_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_EDIT_MAINTENANCE, _handle_edit_maintenance, schema=EDIT_MAINTENANCE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_DELETE_MAINTENANCE, _handle_delete_maintenance, schema=DELETE_MAINTENANCE_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_MARK_MAINTENANCE_DONE, _handle_mark_maintenance_done,
        schema=MARK_MAINTENANCE_DONE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_USAGE_PROFILE_BUFFER_KM, _handle_set_usage_profile_buffer_km,
        schema=SET_USAGE_PROFILE_BUFFER_KM_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_WEEKLY_FULL_CHARGE_ENABLED, _handle_set_weekly_full_charge_enabled,
        schema=SET_WEEKLY_FULL_CHARGE_ENABLED_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_EVCC_MODE_CONTROL_TARGET_SOC_MAX, _handle_set_evcc_mode_control_target_soc_max,
        schema=SET_EVCC_MODE_CONTROL_TARGET_SOC_MAX_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE,
        _handle_set_evcc_realtime_override_min_solar_share,
        schema=SET_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE_SCHEMA,
    )
    hass.services.async_register(DOMAIN, SERVICE_URLAUB_SEIT, _handle_urlaub_seit, schema=URLAUB_SEIT_SCHEMA)
    hass.services.async_register(
        DOMAIN, SERVICE_URLAUB_RUECKGAENGIG, _handle_urlaub_rueckgaengig, schema=URLAUB_RUECKGAENGIG_SCHEMA
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_EVCC_MODE_CONTROL_PAUSE, _handle_set_evcc_mode_control_pause,
        schema=SET_EVCC_MODE_CONTROL_PAUSE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_EVCC_CHARGE_PLAN, _handle_set_evcc_charge_plan,
        schema=SET_EVCC_CHARGE_PLAN_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CLEAR_EVCC_CHARGE_PLAN, _handle_clear_evcc_charge_plan,
        schema=CLEAR_EVCC_CHARGE_PLAN_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_EVCC_CHARGE_PLAN_RANGE_KM, _handle_set_evcc_charge_plan_range_km,
        schema=SET_EVCC_CHARGE_PLAN_RANGE_KM_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_EVCC_MANUAL_MODE, _handle_set_evcc_manual_mode,
        schema=SET_EVCC_MANUAL_MODE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CLEAR_EVCC_MANUAL_MODE, _handle_clear_evcc_manual_mode,
        schema=CLEAR_EVCC_MANUAL_MODE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_SET_VEHICLE_IMAGE, _handle_set_vehicle_image,
        schema=SET_VEHICLE_IMAGE_SCHEMA,
    )
    hass.services.async_register(
        DOMAIN, SERVICE_CLEAR_VEHICLE_IMAGE, _handle_clear_vehicle_image,
        schema=CLEAR_VEHICLE_IMAGE_SCHEMA,
    )


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        # Default statt KeyError: async_unload_entry kann theoretisch auch
        # aufgerufen werden, wenn der Eintrag hier nie ankam (z.B. wenn
        # async_setup_entry vor dem hass.data-Eintrag fehlgeschlagen ist).
        coordinator = hass.data[DOMAIN].pop(entry.entry_id, None)
        if coordinator is not None:
            await coordinator.async_shutdown()
        # hass.data[DOMAIN] enthaelt neben den Coordinators auch die Flags
        # _ev_panel/_ev_panel_static/_ev_websocket -- "leer" wird es nie,
        # deshalb nur auf verbleibende Coordinators pruefen.
        if not any(isinstance(v, EvAssistantCoordinator) for v in hass.data[DOMAIN].values()):
            _async_unregister_panel(hass)
            glow_card.async_unload_glow_card(hass)
            for service in (
                SERVICE_LOG, SERVICE_DISCARD, SERVICE_SIMULATE, SERVICE_EDIT, SERVICE_DELETE,
                SERVICE_LOG_TRIP, SERVICE_DISCARD_TRIP, SERVICE_EXPORT_TRIPS, SERVICE_EXPORT_EVENT_LOG,
                SERVICE_SIMULATE_TRIP,
                SERVICE_EDIT_TRIP, SERVICE_DELETE_TRIP, SERVICE_SONDERFAHRT, SERVICE_SET_URLAUB_ZEITRAUM, SERVICE_IMPORT_TRIPS,
                SERVICE_ADD_LADEKARTE, SERVICE_EDIT_LADEKARTE, SERVICE_DELETE_LADEKARTE,
                SERVICE_ADD_LADEKARTE_PREISSTUFE, SERVICE_DELETE_LADEKARTE_PREISSTUFE,
                SERVICE_ADD_MAINTENANCE, SERVICE_EDIT_MAINTENANCE, SERVICE_DELETE_MAINTENANCE,
                SERVICE_MARK_MAINTENANCE_DONE, SERVICE_URLAUB_SEIT, SERVICE_URLAUB_RUECKGAENGIG,
                SERVICE_REBUILD_DEPARTURE_PROFILE, SERVICE_RECONCILE_HOME_SESSIONS,
                SERVICE_SET_WEEKLY_FULL_CHARGE_ENABLED, SERVICE_SET_EVCC_MODE_CONTROL_TARGET_SOC_MAX,
                SERVICE_SET_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE,
                SERVICE_SET_EVCC_MODE_CONTROL_PAUSE,
                SERVICE_SET_EVCC_CHARGE_PLAN, SERVICE_CLEAR_EVCC_CHARGE_PLAN,
                SERVICE_SET_EVCC_CHARGE_PLAN_RANGE_KM, SERVICE_SET_EVCC_MANUAL_MODE,
                SERVICE_CLEAR_EVCC_MANUAL_MODE,
                SERVICE_RESET_LIFETIME_KPIS, SERVICE_EXPORT_BACKUP, SERVICE_RESTORE_BACKUP,
                SERVICE_SET_VEHICLE_IMAGE, SERVICE_CLEAR_VEHICLE_IMAGE,
            ):
                hass.services.async_remove(DOMAIN, service)
        else:
            # Panel mit verbleibenden Fahrzeugen neu registrieren
            remaining = next(
                (e for e in hass.config_entries.async_entries(DOMAIN) if e.entry_id in hass.data[DOMAIN]),
                None,
            )
            if remaining:
                await _async_register_panel(hass, remaining)
    return unload_ok


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Entry wird endgueltig geloescht (nicht bei Unload/Reload): die zugehoerige
    Fahrzeugbild-Datei mit entfernen (siehe images.py)."""
    await hass.async_add_executor_job(images.remove_images, images.image_dir(hass.config.config_dir), entry.entry_id)

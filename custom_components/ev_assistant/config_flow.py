"""Config- und Options-Flow fuer ev_assistant.

Pro Signal waehlbar: eine HA-Entitaet. Dadurch nutzbar mit Hersteller-
Integrationen (Stellantis, VW, ...) und mit jeder anderen Integration,
die ihre Werte als HA-Entitaet bereitstellt (z.B. WiCAN Pro).
"""
from __future__ import annotations

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigEntryState, ConfigFlow, OptionsFlow
from homeassistant.core import callback
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers import selector

from .const import (
    CONF_BATTERY_CHARGE_ENTITY,
    CONF_CO2_PER_KWH,
    CONF_DROP_ENDS,
    CONF_EFFICIENCY,
    CONF_ERSTZULASSUNG,
    CONF_EVCC_BATTERY_PRIORITY_ENABLED,
    CONF_EVCC_DEPARTURE_ENTITY,
    CONF_EVCC_DEPARTURE_FALLBACK_ENABLED,
    CONF_EVCC_DEPARTURE_FALLBACK_TIME,
    CONF_EVCC_DEPARTURE_FALLBACK_WEEKDAY,
    CONF_EVCC_HOST,
    CONF_EVCC_LOADPOINT_TITLE,
    CONF_EVCC_MODE_CONTROL_ENABLED,
    CONF_EVCC_MODE_CONTROL_TARGET_SOC_MAX,
    CONF_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE,
    CONF_EVCC_SOFT_RECHARGE_ENABLED,
    CONF_EVCC_VEHICLE_NAME,
    CONF_GPS_ENTITY,
    CONF_HOME_CHARGING_METHOD,
    CONF_HOME_CONSUMPTION_ENTITY,
    CONF_HOME_ENTITY,
    CONF_HOME_FEEDIN_PRICE_ENTITY,
    CONF_HOME_FEEDIN_PRICE_KWH,
    CONF_HOME_INCLUDES_WALLBOX,
    CONF_HOME_PRICE_ENTITY,
    CONF_HOME_PRICE_KWH,
    CONF_IDLE_TIMEOUT,
    CONF_LADE_MODUS,
    CONF_LEASING_END_DATUM,
    CONF_LEASING_INKL_KM,
    CONF_LEASING_PREIS_MEHR_KM,
    CONF_LEASING_PREIS_MINDER_KM,
    CONF_LEASING_START_DATUM,
    CONF_LEASING_START_KM,
    CONF_LEASING_TOLERANZ_MEHR_KM,
    CONF_LEASING_TOLERANZ_MINDER_KM,
    CONF_MOTOR_DEBOUNCE,
    CONF_MOTOR_ENTITY,
    CONF_NOISE,
    CONF_NOTIFY_ENTITIES,
    CONF_NOTIFY_EVENTS,
    CONF_ODO_ENTITY,
    CONF_OUTSIDE_TEMP_ENTITY,
    CONF_PLUG_DEBOUNCE,
    CONF_PLUG_ENTITY,
    CONF_POWER_ENTITY,
    CONF_POWER_IS_AC,
    CONF_PRECONDITION_START_ENTITY,
    CONF_PRECONDITION_STATUS_ENTITY,
    CONF_PRECONDITION_STOP_ENTITY,
    CONF_PV_FORECAST_ENTITY,
    CONF_PV_FORECAST_TODAY_REMAINING_ENTITY,
    CONF_PV_GENERATION_ENTITY,
    CONF_SOC_ENTITY,
    CONF_SOC_THRESHOLDS,
    CONF_START_DELTA,
    CONF_TANKERKOENIG_FUEL_TYPE,
    CONF_TRIP_AUTO_CONFIRM,
    CONF_TRIP_IDLE_TIMEOUT,
    CONF_TRIP_MIN_KM,
    CONF_URLAUB_ENTITY,
    CONF_URLAUB_KALENDER_ENTITY,
    CONF_USABLE_KWH,
    CONF_USAGE_PROFILE_BUFFER_KM,
    CONF_VEHICLE_HERSTELLER,
    CONF_VEHICLE_MODELL,
    CONF_VERBRENNER_L_100KM,
    CONF_VERBRENNER_PRICE_ENTITY,
    CONF_VERBRENNER_PRICE_PER_LITER,
    CONF_WALLBOX_CHARGING_ENTITY,
    CONF_WALLBOX_CONNECTED_ENTITY,
    CONF_WALLBOX_ENERGY_ENTITY,
    CONF_WALLBOX_MIN_POWER_W,
    CONF_WEEKLY_FULL_CHARGE_ENABLED,
    CONF_WEEKLY_FULL_CHARGE_INTERVAL_DAYS,
    DEFAULT_CO2_PER_KWH_G,
    DEFAULT_DROP_ENDS,
    DEFAULT_EFFICIENCY,
    DEFAULT_EVCC_BATTERY_PRIORITY_ENABLED,
    DEFAULT_EVCC_DEPARTURE_FALLBACK_ENABLED,
    DEFAULT_EVCC_MODE_CONTROL_ENABLED,
    DEFAULT_EVCC_MODE_CONTROL_TARGET_SOC_MAX,
    DEFAULT_EVCC_SOFT_RECHARGE_ENABLED,
    DEFAULT_IDLE_TIMEOUT,
    DEFAULT_LADE_MODUS,
    DEFAULT_MOTOR_DEBOUNCE,
    DEFAULT_NOISE,
    DEFAULT_NOTIFY_EVENTS,
    DEFAULT_PLUG_DEBOUNCE,
    DEFAULT_POWER_IS_AC,
    DEFAULT_SOC_THRESHOLDS,
    DEFAULT_START_DELTA,
    DEFAULT_TRIP_AUTO_CONFIRM,
    DEFAULT_TRIP_IDLE_TIMEOUT,
    DEFAULT_TRIP_MIN_KM,
    DEFAULT_USABLE_KWH,
    DEFAULT_USAGE_PROFILE_BUFFER_KM,
    DEFAULT_WALLBOX_MIN_POWER_W,
    DEFAULT_WEEKLY_FULL_CHARGE_ENABLED,
    DEFAULT_WEEKLY_FULL_CHARGE_INTERVAL_DAYS,
    DOMAIN,
    EVCC_DEPARTURE_FALLBACK_TIME,
    HOME_CHARGING_METHOD_GENERISCH,
    HOME_CHARGING_METHOD_OPTIONS,
    LADE_MODUS_GEMISCHT,
    LADE_MODUS_NUR_AUSWAERTS,
    LADE_MODUS_NUR_ZUHAUSE,
    NOTIFY_EVENTS,
    SOC_THRESHOLD_OPTIONS,
    USAGE_PROFILE_BUFFER_KM_MAX,
    resolve_home_charging_method,
)
from .engine import parse_hhmm_minutes

_SOC_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="battery")
)
_HOME_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="power")
)
_POWER_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="power")
)
_WALLBOX_ENERGY_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="energy")
)
_ODO_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="distance")
)
_VERBRENNER_PRICE_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor")
)
_HOME_PRICE_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor")
)
_GPS_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["person", "device_tracker", "sensor"])
)
_PLUG_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="binary_sensor")
)
_MOTOR_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="binary_sensor")
)
_PV_FORECAST_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor")
)
# Kumulative kWh-Zaehler -- device_class="energy" analog _WALLBOX_ENERGY_
# ENTITY oben (Nutzerkorrektur 2026-09-27: Konsistenz zwischen allen
# Energiezaehler-Feldern, vorher hier abweichend ungefiltert).
_HOME_CONSUMPTION_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="energy")
)
_BATTERY_CHARGE_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="energy")
)
# Kumulativer kWh-Zaehlerstand der PV-ERZEUGUNG, NICHT Momentanleistung --
# device_class="energy" analog _WALLBOX_ENERGY_ENTITY/_HOME_CONSUMPTION_
# ENTITY oben.
_PV_GENERATION_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor", device_class="energy")
)
_HOME_FEEDIN_PRICE_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="sensor")
)
# Kein device_class-Filter: Verbunden-/Laedt-Statussensoren verschiedener
# Wallbox-Integrationen tragen sehr uneinheitliche (oder gar keine)
# device_class (anders als die Energiezaehler-Felder oben) -- analog
# _PLUG_ENTITY.
_WALLBOX_CONNECTED_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="binary_sensor")
)
_WALLBOX_CHARGING_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="binary_sensor")
)
_URLAUB_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["input_boolean", "switch", "binary_sensor"])
)
_URLAUB_KALENDER_ENTITY = selector.EntitySelector(selector.EntitySelectorConfig(domain=["calendar"]))
_OUTSIDE_TEMP_ENTITY = selector.EntitySelector(
    # Kein device_class-Filter: weather.*-Entitaeten setzen "device_class"
    # nicht (die Temperatur steckt im Attribut "temperature", siehe
    # coordinator.py::_extract_temp()), der Filter wuerde sie sonst
    # ausschliessen.
    selector.EntitySelectorConfig(domain=["sensor", "weather"])
)
# Vorklimatisierung (siehe const.py::CONF_PRECONDITION_STATUS_ENTITY): Status
# darf ein sensor, binary_sensor oder climate sein (Hersteller unterscheiden
# sich), Start/Stopp sind Buttons -- die Karte loest sie per button.press aus.
_PRECONDITION_STATUS_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["sensor", "binary_sensor", "climate"])
)
_PRECONDITION_BUTTON_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="button")
)
_TANKERKOENIG_FUEL_TYPE = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[
            {"value": "super", "label": "Super (E5)"},
            {"value": "super_e10", "label": "Super E10"},
            {"value": "diesel", "label": "Diesel"},
        ],
        mode=selector.SelectSelectorMode.DROPDOWN,
    )
)

_EVCC_VEHICLE_NAME = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
)
_EVCC_HOST = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
)
_LADE_MODUS = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[LADE_MODUS_NUR_ZUHAUSE, LADE_MODUS_GEMISCHT, LADE_MODUS_NUR_AUSWAERTS],
        translation_key="lade_modus",
        mode=selector.SelectSelectorMode.LIST,
    )
)
_HOME_CHARGING_METHOD = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=list(HOME_CHARGING_METHOD_OPTIONS),
        translation_key="home_charging_method",
        mode=selector.SelectSelectorMode.LIST,
    )
)
# Freitext "HH:MM" statt vol.Match(...): HAs Formular-Serialisierung (probatio,
# ab Core 2026.9) kennt vol.Match nicht und wirft beim Aufbau des Formulars
# einen 500er -- die Format-Pruefung passiert stattdessen im Schritt selbst
# (siehe _validate_departure_time()).
_TIME_HHMM = selector.TextSelector(
    selector.TextSelectorConfig(type=selector.TextSelectorType.TEXT)
)
_DEPARTURE_ENTITY = selector.EntitySelector(
    selector.EntitySelectorConfig(domain=["input_datetime", "sensor", "calendar"])
)
_NOTIFY_ENTITIES = selector.EntitySelector(
    selector.EntitySelectorConfig(domain="notify", multiple=True)
)
_NOTIFY_EVENTS = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=NOTIFY_EVENTS,
        translation_key="notify_event",
        multiple=True,
        mode=selector.SelectSelectorMode.LIST,
    )
)
_SOC_THRESHOLDS = selector.SelectSelector(
    selector.SelectSelectorConfig(
        options=[{"value": str(v), "label": f"{v} %"} for v in SOC_THRESHOLD_OPTIONS],
        multiple=True,
        mode=selector.SelectSelectorMode.LIST,
    )
)


async def _fetch_evcc_loadpoint_titles(hass, host: str) -> list[str] | None:
    """Verbindung zum evcc-Host testen und die Titel der konfigurierten
    Loadpoints liefern (leere Liste, falls evcc noch keinen hat). `None`
    bei Verbindungsfehler."""
    from homeassistant.helpers.aiohttp_client import async_get_clientsession

    from .evcc_client import EvccClient

    client = EvccClient(host, async_get_clientsession(hass))
    state = await client.async_get_state()
    if state is None:
        return None
    return [lp["title"] for lp in state.get("loadpoints", []) if lp.get("title")]


def _clean(user_input: dict) -> dict:
    """Leere Strings entfernen (nicht gesetzte Optionale)."""
    return {k: v for k, v in user_input.items() if v not in ("", None)}


def build_vehicle_schema(cur: dict) -> vol.Schema:
    """Schritt 1: Fahrzeugdaten + SoC-Entität."""
    def sv(key):
        return {"suggested_value": cur.get(key)}

    return vol.Schema({
        vol.Required(CONF_VEHICLE_HERSTELLER, default=cur.get(CONF_VEHICLE_HERSTELLER, "")): str,
        vol.Required(CONF_VEHICLE_MODELL, default=cur.get(CONF_VEHICLE_MODELL, "")): str,
        vol.Optional(CONF_ERSTZULASSUNG, description=sv(CONF_ERSTZULASSUNG)): selector.DateSelector(),
        vol.Optional(CONF_ODO_ENTITY, description=sv(CONF_ODO_ENTITY)): _ODO_ENTITY,
        vol.Required(CONF_SOC_ENTITY, description=sv(CONF_SOC_ENTITY)): _SOC_ENTITY,
        vol.Required(CONF_USABLE_KWH, default=cur.get(CONF_USABLE_KWH, DEFAULT_USABLE_KWH)): vol.All(
            vol.Coerce(float), vol.Range(min=1.0, max=500.0)),
        vol.Optional(CONF_EFFICIENCY, default=cur.get(CONF_EFFICIENCY, DEFAULT_EFFICIENCY)): vol.All(
            vol.Coerce(float), vol.Range(min=0.1, max=1.0)),
    })


def build_modus_schema(cur: dict) -> vol.Schema:
    """Schritt 2: Lade-Modus -- steuert NUR Sichtbarkeit (Panel-Tabs/Karten,
    welche der folgenden Schritte erscheinen), keine Rechenlogik (siehe
    const.py::resolve_lade_modus()). Jederzeit in der OptionsFlow aenderbar,
    additiv: siehe async_step_modus()/_carry_forward() dort.

    Zusaetzlich (Nutzerwunsch, Issue #1/#2-Diskussion 2026-09-27): wie zuhause
    geladen wird -- steuert, ob als naechstes Schritt "evcc" oder der neue
    Schritt "heimladen" erscheint (siehe async_step_modus() unten). Default
    wird aus dem bereits vorhandenen CONF_EVCC_HOST abgeleitet (siehe
    const.py::resolve_home_charging_method()) -- Bestandsinstallationen mit
    evcc_host bekommen automatisch "evcc", welche ohne automatisch
    "generisch", ohne dass irgendwer aktiv etwas umstellen muss."""
    return vol.Schema({
        vol.Required(
            CONF_LADE_MODUS, default=cur.get(CONF_LADE_MODUS, DEFAULT_LADE_MODUS)
        ): _LADE_MODUS,
        vol.Required(
            CONF_HOME_CHARGING_METHOD,
            default=resolve_home_charging_method(cur.get(CONF_HOME_CHARGING_METHOD), cur.get(CONF_EVCC_HOST)),
        ): _HOME_CHARGING_METHOD,
    })


def build_evcc_schema(cur: dict) -> vol.Schema:
    """Schritt 3 (nur bei home_charging_method == "evcc"): evcc-Host
    (Addon-API direkt, optional), Fahrzeugname. Zusätzlich (rein additiv,
    alle optional): die automatische evcc-Modus-/SoC-Steuerung (siehe
    coordinator.py:: _async_apply_evcc_mode_control(), Default aus), deren
    max. Ziel-SoC (CONF_EVCC_MODE_CONTROL_TARGET_SOC_MAX, Default 80% --
    siehe coordinator.py::_evcc_mode_targets()-Docstring, deckelt taegliches
    Vollladen) sowie deren optionales Haus-Nutzungsprofil (PV-Restprognose heute), die
    Wallbox-Mindestladeleistung fuer die Echtzeit-PV-Über-
    steuerung (siehe engine.apply_realtime_pv_override()/const.py::
    CONF_WALLBOX_MIN_POWER_W), die dynamische Speicher-Vorrang-Steuerung
    waehrend das Auto angesteckt ist (siehe coordinator.py::
    _apply_battery_priority_for_vehicle_presence(), Default aus) und eine
    optionale Urlaubs-Entität (siehe coordinator.py::
    _urlaub_aktiv() -- pausiert die Steuerung und schließt betroffene Tage
    aus den Wochentags-Nutzungsprofilen aus). Ebenfalls additiv: die
    woechentliche Vollladung fuers Zellbalancing (siehe coordinator.py::
    _evcc_mode_targets()/engine.weekly_balancing_due(), Default aus) --
    der Ein/Aus-Schalter ist zusaetzlich direkt aus dem Panel schaltbar
    (siehe async_set_weekly_full_charge_enabled() -- schreibt nach
    entry.data, damit dieser Flow hier nie einen anderen Wert zeigt),
    das Intervall in Tagen bewusst nur hier im Options-Flow.

    home_consumption_entity/battery_charge_entity sind HIER GEBLIEBEN (nicht
    nach "heimladen" umgezogen, anders als zunaechst geplant -- Korrektur
    2026-09-27, Nutzerhinweis: "wenn evcc ausgewaehlt ist, ist hausverbrauch,
    speicherladung nicht mehr konfigurierbar. das brauchen wir aber auch mit
    evcc"): sie speisen das Haus-Nutzungsprofil der evcc-Modus-/SoC-
    Steuerung oben (PV-Ueberschuss-Anrechnung, siehe _house_combined_
    reading_kwh()) UNABHAENGIG von der generischen Solar-/Kosten-Schaetzung
    in "heimladen" -- werden dort ZUSAETZLICH (nicht stattdessen) auch
    angezeigt, da beide Pfade sie fuer jeweils eigene Zwecke brauchen
    koennen, siehe build_heimladen_schema(). home_entity ist stattdessen in
    "ladeleistung" umgezogen (siehe dort), da fuer BEIDE Heimladen-Pfade
    noetig, aber dort thematisch (Ladeleistung/-Erkennung) klarer passend
    als bei den Energiemengen-Feldern hier/in "heimladen"."""
    def sv(key):
        return {"suggested_value": cur.get(key)}

    return vol.Schema({
        vol.Optional(CONF_EVCC_HOST, description=sv(CONF_EVCC_HOST)): _EVCC_HOST,
        vol.Optional(CONF_EVCC_VEHICLE_NAME, description=sv(CONF_EVCC_VEHICLE_NAME)): _EVCC_VEHICLE_NAME,
        vol.Optional(
            CONF_EVCC_MODE_CONTROL_ENABLED,
            default=cur.get(CONF_EVCC_MODE_CONTROL_ENABLED, DEFAULT_EVCC_MODE_CONTROL_ENABLED),
        ): bool,
        vol.Optional(
            CONF_EVCC_MODE_CONTROL_TARGET_SOC_MAX,
            default=cur.get(CONF_EVCC_MODE_CONTROL_TARGET_SOC_MAX, DEFAULT_EVCC_MODE_CONTROL_TARGET_SOC_MAX),
        ): vol.All(vol.Coerce(int), vol.Range(min=1, max=100)),
        vol.Optional(
            CONF_EVCC_SOFT_RECHARGE_ENABLED,
            default=cur.get(CONF_EVCC_SOFT_RECHARGE_ENABLED, DEFAULT_EVCC_SOFT_RECHARGE_ENABLED),
        ): bool,
        vol.Optional(
            CONF_EVCC_DEPARTURE_FALLBACK_TIME,
            default=cur.get(CONF_EVCC_DEPARTURE_FALLBACK_TIME, EVCC_DEPARTURE_FALLBACK_TIME),
        ): _TIME_HHMM,
        vol.Optional(
            CONF_EVCC_DEPARTURE_FALLBACK_ENABLED,
            default=cur.get(CONF_EVCC_DEPARTURE_FALLBACK_ENABLED, DEFAULT_EVCC_DEPARTURE_FALLBACK_ENABLED),
        ): bool,
        **{
            vol.Optional(key, description=sv(key)): _TIME_HHMM
            for key in CONF_EVCC_DEPARTURE_FALLBACK_WEEKDAY
        },
        vol.Optional(CONF_EVCC_DEPARTURE_ENTITY, description=sv(CONF_EVCC_DEPARTURE_ENTITY)): _DEPARTURE_ENTITY,
        vol.Optional(
            CONF_EVCC_BATTERY_PRIORITY_ENABLED,
            default=cur.get(CONF_EVCC_BATTERY_PRIORITY_ENABLED, DEFAULT_EVCC_BATTERY_PRIORITY_ENABLED),
        ): bool,
        vol.Optional(
            CONF_WALLBOX_MIN_POWER_W,
            default=cur.get(CONF_WALLBOX_MIN_POWER_W, DEFAULT_WALLBOX_MIN_POWER_W),
        ): vol.Coerce(float),
        vol.Optional(
            CONF_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE,
            description=sv(CONF_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE),
        ): vol.Coerce(float),
        vol.Optional(
            CONF_WEEKLY_FULL_CHARGE_ENABLED,
            default=cur.get(CONF_WEEKLY_FULL_CHARGE_ENABLED, DEFAULT_WEEKLY_FULL_CHARGE_ENABLED),
        ): bool,
        vol.Optional(
            CONF_WEEKLY_FULL_CHARGE_INTERVAL_DAYS,
            default=cur.get(CONF_WEEKLY_FULL_CHARGE_INTERVAL_DAYS, DEFAULT_WEEKLY_FULL_CHARGE_INTERVAL_DAYS),
        ): vol.Coerce(int),
        vol.Optional(
            CONF_PV_FORECAST_TODAY_REMAINING_ENTITY, description=sv(CONF_PV_FORECAST_TODAY_REMAINING_ENTITY)
        ): _PV_FORECAST_ENTITY,
        vol.Optional(CONF_HOME_CONSUMPTION_ENTITY, description=sv(CONF_HOME_CONSUMPTION_ENTITY)): _HOME_CONSUMPTION_ENTITY,
        vol.Optional(
            CONF_HOME_INCLUDES_WALLBOX, default=bool(cur.get(CONF_HOME_INCLUDES_WALLBOX, False))
        ): bool,
        vol.Optional(CONF_BATTERY_CHARGE_ENTITY, description=sv(CONF_BATTERY_CHARGE_ENTITY)): _BATTERY_CHARGE_ENTITY,
        vol.Optional(CONF_URLAUB_ENTITY, description=sv(CONF_URLAUB_ENTITY)): _URLAUB_ENTITY,
        vol.Optional(
            CONF_URLAUB_KALENDER_ENTITY, description=sv(CONF_URLAUB_KALENDER_ENTITY)
        ): _URLAUB_KALENDER_ENTITY,
    })


def build_heimladen_schema(cur: dict) -> vol.Schema:
    """Schritt 3 (nur bei home_charging_method == "generisch"): generische
    Heimladen-Sensoren, ohne evcc -- ersetzt an dieser Stelle im Flow den
    Schritt "evcc". Enthaelt home_consumption_entity/battery_charge_entity
    AUCH hier (nicht exklusiv -- dieselben CONF_-Schluessel wie im "evcc"-
    Schritt, siehe dortigen Docstring: beide Pfade koennen sie fuer jeweils
    eigene Zwecke brauchen, evcc fuer das Haus-Nutzungsprofil der Modus-
    Steuerung, hier fuer die Solar-/Kosten-Schaetzung unten), aus
    "ladeleistung" umgezogen (wallbox_energy_entity) und aus "vergleich"
    umgezogen (home_price_kwh/home_price_entity) -- alle thematisch "wie
    viel/wie teuer wird zuhause geladen", jetzt an einem Ort statt auf drei
    Schritte verstreut. Zusaetzlich neu (Nutzerwunsch: "gleiche Kosten
    ermitteln wie evcc es macht"): pv_generation_entity + home_feedin_
    price_kwh/_entity fuer die tick-basierte Solaranteil-/Kosten-Schaetzung
    von Heim-Ladesessions (siehe coordinator.py::_process_home_tick()) --
    ALLE zusammen mit home_consumption_entity noetig, sonst bleibt die
    Schaetzung fuer eine Session einfach aus (kein Fallback auf eine
    grobere Naeherung). battery_charge_entity ist dabei rein additiv-
    optional (analog _house_combined_reading_kwh()) -- kein Pflichtfeld
    fuer die Schaetzung selbst.

    home_entity (Wallbox Ladeleistung, Ja/Nein-Signal fuer Session-Start/
    -Ende) ist NICHT hier, sondern im Schritt "ladeleistung" -- braucht
    keinen evcc-Ersatz, ist also fuer BEIDE home_charging_method-Pfade
    gleichermassen noetig, nicht nur fuer "generisch" (Korrektur waehrend
    der Umsetzung: die urspruengliche Migrationstabelle haette es
    faelschlich exklusiv hierher gepackt, was evcc-Nutzern die Moeglichkeit
    genommen haette, es ueberhaupt zu konfigurieren).

    wallbox_connected_entity/wallbox_charging_entity (Nutzerwunsch: "im
    schritt wallbox, sensoren auswaehlbar machen die den status zeigen"):
    optionale eigene Status-Sensoren der Wallbox selbst (z.B. aus deren
    eigener Integration), falls vorhanden -- ersetzen dann in der Wallbox-
    Karte/im generischen Live-Status (siehe coordinator.py::
    home_generic_live_attrs()) die sonst aus home_entity/plug_entity
    abgeleitete Heuristik. Beide unabhaengig voneinander optional, kein
    Pflichtfeld fuer irgendetwas anderes hier."""
    def sv(key):
        return {"suggested_value": cur.get(key)}

    return vol.Schema({
        vol.Optional(CONF_HOME_CONSUMPTION_ENTITY, description=sv(CONF_HOME_CONSUMPTION_ENTITY)): _HOME_CONSUMPTION_ENTITY,
        vol.Optional(
            CONF_HOME_INCLUDES_WALLBOX, default=bool(cur.get(CONF_HOME_INCLUDES_WALLBOX, False))
        ): bool,
        vol.Optional(CONF_BATTERY_CHARGE_ENTITY, description=sv(CONF_BATTERY_CHARGE_ENTITY)): _BATTERY_CHARGE_ENTITY,
        vol.Optional(CONF_WALLBOX_ENERGY_ENTITY, description=sv(CONF_WALLBOX_ENERGY_ENTITY)): _WALLBOX_ENERGY_ENTITY,
        vol.Optional(
            CONF_WALLBOX_CONNECTED_ENTITY, description=sv(CONF_WALLBOX_CONNECTED_ENTITY)
        ): _WALLBOX_CONNECTED_ENTITY,
        vol.Optional(
            CONF_WALLBOX_CHARGING_ENTITY, description=sv(CONF_WALLBOX_CHARGING_ENTITY)
        ): _WALLBOX_CHARGING_ENTITY,
        vol.Optional(CONF_HOME_PRICE_KWH, description=sv(CONF_HOME_PRICE_KWH)): vol.Coerce(float),
        vol.Optional(CONF_HOME_PRICE_ENTITY, description=sv(CONF_HOME_PRICE_ENTITY)): _HOME_PRICE_ENTITY,
        vol.Optional(CONF_PV_GENERATION_ENTITY, description=sv(CONF_PV_GENERATION_ENTITY)): _PV_GENERATION_ENTITY,
        vol.Optional(CONF_HOME_FEEDIN_PRICE_KWH, description=sv(CONF_HOME_FEEDIN_PRICE_KWH)): vol.Coerce(float),
        vol.Optional(
            CONF_HOME_FEEDIN_PRICE_ENTITY, description=sv(CONF_HOME_FEEDIN_PRICE_ENTITY)
        ): _HOME_FEEDIN_PRICE_ENTITY,
    })


def build_evcc_loadpoint_schema(cur: dict, titles: list[str]) -> vol.Schema:
    """Zusatzschritt, nur wenn evcc mehr als einen Loadpoint meldet."""
    return vol.Schema({
        vol.Optional(
            CONF_EVCC_LOADPOINT_TITLE,
            description={"suggested_value": cur.get(CONF_EVCC_LOADPOINT_TITLE)},
        ): selector.SelectSelector(
            selector.SelectSelectorConfig(options=titles, mode=selector.SelectSelectorMode.DROPDOWN)
        ),
    })


def build_power_schema(cur: dict) -> vol.Schema:
    """Schritt 4: Fahrzeug-Ladeleistung + Wallbox-Ladeleistung -- beides
    unabhaengig vom Heimladen-Pfad (evcc oder generisch), daher fuer BEIDE
    home_charging_method-Pfade sichtbar: Fahrzeug-Ladeleistung ist reine
    Fahrzeug-Telemetrie, home_entity (Ja/Nein-Signal "laedt gerade
    zuhause") braucht ebenfalls keinen evcc-Ersatz (siehe coordinator.py::
    _set_home()). wallbox_energy_entity dagegen ist in den neuen Schritt
    "heimladen" umgezogen (Nutzerwunsch 2026-09-27: kumulative Energie-
    messung gehoert thematisch zum Home-Charging-Themenblock, nicht zur
    reinen Ladeleistung hier)."""
    def sv(key):
        return {"suggested_value": cur.get(key)}

    return vol.Schema({
        vol.Optional(CONF_POWER_ENTITY, description=sv(CONF_POWER_ENTITY)): _POWER_ENTITY,
        vol.Optional(CONF_POWER_IS_AC, default=cur.get(CONF_POWER_IS_AC, DEFAULT_POWER_IS_AC)): bool,
        vol.Optional(CONF_HOME_ENTITY, description=sv(CONF_HOME_ENTITY)): _HOME_ENTITY,
    })


def build_output_schema(cur: dict) -> vol.Schema:
    """Schritt 4: Wie (Zielgeraete) und wofuer (Ereignisse) benachrichtigt wird."""
    def sv(key):
        return {"suggested_value": cur.get(key)}

    return vol.Schema({
        vol.Optional(CONF_NOTIFY_ENTITIES, description=sv(CONF_NOTIFY_ENTITIES)): _NOTIFY_ENTITIES,
        vol.Optional(
            # list(...): DEFAULT_NOTIFY_EVENTS ist bewusst ein Tupel (siehe const.py,
            # verhindert geteilte In-Place-Mutation), SelectSelector(multiple=True)
            # verlangt aber zwingend eine list -- ohne die Konvertierung bricht ein
            # neuer Eintrag, sobald dieses Feld unveraendert (ohne user_input) bleibt.
            CONF_NOTIFY_EVENTS, default=list(cur.get(CONF_NOTIFY_EVENTS, DEFAULT_NOTIFY_EVENTS))
        ): _NOTIFY_EVENTS,
        vol.Optional(
            CONF_SOC_THRESHOLDS, default=list(cur.get(CONF_SOC_THRESHOLDS, DEFAULT_SOC_THRESHOLDS))
        ): _SOC_THRESHOLDS,
    })


def build_detection_schema(cur: dict) -> vol.Schema:
    """Schritt 5: ChargeDetector-Schwellwerte."""
    def sv(key):
        return {"suggested_value": cur.get(key)}

    return vol.Schema({
        vol.Optional(CONF_START_DELTA, default=cur.get(CONF_START_DELTA, DEFAULT_START_DELTA)): vol.Coerce(float),
        vol.Optional(CONF_NOISE, default=cur.get(CONF_NOISE, DEFAULT_NOISE)): vol.Coerce(float),
        vol.Optional(CONF_IDLE_TIMEOUT, default=cur.get(CONF_IDLE_TIMEOUT, DEFAULT_IDLE_TIMEOUT)): vol.Coerce(float),
        vol.Optional(CONF_DROP_ENDS, default=cur.get(CONF_DROP_ENDS, DEFAULT_DROP_ENDS)): vol.Coerce(float),
        vol.Optional(CONF_PLUG_ENTITY, description=sv(CONF_PLUG_ENTITY)): _PLUG_ENTITY,
        vol.Optional(
            CONF_PLUG_DEBOUNCE, default=cur.get(CONF_PLUG_DEBOUNCE, DEFAULT_PLUG_DEBOUNCE)
        ): vol.Coerce(float),
    })


def build_trip_schema(cur: dict) -> vol.Schema:
    """Schritt 6: TripDetector-Schwellwerte + GPS."""
    def sv(key):
        return {"suggested_value": cur.get(key)}

    return vol.Schema({
        vol.Optional(CONF_TRIP_MIN_KM, default=cur.get(CONF_TRIP_MIN_KM, DEFAULT_TRIP_MIN_KM)): vol.Coerce(float),
        vol.Optional(
            CONF_TRIP_IDLE_TIMEOUT, default=cur.get(CONF_TRIP_IDLE_TIMEOUT, DEFAULT_TRIP_IDLE_TIMEOUT)
        ): vol.Coerce(float),
        vol.Optional(CONF_GPS_ENTITY, description=sv(CONF_GPS_ENTITY)): _GPS_ENTITY,
        vol.Optional(CONF_MOTOR_ENTITY, description=sv(CONF_MOTOR_ENTITY)): _MOTOR_ENTITY,
        vol.Optional(
            CONF_MOTOR_DEBOUNCE, default=cur.get(CONF_MOTOR_DEBOUNCE, DEFAULT_MOTOR_DEBOUNCE)
        ): vol.Coerce(float),
        vol.Optional(
            CONF_TRIP_AUTO_CONFIRM, default=cur.get(CONF_TRIP_AUTO_CONFIRM, DEFAULT_TRIP_AUTO_CONFIRM)
        ): bool,
        # Seit 0.99.52 km statt % (fester Zuschlag). Ein gespeicherter
        # %-Wert bleibt unberuehrt in entry.data (Rueckfall bei unbekanntem
        # Verbrauch), das Feld ist nur nicht mehr im Formular.
        vol.Optional(
            CONF_USAGE_PROFILE_BUFFER_KM,
            default=cur.get(CONF_USAGE_PROFILE_BUFFER_KM, DEFAULT_USAGE_PROFILE_BUFFER_KM),
        ): vol.All(vol.Coerce(float), vol.Range(min=0, max=USAGE_PROFILE_BUFFER_KM_MAX)),
        vol.Optional(CONF_PV_FORECAST_ENTITY, description=sv(CONF_PV_FORECAST_ENTITY)): _PV_FORECAST_ENTITY,
        vol.Optional(CONF_OUTSIDE_TEMP_ENTITY, description=sv(CONF_OUTSIDE_TEMP_ENTITY)): _OUTSIDE_TEMP_ENTITY,
        vol.Optional(
            CONF_PRECONDITION_STATUS_ENTITY, description=sv(CONF_PRECONDITION_STATUS_ENTITY)
        ): _PRECONDITION_STATUS_ENTITY,
        vol.Optional(
            CONF_PRECONDITION_START_ENTITY, description=sv(CONF_PRECONDITION_START_ENTITY)
        ): _PRECONDITION_BUTTON_ENTITY,
        vol.Optional(
            CONF_PRECONDITION_STOP_ENTITY, description=sv(CONF_PRECONDITION_STOP_ENTITY)
        ): _PRECONDITION_BUTTON_ENTITY,
    })


def build_leasing_schema(cur: dict) -> vol.Schema:
    """Schritt 6b: Leasing-Kilometerbudget -- alle Felder optional. Ohne
    leasing_inkl_km/leasing_end_datum gilt Leasing als deaktiviert (siehe
    coordinator.py::leasing_stats()), dann bleibt der Schritt einfach leer."""
    def sv(key):
        return {"suggested_value": cur.get(key)}

    return vol.Schema({
        vol.Optional(CONF_LEASING_START_KM, description=sv(CONF_LEASING_START_KM)): vol.Coerce(float),
        vol.Optional(CONF_LEASING_START_DATUM, description=sv(CONF_LEASING_START_DATUM)): selector.DateSelector(),
        vol.Optional(CONF_LEASING_END_DATUM, description=sv(CONF_LEASING_END_DATUM)): selector.DateSelector(),
        vol.Optional(CONF_LEASING_INKL_KM, description=sv(CONF_LEASING_INKL_KM)): vol.Coerce(float),
        vol.Optional(CONF_LEASING_PREIS_MEHR_KM, description=sv(CONF_LEASING_PREIS_MEHR_KM)): vol.Coerce(float),
        vol.Optional(CONF_LEASING_PREIS_MINDER_KM, description=sv(CONF_LEASING_PREIS_MINDER_KM)): vol.Coerce(float),
        vol.Optional(
            CONF_LEASING_TOLERANZ_MEHR_KM, description=sv(CONF_LEASING_TOLERANZ_MEHR_KM)
        ): vol.Coerce(float),
        vol.Optional(
            CONF_LEASING_TOLERANZ_MINDER_KM, description=sv(CONF_LEASING_TOLERANZ_MINDER_KM)
        ): vol.Coerce(float),
    })


def build_comparison_schema(cur: dict) -> vol.Schema:
    """Schritt 9: Kostenvergleich Verbrenner.

    Kraftstoffpreis-Prioritaet: tankerkoenig_fuel_type (guenstigste offene
    Tankerkoenig-Station, automatisch ermittelt) > verbrenner_price_entity
    (eigene Entitaet) > verbrenner_price_per_liter (fester Wert). Nur eines
    davon konfigurieren, je nachdem, welche Quelle genutzt werden soll.

    home_price_kwh/home_price_entity sind in den neuen Schritt "heimladen"
    umgezogen (Nutzerwunsch 2026-09-27: gehoert thematisch zu den anderen
    Heimladen-Energiemengen-Feldern, nicht zum Verbrenner-Vergleich hier)."""
    def sv(key):
        return {"suggested_value": cur.get(key)}

    return vol.Schema({
        vol.Optional(CONF_VERBRENNER_L_100KM, description=sv(CONF_VERBRENNER_L_100KM)): vol.Coerce(float),
        vol.Optional(CONF_VERBRENNER_PRICE_PER_LITER, description=sv(CONF_VERBRENNER_PRICE_PER_LITER)): vol.Coerce(float),
        vol.Optional(CONF_VERBRENNER_PRICE_ENTITY, description=sv(CONF_VERBRENNER_PRICE_ENTITY)): _VERBRENNER_PRICE_ENTITY,
        vol.Optional(CONF_TANKERKOENIG_FUEL_TYPE, description=sv(CONF_TANKERKOENIG_FUEL_TYPE)): _TANKERKOENIG_FUEL_TYPE,
        vol.Optional(
            CONF_CO2_PER_KWH, default=cur.get(CONF_CO2_PER_KWH, DEFAULT_CO2_PER_KWH_G)
        ): vol.Coerce(float),
    })


def _validate_departure_time(cleaned: dict, errors: dict) -> None:
    """Prueft die Rueckfall-Abfahrtszeit ("HH:MM"); ungueltig -> Feldfehler.
    Leer/fehlend ist erlaubt (dann gilt der Standard)."""
    value = cleaned.get(CONF_EVCC_DEPARTURE_FALLBACK_TIME)
    if value is not None and parse_hhmm_minutes(value) is None:
        errors[CONF_EVCC_DEPARTURE_FALLBACK_TIME] = "invalid_time"
    for key in CONF_EVCC_DEPARTURE_FALLBACK_WEEKDAY:
        # je Wochentag leer erlaubt (= globale Rueckfallzeit)
        weekday_value = cleaned.get(key)
        if weekday_value not in (None, "") and parse_hhmm_minutes(weekday_value) is None:
            errors[key] = "invalid_time"


def _has_vehicle_name(data: dict) -> bool:
    return bool(data.get(CONF_VEHICLE_HERSTELLER)) and bool(data.get(CONF_VEHICLE_MODELL))


def _noise_ok(data: dict) -> bool:
    """SoC-Rauschen muss kleiner sein als die Start-Schwelle (siehe
    strings.json-Beschreibung von Schritt 5) -- sonst sieht jede Messung wie
    ein Ladestart aus (start_delta wird durch Rauschen allein erreicht).
    Beide Felder haben in build_detection_schema() einen Default, sind in
    cleaned user_input also immer vorhanden."""
    noise = data.get(CONF_NOISE, DEFAULT_NOISE)
    start_delta = data.get(CONF_START_DELTA, DEFAULT_START_DELTA)
    return noise < start_delta


def _all_step_schema_keys() -> set[str]:
    """Alle Config-Keys, die eines der 9 Options-Flow-Formulare (bzw. je
    nach home_charging_method "evcc" ODER "heimladen", nie beide) abdeckt."""
    schemas = (
        build_vehicle_schema({}), build_modus_schema({}), build_evcc_schema({}),
        build_heimladen_schema({}), build_power_schema({}), build_output_schema({}),
        build_detection_schema({}), build_trip_schema({}), build_leasing_schema({}),
        build_comparison_schema({}),
    )
    return {str(key) for schema in schemas for key in schema.schema}


def _carry_forward(current: dict, data: dict, schema: vol.Schema) -> dict:
    """Werte fuer alle Felder von `schema` aus `current` in `data`
    uebernehmen, falls dort noch nicht gesetzt -- fuer Schritte, die der
    Lade-Modus bedingt ueberspringt (siehe async_step_modus() in beiden
    Flows). Ohne das wuerden deren bereits konfigurierte Werte beim
    Speichern als "nicht mehr angegeben" geloescht (siehe
    _all_step_schema_keys()/"preserved"-Logik in async_step_vergleich()),
    obwohl der Nutzer sie nur voruebergehend nicht mehr sieht, nicht
    zuruecksetzen wollte."""
    result = dict(data)
    for key in schema.schema:
        k = str(key)
        if k not in result and k in current:
            result[k] = current[k]
    return result


def _merge_step(data: dict, cleaned: dict, schema: vol.Schema) -> dict:
    """Ergebnis eines Options-Schritts in die bisherige Konfiguration
    uebernehmen -- Felder dieses Schritts, die der Nutzer GELEERT hat (fehlen
    in `cleaned`), werden entfernt. Noetig, weil einzelne Felder (z.B.
    home_consumption_entity/battery_charge_entity) in mehreren Schritten
    vorkommen und der Lade-Modus-Schritt den Wert des jeweils uebersprungenen
    Pfads aus der alten Konfiguration vorab in `data` kopiert (siehe
    _carry_forward()) -- ohne dieses Entfernen liesse sich so ein Feld in
    keinem der beiden Pfade je loeschen."""
    result = dict(data)
    for key in schema.schema:
        k = str(key)
        if k not in cleaned:
            result.pop(k, None)
    result.update(cleaned)
    return result


class EvAssistantConfigFlow(ConfigFlow, domain=DOMAIN):
    """Mehrschrittige Ersteinrichtung (9 Schritte, davon 2 fuer
    LADE_MODUS_NUR_AUSWAERTS uebersprungen -- siehe async_step_modus()).

    1 fahrzeug:    Eckdaten, ODO, SoC-Entitaet, Akkugroesse.
    2 modus:       Lade-Modus (steuert nur Sichtbarkeit, siehe const.py) +
                   Heimladen-Methode (evcc vs. generisch -- steuert, welcher
                   der beiden folgenden Schritte erscheint).
    3 evcc ODER heimladen (nie beide): evcc-Host (Addon-API direkt) +
                   Fahrzeugname, ggf. gefolgt vom Zwischenschritt
                   evcc_loadpoint (nur bei mehr als einem Loadpoint) -- ODER
                   generische Heimladen-Sensoren (Wallbox-Ladeleistung/
                   -Energiezaehler, Hausverbrauch, Heimstrompreis, optionale
                   Solaranteil-/Kosten-Schaetzung ohne evcc).
                   -- BEIDE UEBERSPRUNGEN bei "nur_auswaerts".
    4 ladeleistung: Fahrzeug-Ladeleistung (Telemetrie, unabhaengig vom
                   Heimladen-Pfad). -- UEBERSPRUNGEN bei "nur_auswaerts".
    5 ausgabe:     Push-Benachrichtigung.
    6 erkennung:   ChargeDetector-Schwellwerte.
    7 fahrtenbuch: TripDetector + GPS.
    8 leasing:     Optionales Leasing-Kilometerbudget.
    9 vergleich:   Kostenvergleich; legt Eintrag an.
    """

    VERSION = 2

    def __init__(self) -> None:
        self._data: dict = {}
        self._evcc_loadpoints: list[str] = []

    async def async_step_user(self, user_input=None) -> FlowResult:
        return await self.async_step_fahrzeug(user_input)

    async def async_step_fahrzeug(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            cleaned = _clean(user_input)
            if not _has_vehicle_name(cleaned):
                errors["base"] = "vehicle_name_required"
            else:
                # unique_id = SoC-Entity: praktisch immer 1:1 an ein
                # physisches Fahrzeug gebunden (kommt aus dessen Hersteller-
                # Integration/OBD-Dongle) -- verhindert, dasselbe Fahrzeug
                # aus Versehen zweimal einzurichten. Nur bei der
                # Ersteinrichtung geprueft, nicht beim Reconfigure (siehe
                # OptionsFlow), das die Fahrzeug-Identitaet nicht aendert.
                await self.async_set_unique_id(cleaned[CONF_SOC_ENTITY])
                self._abort_if_unique_id_configured()
                self._data = {**self._data, **cleaned}
                return await self.async_step_modus()

        cur = user_input if user_input is not None else self._data
        return self.async_show_form(
            step_id="fahrzeug", data_schema=build_vehicle_schema(cur), errors=errors
        )

    async def async_step_modus(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            if self._data.get(CONF_LADE_MODUS) == LADE_MODUS_NUR_AUSWAERTS:
                return await self.async_step_ausgabe()
            if self._data.get(CONF_HOME_CHARGING_METHOD) == HOME_CHARGING_METHOD_GENERISCH:
                return await self.async_step_heimladen()
            return await self.async_step_evcc()

        cur = user_input if user_input is not None else self._data
        return self.async_show_form(
            step_id="modus", data_schema=build_modus_schema(cur)
        )

    async def async_step_evcc(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            cleaned = _clean(user_input)
            host = cleaned.get(CONF_EVCC_HOST)
            titles: list[str] = []
            if host:
                found = await _fetch_evcc_loadpoint_titles(self.hass, host)
                if found is None:
                    errors["base"] = "cannot_connect"
                else:
                    titles = found
            _validate_departure_time(cleaned, errors)
            if not errors:
                self._data = {**self._data, **cleaned}
                if len(titles) > 1:
                    self._evcc_loadpoints = titles
                    return await self.async_step_evcc_loadpoint()
                self._data.pop(CONF_EVCC_LOADPOINT_TITLE, None)
                return await self.async_step_ladeleistung()

        cur = user_input if user_input is not None else self._data
        return self.async_show_form(
            step_id="evcc", data_schema=build_evcc_schema(cur), errors=errors
        )

    async def async_step_evcc_loadpoint(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            return await self.async_step_ladeleistung()

        return self.async_show_form(
            step_id="evcc_loadpoint",
            data_schema=build_evcc_loadpoint_schema(self._data, self._evcc_loadpoints),
        )

    async def async_step_heimladen(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            return await self.async_step_ladeleistung()

        cur = user_input if user_input is not None else self._data
        return self.async_show_form(
            step_id="heimladen", data_schema=build_heimladen_schema(cur)
        )

    async def async_step_ladeleistung(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            return await self.async_step_ausgabe()

        cur = user_input if user_input is not None else self._data
        return self.async_show_form(
            step_id="ladeleistung", data_schema=build_power_schema(cur)
        )

    async def async_step_ausgabe(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            return await self.async_step_erkennung()

        cur = user_input if user_input is not None else self._data
        return self.async_show_form(
            step_id="ausgabe", data_schema=build_output_schema(cur)
        )

    async def async_step_erkennung(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            cleaned = _clean(user_input)
            if not _noise_ok(cleaned):
                errors["base"] = "noise_too_high"
            else:
                self._data = {**self._data, **cleaned}
                return await self.async_step_fahrtenbuch()

        cur = user_input if user_input is not None else self._data
        return self.async_show_form(
            step_id="erkennung", data_schema=build_detection_schema(cur), errors=errors
        )

    async def async_step_fahrtenbuch(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            return await self.async_step_leasing()

        cur = user_input if user_input is not None else self._data
        return self.async_show_form(
            step_id="fahrtenbuch", data_schema=build_trip_schema(cur)
        )

    async def async_step_leasing(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            return await self.async_step_vergleich()

        cur = user_input if user_input is not None else self._data
        return self.async_show_form(
            step_id="leasing", data_schema=build_leasing_schema(cur)
        )

    async def async_step_vergleich(self, user_input=None) -> FlowResult:
        if user_input is not None:
            cleaned = _clean(user_input)
            self._data = {**self._data, **cleaned}
            hersteller = self._data.get(CONF_VEHICLE_HERSTELLER)
            modell = self._data.get(CONF_VEHICLE_MODELL)
            fahrzeug = f"{hersteller} {modell}".strip() if (hersteller or modell) else None
            title = f"EV Assistant ({fahrzeug})" if fahrzeug else "EV Assistant"
            return self.async_create_entry(title=title, data=self._data)

        cur = self._data
        return self.async_show_form(
            step_id="vergleich", data_schema=build_comparison_schema(cur)
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return EvAssistantOptionsFlow(config_entry)


class EvAssistantOptionsFlow(OptionsFlow):
    """Spiegelt dieselbe 9-Schritt-Kette wie die Ersteinrichtung (siehe
    EvAssistantConfigFlow-Docstring). Der Lade-Modus ist HIER jederzeit
    aenderbar (nicht nur bei der Ersteinrichtung) -- ein Wechsel ist rein
    additiv/nicht destruktiv: siehe async_step_modus()/_carry_forward()."""

    def __init__(self, config_entry: ConfigEntry) -> None:
        self._entry = config_entry
        self._data: dict = {}
        self._evcc_loadpoints: list[str] = []

    def _current(self) -> dict:
        return {**self._entry.data, **self._entry.options, **self._data}

    async def async_step_init(self, user_input=None) -> FlowResult:
        return await self.async_step_fahrzeug(user_input)

    async def async_step_fahrzeug(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            cleaned = _clean(user_input)
            if not _has_vehicle_name(cleaned):
                errors["base"] = "vehicle_name_required"
            else:
                self._data = {**self._data, **cleaned}
                return await self.async_step_modus()

        return self.async_show_form(
            step_id="fahrzeug", data_schema=build_vehicle_schema(self._current()), errors=errors
        )

    async def async_step_modus(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            if self._data.get(CONF_LADE_MODUS) == LADE_MODUS_NUR_AUSWAERTS:
                # evcc-/Heimladen-/Ladeleistungs-Schritte werden jetzt
                # uebersprungen -- ihre bereits konfigurierten Werte
                # trotzdem unveraendert uebernehmen (siehe _carry_forward()),
                # sonst wuerden sie beim Speichern als "nicht mehr angegeben"
                # geloescht statt nur nicht mehr angezeigt/genutzt zu werden.
                current = self._current()
                self._data = _carry_forward(current, self._data, build_evcc_schema({}))
                self._data = _carry_forward(current, self._data, build_heimladen_schema({}))
                self._data = _carry_forward(current, self._data, build_power_schema({}))
                if CONF_EVCC_LOADPOINT_TITLE not in self._data and CONF_EVCC_LOADPOINT_TITLE in current:
                    self._data[CONF_EVCC_LOADPOINT_TITLE] = current[CONF_EVCC_LOADPOINT_TITLE]
                return await self.async_step_ausgabe()
            # Nur einer der beiden Pfade wird je Durchlauf gezeigt (Nutzer-
            # wunsch: "steuert welcher der beiden folgenden Schritte
            # erscheint -- niemals beide") -- der jeweils andere wird analog
            # zum nur_auswaerts-Fall oben unveraendert uebernommen, damit ein
            # spaeteres Zurueckwechseln (Nutzerwunsch: "falls man mal von
            # evcc weg will") die alten Werte wiederfindet statt bei 0
            # anzufangen.
            current = self._current()
            if self._data.get(CONF_HOME_CHARGING_METHOD) == HOME_CHARGING_METHOD_GENERISCH:
                self._data = _carry_forward(current, self._data, build_evcc_schema({}))
                return await self.async_step_heimladen()
            self._data = _carry_forward(current, self._data, build_heimladen_schema({}))
            return await self.async_step_evcc()

        return self.async_show_form(
            step_id="modus", data_schema=build_modus_schema(self._current())
        )

    async def async_step_evcc(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            cleaned = _clean(user_input)
            host = cleaned.get(CONF_EVCC_HOST)
            titles: list[str] = []
            if host:
                found = await _fetch_evcc_loadpoint_titles(self.hass, host)
                if found is None:
                    errors["base"] = "cannot_connect"
                else:
                    titles = found
            _validate_departure_time(cleaned, errors)
            if not errors:
                self._data = _merge_step(self._data, cleaned, build_evcc_schema({}))
                if len(titles) > 1:
                    self._evcc_loadpoints = titles
                    return await self.async_step_evcc_loadpoint()
                self._data.pop(CONF_EVCC_LOADPOINT_TITLE, None)
                return await self.async_step_ladeleistung()

        return self.async_show_form(
            step_id="evcc", data_schema=build_evcc_schema(self._current()), errors=errors
        )

    async def async_step_evcc_loadpoint(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            return await self.async_step_ladeleistung()

        return self.async_show_form(
            step_id="evcc_loadpoint",
            data_schema=build_evcc_loadpoint_schema(self._current(), self._evcc_loadpoints),
        )

    async def async_step_heimladen(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = _merge_step(self._data, _clean(user_input), build_heimladen_schema({}))
            return await self.async_step_ladeleistung()

        return self.async_show_form(
            step_id="heimladen", data_schema=build_heimladen_schema(self._current())
        )

    async def async_step_ladeleistung(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            return await self.async_step_ausgabe()

        return self.async_show_form(
            step_id="ladeleistung", data_schema=build_power_schema(self._current())
        )

    async def async_step_ausgabe(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            return await self.async_step_erkennung()

        return self.async_show_form(
            step_id="ausgabe", data_schema=build_output_schema(self._current())
        )

    async def async_step_erkennung(self, user_input=None) -> FlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            cleaned = _clean(user_input)
            if not _noise_ok(cleaned):
                errors["base"] = "noise_too_high"
            else:
                self._data = {**self._data, **cleaned}
                return await self.async_step_fahrtenbuch()

        return self.async_show_form(
            step_id="erkennung", data_schema=build_detection_schema(self._current()), errors=errors
        )

    async def async_step_fahrtenbuch(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            return await self.async_step_leasing()

        return self.async_show_form(
            step_id="fahrtenbuch", data_schema=build_trip_schema(self._current())
        )

    async def async_step_leasing(self, user_input=None) -> FlowResult:
        if user_input is not None:
            self._data = {**self._data, **_clean(user_input)}
            return await self.async_step_vergleich()

        return self.async_show_form(
            step_id="leasing", data_schema=build_leasing_schema(self._current())
        )

    async def async_step_vergleich(self, user_input=None) -> FlowResult:
        if user_input is not None:
            cleaned = _clean(user_input)
            self._data = {**self._data, **cleaned}
            # self._data ist an dieser Stelle bereits die vollstaendige,
            # ueber alle 7 Schritte neu aufgebaute Konfiguration (geleerte
            # Optionale fehlen absichtlich). Wuerde sie wie zuvor per
            # async_create_entry(data=...) nur in entry.options geschrieben,
            # wuerden geleerte Felder nie tatsaechlich entfernt: die
            # Lesestellen (z.B. entry.options.get(key) or entry.data.get(key))
            # fallen dann weiter auf den alten Wert aus entry.data zurueck,
            # der von der Ersteinrichtung stammt und sonst nie angefasst wird.
            # Deshalb direkt in entry.data schreiben (Keys ausserhalb der
            # Formulare, z.B. Legacy-Templates, bleiben dabei unangetastet)
            # und entry.options leeren.
            step_keys = _all_step_schema_keys()
            preserved = {k: v for k, v in self._entry.data.items() if k not in step_keys}
            # CONF_EVCC_LOADPOINT_TITLE gehoert zu keinem der 9 Basis-Schritte
            # (eigener, bedingter Zwischenschritt async_step_evcc_loadpoint)
            # -- self._data ist fuer diesen Lauf bereits die alleinige Quelle
            # (gesetzt, explizit entfernt oder per _carry_forward
            # uebernommen), ein stehengebliebener alter Wert aus entry.data
            # soll nicht zurueckgemischt werden.
            preserved.pop(CONF_EVCC_LOADPOINT_TITLE, None)
            new_data = {**preserved, **self._data}
            self.hass.config_entries.async_update_entry(self._entry, data=new_data)
            # kein Update-Listener mehr (HA warnt davor): Neuladen hier ausdruecklich anstossen
            if self._entry.state is ConfigEntryState.LOADED:
                self.hass.config_entries.async_schedule_reload(self._entry.entry_id)
            return self.async_create_entry(title="", data={})

        return self.async_show_form(
            step_id="vergleich", data_schema=build_comparison_schema(self._current())
        )

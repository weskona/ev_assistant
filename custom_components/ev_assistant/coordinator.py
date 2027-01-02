"""Coordinator: Quellen (Entity), Erkennung, Persistenz, Services."""
from __future__ import annotations

import logging
import time
from datetime import date, datetime, timedelta
from typing import Callable, Optional

from homeassistant.config_entries import ConfigEntry, ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_change,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.template import Template
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from .charge_cards import ChargeCards
from .const import (
    AC_MAX_KW,
    BATTERY_CAPACITY_HOME_MAX_STORED,
    BATTERY_CAPACITY_MAX_SAMPLES,
    BATTERY_CAPACITY_MIN_SAMPLES,
    BATTERY_CAPACITY_MIN_SOC_DELTA,
    CO2_PER_LITER_KG,
    CONF_BATTERY_CHARGE_ENTITY,
    CONF_CO2_PER_KWH,
    CONF_DROP_ENDS,
    CONF_EFFICIENCY,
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
    CONF_HOME_CONSUMPTION_ENTITY,
    CONF_HOME_ENTITY,
    CONF_HOME_FEEDIN_PRICE_ENTITY,
    CONF_HOME_FEEDIN_PRICE_KWH,
    CONF_HOME_INCLUDES_WALLBOX,
    CONF_HOME_PRICE_ENTITY,
    CONF_HOME_PRICE_KWH,
    CONF_HOME_TEMPLATE,
    CONF_IDLE_TIMEOUT,
    CONF_LADE_MODUS,
    CONF_MOTOR_DEBOUNCE,
    CONF_MOTOR_ENTITY,
    CONF_NOISE,
    CONF_ODO_ENTITY,
    CONF_OUTSIDE_TEMP_ENTITY,
    CONF_PLUG_DEBOUNCE,
    CONF_PLUG_ENTITY,
    CONF_POWER_ENTITY,
    CONF_POWER_IS_AC,
    CONF_POWER_TEMPLATE,
    CONF_PV_FORECAST_ENTITY,
    CONF_PV_FORECAST_TODAY_REMAINING_ENTITY,
    CONF_PV_GENERATION_ENTITY,
    CONF_SOC_ENTITY,
    CONF_SOC_TEMPLATE,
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
    CONF_USAGE_PROFILE_BUFFER_PCT,
    CONF_VEHICLE_HERSTELLER,
    CONF_VEHICLE_MODELL,
    CONF_VERBRENNER_L_100KM,
    CONF_VERBRENNER_PRICE_ENTITY,
    CONF_VERBRENNER_PRICE_PER_LITER,
    CONF_WALLBOX_CHARGING_ENTITY,
    CONF_WALLBOX_CONNECTED_ENTITY,
    CONF_WALLBOX_ENERGY_ENTITY,
    CONF_WALLBOX_ENERGY_TEMPLATE,
    CONF_WALLBOX_MIN_POWER_W,
    CONF_WEEKLY_FULL_CHARGE_ENABLED,
    CONF_WEEKLY_FULL_CHARGE_INTERVAL_DAYS,
    DEFAULT_CO2_PER_KWH_G,
    DEFAULT_CO2_PER_LITER_KG,
    DEFAULT_DROP_ENDS,
    DEFAULT_EFFICIENCY,
    DEFAULT_EVCC_BATTERY_PRIORITY_ENABLED,
    DEFAULT_EVCC_DEPARTURE_FALLBACK_ENABLED,
    DEFAULT_EVCC_MODE_CONTROL_ENABLED,
    DEFAULT_EVCC_MODE_CONTROL_TARGET_SOC_MAX,
    DEFAULT_EVCC_SOFT_RECHARGE_ENABLED,
    DEFAULT_IDLE_TIMEOUT,
    DEFAULT_MOTOR_DEBOUNCE,
    DEFAULT_NOISE,
    DEFAULT_PLUG_DEBOUNCE,
    DEFAULT_POWER_IS_AC,
    DEFAULT_SOC_THRESHOLDS,
    DEFAULT_START_DELTA,
    DEFAULT_TEMPLATE,
    DEFAULT_TRIP_AUTO_CONFIRM,
    DEFAULT_TRIP_IDLE_TIMEOUT,
    DEFAULT_TRIP_MIN_KM,
    DEFAULT_USABLE_KWH,
    DEFAULT_USAGE_PROFILE_BUFFER_KM,
    DEFAULT_USAGE_PROFILE_BUFFER_PCT,
    DEFAULT_WALLBOX_MIN_POWER_W,
    DEFAULT_WEEKLY_FULL_CHARGE_ENABLED,
    DEFAULT_WEEKLY_FULL_CHARGE_INTERVAL_DAYS,
    DOMAIN,
    EFF_MAX_EFFICIENCY,
    EFF_MAX_SAMPLES,
    EFF_MIN_EFFICIENCY,
    EFF_MIN_SAMPLES,
    EFF_MIN_SOC_DELTA,
    EVCC_BATTERY_PRIORITY_VEHICLE_SOC,
    EVCC_DEPARTURE_FALLBACK_TIME,
    EVCC_MIN_CURRENT_FALLBACK_A,
    EVCC_MODE_TARGET_DAYS,
    EVCC_NACHLADEN_RESERVE_H,
    EVCC_NOW_POWER_FACTOR,
    EVCC_PHASE_KW_PER_A,
    EVCC_REALTIME_OVERRIDE_MIN_SURPLUS_PCT_DEFAULT,
    EVCC_REST_HEUTE_ERLEDIGT_KWH,
    EVCC_SOFORT_HORIZON_H,
    EVCC_SOFORT_HORIZON_MAX_H,
    EVCC_TOMORROW_NEED_EARLIEST_HOUR,
    EVCC_TOMORROW_NEED_FALLBACK_HOUR,
    EVCC_UEBERSCHUSS_ZIEL_HEARTBEAT_SAVE_S,
    EVCC_UEBERSCHUSS_ZIEL_HOLD_S,
    EVCC_UEBERSCHUSS_ZIEL_RESTORE_MAX_AGE_S,
    EVENT_DELETED,
    EVENT_EDITED,
    EVENT_LOG_MAX_AGE_DAYS,
    EVENT_LOGGED,
    EVENT_PENDING,
    EVENT_TRIP_DELETED,
    EVENT_TRIP_EDITED,
    EVENT_TRIP_LOGGED,
    EVENT_TRIP_PENDING,
    EVENT_VEHICLE_DISCHARGE_URLAUB_APPLIED,
    FAHRTEN_MAX_MONATE,
    HISTORY_MAX_MONATE,
    IMPLAUSIBLE_POWER_RATIO,
    IMPLAUSIBLE_REGEN_DELTA_PCT,
    MAX_PLAUSIBLE_CHARGE_KW,
    MAX_POWER_GAP_S,
    MILES_TO_KM,
    MIN_USAGE_PROFILE_DAYS,
    NOTIFY_TAG,
    ODO_ACCEPT_REPEATS,
    OUTLIER_DAMPING_FACTOR,
    PLUG_DEPARTURE_CONFIRM_S,
    PLUG_DEPARTURE_CONSISTENCY_MIN,
    PLUG_DEPARTURE_MAX_OUTLIER_SHARE,
    PLUG_DEPARTURE_MIN_DEV_MIN,
    PLUG_DEPARTURE_MIN_SAMPLES,
    PLUG_DEPARTURE_OUTLIER_K,
    PLUG_DEPARTURE_P10_MIN_N,
    PLUG_DEPARTURE_WINDOW_END_H,
    PLUG_DEPARTURE_WINDOW_START_H,
    PLUG_TICK_GAP_FACTOR,
    PLUG_WINDOW_ENTRIES,
    RANGE_HALF_LIFE_DAYS,
    RANGE_KERNEL_MIN_KM,
    RANGE_LOG_MAX_DAYS,
    RANGE_MIN_DAY_KM,
    RANGE_MIN_TOTAL_KM,
    RANGE_TEMP_SIGMA_C,
    RANGE_WINDOW_DAYS,
    SOC_HISTORY_MAX_ENTRIES,
    STORAGE_KEY,
    STORAGE_VERSION,
    TANKERKOENIG_GRACE_S,
    TEMP_BUCKET_BOUNDARIES,
    TEMP_BUCKET_HYSTERESIS_C,
    TEMP_BUCKET_MIN_SAMPLES,
    TRIP_CONSUMPTION_CHECK_MIN_KM,
    TRIP_CONSUMPTION_MAX_KWH_100KM,
    TRIP_CONSUMPTION_MIN_KWH_100KM,
    TRIP_END_SOC_CORRECTION_MAX_DELTA,
    TRIP_END_SOC_CORRECTION_WINDOW_S,
    TRIP_START_SOC_LOOKBACK_S,
    URLAUB_KALENDER_AHEAD_DAYS,
    URLAUB_KALENDER_BACK_DAYS,
    URLAUB_KALENDER_REFRESH_MIN,
    USAGE_PROFILE_BUFFER_KM_MAX,
    USAGE_PROFILE_WINDOW_DAYS,
    VEHICLE_DISCHARGE_CONFIRM_SECONDS,
    VOLLLADUNG_CONFIRM_SECONDS,
    VOLLLADUNG_NACHLAUF_MAX_S,
    VOLLLADUNG_NACHLAUF_SOC_DONE,
    VOLLLADUNG_SOC_THRESHOLD,
    WEEKLY_BALANCING_FALLBACK_HOUR,
    WEEKLY_BALANCING_NIGHT_END_HOUR,
    WEEKLY_BALANCING_PV_MARGIN,
    WEEKLY_BALANCING_PV_REST_THRESHOLD_KWH,
    resolve_lade_modus,
)
from .data_transfer import DataTransfer
from .engine import (
    HOME_RECONCILE_MIN_KWH,
    PLUG_MAX_DEPARTURES_PER_DAY,
    ChargeDetector,
    ChargeSample,
    EfficiencyCalibrator,
    EvccVehicleMatch,
    RejectionThrottle,
    SignalDebouncer,
    TripDetector,
    TripSample,
    ac_dc_breakdown_from_totals,
    accumulate_sessions_ledger,
    aggregate_sessions_by_vehicle,
    anbieter_breakdown_from_totals,
    append_recent_weekday_day,
    append_recent_weekday_plug_window,
    apply_ac_dc_delta,
    apply_anbieter_delta,
    apply_opportunistic_surplus_target,
    apply_realtime_pv_override,
    apply_usage_buffer,
    apply_weekly_balancing_override,
    average_efficiency,
    battery_capacity_samples,
    bekannte_anbieter,
    blended_charge_price,
    calculate_co2_savings,
    calculate_range_km,
    calculate_savings,
    calendar_events_to_intervals,
    cap_surplus_to_generation,
    charge_before_pv_decision,
    charge_cost,
    charge_pct_of_history_entry,
    charges_sum_in_period,
    charging_location_breakdown,
    clamp_weekday_contribution,
    collapse_home_sessions_by_evcc,
    consumption_by_temp_bucket_from_totals,
    deduct_weekday_day,
    departure_from_state,
    departures_from_trips,
    determine_evcc_mode,
    drop_negative_weekday_days,
    equivalent_full_cycles_from_totals,
    estimate_battery_capacity_kwh,
    evcc_now_entschaerfen,
    format_rejection,
    halt_frist_gilt,
    home_capacity_sample,
    home_charging_tick_split,
    home_session_continues,
    home_session_solar_and_cost,
    home_sessions_as_evcc_sessions,
    house_weekday_usage_profile,
    intervals_contain,
    intervals_coverage_s,
    is_plausible_trip_consumption,
    kwh_to_km,
    kwh_to_soc_percent,
    last_trip_end_ort,
    latest_charge,
    live_soc_consumption_kwh_100km,
    match_evcc_vehicle,
    max_achievable_target_soc,
    merge_pending,
    min_solar_share_price_ceiling,
    net_need_after_pv_kwh,
    next_departure_deadline,
    normalize_evcc_mode,
    normalize_vehicle_label,
    open_session_sums,
    parse_hhmm_minutes,
    period_key_for_date,
    period_start_date,
    plan_home_period_catchup,
    plan_home_sessions_reconciliation,
    plug_departure_profile,
    pop_pending,
    previous_period_date,
    pv_mode_target,
    range_km_to_soc_percent,
    remaining_today_kwh,
    remove_weekday_day,
    restore_surplus_target_active,
    round_km_display,
    session_totals_since,
    shift_period_baselines_for_retro,
    split_by_age,
    split_period_baseline_entry,
    sticky_min_soc,
    tankerkoenig_should_notify,
    temp_bucket_contribution,
    temperature_bucket_stable,
    tomorrow_need_due,
    trip_avg_consumption_kwh_from_totals,
    trip_consumption_contribution,
    trip_discharge_pct,
    trip_end_soc_correction,
    trip_start_soc,
    trip_weekday_kwh_parts,
    update_period_baseline,
    vacation_ranges_add,
    vacation_ranges_contains,
    vacation_ranges_remove,
    vehicle_discharge_update,
    vollladung_confirm,
    vollladung_nachlauf_aktiv,
    watt_to_kw,
    weekday_plug_window_profile_from_recent_days,
    weekday_profile_from_recent_days,
    weekday_usage_profile_from_totals,
    weekday_usage_profile_window_kwh,
    weekly_balancing_due,
    weekly_balancing_time_ok,
    wh_to_kwh,
)
from .evcc_client import EvccClient
from .leasing import Leasing
from .maintenance import Maintenance
from .notifications import Notifications

_LOGGER = logging.getLogger(__name__)

_HOME_TRUE = ("on", "true", "1", "yes", "charging", "charge")
_INVALID = ("unknown", "unavailable", "none", "", None)
# evcc-Live-State-Polling -- entspricht in etwa der frueheren evcc_intg-
# scan_interval, damit das Panel spuerbar nicht langsamer wird als vorher.
_EVCC_POLL_INTERVAL_S = 15
# Ladelogbuch (/api/sessions) aendert sich nur, wenn eine Session endet --
# muss daher nicht im selben Takt wie der Live-State neu geholt werden.
_EVCC_SESSIONS_CACHE_S = 300
# Mindestabstand (s) zwischen zwei fehlgeschlagenen evcc-Scope-Proben (siehe _evcc_scope()).
_EVCC_SCOPE_RETRY_S = 600
# Ab dieser Leistung (kW) gilt eine Power-Entitaet als "laedt". Der
# Home-Entitaet-Picker im Config Flow filtert auf device_class: power (z.B.
# eine Wallbox-Ladeleistung von evcc/Warp), daher muss ein numerischer Wert
# als Schwellwert statt als Text-Vergleich ausgewertet werden.
_HOME_POWER_THRESHOLD_KW = 0.1
# Sekunden, um die unkritische Zwischenstaende (Sensor-Mirrorwerte, Debounce-/
# Rollover-/Kalibrierungs-Buchhaltung) gebuendelt werden, statt bei jedem
# einzelnen Update sofort synchron auf die Disk zu schreiben -- siehe
# EvAssistantCoordinator._save_soon().
_SAVE_DELAY = 10
# Wie lange "vehicle_discharge_counted_dates" (siehe _update_vehicle_
# discharge_profile()/async_apply_vehicle_discharge_urlaub_since()) einen
# bereits ENDGUELTIG entschiedenen Kalendertag vorhaelt, bevor er
# stillschweigend verworfen wird -- reiner Speicherschutz, deutlich
# grosszuegiger als der realistische "Rollover/Korrektur nach Neustart
# nachholen"-Anwendungsfall, den er abdeckt.
_VEHICLE_DISCHARGE_RESOLVED_DATES_MAX_DAYS = 14
# Index = date.weekday() (0=Montag..6=Sonntag), fuer usage_profile_tomorrow().
_WEEKDAY_NAMES_DE = ["Montag", "Dienstag", "Mittwoch", "Donnerstag", "Freitag", "Samstag", "Sonntag"]

# Sekunden, die eine konfigurierte Quell-Entitaet mindestens unavailable/
# unknown/entfernt sein muss, bevor ein Repair-Issue erscheint (siehe
# _check_entity_health()) -- deutlich laenger als kurze Aussetzer/Wach-
# Fenster-Bliips, aber kurz genug, um denselben Tag noch zu merken.
_ENTITY_STALE_THRESHOLD_S = 1800
# Alle verdrahteten Quell-Entitaeten (siehe async_setup()), die ueberwacht
# werden -- fuer jede hat strings.json einen eigenen
# "entity_unavailable_<key>"-Uebersetzungsschluessel (Titel nennt das Feld
# konkret, Text ist gemeinsam mit {entity_id}/{minuten} parametrisiert).
_HEALTH_MONITORED_KEYS = (
    CONF_SOC_ENTITY, CONF_ODO_ENTITY, CONF_PLUG_ENTITY, CONF_MOTOR_ENTITY,
    CONF_HOME_ENTITY, CONF_POWER_ENTITY, CONF_WALLBOX_ENERGY_ENTITY,
    CONF_GPS_ENTITY, CONF_HOME_PRICE_ENTITY, CONF_VERBRENNER_PRICE_ENTITY,
)

def _empty_data() -> dict:
    return {
        "history": [],
        "totals": {"kwh": 0.0, "kosten": 0.0, "count": 0},
        "last_price": 0.0,
        "pending": [],
        "efficiency_samples": [],
        "measured_efficiency": None,
        "home_capacity_samples": [],
        "home_charge_pct_total": 0.0,
        "home_sessions": [],
        "odo": None,
        "odo_unit": None,
        "odo_start": None,
        "odo_start_source": None,
        "wallbox_energy_start": None,
        "wallbox_energy_start_source": None,
        "evcc_vehicle_kwh_start": None,
        "evcc_stat_total_kwh_start": None,
        "evcc_vehicle_cost_start": None,
        "savings_home_kwh_start": None,
        "savings_home_cost_start": None,
        "home_kwh_last_known": None,
        # Wasserzeichen-Verfahren fuer evccs Ladelogbuch (siehe engine.
        # accumulate_new_sessions()/_accumulate_home_sessions()): je Fahrzeug
        # "created" der zuletzt gezaehlten Session sowie die persistierten
        # Laufsummen kWh/Kosten.
        "home_session_watermark": {},
        # Session-Verzeichnis (siehe engine.accumulate_sessions_ledger()): je
        # evcc-Session [Fahrzeug, kWh, Kosten, created], was fuer sie gebucht wurde;
        # "seeded" = Migration der Bestandsinstallation ist erfolgt.
        "home_session_ledger": {},
        "home_session_ledger_seeded": False,
        # Stand der Laufsummen vor dem letzten Abgleich (Dienst reconcile_home_sessions)
        "home_totals_vor_abgleich": None,
        "home_kwh_accumulated": {},
        "home_cost_accumulated": {},
        "home_cost_last_known": None,
        "detector_state": None,
        "soc_thresholds_notified": [],
        "soc_thresholds_was_charging": False,
        "leasing_notified_identity": None,
        "leasing_notified_rank": 0,
        "plug_debounce_state": None,
        "motor_debounce_state": None,
        # Ob gerade eine generische (nicht-evcc) Heim-Ladesession mit
        # laufender Solaranteil-/Kosten-Akkumulation offen ist (siehe
        # _process_home_tick()/_set_home()) -- persistiert, damit ein
        # Neustart/Reload waehrend einer offenen Session NICHT zu einem
        # unvollstaendigen/falschen Solar-/Kosten-Wert fuer diese Session
        # fuehrt (Nutzeranforderung 2026-09-27: "ein neustart darf aber die
        # kosten/solar nicht falsch darstellen"). Wird beim naechsten Start
        # VOR dem Verdrahten der Entities gelesen (siehe async_setup()) --
        # steht er noch auf True, war die Session beim letzten Herunterfahren
        # noch offen, die aktuell laufende (fortgesetzte) Session bekommt
        # dann bewusst KEINEN neuen Akkumulator (kein Teil-Ergebnis, siehe
        # _set_home()).
        "home_generic_estimate_open": False,
        "verbrenner_price_last": None,
        "home_price_last": None,
        # Km-gewichtete Durchschnittsbildung fuer den schwankenden
        # Kraftstoffpreis (siehe _verbrenner_price_average()/savings()):
        # Summe(Preis * gefahrene km) und gefahrene km gesamt seit
        # Einrichtung, plus der Kilometerstand, ab dem der aktuell gueltige
        # Wert zu gelten begann. Km- statt Zeitgewichtung, analog
        # _home_price_average() (dort kWh- statt zeitgewichtet): sonst
        # wuerde der Durchschnitt -- und damit savings() -- allein durch
        # verstreichende Zeit/neue Tankerkoenig-Preisticks wandern, auch
        # waehrend das Fahrzeug steht.
        "verbrenner_price_weighted_sum": 0.0,
        "verbrenner_price_weighted_km": 0.0,
        "verbrenner_price_interval_start_km": None,
        # kWh-gewichtete Durchschnittsbildung fuer den Heimstrompreis (siehe
        # _home_price_average()): Summe(Preis * geladene kWh) und geladene
        # Gesamt-kWh seit Einrichtung, plus Wallbox-Zaehlerstand, ab dem der
        # aktuell gueltige Preis zu gelten begann. Gewichtung nach geladener
        # Energie statt nach Zeit, weil Heimladen (z.B. per evcc-Tarif-
        # steuerung) gezielt in Guenstigpreis-Fenster gelegt wird -- eine
        # Zeitgewichtung wuerde den effektiv gezahlten Preis systematisch
        # ueberschaetzen.
        "home_price_weighted_energy_sum": 0.0,
        "home_price_weighted_kwh": 0.0,
        "home_price_interval_start_wallbox_energy": None,
        "fahrten": [],
        "pending_trips": [],
        "trip_totals": {"km": 0.0, "count": 0},
        "trip_detector_state": None,
        "trip_start_zone": None,
        "trip_start_soc": None,
        # Letzte SoC-Werte [Zeit, SoC] fuer engine.trip_start_soc() (Issue #135)
        "soc_history": [],
        "trip_start_temp": None,
        "odo_periods": {},
        "cost_periods": {},
        "kwh_periods": {},
        "odo_lts": {},
        "ladekarten": [],
        # Fahrzeugwartung (siehe async_add_maintenance() u.a.) -- unberuehrt
        # von _carry_forward() (config_flow.py, operiert nur auf entry.data/
        # entry.options, nie auf self.data) und von
        # _async_truncate_lifetime_lists() (Archivierung, operiert
        # ausschliesslich auf fahrten/history).
        "wartung": [],
        # Hysterese-Zustand je Wartungspunkt-id (str, siehe
        # _check_wartung_thresholds()): {"identity": last_done, "rank": int}.
        "wartung_notified": {},
        # Lebenszeit-Baselines, unabhaengig von der Laenge von "fahrten"/
        # "history" (siehe _apply_trip_baselines()/_apply_charge_baselines(),
        # _migrate_lifetime_baselines() und _async_truncate_lifetime_lists())
        # -- tragen equivalent_full_cycles(), _trip_avg_consumption_kwh(),
        # _consumption_by_temp_bucket(), charging_location_stats()'s
        # ac_dc/anbieter-Aufschluesselung und usage_profile(), damit diese
        # Kennzahlen beim Archivieren alter Detail-Eintraege unveraendert
        # bleiben.
        "fahrten_discharge_pct_total": 0.0,
        "history_charge_pct_total": 0.0,
        "ac_dc_totals": {},
        "anbieter_totals": {},
        "trip_consumption_exact_totals": {"sum_kwh": 0.0, "count": 0},
        "trip_consumption_deltasoc_totals": {"sum_frac": 0.0, "count": 0},
        "temp_bucket_totals": {},
        "fahrtenbuch_first_ts": None,
        "weekday_kwh_exact_totals": {},
        "weekday_km_est_totals": {},
        "lifetime_baselines_migrated": False,
        "home_sessions_wh_migrated": False,
        "period_baselines_split_migrated": False,
        "home_sessions_generic_repaired": False,
        # Einmalige Bereinigung mehrfach gezaehlter evcc-Zwischenstaende in home_sessions
        # (siehe _repair_home_sessions_duplicates()).
        "home_sessions_dedup_repaired": False,
        # Fahrzeugschluessel, fuer die der Erstlauf von _accumulate_home_sessions()
        # (Migration/Baseline-Reparatur) bereits gelaufen ist.
        "home_acc_seeded": [],
        # Haus-Nutzungsprofil (siehe _update_house_usage_profile()) fuer die
        # evcc-Modus-/SoC-Steuerung -- bewusst einfach gehalten, analog
        # odo_periods/kwh_periods (nur die "day"-Periode wird gebraucht).
        # Sliding-Window je Wochentag (siehe engine.append_recent_weekday_
        # day()/weekday_profile_from_recent_days(), USAGE_PROFILE_WINDOW_
        # DAYS) statt eines Lebenszeit-Skalars -- gewichtet die letzten
        # Vorkommen eines Wochentags staerker als sehr alte. Bleibt fuer
        # immer kompakt (max. 7 * USAGE_PROFILE_WINDOW_DAYS Eintraege,
        # keine Archivierung/Kuerzung noetig).
        "house_periods": {},
        "house_weekday_days": {},
        # Zuletzt tatsaechlich nach evcc geschriebener Steuerzustand (siehe
        # _async_apply_evcc_mode_control()) -- verhindert periodisches
        # Ueberschreiben, solange sich die berechnete Empfehlung nicht
        # aendert. None, solange noch nie geschrieben wurde.
        "evcc_mode_control": None,
        # "evcc_min_soc_scope"/"evcc_limit_soc_scope" ABSICHTLICH NICHT hier
        # vorbelegt (siehe _evcc_scope()/_async_apply_evcc_mode_control()):
        # der Schluessel selbst muss fehlen koennen, um "noch nie geprobt"
        # von "geprobt, aber fehlgeschlagen (Wert None)" zu unterscheiden --
        # beides mit demselben Wert None vorzubelegen wuerde die Probe bei
        # jedem Zyklus wiederholen bzw. sie bei der ersten Aktivierung
        # faelschlich ueberspringen. Getrennte Schluessel statt eines
        # gemeinsamen "evcc_soc_scope": neuere evcc-Versionen (Stand
        # 0.314.5) setzen minSoc nur noch ueber das Fahrzeug, limitSoc aber
        # weiterhin wahlweise ueber Loadpoint oder Fahrzeug -- ein
        # gemeinsamer Scope fuer beide waere falsch.
        #
        # Live-SoC-Ratchet fuer den GESAMTEN Netto-Verbrauch (Fahren +
        # Standby-Drain, siehe engine.vehicle_discharge_update()) -- eigene,
        # von den Fahrtenbuch-Baselines unabhaengige Quelle fuers Nutzungs-
        # profil der evcc-Steuerung (siehe _effective_vehicle_usage_
        # profile()), da mehrere kurze Fahrten mit grob/verzoegert
        # meldendem SoC sonst faelschlich 0 kWh Verbrauch zeigen (die
        # tatsaechliche Aenderung wird oft erst zeitversetzt IM STAND
        # gemeldet -- dort landet sie bei rein Fahrtenbuch-basierter
        # Berechnung nirgends). "vehicle_discharge_reference_soc" bewusst
        # NICHT vorbelegt: None bedeutet hier "noch nie initialisiert"
        # (identisch zum Verhalten von vehicle_discharge_update() selbst),
        # waehrend ein spaeter tatsaechlich erreichter SoC-Wert von None
        # unterscheidbar bleiben muss.
        "vehicle_discharge_reference_soc": None,
        "vehicle_discharge_kwh_total": 0.0,
        "vehicle_discharge_periods": {},
        # Sliding-Window je Wochentag (siehe house_weekday_days oben,
        # identisches Modell) statt Lebenszeit-Skalar.
        "vehicle_discharge_weekday_days": {},
        # Bestaetigungsfenster fuer einen noch nicht gebuchten SoC-Rueckgangs-
        # Kandidaten (siehe engine.vehicle_discharge_update()) -- muss ueber
        # Neustarts hinweg persistieren, sonst wuerde ein Rueckgang, der
        # genau um einen Neustart herum bestaetigt werden sollte, verworfen.
        "vehicle_discharge_pending_soc": None,
        "vehicle_discharge_pending_since": None,
        # Reines Beobachtungs-Feature (siehe coordinator.py::
        # _update_plug_window(), Nutzerwunsch 2026-09-23: "wann und wie
        # lange am tag das auto angeschlossen ist") -- Quelle ist evccs
        # eigener Ladepunkt-Status ("connected"), NICHT CONF_PLUG_ENTITY
        # (getrennter, optionaler HA-Sensor, siehe _wire_plug()).
        # "plug_window_today": laufende, noch nicht abgeschlossene
        # Tages-Zaehlung; "plug_window_weekday_days": das fertige
        # Sliding-Window je Wochentag (gleiches Modell wie
        # vehicle_discharge_weekday_days oben, siehe engine.py::
        # append_recent_weekday_plug_window()).
        "plug_window_today": {},
        "plug_window_weekday_days": {},
        "plug_window_prev_connected": False,
        # Morgen-Abfahrt (siehe _track_plug_departure()): offener, noch nicht
        # bestaetigter Abstecken-Kandidat {ts, hhmm, date, unsicher}, Zeitpunkt
        # des letzten erfolgreichen Ticks (Luecken-Erkennung) und der zuletzt
        # gesehene Stecker-Zustand DIESES Fahrzeugs -- muessen Neustarts
        # ueberleben, sonst ginge eine Abfahrt rund um einen Neustart verloren.
        "plug_departure_candidate": None,
        "plug_last_tick_ts": None,
        "plug_departure_prev": None,
        # km-Variante (0.99.52), siehe _usage_profile_buffer_km(). Fehlt der
        # Schluessel in alten Daten/Backups, gilt er wie None.
        "usage_profile_buffer_km_override": None,
        # Sanftes Nachladen (0.99.53): Haltezeit gegen Flattern
        # ({"grund": "frist"|"sofort_zu_langsam", "ts"}) und zuletzt
        # geloggter Status; ueberleben Neustarts, fehlend = None.
        "evcc_now_halt": None,
        "evcc_nachladen_status": None,
        # Zeitstempel der letzten erreichten Vollladung (siehe
        # _maybe_mark_vollladung_erreicht()/VOLLLADUNG_SOC_THRESHOLD) --
        # None = noch nie beobachtet (gilt als sofort faellig, siehe
        # engine.weekly_balancing_due()).
        "vollladung_letzter_ts": None,
        # Merkposten fuer _maybe_correct_last_trip_end_soc() -- siehe
        # dortigen Docstring/engine.trip_end_soc_correction().
        "last_trip_start_ts": None,
        "last_trip_end_ts": None,
        "last_trip_end_soc": None,
    }


class EvAssistantCoordinator(DataUpdateCoordinator):
    """Haelt Detector + Zustand, feuert Events, persistiert.

    Jedes Signal wird aus einer HA-Entitaet gespeist -> funktioniert mit
    Hersteller-Integrationen (Stellantis, VW, ...) genauso wie mit z.B.
    WiCAN Pro, sofern dessen Werte als HA-Entitaet vorliegen.
    """

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(hass, _LOGGER, name=DOMAIN, update_interval=None)
        self.entry = entry
        self._store = Store(hass, STORAGE_VERSION, f"{STORAGE_KEY}_{entry.entry_id}")
        # Separates, unbegrenzt wachsendes Archiv fuer aus "fahrten"/
        # "history" ausgelagerte, aeltere Detail-Eintraege (siehe
        # _async_truncate_lifetime_lists()) -- bewusst NICHT derselbe Store
        # wie self._store: der wird bei praktisch jeder Coordinator-
        # Aktualisierung neu geschrieben (siehe _save()/_save_soon()), ein
        # unbegrenzt wachsendes Archiv darin wuerde die urspruengliche
        # Wachstumsproblematik nur verschieben statt loesen. Dieser Store
        # wird stattdessen nur einmal taeglich (Truncation) sowie bei
        # Export/Import gelesen/geschrieben.
        self._archive_store = Store(hass, 1, f"{STORAGE_KEY}_{entry.entry_id}_archiv")
        # Import/Export/Backup (siehe data_transfer.py); der Zustand bleibt hier.
        self._transfer = DataTransfer(self)
        self._notifications = Notifications(self)
        self._maintenance = Maintenance(self)
        self._charge_cards = ChargeCards(self)
        self._leasing = Leasing(self)
        self._notify_tag = f"{NOTIFY_TAG}_{entry.entry_id}"
        self._unsub: list[Callable] = []
        self._soc: Optional[float] = None
        self._home: bool = False
        self._power: Optional[float] = None
        # Solaranteil-/Kosten-Schaetzung fuer Heim-Ladesessions OHNE evcc
        # (siehe _process_home_tick()/_set_home()) -- None ausser waehrend
        # einer laufenden, dafuer geeigneten Session. Bewusst NICHT in
        # self.data (Neustart wuerde sonst einen fremden/veralteten
        # Zwischenstand wiederverwenden statt sauber None zu sein) --
        # persistiert wird nur das flache "hat gerade eine Session offen"-
        # Flag (self.data["home_generic_estimate_open"]), das
        # _home_tick_restart_suppress unten speist.
        self._home_tick_acc: Optional[dict] = None
        self._pv_generation: Optional[float] = None
        self._home_consumption_live_raw: Optional[float] = None
        self._battery_charge_live_raw: Optional[float] = None
        self._home_tick_restart_suppress: bool = False
        # Ausgangszustand eines wegen fehlendem SoC aufgeschobenen Heim-Uebergangs (siehe _set_home()).
        self._home_deferred_was: Optional[bool] = None
        # Sessiondauer fuer die Wallbox-Karte im generischen (nicht-evcc)
        # Heimladen-Pfad (siehe home_generic_live_attrs()) -- unabhaengig
        # von self._home_tick_acc (das nur bei erfuellter Solaranteil-/
        # Kosten-Schaetzungs-Eignung existiert), da eine laufende Dauer-
        # Anzeige auch OHNE vollstaendige Sensor-Ausstattung fuer die
        # Schaetzung sinnvoll ist.
        self._home_session_start_ts: Optional[float] = None
        # sessionEnergy (kWh) des evcc-Loadpoints beim Start des laufenden Lade-Abschnitts
        # (siehe _set_home()/engine.home_session_continues()); None = unbekannt.
        self._home_segment_start_kwh: Optional[float] = None
        # Roher home_entity-Zahlenwert (kW), FALLS es sich um eine Leistungs-
        # Entitaet handelt (siehe _set_home()) -- None bei einem reinen
        # Text-/Boolean-Signal (z.B. Status-Text "charging" oder ein
        # binary_sensor). Fuer die Wallbox-Karte im generischen Pfad
        # (home_generic_live_attrs()), separat von self._power (das kommt
        # von power_entity, der FAHRZEUG-seitigen Ladeleistung fuer
        # Fremdladungs-Schaetzungen, nicht der Wallbox selbst).
        self._home_power_raw: Optional[float] = None
        # Optionale eigene Wallbox-Status-Sensoren (siehe
        # _wire_wallbox_status_entities()/home_generic_live_attrs()) --
        # None ohne konfigurierten Sensor oder bei dessen unavailable/
        # unknown-Zustand (dann greift die abgeleitete Heuristik weiter).
        self._wallbox_connected_override: Optional[bool] = None
        self._wallbox_charging_override: Optional[bool] = None
        # Optional: debounced Steckerstatus (siehe engine.py::SignalDebouncer)
        # -- bleibt None ohne konfigurierten CONF_PLUG_ENTITY, ChargeDetector
        # faellt dann auf die idle_timeout_s-Heuristik zurueck.
        self._plugged_in: Optional[bool] = None
        self._plug_debouncer: Optional[SignalDebouncer] = None
        # Optional: debounced Motor-/Fahr-Status (siehe engine.py::
        # SignalDebouncer) -- bleibt None ohne konfigurierten
        # CONF_MOTOR_ENTITY, TripDetector faellt dann auf den reinen
        # Odometer-Vergleich zurueck.
        self._driving: Optional[bool] = None
        self._motor_debouncer: Optional[SignalDebouncer] = None
        self._wallbox_energy: Optional[float] = None
        self._verbrenner_price_live: Optional[float] = None
        self._home_price_live: Optional[float] = None
        # Fahrtenbuch-GPS-Vorschlag: aktuelle Zone der optionalen person-/
        # device_tracker-Entitaet, sowie die Zone, die beim Start der gerade
        # laufenden Fahrt zuletzt bekannt war (siehe _run_trip_detection()).
        self._person_zone: Optional[str] = None
        self._trip_start_zone: Optional[str] = None
        self._trip_start_soc: Optional[float] = None
        # Optionale Aussentemperatur (Wetter-Integration oder Sensor) fuer
        # temperaturabhaengige Verbrauchs-/Reichweiten-Auswertung -- siehe
        # _wire_outside_temp()/_extract_temp() sowie engine.temperature_
        # bucket()/consumption_by_temp_bucket(). _trip_start_temp wird wie
        # _trip_start_soc beim Fahrtbeginn eingefroren (siehe
        # _run_trip_detection()).
        self._outside_temp: Optional[float] = None
        self._trip_start_temp: Optional[float] = None
        # Ob gerade eine "Tankerkoenig nicht verfuegbar"-Benachrichtigung
        # aktiv ist -- verhindert wiederholte create/dismiss-Serviceaufrufe
        # bei jedem einzelnen _recompute()-Tick (siehe _wire_tankerkoenig_price()).
        self._tankerkoenig_notified: bool = False
        # Karenzzeit-/Nachlade-Zustand der Tankerkoenig-Verdrahtung (siehe
        # _wire_tankerkoenig_price()): Timer, ob die Karenzzeit abgelaufen
        # ist, Abmelder der State-/Registry-Listener und die aktuell
        # ueberwachten Preis-Sensoren.
        self._tankerkoenig_grace_unsub: Optional[Callable] = None
        self._tankerkoenig_grace_expired: bool = False
        self._tankerkoenig_state_unsub: Optional[Callable] = None
        self._tankerkoenig_registry_unsub: Optional[Callable] = None
        self._tankerkoenig_price_ids: list[str] = []
        self._tankerkoenig_recompute: Optional[Callable] = None
        self._detector: Optional[ChargeDetector] = None
        self._calibrator: Optional[EfficiencyCalibrator] = None
        self._trip_detector: Optional[TripDetector] = None
        # Version-Zaehler fuer data["fahrten"] -- erhoeht sich bei jeder
        # Mutation (neue/bearbeitete/geloeschte/importierte Fahrt, siehe
        # _finalize_trip_record()/async_edit_trip()/async_delete_trip()/
        # async_import_fahrtenbuch()). _trip_avg_consumption_kwh() und
        # usage_profile() lesen inzwischen aus laufend gepflegten
        # Lebenszeit-Baselines (siehe _apply_trip_baselines()) statt die
        # fahrten-Liste bei jedem Coordinator-Update (jedes SoC-/Odo-/
        # Wallbox-Sample) neu zu durchlaufen -- die Caches unten sorgen
        # trotzdem dafuer, dass selbst dieser (guenstige) Baseline-Zugriff
        # nur bei tatsaechlicher Aenderung neu passiert, nicht bei jedem
        # Sensor-Update. Rein im Arbeitsspeicher (kein Persistenzbedarf:
        # nach einem Neustart ist das erste Ergebnis ohnehin ein Cache-Miss).
        self._fahrten_version = 0
        self._trip_avg_cache: Optional[tuple[int, Optional[float]]] = None
        self._usage_profile_cache: Optional[tuple[int, str, Optional[dict]]] = None
        # Repair-Issues fuer laenger unavailable/entfernte Quell-Entitaeten
        # (siehe _check_entity_health()) -- rein im Arbeitsspeicher, ein
        # Neustart faengt frisch mit "noch nicht lange genug schlecht" an,
        # statt sofort ein Issue aus der vorherigen Session zu recyceln.
        self._entity_bad_since: dict[str, float] = {}
        self._entity_issue_active: set[str] = set()
        # Repair-Issue fuer die riskante Stufe-2-Rueckfalloption in
        # _home_kwh() (siehe _check_evcc_vehicle_match_issue()) -- ebenfalls
        # rein im Arbeitsspeicher, kein Neustart-Recycling.
        self._evcc_vehicle_match_issue_active: bool = False
        # Cache fuer den Verbrauch je Temperaturband (siehe
        # _consumption_by_temp_bucket()) -- analog _trip_avg_cache.
        self._temp_bucket_cache: Optional[tuple[int, dict]] = None
        # Cache fuer equivalent_full_cycles() -- Entladeseite haengt seit
        # 2026-09-22 am Live-SoC-Ratchet (float, kein Versions-Zaehler) statt
        # an _fahrten_version, Ladeseite weiterhin an _history_version/
        # _home_capacity_version.
        self._cycles_cache: Optional[tuple[tuple[float, int, int], float]] = None
        # Cache fuer home_session_stats() -- haengt am selben Zaehler wie
        # battery_capacity_kwh(), da beide am Session-Ende-Hook in
        # _set_home() aktualisiert werden.
        self._home_session_stats_cache: Optional[tuple[int, dict]] = None
        # Analog _fahrten_version, aber fuer "history" (Fremdladungen) --
        # bislang gab es dort noch keinen darauf angewiesenen Cache.
        self._history_version = 0
        # Analog fuer Heim-Session-Kapazitaets-Stichproben (siehe
        # _set_home()/_record_home_capacity_sample()) -- eigener Zaehler,
        # da diese unabhaengig von Fremdladungen dazukommen.
        self._home_capacity_version = 0
        self._battery_capacity_cache: Optional[tuple[tuple[int, int], Optional[float]]] = None
        # Cache fuer leasing_stats() -- Schluessel zusaetzlich zu
        # _fahrten_version auch ueber den Kilometerstand (aktueller km ist
        # selbst Teil der Berechnung, nicht nur das Fahrtenbuch) und das
        # heutige Datum (die lineare/rollierende Projektion wandert taeglich
        # weiter, auch ohne neue Fahrt) verkettet. Vertrags-Identitaet
        # (Start-km + End-Datum, siehe _check_leasing_thresholds()) ebenfalls
        # im Schluessel -- ein Reconfigure loest ohnehin einen kompletten
        # Coordinator-Reload aus (Reload per async_schedule_reload()), das
        # ist also nur zusaetzliche Absicherung, keine Notwendigkeit.
        self._leasing_cache: Optional[tuple[tuple, dict]] = None
        # Start-Anker (SoC + Wallbox-kWh) einer laufenden Heim-Ladesession,
        # analog EfficiencyCalibrator._anchor_*, aber unabhaengig davon
        # gefuehrt: die Kapazitaets-Schwelle (BATTERY_CAPACITY_MIN_SOC_DELTA)
        # ist deutlich breiter als EfficiencyCalibrator.min_soc_delta, beide
        # Zwecke sollen sich nicht gegenseitig beeinflussen.
        self._capacity_anchor_soc: Optional[float] = None
        self._capacity_anchor_wallbox_kwh: Optional[float] = None
        # Direkter evcc-Addon-Zugriff (siehe evcc_client.py) -- bleibt None
        # ohne konfigurierten CONF_EVCC_HOST, alle evcc-abgeleiteten Felder
        # sind dann einfach unavailable (identisches Verhalten zum
        # frueheren "evcc_intg nicht installiert"-Fall). _evcc_session_sums
        # (aus engine.aggregate_sessions_by_vehicle()) wird asynchron in
        # _refresh_evcc_sessions() neu berechnet -- _home_kwh()/_home_cost()
        # lesen daraus nur noch synchron, wie ueberall sonst im Coordinator.
        self._evcc_client: Optional[EvccClient] = None
        self._evcc_state: Optional[dict] = None
        self._evcc_session_sums: dict = {}
        # Noch LAUFENDE evcc-Sessions je Fahrzeug (nur temporaer, nie
        # persistiert -- siehe engine.open_session_sums()) und ob der erste
        # Sessions-Abruf schon versucht wurde (siehe _home_kwh()).
        self._evcc_open_sums: dict = {}
        # (Wert in km, Anzahl) eines zuletzt verworfenen Kilometerstands, siehe _set_odo().
        self._odo_candidate: Optional[tuple[float, int]] = None
        # Zeitpunkt (monotonic) der letzten fehlgeschlagenen evcc-Scope-Probe je Schluessel.
        self._evcc_scope_failed: dict[str, float] = {}
        self._evcc_sessions_loaded: bool = False
        # Debounce-Zustand fuer engine.apply_opportunistic_surplus_target()
        # (siehe dortigen Docstring). Das Flag wird zeitlich begrenzt in
        # self.data["ueberschuss_ziel"] mitgefuehrt und in async_setup()
        # wiederhergestellt (Issue #27); der Wechsel-Timer bleibt fluechtig.
        self._ueberschuss_ziel_aktiv: bool = False
        self._ueberschuss_ziel_pending_seit_ts: Optional[float] = None
        # Beginn des durchgehenden SoC >= Vollladungs-Schwelle (siehe
        # engine.vollladung_confirm()); fluechtig, nach Neustart beginnt das
        # Warten neu.
        self._vollladung_pending_seit_ts: Optional[float] = None
        # Zuletzt berechneter Balancing-Stand (faellig/erzwungen + Zeitpunkt), damit der
        # Nachlauf in _maybe_mark_vollladung_erreicht() weiss, ob die Vollladung gerade lief.
        self._balancing_state: Optional[dict] = None
        # Zuletzt gewaehltes Temperaturband (Hysterese gegen Flackern um die Bandgrenze, siehe
        # current_temp_bucket()); fluechtig.
        self._temp_bucket_last: Optional[str] = None
        # Zeitpunkt der letzten Speicherung des Zustands (Heartbeat-Drosselung).
        self._ueberschuss_ziel_gespeichert_ts: float = 0.0
        # Letzter bekannter evcc-"connected"-Zustand des Loadpoints, fuer
        # _check_evcc_manual_mode_session_end() (Erkennung des Trenn-
        # Uebergangs True->False, um den manuellen Modus session-scoped
        # zurueckzusetzen, siehe dort) -- rein im Arbeitsspeicher, ein
        # Neustart faengt konservativ bei "noch kein Vorzustand bekannt" an
        # (kein falscher Trenn-Trigger direkt nach dem Start).
        self._evcc_connected_prev: Optional[bool] = None
        # Merker fuer die Fahrzeug-Zuordnung zu evcc (siehe _note_evcc_vehicle_
        # resolution()): Signatur des zuletzt gemeldeten Problems, None solange
        # (wieder) alles zugeordnet ist. Nur im Arbeitsspeicher -- nach einem
        # Neustart darf ein fortbestehendes Problem ruhig einmal neu geloggt
        # werden.
        self._evcc_vehicle_problem_sig: Optional[tuple] = None
        # Ob gerade ein Repair-Issue fuer eine fehlgeschlagene SoC-Scope-
        # Probe aktiv ist (siehe _update_soc_scope_issue()) -- rein im
        # Arbeitsspeicher, analog _entity_issue_active: ein Neustart faengt
        # frisch mit "noch kein Issue angelegt" an, die naechste Probe legt
        # es bei erneutem Fehlschlag ohnehin wieder an.
        self._soc_scope_issue_active: bool = False
        self.data = _empty_data()

    def _opt(self, key, default=None):
        return self.entry.options.get(key, self.entry.data.get(key, default))

    def lade_modus(self) -> str:
        """Aktueller Lade-Modus (siehe const.py::resolve_lade_modus()) --
        steuert nur Panel-/Config-Flow-Sichtbarkeit, keine Rechenlogik.
        Bestandsinstallationen ohne gespeicherten CONF_LADE_MODUS erhalten
        hier defensiv "gemischt" -- identisch zum bisherigen Verhalten."""
        return resolve_lade_modus(self._opt(CONF_LADE_MODUS))

    async def async_setup(self) -> None:
        stored = await self._store.async_load()
        if stored:
            base = _empty_data()
            base.update(stored)
            # Reine Anzeigeeinstellungen des entfallenen klassischen Panels
            # (set_panel_layout/set_hidden_tabs, bis 0.99.75) -- nicht weiter
            # mitschleppen.
            base.pop("panel_layout", None)
            base.pop("hidden_tabs", None)
            base.pop("usage_profile_buffer_pct_override", None)  # Dienst entfiel vor 1.0
            self.data = base
        # Migration: "pending" war vor Mehrfach-Unterstuetzung ein einzelnes
        # Dict oder None statt einer Liste.
        pending = self.data.get("pending")
        if isinstance(pending, dict):
            self.data["pending"] = [pending]
        elif pending is None:
            self.data["pending"] = []
        # Ueberschuss-Zielanhebung nach Reload/Neustart wiederherstellen, solange
        # der Zustand frisch ist (siehe engine.restore_surplus_target_active()).
        zustand = self.data.get("ueberschuss_ziel")
        zustand = zustand if isinstance(zustand, dict) else {}
        jetzt_ts = dt_util.utcnow().timestamp()
        if restore_surplus_target_active(
            zustand.get("aktiv"), zustand.get("ts"), jetzt_ts, EVCC_UEBERSCHUSS_ZIEL_RESTORE_MAX_AGE_S
        ):
            self._ueberschuss_ziel_aktiv = True
            self._ueberschuss_ziel_gespeichert_ts = float(zustand["ts"])
            self._log_event(
                "ueberschuss_ziel_wiederhergestellt",
                "Ueberschuss-Zielanhebung nach Neustart/Reload fortgesetzt "
                f"(Zustand {jetzt_ts - float(zustand['ts']):.0f} s alt)",
            )
        # Migration: Lebenszeit-Baselines (Vollzyklen/Verbrauchs-/
        # Temperaturband-/Wochentags-Schnitt, AC/DC-/Anbieter-
        # Aufschluesselung) aus einer bereits vorhandenen fahrten/history-
        # Liste ruecksichern -- MUSS vor der ersten Archivierung/Kuerzung
        # laufen, siehe _migrate_lifetime_baselines(). Sofort persistiert
        # (nicht ueber _save_soon()), damit ein Neustart vor dem naechsten
        # regulaeren Speichern die Migration nicht unbemerkt verliert und
        # beim naechsten Start faelschlich doppelt zaehlend wiederholt.
        if self._migrate_lifetime_baselines():
            await self._save()
        # Migration: Wartungspunkte vor der Umstellung auf Monats-Intervalle
        # hatten zeit_intervall_tage statt zeit_intervall_monate (siehe
        # _migrate_wartung_zeit_einheiten()). Ebenfalls sofort persistiert,
        # aus demselben Grund wie oben.
        if self._migrate_wartung_zeit_einheiten():
            await self._save()
        # Migration: HU/TUEV-Wartungspunkte von vor Einfuehrung des "typ"-
        # Markers (siehe _migrate_wartung_hu_typ()). Ebenfalls sofort
        # persistiert, aus demselben Grund wie oben.
        if self._migrate_wartung_hu_typ():
            await self._save()
        # Migration: Erledigt-Zaehler fuer das Erstintervall (Issue #48).
        if self._migrate_wartung_erledigt_anzahl():
            await self._save()
        # Umbenennung: HU-Punkte von "HU/TÜV" auf das kuerzere Preset "HU"
        # (siehe _migrate_wartung_hu_name()) -- MUSS nach der typ-Migration
        # oben laufen, damit ein gerade erst getaggter Punkt sofort mit
        # umbenannt wird.
        if self._migrate_wartung_hu_name():
            await self._save()
        # Migration: home_sessions-"kwh" war bis 0.99.26 in Wh gespeichert
        # (siehe _migrate_home_sessions_wh()). Sofort persistiert, aus
        # demselben Grund wie oben -- die Division ist NICHT idempotent.
        if self._migrate_home_sessions_wh():
            await self._save()
        # Migration: Perioden-Baselines (kwh_periods/cost_periods) von der
        # GESAMTsumme auf die Nicht-Fremd-Summe umgestellt, Fremdladungen
        # werden live aus der Historie gefiltert (siehe
        # _migrate_period_baselines_split()). Nicht idempotent -> Flag,
        # sofort persistiert, MUSS vor dem ersten _update_*_periods() laufen.
        if self._migrate_period_baselines_split():
            await self._save()
        # Reparatur: die Wh->kWh-Migration von 0.99.27 hat auch home_sessions
        # OHNE evcc (bereits in kWh) durch 1000 geteilt (siehe
        # _repair_generic_home_sessions_kwh()).
        if self._repair_generic_home_sessions_kwh():
            await self._save()
        # Migration: Kraftstoffpreis-Durchschnitt von zeit- auf km-gewichtet
        # (siehe _migrate_verbrenner_price_weighting()). Ebenfalls sofort
        # persistiert, aus demselben Grund wie oben.
        if self._migrate_verbrenner_price_weighting():
            await self._save()
        # Migration: Haus-/Fahrzeug-Nutzungsprofil von Lebenszeit-Skalaren
        # (Summe + Tageszaehler je Wochentag) auf das Sliding-Window-Modell
        # (siehe _migrate_weekday_usage_windows()). Ebenfalls sofort
        # persistiert, aus demselben Grund wie oben.
        if self._migrate_weekday_usage_windows():
            await self._save()
        # Reparatur: negative Tageswerte im Hausprofil (siehe
        # _repair_negative_house_days()), idempotent.
        if self._repair_negative_house_days():
            await self._save()
        # Letzter bekannter Kraftstoff-/Heimstrompreis der jeweiligen
        # Live-Entitaet als Fallback, bevor sich die Entitaet nach dem Start
        # ueberhaupt zum ersten Mal wieder meldet (siehe
        # _set_verbrenner_price/_set_home_price/savings()).
        self._verbrenner_price_live = self.data.get("verbrenner_price_last")
        self._home_price_live = self.data.get("home_price_last")
        # Zone bei Fahrtbeginn ueberlebt einen HA-Neustart waehrend einer
        # laufenden Fahrt, aus demselben Grund wie detector_state/trip_detector_state.
        self._trip_start_zone = self.data.get("trip_start_zone")
        self._trip_start_soc = self.data.get("trip_start_soc")
        self._trip_start_temp = self.data.get("trip_start_temp")
        # MUSS vor _setup_sources() (verdrahtet CONF_HOME_ENTITY -> _set_home())
        # gelesen werden -- siehe _set_home()-Docstring: verhindert, dass eine
        # ueber einen Neustart hinweg bereits laufende generische Heim-
        # Ladesession faelschlich als frisch gestartet behandelt wird (kein
        # Teil-/falsches Solar-/Kosten-Ergebnis fuer sie).
        self._home_tick_restart_suppress = bool(self.data.get("home_generic_estimate_open"))
        self._build_detector()
        self._build_trip_detector()
        await self._setup_sources()
        self._setup_evcc_client()
        self._setup_urlaub_kalender()
        self._update_range_log()
        # Seedet die Kosten-/kWh-Perioden-Baselines sofort statt erst beim
        # naechsten taeglichen Rollover (siehe _daily_cost_period_rollover()/
        # _daily_kwh_period_rollover()) -- sonst waeren "Kosten/kWh
        # heute/Woche/..." bis Mitternacht unknown. NICHT bei aktivem evcc-
        # Client: _home_kwh()/_home_cost() lesen dann aus self._evcc_
        # session_sums, das synchron an dieser Stelle noch LEER ist (der
        # gerade oben in _setup_evcc_client() angestossene erste
        # _refresh_evcc_sessions()-Task laeuft erst nach dem naechsten
        # Event-Loop-Tick) -- ein Seed hier wuerde faelschlich nur den
        # externen Ladeanteil als Baseline festschreiben (Heimladen-Anteil
        # per "or 0.0"-Fallback in _ev_kwh_total_since_setup() unsichtbar
        # auf 0 geklemmt), was nach dem naechsten erfolgreichen evcc-
        # Sessions-Abruf einen riesigen, falschen "seit heute/dieser
        # Woche"-Sprung erzeugt (Produktionsvorfall 2026-09-29, siehe
        # _home_kwh()-Docstring). _refresh_evcc_sessions() seedet die
        # Perioden stattdessen selbst, sobald echte Daten vorliegen (siehe
        # dortigen Docstring) -- bewusst OHNE Nachhol-Sonderfall fuer ein
        # Fahrzeug ganz ohne jemals eine Heimladung: dort bleiben die
        # Perioden-Sensoren bis zur ersten Heimladung (oder dem naechsten
        # taeglichen Rollover) "unknown" statt eines erfundenen Werts.
        if self._evcc_client is None:
            self._update_cost_periods()
            self._update_kwh_periods()
        # Periodischer Re-Check zusaetzlich zu den SoC-/Kilometerstand-
        # getriebenen Updates: idle_timeout_s wird nur ausgewertet, wenn
        # _run_detection()/_run_trip_detection() laufen, was normalerweise
        # nur bei einer NEUEN Messung passiert. Bleibt der Wert laenger
        # unveraendert stehen (z.B. Akku voll bzw. Auto parkt, Sensor meldet
        # sich nur bei Aenderung), wuerde eine aktive Session sonst nie per
        # Idle-Timeout abgeschlossen werden, da es kein Ereignis gibt, das
        # die Pruefung anstoesst.
        self._unsub.append(
            async_track_time_interval(self.hass, self._periodic_check, timedelta(seconds=60))
        )
        self._unsub.append(
            async_track_time_change(self.hass, self._daily_lts_refresh, hour=0, minute=5, second=0)
        )
        # Perioden-Rollover zusaetzlich direkt nach Mitternacht (der Tagesjob
        # oben laeuft erst um 00:05, weil er auf die Statistik-Kompilierung
        # wartet) -- sonst zaehlt eine Ladung zwischen 00:00 und 00:05 noch zur
        # alten Periode, z.B. bei Nachtstrom-Fenstern ab Mitternacht.
        self._unsub.append(
            async_track_time_change(self.hass, self._midnight_period_rollover, hour=0, minute=0, second=3)
        )
        self.hass.async_create_task(self.async_refresh_lts_data())
        self.async_set_updated_data(self.data)

    def _build_detector(self) -> None:
        usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        manual_efficiency = float(self._opt(CONF_EFFICIENCY, DEFAULT_EFFICIENCY))
        measured_efficiency = self.data.get("measured_efficiency")
        self._detector = ChargeDetector(
            usable_kwh=usable_kwh,
            charge_efficiency=measured_efficiency if measured_efficiency is not None else manual_efficiency,
            power_is_ac=bool(self._opt(CONF_POWER_IS_AC, DEFAULT_POWER_IS_AC)),
            start_delta=float(self._opt(CONF_START_DELTA, DEFAULT_START_DELTA)),
            noise=float(self._opt(CONF_NOISE, DEFAULT_NOISE)),
            idle_timeout_s=float(self._opt(CONF_IDLE_TIMEOUT, DEFAULT_IDLE_TIMEOUT)),
            drop_ends=float(self._opt(CONF_DROP_ENDS, DEFAULT_DROP_ENDS)),
            regen_implausible_delta_pct=IMPLAUSIBLE_REGEN_DELTA_PCT,
            implausible_power_ratio=IMPLAUSIBLE_POWER_RATIO,
            max_power_gap_s=MAX_POWER_GAP_S,
            max_plausible_charge_kw=MAX_PLAUSIBLE_CHARGE_KW,
        )
        # Stellt eine ggf. laufende (noch nicht abgeschlossene) Fremdladung
        # ueber einen HA-Neustart hinweg wieder her -- ohne das wuerde jeder
        # Neustart den Anker-/Peak-Zustand stillschweigend verwerfen und
        # eine echte, aber noch nicht fertige Erkennung verlieren.
        self._detector.load_state(self.data.get("detector_state"))
        self._reject_throttle = RejectionThrottle()
        self._calibrator = EfficiencyCalibrator(
            usable_kwh=usable_kwh,
            min_soc_delta=EFF_MIN_SOC_DELTA,
            min_efficiency=EFF_MIN_EFFICIENCY,
            max_efficiency=EFF_MAX_EFFICIENCY,
        )
        self._plug_debouncer = SignalDebouncer(
            debounce_s=float(self._opt(CONF_PLUG_DEBOUNCE, DEFAULT_PLUG_DEBOUNCE))
        )
        # Analog detector_state oben: ein gerade laufender (noch nicht ueber
        # debounce_s bestaetigter) Steckerstatus-Wechsel ueberlebt so einen
        # HA-Neustart.
        self._plug_debouncer.load_state(self.data.get("plug_debounce_state"))

    def _build_trip_detector(self) -> None:
        self._trip_detector = TripDetector(
            min_km=float(self._opt(CONF_TRIP_MIN_KM, DEFAULT_TRIP_MIN_KM)),
            idle_timeout_s=float(self._opt(CONF_TRIP_IDLE_TIMEOUT, DEFAULT_TRIP_IDLE_TIMEOUT)),
        )
        # Stellt eine ggf. laufende (noch nicht abgeschlossene) Fahrt ueber
        # einen HA-Neustart hinweg wieder her, aus demselben Grund wie bei
        # ChargeDetector.load_state() oben.
        self._trip_detector.load_state(self.data.get("trip_detector_state"))
        self._motor_debouncer = SignalDebouncer(
            debounce_s=float(self._opt(CONF_MOTOR_DEBOUNCE, DEFAULT_MOTOR_DEBOUNCE))
        )
        # Analog plug_debounce_state: ein gerade laufender (noch nicht
        # bestaetigter) Motor-Status-Wechsel ueberlebt so einen HA-Neustart.
        self._motor_debouncer.load_state(self.data.get("motor_debounce_state"))

    # ----- Quellen-Verdrahtung -------------------------------------------
    async def _setup_sources(self) -> None:
        self._wire(CONF_SOC_ENTITY, CONF_SOC_TEMPLATE, self._set_soc)
        self._wire(CONF_WALLBOX_ENERGY_ENTITY, CONF_WALLBOX_ENERGY_TEMPLATE, self._set_wallbox_energy)
        self._wire(CONF_HOME_ENTITY, CONF_HOME_TEMPLATE, self._set_home)
        self._wire(CONF_POWER_ENTITY, CONF_POWER_TEMPLATE, self._set_power)
        self._wire_odo()
        self._wire_plug()
        # tankerkoenig_fuel_type hat Vorrang vor verbrenner_price_entity (siehe
        # const.py-Kommentar bei CONF_TANKERKOENIG_FUEL_TYPE) -- daher exklusiv,
        # nie beide gleichzeitig verdrahten (sonst koennten sich beide
        # Listener gegenseitig ueberschreiben).
        if self._opt(CONF_TANKERKOENIG_FUEL_TYPE):
            self._wire_tankerkoenig_price()
        else:
            self._wire_verbrenner_price()
        self._wire_home_price()
        self._wire_home_tick_sources()
        self._wire_wallbox_status_entities()
        self._wire_gps()
        self._wire_motor()
        self._wire_outside_temp()

    def _setup_evcc_client(self) -> None:
        """evcc-Addon direkt per REST ansprechen (siehe evcc_client.py) --
        ersetzt die fruehere evcc_intg-Entity-Discovery. Ohne konfigurierten
        CONF_EVCC_HOST bleibt self._evcc_client None, alle evcc-
        abgeleiteten Felder (Live-Werte, Statistiken, Sessions-Aggregation)
        sind dann schlicht unavailable -- evcc war schon vorher optional."""
        host = self._opt(CONF_EVCC_HOST)
        if not host:
            return
        self._evcc_client = EvccClient(host, async_get_clientsession(self.hass))
        self.hass.async_create_task(self._refresh_evcc_state())
        self.hass.async_create_task(self._refresh_evcc_sessions())
        self._unsub.append(
            async_track_time_interval(
                self.hass, self._refresh_evcc_state, timedelta(seconds=_EVCC_POLL_INTERVAL_S)
            )
        )
        self._unsub.append(
            async_track_time_interval(
                self.hass, self._refresh_evcc_sessions, timedelta(seconds=_EVCC_SESSIONS_CACHE_S)
            )
        )

    async def _refresh_evcc_state(self, _now=None) -> None:
        if self._evcc_client is not None:
            self._evcc_state = await self._evcc_client.async_get_state()
            reachable = self._evcc_state is not None
            was_reachable = self.data.get("evcc_reachable_last")
            # was_reachable is None (nicht True/False) nur beim allerersten
            # Poll nach Setup/Neustart -- da gibt es noch keinen Vorzustand,
            # ein Log-Eintrag waere kein echter Uebergang.
            if was_reachable is not None and was_reachable != reachable:
                self._log_event(
                    "evcc_erreichbar" if reachable else "evcc_nicht_erreichbar",
                    f"host={self._opt(CONF_EVCC_HOST) or ''}",
                )
                # Eigener Save-Aufruf noetig: _refresh_evcc_state() laeuft auf
                # seinem eigenen Timer (_EVCC_POLL_INTERVAL_S), nicht auf dem
                # von _periodic_check() -- ohne das koennte ein "nicht mehr
                # erreichbar"-Uebergang unbemerkt liegen bleiben, wenn evcc
                # laenger unerreichbar bleibt (der untere Zweig, der sonst
                # mitspeichert, laeuft ja gerade NICHT, siehe unten).
                self._save_soon()
            self.data["evcc_reachable_last"] = reachable
            self._check_evcc_manual_mode_session_end()
            if self._evcc_state is not None:
                self._update_plug_window()
                await self._apply_battery_priority_for_vehicle_presence()

    def _check_evcc_manual_mode_session_end(self) -> None:
        """Setzt einen ueber async_set_evcc_manual_mode() gesetzten
        manuellen Modus zurueck, sobald das Fahrzeug den Loadpoint verlaesst
        (evccs "connected" True->False) -- bewusst session-scoped statt
        dauerhaft (Nutzerentscheidung 2026-09-22, analog evccs eigenem
        "Always charge: once"), damit ein vergessener manueller Modus nicht
        tagelang haengen bleibt. Reiner Flanken-Trigger: nur der Uebergang
        von "war verbunden" auf "jetzt nicht mehr" loest aus, nicht schon
        ein einzelnes "nicht verbunden" (z.B. beim allerersten Aufruf nach
        Neustart, wo _evcc_connected_prev noch None ist)."""
        loadpoint = self._current_loadpoint()
        connected = loadpoint.get("connected") if loadpoint is not None else None
        was_connected = self._evcc_connected_prev
        # Unbekannt (evcc kurz nicht erreichbar -> State None) ueberschreibt den
        # letzten bekannten Zustand NICHT: wird das Auto waehrend des Ausfalls
        # abgesteckt, soll der naechste erfolgreiche Poll die Flanke noch sehen.
        if connected is not None:
            self._evcc_connected_prev = connected
        if was_connected and connected is False and self.data.get("evcc_manual_mode_active"):
            self.data["evcc_manual_mode_active"] = False
            self.data["evcc_manual_mode"] = None
            self._save_soon()

    def _update_plug_window(self, now=None) -> None:
        """Reines Beobachtungs-Feature (Nutzerwunsch 2026-09-23: 'wäre für
        das nutzungsprofil nicht auch die zeiten wann und wie lange am tag
        das auto angeschlossen ist ... sinnvoll ... um zu erkennen wie das
        auto zuhause ist und wann fenster zum laden entstehen', explizit
        'erstmal nur zur beobachtung'). Erfasst je Kalendertag, WANN und
        WIE LANGE das Auto laut evccs Ladepunkt-Feld "connected" angesteckt
        war -- bewusst NICHT ueber CONF_PLUG_ENTITY (separater, optionaler
        HA-Sensor, siehe _wire_plug()), sondern direkt aus dem schon
        gepollten evcc-Zustand, wie vom Nutzer vorgegeben ("steckersignal
        kommt von evcc"). Beeinflusst (noch) NICHT die Modus-/SoC-
        Steuerung (siehe _evcc_mode_targets()).

        Bewusst POLLING-basiert (jeder _refresh_evcc_state()-Tick, alle
        _EVCC_POLL_INTERVAL_S Sekunden) statt event-/intervall-basiert --
        dadurch faellt die sonst noetige Aufteilung einer ueber Mitternacht
        laufenden Steck-Sitzung auf zwei Kalendertage komplett weg: JEDER
        Tick wird direkt dem Kalendertag zugeordnet, an dem er stattfand
        (eine Quantisierungsungenauigkeit von bis zu _EVCC_POLL_INTERVAL_S
        Sekunden je Flanke ist fuer ein reines Beobachtungsfeature
        unerheblich)."""
        loadpoint = self._current_loadpoint()
        own_plugged = self._own_vehicle_plugged(loadpoint)
        prev_connected = self.data.get("plug_window_prev_connected", False)
        # None = Fahrzeug am Ladepunkt (noch) nicht eindeutig zuordenbar: Zustand
        # des vorigen Ticks beibehalten, keine Flanke ableiten.
        connected = prev_connected if own_plugged is None else own_plugged
        now = now or dt_util.now()
        today_key = now.date().isoformat()
        today = dict(self.data.get("plug_window_today") or {})
        if today.get("date") != today_key:
            if today.get("date"):
                self._finalize_plug_window_day(today)
            today = {
                "date": today_key, "connected_seconds": 0.0, "erster_connect": None, "letzter_disconnect": None,
                "erste_abfahrt": None, "abfahrt_unsicher": False, "abfahrten_bestaetigt": 0, "urlaub": False,
                "abfahrten": [],
            }
        now_hhmm = now.strftime("%H:%M")
        if connected:
            today["connected_seconds"] = round(today.get("connected_seconds", 0.0) + _EVCC_POLL_INTERVAL_S, 1)
            if today.get("erster_connect") is None:
                today["erster_connect"] = now_hhmm
        elif prev_connected:
            today["letzter_disconnect"] = now_hhmm
        # Urlaub per ODER ueber alle Ticks des Tages einfrieren (der Schalter
        # kann nicht rueckwirkend gelesen werden, siehe _urlaub_aktiv()).
        if self._urlaub_aktiv():
            today["urlaub"] = True
        if loadpoint is not None and own_plugged is not None:
            self._track_plug_departure(now, own_plugged, today)
        self.data["plug_window_today"] = today
        self.data["plug_window_prev_connected"] = connected

    def _own_vehicle_plugged(self, loadpoint: Optional[dict]) -> Optional[bool]:
        """Ob DIESES Fahrzeug (nicht irgendeines) am evcc-Ladepunkt angesteckt
        ist -- Haushalte mit mehreren Fahrzeugen teilen sich einen Ladepunkt,
        sein "connected" sagt allein nichts ueber dieses Fahrzeug. False ohne
        Ladepunkt/ohne Verbindung sowie wenn laut "vehicleName" ein ANDERES
        Fahrzeug angesteckt ist. None, wenn verbunden, aber noch kein Fahrzeug
        erkannt ist und evcc mehrere kennt (Erkennung laeuft evtl. noch). Kann
        dieses Fahrzeug evcc nicht zugeordnet werden, gilt wie bisher der
        Ladepunkt (Zuordnungsproblem meldet _evcc_vehicle_resolution())."""
        if not loadpoint or not loadpoint.get("connected"):
            return False
        plugged_vehicle = loadpoint.get("vehicleName")
        own_key = self._evcc_vehicle_api_key()
        if plugged_vehicle:
            return plugged_vehicle == own_key if own_key else True
        vehicles = (self._evcc_state or {}).get("vehicles") or {}
        return True if len(vehicles) <= 1 else None

    def _track_plug_departure(self, now, plugged: bool, today: dict) -> None:
        """Erfasst die typische MORGEN-ABFAHRT (Abstecken) -- reine Beobachtung,
        keine Anbindung an die Steuerung. Flanke angesteckt->abgesteckt legt
        einen Kandidaten an (Uhrzeit = Beginn des Abgesteckt-Zustands); er wird
        erst bestaetigt, wenn das Fahrzeug PLUG_DEPARTURE_CONFIRM_S durchgehend
        abgesteckt bleibt, Wiederanstecken verwirft ihn. Bestaetigt zaehlt nur
        die ERSTE Abfahrt des Kalendertags und nur im Morgenfenster. Ist die
        Luecke zum vorigen erfolgreichen Tick groesser als
        PLUG_TICK_GAP_FACTOR Poll-Intervalle (evcc nicht erreichbar, HA-
        Neustart), ist die Zeit unsicher: sie bleibt in den Rohdaten, geht aber
        nicht in die Statistik."""
        ts = now.timestamp()
        last_ts = self.data.get("plug_last_tick_ts")
        gap = last_ts is not None and ts - last_ts > PLUG_TICK_GAP_FACTOR * _EVCC_POLL_INTERVAL_S
        prev = self.data.get("plug_departure_prev")
        if prev is None:
            prev = self.data.get("plug_window_prev_connected", False)
        candidate = self.data.get("plug_departure_candidate")
        if plugged:
            candidate = None
        elif prev and candidate is None:
            candidate = {
                "ts": ts, "hhmm": now.strftime("%H:%M"), "date": now.date().isoformat(), "unsicher": bool(gap),
            }
        elif candidate is not None:
            if gap:
                candidate = {**candidate, "unsicher": True}
            if ts - candidate["ts"] >= PLUG_DEPARTURE_CONFIRM_S:
                self._confirm_plug_departure(candidate, today)
                candidate = None
        self.data["plug_departure_candidate"] = candidate
        self.data["plug_departure_prev"] = plugged
        self.data["plug_last_tick_ts"] = ts

    def _confirm_plug_departure(self, candidate: dict, today: dict) -> None:
        """Bucht eine bestaetigte Abfahrt. Seit 0.99.61 zaehlen ALLE Abfahrten des
        Tages (Liste "abfahrten", fuer die 1./2./3. Abfahrt je Wochentag), nicht
        nur die erste im Morgenfenster; `erste_abfahrt` bleibt die erste. Eine
        Abfahrt kurz vor Mitternacht, die erst nach dem Tageswechsel bestaetigt
        wird, geht in den Eintrag ihres eigenen Tages (bereits abgeschlossen)."""
        item = {"hhmm": candidate["hhmm"], "unsicher": bool(candidate.get("unsicher"))}
        if candidate.get("date") != today.get("date"):
            try:
                day = date.fromisoformat(candidate["date"])
            except (TypeError, ValueError):
                return
            self.data["plug_window_weekday_days"] = append_recent_weekday_plug_window(
                self.data.get("plug_window_weekday_days") or {}, day.weekday(), candidate["date"], 0.0,
                None, None, PLUG_WINDOW_ENTRIES, abfahrten=[item],
            )
            self._log_event("steck_abfahrt", f"zeit={item['hhmm']} unsicher={item['unsicher']} tag={candidate['date']}")
            return
        first = not today.get("abfahrten_bestaetigt")
        today["abfahrten_bestaetigt"] = int(today.get("abfahrten_bestaetigt") or 0) + 1
        today["abfahrten"] = (list(today.get("abfahrten") or []) + [item])[:PLUG_MAX_DEPARTURES_PER_DAY]
        if not first:
            self._log_event(
                "steck_abfahrt", f"zeit={item['hhmm']} unsicher={item['unsicher']} nr={today['abfahrten_bestaetigt']}",
            )
            return
        minutes = parse_hhmm_minutes(candidate.get("hhmm"))
        if minutes is None or not PLUG_DEPARTURE_WINDOW_START_H * 60 <= minutes < PLUG_DEPARTURE_WINDOW_END_H * 60:
            return
        today["erste_abfahrt"] = candidate["hhmm"]
        today["abfahrt_unsicher"] = bool(candidate.get("unsicher"))
        self._log_event("steck_abfahrt", f"zeit={candidate['hhmm']} unsicher={bool(candidate.get('unsicher'))}")

    def _finalize_plug_window_day(self, day_entry: dict) -> None:
        """Schreibt einen abgeschlossenen Kalendertag aus "plug_window_
        today" (siehe _update_plug_window()) in das Sliding-Window je
        Wochentag fort -- analog den taeglichen Rollover-Hooks der
        Nutzungsprofile, hier aber beim naechsten Datumswechsel waehrend
        des Pollings ausgeloest statt ueber _daily_lts_refresh(), da es
        keinen separaten Mitternachts-Trigger braucht (siehe
        _update_plug_window()-Docstring)."""
        weekday = date.fromisoformat(day_entry["date"]).weekday()
        self.data["plug_window_weekday_days"] = append_recent_weekday_plug_window(
            self.data.get("plug_window_weekday_days") or {},
            weekday,
            day_entry["date"],
            round(day_entry.get("connected_seconds", 0.0) / 3600.0, 2),
            day_entry.get("erster_connect"),
            day_entry.get("letzter_disconnect"),
            PLUG_WINDOW_ENTRIES,
            erste_abfahrt=day_entry.get("erste_abfahrt"),
            abfahrt_unsicher=bool(day_entry.get("abfahrt_unsicher")),
            urlaub=bool(day_entry.get("urlaub")),
            abfahrten=day_entry.get("abfahrten"),
        )

    def plug_window_profile(self) -> Optional[dict]:
        """Oeffentliches Pendant zu house_usage_profile()/vehicle_
        discharge_usage_profile(), fuers Steck-Zeitfenster-Beobachtungs-
        feature: durchschnittliche Steckdauer (Stunden) je Wochentag.
        None ohne einen einzigen abgeschlossenen Beobachtungstag."""
        return weekday_plug_window_profile_from_recent_days(self.data.get("plug_window_weekday_days") or {})

    def plug_departure_profile(self) -> dict:
        """Typische Morgen-Abfahrt (Abstecken) je Wochentag, siehe engine.
        plug_departure_profile() -- {"wochentage": {0..6: Statistik},
        "urlaub_nicht_gewertet": n}. Reine Anzeige, KEINE Steuerung."""
        return plug_departure_profile(
            self.data.get("plug_window_weekday_days") or {},
            PLUG_DEPARTURE_WINDOW_START_H * 60,
            PLUG_DEPARTURE_WINDOW_END_H * 60,
            PLUG_DEPARTURE_OUTLIER_K,
            PLUG_DEPARTURE_MIN_DEV_MIN,
            PLUG_DEPARTURE_MIN_SAMPLES,
            PLUG_DEPARTURE_CONSISTENCY_MIN,
            PLUG_DEPARTURE_P10_MIN_N,
            PLUG_DEPARTURE_MAX_OUTLIER_SHARE,
        )

    async def async_rebuild_departure_profile(self, home_ort: Optional[str] = None) -> dict:
        """Rechnet die Abfahrten von zu Hause rueckwirkend aus dem Fahrtenbuch nach
        und traegt sie ins Steckprofil ein (Service rebuild_departure_profile).
        Hintergrund: Der Recorder haelt nur wenige Tage, das Fahrtenbuch dagegen
        Monate; eine Fahrt, die an "Home" startet, beginnt wenige Minuten nach dem
        Abstecken (geprueft gegen die Wallbox: +-2 Minuten). Tage mit einer
        gemessenen Abfahrt (Wallbox) bleiben unberuehrt, heute zaehlt nicht,
        verspaetet erfasste Fahrten und Urlaub werden uebersprungen. Wiederholbar
        (aus dem Fahrtenbuch angelegte Tage werden neu geschrieben). Rueckgabe:
        Zahl der gebuchten und der uebersprungenen Tage."""
        zone = self.hass.states.get("zone.home")
        home_names = {"home"}
        if zone is not None:
            home_names.add(str(zone.attributes.get("friendly_name") or zone.name or "").strip().lower())
        if home_ort:
            home_names.add(home_ort.strip().lower())
        home_names.discard("")
        weekday_days = {k: [dict(e) for e in v] for k, v in (self.data.get("plug_window_weekday_days") or {}).items()}
        measured = {
            e["date"] for entries in weekday_days.values() for e in entries
            if e.get("quelle") != "fahrtenbuch" and (e.get("abfahrten") or e.get("erste_abfahrt"))
        }
        today_iso = dt_util.now().date().isoformat()
        trips = self.data.get("fahrten") or []
        found = departures_from_trips(
            trips, home_names, today_iso, tz=dt_util.DEFAULT_TIME_ZONE, skip_dates=measured,
        )
        skipped = len(
            set(departures_from_trips(trips, home_names, today_iso, tz=dt_util.DEFAULT_TIME_ZONE)) & measured
        )
        booked = 0
        for date_iso, times in sorted(found.items()):
            weekday = date.fromisoformat(date_iso).weekday()
            items = [{"hhmm": h, "unsicher": False} for h in times]
            entries = weekday_days.get(str(weekday)) or []
            existing = next((e for e in entries if e["date"] == date_iso), None)
            if existing is not None and existing.get("quelle") == "fahrtenbuch":
                existing["abfahrten"] = items  # erneuter Lauf: neu schreiben statt vereinigen
                existing["erste_abfahrt"] = times[0]
                booked += 1
                continue
            weekday_days = append_recent_weekday_plug_window(
                weekday_days, weekday, date_iso, 0.0, None, None, PLUG_WINDOW_ENTRIES,
                erste_abfahrt=times[0], abfahrten=items,
            )
            created = next((e for e in weekday_days[str(weekday)] if e["date"] == date_iso), None)
            if created is not None and not created.get("erster_connect") and not created.get("stunden"):
                created["quelle"] = "fahrtenbuch"  # kennt keine Steckdauer
            booked += 1
        self.data["plug_window_weekday_days"] = weekday_days
        result = {"tage_gebucht": booked, "tage_mit_messung_uebersprungen": skipped}
        self._log_event(
            "abfahrtsprofil_nachgerechnet",
            f"gebucht={booked}, mit_messung_uebersprungen={skipped}, home={sorted(home_names)}",
        )
        await self._save()
        self.async_set_updated_data(self.data)
        return result

    def _setup_urlaub_kalender(self) -> None:
        """Startet die regelmaessige Abfrage des optionalen Urlaubs-Kalenders
        (CONF_URLAUB_KALENDER_ENTITY): einmal kurz nach dem Start (die
        Kalender-Integration ist dann meist schon geladen), danach alle
        URLAUB_KALENDER_REFRESH_MIN Minuten."""
        if not self._opt(CONF_URLAUB_KALENDER_ENTITY):
            return

        async def _refresh(_now=None) -> None:
            await self.async_refresh_urlaub_kalender()

        self._unsub.append(async_call_later(self.hass, 20, _refresh))
        self._unsub.append(
            async_track_time_interval(self.hass, _refresh, timedelta(minutes=URLAUB_KALENDER_REFRESH_MIN))
        )

    async def async_refresh_urlaub_kalender(self) -> bool:
        """Liest die Termine des Urlaubs-Kalenders (calendar.get_events) und
        speichert sie als Zeitfenster ("urlaub_kalender_intervalle"). Jeder
        Abruf ersetzt die Liste (gelöschte Termine verschwinden). Ist der
        Kalender nicht erreichbar, bleibt der letzte Stand bestehen. Gibt
        True zurueck, wenn die Termine gelesen werden konnten."""
        entity_id = self._opt(CONF_URLAUB_KALENDER_ENTITY)
        if not entity_id:
            if self.data.get("urlaub_kalender_intervalle"):
                self.data["urlaub_kalender_intervalle"] = []
                self._save_soon()
            return False
        now = dt_util.now()
        try:
            response = await self.hass.services.async_call(
                "calendar",
                "get_events",
                {
                    "entity_id": entity_id,
                    "start_date_time": (now - timedelta(days=URLAUB_KALENDER_BACK_DAYS)).isoformat(),
                    "end_date_time": (now + timedelta(days=URLAUB_KALENDER_AHEAD_DAYS)).isoformat(),
                },
                blocking=True,
                return_response=True,
            )
        except Exception as err:  # noqa: BLE001 -- jede Störung der Kalender-Integration: letzter Stand bleibt
            _LOGGER.warning("ev_assistant: Urlaubs-Kalender %s nicht lesbar: %s", entity_id, err)
            if not self.data.get("urlaub_kalender_fehler"):
                self._log_event("urlaub_kalender_fehler", f"{entity_id}: {err}")
            self.data["urlaub_kalender_fehler"] = True
            return False
        events = ((response or {}).get(entity_id) or {}).get("events") or []
        intervals = calendar_events_to_intervals(events, dt_util.DEFAULT_TIME_ZONE)
        if self.data.pop("urlaub_kalender_fehler", None):
            self._log_event("urlaub_kalender_wieder_lesbar", entity_id)
        if intervals != (self.data.get("urlaub_kalender_intervalle") or []):
            self.data["urlaub_kalender_intervalle"] = intervals
            self._log_event("urlaub_kalender_aktualisiert", f"{len(intervals)} Zeitfenster")
            await self._save()
            self.async_set_updated_data(self.data)
        return True

    def urlaub_info(self) -> dict:
        """Stand des Urlaubskalenders fuer die Karte (WebSocket
        ev_assistant/urlaub): gesetzte Zeitraeume, Schalter-Zustand, ob heute
        Urlaub zaehlt."""
        return {
            "zeitraeume": [dict(z) for z in (self.data.get("urlaub_zeitraeume") or [])],
            "schalter_konfiguriert": bool(self._opt(CONF_URLAUB_ENTITY)),
            "schalter_aktiv": self._urlaub_schalter_an(),
            "aktiv_heute": self._urlaub_aktiv(),
            "kalender_konfiguriert": bool(self._opt(CONF_URLAUB_KALENDER_ENTITY)),
            "kalender_termine": self._urlaub_kalender_termine(),
        }

    def urlaub_attribute(self) -> dict:
        """Urlaub fuers Attribut-Set des evcc_mode_control-Sensors (auch ohne
        Karte sichtbar, z.B. unter Werkzeuge > Zustaende): `urlaub_aktiv`,
        die von Hand gesetzten Zeitraeume und die gelesenen Kalender-Termine.
        Nur heutige und kuenftige Eintraege (bis gestern zurueck), hoechstens
        je 10, damit das Attribut-Set klein bleibt (HA-Grenze 16 KB)."""
        grenze = (dt_util.now().date() - timedelta(days=1)).isoformat()
        zeitraeume = [z for z in (self.data.get("urlaub_zeitraeume") or []) if z.get("bis", "") >= grenze]
        termine = [t for t in self._urlaub_kalender_termine() if t.get("bis", "") >= grenze]
        return {
            "urlaub_aktiv": self._urlaub_aktiv(),
            "urlaub_zeitraeume": [dict(z) for z in zeitraeume[:10]],
            "urlaub_kalender_termine": termine[:10],
        }

    def _urlaub_kalender_termine(self) -> list:
        """Die gelesenen Termine des Urlaubs-Kalenders fuer die Karte (nur
        lesbar): `start`/`ende` als lokale Zeit (ISO), `von`/`bis` als die
        lokalen Tage, die der Termin beruehrt (beide eingeschlossen; endet er
        genau um Mitternacht, zaehlt der Vortag als letzter Tag)."""
        termine = []
        for i in self.data.get("urlaub_kalender_intervalle") or []:
            start = dt_util.as_local(dt_util.utc_from_timestamp(float(i[0])))
            ende = dt_util.as_local(dt_util.utc_from_timestamp(float(i[1])))
            um_mitternacht = ende.hour == 0 and ende.minute == 0 and ende.second == 0
            letzter = ende.date() - timedelta(days=1) if um_mitternacht else ende.date()
            termine.append({
                "start": start.isoformat(),
                "ende": ende.isoformat(),
                "von": start.date().isoformat(),
                "bis": max(letzter, start.date()).isoformat(),
            })
        return termine

    async def async_set_urlaub_zeitraum(
        self, von: date, bis: Optional[date] = None, aktiv: bool = True
    ) -> dict:
        """Setzt (aktiv=True) oder entfernt (aktiv=False) Urlaubstage im
        Urlaubskalender: einen Tag (bis fehlt) oder einen Zeitraum von..bis,
        beide eingeschlossen. Gesetzte Tage zaehlen wie der Urlaubsschalter
        (Wochentags-Profile schliessen sie aus, die evcc-Steuerung pausiert),
        auch fuer kuenftige Tage. Zusaetzlich zum Schalter, nicht statt seiner.

        Beim Setzen werden Tage bis heute rueckwirkend aus dem Live-SoC- und
        Hausprofil genommen und im Steckerprofil als Urlaub markiert (wie
        async_apply_vehicle_discharge_urlaub_since(), aber fuer genau diese
        Tage). Das Entfernen stellt Verbrauchswerte nicht wieder her, die
        beim Setzen aus dem Fenster genommen wurden."""
        bis = bis or von
        if bis < von:
            von, bis = bis, von
        ranges = self.data.get("urlaub_zeitraeume") or []
        if aktiv:
            self.data["urlaub_zeitraeume"] = vacation_ranges_add(ranges, von.isoformat(), bis.isoformat())
        else:
            self.data["urlaub_zeitraeume"] = vacation_ranges_remove(ranges, von.isoformat(), bis.isoformat())
        heute = dt_util.now().date()
        changes = self._urlaub_changes()
        nachgetragen = self._urlaub_rueckwirkend(von, min(bis, heute), changes) if aktiv else 0
        self._log_event(
            "urlaub_zeitraum_gesetzt" if aktiv else "urlaub_zeitraum_entfernt",
            f"{von.isoformat()}..{bis.isoformat()}",
        )
        self._urlaub_undo_speichern("zeitraum", von, bis, changes)
        await self._save()
        self.async_set_updated_data(self.data)
        await self._urlaub_benachrichtigen(changes)
        return {"zeitraeume": self.data["urlaub_zeitraeume"], "rueckwirkend_bereinigt": nachgetragen}

    def _urlaub_rueckwirkend(self, von: date, bis: date, changes: Optional[dict] = None) -> int:
        """Nimmt die Tage von..bis (nur Vergangenheit/heute) aus den
        Wochentags-Fenstern (Live-SoC und Haus) und markiert die Steckeintraege
        als Urlaub. Gibt die Zahl der betroffenen Eintraege zurueck."""
        if von > bis:
            return 0
        bis = min(bis, von + timedelta(days=400))
        vehicle = dict(self.data.get("vehicle_discharge_weekday_days") or {})
        house = dict(self.data.get("house_weekday_days") or {})
        resolved = set(self.data.get("vehicle_discharge_counted_dates") or [])
        betroffen = 0
        d = von
        while d <= bis:
            iso = d.isoformat()
            vor = sum(len(v) for v in vehicle.values())
            if changes is not None:
                changes["vehicle"] += self._weekday_entries_of(vehicle, iso)
            vehicle = remove_weekday_day(vehicle, iso)
            if sum(len(v) for v in vehicle.values()) != vor:
                if changes is not None and iso not in resolved:
                    changes["resolved"].append(iso)
                resolved.add(iso)
                betroffen += 1
            vor = sum(len(v) for v in house.values())
            if changes is not None:
                changes["house"] += self._weekday_entries_of(house, iso)
            house = remove_weekday_day(house, iso)
            if sum(len(v) for v in house.values()) != vor:
                betroffen += 1
            d += timedelta(days=1)
        self.data["vehicle_discharge_weekday_days"] = vehicle
        self.data["house_weekday_days"] = house
        self.data["vehicle_discharge_counted_dates"] = list(resolved)
        # Steckerprofil: markieren statt loeschen (wie _mark_plug_urlaub_since()).
        von_iso, bis_iso = von.isoformat(), bis.isoformat()
        for entries in (self.data.get("plug_window_weekday_days") or {}).values():
            for entry in entries:
                if von_iso <= entry.get("date", "") <= bis_iso and not entry.get("urlaub"):
                    entry["urlaub"] = True
                    betroffen += 1
                    if changes is not None:
                        changes["plug"].append(entry["date"])
        heute_plug = self.data.get("plug_window_today") or {}
        if von_iso <= heute_plug.get("date", "") <= bis_iso and not heute_plug.get("urlaub"):
            heute_plug["urlaub"] = True
            self.data["plug_window_today"] = heute_plug
            betroffen += 1
            if changes is not None:
                changes["plug"].append(heute_plug["date"])
        return betroffen

    # ---- Rueckwirkender Urlaub: Spur der Aenderung, Hinweis, Rueckgaengig -------

    @staticmethod
    def _urlaub_changes() -> dict:
        """Leere Aenderungsliste einer rueckwirkenden Urlaubs-Anwendung:
        entfernte Fenster-Eintraege (Fahrzeug, Haus), neu als "entschieden"
        vermerkte Tage und neu als Urlaub markierte Steckerprofil-Tage."""
        return {"vehicle": [], "house": [], "resolved": [], "plug": []}

    @staticmethod
    def _weekday_entries_of(weekday_days: dict, date_iso: str) -> list[dict]:
        """Die Eintraege zu `date_iso` aus allen Wochentags-Listen als
        {"wd", "date", "kwh"} -- vor remove_weekday_day() gemerkt, damit das
        Entfernen rueckgaengig gemacht werden kann."""
        return [
            {"wd": key, "date": e["date"], "kwh": e["kwh"]}
            for key, days in (weekday_days or {}).items()
            for e in days
            if e["date"] == date_iso
        ]

    def _urlaub_undo_speichern(self, quelle: str, von: date, bis: date, changes: dict) -> None:
        """Merkt sich, was die letzte rueckwirkende Urlaubs-Anwendung entfernt
        oder markiert hat (nur das Delta, nicht den ganzen Stand), damit
        async_urlaub_rueckgaengig() es zurueckholen kann. Nur die letzte
        Anwendung; ohne Aenderung bleibt eine fruehere gespeicherte stehen."""
        if not any(changes[k] for k in ("vehicle", "house", "resolved", "plug")):
            return
        self.data["urlaub_rueckgaengig"] = {
            "ts": time.time(), "quelle": quelle, "von": von.isoformat(), "bis": bis.isoformat(),
            "vehicle": changes["vehicle"], "house": changes["house"],
            "resolved": sorted(set(changes["resolved"])), "plug": sorted(set(changes["plug"])),
        }

    async def _urlaub_benachrichtigen(self, changes: dict) -> None:
        """Hinweis nach einer rueckwirkenden Urlaubs-Anwendung: welche Tage mit
        wie viel kWh aus den Profilen genommen wurden und wie man es
        zuruecknimmt. Die Karte zeigt nur "rueckwirkend angewendet" -- ohne
        diesen Hinweis sieht man nicht, was weg ist (Vorfall 2026-11-17)."""
        if not any(changes[k] for k in ("vehicle", "house", "plug")):
            return
        fahrzeug: dict[str, float] = {}
        for e in changes["vehicle"]:
            fahrzeug[e["date"]] = round(fahrzeug.get(e["date"], 0.0) + e["kwh"], 2)
        tage = sorted(set(fahrzeug) | {e["date"] for e in changes["house"]} | set(changes["plug"]))
        zeilen = []
        for d in tage:
            label = date.fromisoformat(d).strftime("%d.%m.")
            zeilen.append(
                f"{label}: {fahrzeug[d]:.1f} kWh aus dem Fahrzeugprofil genommen"
                if d in fahrzeug else f"{label}: als Urlaub markiert"
            )
        message = (
            "Urlaub rückwirkend angewendet:\n" + "\n".join(zeilen)
            + "\nWar das falsch? Der Dienst ev_assistant.urlaub_rueckgaengig stellt es wieder her."
        )
        await self._notifications._persistent_notification(
            "create",
            {
                "notification_id": f"{DOMAIN}_urlaub_rueckwirkend_{self.entry.entry_id}",
                "title": "EV Assistant: Urlaub rückwirkend",
                "message": message,
            },
        )

    async def async_urlaub_rueckgaengig(self) -> dict:
        """Nimmt die letzte rueckwirkende Urlaubs-Anwendung (Dienst urlaub_seit
        oder Setzen von Urlaubstagen im Kalender) zurueck: entfernte Fenster-
        Eintraege kommen wieder (zu schon neu gebuchten Werten desselben Tages
        addiert, nichts geht verloren), "entschieden"-Vermerke und Urlaubs-
        Markierungen im Steckerprofil verschwinden. Wurde die Anwendung durch
        das Setzen eines Kalender-Zeitraums ausgeloest, wird auch dieser
        Zeitraum wieder entfernt. Gibt es nichts zurueckzunehmen: leeres Ergebnis."""
        undo = self.data.get("urlaub_rueckgaengig")
        if not undo:
            return {"wiederhergestellt": 0}
        for key, target in (("vehicle", "vehicle_discharge_weekday_days"), ("house", "house_weekday_days")):
            days = dict(self.data.get(target) or {})
            for e in undo.get(key, []):
                days = append_recent_weekday_day(days, int(e["wd"]), e["date"], e["kwh"], USAGE_PROFILE_WINDOW_DAYS)
            self.data[target] = days
        resolved = set(self.data.get("vehicle_discharge_counted_dates") or [])
        self.data["vehicle_discharge_counted_dates"] = sorted(resolved - set(undo.get("resolved", [])))
        plug = set(undo.get("plug", []))
        for entries in (self.data.get("plug_window_weekday_days") or {}).values():
            for entry in entries:
                if entry.get("date") in plug:
                    entry["urlaub"] = False
        heute_plug = self.data.get("plug_window_today") or {}
        if heute_plug.get("date") in plug:
            heute_plug["urlaub"] = False
            self.data["plug_window_today"] = heute_plug
        if undo.get("quelle") == "zeitraum":
            self.data["urlaub_zeitraeume"] = vacation_ranges_remove(
                self.data.get("urlaub_zeitraeume") or [], undo["von"], undo["bis"]
            )
        zahl = len(undo.get("vehicle", [])) + len(undo.get("house", [])) + len(plug)
        self.data["urlaub_rueckgaengig"] = None
        self._log_event("urlaub_rueckwirkend_zurueckgenommen", f"{undo['von']}..{undo['bis']} ({zahl} Einträge)")
        await self._save()
        self.async_set_updated_data(self.data)
        await self._notifications._persistent_notification(
            "dismiss", {"notification_id": f"{DOMAIN}_urlaub_rueckwirkend_{self.entry.entry_id}"}
        )
        return {"wiederhergestellt": zahl}

    def _mark_plug_urlaub_since(self, since_date: date, changes: Optional[dict] = None) -> int:
        """Markiert alle Steckeintraege (und den noch offenen Tag) ab
        `since_date` als Urlaub -- idempotent; geloescht wird nichts (die
        Rohdaten bleiben, die Statistik wertet markierte Tage nicht). Gibt
        die Zahl der NEU markierten Eintraege zurueck."""
        marked = 0
        since_iso = since_date.isoformat()
        weekday_days = self.data.get("plug_window_weekday_days") or {}
        for entries in weekday_days.values():
            for entry in entries:
                if entry.get("date", "") >= since_iso and not entry.get("urlaub"):
                    entry["urlaub"] = True
                    marked += 1
                    if changes is not None:
                        changes["plug"].append(entry["date"])
        today = self.data.get("plug_window_today") or {}
        if today.get("date", "") >= since_iso and not today.get("urlaub"):
            today["urlaub"] = True
            self.data["plug_window_today"] = today
            marked += 1
            if changes is not None:
                changes["plug"].append(today["date"])
        return marked

    async def _apply_battery_priority_for_vehicle_presence(self) -> None:
        """Nutzerentscheidung 2026-09-23 (siehe CONF_EVCC_BATTERY_PRIORITY_
        ENABLED-Kommentar in const.py, Vorfall Montag: der Heimspeicher lud
        im PV-Modus wegen fest prioritySoc=100 immer zuerst komplett voll,
        das Auto fuhr genau in dem Moment leer los, der Rest-Ueberschuss
        ging danach ungenutzt ins Netz statt zuerst dem Auto zu helfen).
        Waehrend das Auto am Ladepunkt angesteckt ist (evccs "connected",
        dieselbe Quelle wie _update_plug_window()), setzt ev_assistant
        evccs site-weite "prioritySoc" auf EVCC_BATTERY_PRIORITY_VEHICLE_
        SOC herunter -- das Auto bekommt dann vollen Vorrang vor dem
        Speicher ("der speicher nimmt ja eh dann alles auf"). Sobald das
        Auto abgesteckt wird, wird NICHT blind auf 100 zurueckgesetzt,
        sondern auf den zuletzt beobachteten "Baseline"-Wert (siehe
        "evcc_battery_priority_baseline_soc") -- respektiert so eine
        eigene, spaeter in evccs UI geaenderte Nutzer-Praeferenz.

        Schreibt nur bei tatsaechlichem Zustandswechsel (Override noch
        nicht aktiv bzw. schon wieder inaktiv), kein Schreibversuch bei
        jedem Poll-Tick -- analog _async_apply_evcc_mode_control(). Ohne
        CONF_EVCC_BATTERY_PRIORITY_ENABLED (Default aus) komplett No-op,
        am bisherigen (statischen) evcc-Verhalten aendert sich dann
        nichts."""
        if not self._opt(CONF_EVCC_BATTERY_PRIORITY_ENABLED, DEFAULT_EVCC_BATTERY_PRIORITY_ENABLED):
            return
        if self._evcc_client is None or self._evcc_state is None:
            return
        loadpoint = self._current_loadpoint()
        connected = bool(loadpoint.get("connected")) if loadpoint else False
        override_active = self.data.get("evcc_battery_priority_override_active", False)
        current_priority_soc = self._evcc_state.get("prioritySoc")

        if connected:
            if override_active:
                return
            if current_priority_soc is not None:
                self.data["evcc_battery_priority_baseline_soc"] = int(current_priority_soc)
            if await self._evcc_client.async_set_priority_soc(EVCC_BATTERY_PRIORITY_VEHICLE_SOC):
                self.data["evcc_battery_priority_override_active"] = True
                self._save_soon()
            return

        if override_active:
            baseline = self.data.get("evcc_battery_priority_baseline_soc")
            if baseline is not None and await self._evcc_client.async_set_priority_soc(baseline):
                self.data["evcc_battery_priority_override_active"] = False
                self._save_soon()
        elif current_priority_soc is not None:
            # Baseline unauffaellig nachfuehren, solange WIR keinen
            # Override aktiv haben -- z.B. wenn der Nutzer seine eigene
            # Praeferenz zwischenzeitlich direkt in evcc geaendert hat.
            self.data["evcc_battery_priority_baseline_soc"] = int(current_priority_soc)

    def _accumulate_home_sessions(self, sessions: list) -> None:
        """Wasserzeichen-Verfahren (Issue #5): beendete evcc-Sessions werden
        EINMALIG zur persistierten Laufsumme addiert (siehe engine.
        accumulate_new_sessions()), statt bei jedem Refresh das komplette --
        moeglicherweise verkuerzte -- Log neu zu summieren. Die laufende
        Session wird nur temporaer aufgeschlagen (self._evcc_open_sums).

        Erstlauf je Fahrzeug (kein Wasserzeichen gespeichert) = Migration
        von Bestandsinstallationen:
        - Normalfall: Laufsumme = max(Summe der sichtbaren Sessions,
          bisheriger Hoechststand home_kwh_last_known/_cost_last_known) --
          der angezeigte Wert faellt also nie und springt auch nicht hoch
          (verlorene Sessions sind ohnehin nicht rekonstruierbar).
        - VERGIFTETE Baseline: liegt savings_home_kwh_start (bzw. _cost_)
          ueber der Summe aller sichtbaren Sessions, ist das bei gesundem
          Betrieb unmoeglich -- Ursache war ein Start-Rennen, bei dem
          _home_kwh() vor dem ersten Sessions-Abruf auf evccs STANDORTWEITE
          Lifetime-Statistik zurueckfiel (Issue #2/#5) und diese als Start-
          und Hoechstwert festschrieb, den die echte Summe nie erreicht ->
          "seit Einrichtung" blieb dauerhaft 0. Reparatur: Start so setzen,
          dass "seit Einrichtung" die Sessions ab Einrichtungsdatum des
          Config-Entries summiert, last_known verwerfen, im Event-Log
          vermerken."""
        veh = self._evcc_vehicle_key()
        wm_store = self.data.setdefault("home_session_watermark", {})
        # Eigene Erstlauf-Markierung statt "kein Wasserzeichen": ohne explizit
        # konfigurierten Fahrzeugnamen kann der erste Sessions-Abruf VOR dem
        # evcc-State fertig sein (Fahrzeugschluessel noch None) -- die
        # Wasserzeichen aller Fahrzeuge waeren dann schon gesetzt, die
        # Migration/Baseline-Reparatur fuer dieses Fahrzeug liefe nie.
        seeded = self.data.setdefault("home_acc_seeded", [])
        first_run = bool(veh) and veh not in seeded
        result = accumulate_sessions_ledger(
            sessions,
            wm_store,
            self.data.get("home_kwh_accumulated") or {},
            self.data.get("home_cost_accumulated") or {},
            self.data.get("home_session_ledger") or {},
            seed=not self.data.get("home_session_ledger_seeded"),
        )
        wm, kwh_acc, cost_acc = result["watermarks"], result["kwh"], result["cost"]
        self.data["home_session_ledger"] = result["ledger"]
        self.data["home_session_ledger_seeded"] = True
        retro_items = [item for item in result.get("nachgebucht_posten") or [] if item[0] == veh]
        if retro_items:
            # Periodengerecht: gehoert die nachgebuchte Session in eine fruehere
            # Periode, bleibt der Wert der laufenden Periode unveraendert.
            starts = {name: dt.timestamp() for name, dt in self._period_start_datetimes().items()}
            keys = self._period_keys()
            for periods_key, field, index in (("kwh_periods", "kwh", 2), ("cost_periods", "cost", 3)):
                self.data[periods_key] = shift_period_baselines_for_retro(
                    self.data.get(periods_key) or {}, keys, starts, retro_items, veh, field, index
                )
        if result["nachgebucht"]:
            # Session nachtraeglich einem Fahrzeug zugeordnet oder mit geaenderter
            # Energie/Kosten in evccs Log (Issue #126): Differenz wurde nachgebucht.
            self._log_event(
                "home_sessions_nachgebucht",
                f"Heimladen: {result['nachgebucht']} evcc-Session(s) nachgebucht "
                f"({result['nachgebucht_kwh']} kWh, {result['nachgebucht_kosten']} Kosten)",
            )
        if first_run:
            wm.setdefault(veh, 0.0)
            visible_kwh, visible_cost = session_totals_since(sessions, veh, None)
            created_at = getattr(self.entry, "created_at", None)
            since_ts = created_at.timestamp() if created_at is not None else None
            since_kwh, since_cost = session_totals_since(sessions, veh, since_ts)
            for acc, visible, since, start_key, last_key, label in (
                (kwh_acc, visible_kwh, since_kwh, "savings_home_kwh_start", "home_kwh_last_known", "kWh"),
                (cost_acc, visible_cost, since_cost, "savings_home_cost_start", "home_cost_last_known", "Kosten"),
            ):
                start = self.data.get(start_key)
                last_known = self.data.get(last_key)
                if isinstance(start, (int, float)) and start > visible + 0.01:
                    self.data[start_key] = round(max(0.0, visible - since), 2)
                    self.data[last_key] = None
                    self._log_event(
                        "home_baseline_repariert",
                        f"Heimladen-{label}: Startwert {start} lag ueber der evcc-Session-Summe "
                        f"{round(visible, 2)} (Start-Rennen/Lifetime-Statistik) -- neu gesetzt, "
                        f"seit Einrichtung nun {round(since, 2)}",
                    )
                elif isinstance(last_known, (int, float)):
                    acc[veh] = max(acc.get(veh, 0.0), float(last_known))
                acc.setdefault(veh, 0.0)
        if first_run and veh not in seeded:
            seeded.append(veh)
        self.data["home_session_watermark"] = wm
        self.data["home_kwh_accumulated"] = kwh_acc
        self.data["home_cost_accumulated"] = cost_acc
        self._evcc_open_sums = open_session_sums(sessions, wm)

    @staticmethod
    def _period_start_datetimes() -> dict:
        """Beginn der laufenden Perioden (Tag/Woche/Monat/Jahr), lokale Zeit."""
        midnight = dt_util.now().replace(hour=0, minute=0, second=0, microsecond=0)
        return {
            "day": midnight,
            "week": midnight - timedelta(days=midnight.weekday()),
            "month": midnight.replace(day=1),
            "year": midnight.replace(month=1, day=1),
        }

    def _home_period_catchup_plan(self, sessions: list, veh: Optional[str]) -> list:
        """Vorschau/Grundlage der periodengerechten Korrektur (siehe
        engine.plan_home_period_catchup()): je laufender Periode, was ihr Wert
        mindestens zu niedrig ist. Periodenwert = aktueller Gesamtstand minus
        Baseline; Perioden mit veraltetem Schluessel (Rollover steht aus) oder
        ohne Eintrag bleiben aussen vor."""
        if not veh or self._home_kwh_since_setup() is None:
            # Gesamtstand noch nicht bekannt (erster Sessions-Abruf steht aus):
            # keine Periodenwerte raten.
            return []
        starts = self._period_start_datetimes()
        keys = self._period_keys()
        kwh_now = self._ev_kwh_nonexternal_total_since_setup()
        cost_now = self._ev_cost_nonexternal_total_since_setup()
        kwh_periods = self.data.get("kwh_periods") or {}
        cost_periods = self.data.get("cost_periods") or {}
        values = {}
        for name in starts:
            k, c = kwh_periods.get(name), cost_periods.get(name)
            if isinstance(k, dict) and isinstance(c, dict) and k.get("key") == keys[name] and c.get("key") == keys[name]:
                values[name] = {"kwh": kwh_now - float(k.get("kwh", 0.0)), "kosten": cost_now - float(c.get("cost", 0.0))}
        return plan_home_period_catchup(
            sessions, veh, {name: dt.timestamp() for name, dt in starts.items()}, values
        )

    async def async_reconcile_home_sessions(self, apply: bool = False) -> dict:
        """Abgleich der Heimladen-Summen mit evccs Ladelogbuch (Issue #126,
        Dienst reconcile_home_sessions). Standard: nur VORSCHAU, es wird nichts
        geaendert. Holt evccs Sessions frisch, bucht zuerst ueber das Session-
        Verzeichnis alles nach, was darueber sauber nachzubuchen ist, und
        vergleicht dann je Fahrzeug die Log-Summe mit der Laufsumme (siehe
        engine.plan_home_sessions_reconciliation(): nur Mindest-Korrektur, die
        Laufsumme wird nie gesenkt) UND je laufender Periode (Tag/Woche/Monat/
        Jahr) den Periodenwert mit den Sessions, die in der Periode begonnen
        haben (engine.plan_home_period_catchup(), ebenfalls nur eine Untergrenze).

        `apply=True` fuer das Fahrzeug DIESES Eintrags: (1) die Differenz kommt
        auf die Laufsumme (kWh und Kosten), "seit Einrichtung" steigt; (2) die
        Perioden-Baselines werden zunaechst um dieselbe Differenz geschoben (die
        Korrektur ist nicht Ladung von heute) und dann um die je Periode
        belegbare Menge wieder zurueckgenommen, sodass Monat/Jahr usw. die
        Sessions enthalten, die in ihnen begonnen haben. Der Periodenteil laeuft
        auch ohne Differenz der Laufsumme -- so laesst sich ein frueherer Abgleich
        (Beta 2, der die Korrektur aus allen Perioden herausgerechnet hat)
        nachziehen, ohne die Gesamtsummen erneut zu erhoehen. Der Stand vor dem
        Abgleich bleibt in "home_totals_vor_abgleich" gesichert. Ohne evcc, ohne
        erfolgreichen Sessions-Abruf oder ohne Session mit Fahrzeug passiert nichts."""
        if self._evcc_client is None:
            return {"applied": False, "grund": "evcc ist nicht konfiguriert", "fahrzeuge": [], "perioden": []}
        sessions = await self._evcc_client.async_get_sessions()
        if self._evcc_client.last_sessions_ok is False or not sessions:
            return {
                "applied": False, "grund": "evccs Ladelogbuch konnte nicht gelesen werden",
                "fahrzeuge": [], "perioden": [],
            }
        # Neu zugeordnete/geaenderte Sessions laufen zuerst durch das Verzeichnis.
        self._accumulate_home_sessions(sessions)
        veh = self._evcc_vehicle_key()
        plan = plan_home_sessions_reconciliation(
            sessions, self.data.get("home_kwh_accumulated"), self.data.get("home_cost_accumulated")
        )
        for row in plan:
            row["dieser_eintrag"] = row["fahrzeug"] == veh
        mine = next((row for row in plan if row["dieser_eintrag"]), None)
        catchup = self._home_period_catchup_plan(sessions, veh) if mine is not None else []
        catchup_fix = [
            row for row in catchup if row["differenz_kwh"] > HOME_RECONCILE_MIN_KWH or row["differenz_kosten"] >= 0.01
        ]
        result: dict = {"applied": False, "fahrzeuge": plan, "fahrzeug": veh, "perioden": catchup}
        totals_fix = mine is not None and mine["korrigierbar"]
        if not apply or not (totals_fix or catchup_fix):
            if apply:
                result["grund"] = "nichts zu korrigieren"
            return result
        d_kwh = mine["differenz_kwh"] if totals_fix else 0.0
        d_cost = mine["differenz_kosten"] if totals_fix else 0.0
        self.data["home_totals_vor_abgleich"] = {
            "ts": dt_util.utcnow().timestamp(), "fahrzeug": veh,
            "kwh": mine["gebucht_kwh"], "kosten": mine["gebucht_kosten"],
            "delta_kwh": d_kwh, "delta_kosten": d_cost,
            "perioden": {r["periode"]: [r["differenz_kwh"], r["differenz_kosten"]] for r in catchup_fix},
        }
        if totals_fix:
            self.data["home_kwh_accumulated"] = {
                **(self.data.get("home_kwh_accumulated") or {}),
                veh: round(float((self.data.get("home_kwh_accumulated") or {}).get(veh, 0.0)) + d_kwh, 4),
            }
            self.data["home_cost_accumulated"] = {
                **(self.data.get("home_cost_accumulated") or {}),
                veh: round(float((self.data.get("home_cost_accumulated") or {}).get(veh, 0.0)) + d_cost, 4),
            }
        by_period = {r["periode"]: r for r in catchup_fix}
        for periods_key, field, delta, diff_key in (
            ("kwh_periods", "kwh", d_kwh, "differenz_kwh"),
            ("cost_periods", "cost", d_cost, "differenz_kosten"),
        ):
            periods = self.data.get(periods_key) or {}
            fixed = {}
            for name, entry in periods.items():
                if isinstance(entry, dict):
                    shift = delta - (by_period[name][diff_key] if name in by_period else 0.0)
                    entry = {**entry, field: round(max(0.0, float(entry.get(field, 0.0)) + shift), 4)}
                fixed[name] = entry
            self.data[periods_key] = fixed
        self._update_kwh_periods()
        self._update_cost_periods()
        teile = ", ".join(f"{r['periode']} +{r['differenz_kwh']} kWh" for r in catchup_fix) or "keine"
        self._log_event(
            "home_sessions_abgeglichen",
            f"Heimladen: mit evccs Ladelogbuch abgeglichen, Laufsumme +{d_kwh} kWh, +{d_cost} Kosten; "
            f"Perioden: {teile}; alter Stand in home_totals_vor_abgleich gesichert",
        )
        result["applied"] = True
        self.async_set_updated_data(self.data)
        self._save_soon()
        return result

    async def _refresh_evcc_sessions(self, _now=None) -> None:
        """evccs Ladelogbuch neu holen und je Fahrzeug aufsummieren (siehe
        engine.aggregate_sessions_by_vehicle()) -- _home_kwh()/_home_cost()
        lesen nur noch synchron aus self._evcc_session_sums. Periodisch
        (alle _EVCC_SESSIONS_CACHE_S) UND sofort nach Ende einer
        Heim-Session (siehe _set_home()).

        Stoesst danach _update_kwh_periods()/_update_cost_periods() erneut
        an (Produktionsvorfall 2026-09-29, siehe _home_kwh()-Docstring):
        async_setup() seedet diese Perioden-Baselines zwar bereits einmalig
        beim Start, aber SYNCHRON, bevor der erste _refresh_evcc_sessions()-
        Task (siehe async_setup() weiter unten) ueberhaupt fertig ist --
        self._evcc_session_sums ist zu diesem fruehen Zeitpunkt also noch
        leer. Ohne diesen erneuten Anstoss haette die dortige Selbstheilung
        (siehe _discard_impossible_period_baselines()) beim Start noch
        nichts zum Heilen, weil _ev_kwh_total_since_setup() dort faelschlich
        noch den ALTEN (durch evccs Sessions-Logbuch-Schrumpfung
        verfaelschten) Stand sieht -- erst hier, sobald echte evcc-Daten
        vorliegen, wird der tatsaechliche Bruch erkannt und die betroffene
        Periode (still, ohne "prev") neu kalibriert.

        Der Neu-Anstoss unterbleibt bewusst, wenn `sessions` leer
        zurueckkommt: evcc_client.py::async_get_sessions() gibt bei einem
        Netzwerkfehler/Timeout ebenfalls `[]` zurueck (nicht unterscheidbar
        von "evcc hat wirklich keine einzige Session") -- ein transienter
        Ausfall wuerde sonst self._evcc_session_sums kurzzeitig leeren und
        die gerade erst eingefuehrte Selbstheilung faelschlich auf eine in
        Wahrheit intakte Baseline anwenden."""
        if self._evcc_client is None:
            return
        sessions = await self._evcc_client.async_get_sessions()
        # Nur bei erfolgreichem Abruf als "geladen" markieren -- bei einem Fehler
        # liefert der Client ebenfalls [], und _home_kwh() wuerde sonst auf die
        # Rueckfallstufen 2/3 ausweichen (siehe _evcc_home_pending()).
        if self._evcc_client.last_sessions_ok is not False:
            self._evcc_sessions_loaded = True
        self._evcc_session_sums = aggregate_sessions_by_vehicle(sessions)
        if sessions:
            self._accumulate_home_sessions(sessions)
            if self._evcc_client.last_sessions_ok is not False:
                self._repair_home_sessions_duplicates(sessions)
            self._update_kwh_periods()
            self._update_cost_periods()
            self.async_set_updated_data(self.data)
            self._save_soon()

    def _current_loadpoint(self) -> Optional[dict]:
        """Der fuer dieses Fahrzeug zustaendige evcc-Loadpoint aus dem
        zuletzt gepollten /api/state (siehe _refresh_evcc_state()) -- per
        CONF_EVCC_LOADPOINT_TITLE gewaehlt, falls evcc mehr als einen hat
        (siehe config_flow.py::async_step_evcc_loadpoint()), sonst der
        einzige. None ohne evcc-Client oder ohne konfigurierte Loadpoints."""
        if self._evcc_state is None:
            return None
        loadpoints = self._evcc_state.get("loadpoints") or []
        if not loadpoints:
            return None
        title = self._opt(CONF_EVCC_LOADPOINT_TITLE)
        if title:
            for lp in loadpoints:
                if lp.get("title") == title:
                    return lp
            return None
        return loadpoints[0]

    def _evcc_session_value(self, json_key: str) -> Optional[float]:
        """Einzelnen Live-Wert der aktuellen evcc-Session lesen
        (json_key z.B. "sessionEnergy"/"sessionSolarPercentage"/
        "sessionPrice", siehe evcc's Loadpoint-Schema). None ohne
        identifizierten Loadpoint oder ohne gueltigen Wert (kein Fehler --
        das Feld wird dann in _set_home() einfach weggelassen)."""
        loadpoint = self._current_loadpoint()
        if loadpoint is None:
            return None
        value = loadpoint.get(json_key)
        if not isinstance(value, (int, float)):
            return None
        return float(value)

    async def async_get_evcc_sessions(self) -> list:
        """evccs komplettes Ladelogbuch, direkt vom Addon geholt -- fuer das
        Panel-Websocket-Kommando ev_assistant/evcc_sessions (siehe
        websocket_api.py). Ungecacht (nur bei Panel-Tab-Oeffnen aufgerufen),
        anders als _refresh_evcc_sessions() fuers periodische Aggregat in
        self._evcc_session_sums."""
        if self._evcc_client is None:
            # Ohne evcc (Methode generisch) gibt es kein Ladelogbuch: die eigenen
            # Heim-Sessions in evccs Form liefern, sonst fehlt das Heimladen in
            # "Laden & Kosten" (Issue #127).
            return home_sessions_as_evcc_sessions(self.data.get("home_sessions"))
        return await self._evcc_client.async_get_sessions()

    def evcc_live_attrs(self) -> dict:
        """Live-evcc-Werte fuers Panel (Uebersicht-Tab), gesammelt aus dem
        zuletzt gepollten /api/state (siehe _refresh_evcc_state()) --
        ersetzt die fruehere Entity-fuer-Entity-Zuordnung ueber evcc_intg
        (das Panel-JS liest diese Felder direkt aus den Attributen der
        HomeKwhSensor-Entity statt aus separaten evcc_intg-Entities, siehe
        sensor.py::HomeKwhSensor). Leeres Dict ohne evcc-Client oder ohne
        bereits vorliegenden State."""
        if self._evcc_state is None:
            return {}
        site = self._evcc_state
        loadpoint = self._current_loadpoint() or {}
        statistics = (site.get("statistics") or {}).get("total") or {}
        return {
            # evcc liefert chargePower in WATT -- das Panel erwartet kW (Anzeige
            # und isCharging-Schwelle "> 0.05"), siehe engine.watt_to_kw().
            "charge_power": watt_to_kw(loadpoint.get("chargePower")),
            "charging": loadpoint.get("charging"),
            # "connected" ist eine ANDERE Frage als "charging": ein Fahrzeug
            # kann angesteckt UND verbunden sein, ohne gerade Leistung zu
            # ziehen (z.B. Modus "off"/pausiert, oder Ziel-SoC bereits
            # erreicht) -- fuers Panel (Uebersicht-Beta) die Grundlage fuer
            # die 3-Stufen-Unterscheidung Laedt/Verbunden/Nicht verbunden.
            "connected": loadpoint.get("connected"),
            # normalize_evcc_mode(): seit evcc 0.316.0 meldet der Loadpoint
            # "smart" statt "pv"/"minpv" plus ein separates "alwaysCharge"-
            # Feld (siehe dortigen Docstring) -- zurueckuebersetzt, damit die
            # Panel-Anzeige (MODE_LABEL/_evccModeLabel()) unveraendert
            # pv/minpv/now/off erwartet.
            "mode": normalize_evcc_mode(loadpoint.get("mode"), loadpoint.get("alwaysCharge")),
            "phases_active": loadpoint.get("phasesActive"),
            "vehicle_soc": loadpoint.get("vehicleSoc"),
            # "effectiveLimitSoc"/"effectiveMinSoc" statt der rohen
            # "limitSoc"/"minSoc"-Felder: evcc kann Min-/Ziel-SoC je nach
            # Version entweder auf Loadpoint- ODER Fahrzeug-Ebene fuehren
            # (siehe evcc_client.py::async_probe_scope()) -- bei
            # Fahrzeug-Scope bleibt das rohe Loadpoint-Feld auf 0/unbelegt
            # stehen, waehrend "effective*" von evcc SELBST bereits den
            # tatsaechlich wirksamen Wert unabhaengig vom Scope aufloest.
            # Fallback auf das rohe Feld nur fuer aeltere evcc-Versionen
            # ohne "effective*"-Felder.
            "min_soc": loadpoint.get("effectiveMinSoc", loadpoint.get("minSoc")),
            "limit_soc": loadpoint.get("effectiveLimitSoc", loadpoint.get("limitSoc")),
            "session_energy": wh_to_kwh(loadpoint.get("sessionEnergy")),
            "session_price": loadpoint.get("sessionPrice"),
            "session_solar_pct": loadpoint.get("sessionSolarPercentage"),
            "charge_duration": loadpoint.get("chargeDuration"),
            "tariff_grid": site.get("tariffGrid"),
            "tariff_feedin": site.get("tariffFeedIn"),
            "pv_power": site.get("pvPower"),
            # gridPower/batteryPower waren in aelteren evcc-Versionen flache
            # Top-Level-Felder, evcc >= 0.313 hat sie unter grid.power/
            # battery.power verschachtelt -- beide Formen abdecken, flach
            # zuerst versuchen (evcc_intg-Kompatibilitaet), sonst verschachtelt.
            "grid_power": site.get("gridPower", (site.get("grid") or {}).get("power")),
            "battery_power": site.get("batteryPower", (site.get("battery") or {}).get("power")),
            "stat_total_kwh": statistics.get("chargedKWh"),
            "stat_solar_pct": statistics.get("solarPercentage"),
            "stat_avg_price": statistics.get("avgPrice"),
            # Fuer die Live-Erreichbarkeits-Voranzeige im Ladeplan-Popup
            # (Nutzerwunsch 2026-09-23: "nachdem ich zeit und ziel soc
            # eingestellt habe sollte ueber dem slider direkt die auswertung
            # erscheinen ob die ladung so moeglich ist") -- das Panel-JS
            # rechnet dieselbe Formel wie _evcc_charge_plan_feedback_text()
            # click-fuer-click nach, ohne dafuer erst absenden zu muessen.
            "max_charge_power_kw": self._evcc_max_charge_power_kw(),
        }

    def home_generic_live_attrs(self) -> dict:
        """Live-Ladestatus fuers Panel (Uebersicht-Beta, Wallbox-Karte) im
        generischen (nicht-evcc) Heimladen-Pfad -- Pendant zu
        evcc_live_attrs(), aber bewusst nur der Ladestatus selbst (kein
        Modus/Tarife/PV-Site-Werte, die gibt es ohne evcc-Anbindung
        schlicht nicht). Nutzt ausschliesslich ohnehin schon getrackte
        interne Zustaende (self._home/self._home_power_raw/self._power/
        self._plugged_in/self._home_session_start_ts aus _set_home()/
        _set_power()/_wire_plug()) -- keine neue Signalquelle, kein
        zusaetzliches Polling.
        Leeres Dict mit konfiguriertem CONF_EVCC_HOST (dann liefert
        stattdessen evcc_live_attrs(), die beiden schliessen sich also
        gegenseitig aus) oder ohne konfigurierten CONF_HOME_ENTITY (dann
        gibt es ueberhaupt kein Heimlade-Signal, an dem sich irgendetwas
        festmachen liesse).

        Optionale wallbox_connected_entity/wallbox_charging_entity (siehe
        _wire_wallbox_status_entities()) haben Vorrang vor der sonst aus
        home_entity/plug_entity abgeleiteten Heuristik, falls konfiguriert
        und aktuell nicht unavailable/unknown -- betrifft NUR die beiden
        Statuswerte hier, nicht die Session-/Kalibrierungs-Erkennung selbst
        (die bleibt unveraendert an home_entity gebunden)."""
        if self._opt(CONF_EVCC_HOST) or not self._opt(CONF_HOME_ENTITY):
            return {}
        duration = (
            time.time() - self._home_session_start_ts
            if self._home and self._home_session_start_ts is not None
            else None
        )
        charging = self._wallbox_charging_override if self._wallbox_charging_override is not None else self._home
        # Ohne konfigurierten wallbox_connected_entity/plug_entity gibt es
        # kein eigenstaendiges "angesteckt, laedt aber gerade nicht"-Signal
        # -- "connected" faellt dann auf "charging" zurueck (2 statt 3
        # Panel-Zustaende, siehe Panel-JS _updateBetaWallbox()).
        if self._wallbox_connected_override is not None:
            connected = self._wallbox_connected_override
        elif self._plugged_in is not None:
            connected = self._plugged_in
        else:
            connected = self._home
        # home_entity selbst (die Wallbox-Leistung, siehe _set_home()) hat
        # Vorrang -- das ist die eigentliche Wallbox-Leistungsmessung. Nur
        # falls dort kein numerischer Wert vorliegt (rein textueller/
        # Boolean-Statuswert, kein Leistungssensor), Fallback auf power_
        # entity (FAHRZEUG-seitige Ladeleistung, eigentlich fuer Fremd-
        # ladungs-Schaetzungen gedacht, siehe const.py) als besser-als-
        # nichts-Ersatz. Bugreport 2026-09-28: "zeigt keine ladeleistung" --
        # vorher wurde ausschliesslich self._power (power_entity) gezeigt,
        # das bei einem reinen Heimlade-Setup ohne Fremdladungs-Schaetzung
        # typischerweise gar nicht konfiguriert ist.
        charge_power = self._home_power_raw if self._home_power_raw is not None else self._power
        return {
            "charging": charging,
            "connected": connected,
            "charge_power": charge_power,
            "charge_duration": duration,
        }

    def _evcc_realtime_pv_surplus_w(self) -> Optional[float]:
        """Aktueller PV-Ueberschuss in Watt fuer engine.apply_realtime_pv_
        override() (siehe _evcc_mode_targets()) -- aus dem ohnehin gepollten
        evcc-Site-State (_refresh_evcc_state()), keine neue Datenquelle.
        Bewusst NUR aus gridPower abgeleitet (site.get("gridPower", ...),
        positiv=Import, negativ=Export -- siehe evcc_live_attrs()-Kommentar),
        NICHT zusaetzlich um batteryPower bereinigt: ein Hausspeicher, der
        gerade PV laedt, "verbraucht" den Ueberschuss bereits sinnvoll
        (Zellbalancing/Autarkie) -- das ist NICHT dasselbe wie ein
        Ueberschuss, der ungenutzt ins Netz eingespeist wird (siehe
        engine.apply_realtime_pv_override()-Docstring), und soll die
        Wallbox nicht gegen die separate Speicherschutz-Priorisierung
        hochstufen. -grid_power < 0 (Netzbezug) liefert also automatisch
        einen negativen "Ueberschuss" -> apply_realtime_pv_override()
        greift dann ohnehin nicht (pv_surplus_w <= 0). None ohne
        bereits vorliegenden evcc-State oder ohne numerischen Wert."""
        if self._evcc_state is None:
            return None
        site = self._evcc_state
        grid_power = site.get("gridPower", (site.get("grid") or {}).get("power"))
        if not isinstance(grid_power, (int, float)):
            return None
        return -float(grid_power)

    def _evcc_pv_power_w(self) -> Optional[float]:
        """Echte PV-Erzeugung (evcc pvPower) in W; None = Schluessel fehlt
        oder nicht numerisch (z.B. kein PV-Zaehler), 0 = gemessen 0 W."""
        value = self._evcc_state.get("pvPower") if self._evcc_state is not None else None
        return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else None

    def _evcc_max_charge_power_kw(self) -> Optional[float]:
        """Maximale ERREICHBARE Ladeleistung des aktuellen Loadpoints in kW
        -- fuer die Erreichbarkeits-Plausibilitaetspruefung in async_set_
        evcc_charge_plan() (siehe engine.max_achievable_target_soc()). Aus
        evccs live "effectiveMaxCurrent" (faellt auf die rohe "maxCurrent"
        zurueck, identisches Muster wie bei min/limitSoc) mal 230V (gleiche
        Spannungsannahme wie DEFAULT_WALLBOX_MIN_POWER_W) mal der Phasenzahl.

        Phasenzahl bewusst NICHT "phasesActive" (Produktionsvorfall
        2026-09-22: das ist der aktuelle MOMENTAN-Wert, der z.B. 1 zeigt,
        einfach weil gerade nicht geladen wird -- fuer eine VORWAERTS-
        gerichtete Erreichbarkeitspruefung ("was ist BIS ZUR ZIELZEIT
        maximal moeglich") waere das eine unbegruendete Unterschaetzung).
        Stattdessen: "phasesConfigured" (>0), wenn die Installation fest auf
        eine bestimmte Phasenzahl eingestellt ist -- das ist eine echte
        Hardware-/Konfigurationsgrenze. Sonst, wenn der Lader laut
        "chargerSinglePhase" ohnehin nur einphasig kann, 1 Phase. Sonst
        (1p3p-faehiger Lader ohne feste Konfiguration, wie bei uns: "auto")
        3 Phasen als Best-Case annehmen -- die Wallbox KANN sie nutzen, auch
        wenn gerade (mangels aktiver Ladung) nur 1 aktiv ist. None ohne
        Loadpoint oder ohne numerischen Strom-Wert."""
        loadpoint = self._current_loadpoint()
        if loadpoint is None:
            return None
        max_current = loadpoint.get("effectiveMaxCurrent", loadpoint.get("maxCurrent"))
        if not isinstance(max_current, (int, float)):
            return None
        phases_configured = loadpoint.get("phasesConfigured")
        if isinstance(phases_configured, (int, float)) and phases_configured > 0:
            phases = phases_configured
        elif loadpoint.get("chargerSinglePhase"):
            phases = 1
        else:
            phases = 3
        return round(max_current * phases * 230.0 / 1000.0, 3)

    def _wire_home_tick_sources(self) -> None:
        """PV-Erzeugung + Hausverbrauch + Speicherladung reaktiv verdrahten,
        ausschliesslich fuer die tick-basierte Solaranteil-/Kosten-
        Schaetzung generischer (nicht-evcc) Heim-Ladesessions (siehe
        _process_home_tick()). Kein Template-Override noetig (anders als
        die per _wire() verdrahteten Felder) -- eigene, einfachere Methode
        statt der generischen _wire()-Maschinerie. wallbox_energy_entity
        ist bereits per _wire() verdrahtet (_set_wallbox_energy()) -- dort
        wird derselbe Tick zusaetzlich ausgeloest.

        battery_charge_entity ist rein additiv-optional (analog
        _house_combined_reading_kwh()) -- ohne sie zaehlt nur der
        Hausverbrauch, mit ihr wird ihr Delta zusaetzlich zum "haus_delta"
        addiert (ein ladender Hausspeicher konkurriert genauso um den PV-
        Ueberschuss wie das Auto)."""
        pv_id = self._opt(CONF_PV_GENERATION_ENTITY)
        if pv_id:
            @callback
            def _on_pv_state(event) -> None:
                new = event.data.get("new_state")
                if new is None or new.state in _INVALID:
                    return
                self._set_pv_generation(new.state)

            self._unsub.append(async_track_state_change_event(self.hass, [pv_id], _on_pv_state))
            state = self.hass.states.get(pv_id)
            if state is not None and state.state not in _INVALID:
                self._set_pv_generation(state.state)

        home_id = self._opt(CONF_HOME_CONSUMPTION_ENTITY)
        if home_id:
            @callback
            def _on_home_consumption_state(event) -> None:
                new = event.data.get("new_state")
                if new is None or new.state in _INVALID:
                    return
                self._set_home_consumption_live(new.state)

            self._unsub.append(async_track_state_change_event(self.hass, [home_id], _on_home_consumption_state))
            state = self.hass.states.get(home_id)
            if state is not None and state.state not in _INVALID:
                self._set_home_consumption_live(state.state)

        battery_id = self._opt(CONF_BATTERY_CHARGE_ENTITY)
        if battery_id:
            @callback
            def _on_battery_charge_state(event) -> None:
                new = event.data.get("new_state")
                if new is None or new.state in _INVALID:
                    return
                self._set_battery_charge_live(new.state)

            self._unsub.append(async_track_state_change_event(self.hass, [battery_id], _on_battery_charge_state))
            state = self.hass.states.get(battery_id)
            if state is not None and state.state not in _INVALID:
                self._set_battery_charge_live(state.state)

    def _wire_wallbox_status_entities(self) -> None:
        """Optionale eigene Status-Sensoren der Wallbox selbst (Nutzerwunsch
        2026-09-28: "im schritt wallbox, sensoren auswaehlbar machen die den
        status zeigen") -- ersetzen, falls konfiguriert, in
        home_generic_live_attrs() die sonst aus home_entity/plug_entity
        abgeleitete Heuristik. Anders als die uebrigen reaktiven Felder hier
        bewusst MIT explizitem async_set_updated_data()-Aufruf je Aenderung
        (siehe _set_wallbox_connected_override()/_set_wallbox_charging_
        override()) -- ein Wechsel dieser Sensoren faellt sonst nicht
        zwangslaeufig mit einem anderen, bereits live-ausloesenden Signal
        zusammen, die Wallbox-Karte soll aber zuverlaessig sofort reagieren."""
        connected_id = self._opt(CONF_WALLBOX_CONNECTED_ENTITY)
        if connected_id:
            @callback
            def _on_connected_state(event) -> None:
                new = event.data.get("new_state")
                self._set_wallbox_connected_override(new.state if new is not None else None)

            self._unsub.append(async_track_state_change_event(self.hass, [connected_id], _on_connected_state))
            state = self.hass.states.get(connected_id)
            self._set_wallbox_connected_override(state.state if state is not None else None)

        charging_id = self._opt(CONF_WALLBOX_CHARGING_ENTITY)
        if charging_id:
            @callback
            def _on_charging_state(event) -> None:
                new = event.data.get("new_state")
                self._set_wallbox_charging_override(new.state if new is not None else None)

            self._unsub.append(async_track_state_change_event(self.hass, [charging_id], _on_charging_state))
            state = self.hass.states.get(charging_id)
            self._set_wallbox_charging_override(state.state if state is not None else None)

    @callback
    def _set_wallbox_connected_override(self, raw: Optional[str]) -> None:
        self._wallbox_connected_override = {"on": True, "off": False}.get(raw)
        self.async_set_updated_data(self.data)

    @callback
    def _set_wallbox_charging_override(self, raw: Optional[str]) -> None:
        self._wallbox_charging_override = {"on": True, "off": False}.get(raw)
        self.async_set_updated_data(self.data)

    @callback
    def _set_pv_generation(self, raw) -> None:
        try:
            self._pv_generation = float(raw)
        except (ValueError, TypeError):
            return
        self._process_home_tick()

    @callback
    def _set_home_consumption_live(self, raw) -> None:
        try:
            self._home_consumption_live_raw = float(raw)
        except (ValueError, TypeError):
            return
        self._process_home_tick()

    @callback
    def _set_battery_charge_live(self, raw) -> None:
        try:
            self._battery_charge_live_raw = float(raw)
        except (ValueError, TypeError):
            return
        self._process_home_tick()

    def _wire_home_price(self) -> None:
        """Heimstrompreis: optionale Live-Entitaet (z.B. ein dynamischer
        Tarif-Sensor), hat Vorrang vor dem festen Konfigurationswert (siehe
        _home_price())."""
        entity_id = self._opt(CONF_HOME_PRICE_ENTITY)
        if not entity_id:
            return

        @callback
        def _on_state(event) -> None:
            new = event.data.get("new_state")
            if new is None or new.state in _INVALID:
                return
            self._set_home_price(new.state)

        self._unsub.append(async_track_state_change_event(self.hass, [entity_id], _on_state))
        state = self.hass.states.get(entity_id)
        if state is not None and state.state not in _INVALID:
            self._set_home_price(state.state)

    def _wire_verbrenner_price(self) -> None:
        """Kraftstoffpreis: optionale Live-Entitaet (z.B. Tankstellenpreis-
        Sensor), hat Vorrang vor dem festen Konfigurationswert (siehe
        savings())."""
        entity_id = self._opt(CONF_VERBRENNER_PRICE_ENTITY)
        if not entity_id:
            return

        @callback
        def _on_state(event) -> None:
            new = event.data.get("new_state")
            if new is None or new.state in _INVALID:
                return
            self._set_verbrenner_price(new.state)

        self._unsub.append(async_track_state_change_event(self.hass, [entity_id], _on_state))
        state = self.hass.states.get(entity_id)
        if state is not None and state.state not in _INVALID:
            self._set_verbrenner_price(state.state)

    def _wire_tankerkoenig_price(self) -> None:
        """Kraftstoffpreis automatisch aus der Tankerkoenig-Integration:
        findet alle registrierten, nicht deaktivierten Preis-Sensoren der
        gewaehlten Kraftstoffsorte (ueber alle konfigurierten
        tankerkoenig-Config-Entries hinweg -- mehrere Tankstellen im Umkreis
        sind der Normalfall), ermittelt bei jeder Aenderung die guenstigste
        aktuell GEOEFFNETE Station (binary_sensor ..._status, device_class
        "door": "on" = offen) und speist das Ergebnis in _set_verbrenner_price()
        ein -- inklusive der dort bereits vorhandenen km-gewichteten
        Durchschnittsbildung (siehe _verbrenner_price_average()). Sind alle bekannten
        Stationen geschlossen, wird trotzdem der guenstigste (wenn auch
        veraltete) Preis verwendet, statt ganz auszufallen.

        Start-Reihenfolge: Beim HA-Start haben die Tankerkoenig-Sensoren
        oft noch keinen State (oder tauchen erst spaeter in der Registry auf,
        z.B. Erstinstallation / Tankerkoenig erst nach EV Assistant
        eingerichtet). Deshalb (1) startet hier eine Karenzzeit
        (TANKERKOENIG_GRACE_S), vor deren Ablauf KEINE "nicht verfuegbar"-
        Meldung ausgeloest wird, und (2) wird bei leerer Sensor-Liste nicht
        aufgegeben, sondern auf neue Registry-Eintraege gewartet
        (EVENT_ENTITY_REGISTRY_UPDATED, siehe _tankerkoenig_on_registry_event()).
        Nach der Karenzzeit endet das Warten, und eine noch fehlende Preis-
        Quelle wird einmalig gemeldet."""
        fuel_type = self._opt(CONF_TANKERKOENIG_FUEL_TYPE)
        if not fuel_type:
            return

        self._tankerkoenig_grace_expired = False
        self._tankerkoenig_grace_unsub = async_call_later(
            self.hass, TANKERKOENIG_GRACE_S, self._tankerkoenig_on_grace_expired
        )
        self._unsub.append(self._tankerkoenig_teardown)

        from homeassistant.helpers import entity_registry as er

        self._tankerkoenig_registry_unsub = self.hass.bus.async_listen(
            er.EVENT_ENTITY_REGISTRY_UPDATED, self._tankerkoenig_on_registry_event
        )
        self._tankerkoenig_rescan()

    def _tankerkoenig_find_price_ids(self) -> list[str]:
        fuel_type = self._opt(CONF_TANKERKOENIG_FUEL_TYPE)
        from homeassistant.helpers import entity_registry as er

        ent_reg = er.async_get(self.hass)
        price_ids: list[str] = []
        for entry in self.hass.config_entries.async_entries("tankerkoenig"):
            for e in er.async_entries_for_config_entry(ent_reg, entry.entry_id):
                if e.disabled_by:
                    continue
                if e.entity_id.startswith("sensor.") and e.entity_id.endswith(f"_{fuel_type}"):
                    price_ids.append(e.entity_id)
        return sorted(price_ids)

    def _tankerkoenig_rescan(self) -> None:
        """Sucht die Preis-Sensoren und (ver)drahtet die State-Listener neu,
        falls sich die Liste geaendert hat. Idempotent."""
        fuel_type = self._opt(CONF_TANKERKOENIG_FUEL_TYPE)
        price_ids = self._tankerkoenig_find_price_ids()
        if not price_ids:
            _LOGGER.debug(
                "ev_assistant: noch keine Tankerkoenig-Preis-Sensoren fuer Kraftstoffsorte '%s' -- warte auf Registry",
                fuel_type,
            )
            return
        if price_ids == self._tankerkoenig_price_ids:
            return
        self._tankerkoenig_price_ids = price_ids
        if self._tankerkoenig_state_unsub is not None:
            self._tankerkoenig_state_unsub()
            self._tankerkoenig_state_unsub = None

        def _status_id(price_id: str) -> str:
            station = price_id[len("sensor."):-len(f"_{fuel_type}")]
            return f"binary_sensor.{station}_status"

        status_ids = [_status_id(p) for p in price_ids]

        @callback
        def _recompute(_event=None) -> None:
            open_prices: list[float] = []
            all_prices: list[float] = []
            for price_id, stat_id in zip(price_ids, status_ids, strict=True):
                price_state = self.hass.states.get(price_id)
                if price_state is None or price_state.state in _INVALID:
                    continue
                try:
                    price = float(price_state.state)
                except (ValueError, TypeError):
                    continue
                all_prices.append(price)
                status_state = self.hass.states.get(stat_id)
                if status_state is not None and status_state.state == "on":
                    open_prices.append(price)
            chosen = min(open_prices) if open_prices else (min(all_prices) if all_prices else None)
            if chosen is not None:
                self._set_verbrenner_price(chosen)
                self._tankerkoenig_cancel_grace()
                if self._tankerkoenig_notified:
                    self._tankerkoenig_notified = False
                    self.hass.async_create_task(self._dismiss_tankerkoenig_unavailable())
            elif tankerkoenig_should_notify(False, self._tankerkoenig_notified, self._tankerkoenig_grace_expired):
                self._tankerkoenig_notified = True
                self.hass.async_create_task(self._notify_tankerkoenig_unavailable())

        self._tankerkoenig_recompute = _recompute
        self._tankerkoenig_state_unsub = async_track_state_change_event(
            self.hass, price_ids + status_ids, _recompute
        )
        _recompute()

    @callback
    def _tankerkoenig_on_registry_event(self, event) -> None:
        """Neuer Tankerkoenig-Sensor in der Entity-Registry -> erneut suchen."""
        if event.data.get("action") != "create":
            return
        fuel_type = self._opt(CONF_TANKERKOENIG_FUEL_TYPE)
        entity_id = event.data.get("entity_id", "")
        if entity_id.startswith("sensor.") and entity_id.endswith(f"_{fuel_type}"):
            self._tankerkoenig_rescan()

    @callback
    def _tankerkoenig_on_grace_expired(self, _now=None) -> None:
        """Karenzzeit vorbei: nicht mehr auf die Registry warten; fehlt noch
        immer jeder gueltige Preis, wird jetzt einmalig gemeldet."""
        self._tankerkoenig_grace_unsub = None
        self._tankerkoenig_grace_expired = True
        if self._tankerkoenig_registry_unsub is not None:
            self._tankerkoenig_registry_unsub()
            self._tankerkoenig_registry_unsub = None
        if self._tankerkoenig_recompute is not None:
            self._tankerkoenig_recompute()
        elif not self._tankerkoenig_notified:
            _LOGGER.warning(
                "ev_assistant: keine Tankerkoenig-Preis-Sensoren fuer Kraftstoffsorte '%s' gefunden",
                self._opt(CONF_TANKERKOENIG_FUEL_TYPE),
            )
            self._tankerkoenig_notified = True
            self.hass.async_create_task(self._notify_tankerkoenig_unavailable())

    def _tankerkoenig_cancel_grace(self) -> None:
        """Erster gueltiger Preis da: Karenzzeit-Timer wird nicht mehr
        gebraucht (der Registry-Listener bleibt bis zum Shutdown, um spaeter
        erscheinende weitere Stationen noch aufzunehmen)."""
        if self._tankerkoenig_grace_unsub is not None:
            self._tankerkoenig_grace_unsub()
            self._tankerkoenig_grace_unsub = None
            # Ab jetzt zaehlt ein wieder ausfallender Preis nicht mehr als
            # "Start-Rennen", sondern wird sofort gemeldet.
            self._tankerkoenig_grace_expired = True

    def _tankerkoenig_teardown(self) -> None:
        for attr in ("_tankerkoenig_grace_unsub", "_tankerkoenig_state_unsub", "_tankerkoenig_registry_unsub"):
            unsub = getattr(self, attr)
            if unsub is not None:
                try:
                    unsub()
                except Exception as err:  # noqa: BLE001
                    _LOGGER.debug("Listener %s konnte nicht abgemeldet werden: %s", attr, err)
                setattr(self, attr, None)

    def _wire_odo(self) -> None:
        """Kilometerstand: reine Anzeige-Entitaet (kein Erkennungssignal)."""
        entity_id = self._opt(CONF_ODO_ENTITY)
        if not entity_id:
            return

        @callback
        def _on_state(event) -> None:
            new = event.data.get("new_state")
            if new is None or new.state in _INVALID:
                return
            self._set_odo(new.state, new.attributes.get("unit_of_measurement"))

        self._unsub.append(async_track_state_change_event(self.hass, [entity_id], _on_state))
        state = self.hass.states.get(entity_id)
        if state is not None and state.state not in _INVALID:
            self._set_odo(state.state, state.attributes.get("unit_of_measurement"))

    def _wire_plug(self) -> None:
        """Optionaler Stecker-/Connectivity-Sensor (device_class "plug" o.ae.).
        Anders als bei _wire() wird ein unbekannter Rohwert (unavailable/
        unknown/Entitaet entfernt) hier NICHT ignoriert, sondern explizit als
        None an den SignalDebouncer gemeldet -- der haelt in diesem Fall
        ohnehin den zuletzt bestaetigten Wert (siehe engine.py), zaehlt einen
        laufenden gegenteiligen Bestaetigungsversuch aber bewusst nicht als
        Fortsetzung, falls die Entitaet zwischenzeitlich ausfaellt."""
        entity_id = self._opt(CONF_PLUG_ENTITY)
        if not entity_id or self._plug_debouncer is None:
            return

        @callback
        def _on_state(event) -> None:
            new = event.data.get("new_state")
            self._set_plug(new.state if new is not None else None)

        self._unsub.append(async_track_state_change_event(self.hass, [entity_id], _on_state))
        state = self.hass.states.get(entity_id)
        self._set_plug(state.state if state is not None else None)

    def _wire_motor(self) -> None:
        """Optionaler Motor-/Fahr-Sensor ("Ready"/Zuendung/Motorlauf) --
        ergaenzt die odometerbasierte Fahrterkennung, siehe const.py bei
        CONF_MOTOR_ENTITY. Gleiches Verhalten bei unbekanntem Rohwert wie
        _wire_plug() oben."""
        entity_id = self._opt(CONF_MOTOR_ENTITY)
        if not entity_id or self._motor_debouncer is None:
            return

        @callback
        def _on_state(event) -> None:
            new = event.data.get("new_state")
            self._set_motor(new.state if new is not None else None)

        self._unsub.append(async_track_state_change_event(self.hass, [entity_id], _on_state))
        state = self.hass.states.get(entity_id)
        self._set_motor(state.state if state is not None else None)

    def _wire_gps(self) -> None:
        """Fahrtenbuch-Ortsvorschlag: optionale person-/device_tracker-
        oder sensor-Entitaet, deren Zustand bei Fahrtbeginn/-ende als
        Start-/Ziel-Ort-VORSCHLAG gespeichert wird (siehe
        _run_trip_detection()). Bei person/device_tracker ist der Zustand
        eine Zonen-Objekt-ID (z.B. "home"); bei einer beliebigen sensor-
        Entitaet wird der Zustand direkt als Ortsname verwendet, wenn er
        keiner Zone entspricht (siehe _zone_friendly_name())."""
        entity_id = self._opt(CONF_GPS_ENTITY)
        if not entity_id:
            return

        @callback
        def _on_state(event) -> None:
            new = event.data.get("new_state")
            if new is None or new.state in _INVALID:
                return
            self._set_person_zone(new.state)

        self._unsub.append(async_track_state_change_event(self.hass, [entity_id], _on_state))
        state = self.hass.states.get(entity_id)
        if state is not None and state.state not in _INVALID:
            self._set_person_zone(state.state)

    def _wire_outside_temp(self) -> None:
        """Optionale Aussentemperatur-Entitaet fuer temperaturabhaengige
        Verbrauchs-/Reichweiten-Auswertung (siehe engine.temperature_
        bucket()/consumption_by_temp_bucket()). Der aktuelle Wert wird
        live nachgefuehrt (fuer range_estimate_km()); beim Fahrtbeginn
        wird er zusaetzlich als Start-Temperatur eingefroren (siehe
        _run_trip_detection())."""
        entity_id = self._opt(CONF_OUTSIDE_TEMP_ENTITY)
        if not entity_id:
            return

        @callback
        def _on_state(event) -> None:
            new = event.data.get("new_state")
            if new is None or new.state in _INVALID:
                return
            self._outside_temp = self._extract_temp(new)

        self._unsub.append(async_track_state_change_event(self.hass, [entity_id], _on_state))
        state = self.hass.states.get(entity_id)
        if state is not None and state.state not in _INVALID:
            self._outside_temp = self._extract_temp(state)

    @staticmethod
    def _extract_temp(state) -> Optional[float]:
        """Akzeptiert sowohl eine reine Temperatursensor-Entitaet (state
        ist direkt die Zahl) als auch eine weather.*-Entitaet (state ist
        ein Wetter-Text wie "sunny", die Temperatur steckt im Attribut
        "temperature")."""
        try:
            return float(state.state)
        except (ValueError, TypeError):
            pass
        try:
            return float(state.attributes.get("temperature"))
        except (ValueError, TypeError):
            return None

    def _wire(self, entity_key, tmpl_key, setter: Callable[[object], None]) -> None:
        entity_id = self._opt(entity_key)
        if not entity_id:
            return
        template_str = self._opt(tmpl_key, DEFAULT_TEMPLATE)

        @callback
        def _on_state(event, _setter=setter, _tmpl=template_str) -> None:
            new = event.data.get("new_state")
            if new is None or new.state in _INVALID:
                return
            _setter(self._render(_tmpl, new.state))

        self._unsub.append(async_track_state_change_event(self.hass, [entity_id], _on_state))
        state = self.hass.states.get(entity_id)
        if state is not None and state.state not in _INVALID:
            setter(self._render(template_str, state.state))

    def _render(self, template_str, value):
        if not template_str:
            return value
        return Template(template_str, self.hass).async_render(
            {"value": value}, parse_result=False
        )

    # ----- Setter (parsen + ggf. Erkennung anstossen) --------------------
    @callback
    def _set_soc(self, raw) -> None:
        try:
            self._soc = float(raw)
        except (ValueError, TypeError):
            return
        self._update_vehicle_discharge(self._soc)
        self._record_soc_sample(self._soc, dt_util.utcnow().timestamp())
        self._maybe_correct_last_trip_end_soc(self._soc, dt_util.utcnow().timestamp())
        self._maybe_mark_vollladung_erreicht(self._soc, dt_util.utcnow().timestamp())
        self.hass.async_create_task(self._run_detection(fresh=True))

    def _maybe_mark_vollladung_erreicht(self, soc: float, ts: float) -> None:
        """Schreibt den Zeitstempel der letzten erreichten Vollladung fort,
        sobald der SoC VOLLLADUNG_SOC_THRESHOLD erreicht -- unabhaengig
        davon, ob die Ladung manuell oder ueber die woechentliche Balancing-
        Steuerung (siehe _evcc_mode_targets()) zustande kam: der Tracker
        unterscheidet den Grund nicht, jede erreichte Vollladung setzt den
        Wochenzaehler gleichermassen zurueck -- eine manuelle Vollladung
        macht eine erzwungene damit ueberfluessig, genau wie gewuenscht.
        _save_soon() statt _save(): reiner Mirror-Zeitstempel wie andere
        Live-SoC-Nebenwerte (analog _update_vehicle_discharge()), kein
        kritisches Ereignis."""
        reached, self._vollladung_pending_seit_ts = vollladung_confirm(
            soc, VOLLLADUNG_SOC_THRESHOLD, self._vollladung_pending_seit_ts, ts, VOLLLADUNG_CONFIRM_SECONDS
        )
        # Nachlauf (seit 0.99.64): war die Balancing-Vollladung gerade faellig, laedt das Auto
        # nach dem Erreichen von 98 % noch bis 100 % weiter, statt dass das Ziel sofort
        # zurueckfaellt und die Ladung bei ~98 % endet. Beenden: siehe unten und
        # engine.vollladung_nachlauf_aktiv().
        nachlauf = self.data.get("vollladung_nachlauf")
        if nachlauf and not vollladung_nachlauf_aktiv(
            nachlauf, soc, ts, VOLLLADUNG_NACHLAUF_MAX_S, VOLLLADUNG_NACHLAUF_SOC_DONE,
            self._own_vehicle_plugged(self._current_loadpoint()),
        ):
            self.data["vollladung_nachlauf"] = None
            self._log_event("vollladung_nachlauf_ende", f"soc={soc:g}%, nach {ts - nachlauf.get('seit_ts', ts):.0f} s")
            self._save_soon()
        if not reached:
            return
        state = self._balancing_state
        if (
            self.data.get("vollladung_nachlauf") is None
            and state is not None
            and state["due"]
            and 0 <= ts - state["ts"] <= 900
            and soc < VOLLLADUNG_NACHLAUF_SOC_DONE
        ):
            self.data["vollladung_nachlauf"] = {"seit_ts": ts, "erzwungen": bool(state["forced"])}
            self._log_event(
                "vollladung_nachlauf", f"98 % erreicht, laedt bis 100 % weiter (soc={soc:g}%, erzwungen={bool(state['forced'])})",
            )
        self.data["vollladung_letzter_ts"] = ts
        self._save_soon()

    def _update_vehicle_discharge(self, new_soc: float) -> None:
        """Fuettert JEDEN neuen SoC-Messwert in den Live-Ratchet (siehe
        engine.vehicle_discharge_update()) -- bewusst bei jeder Aenderung,
        nicht nur periodisch, damit auch kurze Standby-Rueckgaenge zwischen
        zwei Fahrten erfasst werden (siehe dortigen Docstring). Nutzt
        denselben CONF_NOISE-Wert wie ChargeDetector, da beide dieselbe
        Sensor-Rauschcharakteristik ausgleichen; VEHICLE_DISCHARGE_CONFIRM_
        SECONDS zusaetzlich als Bestaetigungsfenster gegen kurzzeitige,
        stark abweichende SoC-Ausreisser (siehe dortigen Docstring fuer den
        Produktionsvorfall, der diese Haertung noetig gemacht hat) --
        "vehicle_discharge_pending_soc"/"_pending_since" muessen dafuer
        zwischen Aufrufen (und ueber Neustarts hinweg) persistieren.

        Ein soeben bestaetigter Abfall wird SOFORT in den Wochentags-Eimer
        gebucht (siehe _book_vehicle_discharge_weekday()) -- zugeordnet zum
        Tag der ERSTEN Beobachtung (dem "pending_since" VOR diesem Aufruf,
        siehe unten), nicht zum Tag der Bestaetigung. Grund: bei seltenen
        Fahrzeug-Updates (z.B. Fahrzeug meldet sich stundenlang nicht) kann
        die Bestaetigung tagelang verzoegert sein -- ohne diese Zuordnung
        wuerde ein Montags-Abfall, der erst Donnerstag bestaetigt wird,
        komplett dem Donnerstag zugeschlagen und das Wochentags-Profil waere
        bedeutungslos (siehe _update_vehicle_discharge_profile(), das
        seitdem NUR noch die Tageszaehler pflegt).

        _save_soon() statt sofortigem Speichern -- diese Methode kann bei
        manchen Fahrzeugen sehr haeufig feuern, ein Speichern bei jedem
        einzelnen Tick waere unnoetiger IO (ein Neustart zwischen zwei
        Speicherpunkten verliert im schlimmsten Fall einen kleinen, bereits
        verworfenen Rausch-/Bestaetigungs-Zwischenstand, nie gebuchte kWh --
        die stehen erst NACH einem erfolgreichen Update in self.data, siehe
        unten)."""
        usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        noise = float(self._opt(CONF_NOISE, DEFAULT_NOISE))
        reference = self.data.get("vehicle_discharge_reference_soc")
        pending_soc = self.data.get("vehicle_discharge_pending_soc")
        pending_since = self.data.get("vehicle_discharge_pending_since")
        new_reference, kwh, new_pending_soc, new_pending_since = vehicle_discharge_update(
            reference, new_soc, usable_kwh, noise,
            dt_util.utcnow().timestamp(), pending_soc, pending_since,
            VEHICLE_DISCHARGE_CONFIRM_SECONDS,
        )
        self.data["vehicle_discharge_reference_soc"] = new_reference
        self.data["vehicle_discharge_pending_soc"] = new_pending_soc
        self.data["vehicle_discharge_pending_since"] = new_pending_since
        if kwh > 0:
            self.data["vehicle_discharge_kwh_total"] = round(
                self.data.get("vehicle_discharge_kwh_total", 0.0) + kwh, 4
            )
            self._range_temp_sample(kwh)
            self._book_vehicle_discharge_weekday(kwh, pending_since)
        self._save_soon()

    def _book_vehicle_discharge_weekday(self, kwh: float, observed_ts: float) -> None:
        """Bucht eine soeben bestaetigte Live-SoC-kWh-Menge in das Sliding-
        Window (siehe engine.append_recent_weekday_day()/weekday_profile_
        from_recent_days(), USAGE_PROFILE_WINDOW_DAYS) des Wochentags, an
        dem der Abfall ZUERST beobachtet wurde (`observed_ts`, siehe
        _update_vehicle_discharge()) -- nicht des Tages der Bestaetigung.
        Urlaubsausschluss und Ausreisser-Daempfung greifen HIER (am
        tatsaechlichen Buchungszeitpunkt), analog _apply_trip_baselines().
        Der Urlaubs-Check bezieht sich bewusst auf den AKTUELLEN Zeitpunkt
        (keine historische Zustandsabfrage moeglich, siehe
        _urlaub_aktiv()) -- in dem seltenen Fall, dass der Urlaub erst NACH
        der ersten Beobachtung, aber VOR der Bestaetigung beginnt, kann ein
        eigentlich normaler Tag faelschlich ausgeschlossen werden;
        umgekehrt genauso. Fuer die erste Richtung (Urlaub vergessen zu
        aktivieren, ein Urlaubs-Abschnitt landet faelschlich im normalen
        Fenster, Produktionsvorfall 2026-09-11: Abfahrt 15:05 Uhr, Schalter
        erst spaeter waehrend der Fahrt umgelegt) gibt es eine nachtraeg-
        liche Korrektur -- siehe async_apply_vehicle_discharge_urlaub_
        since(), die den betroffenen Kalendertag direkt aus dem Fenster
        entfernt.

        Mehrere Bestaetigungen am selben Kalendertag werden im selben
        Fenster-Eintrag aufsummiert (append_recent_weekday_day()) -- kein
        separates Event-Log mehr noetig, der Fenster-Eintrag SELBST ist
        die einzige Buchungsspur. Keine Tages-Zaehler-Pflege hier -- ein
        Tag ganz ohne Bestaetigung bekommt seinen (dann Null-) Fenster-
        Eintrag ausschliesslich vom taeglichen Rollover
        (_update_vehicle_discharge_profile())."""
        observed_date = dt_util.as_local(dt_util.utc_from_timestamp(observed_ts)).date()
        if self._urlaub_schalter_an() or self._urlaub_tag(observed_date) or self._urlaub_zeit(observed_ts):
            return
        weekday = observed_date.weekday()
        weekday_days = dict(self.data.get("vehicle_discharge_weekday_days") or {})
        avg_kwh = (weekday_profile_from_recent_days(weekday_days) or {}).get(weekday)
        applied_value = clamp_weekday_contribution("exact", kwh, avg_kwh, OUTLIER_DAMPING_FACTOR, None)
        # Noch offener Abzug einer Sonderfahrt dieses Tages (siehe
        # async_set_sonderfahrt()): ihr Verbrauch war beim Markieren noch nicht
        # (vollstaendig) im Tageseintrag, wird hier von den neuen kWh abgezogen.
        offen = dict(self.data.get("vehicle_discharge_abzug_offen") or {})
        rest_abzug = float(offen.get(observed_date.isoformat(), 0.0))
        if rest_abzug > 0.0:
            genommen = min(rest_abzug, applied_value)
            applied_value = round(applied_value - genommen, 4)
            if rest_abzug - genommen > 0.005:
                offen[observed_date.isoformat()] = round(rest_abzug - genommen, 4)
            else:
                offen.pop(observed_date.isoformat(), None)
            self.data["vehicle_discharge_abzug_offen"] = offen
        self.data["vehicle_discharge_weekday_days"] = append_recent_weekday_day(
            weekday_days, weekday, observed_date.isoformat(), applied_value, USAGE_PROFILE_WINDOW_DAYS
        )

    async def async_apply_vehicle_discharge_urlaub_since(self, since_ts: float) -> dict:
        """Entfernt rueckwirkend alle Fenster-Eintraege (siehe
        vehicle_discharge_weekday_days/_book_vehicle_discharge_weekday())
        ab `since_ts` (Kalendertag-genau, siehe unten) -- fuer den Fall,
        dass CONF_URLAUB_ENTITY erst NACH Abfahrt aktiviert wurde und der
        Anfang der Urlaubsfahrt faelschlich als normaler Tag verbucht wurde
        (Produktionsvorfall 2026-09-11, siehe _book_vehicle_discharge_
        weekday()-Docstring). Bewusst ohne automatischen Trigger -- WANN
        der Nutzer eigentlich losgefahren ist, weiss nur der Nutzer selbst
        (oder ein spaeterer Kalendereintrag/eine Automatisierung ausserhalb
        von ev_assistant, siehe const.py-Kommentar bei CONF_URLAUB_ENTITY);
        dieser Service liefert nur den Mechanismus, nicht die Entscheidung.

        Im Sliding-Window-Modell existiert je Kalendertag GENAU EIN
        aufsummierter Fenster-Eintrag (append_recent_weekday_day()) --
        anders als das fruehere Event-Log kann daher nicht mehr zwischen
        "vor"/"nach" since_ts INNERHALB desselben Tages unterschieden
        werden. since_ts wirkt deshalb kalendertag-genau: JEDER Tag von
        since_ts bis heute (einschliesslich) wird komplett aus dem Fenster
        entfernt, falls ein Eintrag existiert (siehe engine.remove_
        weekday_day()) -- der in der Praxis relevante Fall ("Urlaub
        gestern/heute vergessen einzuschalten") betrifft ohnehin fast
        immer einen ganzen Tag.

        Jeder tatsaechlich entfernte Tag wird zusaetzlich in
        "vehicle_discharge_counted_dates" vermerkt, damit der naechtliche
        Rollover (_update_vehicle_discharge_profile()) ihn nicht anhand
        des dann laengst wieder inaktiven Urlaubsschalters ein zweites Mal
        (und diesmal faelschlich als normalen Tag) bewertet.

        Gibt ein Dict mit den insgesamt umgebuchten kWh sowie einer
        Aufschluesselung je Wochentag zurueck (0=Montag..6=Sonntag als
        String-Key, wie ueberall sonst in diesem Modul) -- leer, wenn im
        Zeitraum kein Fenster-Eintrag existierte."""
        since_date = dt_util.as_local(dt_util.utc_from_timestamp(since_ts)).date()
        today = dt_util.now().date()
        weekday_days = dict(self.data.get("vehicle_discharge_weekday_days") or {})
        reclassified_by_weekday: dict[str, float] = {}
        resolved = set(self.data.get("vehicle_discharge_counted_dates") or [])
        changes = self._urlaub_changes()

        current = since_date
        while current <= today:
            date_iso = current.isoformat()
            wd_key = str(current.weekday())
            match = next((d for d in weekday_days.get(wd_key, []) if d["date"] == date_iso), None)
            if match is not None:
                reclassified_by_weekday[wd_key] = round(
                    reclassified_by_weekday.get(wd_key, 0.0) + match["kwh"], 2
                )
                changes["vehicle"].append({"wd": wd_key, "date": date_iso, "kwh": match["kwh"]})
                weekday_days = remove_weekday_day(weekday_days, date_iso)
                if date_iso not in resolved:
                    changes["resolved"].append(date_iso)
                resolved.add(date_iso)
            current += timedelta(days=1)

        # Steckerprofil (Morgen-Abfahrt): markieren statt loeschen -- unabhaengig
        # davon, ob das Entlade-Fenster etwas zu entfernen hatte.
        plug_marked = self._mark_plug_urlaub_since(since_date, changes)

        if not reclassified_by_weekday and not plug_marked:
            return {"reclassified_kwh": 0.0, "wochentage": {}}

        if reclassified_by_weekday:
            self.data["vehicle_discharge_weekday_days"] = weekday_days
            self.data["vehicle_discharge_counted_dates"] = list(resolved)

        self._urlaub_undo_speichern("seit", since_date, today, changes)
        await self._save()
        payload = {
            "since_ts": since_ts,
            "reclassified_kwh": round(sum(reclassified_by_weekday.values()), 2),
            "wochentage": reclassified_by_weekday,
        }
        if plug_marked:
            payload["plug_markiert"] = plug_marked
        self.hass.bus.async_fire(EVENT_VEHICLE_DISCHARGE_URLAUB_APPLIED, payload)
        self.async_set_updated_data(self.data)
        await self._urlaub_benachrichtigen(changes)
        return payload

    def _record_soc_sample(self, soc: float, ts: float) -> None:
        """Merkt sich den SoC-Verlauf (nur Wertaenderungen, begrenzt auf
        SOC_HISTORY_MAX_ENTRIES) fuer engine.trip_start_soc() -- der Start-SoC einer
        Fahrt ist der SoC VOR dem Fahrtbeginn, nicht der bei der Erkennung
        (Issue #135). Persistiert, damit ein Neustart ihn nicht verliert."""
        history = list(self.data.get("soc_history") or [])
        if history and history[-1][1] == soc:
            return
        history.append([ts, soc])
        self.data["soc_history"] = history[-SOC_HISTORY_MAX_ENTRIES:]
        self._save_soon()

    def _maybe_correct_last_trip_end_soc(self, new_soc: float, ts: float) -> None:
        """Prueft bei JEDEM neuen SoC-Messwert, ob er die zuletzt
        abgeschlossene Fahrt nachtraeglich korrigieren sollte (siehe
        engine.trip_end_soc_correction() fuer die reine Entscheidungslogik
        und die Begruendung/Kalibrierung aus echten Produktionsdaten). Nur
        relevant, waehrend gerade KEINE Fahrt laeuft -- ein Rueckgang
        WAEHREND einer aktiven Fahrt ist deren eigener, normaler Verbrauch,
        keine Nachzuegler-Korrektur einer bereits beendeten.

        Greift sowohl bei bereits bestaetigten Fahrten (CONF_TRIP_AUTO_
        CONFIRM aktiv, Fahrt schon in "fahrten" mit gebuchten Baselines --
        Baseline ab-/wieder aufbuchen, analog async_edit_trip()) als auch
        bei noch offenen (in "pending_trips", noch keine Baseline gebucht
        -- direktes Nachtragen im Dict reicht). "last_trip_end_soc" wird
        nach einer Korrektur aktualisiert, damit ein WEITERER, ebenso
        kleiner Nachzuegler kurz danach noch relativ zum bereits
        korrigierten Stand bewertet wird."""
        if self._trip_detector is not None and self._trip_detector.active:
            return
        start_ts = self.data.get("last_trip_start_ts")
        last_end_ts = self.data.get("last_trip_end_ts")
        last_soc_end = self.data.get("last_trip_end_soc")
        corrected = trip_end_soc_correction(
            last_end_ts, last_soc_end, new_soc, ts,
            TRIP_END_SOC_CORRECTION_MAX_DELTA, TRIP_END_SOC_CORRECTION_WINDOW_S,
        )
        if corrected is None or start_ts is None:
            return
        for rec in self.data.get("fahrten") or []:
            if rec.get("start_ts") == start_ts:
                old_rec = dict(rec)
                rec["soc_end"] = round(corrected, 1)
                if rec.get("soc_start") is not None:
                    rec["delta_soc"] = round(rec["soc_end"] - rec["soc_start"], 1)
                    usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
                    rec["verbrauch_kwh"] = round(max(0.0, -rec["delta_soc"]) / 100.0 * usable_kwh, 2)
                    rec["verbrauch_unsicher"] = not is_plausible_trip_consumption(
                        rec["verbrauch_kwh"], rec.get("km"),
                        TRIP_CONSUMPTION_MIN_KWH_100KM, TRIP_CONSUMPTION_MAX_KWH_100KM,
                    )
                self._apply_trip_baselines(old_rec, -1)
                self._apply_trip_baselines(rec, 1)
                self._fahrten_version += 1
                self.data["last_trip_end_soc"] = rec["soc_end"]
                self._save_soon()
                return
        for pend in self.data.get("pending_trips") or []:
            if pend.get("start_ts") == start_ts:
                pend["soc_end"] = round(corrected, 1)
                if pend.get("soc_start") is not None:
                    pend["delta_soc"] = round(pend["soc_end"] - pend["soc_start"], 1)
                self.data["last_trip_end_soc"] = pend["soc_end"]
                self._save_soon()
                return

    @callback
    def _set_home(self, raw) -> None:
        # Ein wegen fehlendem SoC aufgeschobener Uebergang (siehe unten) zaehlt
        # als "vorheriger" Zustand, damit der Session-Start nicht verloren geht.
        was_home = self._home if self._home_deferred_was is None else self._home_deferred_was
        try:
            # Power-Entitaet (z.B. Wallbox-Ladeleistung): numerischer
            # Schwellwert statt Text-Vergleich. Roher Wert zusaetzlich fuer
            # die Wallbox-Karte im generischen Pfad gemerkt (siehe
            # self._home_power_raw/home_generic_live_attrs()).
            self._home_power_raw = float(raw)
            self._home = self._home_power_raw > _HOME_POWER_THRESHOLD_KW
        except (ValueError, TypeError):
            # Text-/Boolean-artiges Signal (z.B. Status-Text wie "charging")
            # -- kein numerischer Leistungswert vorhanden.
            self._home_power_raw = None
            self._home = str(raw).strip().lower() in _HOME_TRUE
        # Persistiertes "Session offen"-Flag/Neustart-Unterdrueckung nur bei einem
        # Uebergang False->True verbraucht -- meldet die ERSTE Messung nach dem
        # Neustart "laedt nicht" (Session endete waehrend der Downtime), bliebe
        # die Unterdrueckung sonst stehen und wuerde die naechste, wirklich neue
        # Session faelschlich unterdruecken.
        if self._home_tick_restart_suppress and not self._home:
            self._home_tick_restart_suppress = False
            self.data["home_generic_estimate_open"] = False
            self._save_soon()
        if self._calibrator is None or self._soc is None:
            # Uebergang nicht verlieren: noch kein SoC (z.B. Entitaet beim
            # Start noch ohne Wert) -- den Ausgangszustand merken, der Uebergang
            # wird mit der naechsten Messung nachgeholt.
            if self._home_deferred_was is None:
                self._home_deferred_was = was_home
            return
        self._home_deferred_was = None
        if not was_home and self._home:
            self._home_session_start_ts = time.time()
            self._home_segment_start_kwh = wh_to_kwh(self._evcc_session_value("sessionEnergy"))
            self._calibrator.start(self._soc, self._wallbox_energy)
            self._capacity_anchor_soc = self._soc
            self._capacity_anchor_wallbox_kwh = self._wallbox_energy
            # Solaranteil-/Kosten-Schaetzung ohne evcc (siehe
            # _process_home_tick()): _home_tick_restart_suppress ist nur
            # beim ALLERERSTEN _set_home()-Aufruf nach einem Neustart/Reload
            # ueberhaupt True (siehe async_setup()) -- betrifft also genau
            # den Fall, dass diese "gerade startende" Session in Wahrheit
            # schon vor dem Neustart lief. Dann bewusst KEIN Akkumulator
            # (kein Teil-/falsches Ergebnis fuer diese Session, siehe
            # Nutzeranforderung "ein neustart darf aber die kosten/solar
            # nicht falsch darstellen"). Einmalig konsumiert -- eine
            # tatsaechlich neue Session spaeter in derselben Laufzeit ist
            # davon nicht betroffen.
            if self._home_tick_restart_suppress:
                self._home_tick_restart_suppress = False
                self._home_tick_acc = None
            elif self._home_generic_estimate_eligible():
                self._home_tick_acc = {
                    "solar_kwh": 0.0, "grid_kwh": 0.0, "kosten": 0.0,
                    "last_pv": self._pv_generation,
                    "last_home": self._home_consumption_live_raw,
                    "last_auto": self._wallbox_energy,
                    # None, falls battery_charge_entity nicht konfiguriert --
                    # rein additiv-optional, siehe _process_home_tick().
                    "last_battery": self._battery_charge_live_raw,
                    "last_feedin_price": self._home_feedin_price(),
                    "last_grid_price": self._home_price(),
                }
                self.data["home_generic_estimate_open"] = True
                self._save_soon()
            else:
                self._home_tick_acc = None
        elif was_home and not self._home:
            # Start der Session fuer den generischen Record unten (Issue #127):
            # Startzeit und SoC beim Start, bevor beide zurueckgesetzt werden.
            generic_start_ts = self._home_session_start_ts
            generic_start_soc = self._capacity_anchor_soc
            self._home_session_start_ts = None
            sample = self._calibrator.end(self._soc, self._wallbox_energy)
            if sample is not None:
                self.hass.async_create_task(self._record_efficiency_sample(sample))
            cap_sample = home_capacity_sample(
                self._capacity_anchor_soc, self._capacity_anchor_wallbox_kwh,
                self._soc, self._wallbox_energy,
                self.data.get("measured_efficiency"),
                BATTERY_CAPACITY_MIN_SOC_DELTA,
            )
            # Reiner SoC-Zuwachs dieser Session fuer equivalent_full_cycles()
            # -- unabhaengig von der SoC-Hub-Schwelle/Wirkungsgrad oben, da
            # dafuer kein kWh-Wert noetig ist (siehe engine.
            # equivalent_full_cycles()). Jede Heim-Session zaehlt mit,
            # nicht nur die fuer eine Kapazitaets-Stichprobe breiten.
            if self._capacity_anchor_soc is not None and self._soc is not None:
                raw_delta = self._soc - self._capacity_anchor_soc
                if raw_delta > 0:
                    self.hass.async_create_task(self._record_home_charge_pct(raw_delta))
            self._capacity_anchor_soc = None
            self._capacity_anchor_wallbox_kwh = None
            if cap_sample is not None:
                self.hass.async_create_task(self._record_home_capacity_sample(cap_sample))
            # evcc-Session-Kennzahlen (Solaranteil, Gesamtkosten) fuer
            # home_session_stats()/engine.home_session_solar_and_cost().
            # "sessionEnergy" ist evccs eigener Session-kWh-Wert -- dient
            # hier als Gewichtungsbasis, ohne ihn kein Record (keine
            # Gewichtungsbasis, siehe engine-Docstring). solar_pct/kosten
            # je einzeln optional -- ohne identifizierten Loadpoint oder bei
            # ungueltigem Wert wird das Feld einfach weggelassen.
            # WICHTIG: evccs "sessionPrice" ist die GESAMTKOSTEN der Session
            # in Waehrung, KEIN Preis/kWh -- das getrennte
            # "sessionPricePerKWh" waere Waehrung/kWh. Deshalb bei der
            # Aggregation nur aufsummieren, nicht mit kWh multiplizieren.
            # sessionEnergy kommt von evcc in Wh (nicht kWh) -- siehe
            # engine.wh_to_kwh() / _migrate_home_sessions_wh().
            session_kwh = wh_to_kwh(self._evcc_session_value("sessionEnergy"))
            if session_kwh is not None and session_kwh > 0:
                session_rec: dict = {"ts": time.time(), "kwh": round(session_kwh, 3)}
                solar_pct = self._evcc_session_value("sessionSolarPercentage")
                if solar_pct is not None:
                    session_rec["solar_pct"] = round(solar_pct, 1)
                kosten = self._evcc_session_value("sessionPrice")
                if kosten is not None:
                    session_rec["kosten"] = round(kosten, 2)
                # Noch angesteckt: die evcc-Session laeuft weiter, sessionEnergy/
                # sessionPrice sind nur ein Zwischenstand -- ein spaeterer Eintrag
                # derselben Session ersetzt diesen (siehe _record_home_session()).
                loadpoint = self._current_loadpoint()
                if loadpoint is not None and loadpoint.get("connected"):
                    session_rec["offen"] = True
                # Stand von sessionEnergy beim START dieses Abschnitts: setzt er den
                # vorigen Eintrag fort (gleiche kumulative Session), oder hat evcc
                # inzwischen eine NEUE Session begonnen (Wert nahe 0)?
                if self._home_segment_start_kwh is not None:
                    session_rec["ab_kwh"] = round(self._home_segment_start_kwh, 3)
                self.hass.async_create_task(self._record_home_session(session_rec))
            # Die gerade beendete Session ist jetzt Teil von evccs
            # /api/sessions -- sofort neu aggregieren statt bis zum
            # naechsten periodischen _refresh_evcc_sessions() zu warten,
            # damit _home_kwh()/_home_cost() sie ohne Verzoegerung sehen.
            self.hass.async_create_task(self._refresh_evcc_sessions())
            # Solaranteil-/Kosten-Schaetzung ohne evcc (siehe
            # _process_home_tick()): eigener, unabhaengiger Record --
            # betrifft NIE dieselbe Session wie der evcc-Zweig oben (siehe
            # _home_generic_estimate_eligible(): explizit nur ohne
            # evcc_host aktiv).
            acc = self._home_tick_acc
            self._home_tick_acc = None
            self.data["home_generic_estimate_open"] = False
            self._save_soon()
            if acc is not None:
                total_kwh = acc["solar_kwh"] + acc["grid_kwh"]
                if total_kwh > 0:
                    session_rec = {
                        "ts": time.time(),
                        "kwh": round(total_kwh, 2),
                        "solar_pct": round(100.0 * acc["solar_kwh"] / total_kwh, 1),
                        "kosten": round(acc["kosten"], 2),
                    }
                    # Start und SoC (Issue #127): nur, wenn die Session in dieser
                    # Laufzeit begann (nach einem Neustart sind beide unbekannt).
                    now_ts = session_rec["ts"]
                    if generic_start_ts is not None and 0 < now_ts - generic_start_ts <= 48 * 3600:
                        session_rec["start_ts"] = round(generic_start_ts, 1)
                    if generic_start_soc is not None and self._soc is not None and self._soc >= generic_start_soc:
                        session_rec["soc_start"] = round(generic_start_soc, 1)
                        session_rec["soc_end"] = round(self._soc, 1)
                    self.hass.async_create_task(self._record_home_session(session_rec))

    def _process_home_tick(self) -> None:
        """Ein Tick der Solaranteil-/Kosten-Akkumulation einer laufenden
        generischen (nicht-evcc) Heim-Ladesession (siehe engine.home_
        charging_tick_split(), _set_home()) -- ausgeloest bei jeder
        Aktualisierung von PV-Erzeugung, Hausverbrauch oder Wallbox-
        Energiezaehler (siehe _wire_home_tick_sources()/_set_wallbox_
        energy()). No-op ohne aktiven Akkumulator (kein passender Session-
        Start, siehe _home_generic_estimate_eligible()) oder ausserhalb
        einer laufenden Session.

        Preis wird PRO TICK frisch gelesen und sofort in Waehrung verrechnet
        (nicht erst am Session-Ende aus der Energie-Summe abgeleitet) --
        genauer bei einem waehrend der Session schwankenden Tarif
        (Nutzerentscheidung 2026-09-27). Ein einzelner ungueltiger Preis-
        Messwert faellt auf den letzten gueltigen dieser Session zurueck
        (acc["last_feedin_price"]/["last_grid_price"]), statt diesen einen
        Tick unbepreist zu lassen.

        battery_charge_entity (falls konfiguriert) zaehlt additiv zum
        Hausverbrauch (analog _house_combined_reading_kwh()): ein
        ladender Hausspeicher konkurriert genauso um den PV-Ueberschuss
        wie das Auto, ohne das wuerde dessen Ladeleistung faelschlich als
        zusaetzlicher Ueberschuss fuers Auto gezaehlt. Rein additiv-optional
        -- ohne konfigurierte Entity oder bei (noch) fehlendem Messwert
        zaehlt fuer diesen Tick schlicht 0 zusaetzlich, der reine
        Hausverbrauch bleibt trotzdem gueltig (kein Blocker fuer den
        gesamten Tick, analog dem Verhalten dort)."""
        acc = self._home_tick_acc
        if acc is None or not self._home:
            return
        if self._pv_generation is None or self._home_consumption_live_raw is None or self._wallbox_energy is None:
            return
        if acc["last_pv"] is None or acc["last_home"] is None or acc["last_auto"] is None:
            # Eine Quelle hatte beim Session-Start noch keinen Wert (z.B. Wechsel-
            # richter nachts nach einem Neustart) -- nur Anker nachziehen, sonst
            # TypeError bei jedem weiteren Tick der ganzen Session.
            acc["last_pv"] = self._pv_generation
            acc["last_home"] = self._home_consumption_live_raw
            acc["last_auto"] = self._wallbox_energy
            return
        pv_delta = self._pv_generation - acc["last_pv"]
        home_delta = self._home_consumption_live_raw - acc["last_home"]
        auto_delta = self._wallbox_energy - acc["last_auto"]
        if self._opt(CONF_HOME_INCLUDES_WALLBOX) and home_delta >= 0 and auto_delta >= 0:
            # Gesamtzaehler inkl. Wallbox: nur den Rest als Haus zaehlen.
            home_delta = max(0.0, home_delta - auto_delta)
        acc["last_pv"] = self._pv_generation
        acc["last_home"] = self._home_consumption_live_raw
        acc["last_auto"] = self._wallbox_energy
        battery_delta = 0.0
        if self._opt(CONF_BATTERY_CHARGE_ENTITY) and self._battery_charge_live_raw is not None:
            if acc.get("last_battery") is not None:
                battery_delta = max(0.0, self._battery_charge_live_raw - acc["last_battery"])
            acc["last_battery"] = self._battery_charge_live_raw
        # Zaehler-Reset/-Ruecksprung (z.B. Sensor-/Integrations-Neustart) --
        # dieser eine Tick wird uebersprungen (Anker ist oben trotzdem schon
        # auf den aktuellen Wert gesprungen), damit der naechste Tick wieder
        # ein plausibles kleines Delta sieht statt denselben Sprung erneut
        # zu verrechnen.
        if pv_delta < 0 or home_delta < 0 or auto_delta < 0:
            return
        split = home_charging_tick_split(pv_delta, home_delta + battery_delta, auto_delta)
        if split is None:
            return
        solar_kwh, grid_kwh = split
        acc["solar_kwh"] += solar_kwh
        acc["grid_kwh"] += grid_kwh
        tick_total = solar_kwh + grid_kwh
        if tick_total <= 0:
            return
        feedin_price = self._home_feedin_price()
        if feedin_price is None:
            feedin_price = acc.get("last_feedin_price")
        grid_price = self._home_price()
        if grid_price is None:
            grid_price = acc.get("last_grid_price")
        if feedin_price is None or grid_price is None:
            return
        acc["last_feedin_price"] = feedin_price
        acc["last_grid_price"] = grid_price
        price_per_kwh = blended_charge_price(solar_kwh, tick_total, feedin_price, grid_price)
        acc["kosten"] += price_per_kwh * tick_total

    @callback
    def _set_power(self, raw) -> None:
        try:
            self._power = float(raw)
        except (ValueError, TypeError):
            self._power = None

    @callback
    def _set_plug(self, raw: Optional[str]) -> None:
        if raw == "on":
            value: Optional[bool] = True
        elif raw == "off":
            value = False
        else:
            value = None  # unavailable/unknown/entfernt
        if self._plug_debouncer is None:
            return
        self._plugged_in = self._plug_debouncer.update(time.time(), value)
        self.data["plug_debounce_state"] = self._plug_debouncer.get_state()
        self._save_soon()

    @callback
    def _set_motor(self, raw: Optional[str]) -> None:
        if raw == "on":
            value: Optional[bool] = True
        elif raw == "off":
            value = False
        else:
            value = None  # unavailable/unknown/entfernt
        if self._motor_debouncer is None:
            return
        self._driving = self._motor_debouncer.update(time.time(), value)
        self.data["motor_debounce_state"] = self._motor_debouncer.get_state()
        self._save_soon()
        # Sofort neu pruefen statt auf die naechste Odometer-Aenderung oder
        # den 60s-Periodic-Check zu warten -- der Motor-Sensor soll die
        # Fahrt ja gerade unmittelbar starten/beenden (siehe const.py bei
        # CONF_MOTOR_ENTITY).
        self.hass.async_create_task(self._run_trip_detection())

    def _wallbox_energy_source(self) -> Optional[str]:
        return self._opt(CONF_WALLBOX_ENERGY_ENTITY)

    @callback
    def _set_wallbox_energy(self, raw) -> None:
        try:
            self._wallbox_energy = float(raw)
        except (ValueError, TypeError):
            self._wallbox_energy = None
            return
        # Referenzwert fuer die Heimladen-kWh-Berechnung im Kostenvergleich
        # (Gesamt-kWh seit Einrichtung = aktueller Zaehlerstand - dieser
        # Referenzwert). Wird neu gesetzt, wenn noch keiner existiert ODER
        # wenn die zugrunde liegende Entitaet/Topic seit dem letzten Mal
        # gewechselt wurde -- sonst bezieht sich der alte Referenzwert auf
        # einen anderen Zaehler und ergibt einen sinnlosen (oft stark
        # negativen) Sprung. Ein unbekannter (None) gespeicherter Quellenwert
        # gilt NICHT als Wechsel (Altbestand vor Einfuehrung dieses Felds) --
        # dort bleibt der bestehende Referenzwert unangetastet, nur die
        # Quelle wird nachtraeglich vermerkt.
        source = self._wallbox_energy_source()
        stored_source = self.data.get("wallbox_energy_start_source")
        if self.data.get("wallbox_energy_start") is None or (
            stored_source is not None and stored_source != source
        ):
            self.data["wallbox_energy_start"] = self._wallbox_energy
            self.data["wallbox_energy_start_source"] = source
            self._save_soon()
        elif stored_source is None:
            self.data["wallbox_energy_start_source"] = source
        self.async_set_updated_data(self.data)
        self._process_home_tick()

    @callback
    def _set_odo(self, raw, unit) -> None:
        try:
            value = float(raw)
        except (ValueError, TypeError):
            return
        unit = unit or self.data.get("odo_unit") or "km"
        value_km = value * MILES_TO_KM if unit == "mi" else value

        # Plausibilitaetscheck: Kilometerstand faellt nie signifikant zurueck
        # (Sensor-Glitch), und ein einzelner Update-Sprung > 1500 km ist
        # unrealistisch (z.B. falscher Initialisierungswert oder Einheitenfehler).
        # ABER: ein Wert, der ODO_ACCEPT_REPEATS-mal in Folge (+-1 km) wiederkehrt,
        # ist kein Glitch, sondern der neue Stand (z.B. >1500 km ohne Meldung
        # gefahren, Tacho/Sensor getauscht) -- sonst bliebe der Referenzwert
        # (self.data["odo"]) dauerhaft stehen und JEDE weitere Messung wuerde
        # ebenfalls verworfen (auch ueber einen Neustart hinweg).
        prev_km = self._odo_km()
        went_back = False
        if prev_km is not None:
            reason = None
            if value_km < prev_km - 10:
                reason = "Glitch"
                went_back = True
            elif value_km - prev_km > 1500:
                reason = "Sprung zu gross"
            if reason is not None:
                cand = self._odo_candidate
                count = cand[1] + 1 if cand is not None and abs(cand[0] - value_km) <= 1.0 else 1
                self._odo_candidate = (value_km, count)
                if count < ODO_ACCEPT_REPEATS:
                    _LOGGER.debug(
                        "ODO-%s ignoriert: %.1f -> %.1f km (%d/%d)", reason, prev_km, value_km, count, ODO_ACCEPT_REPEATS,
                    )
                    return
                _LOGGER.warning(
                    "ODO-Wert %.1f -> %.1f km (%s) wiederholt gemeldet -- als neuer Stand uebernommen",
                    prev_km, value_km, reason,
                )
            else:
                went_back = False
        self._odo_candidate = None
        if went_back and self.data.get("odo") is not None:
            # Tacho zurueckgesetzt/getauscht: gefahrene Strecke seit Einrichtung
            # und Perioden-Baselines kontinuierlich weiterfuehren statt negativ
            # zu werden.
            delta_raw = value - self.data["odo"]
            if self.data.get("odo_start") is not None:
                self.data["odo_start"] = round(self.data["odo_start"] + delta_raw, 2)
            self.data["odo_periods"] = {}

        # Referenzwert fuer die gefahrene Strecke im Kostenvergleich (siehe
        # savings()). Wird neu gesetzt, wenn noch keiner existiert ODER die
        # Kilometerstand-Entitaet seit dem letzten Mal gewechselt wurde --
        # siehe ausfuehrlichen Kommentar in _set_wallbox_energy() zum
        # identischen Problem/derselben Loesung.
        source = self._opt(CONF_ODO_ENTITY)
        stored_source = self.data.get("odo_start_source")
        if self.data.get("odo_start") is None or (
            stored_source is not None and stored_source != source
        ):
            self.data["odo_start"] = value
            self.data["odo_start_source"] = source
        elif stored_source is None:
            self.data["odo_start_source"] = source
        self.data["odo"] = value
        self.data["odo_unit"] = unit
        self._update_odo_periods(value_km)
        self._check_leasing_thresholds()
        self._check_wartung_thresholds()
        self.async_set_updated_data(self.data)
        self._save_soon()
        self.hass.async_create_task(self._run_trip_detection())

    @staticmethod
    def _period_keys() -> dict:
        """Tag/Woche/Monat/Jahr-Schluessel fuer den aktuellen Zeitpunkt --
        gemeinsam genutzt von _update_odo_periods() und
        _update_cost_periods(), die beide nach demselben Muster
        (Baseline pro Periode, Rollover bei Schluessel-Wechsel)
        funktionieren."""
        today = dt_util.now().date()
        iso = today.isocalendar()
        return {
            "day":   str(today),
            "week":  f"{iso.year}-W{iso.week:02d}",
            "month": f"{today.year}-{today.month:02d}",
            "year":  str(today.year),
        }

    def _update_odo_periods(self, odo_km: float) -> None:
        """Perioden-Baselines (Tag/Woche/Monat/Jahr) aktualisieren.
        Bei Periodenrollover wird der aktuelle Kilometerstand als neuer
        Startwert gesetzt."""
        periods = self.data.setdefault("odo_periods", {})
        for period, key in self._period_keys().items():
            entry = periods.get(period)
            if entry is None or entry.get("key") != key:
                periods[period] = {"key": key, "odo_km": odo_km}

    @staticmethod
    def _discard_impossible_period_baselines(periods: dict, value: float, field: str) -> dict:
        """Verwirft Perioden-Eintraege, deren gespeicherte Baseline UEBER
        dem aktuellen (monoton beobachteten) Gesamtwert liegt -- unter
        normalem Betrieb unmoeglich, kann nur von einem inzwischen
        behobenen Ruecksprung der zugrundeliegenden Quelle stammen (siehe
        _home_kwh()-Docstring, Produktionsvorfall 2026-09-29: evccs
        Sessions-Logbuch verlor aeltere Sessions, wodurch die aufsummierte
        chargedEnergy kurzzeitig unter eine bereits gespeicherte Tages-/
        Wochen-Baseline fiel). engine.update_period_baseline() behandelt
        einen fehlenden Eintrag wie eine allererste Baseline (kein "prev"),
        wird also beim naechsten Aufruf automatisch prev-los neu kalibriert
        -- so wird nie eine erfundene "prev"-Differenz auf Dauer
        festgeschrieben. Aufgerufen VOR jedem update_period_baseline()-
        Aufruf (also auch beim Seeding in async_setup(), siehe dort), damit
        eine bereits verfaelschte Baseline nicht erst bis zum naechsten
        echten Kalender-Rollover falsch bleibt."""
        return {k: v for k, v in periods.items() if v.get(field, 0.0) <= value}

    @staticmethod
    def _discard_negative_prev_period_baselines(periods: dict) -> dict:
        """Verwirft Perioden-Eintraege mit negativem "prev" -- eine bereits
        VOLLSTAENDIG ABGESCHLOSSENE Periode (z.B. "gestern") kann nicht
        weniger geladen/gekostet haben als 0, ein negativer Wert ist also
        IMMER ein Anzeichen fuer eine verfaelschte Baseline, unabhaengig
        vom aktuellen Wert oder anderen Perioden-Baselines.

        Direktere, robustere Ergaenzung zu _discard_impossible_period_
        baselines()/_discard_inconsistent_period_baselines(): Produktions-
        vorfall 2026-09-29 (siehe _home_kwh()-Docstring) zeigte, dass beide
        durch eine VORHERIGE, noch unvollstaendige Selbstheilung selbst
        wieder ausgehebelt werden koennen (ein zu diesem Zeitpunkt
        faelschlich als "unmoeglich" erkannter Wochen-Eintrag wurde bereits
        einmal prev-los auf den damals ebenfalls noch unvollstaendigen
        Wert neu kalibriert, wodurch der Vergleichswert fuer die
        Inkonsistenzpruefung verloren ging) -- "prev" < 0 bleibt davon
        unabhaengig zuverlaessig erkennbar, da es direkt aus dem
        gespeicherten Eintrag selbst kommt, nicht aus einem Vergleich mit
        einer moeglicherweise ebenfalls kompromittierten anderen Quelle.

        Ein legitim negatives "prev" ist zwar theoretisch denkbar (z.B.
        nachtraegliches Loeschen/Bearbeiten einer Ladung, die in einer
        bereits abgeschlossenen Periode lag, siehe _CostPeriodSensor-
        Docstring fuer den analogen Live-Fall) -- der Eintrag verliert
        dadurch bestenfalls einmalig seinen "Vormonat/-woche/-tag"-
        Vergleich (self-heilt beim naechsten echten Rollover von selbst),
        was den false-positive-Fall klar akzeptabler macht als ein auf
        Dauer falsch angezeigter Wert."""
        return {k: v for k, v in periods.items() if v.get("prev", 0.0) >= 0}

    _PERIOD_ORDER_ASCENDING = ("year", "month", "week", "day")

    @classmethod
    def _discard_inconsistent_period_baselines(cls, periods: dict, field: str) -> dict:
        """Verwirft eine Perioden-Baseline, die NIEDRIGER ist als die einer
        Periode mit FRUEHEREM Start (Jahr < Monat < Woche < Tag, siehe
        _PERIOD_ORDER_ASCENDING) -- unter normalem Betrieb unmoeglich, der
        beobachtete Gesamtwert waechst nur (der Wochenstart liegt vor dem
        heutigen Tagesstart, die Tages-Baseline muss also mindestens so
        gross sein wie die Wochen-Baseline).

        Ergaenzt _discard_impossible_period_baselines() (Vergleich gegen den
        AKTUELLEN Wert): Produktionsvorfall 2026-09-29 (siehe _home_kwh()-
        Docstring) zeigte, dass ein reiner "gegen jetzt"-Vergleich eine
        bereits verfaelschte Tages-Baseline NICHT erkennt, wenn der aktuelle
        Gesamtwert beim naechsten Aufruf laengst wieder darueber liegt (die
        Tages-Baseline wurde mit einem noch unvollstaendigen Heimladen-
        Anteil gesetzt -- async_setup() lief vor dem ersten evccs Sessions-
        Abruf --, danach lieferte evcc aber sofort wieder einen hoeheren,
        korrekten Gesamtwert, der ganz normal ueber der [zu niedrigen]
        Baseline liegt). Der Vergleich gegen die Wochen-/Monats-/Jahres-
        Baseline (die den Bruch nicht miterlebt haben, da laengst zuvor
        gesetzt) deckt genau diesen Fall zusaetzlich auf."""
        # Nach TATSAECHLICHEM Periodenbeginn ordnen (nicht nach fester Reihenfolge
        # Jahr<Monat<Woche<Tag): eine Woche kann VOR dem Monats-/Jahresbeginn
        # starten (z.B. Mo 28.09. in der Woche, die den 01.10. enthaelt) --
        # ihre Baseline ist dann zu Recht NIEDRIGER als die des Monats und darf
        # nicht verworfen werden. Bei gleichem Beginn gilt die feste Reihenfolge.
        result = dict(periods)
        # Ein zu HOHER Jahres-Eintrag (z.B. bei spaetem Seeding/der Zerlegung in
        # _migrate_period_baselines_split() ungenau, oder nach einer Neu-
        # Kalibrierung) wird auf die kleinste spaetere Baseline abgesenkt statt
        # die korrekten Monats-/Wochen-/Tageseintraege zu loeschen -- das Jahr
        # beginnt vor allen anderen Perioden, seine Baseline kann nie hoeher sein.
        year = result.get("year")
        year_start = period_start_date("year", year.get("key", "")) if isinstance(year, dict) else None
        later = []
        same_start = []
        for p in ("month", "week", "day"):
            e = result.get(p)
            if not (isinstance(e, dict) and isinstance(e.get(field), (int, float)) and not isinstance(e.get(field), bool)):
                continue
            start = period_start_date(p, e.get("key", ""))
            # Nur Perioden, die NICHT vor dem Jahr begonnen haben: eine Woche, die
            # noch im Vorjahr startet (Jahreswechsel, z. B. 2026-W53 ab 28.12.),
            # hat zu Recht eine niedrigere Baseline und darf das Jahr nicht
            # herunterziehen (Issue #126, mtchecker).
            if year_start is not None and start is not None and start < year_start:
                continue
            later.append(e[field])
            if start is not None and start == year_start:
                same_start.append(e[field])
        if (
            isinstance(year, dict) and isinstance(year.get(field), (int, float))
            and later and year[field] > min(later)
        ):
            result["year"] = year = dict(year, **{field: min(later)})
        # Reparatur einer schon zu tief gesetzten Jahres-Baseline: beginnt eine
        # Periode am selben Tag wie das Jahr (Monat am 1. Januar), haben beide
        # dieselbe Baseline -- der Rollover setzt sie im selben Schritt.
        if isinstance(year, dict) and isinstance(year.get(field), (int, float)) and same_start and year[field] < max(same_start):
            result["year"] = dict(year, **{field: max(same_start)})
        dated = []
        for period in cls._PERIOD_ORDER_ASCENDING:
            entry = result.get(period)
            if not isinstance(entry, dict):
                continue
            value = entry.get(field)
            if not isinstance(value, (int, float)) or isinstance(value, bool):
                continue
            start = period_start_date(period, entry.get("key", ""))
            if start is None:
                continue
            dated.append((start, cls._PERIOD_ORDER_ASCENDING.index(period), period, value))
        prev_value = None
        for _start, _order, period, value in sorted(dated):
            if prev_value is not None and value < prev_value:
                del result[period]
                continue
            prev_value = value
        return result

    def _period_update_blocked(self, store: str) -> bool:
        """True, wenn die Perioden-Baselines JETZT nicht angefasst werden
        duerfen: die Heimlade-Quelle ist noch nicht belastbar (evcc-Abruf
        laeuft/fehlgeschlagen, siehe _evcc_home_pending()) oder liefert gerade
        keinen Wert (z.B. Wallbox-Zaehler nach einem Neustart noch nicht da)
        UND es gibt bereits Baselines. Sonst waere der Heim-Anteil per
        "or 0.0" unsichtbar 0, _discard_impossible_period_baselines() wuerde
        ALLE Baselines verwerfen und auf 0 neu setzen -- die Perioden-Anzeige
        zeigte danach die komplette Summe seit Einrichtung. Ohne bestehende
        Baselines (und ohne laufenden evcc-Abruf) wird wie bisher mit 0
        geseedet."""
        if self._evcc_home_pending():
            return True
        if not self.data.get(store):
            return False
        configured = self._evcc_client is not None or bool(self._opt(CONF_WALLBOX_ENERGY_ENTITY))
        return configured and self._home_kwh_since_setup() is None

    def _update_cost_periods(self) -> None:
        """Perioden-Baselines (Tag/Woche/Monat/Jahr) fuer die EV-
        Gesamtkosten (Heim + Fremd seit Einrichtung, siehe
        _ev_cost_total_since_setup()) aktualisieren -- reine Logik in
        engine.update_period_baseline() (inkl. "prev" bei echtem Rollover,
        Grundlage fuer "vs. Vormonat" o.ae., siehe CostMonthSensor), hier
        nur die HA-Verdrahtung (aktueller Kostenstand rein, Ergebnis
        zurueck in self.data). Siehe _discard_impossible_period_baselines()/
        _discard_inconsistent_period_baselines()/_discard_negative_prev_
        period_baselines() fuer die Selbstheilung gegen einen inzwischen
        behobenen Ruecksprung."""
        if self._period_update_blocked("cost_periods"):
            return
        cost = self._ev_cost_nonexternal_total_since_setup()
        periods = self._discard_impossible_period_baselines(
            self.data.get("cost_periods") or {}, cost, "cost",
        )
        periods = self._discard_inconsistent_period_baselines(periods, "cost")
        periods = self._discard_negative_prev_period_baselines(periods)
        self.data["cost_periods"] = update_period_baseline(periods, self._period_keys(), cost, "cost")

    def _update_kwh_periods(self) -> None:
        """Perioden-Baselines (Tag/Woche/Monat/Jahr) fuer die EV-Gesamt-kWh
        (Heim + Fremd seit Einrichtung, siehe _ev_kwh_total_since_setup())
        -- exakt analog _update_cost_periods(), nur fuer kWh statt Kosten.
        Eigenes Feld ("kwh_periods"), da kWh und Kosten unabhaengig
        voneinander variieren koennen (z.B. unterschiedliche Preise je
        Ladeort/Zeitpunkt). Siehe _discard_impossible_period_baselines()/
        _discard_inconsistent_period_baselines()/_discard_negative_prev_
        period_baselines() fuer die Selbstheilung gegen einen inzwischen
        behobenen Ruecksprung."""
        if self._period_update_blocked("kwh_periods"):
            return
        kwh = self._ev_kwh_nonexternal_total_since_setup()
        periods = self._discard_impossible_period_baselines(
            self.data.get("kwh_periods") or {}, kwh, "kwh",
        )
        periods = self._discard_inconsistent_period_baselines(periods, "kwh")
        periods = self._discard_negative_prev_period_baselines(periods)
        self.data["kwh_periods"] = update_period_baseline(periods, self._period_keys(), kwh, "kwh")

    @callback
    def _midnight_period_rollover(self, now=None) -> None:
        self.hass.async_create_task(self._daily_odo_period_rollover())
        self.hass.async_create_task(self._daily_cost_period_rollover())
        self.hass.async_create_task(self._daily_kwh_period_rollover())
        # Auch die Tagesbasis fuer Haus- und Fahrzeugverbrauch ("heute bisher"): sie rollte bisher erst
        # um 00:05 (_daily_lts_refresh). Bis dahin zaehlte noch der GESTRIGE Verbrauch als "heute
        # verbraucht", der Rest-Bedarf war zu niedrig (PV-Anrechnung zu hoch) und sprang um 00:05 --
        # nachts folgte ein Moduswechsel (nicht_noetig -> sofort_sanft/frist). Beide Rollover brauchen
        # keine Statistik und sind idempotent (die Wiederholung um 00:05 aendert nichts).
        self.hass.async_create_task(self._async_daily_house_period_rollover())
        self.hass.async_create_task(self._async_daily_vehicle_discharge_period_rollover())

    @callback
    def _daily_lts_refresh(self, now) -> None:
        self.hass.async_create_task(self.async_refresh_lts_data())
        self.hass.async_create_task(self._daily_odo_period_rollover())
        self.hass.async_create_task(self._daily_cost_period_rollover())
        self.hass.async_create_task(self._daily_kwh_period_rollover())
        self.hass.async_create_task(self._async_daily_house_period_rollover())
        self.hass.async_create_task(self._async_daily_vehicle_discharge_period_rollover())
        self.hass.async_create_task(self._async_truncate_lifetime_lists())
        # Zusaetzlich zu _set_odo() (das nur bei neuer Kilometerstand-Meldung
        # feuert, siehe dort): ein rein zeitbasiertes Wartungskriterium kann
        # auch OHNE neue Odometer-Meldung faellig werden (Auto steht z.B.
        # eine Woche), daher hier taeglich zusaetzlich geprueft.
        self._check_wartung_thresholds()

    async def _load_archive(self) -> dict:
        """Laedt das Archiv aus ausgelagerten fahrten/history-Eintraegen
        (siehe _async_truncate_lifetime_lists()) -- leeres Archiv, falls
        noch nie etwas archiviert wurde."""
        stored = await self._archive_store.async_load()
        if not stored:
            return {"fahrten": [], "history": []}
        stored.setdefault("fahrten", [])
        stored.setdefault("history", [])
        return stored

    async def _async_truncate_lifetime_lists(self) -> None:
        """Kuerzt "fahrten"/"history" auf die letzten FAHRTEN_MAX_MONATE/
        HISTORY_MAX_MONATE (siehe const.py) und verschiebt aeltere
        Eintraege UNVERAENDERT (nicht geloescht) in ein separates,
        unbegrenzt wachsendes Archiv (siehe _archive_store/_load_archive())
        -- das eigentliche Ziel: die HAEUFIG gespeicherte self.data-Datei
        (siehe _save()/_save_soon(), bei praktisch jeder Coordinator-
        Aktualisierung) waechst nicht mehr unbegrenzt mit jedem weiteren
        Jahr Leasing, waehrend echte Nutzerdaten vollstaendig erhalten
        bleiben -- siehe async_export_fahrtenbuch() (fuehrt Archiv + Liste
        zusammen) und async_import_fahrtenbuch() (Dublettenpruefung
        ebenfalls gegen das Archiv).

        Alle kumulativen Kennzahlen (equivalent_full_cycles(),
        _trip_avg_consumption_kwh(), _consumption_by_temp_bucket(),
        charging_location_stats()'s ac_dc/anbieter-Aufschluesselung,
        usage_profile()) haengen NICHT an dieser Kuerzung, sondern an
        separaten Lebenszeit-Baselines (siehe _apply_trip_baselines()/
        _apply_charge_baselines()), die von _migrate_lifetime_baselines()
        VOR der allerersten Kuerzung aus dem damaligen Vollbestand
        ruecksichert wurden (siehe async_setup()) und seither nur noch
        durch echtes Hinzufuegen/Bearbeiten/Loeschen veraendert werden --
        eine Kuerzung selbst aendert sie nicht.

        Laeuft taeglich (siehe _daily_lts_refresh(), NICHT bei jedem
        einzelnen Sample) und ist idempotent: ohne etwas zu Kuerzendes
        passiert nichts (kein Archiv-Schreibzugriff, kein Save)."""
        now = time.time()
        fahrten_cutoff = now - FAHRTEN_MAX_MONATE * 30.44 * 86400
        history_cutoff = now - HISTORY_MAX_MONATE * 30.44 * 86400
        fahrten = self.data.get("fahrten") or []
        history = self.data.get("history") or []
        _, alte_fahrten = split_by_age(fahrten, "start_ts", fahrten_cutoff)
        _, alte_history = split_by_age(history, "erfasst_ts", history_cutoff)
        if not alte_fahrten and not alte_history:
            return
        archiv = await self._load_archive()
        archiv["fahrten"].extend(alte_fahrten)
        archiv["history"].extend(alte_history)
        await self._archive_store.async_save(archiv)
        # Die archivierten Eintraege nach den awaits ueber IDENTITAET aus den
        # AKTUELLEN Listen entfernen statt die vorher berechneten Teil-Listen
        # zuzuweisen -- ein waehrend der awaits neu erfasster/bearbeiteter
        # Eintrag ginge sonst verloren (veraltete Momentaufnahme).
        archived_fahrten = {id(r) for r in alte_fahrten}
        archived_history = {id(r) for r in alte_history}
        self.data["fahrten"] = [r for r in self.data.get("fahrten") or [] if id(r) not in archived_fahrten]
        self.data["history"] = [r for r in self.data.get("history") or [] if id(r) not in archived_history]
        if alte_fahrten:
            self._fahrten_version += 1
        if alte_history:
            self._history_version += 1
        await self._save()
        self.async_set_updated_data(self.data)
        _LOGGER.info(
            "ev_assistant: %d Fahrt(en) und %d Fremdladung(en) ins Archiv verschoben "
            "(aelter als %s/%s Monate)",
            len(alte_fahrten), len(alte_history), FAHRTEN_MAX_MONATE, HISTORY_MAX_MONATE,
        )

    async def _daily_odo_period_rollover(self) -> None:
        """Rollt die Tag/Woche/Monat/Jahr-Baselines (siehe
        _update_odo_periods()) auch dann taeglich, wenn seit Mitternacht
        noch kein neuer Kilometerstand gemeldet wurde (Auto steht) -- sonst
        zeigt z.B. 'km heute' morgens vor der ersten Fahrt faelschlich noch
        den gestrigen Wert, weil der Rollover bisher nur als Nebeneffekt
        einer neuen Kilometerstand-Meldung in _set_odo() ausgeloest wurde."""
        odo_km = self._odo_km()
        if odo_km is None:
            return
        self._update_odo_periods(odo_km)
        self.async_set_updated_data(self.data)
        self._save_soon()

    async def _daily_cost_period_rollover(self) -> None:
        """Rollt die Tag/Woche/Monat/Jahr-Kosten-Baselines (siehe
        _update_cost_periods()) taeglich -- analog
        _daily_odo_period_rollover(), aus demselben Grund (Heim-/
        Fremdladen-Kosten aendern sich nicht zuverlaessig ueber ein
        einzelnes Ereignis, das den Rollover sonst anstossen wuerde)."""
        self._update_cost_periods()
        self.async_set_updated_data(self.data)
        self._save_soon()

    async def _daily_kwh_period_rollover(self) -> None:
        """Rollt die Tag/Woche/Monat/Jahr-kWh-Baselines (siehe
        _update_kwh_periods()) taeglich -- analog
        _daily_cost_period_rollover(), aus demselben Grund."""
        self._update_kwh_periods()
        self.async_set_updated_data(self.data)
        self._save_soon()

    async def _async_daily_house_period_rollover(self) -> None:
        """Rollt die Haus-Nutzungsprofil-Tages-Baseline (siehe
        _update_house_usage_profile()) taeglich -- analog
        _daily_kwh_period_rollover(), aus demselben Grund (der
        Hausverbrauch-Zaehlerstand allein loest sonst keinen Rollover aus,
        da er nicht ueber einen HA-State-Change-Listener beobachtet wird)."""
        self._update_house_usage_profile()
        self.async_set_updated_data(self.data)
        self._save_soon()

    async def _async_daily_vehicle_discharge_period_rollover(self) -> None:
        """Rollt die Live-SoC-Nutzungsprofil-Tages-Baseline (siehe
        _update_vehicle_discharge_profile()) taeglich -- analog
        _async_daily_house_period_rollover(). Anders als dort loest der
        zugrundeliegende Zaehler (vehicle_discharge_kwh_total) zwar bereits
        bei jedem SoC-Tick aus (siehe _update_vehicle_discharge()), aber nur
        dieser taegliche Rollover schreibt den abgeschlossenen Vortag
        tatsaechlich in die Wochentags-Eimer fort."""
        self._update_vehicle_discharge_profile()
        self._update_range_log()
        self.async_set_updated_data(self.data)
        self._save_soon()

    async def async_refresh_lts_data(self) -> None:
        """LTS-Summen des Odometer-Sensors abfragen fuer Perioden-Projektionen.
        Deltas der 'sum'-Werte ergeben gefahrene km pro Zeitraum."""
        odo_entity = self._opt(CONF_ODO_ENTITY)
        if not odo_entity:
            return
        try:
            from homeassistant.components.recorder import get_instance
            from homeassistant.components.recorder.statistics import statistics_during_period
        except ImportError:
            _LOGGER.debug("Recorder nicht verfuegbar, LTS-Abfrage uebersprungen")
            return

        now = dt_util.now()

        def _query(start_utc, end_utc):
            return statistics_during_period(
                self.hass, start_utc, end_utc, {odo_entity}, "hour", None, {"sum"}
            )

        def _first_sum(result):
            rows = result.get(odo_entity, [])
            return rows[0].get("sum") if rows else None

        def _last_sum(result):
            rows = result.get(odo_entity, [])
            return rows[-1].get("sum") if rows else None

        year_start = dt_util.as_utc(now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0))
        ago30 = dt_util.as_utc(now - timedelta(days=30))
        ago90  = dt_util.as_utc(now - timedelta(days=90))
        ago365 = dt_util.as_utc(now - timedelta(days=365))
        now_utc = dt_util.as_utc(now)

        try:
            instance = get_instance(self.hass)
            r_year  = await instance.async_add_executor_job(_query, year_start,       year_start + timedelta(hours=25))
            r_30d   = await instance.async_add_executor_job(_query, ago30,            ago30 + timedelta(hours=25))
            r_90d   = await instance.async_add_executor_job(_query, ago90,            ago90 + timedelta(hours=25))
            r_365d  = await instance.async_add_executor_job(_query, ago365,           ago365 + timedelta(hours=25))
            r_now   = await instance.async_add_executor_job(_query, now_utc - timedelta(hours=25), now_utc)

            lts = self.data.setdefault("odo_lts", {})
            sum_year  = _first_sum(r_year)
            sum_30d   = _first_sum(r_30d)
            sum_90d   = _first_sum(r_90d)
            sum_365d  = _first_sum(r_365d)
            sum_now   = _last_sum(r_now)

            if sum_year  is not None: lts["sum_year_start"] = sum_year
            if sum_30d   is not None: lts["sum_30d_ago"]    = sum_30d
            if sum_90d   is not None: lts["sum_90d_ago"]    = sum_90d
            if sum_365d  is not None: lts["sum_365d_ago"]   = sum_365d
            if sum_now   is not None: lts["sum_now"]        = sum_now

            _LOGGER.debug("LTS odo: year_start=%s 30d=%s 90d=%s 365d=%s now=%s", sum_year, sum_30d, sum_90d, sum_365d, sum_now)
        except Exception as exc:
            _LOGGER.debug("LTS-Abfrage fehlgeschlagen: %s", exc)

    @callback
    def _set_person_zone(self, raw) -> None:
        """raw ist der Zustand der konfigurierten CONF_GPS_ENTITY: bei
        person-/device_tracker entweder eine Zonen-Objekt-ID (z.B. "home")
        oder "not_home", falls in keiner Zone; bei einer beliebigen sensor-
        Entitaet ein beliebiger Text (z.B. ein vom Fahrzeug selbst gemeldeter
        Standortname). Wird nur zwischengespeichert -- der eigentliche
        Schnappschuss fuer Start-/Ziel-Ort-Vorschlag passiert in
        _run_trip_detection()."""
        self._person_zone = self._zone_friendly_name(raw)

    def _zone_friendly_name(self, raw: str) -> str:
        """Loest eine Zonen-Objekt-ID zu ihrem Anzeigenamen auf (z.B. "home"
        -> "Home"). Ohne passende Zone (z.B. "not_home", oder ein beliebiger
        sensor-Zustand ohne Zonen-Entsprechung) wird der Rohwert unveraendert
        zurueckgegeben -- so laesst sich z.B. ein sensor mit einem bereits
        lesbaren Ortsnamen direkt als Vorschlag nutzen."""
        zone_state = self.hass.states.get(f"zone.{raw}")
        if zone_state is not None:
            return zone_state.attributes.get("friendly_name", raw)
        return raw

    def _accumulate_verbrenner_price_interval(self, previous_value: Optional[float], now_km: Optional[float]) -> None:
        """Schliesst das km-Intervall ab, in dem `previous_value` als
        Kraftstoffpreis gegolten hat, gewichtet nach der in diesem
        Intervall tatsaechlich gefahrenen Strecke (NICHT nach verstrichener
        Zeit) -- siehe _verbrenner_price_average(). `now_km` ist
        _km_driven() (bereits einheitenkonvertiert, mi->km). Faellt aus,
        solange kein Kilometerstand bekannt ist."""
        if previous_value is None or now_km is None:
            return
        start_km = self.data.get("verbrenner_price_interval_start_km")
        if start_km is None:
            return
        delta = max(0.0, now_km - start_km)
        self.data["verbrenner_price_weighted_sum"] = (
            self.data.get("verbrenner_price_weighted_sum", 0.0) + previous_value * delta
        )
        self.data["verbrenner_price_weighted_km"] = self.data.get("verbrenner_price_weighted_km", 0.0) + delta

    def _verbrenner_price_average(self, live_value: Optional[float]) -> Optional[float]:
        """Km-gewichteter Durchschnitt aller bisher beobachteten Kraftstoff-
        Live-Preise seit Einrichtung -- verhindert, dass savings() nur den
        aktuellen Momentanwert auf die GESAMTE seit Einrichtung gefahrene
        Strecke anwendet. Km- statt Zeitgewichtung (siehe
        _accumulate_verbrenner_price_interval()): der Durchschnitt -- und
        damit die Ersparnis-Schaetzung -- soll sich nur bewegen, wenn
        tatsaechlich gefahren wird, nicht allein durch verstreichende Zeit
        oder neue Tankerkoenig-Preisticks waehrend das Fahrzeug steht
        (analog _home_price_average(), kWh- statt zeitgewichtet). Das noch
        offene Intervall (der aktuell gueltige Preis) wird bis zum
        aktuellen Kilometerstand mitgezaehlt, sonst wuerde die zuletzt
        gemeldete Aenderung nie einfliessen. Faellt auf den reinen
        Live-Wert zurueck, solange noch kein Intervall abgeschlossen ist
        oder kein Kilometerstand bekannt ist."""
        if live_value is None:
            return None
        weighted_sum = self.data.get("verbrenner_price_weighted_sum", 0.0)
        weighted_km = self.data.get("verbrenner_price_weighted_km", 0.0)
        start_km = self.data.get("verbrenner_price_interval_start_km")
        current_km = self._km_driven()
        if start_km is not None and current_km is not None:
            delta = max(0.0, current_km - start_km)
            weighted_sum += live_value * delta
            weighted_km += delta
        if weighted_km <= 0:
            return live_value
        return round(weighted_sum / weighted_km, 4)

    def _accumulate_home_price_interval(self, previous_value: Optional[float], wallbox_energy: Optional[float]) -> None:
        """Schliesst das kWh-Intervall ab, in dem `previous_value` als
        Heimstrompreis gegolten hat, gewichtet nach der in diesem Intervall
        tatsaechlich geladenen Energie (NICHT nach verstrichener Zeit) --
        siehe _home_price_average()."""
        if previous_value is None or wallbox_energy is None:
            return
        start_energy = self.data.get("home_price_interval_start_wallbox_energy")
        if start_energy is None:
            return
        delta = max(0.0, wallbox_energy - start_energy)
        self.data["home_price_weighted_energy_sum"] = (
            self.data.get("home_price_weighted_energy_sum", 0.0) + previous_value * delta
        )
        self.data["home_price_weighted_kwh"] = self.data.get("home_price_weighted_kwh", 0.0) + delta

    def _home_price_average(self, live_value: Optional[float]) -> Optional[float]:
        """kWh-gewichteter Durchschnitt des Heimstrompreises seit
        Einrichtung (siehe _accumulate_home_price_interval() fuer die
        Begruendung, warum kWh- statt Zeitgewichtung). Das noch offene
        Intervall (der aktuell gueltige Preis) wird bis zum aktuellen
        Wallbox-Zaehlerstand mitgezaehlt. Faellt auf den reinen Live-Wert
        zurueck, solange noch kein Intervall abgeschlossen ist oder kein
        Wallbox-Energiezaehler konfiguriert ist -- ohne Energie-Gewicht
        laesst sich kein sinnvoller Durchschnitt bilden."""
        if live_value is None:
            return None
        weighted_sum = self.data.get("home_price_weighted_energy_sum", 0.0)
        weighted_kwh = self.data.get("home_price_weighted_kwh", 0.0)
        start_energy = self.data.get("home_price_interval_start_wallbox_energy")
        if start_energy is not None and self._wallbox_energy is not None:
            delta = max(0.0, self._wallbox_energy - start_energy)
            weighted_sum += live_value * delta
            weighted_kwh += delta
        if weighted_kwh <= 0:
            return live_value
        return round(weighted_sum / weighted_kwh, 4)

    @callback
    def _set_verbrenner_price(self, raw) -> None:
        try:
            new_value = float(raw)
        except (ValueError, TypeError):
            return
        km = self._km_driven()
        self._accumulate_verbrenner_price_interval(self._verbrenner_price_live, km)
        self._verbrenner_price_live = new_value
        self.data["verbrenner_price_interval_start_km"] = km
        # Persistiert, damit ein Neustart nicht auf "unbekannt" zurueckfaellt,
        # bevor sich die Entitaet zum ersten Mal wieder meldet (siehe
        # async_setup(), das diesen Wert als Startwert wiederherstellt).
        self.data["verbrenner_price_last"] = self._verbrenner_price_live
        self.async_set_updated_data(self.data)
        self._save_soon()

    @callback
    def _set_home_price(self, raw) -> None:
        try:
            new_value = float(raw)
        except (ValueError, TypeError):
            return
        self._accumulate_home_price_interval(self._home_price_live, self._wallbox_energy)
        self._home_price_live = new_value
        self.data["home_price_interval_start_wallbox_energy"] = self._wallbox_energy
        # Persistiert, damit ein Neustart nicht auf "unbekannt" zurueckfaellt,
        # bevor sich die Entitaet zum ersten Mal wieder meldet (siehe
        # async_setup(), das diesen Wert als Startwert wiederherstellt).
        self.data["home_price_last"] = self._home_price_live
        self.async_set_updated_data(self.data)
        self._save_soon()

    def _home_connected(self) -> Optional[bool]:
        """Ob das Fahrzeug nachweislich am eigenen Ladepunkt angesteckt ist
        (ChargeSample.home_connected, siehe engine.py -- unterdrueckt
        faelschliche Fremdladungs-Erkennung durch BMS-Rebalancing nach
        Ladeende, Issue #7). Quellen in dieser Reihenfolge: optionaler
        wallbox_connected_entity (_wallbox_connected_override, vom Nutzer
        gesetzt und damit massgeblich), sonst evccs Ladepunkt-Feld
        "connected" des zustaendigen Loadpoints. None ohne beides oder
        solange der Zustand unbekannt ist (evcc nicht erreichbar) --
        ChargeDetector verhaelt sich dann wie bisher.

        Ist am evcc-Ladepunkt laut "vehicleName" ein ANDERES Fahrzeug
        angesteckt als dieses (Haushalt mit mehreren Fahrzeugen), sagt
        "connected" nichts ueber dieses Fahrzeug aus -> None statt True,
        damit eine echte Fremdladung dieses Fahrzeugs nicht unterdrueckt
        wird. Bewusst NICHT ueber CONF_PLUG_ENTITY (_plugged_in): der
        Stecker-Sensor ist auch an einer fremden Ladesaeule True."""
        if self._wallbox_connected_override is not None:
            return self._wallbox_connected_override
        loadpoint = self._current_loadpoint()
        if loadpoint is None:
            return None
        connected = loadpoint.get("connected")
        if not isinstance(connected, bool):
            return None
        if connected:
            plugged_vehicle = loadpoint.get("vehicleName")
            own_key = self._evcc_vehicle_api_key()
            if plugged_vehicle and own_key and plugged_vehicle != own_key:
                return None
        return connected

    async def _run_detection(self, fresh: bool = True) -> None:
        """`fresh`: True bei echter SoC-Meldung (_set_soc()), False beim
        periodischen Re-Feed des gecachten Werts (_periodic_check()), siehe
        ChargeSample.fresh."""
        if self._soc is None or self._detector is None:
            return
        sample = ChargeSample(
            ts=time.time(), soc=self._soc, home_charging=self._home, power_kw=self._power,
            plugged_in=self._plugged_in, home_connected=self._home_connected(),
            fresh=fresh,
        )
        event = self._detector.update(sample)
        # Verworfene Ladungen/Spruenge (Plausibilitaets-Checks) ins Ereignis-
        # protokoll -- sonst faellt eine echte Ladung bei einem zu grob
        # meldenden SoC komplett still durch (Issue #56).
        for rej in self._detector.pop_rejections():
            if self._reject_throttle.allow(rej, sample.ts):
                self._log_event("fremdladung_unplausibel", format_rejection(rej))
        self.data["detector_state"] = self._detector.get_state()
        self._check_soc_thresholds()
        # Push bei JEDEM SoC-Sample, nicht nur wenn dabei eine Fremdladung
        # abgeschlossen wird (das pusht selbst schon ueber _handle_pending()
        # unten) -- sonst wuerden Entitaeten, die vom live self._soc abhaengen
        # (z.B. range_estimate_km()), erst beim naechsten ZUFAELLIGEN Push
        # ueber einen anderen Trigger (Odometer-/Preis-Update) aktualisiert,
        # nicht beim eigentlichen SoC-Wechsel selbst.
        self.async_set_updated_data(self.data)
        self._save_soon()
        if event is not None:
            await self._handle_pending(event.as_dict())

    def _check_soc_thresholds(self) -> None:
        """Benachrichtigung, wenn der SoC waehrend eines laufenden
        Ladevorgangs (Heim- ODER Fremdladung) einen der konfigurierten
        Schwellenwerte ueberschreitet. Der Satz bereits gemeldeter
        Schwellen wird persistiert (ueberlebt einen HA-Neustart mitten in
        der Session) und erst zurueckgesetzt, sobald das Laden endet --
        ein erneuter Anstieg danach ist eine neue Session.

        Beim Start einer Session werden bereits erreichte Schwellen (SoC war
        schon vorher hoch, z.B. Einstecken bei 85 % mit Schwelle 80 %)
        sofort als "schon gemeldet" markiert statt eine Benachrichtigung
        auszuloesen -- sonst wuerden beim ersten Sample alle bis dahin
        erreichten Schwellen auf einmal nachtraeglich feuern, obwohl sie
        nicht gerade jetzt ueberschritten wurden."""
        thresholds = [int(v) for v in self._opt(CONF_SOC_THRESHOLDS, DEFAULT_SOC_THRESHOLDS)]
        if not thresholds or self._soc is None:
            return
        is_charging = bool(self._home) or self._detector.active
        was_charging = bool(self.data.get("soc_thresholds_was_charging"))
        if not is_charging:
            if was_charging:
                self.data["soc_thresholds_was_charging"] = False
            if self.data.get("soc_thresholds_notified"):
                self.data["soc_thresholds_notified"] = []
            return
        notified = set(self.data.get("soc_thresholds_notified") or [])
        if not was_charging:
            notified |= {t for t in thresholds if self._soc >= t}
            self.data["soc_thresholds_was_charging"] = True
        for t in sorted(thresholds):
            if t not in notified and self._soc >= t:
                notified.add(t)
                self.hass.async_create_task(self._notify_soc_threshold(t))
        self.data["soc_thresholds_notified"] = sorted(notified)

    async def _periodic_check(self, _now) -> None:
        """Stoesst _run_detection()/_run_trip_detection() auch ohne neue
        SoC-/Kilometerstand-Messung an, damit idle_timeout_s bei einem
        laenger unveraenderten Wert trotzdem greift (siehe Kommentar in
        async_setup).

        Fuettert zusaetzlich den zuletzt bekannten SoC-Wert erneut in
        _update_vehicle_discharge() -- ohne das koennte ein noch nicht
        bestaetigter Rueckgangs-Kandidat (siehe VEHICLE_DISCHARGE_CONFIRM_
        SECONDS) unbegrenzt in der Schwebe haengen bleiben, wenn das
        Fahrzeug (z.B. im Stand) einfach keinen weiteren SoC-Wert meldet --
        ein in der Praxis beobachteter Fall (Live-SoC-Sensor blieb
        stundenlang bei einer einzelnen unbestaetigten Buchung stehen,
        obwohl laengst genug Zeit vergangen war). Erneutes Einspeisen
        DESSELBEN, zwischenzeitlich unveraenderten Werts bestaetigt den
        Kandidaten dann -- mit dem ORIGINALEN pending_since (also dem
        richtigen Wochentag, siehe dortigen Docstring), nicht dem
        heutigen. Bei unveraendertem SoC ohne offenen Kandidaten ist der
        Aufruf ein reines No-op (reference_soc bleibt exakt gleich)."""
        self._recheck_plug()
        self._recheck_motor()
        await self._run_detection(fresh=False)
        await self._run_trip_detection()
        self._check_entity_health()
        self._check_urlaub_transition()
        self._check_evcc_vehicle_match_issue()
        if self._soc is not None:
            self._update_vehicle_discharge(self._soc)
            # Vollladung auch ohne neuen Messwert bestaetigen (siehe
            # _maybe_mark_vollladung_erreicht()).
            self._maybe_mark_vollladung_erreicht(self._soc, dt_util.utcnow().timestamp())
        await self._async_apply_evcc_mode_control()

    def _check_urlaub_transition(self) -> None:
        """Loggt den Uebergang von _urlaub_aktiv() (siehe dort), damit sich
        im Ereignisprotokoll nachvollziehen laesst, warum die evcc-Modus-
        Steuerung ueber einen Zeitraum nichts geschrieben hat (pausiert
        waehrend Urlaub, siehe _async_apply_evcc_mode_control()). Reiner
        Flanken-Trigger, analog _check_evcc_manual_mode_session_end()."""
        aktiv = self._urlaub_aktiv()
        war_aktiv = self.data.get("urlaub_aktiv_last")
        if war_aktiv is not None and war_aktiv != aktiv:
            self._log_event("urlaub_aktiviert" if aktiv else "urlaub_beendet", "")
        self.data["urlaub_aktiv_last"] = aktiv

    def _check_entity_health(self) -> None:
        """Repair-Issue anlegen/entfernen fuer konfigurierte Quell-Entitaeten,
        die seit mindestens _ENTITY_STALE_THRESHOLD_S unavailable/unknown
        oder entfernt sind -- macht den haeufigsten stillen Fehlerfall
        (Quelle liefert keine Werte mehr, abhaengige Berechnungen laufen
        unbemerkt auf veralteten Daten weiter, siehe z.B. die eRifter-SoC-
        Faelle) sichtbar, statt ihn nur in falschen Sensorwerten auftauchen
        zu lassen."""
        now = time.time()
        for conf_key in _HEALTH_MONITORED_KEYS:
            entity_id = self._opt(conf_key)
            issue_id = f"{self.entry.entry_id}_{conf_key}_unavailable"
            if not entity_id:
                # Feld nicht (mehr) konfiguriert -- ggf. verwaistes Issue aus
                # einer frueheren Konfiguration aufraeumen. Nur tatsaechlich
                # aufrufen, wenn hier je etwas getrackt war, sonst wuerde
                # jedes nie konfigurierte Feld bei jedem 60s-Tick unnoetig
                # async_delete_issue() aufrufen.
                was_tracked = self._entity_bad_since.pop(conf_key, None) is not None
                was_active = conf_key in self._entity_issue_active
                self._entity_issue_active.discard(conf_key)
                if was_tracked or was_active:
                    ir.async_delete_issue(self.hass, DOMAIN, issue_id)
                continue
            state = self.hass.states.get(entity_id)
            bad = state is None or state.state in ("unavailable", "unknown")
            if not bad:
                self._entity_bad_since.pop(conf_key, None)
                if conf_key in self._entity_issue_active:
                    self._entity_issue_active.discard(conf_key)
                    ir.async_delete_issue(self.hass, DOMAIN, issue_id)
                    self._log_event("problem_behoben", f"{entity_id} ({conf_key}) meldet wieder")
                continue
            since = self._entity_bad_since.setdefault(conf_key, now)
            if now - since >= _ENTITY_STALE_THRESHOLD_S and conf_key not in self._entity_issue_active:
                self._entity_issue_active.add(conf_key)
                ir.async_create_issue(
                    self.hass, DOMAIN, issue_id,
                    is_fixable=False,
                    severity=ir.IssueSeverity.WARNING,
                    translation_key=f"entity_unavailable_{conf_key}",
                    translation_placeholders={
                        "entity_id": entity_id,
                        "minuten": str(_ENTITY_STALE_THRESHOLD_S // 60),
                    },
                )
                self._log_event(
                    "problem_erkannt",
                    f"{entity_id} ({conf_key}) seit {_ENTITY_STALE_THRESHOLD_S // 60}min unavailable/unknown",
                )

    def _check_evcc_vehicle_match_issue(self) -> None:
        """Warnt per Repair-Issue, wenn _home_kwh() gerade auf die riskante
        Stufe-2-Rueckfalloption (evccs standortweite Lifetime-Ladeenergie-
        Statistik statt der praezisen Pro-Fahrzeug-Session-Summe)
        angewiesen ist, WEIL die automatische Fahrzeug-Zuordnung
        (_evcc_vehicle_key()) fehlgeschlagen ist -- Produktionsvorfall
        2026-09-27 (Issue #2, Jochen754): ohne diese Warnung fror
        savings_home_kwh_start faelschlich auf evccs komplette
        Installations-Lifetime-Energie ein, statt auf den Wert seit
        EV-Assistant-Einrichtung.

        Nur relevant, wenn CONF_EVCC_VEHICLE_NAME nicht explizit gesetzt
        ist (sonst liefert _evcc_vehicle_key() immer einen Treffer, kein
        Auto-Matching-Risiko) UND die Stufe-2-Bedingung aus _home_kwh()
        selbst ueberhaupt vorliegt (Wallbox-Energiezaehler konfiguriert,
        evcc liefert eine gueltige Lifetime-Statistik) -- sonst wuerde
        z.B. ein Single-Vehicle-Setup ganz ohne Wallbox-Energiezaehler
        (dort greift ohnehin nur Stufe 3, kein Risiko) grundlos gewarnt.
        Kein hartes Verwerfen: Stufe 2 ist manchmal legitim der einzig
        verfuegbare Wert (siehe _home_kwh()-Docstring), nur ein Hinweis
        mit Handlungsempfehlung (CONF_EVCC_VEHICLE_NAME manuell setzen)."""
        issue_id = f"{self.entry.entry_id}_evcc_vehicle_match_fallback"
        if self._evcc_vehicle_key() is not None:
            if self._evcc_vehicle_match_issue_active:
                self._evcc_vehicle_match_issue_active = False
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)
            return
        if not self._opt(CONF_WALLBOX_ENERGY_ENTITY) or self._evcc_state is None:
            return
        statistics = self._evcc_state.get("statistics") or {}
        value = (statistics.get("total") or {}).get("chargedKWh")
        if not isinstance(value, (int, float)):
            return
        if not self._evcc_vehicle_match_issue_active:
            self._evcc_vehicle_match_issue_active = True
            ir.async_create_issue(
                self.hass, DOMAIN, issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="evcc_vehicle_match_fallback",
            )
            self._log_event(
                "problem_erkannt",
                "evcc-Fahrzeug-Matching fehlgeschlagen, Fallback auf Standort-Statistik fuer Heimladen-kWh aktiv",
            )

    def _recheck_motor(self) -> None:
        """Analog _recheck_plug() oben, fuer den optionalen Motor-Sensor."""
        entity_id = self._opt(CONF_MOTOR_ENTITY)
        if not entity_id or self._motor_debouncer is None:
            return
        state = self.hass.states.get(entity_id)
        self._set_motor(state.state if state is not None else None)

    def _recheck_plug(self) -> None:
        """Fuehrt den SignalDebouncer auch ohne neues Stecker-Ereignis mit dem
        aktuellen Zeitstempel nach -- sonst wuerde eine laufende
        Bestaetigung (debounce_s) bei einem unveraendert anliegenden Rohwert
        NIE abschliessen, da HA bei unveraendertem Zustand kein neues
        state_changed-Ereignis feuert (analog der Begruendung fuer den
        periodischen idle_timeout_s-Check oben)."""
        entity_id = self._opt(CONF_PLUG_ENTITY)
        if not entity_id or self._plug_debouncer is None:
            return
        state = self.hass.states.get(entity_id)
        self._set_plug(state.state if state is not None else None)

    def _odo_km(self) -> Optional[float]:
        """Aktueller Kilometerstand in km, unabhaengig von der Quell-Einheit
        -- dieselbe Umrechnung wie in _km_driven()."""
        odo = self.data.get("odo")
        if odo is None:
            return None
        if self.data.get("odo_unit") == "mi":
            return odo * MILES_TO_KM
        return odo

    def _trip_avg_consumption_kwh(self) -> Optional[float]:
        """Durchschnittsverbrauch in kWh pro Fahrt ueber alle Fahrtenbuch-
        Eintraege mit bekanntem Verbrauch. Zwei Quellen pro Eintrag:
        importierte Fahrten liefern verbrauch_kwh direkt mit (siehe
        async_import_fahrtenbuch()); erkannte Fahrten haben stattdessen
        delta_soc (siehe _run_trip_detection()), woraus sich der Verbrauch
        wie bei der Ladewirkungsgrad-Kalibrierung ergibt: delta_soc% *
        nutzbare kWh. delta_soc ist beim Fahren negativ (SoC sinkt) -- auf
        >= 0 geklemmt, falls Rekuperation den SoC waehrend der Fahrt per
        saldo hat steigen lassen. None ohne einen einzigen Eintrag mit
        bekanntem Verbrauch.

        Berechnet aus zwei laufend gepflegten Lebenszeit-Summen (siehe
        engine.trip_consumption_contribution()/trip_avg_consumption_kwh_from_totals(),
        _apply_trip_baselines()) statt aus der vollen fahrten-Liste --
        seit der Fahrtenbuch/History-Archivierung (siehe const.py::
        FAHRTEN_MAX_MONATE) waechst diese Liste nicht mehr unbegrenzt mit,
        die Summen bleiben davon unberuehrt. Ergebnis wird pro
        _fahrten_version zwischengespeichert (siehe __init__)."""
        if self._trip_avg_cache is not None and self._trip_avg_cache[0] == self._fahrten_version:
            return self._trip_avg_cache[1]
        exact = self.data.get("trip_consumption_exact_totals") or {"sum_kwh": 0.0, "count": 0}
        deltasoc = self.data.get("trip_consumption_deltasoc_totals") or {"sum_frac": 0.0, "count": 0}
        usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        result = trip_avg_consumption_kwh_from_totals(
            exact.get("sum_kwh", 0.0), exact.get("count", 0),
            deltasoc.get("sum_frac", 0.0), deltasoc.get("count", 0),
            usable_kwh,
        )
        self._trip_avg_cache = (self._fahrten_version, result)
        return result

    async def _run_trip_detection(self) -> None:
        km = self._odo_km()
        if km is None or self._trip_detector is None:
            return
        was_active = self._trip_detector.active
        sample = TripSample(ts=time.time(), odo_km=km, driving=self._driving)
        event = self._trip_detector.update(sample)
        self.data["trip_detector_state"] = self._trip_detector.get_state()
        # Fahrtbeginn erkannt (idle -> aktiv): aktuelle Zone als Start-Ort-
        # Vorschlag sowie den aktuellen SoC als Start-SoC einfrieren, bevor
        # sich beide waehrend der Fahrt aendern. Sofort (nicht ueber
        # _save_soon() gebuendelt) persistiert, damit ein HA-Neustart
        # waehrend der Fahrt weder Vorschlag noch Start-SoC verliert (siehe
        # async_setup()) -- anders als der routinemaessige
        # trip_detector_state-Mirror unten heilt sich ein Verlust hier
        # NICHT selbst: faellt die Fahrt spaeter fertig, wuerden die
        # Start-Werte der VORHERIGEN Fahrt (oder None) uebernommen.
        if not was_active and self._trip_detector.active:
            # Startort-Vorschlag: Endort der zeitlich letzten erfassten Fahrt
            # (dort wurde das Fahrzeug zuletzt abgestellt), erst danach die
            # aktuelle Personenzone -- die kann bei verzoegerten Meldungen
            # schon nicht mehr stimmen (#95).
            self._trip_start_zone = (
                last_trip_end_ort(self.data.get("fahrten"), self.data.get("pending_trips")) or self._person_zone
            )
            self.data["trip_start_zone"] = self._trip_start_zone
            self._trip_start_soc = trip_start_soc(
                self.data.get("soc_history"), dt_util.utcnow().timestamp(), self._soc,
                self.data.get("last_trip_end_ts"), self.data.get("last_trip_end_soc"),
                TRIP_START_SOC_LOOKBACK_S,
            )
            self.data["trip_start_soc"] = self._trip_start_soc
            self._trip_start_temp = self._outside_temp
            self.data["trip_start_temp"] = self._trip_start_temp
            await self._save()
        else:
            self._save_soon()
        if event is not None:
            pend = event.as_dict()
            pend["start_ort_vorschlag"] = self._trip_start_zone
            pend["end_ort_vorschlag"] = self._person_zone
            if self._trip_start_soc is not None and self._soc is not None:
                pend["soc_start"] = round(self._trip_start_soc, 1)
                pend["soc_end"] = round(self._soc, 1)
                pend["delta_soc"] = round(self._soc - self._trip_start_soc, 1)
            if self._trip_start_temp is not None:
                pend["temp_start"] = round(self._trip_start_temp, 1)
            # Merkposten fuer _maybe_correct_last_trip_end_soc() -- siehe
            # dortigen Docstring: ein spaeter eintreffender SoC-Wert kann
            # diese Fahrt (egal ob noch offen oder schon bestaetigt, siehe
            # CONF_TRIP_AUTO_CONFIRM) nachtraeglich korrigieren.
            self.data["last_trip_start_ts"] = pend["start_ts"]
            self.data["last_trip_end_ts"] = pend.get("end_ts")
            self.data["last_trip_end_soc"] = pend.get("soc_end")
            await self._handle_pending_trip(pend)

    async def _record_efficiency_sample(self, sample: float) -> None:
        """Neue Effizienz-Stichprobe aus einer abgeschlossenen Heim-
        Ladesession. Sobald genug Stichproben vorliegen (EFF_MIN_SAMPLES),
        wird der gemessene Durchschnitt automatisch fuer alle weiteren
        Berechnungen verwendet (Detector direkt aktualisiert, kein Neustart
        noetig) — der manuelle charge_efficiency-Wert bleibt Fallback."""
        samples = list(self.data.get("efficiency_samples") or [])
        samples.append(sample)
        samples = samples[-EFF_MAX_SAMPLES:]
        self.data["efficiency_samples"] = samples
        if len(samples) >= EFF_MIN_SAMPLES:
            measured = average_efficiency(samples, EFF_MAX_SAMPLES)
            self.data["measured_efficiency"] = measured
            if measured is not None and self._detector is not None:
                self._detector.charge_efficiency = measured
        self._save_soon()
        self.async_set_updated_data(self.data)

    async def _record_home_capacity_sample(self, value: float) -> None:
        """Neue Kapazitaets-Stichprobe aus einer abgeschlossenen Heim-
        Ladesession mit ausreichend grossem SoC-Hub (siehe _set_home()/
        engine.home_capacity_sample()) -- neueste zuerst, analog "history"/
        "fahrten", damit battery_capacity_kwh() sie direkt mit den aus
        Fremdladungen abgeleiteten Stichproben nach Zeitstempel mischen
        kann."""
        samples = list(self.data.get("home_capacity_samples") or [])
        samples.insert(0, {"value": value, "ts": time.time()})
        self.data["home_capacity_samples"] = samples[:BATTERY_CAPACITY_HOME_MAX_STORED]
        self._home_capacity_version += 1
        self._save_soon()
        self.async_set_updated_data(self.data)

    async def _record_home_charge_pct(self, delta_soc: float) -> None:
        """Reiner SoC-Zuwachs (Prozentpunkte) einer abgeschlossenen Heim-
        Ladesession fuer equivalent_full_cycles() -- siehe _set_home() fuer
        die Berechnung. Nutzt denselben Versionszaehler wie
        _record_home_capacity_sample(), da beide am selben Session-Ende
        entstehen und coordinator.equivalent_full_cycles() ohnehin ueber
        alle Aenderungen an Heim-Ladedaten neu rechnen soll."""
        self.data["home_charge_pct_total"] = self.data.get("home_charge_pct_total", 0.0) + delta_soc
        self._home_capacity_version += 1
        self._save_soon()
        self.async_set_updated_data(self.data)

    async def _record_home_session(self, rec: dict) -> None:
        """Neuer Heim-Ladesessions-Record (evcc-Kennzahlen: kwh, optional
        solar_pct/kosten) fuer home_session_stats()/engine.home_session_
        solar_and_cost() -- siehe _set_home(). Neueste zuerst, analog
        "history"/"fahrten"; bewusst UNGEDECKELT (wie "history"), da hier
        -- anders als bei den rollierenden Kapazitaets-/Effizienz-
        Stichproben -- der Lebenszeit-Solaranteil/die Lebenszeit-Kosten
        interessieren, nicht nur ein rollierender Trend."""
        sessions = list(self.data.get("home_sessions") or [])
        if sessions and home_session_continues(sessions[0], rec):
            # Weiterer Zwischenstand derselben evcc-Session (kumulativ): den
            # vorigen Eintrag ersetzen, damit die Session nur einmal zaehlt.
            sessions[0] = rec
        else:
            sessions.insert(0, rec)
        self.data["home_sessions"] = sessions
        self._home_capacity_version += 1
        self._save_soon()
        self.async_set_updated_data(self.data)

    # ----- Event-/Persistenz-Logik ---------------------------------------
    async def _handle_pending(self, pend: dict) -> None:
        # config_entry_id im Event, damit Automationen (z.B. packages/
        # ev_assistant_ui.yaml) bei mehreren Fahrzeugen wissen, welche
        # Instanz die Fremdladung gemeldet hat. "pending" ist eine Liste
        # (mehrere gleichzeitig offene Fremdladungen moeglich, z.B. bei
        # zwei Ladestopps auf einem Roadtrip vor dem ersten Bestaetigen) —
        # neue Ladungen werden per merge_pending() angehaengt (oder mit der
        # letzten offenen zusammengefuehrt, siehe dort).
        pend["config_entry_id"] = self.entry.entry_id
        merge_pending(self.data.setdefault("pending", []), pend)
        self._log_event(
            "fremdladung_erkannt",
            f"SoC {pend.get('soc_start')}->{pend.get('soc_end')}%, "
            f"~{pend.get('energy_kwh')} kWh, Quelle: {pend.get('energy_source')}",
        )
        await self._save()
        self.hass.bus.async_fire(EVENT_PENDING, pend)
        await self._notify()
        self.async_set_updated_data(self.data)

    def _en(self) -> bool:
        """Siehe Notifications._en()."""
        return self._notifications._en()

    async def _notify(self) -> None:
        """Siehe Notifications._notify()."""
        return await self._notifications._notify()

    async def _push(self, event_key: str, title: str, message: str) -> None:
        """Siehe Notifications._push()."""
        return await self._notifications._push(event_key, title, message)

    async def _notify_soc_threshold(self, threshold: int) -> None:
        """Siehe Notifications._notify_soc_threshold()."""
        return await self._notifications._notify_soc_threshold(threshold)

    # ----- Fahrtenbuch -----------------------------------------------------
    async def _handle_pending_trip(self, pend: dict) -> None:
        """Analog _handle_pending() fuer Fremdladungen: "pending_trips" ist
        eine Liste (mehrere gleichzeitig offene, noch nicht bestaetigte
        Fahrten moeglich), neue Fahrten werden angehaengt, nie ueberschrieben
        -- AUSSER CONF_TRIP_AUTO_CONFIRM ist aktiv, dann direkt ins
        Fahrtenbuch uebernehmen (siehe const.py)."""
        pend["config_entry_id"] = self.entry.entry_id
        if self._opt(CONF_TRIP_AUTO_CONFIRM, DEFAULT_TRIP_AUTO_CONFIRM):
            rec = self._build_trip_record(pend, pend.get("start_ort_vorschlag"), pend.get("end_ort_vorschlag"))
            self._finalize_trip_record(rec)
            self._log_event("fahrt_erkannt", f"{pend.get('km')} km, automatisch bestaetigt")
            await self._save()
            self.hass.bus.async_fire(EVENT_TRIP_LOGGED, rec)
            self.async_set_updated_data(self.data)
            return
        self.data.setdefault("pending_trips", []).append(pend)
        self._log_event("fahrt_erkannt", f"{pend.get('km')} km, wartet auf Bestaetigung")
        await self._save()
        self.hass.bus.async_fire(EVENT_TRIP_PENDING, pend)
        await self._notify_trip()
        self.async_set_updated_data(self.data)

    async def _notify_trip(self) -> None:
        """Siehe Notifications._notify_trip()."""
        return await self._notifications._notify_trip()

    async def _dismiss_trip(self) -> None:
        """Siehe Notifications._dismiss_trip()."""
        return await self._notifications._dismiss_trip()

    async def _notify_tankerkoenig_unavailable(self) -> None:
        """Siehe Notifications._notify_tankerkoenig_unavailable()."""
        return await self._notifications._notify_tankerkoenig_unavailable()

    async def _dismiss_tankerkoenig_unavailable(self) -> None:
        """Siehe Notifications._dismiss_tankerkoenig_unavailable()."""
        return await self._notifications._dismiss_tankerkoenig_unavailable()

    def _build_trip_record(self, pend: dict, start_ort: Optional[str], end_ort: Optional[str]) -> dict:
        """Baut den Fahrtenbuch-Eintrag aus einer offenen Fahrt (siehe
        pend-Schema in _run_trip_detection()) -- gemeinsam genutzt von
        async_log_trip() (manuelle Bestaetigung) und _handle_pending_trip()
        (CONF_TRIP_AUTO_CONFIRM, siehe const.py). start_ort/end_ort leer
        (None/"") ist hier zulaessig -- anders als beim manuellen Bestaetigen
        ueber das Panel/den Service gibt es beim Auto-Confirm ohne
        CONF_GPS_ENTITY keinen anderen Wert."""
        rec = {
            "config_entry_id": self.entry.entry_id,
            "datum": self._local_date_of(pend["start_ts"]).isoformat(),
            "start_ts": pend["start_ts"], "end_ts": pend["end_ts"],
            "odo_start": pend["odo_start"], "odo_end": pend["odo_end"],
            "km": pend["km"], "start_ort": start_ort or "", "end_ort": end_ort or "",
            "erfasst_ts": int(time.time()),
        }
        if pend.get("temp_start") is not None:
            rec["temp_start"] = pend["temp_start"]
        if pend.get("soc_start") is not None:
            rec["soc_start"] = pend["soc_start"]
            rec["soc_end"] = pend.get("soc_end")
            rec["delta_soc"] = pend.get("delta_soc")
            if rec["delta_soc"] is not None:
                # Verbrauch aus SoC-Delta, analog _trip_avg_consumption_kwh() --
                # damit haben erkannte Fahrten wie importierte einen
                # verbrauch_kwh-Wert und die Panel-Historie kann ihn
                # einheitlich anzeigen. delta_soc ist beim Fahren negativ
                # (SoC sinkt); auf >= 0 geklemmt falls Rekuperation den SoC
                # waehrend der Fahrt per saldo hat steigen lassen.
                usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
                rec["verbrauch_kwh"] = round(max(0.0, -rec["delta_soc"]) / 100.0 * usable_kwh, 2)
                # Reine SoC-Delta-Schaetzung: bei WiCAN-Ausfall waehrend der
                # Fahrt (siehe soc.yaml) kann start_soc/end_soc eingefroren
                # sein statt live -- markiere unplausible Werte statt sie
                # kommentarlos anzuzeigen (siehe engine.is_plausible_trip_consumption).
                rec["verbrauch_unsicher"] = not is_plausible_trip_consumption(
                    rec["verbrauch_kwh"], rec["km"],
                    TRIP_CONSUMPTION_MIN_KWH_100KM, TRIP_CONSUMPTION_MAX_KWH_100KM,
                    TRIP_CONSUMPTION_CHECK_MIN_KM,
                )
        return rec

    def _apply_trip_baselines(self, rec: dict, sign: int, keep_urlaub: bool = False) -> None:
        """Pflegt die von der fahrten-Liste selbst unabhaengigen Lebenszeit-
        Baselines (Vollzyklen-Entladeanteil, Verbrauchsschnitt,
        Temperaturband-Schnitt, Wochentags-Profil) parallel zu
        "trip_totals" -- sign=+1 beim Bestaetigen/Importieren einer Fahrt,
        -1 beim Loeschen; async_edit_trip() ruft dies zweimal auf (-1 fuer
        den alten, +1 fuer den neuen Stand), analog dem bestehenden
        Delta-Muster bei "trip_totals". Reine HA-Verdrahtung -- die
        eigentliche Rechenlogik (was ein einzelner Eintrag beitraegt) steht
        in engine.py, siehe dort fuer die Begruendung, warum diese
        Baselines unabhaengig von einer spaeteren Archivierung/Kuerzung der
        fahrten-Liste dieselben Ergebnisse liefern wie die alte
        volle-Liste-Berechnung."""
        self.data["fahrten_discharge_pct_total"] = round(
            self.data.get("fahrten_discharge_pct_total", 0.0) + sign * trip_discharge_pct(rec), 4
        )
        contribution = trip_consumption_contribution(rec)
        if contribution is not None:
            kind, value = contribution
            field = "trip_consumption_exact_totals" if kind == "exact" else "trip_consumption_deltasoc_totals"
            sum_field = "sum_kwh" if kind == "exact" else "sum_frac"
            totals = self.data.setdefault(field, {sum_field: 0.0, "count": 0})
            totals[sum_field] = round(totals.get(sum_field, 0.0) + sign * value, 6)
            totals["count"] = max(0, totals.get("count", 0) + sign)
        temp_contribution = temp_bucket_contribution(rec, TEMP_BUCKET_BOUNDARIES)
        if temp_contribution is not None:
            bucket_key, kwh, km = temp_contribution
            buckets = self.data.setdefault("temp_bucket_totals", {})
            entry = buckets.setdefault(bucket_key, {"sum_kwh": 0.0, "sum_km": 0.0, "count": 0})
            entry["sum_kwh"] = round(entry.get("sum_kwh", 0.0) + sign * kwh, 4)
            entry["sum_km"] = round(entry.get("sum_km", 0.0) + sign * km, 2)
            entry["count"] = max(0, entry.get("count", 0) + sign)
            if entry["count"] <= 0:
                buckets.pop(bucket_key, None)
        ts = rec.get("start_ts")
        weekday_parts = trip_weekday_kwh_parts(rec)
        if weekday_parts is not None and ts is not None:
            trip_date = dt_util.as_local(dt_util.utc_from_timestamp(ts)).date()
            weekday = trip_date.weekday()
            # "weekday_applied" wird EINMALIG bei sign>0 (Buchung/Erst-
            # Bestaetigung) ermittelt und auf dem Record eingefroren -- kind
            # +Wert wie tatsaechlich verbucht (nach Urlaubsausschluss/
            # Ausreisser-Daempfung, siehe _urlaub_aktiv()/
            # clamp_weekday_contribution()). sign<0 (Loeschen/Edit-Rueck-
            # nahme) liest diesen eingefrorenen Stand zurueck statt live neu
            # zu ermitteln -- beide haengen von aktuell-veraenderlichem
            # Zustand (Urlaubsschalter, aktueller Wochentags-Schnitt) ab,
            # ohne das Einfrieren waere eine Ruecknahme nicht mehr exakt zu
            # dem, was urspruenglich gebucht wurde. Records von VOR
            # Einfuehrung dieses Felds (kein "weekday_applied"-Key) fallen
            # bei sign<0 auf den rohen weekday_parts-Wert zurueck -- exakt
            # das, was fuer sie damals unbedingt gebucht wurde.
            if sign > 0:
                # keep_urlaub: erneutes Buchen eines schon gebuchten Eintrags
                # (async_set_sonderfahrt()) behaelt den damals eingefrorenen
                # Urlaubsstand, statt ihn am heutigen Schalter neu zu bewerten.
                urlaub = (
                    bool(rec.get("urlaub")) if keep_urlaub and "urlaub" in rec
                    else (
                        self._urlaub_schalter_an() or self._urlaub_tag(trip_date)
                        or self._urlaub_zeit(float(ts))
                    )
                )
                rec["urlaub"] = urlaub
                # Sonderfahrt (Nutzerwunsch, siehe async_set_sonderfahrt()):
                # wie Urlaub aus dem Wochentags-Profil ausgenommen, aber nur
                # diese eine Fahrt, nicht der ganze Tag.
                if urlaub or rec.get("sonderfahrt"):
                    applied = None
                else:
                    kind, raw_value = weekday_parts
                    avg_kwh = (self.usage_profile() or {}).get(weekday)
                    applied_value = clamp_weekday_contribution(
                        kind, raw_value, avg_kwh, OUTLIER_DAMPING_FACTOR,
                        self._vehicle_avg_consumption_kwh_per_100km(),
                    )
                    applied = [kind, applied_value]
                rec["weekday_applied"] = applied
                effective = applied
            elif "weekday_applied" in rec:
                effective = rec.get("weekday_applied")
            else:
                effective = list(weekday_parts)
            if effective is not None:
                kind, value = effective
                weekday_field = "weekday_kwh_exact_totals" if kind == "exact" else "weekday_km_est_totals"
                weekday_totals = self.data.setdefault(weekday_field, {})
                key = str(weekday)
                weekday_totals[key] = round(weekday_totals.get(key, 0.0) + sign * value, 4)
        if sign > 0 and ts is not None:
            first_ts = self.data.get("fahrtenbuch_first_ts")
            if first_ts is None or ts < first_ts:
                self.data["fahrtenbuch_first_ts"] = ts

    def _apply_charge_baselines(self, rec: dict, sign: int) -> None:
        """Analog _apply_trip_baselines(), fuer Fremdladungen ("history"):
        Vollzyklen-Ladeanteil sowie die AC/DC- und Anbieter-Baselines
        (siehe engine.apply_ac_dc_delta()/apply_anbieter_delta())."""
        self.data["history_charge_pct_total"] = round(
            self.data.get("history_charge_pct_total", 0.0) + sign * charge_pct_of_history_entry(rec), 4
        )
        self.data["ac_dc_totals"] = apply_ac_dc_delta(self.data.get("ac_dc_totals") or {}, rec, sign, AC_MAX_KW)
        self.data["anbieter_totals"] = apply_anbieter_delta(self.data.get("anbieter_totals") or {}, rec, sign)

    def _migrate_lifetime_baselines(self) -> bool:
        """Einmalige Ruecksicherung der Lebenszeit-Baselines (siehe
        _apply_trip_baselines()/_apply_charge_baselines()) aus der beim
        Upgrade bereits vorhandenen VOLLEN fahrten/history-Liste -- MUSS vor
        der ersten Archivierung/Kuerzung gelaufen sein (siehe
        _async_truncate_lifetime_lists()), sonst wuerden aeltere
        Bestandsdaten beim ersten Kuerzen ersatzlos aus diesen Kennzahlen
        verschwinden. Ein persistiertes Flag verhindert ein erneutes (und
        dann falsches, doppelt zaehlendes) Nachrechnen bei jedem weiteren
        Neustart. Gibt True zurueck, wenn die Migration gerade eben
        gelaufen ist (der Aufrufer muss dann sofort speichern, siehe
        async_setup()) -- False, wenn sie (typischerweise) bereits vorher
        gelaufen war."""
        if self.data.get("lifetime_baselines_migrated"):
            return False
        for rec in self.data.get("fahrten") or []:
            self._apply_trip_baselines(rec, 1)
        for rec in self.data.get("history") or []:
            self._apply_charge_baselines(rec, 1)
        self.data["lifetime_baselines_migrated"] = True
        return True

    def _migrate_wartung_zeit_einheiten(self) -> bool:
        """Siehe Maintenance._migrate_wartung_zeit_einheiten()."""
        return self._maintenance._migrate_wartung_zeit_einheiten()

    def _migrate_home_sessions_wh(self) -> bool:
        """Einmalige Migration bestehender home_sessions: evccs
        "sessionEnergy" ist in Wh, wurde aber bis 0.99.26 unveraendert als
        "kwh" gespeichert (z.B. 250.0 bei 0.02 EUR Kosten = 0.25 kWh). Das
        verfaelschte engine.home_session_solar_and_cost()["preis_je_kwh"]
        (Kosten / "kWh"-Summe) um Faktor 1000 nach unten. Alle bisher
        gespeicherten Eintraege stammen aus dem direkten evcc-Zugriff (also
        Wh), eine Heuristik pro Eintrag ist daher unnoetig und waere bei
        kleinen Sessions sogar mehrdeutig. NICHT idempotent -- deshalb das
        Flag "home_sessions_wh_migrated". Frische Installationen ohne
        Sessions werden nur markiert. Gibt True zurueck, wenn sich etwas
        geaendert hat (Aufrufer muss dann sofort speichern, siehe
        async_setup())."""
        if self.data.get("home_sessions_wh_migrated"):
            return False
        for rec in self.data.get("home_sessions") or []:
            kwh = rec.get("kwh") if isinstance(rec, dict) else None
            if isinstance(kwh, (int, float)) and not isinstance(kwh, bool):
                rec["kwh"] = round(kwh / 1000.0, 3)
        self.data["home_sessions_wh_migrated"] = True
        self._home_capacity_version += 1
        return True

    def _migrate_wartung_erledigt_anzahl(self) -> bool:
        """Siehe Maintenance._migrate_wartung_erledigt_anzahl()."""
        return self._maintenance._migrate_wartung_erledigt_anzahl()

    def _migrate_wartung_hu_typ(self) -> bool:
        """Siehe Maintenance._migrate_wartung_hu_typ()."""
        return self._maintenance._migrate_wartung_hu_typ()

    def _migrate_wartung_hu_name(self) -> bool:
        """Siehe Maintenance._migrate_wartung_hu_name()."""
        return self._maintenance._migrate_wartung_hu_name()

    def _migrate_verbrenner_price_weighting(self) -> bool:
        """Einmalige Migration von zeitgewichteter auf km-gewichtete
        Durchschnittsbildung des Kraftstoffpreises (siehe
        _verbrenner_price_average()) -- der alte zeitgewichtete Akkumulator
        liess die Ersparnis-Schaetzung auch bei stehendem Fahrzeug wandern,
        weil das offene Preis-Intervall bis JETZT statt bis zur naechsten
        tatsaechlichen Fahrt mitgezaehlt wurde. Die alte, zeitbasierte
        Summe laesst sich nicht sinnvoll in eine km-basierte umrechnen
        (dafuer fehlt die Historie "wie viel km je Preisintervall") -- der
        Akkumulator startet daher einmalig bei null, mit dem aktuellen
        Kilometerstand als neuem Intervall-Start. Idempotent OHNE eigenes
        Flag: die alten Schluessel (verbrenner_price_weighted_seconds/
        _interval_start_ts) werden entfernt, ein zweiter Lauf findet sie
        also nicht mehr vor."""
        if (
            "verbrenner_price_weighted_seconds" not in self.data
            and "verbrenner_price_interval_start_ts" not in self.data
        ):
            return False
        self.data.pop("verbrenner_price_weighted_seconds", None)
        self.data.pop("verbrenner_price_interval_start_ts", None)
        self.data["verbrenner_price_weighted_sum"] = 0.0
        self.data["verbrenner_price_weighted_km"] = 0.0
        self.data["verbrenner_price_interval_start_km"] = self._km_driven()
        return True

    def _repair_negative_house_days(self) -> bool:
        """Entfernt negative Tageswerte aus "house_weekday_days": ein
        Hausverbrauch kann nicht negativ sein, solche Eintraege stammen aus
        einem Zaehler-Rueckgang (z. B. der Formelaenderung am Hausverbrauchs-
        Sensor) und haben zusammen mit der frueheren Ausreisser-Daempfung
        den Wochentag vergiftet (siehe engine.clamp_weekday_contribution()).
        Idempotent: ohne negative Eintraege passiert nichts. True, wenn etwas
        entfernt wurde (Aufrufer speichert dann)."""
        days = self.data.get("house_weekday_days")
        if not days:
            return False
        repaired, removed = drop_negative_weekday_days(days)
        if not removed:
            return False
        self.data["house_weekday_days"] = repaired
        self._log_event("hausprofil_repariert", f"{removed} negative Tageswerte aus dem Hausnutzungsprofil entfernt")
        return True

    def _migrate_weekday_usage_windows(self) -> bool:
        """Einmalige Migration von den alten Lebenszeit-Skalar-Akkumulatoren
        (Summe + Tageszaehler je Wochentag, "*_weekday_kwh_totals"/
        "*_weekday_day_counts") auf das Sliding-Window-Modell (siehe
        engine.append_recent_weekday_day()/weekday_profile_from_recent_
        days(), USAGE_PROFILE_WINDOW_DAYS) -- fuer sowohl das Haus- als
        auch das Fahrzeug-(Live-SoC-)Nutzungsprofil. Der alte Lebenszeit-
        Schnitt passte sich nur sehr langsam an geaendertes Nutzungs-
        verhalten an (z.B. neuer Arbeitsweg, saisonale Aenderung); das neue
        Fenster gewichtet die zuletzt beobachteten Vorkommen eines
        Wochentags staerker.

        Um bestehenden Installationen NICHT ihre gesamte Historie zu
        nehmen (das waere ein unnoetiger, rein durch einen internen Umbau
        verursachter Bootstrap-Gap -- anders als der bewusst akzeptierte
        Fahrtenbuch-Fallback-Wegfall, siehe _effective_vehicle_usage_
        profile()), wird je Wochentag mit vorhandenen Alt-Daten EIN
        synthetischer Startwert (der alte Lebenszeit-Schnitt) als erster
        Fenster-Eintrag uebernommen, datiert auf "gestern". So faellt er
        als erstes aus dem Fenster, sobald genug echte neue Beobachtungen
        vorliegen, statt dauerhaft mitzuwiegen.

        Idempotent OHNE eigenes Flag: die alten Schluessel werden entfernt
        (bzw. das durch das Sliding-Window ersetzte, nicht mehr gelesene
        "vehicle_discharge_events"-Log ebenfalls, siehe
        _book_vehicle_discharge_weekday()), ein zweiter Lauf findet sie
        also nicht mehr vor."""
        old_keys = (
            "house_weekday_kwh_totals", "house_weekday_day_counts",
            "vehicle_discharge_weekday_kwh_totals", "vehicle_discharge_weekday_day_counts",
            "vehicle_discharge_events",
        )
        if not any(k in self.data for k in old_keys):
            return False
        marker_date = (dt_util.now().date() - timedelta(days=1)).isoformat()
        for totals_key, counts_key, days_key in (
            ("house_weekday_kwh_totals", "house_weekday_day_counts", "house_weekday_days"),
            (
                "vehicle_discharge_weekday_kwh_totals",
                "vehicle_discharge_weekday_day_counts",
                "vehicle_discharge_weekday_days",
            ),
        ):
            totals = self.data.pop(totals_key, None) or {}
            counts = self.data.pop(counts_key, None) or {}
            avg_profile = house_weekday_usage_profile(totals, counts) or {}
            days = dict(self.data.get(days_key) or {})
            for weekday, avg_kwh in avg_profile.items():
                days = append_recent_weekday_day(days, weekday, marker_date, avg_kwh, USAGE_PROFILE_WINDOW_DAYS)
            self.data[days_key] = days
        self.data.pop("vehicle_discharge_events", None)
        return True

    def _finalize_trip_record(self, rec: dict) -> None:
        self.data.setdefault("fahrten", []).insert(0, rec)
        totals = self.data.setdefault("trip_totals", {"km": 0.0, "count": 0})
        totals["km"] = round(totals.get("km", 0.0) + rec["km"], 2)
        totals["count"] = totals.get("count", 0) + 1
        self._apply_trip_baselines(rec, 1)
        self._fahrten_version += 1

    async def async_log_trip(self, start_ort: str, end_ort: str, start_ts: Optional[float] = None) -> None:
        """Bestaetigt eine offene Fahrt mit Start-/Zielort. Bei mehreren
        gleichzeitig offenen waehlt `start_ts` die gemeinte aus; ohne Angabe
        die aelteste (FIFO). Anders als async_log_charge gibt es KEINEN
        Fallback auf einen manuellen Einzeleintrag ohne offene Fahrt --
        odo_start/odo_end/km stammen ausschliesslich aus der Erkennung."""
        pending_list = list(self.data.get("pending_trips") or [])
        pend = pop_pending(pending_list, start_ts)
        if pend is None:
            _LOGGER.warning("ev_assistant: keine offene Fahrt zum Bestaetigen gefunden")
            return
        self.data["pending_trips"] = pending_list

        rec = self._build_trip_record(pend, start_ort, end_ort)
        self._finalize_trip_record(rec)
        self._log_event("fahrt_bestaetigt", f"{rec.get('km')} km")
        await self._save()
        self.hass.bus.async_fire(EVENT_TRIP_LOGGED, rec)
        if pending_list:
            await self._notify_trip()
        else:
            await self._dismiss_trip()
        self.async_set_updated_data(self.data)

    async def async_discard_trip(self, start_ts: Optional[float] = None) -> None:
        """Verwirft eine offene Fahrt. Bei mehreren gleichzeitig offenen
        waehlt `start_ts` die gemeinte aus; ohne Angabe die aelteste (FIFO)."""
        pending_list = list(self.data.get("pending_trips") or [])
        discarded = pop_pending(pending_list, start_ts)
        self.data["pending_trips"] = pending_list
        if discarded is not None:
            self._log_event("fahrt_verworfen", f"{discarded.get('km')} km")
        await self._save()
        if pending_list:
            await self._notify_trip()
        else:
            await self._dismiss_trip()
        self.async_set_updated_data(self.data)

    async def async_edit_trip(
        self,
        erfasst_ts: int,
        start_ort: Optional[str] = None,
        end_ort: Optional[str] = None,
        start_ts: Optional[float] = None,
        end_ts: Optional[float] = None,
        km: Optional[float] = None,
        odo_start: Optional[float] = None,
        odo_end: Optional[float] = None,
        soc_start: Optional[float] = None,
        soc_end: Optional[float] = None,
        verbrauch_kwh: Optional[float] = None,
    ) -> bool:
        """Korrigiert einen bereits bestaetigten Fahrtenbuch-Eintrag --
        alle Felder optional, nur mitgegebene Werte werden geaendert. Bei
        Aenderung von km wird trip_totals["km"] um die Differenz angepasst
        (nicht neu aus der Historie berechnet, analog async_edit_charge()).
        Aendern sich soc_start/soc_end, wird delta_soc neu berechnet, und
        verbrauch_kwh (falls nicht explizit mitgegeben) daraus neu
        abgeleitet -- dieselbe Formel wie in async_log_trip(). Aendert sich
        start_ts, wird "datum" (fuer den CSV-Export) daraus neu abgeleitet,
        analog async_log_trip(). Gibt False zurueck, wenn kein Eintrag mit
        erfasst_ts gefunden wurde."""
        fahrten = self.data.get("fahrten") or []
        for rec in fahrten:
            if rec.get("erfasst_ts") == erfasst_ts:
                old_rec = dict(rec)
                if start_ort is not None:
                    rec["start_ort"] = start_ort
                if end_ort is not None:
                    rec["end_ort"] = end_ort
                if start_ts is not None:
                    rec["start_ts"] = start_ts
                    rec["datum"] = self._local_date_of(start_ts).isoformat()
                if end_ts is not None:
                    rec["end_ts"] = end_ts
                if km is not None:
                    old_km = rec.get("km", 0.0)
                    rec["km"] = round(float(km), 2)
                    totals = self.data.setdefault("trip_totals", {"km": 0.0, "count": 0})
                    totals["km"] = round(totals.get("km", 0.0) - old_km + rec["km"], 2)
                if odo_start is not None:
                    rec["odo_start"] = round(float(odo_start), 2)
                if odo_end is not None:
                    rec["odo_end"] = round(float(odo_end), 2)
                if soc_start is not None:
                    rec["soc_start"] = round(float(soc_start), 1)
                if soc_end is not None:
                    rec["soc_end"] = round(float(soc_end), 1)
                if soc_start is not None or soc_end is not None:
                    if rec.get("soc_start") is not None and rec.get("soc_end") is not None:
                        rec["delta_soc"] = round(rec["soc_end"] - rec["soc_start"], 1)
                        if verbrauch_kwh is None:
                            usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
                            rec["verbrauch_kwh"] = round(max(0.0, -rec["delta_soc"]) / 100.0 * usable_kwh, 2)
                            rec["verbrauch_unsicher"] = not is_plausible_trip_consumption(
                                rec["verbrauch_kwh"], rec.get("km"),
                                TRIP_CONSUMPTION_MIN_KWH_100KM, TRIP_CONSUMPTION_MAX_KWH_100KM,
                            )
                if verbrauch_kwh is not None:
                    # Explizit angegebener Verbrauch (z.B. reale Werte aus der
                    # Fahrzeug-App) gilt als bestaetigt -- kein Delta-Schaetzwert
                    # mehr, daher kein Unsicher-Flag.
                    rec["verbrauch_kwh"] = round(float(verbrauch_kwh), 2)
                    rec["verbrauch_unsicher"] = False
                self._apply_trip_baselines(old_rec, -1)
                self._apply_trip_baselines(rec, 1)
                self._fahrten_version += 1
                await self._save()
                self.hass.bus.async_fire(EVENT_TRIP_EDITED, rec)
                self.async_set_updated_data(self.data)
                return True
        return False

    async def async_delete_trip(self, erfasst_ts: int) -> bool:
        """Loescht einen bereits bestaetigten Fahrtenbuch-Eintrag
        vollstaendig (z.B. eine faelschlich erkannte Fahrt) -- analog
        async_delete_charge(). Passt trip_totals um den geloeschten Betrag
        an. Gibt False zurueck, wenn kein Eintrag mit erfasst_ts gefunden
        wurde. Nicht rueckgaengig zu machen."""
        fahrten = self.data.get("fahrten") or []
        for i, rec in enumerate(fahrten):
            if rec.get("erfasst_ts") == erfasst_ts:
                fahrten.pop(i)
                totals = self.data.setdefault("trip_totals", {"km": 0.0, "count": 0})
                totals["km"] = round(totals.get("km", 0.0) - rec["km"], 2)
                totals["count"] = max(0, totals.get("count", 0) - 1)
                self._apply_trip_baselines(rec, -1)
                self._fahrten_version += 1
                await self._save()
                self.hass.bus.async_fire(EVENT_TRIP_DELETED, rec)
                self.async_set_updated_data(self.data)
                return True
        return False


    async def async_simulate_trip(self, km: float) -> None:
        odo = self._odo_km() or 0.0
        now = int(time.time())
        pend = {
            "start_ts": now - 1800, "end_ts": now,
            "odo_start": round(odo, 2), "odo_end": round(odo + km, 2),
            "km": round(km, 2),
        }
        await self._handle_pending_trip(pend)

    # ----- Import / Export / Backup (Umsetzung in data_transfer.py) --------
    def _sonderfahrt_kwh(self, rec: dict) -> float:
        """Verbrauch einer Fahrt fuers Live-SoC-Profil: verbrauch_kwh, sonst
        aus km und dem Fahrzeug-Schnitt geschaetzt, sonst 0."""
        kwh = rec.get("verbrauch_kwh")
        if kwh is not None:
            return max(0.0, float(kwh))
        km, avg = rec.get("km"), self._vehicle_avg_consumption_kwh_per_100km()
        if km and avg:
            return round(float(km) * float(avg) / 100.0, 2)
        return 0.0

    async def async_set_sonderfahrt(self, erfasst_ts: int, aktiv: bool = True) -> bool:
        """Markiert einen bestaetigten Fahrtenbuch-Eintrag als Sonderfahrt
        (z.B. eine ungewoehnlich lange Fahrt an einem Dienstag) oder nimmt die
        Markierung zurueck. Nur diese Fahrt faellt aus den Wochentags-
        Profilen, nicht der ganze Tag (anders als der Urlaubsschalter bzw.
        async_apply_vehicle_discharge_urlaub_since()):

        - Fahrtenbuch-Profil: wie Urlaub (weekday_applied=None, siehe
          _apply_trip_baselines()), ebenso die Abfahrtszeiten
          (engine.departures_from_trips()).
        - Live-SoC-Profil (vehicle_discharge_weekday_days): der Verbrauch der
          Fahrt wird vom Tageseintrag abgezogen. Er stammt aus dem
          Fahrtenbuch (verbrauch_kwh), ist also eine Naeherung des gebuchten
          Wertes. War er beim Markieren noch nicht (voll) im Tageseintrag,
          bleibt der Rest als offener Abzug stehen
          ("vehicle_discharge_abzug_offen") und wird bei der naechsten Buchung
          dieses Tages verrechnet. Das Zuruecknehmen bucht den Betrag zurueck.

        Idempotent. Gibt False zurueck, wenn kein Eintrag mit erfasst_ts
        gefunden wurde."""
        for rec in self.data.get("fahrten") or []:
            if rec.get("erfasst_ts") != erfasst_ts:
                continue
            if bool(rec.get("sonderfahrt")) == bool(aktiv):
                return True
            old_rec = dict(rec)
            self._apply_trip_baselines(old_rec, -1)
            if aktiv:
                rec["sonderfahrt"] = True
            else:
                rec.pop("sonderfahrt", None)
            self._apply_trip_baselines(rec, 1, keep_urlaub=True)
            ts = rec.get("start_ts")
            if ts is not None:
                self._sonderfahrt_live_umbuchen(rec, dt_util.as_local(dt_util.utc_from_timestamp(ts)).date(), aktiv)
            self._log_event(
                "sonderfahrt_markiert" if aktiv else "sonderfahrt_zurueckgenommen",
                f"{rec.get('km')} km, {rec.get('datum')}",
            )
            self._fahrten_version += 1
            await self._save()
            self.hass.bus.async_fire(EVENT_TRIP_EDITED, rec)
            self.async_set_updated_data(self.data)
            return True
        return False

    def _sonderfahrt_live_umbuchen(self, rec: dict, day: date, aktiv: bool) -> None:
        """Live-SoC-Teil von async_set_sonderfahrt() (siehe dort)."""
        date_iso = day.isoformat()
        offen = dict(self.data.get("vehicle_discharge_abzug_offen") or {})
        # Alte offene Abzuege (ausserhalb des Fensters) nicht ewig mitschleppen.
        grenze = (dt_util.now().date() - timedelta(days=USAGE_PROFILE_WINDOW_DAYS * 7)).isoformat()
        offen = {d: v for d, v in offen.items() if d >= grenze}
        if aktiv:
            kwh = self._sonderfahrt_kwh(rec)
            rec["sonderfahrt_abzug_kwh"] = round(kwh, 2)
            if kwh > 0.0:
                days, genommen = deduct_weekday_day(self.data.get("vehicle_discharge_weekday_days"), date_iso, kwh)
                self.data["vehicle_discharge_weekday_days"] = days
                if kwh - genommen > 0.005:
                    offen[date_iso] = round(offen.get(date_iso, 0.0) + kwh - genommen, 4)
        else:
            kwh = float(rec.pop("sonderfahrt_abzug_kwh", 0.0) or 0.0)
            storniert = min(offen.get(date_iso, 0.0), kwh)
            if storniert > 0.0:
                offen[date_iso] = round(offen[date_iso] - storniert, 4)
                if offen[date_iso] <= 0.005:
                    offen.pop(date_iso, None)
            zurueck = round(kwh - storniert, 2)
            weekday_days = self.data.get("vehicle_discharge_weekday_days") or {}
            hat_eintrag = any(e["date"] == date_iso for v in weekday_days.values() for e in v)
            if zurueck > 0.0 and hat_eintrag:
                self.data["vehicle_discharge_weekday_days"] = append_recent_weekday_day(
                    weekday_days, day.weekday(), date_iso, zurueck, USAGE_PROFILE_WINDOW_DAYS
                )
        self.data["vehicle_discharge_abzug_offen"] = offen
        self._sonderfahrt_heute_basis(rec, day, aktiv)

    def _sonderfahrt_heute_basis(self, rec: dict, day: date, aktiv: bool) -> None:
        """Haelt den "heute verbraucht"-Stand des Live-SoC-Zaehlers (siehe
        _vehicle_discharge_kwh_used_today(), Grundlage von "Rest heute") frei
        von Sonderfahrten: ist `day` heute, wandert die Tages-Baseline um den
        Verbrauch der Fahrt nach oben (Markieren) bzw. wieder zurueck
        (Zuruecknehmen). Der gemerkte Betrag steht in
        rec["sonderfahrt_basis_kwh"], damit nur zurueckgenommen wird, was
        wirklich verschoben wurde."""
        if aktiv:
            kwh = float(rec.get("sonderfahrt_abzug_kwh") or 0.0)
            if kwh <= 0.0 or day != dt_util.now().date():
                return
            periods = self.data.get("vehicle_discharge_periods") or {}
            entry = periods.get("day")
            if not entry or entry.get("key") not in (None, self._period_keys()["day"]):
                return
            entry["kwh"] = round(float(entry["kwh"]) + kwh, 4)
            rec["sonderfahrt_basis_kwh"] = round(kwh, 2)
        else:
            kwh = float(rec.pop("sonderfahrt_basis_kwh", 0.0) or 0.0)
            entry = (self.data.get("vehicle_discharge_periods") or {}).get("day")
            if kwh > 0.0 and entry and entry.get("key") in (None, self._period_keys()["day"]):
                entry["kwh"] = round(float(entry["kwh"]) - kwh, 4)

    async def async_import_fahrtenbuch(self, trips: list) -> int:
        """Importiert historische Fahrten aus einer Fremdquelle (Format und
        Verhalten: siehe DataTransfer.import_fahrtenbuch()). Gibt die Anzahl
        neu importierter Fahrten zurueck."""
        return await self._transfer.import_fahrtenbuch(trips)

    async def async_export_fahrtenbuch(self) -> dict:
        """Exportiert das gesamte Fahrtenbuch als CSV nach www/ (siehe
        DataTransfer.export_fahrtenbuch())."""
        return await self._transfer.export_fahrtenbuch()

    async def async_export_event_log(self) -> dict:
        """Exportiert das Ereignisprotokoll als Text nach www/ (siehe
        DataTransfer.export_event_log())."""
        return await self._transfer.export_event_log()

    async def async_export_backup(self) -> dict:
        """Exportiert den kompletten persistenten Zustand als JSON nach www/
        (siehe DataTransfer.export_backup())."""
        return await self._transfer.export_backup()

    async def async_restore_backup(self, backup_data: str) -> bool:
        """Ersetzt den persistenten Zustand durch ein Backup (siehe
        DataTransfer.restore_backup()); True bei Erfolg, False bei Ablehnung."""
        return await self._transfer.restore_backup(backup_data)








    async def async_log_charge(
        self, kwh: float, price: float, start_ts: Optional[float] = None,
        start_fee: float = 0.0, block_fee: float = 0.0, time_fee: float = 0.0,
        end_ts: Optional[float] = None,
        soc_start: Optional[float] = None, soc_end: Optional[float] = None,
        karte_id: Optional[int] = None, anbieter: Optional[str] = None,
    ) -> None:
        """Bestaetigt eine offene Fremdladung. Bei mehreren gleichzeitig
        offenen waehlt `start_ts` die gemeinte aus; ohne Angabe wird die
        aelteste bestaetigt (FIFO). `start_fee`/`block_fee`/`time_fee` sind
        optionale pauschale Gebuehren mancher Ladenetze/Ladepunkte,
        zusaetzlich zum kWh-Preis -- getrennte Felder, da mehrere auf
        demselben Beleg gleichzeitig auftauchen koennen (siehe
        engine.charge_cost()). `end_ts`/`soc_start`/`soc_end` sind nur
        wirksam, wenn KEINE passende offene Ladung gefunden wird (komplett
        manueller Einzeleintrag ohne vorherige automatische Erkennung, siehe
        Panel-Formular): `end_ts` ergibt zusammen mit start_ts die Ladedauer
        (dauer_min), `soc_start`/`soc_end` ergeben delta_soc -- beides
        analog async_edit_charge(). Bei einer erkannten offenen Ladung
        stammen Dauer und SoC-Werte weiterhin aus deren eigener Messung
        (pend["duration_min"]/["soc_start"]/["soc_end"]). `karte_id`
        optional: welche Ladekarte (siehe async_add_ladekarte()) fuer diese
        Ladung verwendet wurde -- rein informativ, fliesst NICHT in die
        Kostenberechnung ein (Ladekarten-Grundgebuehren laufen unabhaengig
        von einzelnen Ladungen, siehe _ladekarten_cost_total()); wird
        unveraendert gespeichert, auch wenn die Karte spaeter geloescht
        wird (verwaiste Referenz wird beim Anzeigen einfach ignoriert).
        `anbieter` optional: WO geladen wurde (Ladenetz-/Betreibername,
        z.B. "EnBW"/"Ionity") -- eine ganz andere Sache als `karte_id`
        (WOMIT bezahlt wurde), siehe engine.anbieter_breakdown(). Freitext,
        kein fester Katalog; nur getrimmt gespeichert, leer/None wird
        NICHT gespeichert (kein Fantasiewert -- alte Eintraege ohne
        Anbieter funktionieren unveraendert weiter, siehe dort)."""
        kwh = round(float(kwh), 2)
        price = round(float(price), 4)
        start_fee = round(float(start_fee), 2)
        block_fee = round(float(block_fee), 2)
        time_fee = round(float(time_fee), 2)
        rec = {
            "config_entry_id": self.entry.entry_id,
            "kwh": kwh, "preis_kwh": price, "startgebuehr": start_fee,
            "blockiergebuehr": block_fee, "zeitgebuehr": time_fee,
            "kosten": charge_cost(kwh, price, start_fee, block_fee, time_fee),
            "erfasst_ts": int(time.time()),
        }
        if karte_id is not None:
            rec["karte_id"] = karte_id
        if anbieter and anbieter.strip():
            rec["anbieter"] = anbieter.strip()
        pending_list = list(self.data.get("pending") or [])
        pend = pop_pending(pending_list, start_ts)
        if pend:
            rec.update({
                "start_ts": pend.get("start_ts"), "soc_start": pend.get("soc_start"),
                "soc_end": pend.get("soc_end"), "delta_soc": pend.get("delta_soc"),
                "schaetzung_kwh": pend.get("energy_kwh"), "quelle": pend.get("energy_source"),
                "dauer_min": pend.get("duration_min"),
            })
        elif start_ts is not None:
            rec["start_ts"] = start_ts
            if end_ts is not None:
                rec["dauer_min"] = round((end_ts - start_ts) / 60.0, 1)
            if soc_start is not None:
                rec["soc_start"] = round(float(soc_start), 1)
            if soc_end is not None:
                rec["soc_end"] = round(float(soc_end), 1)
            if soc_start is not None and soc_end is not None:
                rec["delta_soc"] = round(rec["soc_end"] - rec["soc_start"], 1)
        self.data["pending"] = pending_list

        self.data.setdefault("history", []).insert(0, rec)
        totals = self.data["totals"]
        totals["kwh"] = round(totals.get("kwh", 0.0) + kwh, 2)
        totals["kosten"] = round(totals.get("kosten", 0.0) + rec["kosten"], 2)
        totals["count"] = totals.get("count", 0) + 1
        self._apply_charge_baselines(rec, 1)
        self._history_version += 1
        self._refresh_last_price()
        self._log_event("fremdladung_bestaetigt", f"{kwh} kWh, {price} EUR/kWh")
        await self._save()
        self.hass.bus.async_fire(EVENT_LOGGED, rec)
        if pending_list:
            await self._notify()
        else:
            await self._dismiss()
        self.async_set_updated_data(self.data)

    def _refresh_last_price(self) -> None:
        """last_price = Preis der zeitlich LETZTEN Fremdladung (siehe engine.
        latest_charge(), Issue #6), 0.0 bei leerer Historie -- nach jedem
        Hinzufuegen/Bearbeiten/Loeschen neu bestimmt statt "Eintrag an
        Position 0"."""
        rec = latest_charge(self.data.get("history") or [])
        self.data["last_price"] = rec["preis_kwh"] if rec is not None and rec.get("preis_kwh") is not None else 0.0

    async def async_edit_charge(
        self,
        erfasst_ts: int,
        kwh: Optional[float] = None,
        price: Optional[float] = None,
        start_fee: Optional[float] = None,
        block_fee: Optional[float] = None,
        time_fee: Optional[float] = None,
        start_ts: Optional[float] = None,
        end_ts: Optional[float] = None,
        soc_start: Optional[float] = None,
        soc_end: Optional[float] = None,
        karte_id: Optional[int] = None,
        anbieter: Optional[str] = None,
    ) -> bool:
        """Korrigiert einen bereits bestaetigten Historien-Eintrag -- alle
        Felder optional, nur mitgegebene Werte werden geaendert (analog
        async_edit_trip()). kwh/price/start_fee/block_fee/time_fee:
        fehlende Werte bleiben unveraendert, kosten wird aus den effektiven
        (neuen oder bisherigen) Werten neu berechnet (engine.charge_cost()).
        end_ts wird nicht direkt gespeichert, sondern zusammen mit dem
        effektiven start_ts zu dauer_min umgerechnet (dieselbe Ableitung
        wie beim Bestaetigen). soc_start/soc_end: delta_soc wird neu
        berechnet. karte_id: None laesst die Zuordnung unveraendert, 0
        entfernt eine bestehende Zuordnung (0 ist keine gueltige Karten-ID,
        siehe async_add_ladekarte()), jeder andere Wert setzt/aendert sie.
        anbieter (WO geladen wurde, siehe engine.anbieter_breakdown() --
        nicht zu verwechseln mit karte_id): None laesst den Wert
        unveraendert, ein leerer String "" entfernt einen bestehenden
        Anbieter, jeder andere Wert setzt/aendert ihn (getrimmt).
        Passt die laufenden Summen (kwh/kosten) um die Differenz an statt
        sie aus der Historie neu zu berechnen. Gibt False zurueck, wenn
        kein Eintrag mit erfasst_ts gefunden wurde."""
        history = self.data.get("history") or []
        for rec in history:
            if rec.get("erfasst_ts") == erfasst_ts:
                old_rec = dict(rec)
                old_kwh = rec["kwh"]
                old_kosten = rec["kosten"]
                kwh = round(float(kwh), 2) if kwh is not None else rec["kwh"]
                price = round(float(price), 4) if price is not None else rec["preis_kwh"]
                fee = round(float(start_fee), 2) if start_fee is not None else rec.get("startgebuehr", 0.0)
                bfee = round(float(block_fee), 2) if block_fee is not None else rec.get("blockiergebuehr", 0.0)
                tfee = round(float(time_fee), 2) if time_fee is not None else rec.get("zeitgebuehr", 0.0)
                kosten = charge_cost(kwh, price, fee, bfee, tfee)
                totals = self.data["totals"]
                totals["kwh"] = round(totals.get("kwh", 0.0) - old_kwh + kwh, 2)
                totals["kosten"] = round(totals.get("kosten", 0.0) - old_kosten + kosten, 2)
                rec["kwh"] = kwh
                rec["preis_kwh"] = price
                rec["startgebuehr"] = fee
                rec["blockiergebuehr"] = bfee
                rec["zeitgebuehr"] = tfee
                rec["kosten"] = kosten
                if karte_id is not None:
                    if karte_id == 0:
                        rec.pop("karte_id", None)
                    else:
                        rec["karte_id"] = karte_id
                if anbieter is not None:
                    if anbieter.strip():
                        rec["anbieter"] = anbieter.strip()
                    else:
                        rec.pop("anbieter", None)
                if start_ts is not None:
                    rec["start_ts"] = start_ts
                if end_ts is not None and rec.get("start_ts") is not None:
                    rec["dauer_min"] = round((end_ts - rec["start_ts"]) / 60.0, 1)
                if soc_start is not None:
                    rec["soc_start"] = round(float(soc_start), 1)
                if soc_end is not None:
                    rec["soc_end"] = round(float(soc_end), 1)
                if soc_start is not None or soc_end is not None:
                    if rec.get("soc_start") is not None and rec.get("soc_end") is not None:
                        rec["delta_soc"] = round(rec["soc_end"] - rec["soc_start"], 1)
                self._apply_charge_baselines(old_rec, -1)
                self._apply_charge_baselines(rec, 1)
                self._history_version += 1
                self._refresh_last_price()
                await self._save()
                self.hass.bus.async_fire(EVENT_EDITED, rec)
                self.async_set_updated_data(self.data)
                return True
        return False

    async def async_delete_charge(self, erfasst_ts: int) -> bool:
        """Loescht einen bereits bestaetigten Historien-Eintrag vollstaendig
        (z.B. eine faelschlich erkannte Fremdladung, die gar keine war).
        Passt die laufenden Summen um den geloeschten Betrag an; war der
        geloeschte Eintrag der juengste, wird last_price auf den neuen
        juengsten Eintrag zurueckgesetzt (oder 0.0, falls die Historie
        danach leer ist). Gibt False zurueck, wenn kein Eintrag mit
        erfasst_ts gefunden wurde."""
        history = self.data.get("history") or []
        for i, rec in enumerate(history):
            if rec.get("erfasst_ts") == erfasst_ts:
                history.pop(i)
                totals = self.data["totals"]
                totals["kwh"] = round(totals.get("kwh", 0.0) - rec["kwh"], 2)
                totals["kosten"] = round(totals.get("kosten", 0.0) - rec["kosten"], 2)
                totals["count"] = max(0, totals.get("count", 0) - 1)
                self._apply_charge_baselines(rec, -1)
                self._history_version += 1
                self._refresh_last_price()
                await self._save()
                self.hass.bus.async_fire(EVENT_DELETED, rec)
                self.async_set_updated_data(self.data)
                return True
        return False

    # ----- Ladekarten (monatliche Grundgebuehren, z.B. Ladekarten-Abos) ---

    async def async_add_ladekarte(
        self, name: str, monatliche_gebuehr: float, start_datum: str,
        end_datum: Optional[str] = None,
    ) -> None:
        """Siehe ChargeCards.async_add_ladekarte()."""
        return await self._charge_cards.async_add_ladekarte(name, monatliche_gebuehr, start_datum, end_datum)

    async def async_edit_ladekarte(
        self,
        karte_id: int,
        name: Optional[str] = None,
        monatliche_gebuehr: Optional[float] = None,
        start_datum: Optional[str] = None,
        end_datum: Optional[str] = None,
    ) -> bool:
        """Siehe ChargeCards.async_edit_ladekarte()."""
        return await self._charge_cards.async_edit_ladekarte(karte_id, name, monatliche_gebuehr, start_datum, end_datum)

    async def async_add_ladekarte_preisstufe(self, karte_id: int, gebuehr: float, ab_datum: str) -> bool:
        """Siehe ChargeCards.async_add_ladekarte_preisstufe()."""
        return await self._charge_cards.async_add_ladekarte_preisstufe(karte_id, gebuehr, ab_datum)

    async def async_delete_ladekarte_preisstufe(self, karte_id: int, ab_datum: str) -> bool:
        """Siehe ChargeCards.async_delete_ladekarte_preisstufe()."""
        return await self._charge_cards.async_delete_ladekarte_preisstufe(karte_id, ab_datum)

    async def async_delete_ladekarte(self, karte_id: int) -> bool:
        """Siehe ChargeCards.async_delete_ladekarte()."""
        return await self._charge_cards.async_delete_ladekarte(karte_id)

    async def async_add_maintenance(
        self,
        name: Optional[str] = None,
        preset: Optional[str] = None,
        km_intervall: Optional[float] = None,
        zeit_intervall_monate: Optional[int] = None,
        festes_datum: Optional[str] = None,
        kosten: Optional[float] = None,
        last_done_km: Optional[float] = None,
        last_done_datum: Optional[str] = None,
        reminder_monate: Optional[float] = None,
        reminder_km: Optional[float] = None,
        erst_km_intervall: Optional[float] = None,
        erst_zeit_intervall_monate: Optional[int] = None,
    ) -> Optional[int]:
        """Siehe Maintenance.async_add_maintenance()."""
        return await self._maintenance.async_add_maintenance(
            name,
            preset,
            km_intervall,
            zeit_intervall_monate,
            festes_datum,
            kosten,
            last_done_km,
            last_done_datum,
            reminder_monate,
            reminder_km,
            erst_km_intervall,
            erst_zeit_intervall_monate,
        )

    async def async_edit_maintenance(
        self,
        wartung_id: int,
        name: Optional[str] = None,
        km_intervall: Optional[float] = None,
        zeit_intervall_monate: Optional[int] = None,
        festes_datum: Optional[str] = None,
        kosten: Optional[float] = None,
        last_done_km: Optional[float] = None,
        last_done_datum: Optional[str] = None,
        aktiv: Optional[bool] = None,
        reminder_monate: Optional[float] = None,
        reminder_km: Optional[float] = None,
        erst_km_intervall: Optional[float] = None,
        erst_zeit_intervall_monate: Optional[int] = None,
        erledigt_anzahl: Optional[int] = None,
    ) -> bool:
        """Siehe Maintenance.async_edit_maintenance()."""
        return await self._maintenance.async_edit_maintenance(
            wartung_id,
            name,
            km_intervall,
            zeit_intervall_monate,
            festes_datum,
            kosten,
            last_done_km,
            last_done_datum,
            aktiv,
            reminder_monate,
            reminder_km,
            erst_km_intervall,
            erst_zeit_intervall_monate,
            erledigt_anzahl,
        )

    async def async_delete_maintenance(self, wartung_id: int) -> bool:
        """Siehe Maintenance.async_delete_maintenance()."""
        return await self._maintenance.async_delete_maintenance(wartung_id)

    async def async_mark_maintenance_done(
        self, wartung_id: int, km: Optional[float] = None, datum: Optional[str] = None,
    ) -> bool:
        """Siehe Maintenance.async_mark_maintenance_done()."""
        return await self._maintenance.async_mark_maintenance_done(wartung_id, km, datum)

    def wartung_stats(self) -> dict:
        """Siehe Maintenance.wartung_stats()."""
        return self._maintenance.wartung_stats()

    def _check_wartung_thresholds(self) -> None:
        """Siehe Maintenance._check_wartung_thresholds()."""
        return self._maintenance._check_wartung_thresholds()

    async def async_discard(self, start_ts: Optional[float] = None) -> None:
        """Verwirft eine offene Fremdladung. Bei mehreren gleichzeitig
        offenen waehlt `start_ts` die gemeinte aus; ohne Angabe wird die
        aelteste verworfen (FIFO)."""
        pending_list = list(self.data.get("pending") or [])
        discarded = pop_pending(pending_list, start_ts)
        self.data["pending"] = pending_list
        if discarded is not None:
            self._log_event(
                "fremdladung_verworfen",
                f"SoC {discarded.get('soc_start')}->{discarded.get('soc_end')}%",
            )
        await self._save()
        if pending_list:
            await self._notify()
        else:
            await self._dismiss()
        self.async_set_updated_data(self.data)

    async def async_simulate(self, soc_start: float, soc_end: float, source: str = "soc") -> None:
        eff = float(self._opt(CONF_EFFICIENCY, DEFAULT_EFFICIENCY)) or 1.0
        usable = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        batt = (soc_end - soc_start) / 100.0 * usable
        ac = batt / eff
        now = int(time.time())
        pend = {
            "start_ts": now - 3600, "end_ts": now,
            "soc_start": round(soc_start, 1), "soc_end": round(soc_end, 1),
            "delta_soc": round(soc_end - soc_start, 1),
            "energy_kwh": round(ac, 2), "energy_batt_kwh": round(batt, 2),
            "losses_kwh": round(ac - batt, 2), "energy_source": source,
            "duration_min": 60.0, "kind": "extern",
        }
        await self._handle_pending(pend)

    # ----- Kostenvergleich gegenueber einem Verbrenner --------------------
    def _km_driven(self) -> Optional[float]:
        odo = self.data.get("odo")
        odo_start = self.data.get("odo_start")
        if odo is None or odo_start is None:
            return None
        delta = odo - odo_start
        if self.data.get("odo_unit") == "mi":
            delta *= MILES_TO_KM
        return round(delta, 1)

    def _ev_kwh_nonexternal_total_since_setup(self) -> float:
        """Heimladen-kWh seit Einrichtung OHNE Fremdladungen -- Bezugsgroesse
        der kwh_periods-Baselines (Fremdladungen werden seit 0.99.30 live aus
        der Historie gefiltert, siehe kwh_period_value())."""
        return self._home_kwh_since_setup() or 0.0

    def _ev_kwh_total_since_setup(self) -> float:
        """(Heimladen + Fremdladen) kWh gesamt seit Einrichtung -- dieselbe
        Energiebilanz wie savings()/_vehicle_avg_consumption_kwh_per_100km()/
        co2_savings(), an einer Stelle gebuendelt."""
        external_kwh = self.data.get("totals", {}).get("kwh", 0.0)
        return self._ev_kwh_nonexternal_total_since_setup() + external_kwh

    def _ev_cost_nonexternal_total_since_setup(self) -> float:
        """(Heimladen + Ladekarten-Grundgebuehren) Kosten seit Einrichtung OHNE
        Fremdladungen -- Bezugsgroesse der cost_periods-Baselines
        (Fremdladungen werden seit 0.99.30 live aus der Historie gefiltert,
        siehe cost_period_value()). Dieselbe Kosten-Prioritaet wie
        calculate_savings() (home_cost, falls vorhanden, sonst home_kwh *
        home_price)."""
        home_cost = self._home_cost_since_setup()
        if home_cost is None:
            home_kwh = self._home_kwh_since_setup()
            home_price = self._home_price()
            home_cost = round(home_kwh * home_price, 2) if (home_kwh is not None and home_price is not None) else 0.0
        return home_cost + self._ladekarten_cost_total()

    def _ev_cost_total_since_setup(self) -> float:
        """(Heimladen + Fremdladen + Ladekarten-Grundgebuehren) Kosten
        gesamt seit Einrichtung. Ladekarten-Grundgebuehren (siehe
        _ladekarten_cost_total()) zaehlen hier mit, da diese Summe "was
        kostet mich das Fahrzeug insgesamt" abbilden soll -- anders als
        totals["kosten"] (reine Ladekosten-Summe, unveraendert, siehe
        charging_location_stats() fuer die bewusste Trennung)."""
        external_cost = self.data.get("totals", {}).get("kosten", 0.0)
        return self._ev_cost_nonexternal_total_since_setup() + external_cost

    # ----- Perioden-Anzeige (Tag/Woche/Monat/Jahr), Fremdladung live ---------

    @staticmethod
    def _local_date_of(ts: float):
        return dt_util.as_local(dt_util.utc_from_timestamp(ts)).date()

    @staticmethod
    def _local_day_start_ts(day) -> float:
        return datetime.combine(day, datetime.min.time(), tzinfo=dt_util.DEFAULT_TIME_ZONE).timestamp()

    def _external_period_sum(self, field: str, period: str, previous: bool = False) -> float:
        """Fremdladungs-Summe (history[field], "kosten"/"kwh") der aktuellen
        bzw. Vorperiode, direkt nach Ladezeitpunkt gefiltert (siehe engine.
        charges_sum_in_period()). Bewusst OHNE Cache: die Historie ist auf
        HISTORY_MAX_MONATE begrenzt (typisch wenige hundert Eintraege), ein
        Durchlauf kostet Mikrosekunden. Das aktuelle Jahr ist immer
        vollstaendig enthalten, da jede Ladung dieses Jahres ein erfasst_ts
        innerhalb der 24 Monate hat."""
        today = dt_util.now().date()
        day = previous_period_date(period, today) if previous else today
        key = period_key_for_date(period, day)
        return charges_sum_in_period(self.data.get("history") or [], field, period, key, self._local_date_of)

    def cost_period_value(self, period: str) -> Optional[float]:
        """EV-Gesamtkosten der Periode: Baseline-Delta der Nicht-Fremd-Summe
        (Heim + Ladekarten, Snapshot) + Fremdladungen live nach Ladezeit."""
        entry = (self.data.get("cost_periods") or {}).get(period)
        if not entry or self._evcc_home_pending():
            return None
        base = max(0.0, round(self._ev_cost_nonexternal_total_since_setup() - entry["cost"], 2))
        return round(base + self._external_period_sum("kosten", period), 2)

    def kwh_period_value(self, period: str) -> Optional[float]:
        """Analog cost_period_value(), fuer kWh."""
        entry = (self.data.get("kwh_periods") or {}).get(period)
        if not entry or self._evcc_home_pending():
            return None
        base = max(0.0, round(self._ev_kwh_nonexternal_total_since_setup() - entry["kwh"], 2))
        return round(base + self._external_period_sum("kwh", period), 2)

    def cost_period_prev(self, period: str) -> Optional[float]:
        """Kosten der letzten abgeschlossenen Periode (gespeicherter
        Nicht-Fremd-Anteil + Fremdladungen der Vorperiode live); None, wenn
        noch kein echter Rollover stattgefunden hat."""
        entry = (self.data.get("cost_periods") or {}).get(period)
        if not entry or "prev" not in entry:
            return None
        return round(entry["prev"] + self._external_period_sum("kosten", period, previous=True), 2)

    def kwh_period_prev(self, period: str) -> Optional[float]:
        entry = (self.data.get("kwh_periods") or {}).get(period)
        if not entry or "prev" not in entry:
            return None
        return round(entry["prev"] + self._external_period_sum("kwh", period, previous=True), 2)

    def _repair_home_sessions_duplicates(self, evcc_sessions: list) -> bool:
        """Einmalige Bereinigung (0.99.94): bis dahin schrieb _set_home() bei JEDEM
        Leistungsabfall unter die Schwelle einen Eintrag mit evccs kumulativem
        sessionEnergy/sessionPrice -- eine Session mit mehreren Ladepausen stand
        mehrfach in home_sessions und zaehlte in kosten_gesamt, Solaranteil und
        kWh-Summe mehrfach (Beobachtung 2026-12-06: 308 Eintraege, 1443 kWh, bei
        67 echten Sessions und 432 kWh im Zaehler). Die Eintraege werden anhand
        der echten evcc-Sessions (Zeitfenster) je Session auf den juengsten
        Stand zusammengefasst (siehe engine.collapse_home_sessions_by_evcc());
        eine Sicherung der alten Liste bleibt in "home_sessions_vor_bereinigung".
        Laeuft erst, wenn evccs Ladelogbuch erfolgreich geholt wurde und nicht
        leer ist, sonst wuerde ein Netzwerkfehler faelschlich als "nichts zu
        tun" gelten; erst dann wird das Flag gesetzt. True, wenn die Liste
        geaendert wurde."""
        if self.data.get("home_sessions_dedup_repaired") or not evcc_sessions:
            return False
        records = list(self.data.get("home_sessions") or [])
        cleaned, removed = collapse_home_sessions_by_evcc(records, evcc_sessions, self._evcc_vehicle_key())
        self.data["home_sessions_dedup_repaired"] = True
        if removed <= 0:
            return True
        def _sums(items: list) -> tuple:
            kwh = sum(r.get("kwh", 0.0) for r in items if isinstance(r.get("kwh"), (int, float)))
            cost = sum(r.get("kosten", 0.0) for r in items if isinstance(r.get("kosten"), (int, float)))
            return round(kwh, 1), round(cost, 2)
        before, after = _sums(records), _sums(cleaned)
        self.data["home_sessions_vor_bereinigung"] = records
        self.data["home_sessions"] = cleaned
        self._home_capacity_version += 1
        self._log_event(
            "home_sessions_bereinigt",
            f"Heimlade-Sessions: {removed} mehrfach gezaehlte Zwischenstaende entfernt "
            f"({len(records)} -> {len(cleaned)} Eintraege, {before[0]} -> {after[0]} kWh, "
            f"Kosten {before[1]} -> {after[1]} EUR); alte Liste in home_sessions_vor_bereinigung gesichert",
        )
        return True

    def _repair_generic_home_sessions_kwh(self) -> bool:
        """Einmalige Reparatur (0.99.31): _migrate_home_sessions_wh() (0.99.27)
        teilte ALLE home_sessions durch 1000 -- aber ohne evcc stammen die
        Eintraege aus der Solaranteil-/Kosten-Schaetzung (_set_home(), generischer
        Zweig) und waren bereits in kWh. Folge: kWh 1000x zu klein, daher
        preis_je_kwh 1000x zu hoch und alte Eintraege in der kWh-gewichteten
        Solaranteil-Mittelung kaum noch gewichtet. Nur OHNE CONF_EVCC_HOST.
        Betroffen sind eindeutig an einem unplausiblen Preis erkennbare
        Eintraege (kwh < 0.1 UND kosten/kwh > 5 EUR/kWh) -- sie werden mit 1000
        zurueckgerechnet (auf 3 Nachkommastellen gerundete Alt-Werte, daher
        auf ca. 0,5 kWh genau); nach der Migration geschriebene Eintraege und
        solche ohne erkennbaren Schaden bleiben unberuehrt. Flag, weil sonst
        jeder Start erneut pruefen wuerde. True, wenn etwas geaendert wurde."""
        if self.data.get("home_sessions_generic_repaired"):
            return False
        changed = False
        if not self._opt(CONF_EVCC_HOST):
            for rec in self.data.get("home_sessions") or []:
                kwh = rec.get("kwh") if isinstance(rec, dict) else None
                kosten = rec.get("kosten") if isinstance(rec, dict) else None
                if (
                    isinstance(kwh, (int, float)) and not isinstance(kwh, bool) and 0 < kwh < 0.1
                    and isinstance(kosten, (int, float)) and not isinstance(kosten, bool)
                    and kosten / kwh > 5.0
                ):
                    rec["kwh"] = round(kwh * 1000.0, 2)
                    changed = True
            if changed:
                self._home_capacity_version += 1
                self._log_event(
                    "home_sessions_repariert",
                    "Heimlade-Sessions ohne evcc: durch fruehere Migration um Faktor 1000 verkleinerte kWh-Werte korrigiert",
                )
        self.data["home_sessions_generic_repaired"] = True
        return True

    def _migrate_period_baselines_split(self) -> bool:
        """Einmalige Migration (0.99.30, Issue #6): die bisherigen
        cost_periods/kwh_periods-Baselines waren Snapshots der GESAMTsumme
        inkl. Fremdladungen -- ein rueckwirkend nachgetragener Eintrag
        landete dadurch komplett in der aktuellen Periode. Jetzt gilt die
        Baseline nur noch fuer die Nicht-Fremd-Summe (Heim + Ladekarten),
        Fremdladungen werden live aus der Historie gefiltert. Die alten
        Baselines werden dafuer zerlegt (Naeherung, siehe engine.
        split_period_baseline_entry()). NICHT idempotent -> Flag
        "period_baselines_split_migrated". Gibt True zurueck, wenn etwas
        migriert wurde (Aufrufer speichert dann sofort)."""
        if self.data.get("period_baselines_split_migrated"):
            return False
        history = self.data.get("history") or []
        totals = self.data.get("totals") or {}
        for store, field, total_key in (("cost_periods", "cost", "kosten"), ("kwh_periods", "kwh", "kwh")):
            periods = self.data.get(store) or {}
            hist_field = "kosten" if field == "cost" else "kwh"
            for period, entry in list(periods.items()):
                if isinstance(entry, dict) and isinstance(entry.get(field), (int, float)):
                    periods[period] = split_period_baseline_entry(
                        entry, field, hist_field, period, history,
                        float(totals.get(total_key, 0.0)), self._local_day_start_ts,
                    )
        self.data["period_baselines_split_migrated"] = True
        return True

    def _ladekarten_cost_total(self) -> float:
        """Siehe ChargeCards._ladekarten_cost_total()."""
        return self._charge_cards._ladekarten_cost_total()

    def ladekarten_stats(self) -> dict:
        """Siehe ChargeCards.ladekarten_stats()."""
        return self._charge_cards.ladekarten_stats()

    def _vehicle_avg_consumption_kwh_per_100km(self) -> Optional[float]:
        """Durchschnittsverbrauch des Fahrzeugs in kWh/100km ueber die
        gesamte Zeit seit Einrichtung, aus der Energiebilanz (siehe
        _ev_kwh_total_since_setup()), geteilt durch die seit Einrichtung
        gefahrenen km (siehe _km_driven()) -- dieselben immer vorhandenen
        Gesamtwerte wie savings(), unabhaengig davon, ob jede einzelne
        Fahrt im Fahrtenbuch bestaetigt wurde (anders als
        _trip_avg_consumption_kwh(), das nur bestaetigte/importierte
        Fahrten zaehlt). Kleine systematische Abweichung durch den Akku-
        Fuellstand zum Einrichtungszeitpunkt, ueber laengere Zeitraeume
        vernachlaessigbar."""
        km = self._km_driven()
        if km is None or km <= 0:
            return None
        return round(self._ev_kwh_total_since_setup() / km * 100.0, 2)

    def _consumption_by_temp_bucket(self) -> dict:
        """Durchschnittsverbrauch je Temperaturband (siehe engine.
        consumption_by_temp_bucket_from_totals()) -- nur Baender mit genug
        Fahrten (TEMP_BUCKET_MIN_SAMPLES) sind enthalten. Berechnet aus
        einer laufend gepflegten Lebenszeit-Summe je Band (siehe
        _apply_trip_baselines()) statt aus der vollen fahrten-Liste, bleibt
        also von einer Archivierung/Kuerzung dieser Liste unberuehrt.
        Ergebnis wird pro _fahrten_version zwischengespeichert, analog
        _trip_avg_cache."""
        if self._temp_bucket_cache is not None and self._temp_bucket_cache[0] == self._fahrten_version:
            return self._temp_bucket_cache[1]
        result = consumption_by_temp_bucket_from_totals(
            self.data.get("temp_bucket_totals") or {}, TEMP_BUCKET_MIN_SAMPLES
        )
        self._temp_bucket_cache = (self._fahrten_version, result)
        return result

    def current_temp_bucket(self) -> Optional[str]:
        """Temperaturband der aktuellen Aussentemperatur (siehe
        CONF_OUTSIDE_TEMP_ENTITY), z.B. fuer die Sensor-Attribute von
        RangeEstimateSensor. None ohne konfigurierte/aktuelle Temperatur. Mit
        Hysterese (temperature_bucket_stable()): ein um die Bandgrenze
        schwankender Wert flackert nicht."""
        bucket = temperature_bucket_stable(
            self._outside_temp, TEMP_BUCKET_BOUNDARIES, self._temp_bucket_last, TEMP_BUCKET_HYSTERESIS_C,
        )
        if bucket is not None:
            self._temp_bucket_last = bucket
        return bucket

    def equivalent_full_cycles(self) -> float:
        """Aequivalente Vollzyklen aus Live-SoC-Entladung (siehe
        engine.equivalent_full_cycles_from_totals()-Docstring fuer die
        Umstellung von der Fahrtenbuch-Summe auf self.data["vehicle_
        discharge_kwh_total"], 2026-09-22) plus Fremd- und Heim-Ladungen
        (Ladung). Wird pro (vehicle_discharge_kwh_total, _history_version,
        _home_capacity_version) zwischengespeichert -- ersteres statt
        _fahrten_version, da die Entladeseite jetzt am kontinuierlichen
        Live-SoC-Ratchet haengt, nicht mehr am Fahrtenbuch;
        _home_capacity_version, da home_charge_pct_total ueber
        _record_home_charge_pct() denselben Zaehler wie die Kapazitaets-
        Stichproben mitbenutzt (siehe dort)."""
        vehicle_discharge_kwh_total = self.data.get("vehicle_discharge_kwh_total", 0.0)
        cache_key = (vehicle_discharge_kwh_total, self._history_version, self._home_capacity_version)
        if self._cycles_cache is not None and self._cycles_cache[0] == cache_key:
            return self._cycles_cache[1]
        history_charge = self.data.get("history_charge_pct_total", 0.0)
        home_charge_pct_total = self.data.get("home_charge_pct_total", 0.0)
        usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        result = equivalent_full_cycles_from_totals(
            vehicle_discharge_kwh_total, history_charge, home_charge_pct_total, usable_kwh
        )
        self._cycles_cache = (cache_key, result)
        return result

    def range_estimate_km(self) -> Optional[float]:
        """Geschaetzte Restreichweite: aktueller SoC * nutzbare kWh ueber den
        Realverbrauch -- ehrlicher als eine Bordanzeige, weil tatsaechlicher
        Fahrstil/Jahreszeit einfliessen statt eines werksseitig pauschalen
        Verbrauchswerts. Ist eine Aussentemperatur konfiguriert (siehe
        CONF_OUTSIDE_TEMP_ENTITY) UND liegen fuer deren aktuelles
        Temperaturband genug Fahrten vor, wird der bandspezifische statt
        der rollierende 30-Tage-Schnitt verwendet -- genauer bei starken
        Jahreszeiten-Schwankungen (Kaelte-Malus), faellt sonst auf den
        rollierenden Schnitt zurueck."""
        usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        return calculate_range_km(self._soc, usable_kwh, self._current_consumption_estimate_kwh_per_100km())

    def _current_consumption_estimate_kwh_per_100km(self) -> Optional[float]:
        """Aktuell anzunehmender Verbrauchsschnitt -- gemeinsam genutzt von
        range_estimate_km(), range_conversion() (Ladesteuerung, km-Anzeigen)
        und async_set_evcc_charge_plan_range_km(), damit alle auf demselben
        Wert beruhen. Quelle ist der Live-SoC-Zaehler und die gefahrenen km
        (siehe _range_consumption_live()), nach der aktuellen Aussentemperatur
        gewichtet; solange dafuer zu wenig Tage vorliegen, gilt der
        Lebenszeit-Durchschnitt aus der Energiebilanz. Das Fahrtenbuch geht
        nicht mehr ein."""
        live = self._range_consumption_live()
        if live is not None:
            return live[0]
        return self._vehicle_avg_consumption_kwh_per_100km()

    def _range_consumption_live(self) -> Optional[tuple]:
        """(Verbrauch in kWh/100km, Zahl der verwendeten Tage) aus dem
        Tageslog des Live-SoC-Zaehlers (siehe _update_range_log()), None bei
        zu wenig Daten."""
        return live_soc_consumption_kwh_100km(
            self.data.get("range_tage") or [],
            dt_util.now().date(),
            self._outside_temp,
            window_days=RANGE_WINDOW_DAYS,
            min_day_km=RANGE_MIN_DAY_KM,
            min_total_km=RANGE_MIN_TOTAL_KM,
            plausible_min=TRIP_CONSUMPTION_MIN_KWH_100KM,
            plausible_max=TRIP_CONSUMPTION_MAX_KWH_100KM,
            temp_sigma_c=RANGE_TEMP_SIGMA_C,
            half_life_days=RANGE_HALF_LIFE_DAYS,
            kernel_min_km=RANGE_KERNEL_MIN_KM,
        )

    def _range_temp_sample(self, kwh: float) -> None:
        """Merkt sich zu einer bestaetigten Live-SoC-Entladung die aktuelle
        Aussentemperatur (nach kWh gewichtet, je Kalendertag), fuer die
        Tagesmitteltemperatur im Tageslog (siehe _update_range_log())."""
        if self._outside_temp is None or kwh <= 0:
            return
        today = dt_util.now().date()
        acc = dict(self.data.get("range_temp_acc") or {})
        entry = dict(acc.get(today.isoformat()) or {"tw": 0.0, "tk": 0.0})
        entry["tw"] = round(entry["tw"] + self._outside_temp * kwh, 4)
        entry["tk"] = round(entry["tk"] + kwh, 4)
        acc[today.isoformat()] = entry
        keep = {(today - timedelta(days=i)).isoformat() for i in range(4)}
        self.data["range_temp_acc"] = {k: v for k, v in acc.items() if k in keep}

    def _update_range_log(self) -> None:
        """Pflegt den Tageslog fuer die Reichweite: je Kalendertag die
        Live-SoC-Entladung (vehicle_discharge_kwh_total), die gefahrenen km
        (Odometer) und die kWh-gewichtete Aussentemperatur. Arbeitet mit
        Staenden der kumulativen Zaehler zu Beginn des Tages ("range_snap"):
        beim taeglichen Rollover wird aus der Differenz der Vortag
        abgeschlossen. Fehlt ein Rollover (HA lag still) oder der Odometer,
        wird der Tag nicht gebucht, nur der Stand neu gesetzt. Wird auch beim
        Start aufgerufen, damit der erste Stand sofort existiert."""
        odo = self._odo_km()
        if odo is None:
            return
        kwh_total = float(self.data.get("vehicle_discharge_kwh_total", 0.0) or 0.0)
        today = dt_util.now().date()
        snap = self.data.get("range_snap")
        new_snap = {"date": today.isoformat(), "odo": round(odo, 2), "kwh": round(kwh_total, 4)}
        if not snap:
            self.data["range_snap"] = new_snap
            return
        try:
            snap_date = date.fromisoformat(str(snap["date"]))
        except (KeyError, ValueError):
            self.data["range_snap"] = new_snap
            return
        if snap_date >= today:
            return
        if snap_date == today - timedelta(days=1):
            km = odo - float(snap.get("odo", odo))
            kwh = kwh_total - float(snap.get("kwh", kwh_total))
            if km >= 0 and kwh >= 0:
                temp = (self.data.get("range_temp_acc") or {}).get(snap_date.isoformat()) or {}
                tage = [d for d in (self.data.get("range_tage") or []) if d.get("d") != snap_date.isoformat()]
                tage.append({
                    "d": snap_date.isoformat(), "kwh": round(kwh, 3), "km": round(km, 1),
                    "tw": float(temp.get("tw", 0.0)), "tk": float(temp.get("tk", 0.0)),
                })
                self.data["range_tage"] = tage[-RANGE_LOG_MAX_DAYS:]
        self.data["range_snap"] = new_snap

    def range_conversion(self) -> dict:
        """EINE Quelle der SoC/kWh->km-Umrechnung fuer Sensor-Attribute, Text
        und Panel: nutzbare Kapazitaet (CONF_USABLE_KWH, wie available_kwh())
        und der Verbrauch von _current_consumption_estimate_kwh_per_100km()
        (wie range_estimate_km()). Leeres Dict, wenn Verbrauch oder
        Kapazitaet unbekannt/nicht positiv sind -- dann gibt es keine km."""
        usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        consumption = self._current_consumption_estimate_kwh_per_100km()
        if usable_kwh <= 0 or consumption is None or consumption <= 0:
            return {}
        return {
            "usable_kwh": usable_kwh,
            "verbrauch_kwh_100km": consumption,
            "km_pro_prozent": round(usable_kwh / consumption, 3),
        }

    def battery_capacity_kwh(self) -> Optional[float]:
        """Rollierend geschaetzte tatsaechliche Akku-Gesamtkapazitaet aus
        Fremd- UND Heim-Ladesessions mit ausreichend grossem SoC-Hub (siehe
        engine.battery_capacity_samples/home_capacity_sample/
        estimate_battery_capacity_kwh, sowie _set_home() fuer die Heim-
        Stichproben) -- der absolute Wert liegt wegen nicht herausgerechneter
        Ladeverluste typischerweise ueber der echten Kapazitaet (siehe
        Docstrings dort), ein Absinken ueber Monate/Jahre ist trotzdem das
        eigentliche Alterungssignal. Ergebnis wird pro (_history_version,
        _home_capacity_version) zwischengespeichert (siehe _trip_avg_cache-
        Kommentar in __init__ fuer die Begruendung)."""
        cache_key = (self._history_version, self._home_capacity_version)
        if self._battery_capacity_cache is not None and self._battery_capacity_cache[0] == cache_key:
            return self._battery_capacity_cache[1]
        history = self.data.get("history") or []
        samples = battery_capacity_samples(history, BATTERY_CAPACITY_MIN_SOC_DELTA)
        samples += self.data.get("home_capacity_samples") or []
        result = estimate_battery_capacity_kwh(samples, BATTERY_CAPACITY_MAX_SAMPLES, BATTERY_CAPACITY_MIN_SAMPLES)
        self._battery_capacity_cache = (cache_key, result)
        return result

    def home_session_stats(self) -> dict:
        """kWh-gewichteter Solaranteil + Kostensumme/Preis aus evcc-Heim-
        Ladesessions (siehe engine.home_session_solar_and_cost(), Feld
        "home_sessions" in _set_home()) -- leeres dict ohne jede Session
        mit den noetigen Daten. Ergebnis wird pro _home_capacity_version
        zwischengespeichert (derselbe Zaehler wie battery_capacity_kwh(),
        da beide am selben Session-Ende-Hook in _set_home() haengen)."""
        if (
            self._home_session_stats_cache is not None
            and self._home_session_stats_cache[0] == self._home_capacity_version
        ):
            return self._home_session_stats_cache[1]
        sessions = self.data.get("home_sessions") or []
        result = home_session_solar_and_cost(sessions)
        self._home_session_stats_cache = (self._home_capacity_version, result)
        return result

    def charging_location_stats(self) -> dict:
        """"So verteilt sich deine Ladung" nach Ladeort (Heim vs. Fremd) --
        siehe engine.charging_location_breakdown(). Fasst nur bereits an
        anderer Stelle berechnete Aggregate zusammen (keine eigene Preis-/
        PV-Logik): Heim-kWh/-Kosten mit derselben Prioritaet wie
        _ev_cost_total_since_setup() (evcc-Realkosten, sonst home_kwh *
        home_price), Fremd-kWh/-Kosten aus den bestaetigten Historien-
        Summen, gefahrene km aus _km_driven(), Heim-Solaranteil aus
        home_session_stats(). Zusaetzlich unter "ac_dc" die AC/DC-
        Aufschluesselung der Fremdladungen (siehe
        engine.ac_dc_breakdown_from_totals()) -- eigene Funktion statt Teil
        von charging_location_breakdown(), da diese bewusst nur bereits
        berechnete Aggregate zusammenfuehrt, waehrend die AC/DC-Einordnung
        aus einer eigenen, laufend gepflegten Lebenszeit-Summe je Kategorie
        stammt (siehe _apply_charge_baselines()) -- bleibt dadurch von
        einer Archivierung/Kuerzung der history-Liste unberuehrt.

        Absichtlich UNGECACHT (bewusst gegen einen Versionszaehler-Cache
        geprueft und verworfen, siehe ChargingLocationSensor/AcChargingKwhSensor/
        DcChargingKwhSensor fuer die stattdessen gewaehlte Loesung gegen
        Doppelaufrufe): _home_kwh_since_setup() liest den LIVE-Wallbox-
        Energiezaehlerstand (_wallbox_energy) und aendert sich damit bei
        JEDEM Heimlade-Leistungssample waehrend einer laufenden Session --
        _home_capacity_version erhoeht sich dagegen nur am SESSION-ENDE
        (siehe _record_home_capacity_sample()/_record_home_charge_pct()/
        _record_home_session()). Ein Cache-Schluessel aus den vorhandenen
        Versionszaehlern (auch inkl. Kilometerstand) wuerde Heim-kWh/-Kosten
        und damit die ganze Ladeort-Aufschluesselung fuer die GESAMTE DAUER
        einer laufenden Heimladung einfrieren, statt live mitzuziehen --
        genau der Moment, in dem man am ehesten hinschaut. Kein
        Versionszaehler deckt diese Aenderung ab, also lieber ungecacht als
        ein Cache, der genau dann stale ist, wenn es am meisten auffaellt.

        Zusaetzlich unter "ladekarten" die Ladekarten-Uebersicht (siehe
        ladekarten_stats()), nur wenn mindestens eine Karte existiert.
        Ladekarten-Grundgebuehren fliessen als extra_cost in
        eur_je_100km ein, aber NICHT in "fremd" (siehe
        engine.charging_location_breakdown()'s extra_cost-Dokumentation)
        -- eine Subskriptionsgebuehr ist keinem Ladeort zuzuordnen und
        wuerde sonst fremd.preis_je_kwh verzerren.

        Zusaetzlich unter "anbieter" die Fremdladungs-Aufschluesselung nach
        Ladenetz-/Betreibername (siehe engine.anbieter_breakdown_from_totals(),
        ebenfalls aus einer laufend gepflegten Lebenszeit-Summe, siehe
        _apply_charge_baselines() -- NICHT zu verwechseln mit "ladekarten",
        das ist WOMIT bezahlt wurde, hier geht es um WO geladen wurde) und
        unter "bekannte_anbieter" die bisher erfassten Anbieter-Namen fuer
        die Vorschlagsliste im Panel (siehe engine.bekannte_anbieter() --
        bewusst weiter aus der aktuellen history-Liste statt aus einer
        Baseline: laengst nicht mehr genutzte Anbieter duerfen aus dieser
        reinen Vorschlagsliste ausklingen), jeweils nur wenn nicht leer."""
        home_kwh = self._home_kwh_since_setup()
        home_cost = self._home_cost_since_setup()
        if home_cost is None and home_kwh is not None:
            home_price = self._home_price()
            if home_price is not None:
                home_cost = round(home_kwh * home_price, 2)
        totals = self.data.get("totals", {})
        extern_kwh = totals.get("kwh", 0.0)
        extern_cost = totals.get("kosten", 0.0)
        km_driven = self._km_driven()
        home_solar_pct = self.home_session_stats().get("solar_pct")
        ladekarten = self.ladekarten_stats()
        result = charging_location_breakdown(
            home_kwh, home_cost, extern_kwh, extern_cost, km_driven, home_solar_pct,
            extra_cost=ladekarten.get("gesamt"),
        )
        ac_dc = ac_dc_breakdown_from_totals(self.data.get("ac_dc_totals") or {})
        if ac_dc:
            result["ac_dc"] = ac_dc
        if ladekarten:
            result["ladekarten"] = ladekarten
        anbieter = anbieter_breakdown_from_totals(self.data.get("anbieter_totals") or {})
        if anbieter:
            result["anbieter"] = anbieter
        bekannte = bekannte_anbieter(self.data.get("history") or [])
        if bekannte:
            result["bekannte_anbieter"] = bekannte
        return result

    def leasing_stats(self) -> dict:
        """Siehe Leasing.leasing_stats()."""
        return self._leasing.leasing_stats()

    def _check_leasing_thresholds(self) -> None:
        """Siehe Leasing._check_leasing_thresholds()."""
        return self._leasing._check_leasing_thresholds()

    def _evcc_vehicle_key(self) -> Optional[str]:
        """Fahrzeugname in evcc: aus Konfiguration oder via Auto-Erkennung
        anhand von Hersteller/Modell (z.B. 'VW ID4' -> 'id4') gegen die
        Fahrzeug-Titel aus evccs /api/state (`vehicles{}`, siehe
        _refresh_evcc_state()) -- dieselbe Berechnung wie der Geraetename
        (siehe entity.py/__init__.py), NICHT aus entry.title geparst:
        dessen Format war nicht immer "EV Assistant (Hersteller Modell)"
        (aeltere Eintraege wurden ohne Klammern angelegt), ein Parsen dort
        ist daher fragil.

        Vergleich ueber normalize_vehicle_label() (siehe dort) statt
        rohem lowercase-Vergleich -- Produktionsvorfall 2026-09-27: ein
        evcc-Titel "iD3" gegen konfiguriertes "ID.3" matchte vorher nicht,
        Stufe 1 in _home_kwh() wurde faelschlich uebersprungen."""
        configured = self._opt(CONF_EVCC_VEHICLE_NAME)
        if configured:
            return configured
        if self._evcc_state is None:
            return None
        hersteller = self._opt(CONF_VEHICLE_HERSTELLER) or ""
        modell = self._opt(CONF_VEHICLE_MODELL) or ""
        # Gemeinsame Zuordnung mit _evcc_vehicle_api_key() (match_evcc_vehicle(),
        # beide Richtungen, exakter Treffer gewinnt, mehrdeutig = kein Treffer)
        # -- Schreibpfad und Sessions-Pfad duerfen nie unterschiedlich entscheiden.
        match = match_evcc_vehicle(self._evcc_state.get("vehicles") or {}, f"{hersteller} {modell}")
        return match.title if match.status == "treffer" else None

    def _evcc_vehicle_expected(self) -> str:
        """Der Name, gegen den evccs Fahrzeuge abgeglichen werden: der
        konfigurierte evcc-Fahrzeugname, sonst "Hersteller Modell"."""
        configured = self._opt(CONF_EVCC_VEHICLE_NAME)
        if configured:
            return configured
        hersteller = self._opt(CONF_VEHICLE_HERSTELLER) or ""
        modell = self._opt(CONF_VEHICLE_MODELL) or ""
        return f"{hersteller} {modell}".strip()

    def _evcc_vehicle_resolution(self) -> tuple:
        """Fahrzeug-Zuordnung zu evcc samt GRUND -- (reason, EvccVehicleMatch).
        reason: "ok", "evcc_nicht_erreichbar" (letzter Poll fehlgeschlagen),
        "evcc_state_ausstehend" (noch kein Poll), sonst der Status von
        match_evcc_vehicle() ("kein_treffer"/"mehrdeutig"/"keine_fahrzeuge").
        Wirft NIE und prueft bewusst nicht den evcc-Client (siehe
        evcc_write_blocker()) -- auch die zyklische Hintergrundautomatik
        benutzt sie."""
        erwartet = self._evcc_vehicle_expected()
        if self._evcc_state is None:
            reason = "evcc_nicht_erreichbar" if self.data.get("evcc_reachable_last") is False else "evcc_state_ausstehend"
            return reason, EvccVehicleMatch(
                "kein_treffer", erwartet_roh=erwartet, erwartet_norm=normalize_vehicle_label(erwartet)
            )
        match = match_evcc_vehicle(self._evcc_state.get("vehicles") or {}, erwartet)
        return ("ok" if match.status == "treffer" else match.status), match

    def _note_evcc_vehicle_resolution(self, reason: str, match: EvccVehicleMatch, *, user_triggered: bool) -> None:
        """Meldet eine fehlgeschlagene Fahrzeug-Zuordnung (WARNING mit
        erwartetem Namen roh/normalisiert und den in evcc gefundenen
        Fahrzeugen Schluessel -> Titel, KEINE Host-/URL-Angaben) bzw. deren
        Wiederherstellung. Service-Aufrufe (user_triggered, selten) loggen
        jedes Mal; die zyklische Hintergrundautomatik nur einmal je Kombination
        (Grund + erwarteter Name + Menge der evcc-Titel), sonst wuerde jeder
        Durchlauf das Log fluten. Je Zustandsaenderung (Problem tritt auf /
        ist wieder behoben) zusaetzlich ein Eintrag im Ereignisprotokoll, das
        Nutzer in Bug-Reports mitschicken. Bei "ok" wird der Merker
        zurueckgesetzt. Nur fuer die Zuordnungs-Gruende: Erreichbarkeit/
        Konfiguration loggen die aufrufenden Stellen selbst."""
        if reason == "ok":
            if self._evcc_vehicle_problem_sig is not None:
                self._evcc_vehicle_problem_sig = None
                self._log_event(
                    "evcc_fahrzeug_zugeordnet",
                    f"evcc-Fahrzeug wieder zugeordnet: {match.title} (erwartet: {match.erwartet_roh})",
                )
            return
        if reason not in ("kein_treffer", "mehrdeutig", "keine_fahrzeuge"):
            return
        vehicles = (self._evcc_state or {}).get("vehicles") or {}
        in_evcc = {k: (v or {}).get("title") for k, v in vehicles.items() if isinstance(v, dict)}
        sig = (reason, match.erwartet_norm, tuple(sorted(str(t) for t in in_evcc.values())))
        neu = sig != self._evcc_vehicle_problem_sig
        if user_triggered or neu:
            _LOGGER.warning(
                "evcc_fahrzeug: Zuordnung fehlgeschlagen (%s): erwartet '%s' (normalisiert '%s'), in evcc gefunden: %s"
                " -- Option 'evcc-Fahrzeugname' an einen dieser Titel angleichen",
                reason, match.erwartet_roh, match.erwartet_norm, in_evcc or "keine Fahrzeuge",
            )
        if neu:
            self._evcc_vehicle_problem_sig = sig
            self._log_event(
                "evcc_fahrzeug_nicht_zugeordnet",
                f"{reason}: erwartet '{match.erwartet_roh}', in evcc gefunden: {in_evcc or 'keine Fahrzeuge'}",
            )

    def evcc_write_blocker(
        self, *, need_vehicle: bool = False, need_loadpoint: bool = False, need_consumption: bool = False,
    ) -> Optional[tuple]:
        """Prueft VOR einem evcc-Schreib-Service, ob er ueberhaupt moeglich
        ist, und liefert sonst den GRUND als (art, translation_key,
        platzhalter) -- art "validation" (vom Nutzer behebbar) oder "error";
        None heisst: durchfuehren. Die Service-Handler (siehe __init__.py)
        werfen daraus einen ServiceValidationError bzw. HomeAssistantError, die
        Karte/Automation zeigt dann die konkrete Meldung statt eines stillen
        Erfolgs. Bewusst eine reine Diagnose ohne Ausnahmen: die internen
        Aufrufer (zyklische Modus-Steuerung) behalten das bool-/None-Verhalten
        und duerfen nie anfangen zu werfen."""
        if self._evcc_client is None:
            return "validation", "evcc_not_configured", {}
        if self._evcc_state is None:
            if self.data.get("evcc_reachable_last") is False:
                return "error", "evcc_not_reachable", {}
            return "error", "evcc_state_pending", {}
        if need_loadpoint and self._current_loadpoint_index() is None:
            return "validation", "evcc_loadpoint_not_found", {}
        if need_consumption and not self._current_consumption_estimate_kwh_per_100km():
            return "validation", "range_no_consumption", {}
        if need_vehicle:
            reason, match = self._evcc_vehicle_resolution()
            self._note_evcc_vehicle_resolution(reason, match, user_triggered=True)
            if reason != "ok":
                placeholders = {
                    "expected": match.erwartet_roh or "-",
                    "titles": ", ".join(match.kandidaten) or "-",
                }
                key = {
                    "kein_treffer": "evcc_vehicle_no_match",
                    "mehrdeutig": "evcc_vehicle_ambiguous",
                    "keine_fahrzeuge": "evcc_no_vehicles",
                }[reason]
                return "validation", key, placeholders
        return None

    def _evcc_vehicle_api_key(self) -> Optional[str]:
        """Interner evcc-Schluessel des Fahrzeugs (z.B. "db:8") fuer die
        vehicle-scoped Schreib-Endpunkte der evcc-Modus-/SoC-Steuerung
        (/api/vehicles/{key}/..., siehe _async_apply_evcc_mode_control()).
        ANDERS als _evcc_vehicle_key() oben (liefert den Anzeige-Titel, z.B.
        "eRifter", fuer den Sessions-basierten Home-kWh/-Kosten-Abgleich, wo
        evccs eigenes Ladelogbuch ebenfalls mit dem Titel arbeitet): evccs
        Schreib-API braucht den internen dict-Schluessel aus /api/state
        (`vehicles{}`) selbst, nicht den Titel -- ein Schreibversuch mit dem
        Titel schlaegt fehl (HTTP 400). Matched wie _evcc_vehicle_key() gegen
        CONF_EVCC_VEHICLE_NAME (dort als Titel einzugeben, wie im evcc-UI
        sichtbar) bzw. Hersteller/Modell -- anders als dort aber IMMER gegen
        die Fahrzeug-Titel aufgeloest statt eine explizite Konfiguration
        direkt zurueckzugeben, da hier in jedem Fall der Schluessel und
        nicht der eingegebene Titel gebraucht wird. None ohne evcc-Zustand,
        ohne Treffer oder bei MEHRDEUTIGEM Treffer (nie raten). Zuordnung
        ueber match_evcc_vehicle() (beide Richtungen, exakter Treffer gewinnt,
        siehe dort) -- den GRUND eines Nicht-Treffers liefert
        _evcc_vehicle_resolution()."""
        if self._evcc_state is None:
            return None
        reason, match = self._evcc_vehicle_resolution()
        return match.key if reason == "ok" else None

    def _since_setup(self, value: float, start_key: str) -> float:
        """Zieht vom absoluten/kumulativen Zaehlerwert `value` den beim
        ersten Aufruf gespeicherten Referenzwert ab (persistiert unter
        `start_key`). Ohne das wuerde ein Zaehler, der schon laenger laeuft
        als EV Assistant eingerichtet ist (z.B. evccs eigene Statistiken,
        unabhaengig von dieser Integration gefuehrt), faelschlich als "seit
        Einrichtung" interpretiert -- mit absurd hohen
        Durchschnittsverbrauchswerten als Folge, weil der Zaehler
        (Zaehler) einen viel laengeren Zeitraum abdeckt als die seit
        Einrichtung gefahrenen km (Nenner, siehe
        _vehicle_avg_consumption_kwh_per_100km())."""
        start = self.data.get(start_key)
        if start is None:
            self.data[start_key] = value
            self._save_soon()
            start = value
        return round(max(0.0, value - start), 2)

    def _evcc_home_pending(self) -> bool:
        """True, solange die Heimlade-Quellen mit evcc noch nicht belastbar
        sind: erster Sessions-Abruf nicht durch, oder (ohne explizit
        konfigurierten Fahrzeugnamen) der evcc-State fuer die automatische
        Fahrzeug-Zuordnung (_evcc_vehicle_key()) noch nicht da -- beide
        Abrufe laufen nebenlaeufig beim Start, die Reihenfolge ist nicht
        garantiert."""
        if self._evcc_client is None:
            return False
        if not self._evcc_sessions_loaded:
            return True
        return not self._opt(CONF_EVCC_VEHICLE_NAME) and self._evcc_state is None

    def _home_kwh(self) -> Optional[float]:
        """Heimladen kWh seit Einrichtung. Prioritaet: (1) aus evccs
        eigenem Ladelogbuch je Fahrzeug aufsummiert (siehe
        _refresh_evcc_sessions()/engine.aggregate_sessions_by_vehicle()),
        (2) evccs standortweite Gesamt-Ladeenergie-Statistik
        (`statistics.total.chargedKWh` aus /api/state) -- NUR wenn ein
        Wallbox-Energiezaehler fuer dieses Fahrzeug konfiguriert ist, da
        diese Statistik standortweit (nicht pro Fahrzeug) ist und sonst bei
        mehreren EV-Assistant-Instanzen faelschlich auch einem Fahrzeug
        zugerechnet wuerde, das gar nicht zuhause laedt, (3) Differenz des
        Wallbox-Energiezaehlers seit Einrichtung. (1) und (2) sind evccs
        eigene, kumulative Statistiken -- werden ungekuerzt uebernommen, da
        evcc die praeziseste Quelle ist. Fuer Savings/kWh100km gibt
        _home_kwh_since_setup() das Delta seit ev_assistant-Einrichtung.

        Seit 0.99.28 (Issue #5) kommt Quelle 1 aus einer PERSISTIERTEN
        Wasserzeichen-Laufsumme (siehe _accumulate_home_sessions()) statt aus
        einer Neu-Summierung des evcc-Logs -- monoton per Konstruktion, der
        last_known-Schutz unten gilt nur noch fuer die Rueckfallstufen 2/3.
        Bis der erste Sessions-Abruf durch ist, liefert die Funktion None
        (sonst wuerde Stufe 2 -- evccs standortweite Lifetime-Statistik --
        als Start-/Hoechstwert festgeschrieben).

        Frueherer Monotonie-Schutz (max gegen self.data["home_kwh_last_known"]):
        Produktionsvorfall 2026-09-29 -- evccs Sessions-Logbuch (Quelle 1)
        behaelt nachweislich NICHT die komplette Historie seit Einrichtung,
        sondern kann aeltere Sessions verlieren (rollierendes Fenster im
        Addon, hier auf 16 Sessions/~10 Tage geschrumpft). Die dafuer
        aufsummierte chargedEnergy fiel dadurch ueber Nacht von ~309 auf
        93.3 kWh -- ohne diesen Schutz wertet _home_kwh_since_setup() sowie
        jede Tages-/Wochen-/Monats-Perioden-Baseline (siehe kwh_periods/
        cost_periods) einen solchen Ruecksprung faelschlich als echten
        Verbrauchsrueckgang, was die naechste "seit Periodenbeginn"-Anzeige
        (z.B. "kWh heute") auf einen bizarr hohen Wert springen laesst."""
        if self._evcc_home_pending():
            # Erster Sessions-Abruf (bzw. der evcc-State fuer die automatische
            # Fahrzeug-Zuordnung) laeuft noch -- NICHT auf evccs standort-
            # weite Lifetime-Statistik (Stufe 2) ausweichen, die sonst als
            # Start-/Hoechstwert festgeschrieben wuerde (Issue #5, siehe
            # _accumulate_home_sessions()). Analog _home_cost().
            return None
        veh = self._evcc_vehicle_key()
        raw = None
        from_sessions = False
        from_wallbox = False
        if veh:
            acc = (self.data.get("home_kwh_accumulated") or {}).get(veh)
            if acc is not None:
                open_kwh = (self._evcc_open_sums.get(veh) or {}).get("chargedEnergy", 0.0)
                raw = round(acc + open_kwh, 2)
                from_sessions = True
        if raw is None and self._opt(CONF_WALLBOX_ENERGY_ENTITY) and self._evcc_state is not None:
            statistics = self._evcc_state.get("statistics") or {}
            value = (statistics.get("total") or {}).get("chargedKWh")
            if isinstance(value, (int, float)):
                raw = round(value, 2)
        if raw is None:
            start = self.data.get("wallbox_energy_start")
            if self._wallbox_energy is not None and start is not None:
                raw = round(self._wallbox_energy - start, 2)
                from_wallbox = True
        if raw is None:
            return None
        if from_sessions:
            # Wasserzeichen-Laufsumme ist per Konstruktion monoton -- der
            # last_known-Schutz gilt nur noch fuer die Rueckfallstufen 2/3.
            return raw
        last_known = self.data.get("home_kwh_last_known")
        start = self.data.get("savings_home_kwh_start")
        if (
            last_known is not None
            and raw < last_known
            and isinstance(start, (int, float))
            and abs(start - last_known) <= 0.01
        ):
            # Selbstheilung (Issue #1, fugazzy): Startwert == Hoechststand
            # bei GEFALLENEM Rohwert ist in gesundem Betrieb unmoeglich (bei
            # Stufe 3 ist der Startwert ca. 0, der Hoechststand waechst mit
            # dem Rohwert) -- es ist die Signatur eines frueheren Resets
            # (siehe async_reset_lifetime_kpis()), der wallbox_energy_start
            # zurueckgesetzt, den Hoechststand aber stehen gelassen hat:
            # "seit Einrichtung" blieb dann bis zum Ueberschreiten des alten
            # Stands bei 0. Hoechststand auf den aktuellen Rohwert. Startwert:
            # bei Stufe 3 (Wallbox-Delta seit wallbox_energy_start, das der
            # Reset auf "jetzt" gesetzt hat) ist der Rohwert bereits die
            # Energie SEIT dem Reset -- Start 0, damit sie nicht verloren
            # geht und synchron zum ebenfalls zurueckgesetzten Kilometerstand-
            # Anker zaehlt; bei Stufe 2 (Lifetime-Statistik) der Rohwert.
            self.data["home_kwh_last_known"] = raw
            self.data["savings_home_kwh_start"] = 0.0 if from_wallbox else raw
            self._log_event(
                "home_baseline_repariert",
                f"Heimladen-kWh: Hoechststand {last_known} lag ueber dem aktuellen Wert {raw} "
                "(frueherer Reset) -- Anker neu gesetzt",
            )
            self._save_soon()
            return raw
        guarded = raw if last_known is None else max(raw, last_known)
        if guarded != last_known:
            self.data["home_kwh_last_known"] = guarded
            self._save_soon()
        return guarded

    def _home_cost(self) -> Optional[float]:
        """Heimladen-Kosten direkt aus evccs Ladelogbuch je Fahrzeug
        aufsummiert -- praeziser als home_kwh * home_price, da evcc pro
        Session mit dem tatsaechlichen Tarif rechnet statt mit dem
        standortweiten Durchschnittspreis. Wie bei _home_kwh() wird der
        kumulative Wert ungekuerzt uebernommen; das Delta seit
        ev_assistant-Einrichtung liefert _home_cost_since_setup(). Gleicher
        Monotonie-Schutz wie _home_kwh() (siehe dortigen Docstring,
        Produktionsvorfall 2026-09-29) -- evccs Sessions-Logbuch kann
        aeltere Sessions verlieren, wodurch die aufsummierten Kosten
        genauso wie die kWh scheinbar sinken wuerden. Seit 0.99.28
        (Issue #5) aus der persistierten Wasserzeichen-Laufsumme (siehe
        _accumulate_home_sessions()), daher ohne last_known-Schutz."""
        veh = self._evcc_vehicle_key()
        if not veh:
            return None
        acc = (self.data.get("home_cost_accumulated") or {}).get(veh)
        if acc is None:
            return None
        # Wasserzeichen-Laufsumme (siehe _accumulate_home_sessions()) ist per
        # Konstruktion monoton -- kein last_known-Schutz mehr noetig.
        open_cost = (self._evcc_open_sums.get(veh) or {}).get("cost", 0.0)
        return round(acc + open_cost, 2)

    def _home_kwh_since_setup(self) -> Optional[float]:
        """home_kwh-Anteil seit ev_assistant-Einrichtung — fuer Savings und
        kWh/100km. Setzt einmalig beim ersten Aufruf den Referenzwert auf den
        aktuellen absoluten Zaehlerstand und gibt danach nur das Delta zurueck.
        Wird nie automatisch zurueckgesetzt, damit das Datum der Einrichtung
        erhalten bleibt, auch wenn der absolute evcc-Zaehler weiterlaeuft."""
        kwh = self._home_kwh()
        if kwh is None:
            return None
        start = self.data.get("savings_home_kwh_start")
        if start is None:
            self.data["savings_home_kwh_start"] = kwh
            self._save_soon()
            start = kwh
        return round(max(0.0, kwh - start), 2)

    def _home_cost_since_setup(self) -> Optional[float]:
        """home_cost-Anteil seit ev_assistant-Einrichtung — fuer Savings.
        Analoges Prinzip zu _home_kwh_since_setup()."""
        cost = self._home_cost()
        if cost is None:
            return None
        start = self.data.get("savings_home_cost_start")
        if start is None:
            self.data["savings_home_cost_start"] = cost
            self._save_soon()
            start = cost
        return round(max(0.0, cost - start), 2)

    async def async_reset_lifetime_kpis(
        self,
        home_kwh_since_setup: Optional[float] = None,
        home_cost_since_setup: Optional[float] = None,
        km_driven: Optional[float] = None,
    ) -> None:
        """Setzt die "seit Einrichtung"-Referenzwerte fuer Verbrauch
        (kWh/100km), Savings und CO2-Ersparnis zurueck -- fuer Faelle, in
        denen diese Kennzahlen durch fehlerhafte Sensordaten in den ersten
        Tagen nach Einrichtung dauerhaft verzerrt sind (Nutzerfeedback
        Issue #2, Jochen754: 1.944,8 kWh/100km durch einen Matching-Fehler,
        siehe _check_evcc_vehicle_match_issue()). Betrifft AUSSCHLIESSLICH
        odo_start/savings_home_kwh_start/savings_home_cost_start/
        wallbox_energy_start -- Fahrtenbuch (self.data["fahrten"]),
        Ladehistorie (self.data["totals"]), Leasing-Budget (eigener
        Vertrags-Start-km) und Wartungsplan (vergleicht gegen den
        absoluten Kilometerstand) sind davon unberuehrt.

        Ohne Parameter (None) wird der jeweilige Anker auf den aktuellen
        Absolutwert gesetzt -- das Delta seit Einrichtung ist danach 0,
        bis neue Fahrten/Ladevorgaenge dazukommen (kein Bug, siehe
        CHANGELOG). Mit Parameter wird stattdessen so zurueckgerechnet,
        dass das Delta seit Einrichtung genau dem uebergebenen Wert
        entspricht (z.B. `home_kwh_since_setup=120` bei aktuell 150 kWh
        absolut -> savings_home_kwh_start = 30) -- fuer den Fall, dass der
        Nutzer den korrekten historischen Wert kennt, statt komplett auf 0
        zurueckzusetzen.

        `wallbox_energy_start` bekommt bewusst KEINEN eigenen Parameter:
        es ist eine rein interne Hilfsgroesse fuer Stufe 3 in _home_kwh()
        (Wallbox-Energiezaehler-Delta), nicht selbst eine angezeigte
        Kennzahl -- wird deshalb immer unconditional auf jetzt gesetzt,
        unabhaengig von den drei uebrigen Parametern."""
        odo = self.data.get("odo")
        if odo is not None:
            if km_driven is not None:
                km = float(km_driven)
                if self.data.get("odo_unit") == "mi":
                    km = km / MILES_TO_KM
                self.data["odo_start"] = round(odo - km, 2)
            else:
                self.data["odo_start"] = odo
        if self._wallbox_energy is not None:
            self.data["wallbox_energy_start"] = self._wallbox_energy
        # Hoechststand (Monotonie-Schutz der Rueckfallstufen 2/3, siehe
        # _home_kwh()) mit zuruecksetzen -- sonst liefert _home_kwh() gleich
        # unten trotz des gerade neu gesetzten wallbox_energy_start weiter
        # den ALTEN Hoechststand, und "seit Einrichtung" bleibt bis zu dessen
        # Ueberschreiten bei 0 (Issue #1, fugazzy: 236 kWh eingefroren).
        self.data["home_kwh_last_known"] = None
        home_kwh = self._home_kwh()
        if home_kwh is not None:
            self.data["savings_home_kwh_start"] = (
                round(home_kwh - float(home_kwh_since_setup), 2)
                if home_kwh_since_setup is not None else home_kwh
            )
        home_cost = self._home_cost()
        if home_cost is not None:
            self.data["savings_home_cost_start"] = (
                round(home_cost - float(home_cost_since_setup), 2)
                if home_cost_since_setup is not None else home_cost
            )
        self._log_event("kennzahlen_zurueckgesetzt", "Kennzahlen seit Einrichtung zurueckgesetzt")
        self.async_set_updated_data(self.data)
        await self._save()

    def _home_price(self) -> Optional[float]:
        """Heimstrompreis. Prioritaet: (1) evccs standortweite
        Durchschnittspreis-Statistik (`statistics.total.avgPrice` aus
        /api/state) -- NUR wenn ein Wallbox-Energiezaehler fuer dieses
        Fahrzeug konfiguriert ist (siehe _home_kwh() fuer die Begruendung;
        evcc gewichtet dabei bereits selbst nach tatsaechlich geladener
        Energie), (2) der kWh-gewichtete Durchschnitt der eigenen
        Live-Entitaet (falls konfiguriert und ein gueltiger Wert vorliegt,
        siehe _home_price_average()), (3) der feste Konfigurationswert."""
        if self._opt(CONF_WALLBOX_ENERGY_ENTITY) and self._evcc_state is not None:
            statistics = self._evcc_state.get("statistics") or {}
            value = (statistics.get("total") or {}).get("avgPrice")
            if isinstance(value, (int, float)):
                return round(value, 4)
        if self._home_price_live is not None:
            avg = self._home_price_average(self._home_price_live)
            if avg is not None:
                return avg
        price = self._opt(CONF_HOME_PRICE_KWH)
        return float(price) if price is not None else None

    def _home_feedin_price(self) -> Optional[float]:
        """Einspeiseverguetung fuer die Solaranteil-/Kosten-Schaetzung von
        Heim-Ladesessions OHNE evcc (siehe _process_home_tick()) -- Entity
        hat Vorrang vor festem Wert, gleiches Muster wie CONF_HOME_PRICE_
        KWH/_ENTITY. Bewusst einfacher als _home_price() (keine evcc-Tarif-
        Prioritaet, keine kWh-gewichtete Mittelwertbildung): mit evcc kommt
        der Einspeisetarif ohnehin live aus dessen eigenem "tariffFeedIn"
        (siehe engine.min_solar_share_price_ceiling()), diese Methode wird
        nur im generischen (nicht-evcc) Pfad gebraucht."""
        entity_id = self._opt(CONF_HOME_FEEDIN_PRICE_ENTITY)
        if entity_id:
            state = self.hass.states.get(entity_id)
            if state is not None and state.state not in _INVALID:
                try:
                    return float(state.state)
                except (TypeError, ValueError):
                    pass
        price = self._opt(CONF_HOME_FEEDIN_PRICE_KWH)
        return float(price) if price is not None else None

    def _home_generic_estimate_eligible(self) -> bool:
        """Ob JETZT alle Voraussetzungen fuer die tick-basierte Solaranteil-/
        Kosten-Schaetzung einer Heim-Ladesession ohne evcc erfuellt sind
        (siehe _process_home_tick()) -- geprueft bei jedem Session-Start
        (_set_home()). Nutzeranforderung 2026-09-27: "gleiche Kosten
        ermitteln koennen, genauso richtig wie evcc es macht. Sonst macht
        das keinen Sinn" -- KEIN Fallback auf eine grobere Naeherung, wenn
        auch nur eine Voraussetzung fehlt (PV-Erzeugung, Hausverbrauch,
        Wallbox-Energiezaehler, Einspeiseverguetung, Heimstrompreis); dann
        bleibt die Schaetzung fuer diese Session komplett aus (kein
        Akkumulator). Bewusst NICHT aktiv, wenn evcc_host konfiguriert ist
        -- dort liefert bereits evccs eigenes Session-Log dieselben Werte
        praeziser (siehe _set_home()-evcc-Zweig), kein Doppel-Tracking."""
        if self._opt(CONF_EVCC_HOST):
            return False
        if not (
            self._opt(CONF_PV_GENERATION_ENTITY)
            and self._opt(CONF_HOME_CONSUMPTION_ENTITY)
            and self._opt(CONF_WALLBOX_ENERGY_ENTITY)
        ):
            return False
        return self._home_feedin_price() is not None and self._home_price() is not None

    def home_vs_external_price(self) -> Optional[dict]:
        """Vergleich Heimladen- vs. Fremdladen-Preis pro kWh, jeweils seit
        Einrichtung. Heimladen: _home_price() (bereits ein Preis, keine
        Division noetig). Fremdladen: kWh-gewichteter Durchschnitt aus den
        bestaetigten Historien-Summen (Gesamtkosten / Gesamt-kWh) -- anders
        als last_price (nur die zuletzt bestaetigte Ladung). None, wenn
        einer der beiden Preise fehlt (kein Heimstrompreis konfiguriert,
        oder noch keine Fremdladung bestaetigt)."""
        home_price = self._home_price()
        if home_price is None:
            return None
        totals = self.data.get("totals", {})
        external_kwh = totals.get("kwh", 0.0)
        if external_kwh <= 0:
            return None
        external_price = round(totals.get("kosten", 0.0) / external_kwh, 4)
        home_price = round(home_price, 4)
        return {
            "heimladen_preis_kwh": home_price,
            "fremdladen_preis_kwh": external_price,
            "differenz_kwh": round(external_price - home_price, 4),
        }

    def savings(self) -> Optional[dict]:
        """Kostenvergleich gegenueber einem Verbrenner (siehe
        engine.py::calculate_savings), oder None wenn eine der zwingend
        noetigen Groessen (Kilometerstand-Delta, Verbrenner-Verbrauch,
        Kraftstoffpreis) fehlt. Heimstrompreis und Kraftstoffpreis: der
        gewichtete Durchschnitt der jeweiligen Live-Entitaet (falls
        konfiguriert und ein gueltiger Wert vorliegt) hat Vorrang vor dem
        festen Konfigurationswert -- ein schwankender Preis wird so ueber
        die gesamte Menge/Strecke seit Einrichtung gewichtet statt nur mit
        seinem aktuellen Momentanwert angewendet zu werden. Kraftstoffpreis:
        km-gewichtet (siehe _verbrenner_price_average()) -- der Durchschnitt
        (und damit die Ersparnis) soll sich nur bewegen, wenn tatsaechlich
        gefahren wird, nicht allein durch verstreichende Zeit/neue
        Tankerkoenig-Preisticks waehrend das Fahrzeug steht. Heimstrompreis: kWh-gewichtet
        (siehe _home_price_average()) -- Heimladen wird (z.B. per evcc)
        gezielt in Guenstigpreis-Fenster gelegt, eine Zeitgewichtung wuerde
        den effektiv gezahlten Preis dadurch systematisch ueberschaetzen.
        fremdladen_kosten enthaelt zusaetzlich aufgelaufene Ladekarten-
        Grundgebuehren (siehe _ladekarten_cost_total()) -- die zaehlen zu
        "was kostet mich das EV insgesamt", auch ohne eine einzige Ladung
        in diesem Zeitraum."""
        verbrenner_l = self._opt(CONF_VERBRENNER_L_100KM)
        verbrenner_price = self._opt(CONF_VERBRENNER_PRICE_PER_LITER)
        if self._verbrenner_price_live is not None:
            avg = self._verbrenner_price_average(self._verbrenner_price_live)
            if avg is not None:
                verbrenner_price = avg
        return calculate_savings(
            km_driven=self._km_driven(),
            home_kwh=self._home_kwh_since_setup(),
            home_price_kwh=self._home_price(),
            fremdladen_kosten=self.data.get("totals", {}).get("kosten", 0.0) + self._ladekarten_cost_total(),
            verbrenner_l_100km=float(verbrenner_l) if verbrenner_l is not None else None,
            verbrenner_price_per_liter=float(verbrenner_price) if verbrenner_price is not None else None,
            home_cost=self._home_cost_since_setup(),
        )

    def _co2_per_liter_kg(self) -> float:
        """CO2-Faktor (kg/Liter) fuer den Verbrenner-Vergleich, siehe
        const.py::CO2_PER_LITER_KG. Richtet sich nach CONF_TANKERKOENIG_
        FUEL_TYPE, falls gewaehlt (dieselbe Kraftstoffsorten-Auswahl wie
        fuer die automatische Tankerkoenig-Preisermittlung) -- sonst
        Fallback auf Super/Benzin, die ueblichste Annahme fuer einen
        Kostenvergleich ohne Tankerkoenig."""
        fuel_type = self._opt(CONF_TANKERKOENIG_FUEL_TYPE)
        return CO2_PER_LITER_KG.get(fuel_type, DEFAULT_CO2_PER_LITER_KG)

    def co2_savings(self) -> Optional[dict]:
        """CO2-Bilanz gegenueber einem Verbrenner (siehe
        engine.py::calculate_co2_savings), oder None wenn eine der
        zwingend noetigen Groessen fehlt (Kilometerstand-Delta, EV-
        Strommenge, Netzstrom-CO2-Intensitaet, Verbrenner-Verbrauch).
        Nutzt dieselbe Energiebilanz wie savings()/
        _vehicle_avg_consumption_kwh_per_100km() (siehe
        _ev_kwh_total_since_setup()), daher `unknown` unter denselben
        Bedingungen wie die Verbrauchs-/Ersparnis-Sensoren."""
        verbrenner_l = self._opt(CONF_VERBRENNER_L_100KM)
        co2_per_kwh_g = self._opt(CONF_CO2_PER_KWH, DEFAULT_CO2_PER_KWH_G)
        return calculate_co2_savings(
            km_driven=self._km_driven(),
            ev_kwh_total=self._ev_kwh_total_since_setup(),
            co2_per_kwh_kg=float(co2_per_kwh_g) / 1000.0 if co2_per_kwh_g is not None else None,
            verbrenner_l_100km=float(verbrenner_l) if verbrenner_l is not None else None,
            co2_per_liter_kg=self._co2_per_liter_kg(),
        )

    def usage_profile(self) -> Optional[dict]:
        """Durchschnittlicher kWh-Bedarf pro Wochentag (siehe
        engine.py::weekday_usage_profile_from_totals()), aus der gesamten
        Fahrtenbuch-Historie seit der ersten bestaetigten Fahrt. None ohne
        Fahrten oder mit weniger als MIN_USAGE_PROFILE_DAYS Tagen Historie
        (zu wenig fuer ein aussagekraeftiges Profil).

        Berechnet aus zwei laufend gepflegten Lebenszeit-Summen je Wochentag
        (siehe _apply_trip_baselines()) statt aus einer taeglich
        aufsummierten vollen fahrten-Liste -- bleibt dadurch von einer
        Archivierung/Kuerzung dieser Liste unberuehrt; der Beobachtungs-
        zeitraum-Start ("erste Fahrt") kommt aus dem separat gefuehrten,
        durch Kuerzung ebenfalls unveraenderten fahrtenbuch_first_ts (siehe
        _apply_trip_baselines()) statt aus min(start_ts) der aktuellen
        Liste.

        Ergebnis wird pro (_fahrten_version, heutiges Datum) zwischen-
        gespeichert -- das Datum gehoert mit in den Schluessel, weil
        last_date sich auch ohne jede Fahrtenbuch-Aenderung einmal pro Tag
        weiterbewegt (siehe _fahrten_version-Kommentar in __init__)."""
        today = dt_util.now().date().isoformat()
        if (
            self._usage_profile_cache is not None
            and self._usage_profile_cache[0] == self._fahrten_version
            and self._usage_profile_cache[1] == today
        ):
            return self._usage_profile_cache[2]
        first_ts = self.data.get("fahrtenbuch_first_ts")
        if first_ts is None:
            result = None
        else:
            first_date = dt_util.as_local(dt_util.utc_from_timestamp(first_ts)).date().isoformat()
            avg_consumption = self._vehicle_avg_consumption_kwh_per_100km()
            result = weekday_usage_profile_from_totals(
                self.data.get("weekday_kwh_exact_totals") or {},
                self.data.get("weekday_km_est_totals") or {},
                avg_consumption, first_date, today, min_days=MIN_USAGE_PROFILE_DAYS,
            )
        self._usage_profile_cache = (self._fahrten_version, today, result)
        return result

    def _usage_profile_buffer_pct(self) -> float:
        """CONF_USAGE_PROFILE_BUFFER_PCT (Standard 20): nur noch der Rueckfall,
        wenn der Verbrauch und damit der km-Puffer (siehe
        _usage_profile_buffer_km()) unbekannt ist. Der Laufzeit-Override samt
        Dienst set_usage_profile_buffer_pct entfiel vor 1.0 -- der Wert
        ist kein Formularfeld mehr, ein bereits gespeicherter bleibt gueltig."""
        return float(self._opt(CONF_USAGE_PROFILE_BUFFER_PCT, DEFAULT_USAGE_PROFILE_BUFFER_PCT))

    def _usage_profile_buffer_km(self) -> float:
        """km-Puffer: Laufzeit-Override vor CONF_USAGE_PROFILE_BUFFER_KM
        (Standard 30). Gleiche Begruendung wie _usage_profile_buffer_pct()
        fuer den Override in self.data statt entry.options."""
        override = self.data.get("usage_profile_buffer_km_override")
        if override is not None:
            return float(override)
        return float(self._opt(CONF_USAGE_PROFILE_BUFFER_KM, DEFAULT_USAGE_PROFILE_BUFFER_KM))

    async def async_set_usage_profile_buffer_km(self, buffer_km: Optional[float]) -> None:
        """Setzt/loescht den km-Override (None = Reset auf Konfigurationswert),
        geklemmt auf [0, USAGE_PROFILE_BUFFER_KM_MAX]."""
        self.data["usage_profile_buffer_km_override"] = (
            None if buffer_km is None else max(0.0, min(USAGE_PROFILE_BUFFER_KM_MAX, float(buffer_km)))
        )
        self.async_set_updated_data(self.data)
        await self._async_apply_evcc_mode_control()
        self._save_soon()

    def usage_buffer_info(self, need_kwh: float) -> dict:
        """apply_usage_buffer() mit den aufgeloesten Werten und dem Verbrauch
        aus range_conversion(). Ergebnis zusaetzlich mit puffer_km (der
        wirksame km-Wert, nur bei art "km") und puffer_prozent (Rueckfall)."""
        conv = self.range_conversion()
        buffer_pct = self._usage_profile_buffer_pct()
        buffer_km = self._usage_profile_buffer_km()
        res = apply_usage_buffer(need_kwh, buffer_km, buffer_pct, conv.get("verbrauch_kwh_100km"))
        res["puffer_km"] = buffer_km if res["art"] == "km" else None
        res["puffer_prozent"] = buffer_pct
        return res

    async def async_set_weekly_full_charge_enabled(self, enabled: Optional[bool]) -> None:
        """Schreibt CONF_WEEKLY_FULL_CHARGE_ENABLED direkt in entry.data --
        ANDERS als _usage_profile_buffer_km()/async_set_usage_profile_
        buffer_km() (Laufzeit-Override in self.data, um die haeufig
        genutzte Einstellung nicht bei jeder Aenderung einen vollen Reload
        ausloesen zu lassen). Hier bewusst der schwerfaelligere Weg: der
        Schalter wird selten genutzt, dafuer bleibt der Options-Flow so
        NIE mit dem Panel-Schalter auseinander -- ein zufaelliges
        Durchklicken des Flows zeigt sonst einen scheinbar falschen/
        veralteten Wert (Produktionsfeedback 2026-09-17). entry.data statt
        entry.options: dieselbe Stelle, in die auch der Options-Flow selbst
        am Ende schreibt (siehe async_step_vergleich() dort) -- entry.options
        wird bei jedem Flow-Durchlauf komplett geleert, ein Schreiben dort
        wuerde beim naechsten Flow-Speichern wieder verschwinden.
        `enabled=None` entfernt den Key wieder (zurueck auf
        DEFAULT_WEEKLY_FULL_CHARGE_ENABLED). async_update_entry() loest
        (mit dem direkt folgenden async_schedule_reload()) einen Reload aus,
        der die evcc-Modus-/SoC-Ziele neu bewertet -- kein manueller
        _async_apply_evcc_mode_control()-Aufruf hier noetig."""
        new_data = dict(self.entry.data)
        if enabled is None:
            new_data.pop(CONF_WEEKLY_FULL_CHARGE_ENABLED, None)
        else:
            new_data[CONF_WEEKLY_FULL_CHARGE_ENABLED] = bool(enabled)
        self._log_event(
            "woechentliche_vollladung_umgeschaltet",
            f"enabled={new_data.get(CONF_WEEKLY_FULL_CHARGE_ENABLED, DEFAULT_WEEKLY_FULL_CHARGE_ENABLED)}",
        )
        # Synchron speichern (nicht _save_soon()): async_update_entry() loest
        # sofort einen Reload aus (siehe Docstring oben), der diese
        # Coordinator-Instanz abbaut -- _save_soon() garantiert einen Flush
        # nur vor einem echten HA-Shutdown, NICHT vor einem Reload waehrend
        # HA weiterlaeuft (siehe dortigen Docstring), der Log-Eintrag ginge
        # sonst bei jedem Umschalten verloren.
        await self._save()
        self.hass.config_entries.async_update_entry(self.entry, data=new_data)
        self._schedule_entry_reload()

    def _schedule_entry_reload(self) -> None:
        """Neuladen nach einer Aenderung von entry.data anstossen (es gibt keinen Update-Listener mehr, HA warnt
        davor). Nur fuer einen geladenen Eintrag."""
        if self.entry.state is ConfigEntryState.LOADED:
            self.hass.config_entries.async_schedule_reload(self.entry.entry_id)

    async def async_set_evcc_mode_control_target_soc_max(self, target_soc_max: Optional[int]) -> None:
        """Schreibt CONF_EVCC_MODE_CONTROL_TARGET_SOC_MAX direkt in
        entry.data -- gleiches Muster wie async_set_weekly_full_charge_
        enabled() oben (siehe dortigen Docstring): selten genutzt (kein
        Schieberegler-Dauerbetrieb), daher bewusst der entry.data-Weg statt
        eines reinen Laufzeit-Overrides wie bei async_set_usage_profile_
        buffer_km() -- der Options-Flow zeigt so nie einen veralteten Wert.
        `target_soc_max=None` entfernt den Key wieder (zurueck auf
        DEFAULT_EVCC_MODE_CONTROL_TARGET_SOC_MAX). async_update_entry()
        loest einen Reload aus (async_schedule_reload() direkt dahinter), der die evcc-Modus-/SoC-Ziele neu bewertet."""
        new_data = dict(self.entry.data)
        if target_soc_max is None:
            new_data.pop(CONF_EVCC_MODE_CONTROL_TARGET_SOC_MAX, None)
        else:
            new_data[CONF_EVCC_MODE_CONTROL_TARGET_SOC_MAX] = max(1, min(100, int(target_soc_max)))
        self._log_event(
            "evcc_ziel_soc_max_geaendert",
            f"target_soc_max={new_data.get(CONF_EVCC_MODE_CONTROL_TARGET_SOC_MAX, DEFAULT_EVCC_MODE_CONTROL_TARGET_SOC_MAX)}",
        )
        await self._save()
        self.hass.config_entries.async_update_entry(self.entry, data=new_data)
        self._schedule_entry_reload()

    async def async_set_evcc_realtime_override_min_solar_share(self, min_solar_share: Optional[float]) -> None:
        """Schreibt CONF_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE direkt in
        entry.data (gleiches Muster wie async_set_evcc_mode_control_target_
        soc_max()); der Options-Flow zeigt danach denselben Wert.
        `min_solar_share=None` entfernt die Option (jeder PV-Ueberschuss unter
        der Mindestladeleistung wird dann mit Netzstrom ergaenzt). Werte werden
        auf 0..100 geklemmt. Hat NICHTS mit dem festen Mindestanteil des
        Ueberschusses (15 % der Wallbox-Mindestleistung, seit 0.99.55) zu tun."""
        new_data = dict(self.entry.data)
        if min_solar_share is None:
            new_data.pop(CONF_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE, None)
        else:
            new_data[CONF_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE] = max(0.0, min(100.0, float(min_solar_share)))
        self._log_event(
            "evcc_min_solar_anteil_geaendert",
            f"min_solar_share={new_data.get(CONF_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE)}",
        )
        await self._save()
        self.hass.config_entries.async_update_entry(self.entry, data=new_data)
        self._schedule_entry_reload()

    def usage_profile_tomorrow(self) -> Optional[dict]:
        """Wochentags-Bedarf (siehe _effective_vehicle_usage_profile()) fuer
        den morgigen Wochentag, zzgl. CONF_USAGE_PROFILE_BUFFER_PCT Puffer --
        direkt mit available_kwh() vergleichbar, um zu entscheiden, ob heute
        noch (z.B. ohne PV-Ueberschuss) nachgeladen werden muss. Bis
        2026-09-22 wurde hier bewusst NUR das reine Fahrtenbuch-Profil
        (usage_profile()) genutzt, unabhaengig vom neueren, praeziseren
        Live-SoC-Profil der evcc-Modus-Steuerung -- Nutzerentscheidung
        (2026-09-22): vereinheitlicht, da inkonsistent wirkte (Nutzungsprofil-
        Sensor zeigt bereits das effektive Profil, siehe UsageProfileSensor
        in sensor.py, diese Empfehlung zeigte aber weiterhin die veraltete
        Fahrtenbuch-Zahl daneben)."""
        profile = self._effective_vehicle_usage_profile()
        if profile is None:
            return None
        tomorrow_wd = (dt_util.now().date() + timedelta(days=1)).weekday()
        raw = profile.get(tomorrow_wd)
        if raw is None:
            return None
        buf = self.usage_buffer_info(raw)
        return {
            "wochentag": _WEEKDAY_NAMES_DE[tomorrow_wd],
            "roh_kwh": raw,
            "puffer_prozent": buf["puffer_prozent"],
            "puffer_art": buf["art"],
            "puffer_km": buf["puffer_km"],
            "puffer_km_max": USAGE_PROFILE_BUFFER_KM_MAX,
            "puffer_kwh": buf["puffer_kwh"],
            "benoetigt_kwh": buf["kwh"],
        }

    def available_kwh(self) -> Optional[float]:
        """Aktuell verfuegbare Batteriekapazitaet in kWh (SoC% * nutzbare
        Kapazitaet) -- fuer den Vergleich mit usage_profile_tomorrow()."""
        if self._soc is None:
            return None
        usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        return round(self._soc / 100.0 * usable_kwh, 2)

    def _pv_forecast_tomorrow_kwh(self) -> Optional[float]:
        """Liest die optionale CONF_PV_FORECAST_ENTITY roh aus -- eine
        beliebige Sensor-Entitaet mit der PV-Ertragsprognose fuer morgen
        (z.B. Solcast "Forecast Tomorrow", Forecast.Solar "Estimated Energy
        Production - Tomorrow"). Rechnet Wh automatisch in kWh um; andere
        Integrationen liefern i.d.R. bereits kWh. None ohne konfigurierte
        Entitaet oder bei unknown/unavailable/nicht-numerischem Zustand."""
        entity_id = self._opt(CONF_PV_FORECAST_ENTITY)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (None, "unknown", "unavailable"):
            return None
        try:
            value = float(state.state)
        except (TypeError, ValueError):
            return None
        if state.attributes.get("unit_of_measurement") == "Wh":
            value /= 1000.0
        return value

    def charge_before_pv_recommended(self) -> Optional[dict]:
        """Empfehlung, ob vor dem naechsten PV-Ueberschuss noch nachgeladen
        werden sollte. None, wenn available_kwh()/usage_profile_tomorrow()
        fehlt -- siehe charge_before_pv_decision() in engine.py fuer die
        eigentliche Entscheidung (mit optionaler PV-Prognose). Erbt seit
        2026-09-22 ueber usage_profile_tomorrow() die Bevorzugung des
        Live-SoC-Profils (siehe dortigen Docstring)."""
        need = self.usage_profile_tomorrow()
        available = self.available_kwh()
        if need is None or available is None:
            return None
        pv_forecast = self._pv_forecast_tomorrow_kwh()
        # Entscheidend ist, was DEM AUTO von der PV bleibt (Prognose minus
        # Hausverbrauch), nicht die rohe Prognose fuers ganze Haus -- sonst
        # sagt die Empfehlung "Laden kann warten", waehrend die Ladesteuerung
        # ("PV fuers Auto: 0 km") zu Recht laedt (Nutzerbeobachtung 2026-11-12:
        # 19,4 kWh Prognose, 26 kWh Haus, 13 von 20 kWh Bedarf im Akku).
        # Ohne Hausprofil bleibt es bei der rohen Prognose (siehe
        # _pv_morgen_fuer_auto_kwh()).
        pv_for_car = self._pv_morgen_fuer_auto_kwh(pv_forecast)
        result = {
            "verfuegbare_kwh": available,
            "benoetigt_morgen_kwh": need["benoetigt_kwh"],
            "empfehlung": charge_before_pv_decision(
                available, need["benoetigt_kwh"], pv_for_car if pv_for_car is not None else pv_forecast
            ),
        }
        if pv_forecast is not None:
            result["pv_prognose_morgen_kwh"] = round(pv_forecast, 2)
        if pv_for_car is not None:
            result["pv_fuer_auto_morgen_kwh"] = round(pv_for_car, 2)
        return result

    def _pv_morgen_fuer_auto_kwh(self, pv_morgen_roh: Optional[float]) -> Optional[float]:
        """PV von morgen, die dem Auto bleibt: Prognose (gilt fuers ganze Haus)
        minus erwarteten Hausverbrauch (inkl. Speicherladung) des morgigen
        Wochentags laut Hausprofil, nie negativ. None ohne Prognose, ohne
        Hausprofil oder ohne Wert fuer den morgigen Wochentag -- die Aufrufer
        entscheiden dann selbst (Ladesteuerung: nicht auf morgen verlassen,
        Empfehlung: rohe Prognose wie bisher)."""
        if pv_morgen_roh is None:
            return None
        tomorrow_wd = (dt_util.now().date() + timedelta(days=1)).weekday()
        haus_profil = self.house_usage_profile()
        haus_morgen = haus_profil.get(tomorrow_wd) if haus_profil else None
        if haus_morgen is None:
            return None
        return max(0.0, pv_morgen_roh - float(haus_morgen))

    # ----- evcc-Modus-/SoC-Steuerung (siehe CONF_EVCC_MODE_CONTROL_ENABLED) --
    #
    # Nutzt seit 2026-09-22 dasselbe _effective_vehicle_usage_profile() wie
    # usage_profile_tomorrow()/charge_before_pv_recommended() oben (bis
    # dahin nutzten beide unabhaengig voneinander das reine Fahrtenbuch-
    # Profil -- vereinheitlicht, siehe Docstring dort), rechnet daraus aber
    # eine eigene, staerker vorausschauende Mindest-/Ziel-SoC-Schwelle
    # (siehe engine.py::determine_evcc_mode()) und schreibt das Ergebnis
    # tatsaechlich nach evcc zurueck (siehe _async_apply_evcc_mode_control()).

    def _kwh_used_today(self) -> Optional[float]:
        """kWh, die seit Tagesbeginn bereits verbraucht wurden -- aus dem
        Kilometerstand-Delta seit Tagesbeginn (dieselbe Baseline wie
        sensor.py::OdoDayKmSensor -- self.data["odo_periods"]["day"]) mal
        aktuellem Lebenszeit-Durchschnittsverbrauch. None ohne Kilometerstand-
        Tracking, ohne gesetzte Tages-Baseline oder ohne bekannten
        Durchschnittsverbrauch -- der Aufrufer (_evcc_mode_targets())
        behandelt "heute" dann konservativ als 0 kWh bereits verbraucht
        (voller Restbedarf, sicherer Fehlschlag als "zu wenig Rest
        angenommen")."""
        odo_km = self._odo_km()
        day_entry = (self.data.get("odo_periods") or {}).get("day")
        avg = self._vehicle_avg_consumption_kwh_per_100km()
        if odo_km is None or not day_entry or avg is None:
            return None
        if day_entry.get("key") not in (None, self._period_keys()["day"]):
            return 0.0  # Basis noch von gestern (Rollover steht aus): heute noch nichts verbraucht
        km_today = odo_km - day_entry["odo_km"]
        if km_today < 0:
            # Kilometerstand ist seit der Tages-Baseline gesunken (z.B.
            # Sensor-Ausfall/-Reset) -- kein plausibler Rueckwaertsverbrauch,
            # konservativ als "unbekannt" statt eines negativen Werts.
            return None
        return round(km_today * avg / 100.0, 2)

    def _pv_forecast_today_remaining_kwh(self) -> Optional[float]:
        """Liest die optionale CONF_PV_FORECAST_TODAY_REMAINING_ENTITY roh
        aus -- eine beliebige Sensor-Entitaet mit der noch ausstehenden
        PV-Ertragsprognose fuer den REST des heutigen Tages (z.B. Solcast
        "Forecast Remaining Today" o.ae.). ANDERS als das bestehende
        _pv_forecast_tomorrow_kwh() (dort: kompletter MORGEN-Tag,
        ausschliesslich fuer die unveraenderte charge_before_pv_recommended()-
        Empfehlung) -- bewusst getrennte Entitaet/Methode, kein Umbau der
        bestehenden Funktion. Rechnet Wh automatisch in kWh um, identisches
        Muster wie dort. None ohne konfigurierte Entitaet oder bei unknown/
        unavailable/nicht-numerischem Zustand -- der Aufrufer
        (_evcc_mode_targets()) behandelt das dann konservativ als 0 kWh
        Bonus (kein Rabatt auf den Bedarf), identisch zum Verhalten vor
        dieser Erweiterung."""
        entity_id = self._opt(CONF_PV_FORECAST_TODAY_REMAINING_ENTITY)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None or state.state in (None, "unknown", "unavailable"):
            return None
        try:
            value = float(state.state)
        except (TypeError, ValueError):
            return None
        if state.attributes.get("unit_of_measurement") == "Wh":
            value /= 1000.0
        return value

    def _urlaub_tag(self, day: date) -> bool:
        """Ob `day` in einem im Urlaubskalender gesetzten Zeitraum liegt
        ("urlaub_zeitraeume", siehe async_set_urlaub_zeitraum())."""
        return vacation_ranges_contains(self.data.get("urlaub_zeitraeume"), day.isoformat())

    def _urlaub_aktiv(self) -> bool:
        """Ob heute Urlaub ist: der Schalter (_urlaub_schalter_an()) ist "an"
        ODER heute liegt in einem Zeitraum des Urlaubskalenders. Wirkung wie
        beim Schalter (siehe unten)."""
        return (
            self._urlaub_schalter_an()
            or self._urlaub_tag(dt_util.now().date())
            or self._urlaub_zeit(time.time())
        )

    def _urlaub_zeit(self, ts: float) -> bool:
        """Ob der Zeitpunkt `ts` in einem Termin des Urlaubs-Kalenders liegt
        (Zeitfenster von Start bis Ende, siehe async_refresh_urlaub_kalender())."""
        return intervals_contain(self.data.get("urlaub_kalender_intervalle"), ts)

    def _urlaub_tag_ueberwiegend(self, day: date) -> bool:
        """Ob die Termine des Urlaubs-Kalenders mindestens die Haelfte des
        lokalen Tages `day` abdecken -- fuer Profile, die einen ganzen Tag
        als Summe fuehren (Hausverbrauch, nullte Eintraege des Fahrzeugprofils)
        und deshalb keine Uhrzeit kennen."""
        start = dt_util.start_of_local_day(day)
        end = dt_util.start_of_local_day(day + timedelta(days=1))
        return intervals_coverage_s(
            self.data.get("urlaub_kalender_intervalle"), start.timestamp(), end.timestamp()
        ) >= 0.5 * (end - start).total_seconds()

    def _urlaub_schalter_an(self) -> bool:
        """Ob die optionale Urlaubs-Entitaet (CONF_URLAUB_ENTITY) gerade
        "an" ist -- siehe const.py-Kommentar dort fuer die Wirkung
        (Wochentags-Nutzungsprofile schliessen betroffene Tage aus, evcc-
        Schreibsteuerung pausiert). Direktlesung wie _house_combined_
        reading_kwh(), kein Listener noetig (keine reaktive Verarbeitung).
        False ohne konfigurierte Entitaet, sowie bei unknown/unavailable/
        fehlendem State (fail-safe: im Zweifel normal buchen/steuern)."""
        entity_id = self._opt(CONF_URLAUB_ENTITY)
        if not entity_id:
            return False
        state = self.hass.states.get(entity_id)
        if state is None or state.state in _INVALID:
            return False
        return state.state.lower() == "on"

    def _house_combined_reading_kwh(self) -> Optional[float]:
        """Kombinierter kumulativer Zaehlerstand (Hausverbrauch + optionale
        Speicherladung) -- eine Quelle fuer sowohl die Tages-Baseline (siehe
        _update_house_usage_profile()) als auch den aktuellen Verbrauch seit
        Tagesbeginn (_house_kwh_used_today()). None ohne konfigurierten
        Hausverbrauchszaehler (Pflichtquelle) oder bei unknown/unavailable/
        nicht-numerischem Zustand. Ein defekter/fehlender Speicherwert
        (falls konfiguriert) wird stillschweigend ignoriert -- lieber nur
        Hausverbrauch zaehlen als gar nichts."""
        home_id = self._opt(CONF_HOME_CONSUMPTION_ENTITY)
        if not home_id:
            return None
        home_state = self.hass.states.get(home_id)
        if home_state is None or home_state.state in (None, "unknown", "unavailable"):
            return None
        try:
            total = float(home_state.state)
        except (TypeError, ValueError):
            return None
        if self._opt(CONF_HOME_INCLUDES_WALLBOX):
            # Gesamtzaehler inkl. Wallbox: Wallbox-Energie (ebenfalls
            # kumulativ) abziehen. Ohne gueltigen Wallbox-Stand lieber gar
            # nichts buchen als den zu hohen Gesamtwert.
            if self._wallbox_energy is None:
                return None
            total -= self._wallbox_energy
        battery_id = self._opt(CONF_BATTERY_CHARGE_ENTITY)
        if battery_id:
            battery_state = self.hass.states.get(battery_id)
            if battery_state is not None and battery_state.state not in (None, "unknown", "unavailable"):
                try:
                    total += float(battery_state.state)
                except (TypeError, ValueError):
                    pass  # Speicherwert defekt -- lieber nur Hausverbrauch als gar nichts
        return total

    def _update_house_usage_profile(self) -> None:
        """Taeglicher Rollover-Hook (aufgerufen aus _daily_lts_refresh(),
        analog _daily_kwh_period_rollover()) fuers Haus-Nutzungsprofil. Nutzt
        dieselbe update_period_baseline()-Mechanik wie die bestehenden
        Perioden (eigenes Feld "house_periods", nur die "day"-Periode wird
        gebraucht), schreibt aber zusaetzlich bei jedem ECHTEN Rollover
        (erkennbar am neu erscheinenden "prev") den abgeschlossenen
        GESTERN-Wert als neuen Fenster-Eintrag fort (siehe engine.append_
        recent_weekday_day(), USAGE_PROFILE_WINDOW_DAYS). No-op ohne
        konfigurierten Hausverbrauchszaehler."""
        value = self._house_combined_reading_kwh()
        if value is None:
            return
        periods = self.data.get("house_periods") or {}
        old_entry = periods.get("day")
        key = self._period_keys()["day"]
        new_periods = update_period_baseline(periods, {"day": key}, value, "kwh")
        self.data["house_periods"] = new_periods
        new_entry = new_periods["day"]
        if old_entry is not None and old_entry.get("key") != key and "prev" in new_entry:
            # Bei aktivem Urlaub (siehe _urlaub_aktiv()) wird der abge-
            # schlossene GESTERN-Tag GAR NICHT gebucht (kein Fenster-
            # Eintrag) statt als 0 kWh gezaehlt -- sonst wuerde ein
            # Urlaubstag den Schnitt kuenstlich nach unten ziehen. Kein
            # Retro-Abzug noetig: der Rollover-Moment IST der Buchungs-
            # zeitpunkt fuer diesen Tag, es gibt hier (anders als beim
            # Fahrtenbuch) keine spaetere Korrektur/Loeschung.
            yesterday = dt_util.now().date() - timedelta(days=1)
            if self._urlaub_schalter_an() or self._urlaub_tag(yesterday) or self._urlaub_tag_ueberwiegend(yesterday):
                return
            # Wurde der Rollover mehr als einen Tag verpasst (HA lag ueber
            # Mitternacht still), steckt in "prev" der Verbrauch MEHRERER Tage --
            # als ein einzelner Tageswert gebucht verfaelschte er den Wochentag
            # (und damit PV-Abzug/Restbedarf). Dann gar nicht buchen (analog
            # Urlaub); Baseline ist oben bereits neu gesetzt.
            try:
                missed = (dt_util.now().date() - date.fromisoformat(old_entry["key"])).days
            except (ValueError, TypeError):
                missed = 1
            if missed != 1:
                return
            # Ein Zaehler-Rueckgang (negativer Tageswert, z. B. nach einer
            # Formelaenderung am Hausverbrauchs-Sensor) ist kein Verbrauch:
            # nicht buchen (Baseline ist oben bereits neu gesetzt).
            if new_entry["prev"] < 0:
                self._log_event("hausprofil_tag_verworfen", f"{yesterday.isoformat()}: negativer Tageswert {new_entry['prev']}")
                return
            yesterday_wd = yesterday.weekday()
            house_days = dict(self.data.get("house_weekday_days") or {})
            avg_kwh = (weekday_profile_from_recent_days(house_days) or {}).get(yesterday_wd)
            applied_value = clamp_weekday_contribution(
                "exact", new_entry["prev"], avg_kwh, OUTLIER_DAMPING_FACTOR, None
            )
            self.data["house_weekday_days"] = append_recent_weekday_day(
                house_days, yesterday_wd, yesterday.isoformat(), applied_value, USAGE_PROFILE_WINDOW_DAYS
            )

    def _house_kwh_used_today(self) -> Optional[float]:
        """Kombinierter Verbrauch (Haus + optionale Speicherladung) seit
        Tagesbeginn -- aktueller Zaehlerstand minus Tages-Baseline aus
        self.data["house_periods"]["day"]. None ohne konfigurierten
        Hausverbrauchszaehler oder ohne gesetzte Baseline (z.B. direkt nach
        Aktivierung, vor dem ersten taeglichen Rollover)."""
        value = self._house_combined_reading_kwh()
        day_entry = (self.data.get("house_periods") or {}).get("day")
        if value is None or not day_entry:
            return None
        if day_entry.get("key") not in (None, self._period_keys()["day"]):
            return 0.0  # Basis noch von gestern (Rollover steht aus): heute noch nichts verbraucht
        used = value - day_entry["kwh"]
        return round(used, 2) if used >= 0 else None

    def house_usage_profile(self) -> Optional[dict]:
        """Oeffentliches Pendant zu usage_profile(), fuers Haus statt
        Fahrzeug (siehe engine.py::weekday_profile_from_recent_days()) --
        fuer HouseUsageProfileSensor (Panel: Nutzungsprofil-Tab, Karte
        "Hausnutzungsprofil", analog zur Fahrzeug-Karte darueber) sowie
        intern fuer _house_remaining_today_kwh(). None ohne konfigurierten
        Hausverbrauchszaehler oder ohne einen einzigen beobachteten
        Wochentag (z.B. direkt nach Aktivierung, vor dem ersten taeglichen
        Rollover)."""
        return weekday_profile_from_recent_days(self.data.get("house_weekday_days") or {})

    def house_usage_profile_includes_battery(self) -> bool:
        """Ob das Hausnutzungsprofil Speicherladung mit einschliesst (siehe
        CONF_BATTERY_CHARGE_ENTITY) -- rein informativ fuers Panel (Label
        "inkl. Speicherladung"), keine Rechenlogik."""
        return bool(self._opt(CONF_BATTERY_CHARGE_ENTITY))

    def _day_fraction_elapsed(self) -> float:
        """Anteil des seit Mitternacht (Lokalzeit) vergangenen Kalendertages
        (0.0-1.0) -- fuer den weichen Abbau des Tagesrestbedarfs in
        remaining_today_kwh() (siehe dortigen Docstring), einheitlich fuer
        Fahrzeug- UND Haus-Restbedarf verwendet (_evcc_mode_targets()/
        _house_remaining_today_kwh())."""
        now = dt_util.now()
        seconds = now.hour * 3600 + now.minute * 60 + now.second
        return seconds / 86400.0

    def _local_hour(self) -> int:
        """Aktuelle lokale Stunde (0-23) -- eigene Methode statt inline
        dt_util.now().hour, analog _day_fraction_elapsed() oben, damit Tests
        sie ueberschreiben koennen (siehe engine.weekly_balancing_time_
        ok())."""
        return dt_util.now().hour

    def _house_remaining_today_kwh(self) -> Optional[float]:
        """Erwarteter PV-konkurrierender Rest-Bedarf des Hauses (inkl.
        Speicherladung) fuer den Rest des heutigen Tages -- wiederverwendet
        remaining_today_kwh() (identische Rechnung wie beim Fahrzeug), nur
        mit dem Haus- statt Fahrzeugprofil. None ohne Hausprofil oder ohne
        Daten fuer den heutigen Wochentag -- der Aufrufer
        (_evcc_mode_targets()) behandelt das dann konservativ als 0 kWh
        Haus-Bedarf."""
        profile = self.house_usage_profile()
        if profile is None:
            return None
        today_wd = dt_util.now().date().weekday()
        avg_today = profile.get(today_wd)
        if avg_today is None:
            return None
        used_today = self._house_kwh_used_today() or 0.0
        return remaining_today_kwh(avg_today, used_today, self._day_fraction_elapsed())

    def _update_vehicle_discharge_profile(self) -> None:
        """Taeglicher Rollover-Hook (aufgerufen aus _daily_lts_refresh(),
        analog _update_house_usage_profile()) fuers Live-SoC-Nutzungsprofil
        (siehe _update_vehicle_discharge()/engine.vehicle_discharge_update()).
        Nutzt dieselbe update_period_baseline()-Mechanik wie house_periods --
        eigenes Feld "vehicle_discharge_periods", nur die "day"-Periode wird
        gebraucht (bleibt Grundlage fuer _vehicle_discharge_kwh_used_
        today()). Anders als beim Haus-Pendant gibt es hier KEINEN
        "Zaehler nicht konfiguriert"-Fall (vehicle_discharge_kwh_total wird
        immer gefuehrt, sobald ueberhaupt ein SoC-Sensor konfiguriert ist --
        das ist ohnehin Pflicht, siehe Schritt 1), daher kein fruehes
        return.

        Sorgt NUR NOCH dafuer, dass JEDER beobachtete Kalendertag einen
        Fenster-Eintrag bekommt (siehe engine.append_recent_weekday_day()),
        auch wenn an diesem Tag NICHTS bestaetigt wurde (dann ein Null-
        Eintrag) -- die eigentliche kWh-Buchung passiert seit der
        Bestaetigungs-Haertung (siehe VEHICLE_DISCHARGE_CONFIRM_SECONDS)
        direkt bei _book_vehicle_discharge_weekday(), zugeordnet zum Tag
        der ERSTEN Beobachtung statt zum Tag dieses Rollovers -- sonst
        wuerde eine tagelang verzoegerte Bestaetigung dem falschen
        Wochentag zugeschlagen (siehe dortiger Docstring). Ein Null-
        Eintrag hier ist ein reiner "Tag beobachtet, nichts zu buchen"-
        Marker: existiert fuer dieses Datum bereits ein echter Eintrag
        (weil doch etwas bestaetigt wurde), addiert append_recent_
        weekday_day() lediglich 0.0 dazu -- ein No-op."""
        value = self.data.get("vehicle_discharge_kwh_total", 0.0)
        periods = self.data.get("vehicle_discharge_periods") or {}
        old_entry = periods.get("day")
        key = self._period_keys()["day"]
        new_periods = update_period_baseline(periods, {"day": key}, value, "kwh")
        self.data["vehicle_discharge_periods"] = new_periods
        new_entry = new_periods["day"]
        if old_entry is not None and old_entry.get("key") != key and "prev" in new_entry:
            # ALLE zwischen dem letzten Rollover und heute uebersprungenen
            # Kalendertage nachholen, nicht nur "gestern" -- dieser Hook
            # laeuft nur einmal taeglich um 00:05 Uhr (siehe
            # _daily_lts_refresh()), OHNE Nachhol-Mechanismus, falls HA
            # genau dann neu startet/nicht laeuft: ein komplett
            # uebersprungener Tag wuerde sonst NIE einen Fenster-Eintrag
            # bekommen, obwohl _book_vehicle_discharge_weekday() ihm zu dem
            # Zeitpunkt (bei Bestaetigung) schon kWh gutgeschrieben haben
            # kann -- eine dauerhaft verwaiste Summe ohne Fenster-Eintrag
            # (siehe Vorfall: Rollover am 2026-09-07/08 uebersprungen,
            # "Montag"-Summe blieb ohne Tageszaehler, "Dienstag" bekam
            # einen Tageszaehler ohne Summe).
            #
            # "vehicle_discharge_counted_dates" (statt hier bei JEDEM
            # Kalendertag blind den Live-Urlaubsstatus abzufragen, wie vor
            # der Einfuehrung von async_apply_vehicle_discharge_urlaub_
            # since()) enthaelt bereits ENDGUELTIG entschiedene Tage --
            # entweder von einem frueheren Rollover-Durchlauf, oder (der
            # eigentliche Grund fuer dieses Set) von einer rueckwirkenden
            # Urlaubs-Korrektur, die noch VOR diesem naechtlichen Rollover
            # fuer den betroffenen Tag ausgefuehrt wurde (Produktionsvorfall
            # 2026-09-11: Abfahrt 15:05 Uhr, Urlaubsschalter erst waehrend
            # der Fahrt umgelegt -- ohne dieses Set wuerde der Rollover
            # denselben, schon korrigierten Tag anhand des dann laengst
            # aktiven Urlaubsschalters ERNEUT (und diesmal faelschlich als
            # "ganzer Tag Urlaub") bewerten und faelschlich einen normalen
            # Fenster-Eintrag fuer ihn anlegen). Nur fuer Tage, die NICHT
            # bereits entschieden sind, gilt weiterhin der bisherige Live-
            # Check -- siehe _urlaub_aktiv()-Docstring fuer die
            # verbleibende (seltene, mehrtaegige Nachhol-) Einschraenkung
            # davon.
            old_date = date.fromisoformat(old_entry["key"])
            new_date = date.fromisoformat(key)
            weekday_days = dict(self.data.get("vehicle_discharge_weekday_days") or {})
            resolved = set(self.data.get("vehicle_discharge_counted_dates") or [])
            d = old_date
            while d < new_date:
                date_key = d.isoformat()
                if date_key not in resolved:
                    # Urlaub: siehe identischer Kommentar in
                    # _update_house_usage_profile() -- ein Urlaubstag zaehlt
                    # gar nicht erst als beobachteter Tag, sonst wuerde er
                    # den Schnitt als "0 kWh Tag" trotzdem nach unten ziehen.
                    if not (self._urlaub_schalter_an() or self._urlaub_tag(d) or self._urlaub_tag_ueberwiegend(d)):
                        weekday_days = append_recent_weekday_day(
                            weekday_days, d.weekday(), date_key, 0.0, USAGE_PROFILE_WINDOW_DAYS
                        )
                    resolved.add(date_key)
                d += timedelta(days=1)
            self.data["vehicle_discharge_weekday_days"] = weekday_days
            # Set kurz halten -- aeltere Tage sind fuer keinen zukuenftigen
            # Rollover/keine Korrektur mehr relevant.
            resolved_cutoff = new_date - timedelta(days=_VEHICLE_DISCHARGE_RESOLVED_DATES_MAX_DAYS)
            self.data["vehicle_discharge_counted_dates"] = [
                dk for dk in resolved if date.fromisoformat(dk) >= resolved_cutoff
            ]

    def _vehicle_discharge_kwh_used_today(self) -> Optional[float]:
        """Analog _house_kwh_used_today(), fuers Fahrzeug: aktueller
        vehicle_discharge_kwh_total-Stand minus Tages-Baseline. None ohne
        gesetzte Baseline (z.B. direkt nach dem Update auf diese Version,
        vor dem ersten taeglichen Rollover) -- der Aufrufer
        (_evcc_mode_targets()) faellt dann auf die aeltere, Fahrtenbuch-
        basierte _kwh_used_today() zurueck."""
        day_entry = (self.data.get("vehicle_discharge_periods") or {}).get("day")
        if not day_entry:
            return None
        if day_entry.get("key") not in (None, self._period_keys()["day"]):
            return 0.0  # Basis noch von gestern (Rollover steht aus): heute noch nichts verbraucht
        used = self.data.get("vehicle_discharge_kwh_total", 0.0) - day_entry["kwh"]
        return round(used, 2) if used >= 0 else None

    def vehicle_discharge_usage_profile(self) -> Optional[dict]:
        """Oeffentliches Pendant zu usage_profile()/house_usage_profile(),
        aus dem Live-SoC-Ratchet statt dem Fahrtenbuch (siehe
        engine.vehicle_discharge_update()) -- erfasst Fahr- UND
        Standby-Verbrauch gemeinsam, im Gegensatz zu usage_profile() (nur
        waehrend erkannter Fahrten). Wird in _effective_vehicle_usage_
        profile() mit usage_profile() zusammengefuehrt (siehe dort); nicht
        direkt in _evcc_mode_targets() verwendet. None ohne einen einzigen
        beobachteten Wochentag (z.B. direkt nach dem Update auf diese
        Version)."""
        return weekday_profile_from_recent_days(self.data.get("vehicle_discharge_weekday_days") or {})

    def _effective_vehicle_usage_profile(self) -> Optional[dict]:
        """Nutzungsprofil fuer _evcc_mode_targets(): ausschliesslich
        vehicle_discharge_usage_profile() (Live-SoC, erfasst Fahr- UND
        Standby-Verbrauch). Bis 2026-09-23 fiel dies je Wochentag EINZELN
        auf das (ungenauere) Fahrtenbuch-Profil zurueck, solange fuer
        diesen Wochentag noch keine Live-SoC-Daten vorlagen -- das hat
        Urlaubstage NICHT ausgeschlossen (anders als der Live-Tracker) und
        haette so die allerersten Profilwerte einer Neuinstallation
        verzerren koennen, faellt aber genau in dem Zeitraum an, den sie am
        wenigsten braucht: waehrend der ersten 1-2 Wochen nach Einrichtung,
        bis der Live-Tracker fuer jeden Wochentag mindestens einen Tag
        gesehen hat. Nutzerentscheidung 2026-09-23: den ungenauen Fallback
        ganz weglassen statt ihn ebenfalls urlaubs-bereinigt nachzubauen --
        "der nutzer weiss ja, es dauert 2 wochen bis er die ersten werte
        bekommt". None (bzw. ein je Wochentag unvollstaendiges Dict) bis
        dahin ist bewusst in Kauf genommen; _evcc_mode_targets() behandelt
        einen fehlenden Wochentag konservativ als 0 kWh Bedarf."""
        return self.vehicle_discharge_usage_profile()

    def _evcc_mode_targets(self) -> Optional[dict]:
        """Berechnet Ziel-Modus + Min-/Ziel-SoC fuer die evcc-Schreib-
        steuerung (siehe _async_apply_evcc_mode_control()). Liefert sowohl
        den Tages-Nutzungsprofil-Modus ("modus") als auch den davon
        abgeleiteten, um die Echtzeit-PV-Uebersteuerung ergaenzten Modus
        ("modus_effektiv", siehe engine.apply_realtime_pv_override()/
        _evcc_realtime_pv_surplus_w()) -- _async_apply_evcc_mode_control()
        schreibt "modus_effektiv" an evcc, EvccModeControlSensor zeigt ihn
        als Zustand. Nutzt
        _effective_vehicle_usage_profile() statt usage_profile() direkt --
        siehe dort fuer die Bevorzugung des Live-SoC-basierten Profils (auch
        Standby-Verbrauch) gegenueber dem reinen Fahrtenbuch-Profil, samt
        Uebergangs-Fallback. Ebenso bevorzugt _vehicle_discharge_kwh_used_
        today() gegenueber der aelteren, Odometer-basierten
        _kwh_used_today(), aus demselben Grund. None, wenn kein Profil
        (weder Live-SoC noch Fahrtenbuch) oder available_kwh() fehlt
        (identische Vorbedingung wie charge_before_pv_recommended() fuer
        Letzteres). Ist eine woechentliche Balancing-Vollladung faellig
        (siehe CONF_WEEKLY_FULL_CHARGE_ENABLED/weekly_balancing_due()),
        ueberstimmt apply_weekly_balancing_override() modus/target_soc mit
        "minpv"/100 -- min_soc/min_kwh/target_kwh bleiben bewusst die
        profilbasierten Werte (nur Anzeige/Transparenz, nicht das, was
        tatsaechlich an evcc geschrieben wird, siehe dortigen Docstring).
        Zusaetzlich hebt engine.apply_opportunistic_surplus_target() das
        zurueckgegebene "target_soc" auf "target_soc_max" an (Default 100,
        siehe naechster Absatz), solange bei mode == "pv" ausreichend echter
        PV-Ueberschuss anliegt -- "ueberschuss_ziel_erweitert_aktiv" zeigt,
        ob das gerade der Fall ist.

        "target_soc_max" (CONF_EVCC_MODE_CONTROL_TARGET_SOC_MAX, Default 80)
        deckelt sowohl das profilbasierte Tages-Ziel als auch die
        Ueberschuss-Zielanhebung oben -- schuetzt die Fahrzeugbatterie vor
        taeglichem Vollladen (Nutzerwunsch 2026-09-29). Greift NICHT bei
        einer faelligen woechentlichen Balancing-Vollladung: die Deckelung
        wird im Funktionskoerper VOR apply_weekly_balancing_override()
        angewandt, welche target_soc bei Faelligkeit danach explizit
        (unabhaengig vom gedeckelten Wert) auf 100 setzt -- bewusst so, da
        diese Vollladung separat opt-in ist und genau deswegen gelegentlich
        eine echte 100%-Vollladung braucht."""
        profile = self._effective_vehicle_usage_profile()
        available = self.available_kwh()
        if profile is None or available is None:
            return None
        today_wd = dt_util.now().date().weekday()
        tomorrow_wd = (dt_util.now().date() + timedelta(days=1)).weekday()
        used_today = self._vehicle_discharge_kwh_used_today()
        if used_today is None:
            used_today = self._kwh_used_today() or 0.0
        rest_heute_roh = remaining_today_kwh(profile.get(today_wd, 0.0), used_today, self._day_fraction_elapsed())
        # Roh (kann None sein, ohne konfigurierte Entitaet) getrennt von der
        # unten mit "or 0.0" geglaetteten pv_rest_heute_roh gehalten -- fuer
        # das Balancing-Zeit-Gate weiter unten muss "nicht konfiguriert" von
        # "konfiguriert, aber 0" unterscheidbar bleiben (siehe
        # weekly_balancing_time_ok()).
        pv_rest_heute_roh_optional = self._pv_forecast_today_remaining_kwh()
        pv_rest_heute_roh = pv_rest_heute_roh_optional or 0.0
        # Die Haus-/Speicher-PV-Konkurrenz wird ZUERST von der PV-Prognose
        # abgezogen, nicht vom Fahrzeug-Restbedarf -- die rohe PV-Prognose
        # ist fuer das GESAMTE Haus, nicht fuers Auto allein (siehe
        # CONF_HOME_CONSUMPTION_ENTITY-Kommentar in const.py).
        haus_rest_heute = self._house_remaining_today_kwh() or 0.0
        pv_fuer_auto = net_need_after_pv_kwh(pv_rest_heute_roh, haus_rest_heute)
        rest_heute = net_need_after_pv_kwh(rest_heute_roh, pv_fuer_auto)
        # PV-Ueberschuss, der nach Deckung des heutigen Rohbedarfs von der
        # heutigen PV-Prognose noch uebrig bleibt -- reduziert nicht nur
        # "rest_heute" (s.o.), sondern zusaetzlich den morgigen/uebermorgigen
        # Rohbedarf (min_raw/target_raw unten): wird der heutige Ueberschuss
        # tatsaechlich eingefangen (normaler "pv"-Modus), erhoeht er den
        # Akkustand und steht damit auch fuer die naechsten Tage zur
        # Verfuegung. Ohne diesen Schritt wuerde ein sonniger Tag mit viel
        # Ueberschuss dafuer ungenutzt verworfen, waehrend fuers Erreichen des
        # EVCC_MODE_TARGET_DAYS-Puffers trotzdem sofort Netzladen erzwungen
        # wuerde (Produktionsvorfall 2026-09-24: Fahrzeug lud nachts durch,
        # obwohl tagsueber reichlich PV fuer den kompletten Rest-Bedarf zu
        # erwarten war). EVCC_MODE_TARGET_DAYS wurde am selben Tag noch von 2
        # auf 1 zurueckgenommen (zweiter Produktionsvorfall, siehe dortigen
        # Kommentar in const.py) -- diese PV-Ueberschuss-Anrechnung bleibt
        # trotzdem sinnvoll, da rest_heute (s.o.) weiterhin vom heutigen
        # Ueberschuss profitiert.
        pv_ueberschuss_nach_heute = net_need_after_pv_kwh(pv_fuer_auto, rest_heute_roh)
        # Bedarf von morgen erst am Abend (siehe tomorrow_need_due): tagsueber und
        # nach Mitternacht zaehlt nur der Rest von heute (plus Puffer unten).
        morgen_faellig = self._tomorrow_need_due()
        min_raw = net_need_after_pv_kwh(
            rest_heute + (profile.get(tomorrow_wd, 0.0) if morgen_faellig else 0.0),
            pv_ueberschuss_nach_heute,
        )
        min_buf = self.usage_buffer_info(min_raw)
        min_kwh = min_buf["kwh"]
        target_raw = net_need_after_pv_kwh(
            rest_heute
            + (weekday_usage_profile_window_kwh(profile, tomorrow_wd, EVCC_MODE_TARGET_DAYS) if morgen_faellig else 0.0),
            pv_ueberschuss_nach_heute,
        )
        target_buf = self.usage_buffer_info(target_raw)
        target_kwh = target_buf["kwh"]
        usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        mode = determine_evcc_mode(available, min_kwh, target_kwh)
        # Sanftes Nachladen: entschaerft ein "now" (einzige Eingriffsstelle,
        # VOR dem Balancing-Override); jeder andere Basismodus bleibt.
        nachladen = self._evcc_nachladen(mode, available, rest_heute, min_kwh)
        mode = nachladen["modus"]
        target_soc = kwh_to_soc_percent(target_kwh, usable_kwh)
        # Obergrenze fuers taeglich-profilbasierte Ziel-SoC (siehe CONF_EVCC_
        # MODE_CONTROL_TARGET_SOC_MAX-Kommentar in const.py, Nutzerwunsch
        # 2026-09-29: "das soll auch fuer die automatische ladung dann das
        # max sein. um nicht immer bis 100% zu laden") -- VOR dem Balancing-
        # Override unten geklemmt, damit eine faellige woechentliche
        # Vollladung (bewusst separat opt-in, siehe CONF_WEEKLY_FULL_CHARGE_
        # ENABLED) weiterhin auf echte 100% kommt, statt hier schon
        # gedeckelt zu werden.
        target_soc_max = int(self._opt(CONF_EVCC_MODE_CONTROL_TARGET_SOC_MAX, DEFAULT_EVCC_MODE_CONTROL_TARGET_SOC_MAX))
        if target_soc is not None:
            target_soc = min(target_soc, target_soc_max)
        # Sanftes Laden (entschaerftes "now" -> "minpv"): evccs min_soc steht dort auf 0,
        # der Bedarf wird ueber das Ladeziel (limitSoc) erreicht. Liegt es unter dem
        # aktuellen SoC (target_soc_max kleiner als der Bedarf), laedt evcc im Modus minpv
        # gar nicht -- der Bedarf wird nie gedeckt und die Steuerung eskaliert spaeter auf
        # "now" mit voller Leistung (Issue #65: Maximum 20 %, SoC 24 %, Bedarf 56 %). Das
        # Ladeziel darf deshalb hier nicht unter den Mindest-Bedarf fallen; die Deckelung
        # bleibt fuer das Komfort-Ziel und die Ueberschuss-Zielanhebung.
        if target_soc is not None and nachladen["entschaerft"] and mode == "minpv":
            bedarf_soc = kwh_to_soc_percent(min_kwh, usable_kwh)
            if bedarf_soc is not None:
                target_soc = max(target_soc, min(100, bedarf_soc))
        balancing_enabled = bool(self._opt(CONF_WEEKLY_FULL_CHARGE_ENABLED, DEFAULT_WEEKLY_FULL_CHARGE_ENABLED))
        balancing_due = False
        naechste_vollladung_faellig_ts = None
        if balancing_enabled:
            interval_days = float(
                self._opt(CONF_WEEKLY_FULL_CHARGE_INTERVAL_DAYS, DEFAULT_WEEKLY_FULL_CHARGE_INTERVAL_DAYS)
            )
            letzter_ts = self.data.get("vollladung_letzter_ts")
            jetzt_ts = dt_util.utcnow().timestamp()
            balancing_due = weekly_balancing_due(letzter_ts, jetzt_ts, interval_days)
            naechste_vollladung_faellig_ts = (
                jetzt_ts if letzter_ts is None else letzter_ts + interval_days * 86400.0
            )
        # balancing_due bleibt die reine Intervall-Faelligkeit (Anzeige im
        # "balancing_faellig"-Attribut) -- ob JETZT tatsaechlich erzwungen
        # wird, haengt zusaetzlich vom Tageszeit-Gate ab (siehe
        # engine.weekly_balancing_time_ok()-Docstring): Netzstrom-Erzwingen
        # (minpv) erst am Tagesende. Davor wird nur das Ziel auf 100 %
        # angehoben (Modus bleibt), damit vorhandener Ueberschuss schon
        # jetzt ins Auto geht (Nutzerfeedback 2026-10-12).
        # Bedarf bis 100 % (kWh); None ohne bekannten SoC -> nur die reine
        # "PV-Tag vorbei"-Bedingung.
        balancing_need_kwh = (
            max(0.0, 100.0 - float(self._soc)) / 100.0 * usable_kwh if isinstance(self._soc, (int, float)) else None
        )
        # PV von morgen, die dem Auto bleibt: Prognose (gilt fuers ganze Haus)
        # minus erwarteten Hausverbrauch (inkl. Speicherladung) des morgigen
        # Wochentags. Ohne Hausprofil/Wochentagswert None -> der Aufrufer
        # verlaesst sich dann NICHT auf morgen und erzwingt wie bisher am
        # Tagesende (Nutzerfeedback 2026-10-12: 7,8 kWh Prognose gaukelten
        # genug PV vor, das Haus braucht davon das meiste).
        pv_morgen_roh = self._pv_forecast_tomorrow_kwh()
        pv_morgen_fuer_auto = self._pv_morgen_fuer_auto_kwh(pv_morgen_roh)
        balancing_trigger = balancing_due and weekly_balancing_time_ok(
            pv_rest_heute_roh_optional,
            self._local_hour(),
            WEEKLY_BALANCING_PV_REST_THRESHOLD_KWH,
            WEEKLY_BALANCING_FALLBACK_HOUR,
            pv_fuer_auto_kwh=pv_fuer_auto,
            need_kwh=balancing_need_kwh,
            night_end_hour=WEEKLY_BALANCING_NIGHT_END_HOUR,
            margin=WEEKLY_BALANCING_PV_MARGIN,
            pv_morgen_kwh=pv_morgen_fuer_auto,
        )
        self._balancing_state = {"due": balancing_due, "forced": balancing_trigger, "ts": dt_util.utcnow().timestamp()}
        # Nachlauf bis 100 % (siehe _maybe_mark_vollladung_erreicht()): nach den 98 % zaehlt die
        # Vollladung als erledigt, das Ziel bleibt aber bis zum Ende des Nachlaufs auf 100 %.
        nachlauf = self.data.get("vollladung_nachlauf") if balancing_enabled else None
        nachlauf_aktiv = vollladung_nachlauf_aktiv(
            nachlauf, self._soc if isinstance(self._soc, (int, float)) else None,
            dt_util.utcnow().timestamp(), VOLLLADUNG_NACHLAUF_MAX_S, VOLLLADUNG_NACHLAUF_SOC_DONE,
            self._own_vehicle_plugged(self._current_loadpoint()),
        )
        mode, target_soc = apply_weekly_balancing_override(
            mode, target_soc, balancing_due or nachlauf_aktiv,
            forced=balancing_trigger or bool(nachlauf_aktiv and nachlauf.get("erzwungen")),
        )
        # Zweite, schnellere Entscheidungsebene (siehe engine.apply_realtime_
        # pv_override()-Docstring): hebt "mode" (die obige Tages-Logik) in
        # Echtzeit von "pv" auf "minpv" an, wenn der aktuelle PV-Ueberschuss
        # sonst ungenutzt ins Netz ginge. last_effective_mode kommt aus dem
        # zuletzt tatsaechlich an evcc geschriebenen Modus (self.data
        # ["evcc_mode_control"]["modus"], siehe _async_apply_evcc_mode_
        # control()) -- das haelt die Hysterese stabil, auch wenn
        # _evcc_mode_targets() mehrfach pro Zyklus aufgerufen wird (Sensor +
        # Schreibpfad), da dieselbe Referenz fuer alle Aufrufe gilt.
        pv_surplus_w = self._evcc_realtime_pv_surplus_w()
        pv_power_w = self._evcc_pv_power_w()
        wallbox_min_power_w = float(self._opt(CONF_WALLBOX_MIN_POWER_W, DEFAULT_WALLBOX_MIN_POWER_W))
        last_effective_mode = (self.data.get("evcc_mode_control") or {}).get("modus")
        # Wirtschaftliche Kappung (siehe CONF_EVCC_REALTIME_OVERRIDE_MIN_
        # SOLAR_SHARE-Kommentar in const.py, Nutzerwunsch 2026-09-24: "ich
        # würde schon netzstrom dazu nehmen, aber nur wenn wirtschaftlich
        # passt", praezisiert: "dann kann es doch automatisch berechnet
        # werden ... bleibt es dynamisch, wenn man den netzkostensensor
        # zentral aendert") -- die Mischpreis-Obergrenze wird bei JEDEM
        # Zyklus live aus evccs eigenen Tarifen neu berechnet, kein fester
        # eingetragener Preis. Fehlt einer der Werte, bleibt apply_
        # realtime_pv_override() bei der reinen Watt-Schwelle (siehe
        # dortigen Docstring).
        feedin_price = self._evcc_state.get("tariffFeedIn") if self._evcc_state is not None else None
        grid_price = self._evcc_state.get("tariffGrid") if self._evcc_state is not None else None
        feedin_price = feedin_price if isinstance(feedin_price, (int, float)) else None
        grid_price = grid_price if isinstance(grid_price, (int, float)) else None
        min_solar_share_pct = self._opt(CONF_EVCC_REALTIME_OVERRIDE_MIN_SOLAR_SHARE)
        max_blended_price = None
        if min_solar_share_pct is not None and feedin_price is not None and grid_price is not None:
            max_blended_price = min_solar_share_price_ceiling(float(min_solar_share_pct), feedin_price, grid_price)
        if pv_surplus_w is None:
            # Kein evcc-State (noch) verfuegbar -- konservativ die Tages-
            # Logik unveraendert lassen statt mit einem Platzhalterwert
            # (z.B. 0) faelschlich hoch-/nicht hochzustufen.
            effective_mode = mode
        else:
            effective_mode = apply_realtime_pv_override(
                mode, pv_surplus_w, wallbox_min_power_w,
                last_effective_mode=last_effective_mode,
                feedin_price=feedin_price,
                grid_price=grid_price,
                max_blended_price=max_blended_price,
                pv_power_w=pv_power_w,
                min_surplus_share_pct=EVCC_REALTIME_OVERRIDE_MIN_SURPLUS_PCT_DEFAULT,
            )
        # Transparenz-Attribut (siehe EvccModeControlSensor-Docstring):
        # zeigt den Mischpreis eines Netz-Zuschusses IMMER, wenn gerade
        # ein "minpv"-Kandidat vorliegt (0 < Ueberschuss < Mindestleistung)
        # UND Tarife bekannt sind -- unabhaengig davon, ob die Kappung
        # oben ueberhaupt konfiguriert ist, damit sich ein sinnvoller
        # Schwellwert dafuer erst beobachten laesst.
        # Derselbe auf die PV-Erzeugung gedeckelte Wert wie in apply_realtime_
        # pv_override() (cap_surplus_to_generation(), 0.99.60), sonst zeigt das
        # Attribut einen anderen Mischpreis, als der Override tatsaechlich nutzt.
        pv_override_mischpreis_kwh = None
        pv_surplus_gedeckelt_w = (
            cap_surplus_to_generation(pv_surplus_w, pv_power_w) if pv_surplus_w is not None else None
        )
        if (
            pv_surplus_gedeckelt_w is not None
            and 0 < pv_surplus_gedeckelt_w < wallbox_min_power_w
            and feedin_price is not None
            and grid_price is not None
        ):
            pv_override_mischpreis_kwh = blended_charge_price(
                pv_surplus_gedeckelt_w, wallbox_min_power_w, feedin_price, grid_price,
            )
        # Ueberschuss-Zielanhebung (siehe engine.apply_opportunistic_surplus_
        # target()-Docstring): hebt target_soc auf 100 an, solange ueberhaupt
        # echter positiver Ueberschuss anliegt und der Tagesbedarf laut
        # Profil bereits gedeckt ist (mode == "pv") -- sonst wuerde evccs
        # eigene Ladegrenze jeden Ueberschuss darueber hinaus ungenutzt
        # lassen. Reicht der Ueberschuss allein nicht fuer reines PV-Laden,
        # uebernimmt die obige apply_realtime_pv_override()-Hochstufung auf
        # "minpv" automatisch den kleinen Netz-Zuschuss zur Differenz --
        # dieselbe Kompromisslogik wie in der Vor-Ziel-Phase, kein separater
        # Schwellenwert hier noetig. pv_power_w (echte Erzeugung, siehe
        # engine-Docstring) zusaetzlich uebergeben -- pv_surplus_w ist nur
        # -gridPower und kann nachts bei 0W echter PV durch reines Bilanz-
        # rauschen leicht positiv sein (Produktionsvorfall 2026-09-21).
        # Debounce-Zustand (Instanzattribute, siehe __init__()) wird hier
        # aktualisiert -- _evcc_mode_targets() wird sowohl vom Schreibpfad
        # als auch vom Sensor aufgerufen, beide sollen denselben (bereits
        # angehobenen) target_soc sehen.
        # ceiling_soc=target_soc_max (statt des Funktions-Defaults 100):
        # ohne diese Uebergabe wuerde die Ueberschuss-Zielanhebung das
        # taeglich gedeckelte Ziel-SoC oben bei echtem PV-Ueberschuss
        # trotzdem auf 100 hochsetzen -- genau das Verhalten, das die neue
        # Obergrenze ja gerade verhindern soll ("nicht immer bis 100% laden").
        ziel_war_aktiv = self._ueberschuss_ziel_aktiv
        sonne_unten = self._sun_below_horizon()
        target_soc, self._ueberschuss_ziel_aktiv, self._ueberschuss_ziel_pending_seit_ts = (
            apply_opportunistic_surplus_target(
                mode,
                target_soc,
                pv_surplus_w,
                pv_power_w,
                self._ueberschuss_ziel_aktiv,
                self._ueberschuss_ziel_pending_seit_ts,
                dt_util.utcnow().timestamp(),
                EVCC_UEBERSCHUSS_ZIEL_HOLD_S,
                ceiling_soc=target_soc_max,
                sonne_unten=sonne_unten,
            )
        )
        if ziel_war_aktiv != self._ueberschuss_ziel_aktiv:
            if self._ueberschuss_ziel_aktiv:
                grund = "ueberschuss_da"
            elif sonne_unten is True:
                grund = "sonne_unten"
            elif mode != "pv":
                grund = "modus_nicht_pv"
            else:
                grund = "pv_weg"
            self._log_event(
                "ziel_anhebung_geaendert",
                f"{'an' if self._ueberschuss_ziel_aktiv else 'aus'}, grund={grund}, "
                f"pv_w={pv_power_w}, ueberschuss_w={pv_surplus_w}",
            )
        # Basismodus pv: Ziel immer = maximales Ziel-SoC (siehe engine.
        # pv_mode_target()); die Ueberschuss-Zielanhebung oben ist dort damit
        # ohnehin enthalten, ihr Zustand wird nur weitergefuehrt.
        target_soc = pv_mode_target(mode, target_soc, target_soc_max)
        # Zustand fuer die Wiederherstellung nach Reload/Neustart (Issue #27)
        # im Speicher mitfuehren; "ts" = letzte Auswertung, solange aktiv.
        # Gespeichert wird bei Wechsel sofort gebuendelt, sonst hoechstens
        # alle EVCC_UEBERSCHUSS_ZIEL_HEARTBEAT_SAVE_S (Absturzschutz).
        jetzt_ts = dt_util.utcnow().timestamp()
        alt = self.data.get("ueberschuss_ziel") or {}
        if self._ueberschuss_ziel_aktiv or alt.get("aktiv"):
            self.data["ueberschuss_ziel"] = {"aktiv": bool(self._ueberschuss_ziel_aktiv), "ts": jetzt_ts}
            if (
                bool(alt.get("aktiv")) != bool(self._ueberschuss_ziel_aktiv)
                or jetzt_ts - self._ueberschuss_ziel_gespeichert_ts >= EVCC_UEBERSCHUSS_ZIEL_HEARTBEAT_SAVE_S
            ):
                self._ueberschuss_ziel_gespeichert_ts = jetzt_ts
                self._save_soon()
        return {
            "modus": mode,
            "modus_effektiv": effective_mode,
            "pv_override_aktiv": effective_mode != mode,
            "pv_ueberschuss_w": pv_surplus_w,
            "pv_leistung_w": pv_power_w,
            "min_kwh": min_kwh,
            "target_kwh": target_kwh,
            # Entschaerftes "now": evccs Min-SoC laedt unabhaengig vom Modus
            # sofort mit voller Leistung (minSocNotReached -> fastCharging),
            # daher in genau diesem Fall 0 schreiben.
            "min_soc": 0 if nachladen["entschaerft"] else kwh_to_soc_percent(min_kwh, usable_kwh),
            "target_soc": target_soc,
            "target_soc_max": target_soc_max,
            "nachladen_status": nachladen["status"],
            "nachladen_grund": nachladen["grund"],
            "nachladen_halt": nachladen["halt"],
            "nachladen_horizont_lang": nachladen["horizont_lang"],
            "nachladen_ab": nachladen["nachladen_ab"],
            "abfahrt_frist": nachladen["abfahrt_frist"],
            "frist_quelle": nachladen["frist_quelle"],
            "sofort_kwh": nachladen["sofort_kwh"],
            "sofort_km": nachladen["sofort_km"],
            "ueberschuss_ziel_erweitert_aktiv": self._ueberschuss_ziel_aktiv,
            "verfuegbare_kwh": available,
            "rest_heute_kwh": rest_heute,
            "rest_heute_roh_kwh": rest_heute_roh,
            "pv_rest_heute_roh_kwh": pv_rest_heute_roh,
            "haus_rest_heute_kwh": haus_rest_heute,
            "pv_fuer_auto_kwh": pv_fuer_auto,
            "pv_ueberschuss_puffer_kwh": pv_ueberschuss_nach_heute,
            "puffer_art": min_buf["art"],
            "puffer_km": min_buf["puffer_km"],
            "puffer_kwh": min_buf["puffer_kwh"],
            "puffer_prozent": min_buf["puffer_prozent"],
            "pv_override_mischpreis_kwh": pv_override_mischpreis_kwh,
            "pv_override_max_mischpreis_kwh": max_blended_price,
            "pv_override_min_solar_share_pct": None if min_solar_share_pct is None else float(min_solar_share_pct),
            "wallbox_min_power_w": wallbox_min_power_w,
            "balancing_enabled": balancing_enabled,
            # "aktiv" = Override wirksam (Ziel 100 %, auch schon waehrend
            # des Solartags, Stufe 1); "erzwungen" = zusaetzlich Tageszeit-
            # Gate durch, also minpv erzwungen (Stufe 2, siehe
            # engine.apply_weekly_balancing_override()). Die Karten zeigen
            # "laedt auf 100 %" anhand von "aktiv" (Nutzerfeedback 2026-10-12:
            # Knopf pulsierte nicht mehr, obwohl die Vollladung lief).
            "balancing_faellig": balancing_due,
            "balancing_aktiv": balancing_due or nachlauf_aktiv,
            "balancing_nachlauf": nachlauf_aktiv,
            "balancing_erzwungen": bool(balancing_trigger or (nachlauf_aktiv and nachlauf.get("erzwungen"))),
            "naechste_vollladung_faellig_ts": naechste_vollladung_faellig_ts,
        }

    def _current_loadpoint_index(self) -> Optional[int]:
        """Wie _current_loadpoint(), liefert aber den 1-basierten evcc-API-
        Index statt des Loadpoint-Objekts -- fuer Schreibzugriffe (Modus/
        SoC)."""
        if self._evcc_state is None:
            return None
        loadpoints = self._evcc_state.get("loadpoints") or []
        title = self._opt(CONF_EVCC_LOADPOINT_TITLE)
        if title:
            for i, lp in enumerate(loadpoints, start=1):
                if lp.get("title") == title:
                    return i
            return None
        return 1 if loadpoints else None

    def _update_soc_scope_issue(self, min_scope: Optional[str], limit_scope: Optional[str]) -> None:
        """Repair-Issue (Einstellungen -> System -> Repariere) fuer eine
        fehlgeschlagene Min- und/oder Ziel-SoC-Scope-Probe -- analog
        _check_entity_health(). Feuert schon, wenn NUR eine der beiden
        Eigenschaften fehlschlaegt (z.B. reale evcc-0.314.5-Situation:
        limitSoc-Scope gefunden, minSoc-Scope nicht) -- die Steuerung ist
        dann nur teilweise wirksam. Modus-Steuerung laeuft in jedem Fall
        weiter (siehe _async_apply_evcc_mode_control()), daher aktiv
        sichtbar statt nur im Log."""
        issue_id = f"{self.entry.entry_id}_evcc_soc_scope_failed"
        if min_scope is not None and limit_scope is not None:
            if self._soc_scope_issue_active:
                self._soc_scope_issue_active = False
                ir.async_delete_issue(self.hass, DOMAIN, issue_id)
                self._log_event("problem_behoben", "evcc SoC-Scope wieder ermittelbar")
            return
        if not self._soc_scope_issue_active:
            self._soc_scope_issue_active = True
            ir.async_create_issue(
                self.hass, DOMAIN, issue_id,
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="evcc_soc_scope_failed",
                translation_placeholders={"host": self._opt(CONF_EVCC_HOST) or ""},
            )
            self._log_event(
                "problem_erkannt",
                f"evcc SoC-Scope nicht ermittelbar (min={min_scope}, limit={limit_scope})",
            )

    async def _evcc_scope(
        self, key: str, loadpoint_id: int, vehicle_name: Optional[str], prop: str, state_field: str
    ) -> Optional[str]:
        """Liefert den gecachten Scope fuer eine Steuer-Eigenschaft (siehe
        evcc_client.py::async_probe_scope()) unter `key` in self.data,
        probt einmalig bei fehlendem Cache-Eintrag. Schluessel-Existenz
        statt "is None" pruefen: eine fehlgeschlagene Probe (scope=None)
        muss von "noch nie geprobt" unterscheidbar bleiben, sonst wuerde sie
        bei JEDEM Zyklus wiederholt (siehe _empty_data()-Kommentar)."""
        cached = self.data.get(key)
        if cached is not None:
            return cached
        # Eine fehlgeschlagene Probe (z.B. Fahrzeugname beim ersten Mal falsch/
        # nicht zugeordnet, evcc gerade nicht erreichbar) wird NICHT mehr
        # dauerhaft persistiert -- sonst haette sie nie wieder zu einer neuen
        # Probe gefuehrt (ein gecachtes None ueberspringt das Schreiben ganz).
        # Stattdessen nur im Speicher gedrosselt (_EVCC_SCOPE_RETRY_S), damit
        # nicht jeder Zyklus erneut probt.
        last_fail = self._evcc_scope_failed.get(key)
        if last_fail is not None and time.monotonic() - last_fail < _EVCC_SCOPE_RETRY_S:
            return None
        scope = await self._evcc_client.async_probe_scope(loadpoint_id, vehicle_name, prop, state_field)
        if scope is None:
            self._evcc_scope_failed[key] = time.monotonic()
            self.data.pop(key, None)
            return None
        self._evcc_scope_failed.pop(key, None)
        self.data[key] = scope
        await self._store.async_save(self.data)
        return scope

    async def _evcc_reprobe_scope(
        self, key: str, loadpoint_id: int, vehicle_name: Optional[str], prop: str, state_field: str
    ) -> Optional[str]:
        """Erzwingt eine neue Probe (z.B. nach einem gescheiterten
        Schreibversuch mit dem gecachten Scope -- die evcc-Version koennte
        sich geaendert haben) und cached das Ergebnis neu. Kein eigener
        Store-Save hier (wie im urspruenglichen Single-Scope-Code): ein
        Erfolg am Ende von _async_apply_evcc_mode_control() speichert
        self.data ohnehin als Ganzes, ein Fehlschlag verwirft den
        Re-Probe-Stand fuer die naechste Session bewusst wieder (kein
        Sonderfall noetig)."""
        scope = await self._evcc_client.async_probe_scope(loadpoint_id, vehicle_name, prop, state_field)
        if scope is None:
            self._evcc_scope_failed[key] = time.monotonic()
            self.data.pop(key, None)
        else:
            self._evcc_scope_failed.pop(key, None)
            self.data[key] = scope
        return scope

    async def _async_apply_evcc_mode_control(self) -> None:
        """Schreibt Lademodus + Min-/Ziel-SoC nach evcc, aber NUR wenn die
        eigene berechnete Empfehlung vom evcc-LIVE-Zustand abweicht (siehe
        _current_loadpoint(), "mode"/"effectiveMinSoc"/"effectiveLimitSoc")
        ODER vom eigenen zuletzt geschriebenen Stand -- Produktionsfeedback
        2026-09-18: ein reiner Vergleich gegen den eigenen Schreib-Cache
        (fruehere Version) bemerkt nie, wenn evcc selbst den Wert wieder
        verliert (z.B. nach einem evcc-Addon-Neustart faellt ein nur zur
        Laufzeit gesetzter Modus/Limit auf den evcc-eigenen Konfig-Default
        zurueck) -- dann bliebe z.B. eine faellige woechentliche Vollladung
        (siehe apply_weekly_balancing_override()) dauerhaft blockiert, weil
        die eigene Empfehlung ("minpv"/100) sich ja nicht mehr aendert.
        Kehrseite: ein manueller Eingriff in evccs eigener UI wird dadurch
        NICHT mehr bis zur naechsten Empfehlungsaenderung respektiert,
        sondern spaetestens im naechsten Zyklus (~1 Min.) wieder
        ueberschrieben -- siehe async_set_evcc_mode_control_pause() fuer
        einen bewussten Weg, das zu unterbinden (Panel-Schalter, bleibt
        aktiv bis manuell wieder ausgeschaltet).

        Deaktiviert per Default (CONF_EVCC_MODE_CONTROL_ENABLED); no-op
        ohne evcc-Client.

        Min- und Ziel-SoC werden UNABHAENGIG voneinander geprobt/geschrieben
        (siehe _evcc_scope()/evcc_client.py::async_probe_scope()) -- neuere
        evcc-Versionen (Stand 0.314.5) setzen minSoc nur noch ueber das
        Fahrzeug, limitSoc aber weiterhin wahlweise ueber Loadpoint oder
        Fahrzeug, ein gemeinsamer Scope waere also falsch."""
        if not self._opt(CONF_EVCC_MODE_CONTROL_ENABLED, DEFAULT_EVCC_MODE_CONTROL_ENABLED):
            return
        if self._evcc_client is None:
            return
        if self._urlaub_aktiv():
            # Steuerung pausiert waehrend Urlaub -- kein neues now/minpv
            # erzwingen, bestehender evcc-/manueller Zustand bleibt
            # unangetastet (siehe CONF_URLAUB_ENTITY-Kommentar in const.py).
            self._nachladen_halt_loeschen()
            return
        if self.data.get("evcc_mode_control_paused"):
            # Manuell angeforderte Pause (siehe async_set_evcc_mode_control_
            # pause()/Panel-Schalter) -- bleibt aktiv, bis sie explizit
            # wieder ausgeschaltet wird (Nutzerentscheidung, Produktions-
            # feedback 2026-09-18: einfacher Dauer-Schalter statt Zeitfenster).
            self._nachladen_halt_loeschen()
            return
        if self.data.get("evcc_manual_mode_active"):
            # Manuell gesetzter Modus (siehe async_set_evcc_manual_mode()) --
            # session-scoped, wird beim Trennen automatisch zurueckgesetzt
            # (siehe _check_evcc_manual_mode_session_end()), nicht erst durch
            # erneutes manuelles Ausschalten wie die Pause oben. Waehrend
            # aktiv fasst diese Funktion Modus/Min-/Ziel-SoC komplett nicht
            # an -- identisches Verhalten zur Pause, nur mit anderem
            # Reset-Ausloeser (Nutzerentscheidung 2026-09-22).
            return
        if self._evcc_charge_plan_active():
            # evcc verfolgt gerade einen eigenen Ladeplan (Zielzeit-Laden,
            # siehe async_set_evcc_charge_plan()/_evcc_charge_plan_active())
            # -- unabhaengig davon, ob per ev_assistant oder direkt in evccs
            # eigener Oberflaeche gesetzt. Die profilbasierte Steuerung soll
            # dem nicht ins Gehege kommen (Nutzerentscheidung 2026-09-19).
            self._nachladen_halt_loeschen()
            return
        targets = self._evcc_mode_targets()
        if targets is None:
            return
        self._nachladen_festschreiben(targets)
        last = self.data.get("evcc_mode_control") or {}
        new_state = {
            # "modus_effektiv" statt "modus": inkl. der Echtzeit-PV-
            # Uebersteuerung (siehe engine.apply_realtime_pv_override()/
            # _evcc_mode_targets()) -- Min-/Ziel-SoC bleiben bewusst die
            # tagesprofilbasierten Werte, nur der Modus wird in Echtzeit
            # angepasst.
            "modus": targets["modus_effektiv"],
            "min_soc": targets["min_soc"],
            "target_soc": targets["target_soc"],
        }
        # min_soc: Aenderungen unter 5 Prozentpunkten (1-%-Schritte der
        # Bedarfsrechnung) nicht schreiben, solange Modus und Ziel gleich sind.
        new_state["min_soc"] = sticky_min_soc(
            new_state["min_soc"], last.get("min_soc"),
            last.get("modus") == new_state["modus"] and last.get("target_soc") == new_state["target_soc"],
        )
        loadpoint = self._current_loadpoint() or {}
        live = {
            # normalize_evcc_mode(): seit evcc 0.316.0 meldet der Loadpoint
            # "smart" statt "pv"/"minpv" (siehe dortigen Docstring) -- ohne
            # diese Ruecknormalisierung waere new_state["modus"] ("pv"/
            # "minpv") NIE gleich live["modus"] ("smart"), der Drift-
            # Vergleich weiter unten wuerde also JEDEN Zyklus faelschlich
            # einen Unterschied erkennen und unnoetig neu schreiben.
            "modus": normalize_evcc_mode(loadpoint.get("mode"), loadpoint.get("alwaysCharge")),
            "min_soc": loadpoint.get("effectiveMinSoc", loadpoint.get("minSoc")),
            "target_soc": loadpoint.get("effectiveLimitSoc", loadpoint.get("limitSoc")),
        }
        matches_last = all(last.get(k) == new_state[k] for k in new_state)
        # new_state[k] is None faellt aus dem Live-Vergleich raus (fehlende
        # usable_kwh o.ae., siehe kwh_to_soc_percent()) -- evcc liefert dort
        # ohnehin immer einen echten Zahlenwert, ein None<->Zahl-Vergleich
        # waere sonst JEDEN Zyklus ein "Unterschied" und wuerde endlos
        # (nutzlos) neu schreiben, obwohl new_state["target_soc"] is not
        # None weiter unten diesen Wert sowieso nie tatsaechlich sendet.
        # target_soc == 0 faellt ebenfalls aus dem Live-Vergleich raus:
        # evcc behandelt limitSoc=0 nicht als "Ziel 0%", sondern als "kein
        # Limit gesetzt" und spiegelt stattdessen den fahrzeugeigenen Default
        # als effectiveLimitSoc zurueck (z.B. 80% statt 0) -- ein woertlicher
        # Vergleich wuerde hier JEDEN Zyklus faelschlich einen Unterschied
        # erkennen und den kompletten Modus+SoC-Zustand endlos neu schreiben,
        # obwohl sich an der eigenen Empfehlung nichts geaendert hat
        # (Produktionsvorfall 2026-09-26: 5 identische Rewrites im
        # Minutentakt bei target_soc=0). min_soc=0 ist NICHT betroffen --
        # effectiveMinSoc wird von evcc korrekt als 0 gespiegelt.
        def _live_matches(k: str) -> bool:
            if new_state[k] is None:
                return True
            if k == "target_soc" and new_state[k] == 0:
                return True
            return live.get(k) == new_state[k]
        matches_live = all(_live_matches(k) for k in new_state)
        if matches_last and matches_live:
            return  # keine Aenderung -- nichts schreiben
        loadpoint_id = self._current_loadpoint_index()
        if loadpoint_id is None:
            _LOGGER.warning("evcc_mode_control: kein Loadpoint gefunden, ueberspringe Schreibvorgang")
            return
        # _evcc_vehicle_api_key() statt CONF_EVCC_VEHICLE_NAME direkt oder
        # _evcc_vehicle_key(): die evcc-Schreib-API braucht den internen
        # evcc-Fahrzeugschluessel (z.B. "db:8"), nicht den Anzeige-Titel --
        # siehe dortigen Docstring.
        reason, match = self._evcc_vehicle_resolution()
        # Hintergrundautomatik: loggt ein Zuordnungsproblem nur einmal je
        # Kombination und wirft nie (siehe _note_evcc_vehicle_resolution()).
        self._note_evcc_vehicle_resolution(reason, match, user_triggered=False)
        vehicle_name = match.key if reason == "ok" else None
        min_scope = await self._evcc_scope("evcc_min_soc_scope", loadpoint_id, vehicle_name, "minsoc", "minSoc")
        limit_scope = await self._evcc_scope("evcc_limit_soc_scope", loadpoint_id, vehicle_name, "limitsoc", "limitSoc")
        self._update_soc_scope_issue(min_scope, limit_scope)
        ok = True
        if new_state["target_soc"] is not None:
            if limit_scope is not None:
                soc_ok = await self._evcc_client.async_set_limit_soc(
                    loadpoint_id, vehicle_name, limit_scope, new_state["target_soc"]
                )
                if not soc_ok:  # einmaliger Re-Probe: evcc-Version koennte sich geaendert haben
                    limit_scope = await self._evcc_reprobe_scope(
                        "evcc_limit_soc_scope", loadpoint_id, vehicle_name, "limitsoc", "limitSoc"
                    )
                    soc_ok = limit_scope is not None and await self._evcc_client.async_set_limit_soc(
                        loadpoint_id, vehicle_name, limit_scope, new_state["target_soc"]
                    )
                ok &= soc_ok
            else:
                _LOGGER.warning("evcc_mode_control: Ziel-SoC-Scope nicht ermittelbar, ueberspringe Ziel-SoC")
        if new_state["min_soc"] is not None:
            if min_scope is not None:
                soc_ok = await self._evcc_client.async_set_min_soc(
                    loadpoint_id, vehicle_name, min_scope, new_state["min_soc"]
                )
                if not soc_ok:
                    min_scope = await self._evcc_reprobe_scope(
                        "evcc_min_soc_scope", loadpoint_id, vehicle_name, "minsoc", "minSoc"
                    )
                    soc_ok = min_scope is not None and await self._evcc_client.async_set_min_soc(
                        loadpoint_id, vehicle_name, min_scope, new_state["min_soc"]
                    )
                ok &= soc_ok
            else:
                _LOGGER.warning("evcc_mode_control: Min-SoC-Scope nicht ermittelbar, ueberspringe Min-SoC")
        self._update_soc_scope_issue(min_scope, limit_scope)  # nach evtl. Re-Probe erneut abgleichen
        ok &= await self._evcc_client.async_set_mode(loadpoint_id, new_state["modus"])
        if not ok:
            _LOGGER.warning("evcc_mode_control: Schreibvorgang teilweise/ganz fehlgeschlagen: %s", new_state)
            return  # bei Fehler NICHT als "geschrieben" vermerken -> naechster Zyklus versucht erneut
        self.data["evcc_mode_control"] = {**new_state, "geschrieben_ts": dt_util.utcnow().timestamp()}
        self._log_event(
            "evcc_modus_geschrieben",
            f"{last.get('modus')}->{new_state['modus']}, min_soc={new_state['min_soc']}, "
            f"target_soc={new_state['target_soc']}, verfuegbar={targets.get('verfuegbare_kwh')}kWh, "
            f"min={targets.get('min_kwh')}kWh, target={targets.get('target_kwh')}kWh, "
            f"pv_override_aktiv={targets.get('pv_override_aktiv')}, "
            f"pv_w={targets.get('pv_leistung_w')}, ueberschuss_w={targets.get('pv_ueberschuss_w')}, "
            f"ziel_anhebung={'an' if targets.get('ueberschuss_ziel_erweitert_aktiv') else 'aus'}, "
            f"nachladen_grund={targets.get('nachladen_grund')}, "
            f"balancing_faellig={targets.get('balancing_faellig')}, "
            f"balancing_aktiv={targets.get('balancing_aktiv')}, "
            f"balancing_erzwungen={targets.get('balancing_erzwungen')}",
        )
        await self._store.async_save(self.data)

    async def async_set_evcc_mode_control_pause(self, paused: bool) -> None:
        """Schaltet die manuelle Pause von _async_apply_evcc_mode_control()
        um (Panel-Schalter, siehe dortigen Docstring) -- fuer einen bewusst
        gesetzten manuellen evcc-Eingriff (z.B. selbst kurz auf "now"
        gestellt), der seit dem evcc-Live-Zustand-Abgleich dort sonst binnen
        des naechsten Zyklus (~1 Min.) wieder ueberschrieben wuerde. Bleibt
        aktiv, bis sie hierueber explizit wieder ausgeschaltet wird -- bewusst
        einfacher Dauer-Schalter statt Zeitfenster (Nutzerentscheidung,
        Produktionsfeedback 2026-09-18). Reiner Laufzeit-Zustand in self.data
        (kein Config-Flow-Feld, kein Reload noetig), analog
        async_set_usage_profile_buffer_km()."""
        self.data["evcc_mode_control_paused"] = bool(paused)
        self.async_set_updated_data(self.data)
        self._save_soon()

    async def async_set_evcc_manual_mode(self, mode: str) -> bool:
        """Setzt `mode` ("pv"/"minpv"/"now") direkt an evcc und pausiert
        dadurch die profilbasierte Modus-/SoC-Steuerung, bis das Fahrzeug
        den Loadpoint verlaesst (siehe _check_evcc_manual_mode_session_
        end()) -- session-scoped statt dauerhaft wie async_set_evcc_mode_
        control_pause() (Nutzerentscheidung 2026-09-22: "nur aktuelle
        Session", analog evccs eigenem "Always charge: once"). Min-/Ziel-SoC
        bleiben dabei unangetastet (identisches Verhalten zur Pause, siehe
        dortigen Docstring) -- nur der Modus wird einmalig geschrieben, kein
        laufender Abgleich waehrend die manuelle Ueberschreibung aktiv ist.
        False, wenn evcc/Loadpoint nicht ermittelbar ist oder der
        Schreibvorgang selbst fehlschlaegt (dann bleibt die vorherige
        Steuerung unveraendert aktiv, kein halb gesetzter Zustand)."""
        if self._evcc_client is None:
            return False
        loadpoint_id = self._current_loadpoint_index()
        if loadpoint_id is None:
            _LOGGER.warning("evcc_manual_mode: kein Loadpoint gefunden, ueberspringe")
            return False
        ok = await self._evcc_client.async_set_mode(loadpoint_id, mode)
        if not ok:
            _LOGGER.warning("evcc_manual_mode: Setzen fehlgeschlagen (mode=%s)", mode)
            return False
        self.data["evcc_manual_mode_active"] = True
        self.data["evcc_manual_mode"] = mode
        await self._refresh_evcc_state()
        self.async_set_updated_data(self.data)
        self._save_soon()
        return True

    async def async_clear_evcc_manual_mode(self) -> None:
        """Beendet einen ueber async_set_evcc_manual_mode() gesetzten
        manuellen Modus vorzeitig (ohne auf das Trennen des Fahrzeugs zu
        warten, siehe _check_evcc_manual_mode_session_end()) -- die
        profilbasierte Steuerung greift ab dem naechsten Zyklus wieder
        normal (sofern nicht aus anderem Grund pausiert/im Urlaub/aktiver
        Ladeplan)."""
        self.data["evcc_manual_mode_active"] = False
        self.data["evcc_manual_mode"] = None
        self.async_set_updated_data(self.data)
        self._save_soon()

    def _evcc_min_charge_power_kw(self) -> float:
        """Geschaetzte MINDEST-Ladeleistung des aktuellen Loadpoints in kW:
        effectiveMinCurrent (sonst minCurrent, sonst 6 A) * Phasen * 0,23.
        Phasen wie _evcc_max_charge_power_kw(), aber mit der NIEDRIGSTEN
        Annahme: fest konfigurierte Phasen, sonst 1 (auch bei 1p3p-Ladern
        ohne feste Konfiguration -- evcc startet im minpv einphasig).
        "phasesActive" bewusst nicht. Nur eine Schaetzung, wird aber jede
        Minute neu bewertet."""
        loadpoint = self._current_loadpoint() or {}
        current = loadpoint.get("effectiveMinCurrent", loadpoint.get("minCurrent"))
        if not isinstance(current, (int, float)) or current <= 0:
            current = EVCC_MIN_CURRENT_FALLBACK_A
        phases_configured = loadpoint.get("phasesConfigured")
        phases = phases_configured if isinstance(phases_configured, (int, float)) and phases_configured > 0 else 1
        return round(float(current) * phases * EVCC_PHASE_KW_PER_A, 3)

    def _tomorrow_need_due(self) -> bool:
        """Zaehlt der Bedarf von morgen schon zum Soll? Nur am Abend, siehe
        engine.tomorrow_need_due()."""
        return tomorrow_need_due(
            self._sun_below_horizon(),
            self._local_hour(),
            EVCC_TOMORROW_NEED_EARLIEST_HOUR,
            EVCC_TOMORROW_NEED_FALLBACK_HOUR,
        )

    def _abend_ohne_tagesbedarf(self) -> bool:
        """Abend (Sonne unten, nicht vor 12 Uhr; ohne Sonnenstand ab 18 Uhr): das Auto wird heute nicht mehr
        gebraucht, der kurze Tagesschutz-Horizont von evcc_now_entschaerfen() gilt dann nicht mehr. Ruft die
        Engine-Regel direkt auf (nicht _tomorrow_need_due()), damit der Horizont unabhaengig davon bleibt, wie
        das Soll (min_kwh) gezaehlt wird."""
        return tomorrow_need_due(
            self._sun_below_horizon(),
            self._local_hour(),
            EVCC_TOMORROW_NEED_EARLIEST_HOUR,
            EVCC_TOMORROW_NEED_FALLBACK_HOUR,
        )

    def _sun_below_horizon(self) -> Optional[bool]:
        """sun.sun: True = Sonne unten, False = oben, None bei fehlender/
        unknown/unavailable Entitaet (zaehlt als "Tor offen", nie als now)."""
        state = self.hass.states.get("sun.sun")
        if state is None:
            return None
        if state.state == "below_horizon":
            return True
        if state.state == "above_horizon":
            return False
        return None

    def _evcc_departure_fallback_minutes(self) -> list:
        """Rueckfall-Abfahrtszeit je Wochentag (Index 0=Montag) in Minuten seit
        Mitternacht: Wochentags-Option, sonst die globale Rueckfallzeit; None
        fuer "keine Frist" (Option CONF_EVCC_DEPARTURE_FALLBACK_ENABLED aus)."""
        if not self._opt(CONF_EVCC_DEPARTURE_FALLBACK_ENABLED, DEFAULT_EVCC_DEPARTURE_FALLBACK_ENABLED):
            return [None] * 7
        global_min = parse_hhmm_minutes(self._opt(CONF_EVCC_DEPARTURE_FALLBACK_TIME, EVCC_DEPARTURE_FALLBACK_TIME))
        if global_min is None:
            global_min = parse_hhmm_minutes(EVCC_DEPARTURE_FALLBACK_TIME)
        result = []
        for key in CONF_EVCC_DEPARTURE_FALLBACK_WEEKDAY:
            own = parse_hhmm_minutes(self._opt(key, ""))
            result.append(own if own is not None else global_min)
        return result

    def _evcc_departure_entity_deadline(self, now: datetime) -> Optional[datetime]:
        """Naechste Abfahrt aus der optional gewaehlten Entitaet (siehe
        engine.departure_from_state()); None ohne Entitaet/ohne brauchbaren
        Zeitpunkt -- dann gilt die Statistik."""
        entity_id = self._opt(CONF_EVCC_DEPARTURE_ENTITY)
        if not entity_id:
            return None
        state = self.hass.states.get(entity_id)
        if state is None:
            return None
        return departure_from_state(state.state, dict(state.attributes), now)

    def _evcc_departure_deadline(self, now: datetime) -> tuple:
        """(Frist-Zeitpunkt oder None, Quelle) = naechste Abfahrt. Reihenfolge:
        gewaehlte Entitaet/Kalender ("entitaet"), Statistik des Wochentags
        ("profil": die 1./2./3. Abfahrt, deren fruehester gueltiger Wert noch
        bevorsteht), Rueckfallzeit je Wochentag ("fallback"), sonst
        (None, "keine"). Siehe engine.next_departure_deadline()."""
        wochentage = (self.plug_departure_profile() or {}).get("wochentage") or {}
        return next_departure_deadline(
            now, wochentage, self._evcc_departure_entity_deadline(now), self._evcc_departure_fallback_minutes(),
        )

    def _nachladen_festschreiben(self, targets: dict) -> None:
        """Schreibpfad-only: Haltezeit festschreiben und Statuswechsel des
        sanften Nachladens ins Event-Log schreiben."""
        halt = targets.get("nachladen_halt")
        alt = self.data.get("evcc_now_halt") or {}
        alt_halt = alt.get("grund")
        frist = targets.get("abfahrt_frist")
        # Haltezeit "frist" merkt sich ihre Frist (siehe engine.halt_frist_gilt()):
        # neu schreiben, wenn der Grund wechselt ODER dieselbe Haltezeit zu einer
        # neuen Frist gehoert (Frist abgelaufen/naechster Tag, "now" aber weiter noetig).
        lang = bool(targets.get("nachladen_horizont_lang"))
        if (
            halt != alt_halt
            or (halt == "frist" and alt.get("frist") != frist)
            or (halt == "sofort_zu_langsam" and bool(alt.get("lang")) != lang)
        ):
            self.data["evcc_now_halt"] = (
                {"grund": halt, "ts": dt_util.utcnow().timestamp(), "frist": frist, "lang": lang} if halt else None
            )
            self._save_soon()
        quelle = targets.get("frist_quelle")
        if quelle is not None and quelle != self.data.get("abfahrt_frist_quelle"):
            self._log_event(
                "abfahrt_frist_quelle_geaendert",
                f"{self.data.get('abfahrt_frist_quelle')}->{quelle}, frist={targets.get('abfahrt_frist')}",
            )
            self.data["abfahrt_frist_quelle"] = quelle
            self._save_soon()
        status = targets.get("nachladen_status")
        if status is not None and status != self.data.get("evcc_nachladen_status"):
            self._log_event(
                "evcc_nachladen_status",
                f"{self.data.get('evcc_nachladen_status')}->{status}, grund={targets.get('nachladen_grund')}, "
                f"verfuegbar={targets.get('verfuegbare_kwh')}kWh, min={targets.get('min_kwh')}kWh, "
                f"sofort={targets.get('sofort_kwh')}kWh, frist={targets.get('abfahrt_frist')}",
            )
            self.data["evcc_nachladen_status"] = status
            self._save_soon()
        elif status is None and self.data.get("evcc_nachladen_status") is not None:
            self.data["evcc_nachladen_status"] = None  # Option ausgeschaltet
            self._save_soon()

    def _nachladen_halt_loeschen(self) -> None:
        """Haltezeit/Status des sanften Nachladens verwerfen (Pause, manueller
        Modus, Urlaub, aktiver Ladeplan)."""
        if self.data.get("evcc_now_halt") is not None or self.data.get("evcc_nachladen_status") is not None:
            self.data["evcc_now_halt"] = None
            self.data["evcc_nachladen_status"] = None
            self._save_soon()

    def _evcc_nachladen(self, base_mode: str, available: float, rest_heute: float, min_kwh: float) -> dict:
        """Sanftes Nachladen (Option CONF_EVCC_SOFT_RECHARGE_ENABLED): ruft
        engine.evcc_now_entschaerfen() mit den Live-Werten auf. Liest die
        Haltezeit nur (self.data["evcc_now_halt"]), festgeschrieben wird sie
        im Schreibpfad. Option aus: Modus unveraendert, status None."""
        res = {
            "modus": base_mode, "grund": None, "halt": None, "status": None, "entschaerft": False,
            "sofort_kwh": None, "sofort_km": None, "nachladen_ab": None, "abfahrt_frist": None,
            "frist_quelle": None, "horizont_lang": False,
        }
        if not self._opt(CONF_EVCC_SOFT_RECHARGE_ENABLED, DEFAULT_EVCC_SOFT_RECHARGE_ENABLED):
            return res
        sofort_kwh = min(self.usage_buffer_info(rest_heute)["kwh"], min_kwh)
        res["sofort_kwh"] = sofort_kwh
        res["sofort_km"] = kwh_to_km(sofort_kwh, self.range_conversion().get("verbrauch_kwh_100km"))
        now = dt_util.now()
        deadline, quelle = self._evcc_departure_deadline(now)
        res["abfahrt_frist"] = deadline.isoformat() if deadline is not None else None
        res["frist_quelle"] = quelle
        below = self._sun_below_horizon()
        max_power_kw = self._evcc_max_charge_power_kw()
        p_now_kw = max_power_kw * EVCC_NOW_POWER_FACTOR if max_power_kw else None
        halt_rec = self.data.get("evcc_now_halt") or {}
        # Auch tagsueber ist die Abfahrt "heute" im Sinne des Horizonts, wenn heute nichts mehr offen ist
        # (Rest heute = 0, der Tagesbedarf ist schon gefahren): dann besteht kein Grund fuer den kurzen
        # Tagesschutz-Horizont (Fall 2026-12-28: 51 km gefahren, Reserve mit 10 kW aufgefuellt).
        tagesbedarf_erledigt = rest_heute <= EVCC_REST_HEUTE_ERLEDIGT_KWH
        abfahrt_heute = deadline is not None and (
            deadline.date() == now.date() or self._abend_ohne_tagesbedarf() or tagesbedarf_erledigt
        )
        res["horizont_lang"] = abfahrt_heute
        halt = halt_rec.get("grund")
        if halt == "sofort_zu_langsam" and abfahrt_heute and not halt_rec.get("lang"):
            # Haltezeit stammt aus dem kurzen Tagesschutz-Horizont (2 h), jetzt gilt der lange (bis zur
            # Abfahrt, max. 8 h, z.B. am Abend): neu rechnen statt "now" festzuhalten.
            halt = None
        halt_frist_gueltig = halt_frist_gilt(dt_util.parse_datetime(str(halt_rec.get("frist") or "")), deadline, now)
        out = evcc_now_entschaerfen(
            base_mode, available, sofort_kwh, min_kwh, below,
            (deadline - now).total_seconds() / 3600.0 if deadline is not None else None,
            self._evcc_min_charge_power_kw(),
            reserve_h=EVCC_NACHLADEN_RESERVE_H, sofort_horizont_h=EVCC_SOFORT_HORIZON_H,
            sofort_horizont_max_h=EVCC_SOFORT_HORIZON_MAX_H,
            # Abfahrt "heute" ODER es ist Abend: dann wird das Auto heute nicht mehr gebraucht und der
            # Horizont reicht bis zur (morgigen) Abfahrt (hoechstens EVCC_SOFORT_HORIZON_MAX_H).
            abfahrt_heute=abfahrt_heute,
            p_now_kw=p_now_kw,
            halt=halt,
            halt_frist_gueltig=halt_frist_gueltig,
            toleranz_kwh=0.5 * float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH)) / 100.0,  # halber SoC-Schritt
        )
        res.update(modus=out["modus"], grund=out["grund"], halt=out["halt"])
        res["entschaerft"] = base_mode == "now" and out["modus"] != "now"
        grund = out["grund"]
        res["status"] = {
            None: "nicht_noetig", "nachladen_sanft": "sanft", "sofort_sanft": "sofort_sanft",
            "wartet_auf_sonnenuntergang": "wartet_auf_sonnenuntergang", "frist": "frist",
            "sofort_zu_langsam": "sofort_zu_langsam",
        }[grund]
        if grund == "wartet_auf_sonnenuntergang":
            sun = self.hass.states.get("sun.sun")
            res["nachladen_ab"] = sun.attributes.get("next_setting") if sun is not None else None
        return res

    def _evcc_charge_plan_status(self, *, auch_fahrzeugplan: bool = True) -> Optional[dict]:
        """Live-Status von evccs eigenem Ladeplan (Zielzeit-Laden, siehe
        evcc_client.py::async_set_vehicle_plan_soc()) fuer EvccChargePlanSensor
        -- direkt aus dem ohnehin gepollten evcc-State, kein zusaetzlicher
        evcc-Aufruf. None ohne evcc-State oder ohne gesetzten Plan. "aktiv"
        heisst: evcc laedt GERADE aufgrund dieses Plans, nicht nur "ein Plan
        ist fuer die Zukunft gesetzt" (dafuer reicht schon, dass diese
        Funktion ueberhaupt nicht None zurueckgibt).

        Quelle 1: der Loadpoint ("effectivePlanTime"/"planTime", mit
        voraussichtlichem Start/Ende) -- evcc zeigt den Plan dort aber nur,
        solange das Fahrzeug AM LADEPUNKT ANGESTECKT ist. Quelle 2 (Rueckfall,
        `auch_fahrzeugplan`): der Plan am Fahrzeug selbst
        (`vehicles{<key>}.plan` = {"soc", "time"}) -- evcc speichert den Plan
        je Fahrzeug, er bleibt also auch bei abgestecktem Auto gesetzt.
        Ohne diesen Rueckfall zeigte der Sensor "kein Plan", obwohl
        set_evcc_charge_plan() ihn erfolgreich gesetzt hatte -- die Karte
        meldete dann nach ihrem Timeout faelschlich, das Fahrzeug sei nicht
        zuordenbar (Vorfall 2026-10-10, Auto abgesteckt). Abgelaufene
        Fahrzeugplaene zaehlen nicht. Der Rueckfall ist rein informativ
        ("aktiv" immer False, kein voraussichtlicher Start/Ende); die
        Steuerungslogik (_evcc_charge_plan_active()) fragt ihn bewusst NICHT ab."""
        loadpoint = self._current_loadpoint()
        if loadpoint is not None:
            plan_time = loadpoint.get("effectivePlanTime") or loadpoint.get("planTime")
            if plan_time:
                return {
                    "target_time": plan_time,
                    "target_soc": loadpoint.get("effectivePlanSoc"),
                    "projected_start": loadpoint.get("planProjectedStart"),
                    "projected_end": loadpoint.get("planProjectedEnd"),
                    "aktiv": bool(loadpoint.get("planActive")),
                }
        if not auch_fahrzeugplan or self._evcc_state is None:
            return None
        key = self._evcc_vehicle_api_key()
        vehicle = (self._evcc_state.get("vehicles") or {}).get(key) if key else None
        plan = vehicle.get("plan") if isinstance(vehicle, dict) else None
        if not isinstance(plan, dict) or not plan.get("time"):
            return None
        target = dt_util.parse_datetime(str(plan["time"]))
        if target is None or target < dt_util.utcnow():
            return None
        return {
            "target_time": plan["time"],
            "target_soc": plan.get("soc"),
            "projected_start": None,
            "projected_end": None,
            "aktiv": False,
        }

    def _evcc_charge_plan_active(self) -> bool:
        """Ob evcc GERADE einen Ladeplan verfolgt (siehe
        _evcc_charge_plan_status()) -- greift in _async_apply_evcc_mode_
        control(), damit die profilbasierte Modus-/SoC-Steuerung evccs
        eigenem, zeitzielbasiertem Laden nicht ins Gehege kommt (Nutzer-
        entscheidung 2026-09-18). Absichtlich unabhaengig davon, WER den
        Plan gesetzt hat -- ev_assistant selbst (async_set_evcc_charge_
        plan()) oder der Nutzer direkt in evccs eigener Oberflaeche, beides
        soll die Modus-Steuerung gleichermassen pausieren."""
        return self._evcc_charge_plan_status(auch_fahrzeugplan=False) is not None

    async def _clamp_evcc_charge_plan_target_soc(self, requested_soc: int, target_time: float) -> int:
        """Plausibilitaetspruefung fuer async_set_evcc_charge_plan() (siehe
        engine.max_achievable_target_soc()-Docstring): klemmt ein
        angefragtes Ziel-SoC auf das bis target_time maximal Erreichbare
        (verfuegbare kWh + maximale Ladeleistung * Restzeit) und informiert
        per persistent_notification, wenn das noetig war -- ein Ziel, das in
        der verfuegbaren Zeit gar nicht erreichbar waere, soll nicht
        kommentarlos an evcc weitergereicht werden (Nutzerwunsch
        2026-09-22). Gibt requested_soc UNVERAENDERT zurueck, wenn
        available_kwh()/die maximale Ladeleistung (noch) nicht bekannt sind
        (z.B. kein evcc-State geladen) -- konservativ keine Pruefung statt
        einer geratenen Kappung."""
        available = self.available_kwh()
        max_power_kw = self._evcc_max_charge_power_kw()
        if available is None or max_power_kw is None:
            return requested_soc
        usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        hours = (target_time - dt_util.utcnow().timestamp()) / 3600.0
        max_soc = max_achievable_target_soc(available, usable_kwh, max_power_kw, hours)
        if max_soc is None or requested_soc <= max_soc:
            return requested_soc
        target_time_local = dt_util.as_local(dt_util.utc_from_timestamp(target_time)).strftime("%d.%m.%Y %H:%M")
        _LOGGER.warning(
            "evcc_charge_plan: Ziel-SoC %s%% bis %s nicht erreichbar (max. ca. %s%% bei %.1f kW), setze %s%%",
            requested_soc, target_time_local, max_soc, max_power_kw, max_soc,
        )
        await self._persistent_notification(
            "create",
            {
                "notification_id": f"{self._notify_tag}_charge_plan_unreachable",
                "title": "Ladeplan-Ziel nicht erreichbar",
                "message": (
                    f"{requested_soc}% bis {target_time_local} sind mit ca. {max_power_kw:.1f} kW "
                    f"Ladeleistung nicht erreichbar. Stattdessen auf das maximal Mögliche gesetzt: {max_soc}%."
                ),
            },
        )
        return max_soc

    def _evcc_charge_plan_feedback_text(self, target_soc, target_time: float) -> Optional[str]:
        """Live-Einschaetzung, wie der Ladeverlauf mit den aktuell gesetzten
        Ladeplan-Parametern zu erwarten ist -- fuer EvccChargePlanSensor's
        `erwartung`-Attribut, das das Panel direkt in der
        Ladeplan-Karte anzeigt (Nutzerwunsch 2026-09-22: "sollte nach
        abschicken des gewuenschten ladestands eine offensichtliche meldung
        erscheinen, wie die ladung zu erwarten ist"; danach praezisiert:
        "keine dauerhafte benachrichtigung nur im panel" -- daher KEINE
        persistent_notification, sondern ein live berechnetes Attribut, das
        bei jedem Poll mit dem aktuellen SoC/Ladeleistung neu bewertet wird,
        statt eines an der Absendezeit eingefrorenen Textes). None ohne
        bekanntes target_soc/Restkapazitaet/max. Ladeleistung."""
        if target_soc is None:
            return None
        available = self.available_kwh()
        max_power_kw = self._evcc_max_charge_power_kw()
        usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        if available is None or usable_kwh <= 0:
            return None
        needed_kwh = (float(target_soc) / 100.0) * usable_kwh - available
        if needed_kwh <= 0:
            return "Ziel bereits erreicht bzw. Restkapazitaet reicht schon."
        if not max_power_kw or max_power_kw <= 0:
            return None
        hours_needed = needed_kwh / max_power_kw
        now_ts = dt_util.utcnow().timestamp()
        finish_local = dt_util.as_local(
            dt_util.utc_from_timestamp(now_ts + hours_needed * 3600)
        ).strftime("%d.%m.%Y %H:%M")
        hours_available = (target_time - now_ts) / 3600.0
        puffer_h = hours_available - hours_needed
        if puffer_h >= 0.25:
            einschaetzung = f"komfortabel erreichbar, ca. {puffer_h:.1f} h Puffer"
            km_prefix = "Erreichbar"
        else:
            einschaetzung = "knapp, vsl. durchgehendes Laden bis kurz vor der Zielzeit noetig"
            km_prefix = "Knapp"
        # km zuerst (Schaetzung, siehe range_conversion()), kWh in Klammern;
        # ohne bekannten Verbrauch bleibt es beim kWh-Text.
        needed_km = round_km_display(
            kwh_to_km(needed_kwh, self.range_conversion().get("verbrauch_kwh_100km"))
        )
        if needed_km is not None:
            return (
                f"{km_prefix}: +{needed_km} km ({needed_kwh:.1f}".replace(".", ",") + f" kWh), bei max. {max_power_kw:.1f} kW "
                f"etwa {hours_needed:.1f} h (vsl. fertig ca. {finish_local}) -- {einschaetzung}."
            )
        return (
            f"Benoetigt ca. {needed_kwh:.1f} kWh, bei max. {max_power_kw:.1f} kW Ladeleistung etwa "
            f"{hours_needed:.1f} h (vsl. fertig ca. {finish_local}) -- {einschaetzung}."
        )

    async def async_set_evcc_charge_plan(self, target_soc: int, target_time: float) -> bool:
        """Setzt evccs Ladeplan (siehe evcc_client.py::async_set_vehicle_
        plan_soc()) -- `target_time` als Unix-Zeitstempel (Sekunden, wie im
        Rest der Integration), hier zu evccs RFC3339/UTC-Format konvertiert.
        Pausiert dadurch implizit auch die profilbasierte Modus-/SoC-
        Steuerung (siehe _evcc_charge_plan_active()/_async_apply_evcc_mode_
        control()). Stoesst nach Erfolg einen sofortigen evcc-State-Refresh
        an, damit Sensor/Panel den neuen Plan ohne Wartezeit auf den
        naechsten Poll-Zyklus zeigen (analog async_set_usage_profile_
        buffer_km()). Prueft vorher ueber _clamp_evcc_charge_plan_target_
        soc(), ob target_soc bis target_time ueberhaupt erreichbar ist, und
        kappt/informiert sonst (siehe dortigen Docstring) -- gilt daher
        automatisch auch fuer async_set_evcc_charge_plan_range_km(), das
        diese Methode intern aufruft."""
        if self._evcc_client is None:
            return False
        reason, match = self._evcc_vehicle_resolution()
        vehicle_name = match.key if reason == "ok" else None
        if not vehicle_name:
            _LOGGER.warning("evcc_charge_plan: kein evcc-Fahrzeugschluessel ermittelbar (%s), ueberspringe", reason)
            self._note_evcc_vehicle_resolution(reason, match, user_triggered=True)
            return False
        target_soc = await self._clamp_evcc_charge_plan_target_soc(target_soc, target_time)
        target_time_iso = dt_util.utc_from_timestamp(target_time).strftime("%Y-%m-%dT%H:%M:%SZ")
        ok = await self._evcc_client.async_set_vehicle_plan_soc(vehicle_name, int(target_soc), target_time_iso)
        if not ok:
            _LOGGER.warning("evcc_charge_plan: Setzen fehlgeschlagen (soc=%s, time=%s)", target_soc, target_time_iso)
            return False
        await self._refresh_evcc_state()
        self.async_set_updated_data(self.data)
        return True

    async def async_set_evcc_charge_plan_range_km(self, target_range_km: float, target_time: float) -> bool:
        """Wie async_set_evcc_charge_plan(), nimmt aber eine Ziel-
        Restreichweite in km entgegen statt Ziel-SoC in % -- rechnet ueber
        range_km_to_soc_percent() mit demselben Verbrauchsschnitt um, den
        auch range_estimate_km() anzeigt (siehe _current_consumption_
        estimate_kwh_per_100km()), dann identischer Ablauf. False (statt
        eines geratenen SoC-Werts) ohne bekannten Verbrauchswert -- eine
        Reichweitenangabe ohne Verbrauchsbezug waere reine Raterei."""
        usable_kwh = float(self._opt(CONF_USABLE_KWH, DEFAULT_USABLE_KWH))
        consumption = self._current_consumption_estimate_kwh_per_100km()
        target_soc = range_km_to_soc_percent(target_range_km, usable_kwh, consumption)
        if target_soc is None:
            _LOGGER.warning(
                "evcc_charge_plan: kein Verbrauchswert bekannt, kann %s km nicht in SoC umrechnen", target_range_km
            )
            return False
        # Info-Log fuer die Umrechnung selbst (Produktionsvorfall 2026-09-22:
        # dieselbe Ziel-km-Eingabe ergab zu zwei nur Minuten auseinander-
        # liegenden Zeitpunkten unterschiedliche SoC-Werte, weil sich der
        # zugrunde liegende Verbrauchsschnitt zwischen den Aufrufen
        # verschoben hatte -- ohne dieses Log war das im Nachhinein nicht
        # mehr rekonstruierbar, welcher Verbrauchswert tatsaechlich zum
        # Einsatz kam. Bewusst WARNING statt INFO, obwohl kein Fehlerfall:
        # HA filtert INFO fuer Custom Components standardmaessig ohne
        # explizite logger-Konfiguration weg (live 2026-09-22 verifiziert --
        # ein INFO-Log an genau dieser Stelle blieb unsichtbar), WARNING
        # bleibt ohne Zusatzaufwand nachvollziehbar.
        _LOGGER.warning(
            "evcc_charge_plan: %s km -> %s%% SoC (Verbrauchsschnitt %.2f kWh/100km, nutzbare Kapazitaet %.1f kWh)",
            target_range_km, target_soc, consumption, usable_kwh,
        )
        return await self.async_set_evcc_charge_plan(target_soc, target_time)

    async def async_clear_evcc_charge_plan(self) -> bool:
        """Loescht evccs Ladeplan wieder (siehe async_set_evcc_charge_plan()) --
        danach greift die profilbasierte Modus-/SoC-Steuerung wieder normal
        (sofern aktiviert und nicht manuell pausiert, siehe
        _async_apply_evcc_mode_control())."""
        if self._evcc_client is None:
            return False
        reason, match = self._evcc_vehicle_resolution()
        vehicle_name = match.key if reason == "ok" else None
        if not vehicle_name:
            _LOGGER.warning("evcc_charge_plan: kein evcc-Fahrzeugschluessel ermittelbar (%s), Loeschen uebersprungen", reason)
            self._note_evcc_vehicle_resolution(reason, match, user_triggered=True)
            return False
        ok = await self._evcc_client.async_clear_vehicle_plan_soc(vehicle_name)
        if not ok:
            _LOGGER.warning("evcc_charge_plan: Loeschen fehlgeschlagen")
            return False
        await self._refresh_evcc_state()
        self.async_set_updated_data(self.data)
        return True

    async def _persistent_notification(self, action: str, data: dict) -> None:
        """Siehe Notifications._persistent_notification()."""
        return await self._notifications._persistent_notification(action, data)

    async def _dismiss(self) -> None:
        """Siehe Notifications._dismiss()."""
        return await self._notifications._dismiss()

    def _log_event(self, kategorie: str, text: str) -> None:
        """Haengt einen Eintrag ans persistente Ereignisprotokoll an (siehe
        EVENT_LOG_MAX_AGE_DAYS/async_export_event_log()) -- ein "Flug-
        schreiber" fuer Bug-Reports: andere Nutzer koennen den Export
        anhaengen, ohne dass wir Zugriff auf ihre Instanz brauchen.
        Mutiert nur self.data, speichert NICHT selbst -- laeuft immer an
        Stellen, die ohnehin gleich/kurz danach _save()/_save_soon()
        aufrufen, ein zusaetzlicher Schreibvorgang hier waere nur doppelte
        I/O. Reine, kleine Text-Eintraege (kein Roh-Objekt-Dump) -- klein
        genug, um nach EVENT_LOG_MAX_AGE_DAYS wirklich uebersichtlich zu
        bleiben, siehe async_export_event_log() fuer die Redaction-Regeln
        beim Export."""
        log = self.data.setdefault("event_log", [])
        log.append({"ts": dt_util.utcnow().timestamp(), "kategorie": kategorie, "text": text})
        cutoff = dt_util.utcnow().timestamp() - EVENT_LOG_MAX_AGE_DAYS * 86400
        while log and log[0]["ts"] < cutoff:
            log.pop(0)

    async def _save(self) -> None:
        await self._store.async_save(self.data)

    def _save_soon(self) -> None:
        """Wie _save(), aber gebuendelt mit _SAVE_DELAY statt sofort
        synchron zu schreiben -- fuer haeufige, unkritische Zwischenstaende
        (Sensor-Mirrorwerte, Debounce-/Rollover-/Kalibrierungs-Buchhaltung),
        die beim naechsten Update ohnehin neu ankommen bzw. sich selbst
        heilen. Tatsaechlich wichtige Ereignisse (neue/bearbeitete/
        geloeschte Ladungen und Fahrten, offene Bestaetigungen) speichern
        weiterhin sofort ueber _save(). Schreibt garantiert vor einem
        geordneten HA-Shutdown (Store.async_delay_save() eigener
        EVENT_HOMEASSISTANT_FINAL_WRITE-Listener) -- das greift aber NICHT
        bei einem Entry-Reload/-Unload waehrend HA weiterlaeuft (z.B. nach
        jeder Reconfigure, siehe __init__.py::_async_reload()), daher
        flusht async_shutdown() unten zusaetzlich explizit."""
        self._store.async_delay_save(lambda: self.data, _SAVE_DELAY)

    async def async_shutdown(self) -> None:
        # _save_soon() gebuendelte Schreibvorgaenge sind hier noch nicht
        # unbedingt geschrieben (bis zu _SAVE_DELAY alt) -- Store's eigener
        # Shutdown-Schutz greift nur bei einem kompletten HA-Stopp, nicht
        # bei einem Entry-Unload/-Reload waehrend HA weiterlaeuft. Ohne
        # diesen expliziten Flush wuerde der letzte unkritische
        # Zwischenstand (z.B. SoC-/Odo-Mirrorwert) bei einem Reload
        # (jede Reconfigure!) verloren gehen.
        await self._save()
        for unsub in self._unsub:
            try:
                unsub()
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("Listener konnte nicht abgemeldet werden: %s", err)
        self._unsub = []

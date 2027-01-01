"""pytest fuer die reine Erkennungslogik (ohne Home Assistant)."""

from datetime import date, datetime, timedelta, timezone

import pytest
from engine import (
    UNBEKANNTER_ANBIETER,
    ChargeDetector,
    ChargeSample,
    EfficiencyCalibrator,
    RejectionThrottle,
    SignalDebouncer,
    TripDetector,
    TripSample,
    _merge_departures,
    ac_dc_breakdown,
    ac_dc_breakdown_from_totals,
    ac_dc_bucket_key,
    accumulate_new_sessions,
    add_months,
    aggregate_sessions_by_vehicle,
    anbieter_breakdown,
    anbieter_breakdown_from_totals,
    append_recent_weekday_day,
    append_recent_weekday_plug_window,
    apply_ac_dc_delta,
    apply_anbieter_delta,
    apply_opportunistic_surplus_target,
    apply_realtime_pv_override,
    apply_weekly_balancing_override,
    average_efficiency,
    battery_capacity_samples,
    bekannte_anbieter,
    blended_charge_price,
    calculate_co2_savings,
    calculate_range_km,
    calculate_savings,
    cap_surplus_to_generation,
    charge_before_pv_decision,
    charge_cost,
    charge_pct_of_history_entry,
    charge_ts,
    charges_sum_in_period,
    charging_location_breakdown,
    clamp_weekday_contribution,
    consumption_by_temp_bucket,
    consumption_by_temp_bucket_from_totals,
    departure_from_state,
    departures_from_trips,
    determine_evcc_mode,
    equivalent_full_cycles,
    equivalent_full_cycles_from_totals,
    estimate_battery_capacity_kwh,
    format_rejection,
    home_capacity_sample,
    home_charging_tick_split,
    home_session_solar_and_cost,
    house_weekday_usage_profile,
    is_plausible_trip_consumption,
    kwh_to_soc_percent,
    ladekarte_accrued_cost,
    ladekarte_current_fee,
    ladekarten_summary,
    latest_charge,
    leasing_status,
    match_evcc_vehicle,
    max_achievable_target_soc,
    merge_pending,
    min_solar_share_price_ceiling,
    net_need_after_pv_kwh,
    next_departure_deadline,
    normalize_anbieter,
    normalize_evcc_mode,
    normalize_vehicle_label,
    open_session_sums,
    parse_evcc_timestamp,
    parse_hhmm_minutes,
    period_key_for_date,
    period_start_date,
    plug_departure_profile,
    plug_departure_stats,
    pop_pending,
    previous_period_date,
    range_km_to_soc_percent,
    remaining_today_kwh,
    remove_weekday_day,
    restore_surplus_target_active,
    rolling_km_per_day,
    session_totals_since,
    soc_reached_full_charge,
    split_by_age,
    split_period_baseline_entry,
    tankerkoenig_should_notify,
    temp_bucket_contribution,
    temperature_bucket,
    temperature_bucket_stable,
    trip_avg_consumption_kwh_from_totals,
    trip_consumption_contribution,
    trip_discharge_pct,
    trip_end_soc_correction,
    trip_weekday_kwh_parts,
    update_period_baseline,
    vehicle_discharge_update,
    vollladung_confirm,
    wartung_festes_datum_fortschreiben,
    wartung_status,
    wartung_uebersicht,
    watt_to_kw,
    weekday_plug_window_profile_from_recent_days,
    weekday_profile_from_recent_days,
    weekday_usage_profile,
    weekday_usage_profile_from_totals,
    weekday_usage_profile_window_kwh,
    weekly_balancing_due,
    weekly_balancing_time_ok,
    wh_to_kwh,
)


def stream(socs, start_ts=0, step=60, home=False, power=None, plug=None, connected=None):
    return [
        ChargeSample(
            ts=start_ts + i * step, soc=v, home_charging=home, power_kw=power, plugged_in=plug,
            home_connected=connected,
        )
        for i, v in enumerate(socs)
    ]


def run(det, samples):
    return [e for s in samples if (e := det.update(s))]


def test_soc_pfad_ac_inkl_verluste():
    # step/idle_timeout_s hochskaliert (statt Default 60s/120s), damit die
    # implizite Ladeleistung nicht als unplausibel gilt (siehe
    # const.py::MAX_PLAUSIBLE_CHARGE_KW) -- reine Testbequemlichkeit vorher,
    # kein beabsichtigter Sekunden-Ladevorgang.
    det = ChargeDetector(usable_kwh=45, charge_efficiency=0.88, idle_timeout_s=1200)
    ev = run(det, stream([30, 30, 45, 60, 70, 70, 70], step=600))[0]
    assert ev.delta_soc == 40
    assert ev.energy_source == "soc"
    assert round(ev.energy_batt_kwh, 2) == 18.0
    assert ev.energy_kwh == pytest.approx(18.0 / 0.88, abs=0.05)
    assert ev.losses_kwh > 0


def test_leistungs_integration_ac():
    n = 13
    socs = [30 + i * 1.6 for i in range(n)]
    samples = [ChargeSample(ts=i * 300, soc=socs[i], home_charging=False, power_kw=11.0) for i in range(n)]
    samples += stream([socs[-1]] * 3, start_ts=n * 300, step=300, power=0.0)
    det = ChargeDetector(charge_efficiency=0.88, power_is_ac=True, idle_timeout_s=600)
    ev = run(det, samples)[0]
    assert ev.energy_source == "power_ac"
    assert ev.energy_kwh == pytest.approx(9.6, abs=0.5)
    assert ev.energy_batt_kwh == pytest.approx(ev.energy_kwh * 0.88, abs=0.01)


def test_leistungs_integration_dc():
    n = 13
    socs = [30 + i * 1.6 for i in range(n)]
    samples = [ChargeSample(ts=i * 300, soc=socs[i], home_charging=False, power_kw=10.0) for i in range(n)]
    samples += stream([socs[-1]] * 3, start_ts=n * 300, step=300, power=0.0)
    det = ChargeDetector(charge_efficiency=0.90, power_is_ac=False, idle_timeout_s=600)
    ev = run(det, samples)[0]
    assert ev.energy_source == "power_dc"
    assert ev.energy_kwh == pytest.approx(ev.energy_batt_kwh / 0.90, abs=0.01)


# ----- _energy(): Plausibilitaets-Abgleich Leistung vs. SoC-Delta ----------

def test_leistung_stark_unterschaetzt_faellt_auf_soc_zurueck():
    # Feldfall: SoC 42 -> 100 (58 Prozentpunkte), aber nur zwei niedrige,
    # weit auseinanderliegende Leistungswerte (grobe/lueckenhafte Telemetrie
    # z.B. Stellantis-App) -- die integrierte Leistung waere nur ein
    # Bruchteil dessen, was das SoC-Delta plausibel macht (real: 2.45 statt
    # ~26 kWh). engine.ChargeDetector._energy() muss auf die SoC-Schaetzung
    # zurueckfallen statt der klar zu niedrigen Leistung zu vertrauen.
    usable_kwh = 45.0
    n = 59  # SoC 42 -> 100 in 1-Prozentpunkt-Schritten
    samples = []
    for i in range(n):
        power = 2.0 if i == 5 else (1.0 if i == 30 else None)
        samples.append(ChargeSample(ts=i * 60, soc=42 + i, home_charging=False, power_kw=power))
    samples.append(ChargeSample(ts=n * 60, soc=100, home_charging=True, power_kw=None))
    det = ChargeDetector(usable_kwh=usable_kwh, charge_efficiency=0.88, power_is_ac=True, idle_timeout_s=9999)
    ev = run(det, samples)[0]
    assert ev.delta_soc == 58
    assert ev.energy_source == "soc_power_implausible"
    expected_batt = 58 / 100 * usable_kwh
    assert ev.energy_batt_kwh == pytest.approx(expected_batt, abs=0.01)
    assert ev.energy_kwh == pytest.approx(expected_batt / 0.88, abs=0.01)


def test_leistung_und_soc_konsistent_bleibt_unveraendert():
    # Gegenprobe: Leistung und SoC-Delta passen zusammen -- der neue
    # Plausibilitaets-Abgleich darf hier NICHT eingreifen, die
    # Leistungsschaetzung gewinnt weiterhin wie vor dem Fix.
    n = 13
    socs = [30 + i * 1.6 for i in range(n)]
    samples = [ChargeSample(ts=i * 300, soc=socs[i], home_charging=False, power_kw=11.0) for i in range(n)]
    samples += stream([socs[-1]] * 3, start_ts=n * 300, step=300, power=0.0)
    det = ChargeDetector(usable_kwh=45, charge_efficiency=0.88, power_is_ac=True, idle_timeout_s=600)
    ev = run(det, samples)[0]
    assert ev.energy_source == "power_ac"
    assert ev.energy_batt_kwh == pytest.approx(8.47, abs=0.05)


def test_leistung_hoeher_als_soc_schaetzung_bleibt_leistung():
    # SoC-Meldung ist grob (nur 3 Prozentpunkte erkannter Anstieg), aber die
    # Leistung wird zuverlaessig gemeldet und ergibt einen HOEHEREN,
    # plausibleren Wert -- dieser Fall ("SoC grob, Leistung zuverlaessig")
    # darf NICHT durch die SoC-Schaetzung ueberschrieben werden.
    n = 13
    socs = [42, 42, 42, 42, 43, 43.5, 44, 44.5, 45, 45, 45.5, 45.5, 45.5]
    samples = [ChargeSample(ts=i * 300, soc=socs[i], home_charging=False, power_kw=11.0) for i in range(n)]
    samples += stream([socs[-1]] * 3, start_ts=n * 300, step=300, power=11.0)
    det = ChargeDetector(usable_kwh=45, charge_efficiency=0.88, power_is_ac=True, idle_timeout_s=600, start_delta=3.0)
    ev = run(det, samples)[0]
    assert ev.energy_source == "power_ac"
    assert ev.energy_batt_kwh > ev.delta_soc / 100 * 45


def test_energy_ohne_soc_delta_bleibt_unveraendert():
    # delta_soc <= 0 ist bei _finalize() ueber die Zustandsmaschine nicht
    # erreichbar (eine Session aktiviert erst ab einem Anstieg >=
    # start_delta, delta_soc ist am Ende also immer >= start_delta) --
    # daher hier direkt gegen _energy() getestet, um den Plausibilitaets-
    # Abgleich bei delta_soc<=0 explizit abzusichern: er muss komplett
    # uebersprungen werden, die Leistung gewinnt wie vor dem Fix, selbst
    # wenn sie fuer sich genommen sehr klein ist.
    det = ChargeDetector(usable_kwh=45, charge_efficiency=0.88, power_is_ac=True)
    det._e_power_kwh = 0.5
    det._have_power = True
    e_ac, e_batt, source = det._energy(0.0)
    assert source == "power_ac"
    assert e_ac == pytest.approx(0.5)


def test_jitter_kein_fehltrigger():
    det = ChargeDetector(idle_timeout_s=120)
    assert run(det, stream([50, 50, 51, 50, 49, 50, 51, 50, 49])) == []


def test_heimladen_wird_ignoriert():
    det = ChargeDetector(idle_timeout_s=120)
    assert run(det, stream([30, 40, 55, 70, 80], home=True)) == []


def test_heimladen_beendet_fremdsession():
    # step/start_ts hochskaliert (Faktor 10 ggue. vorher), damit die implizite
    # Ladeleistung nicht als unplausibel gilt (siehe const.py::
    # MAX_PLAUSIBLE_CHARGE_KW) -- reine Testbequemlichkeit vorher.
    det = ChargeDetector(usable_kwh=45, idle_timeout_s=9999)
    samples = stream([30, 45, 60], start_ts=0, step=600) + stream([65], start_ts=1800, home=True)
    ev = run(det, samples)[0]
    assert (ev.soc_start, ev.soc_end) == (30, 60)


def test_zwei_sessions():
    # step/start_ts/idle_timeout_s hochskaliert (Faktor 10), siehe Kommentar
    # in test_heimladen_beendet_fremdsession().
    det = ChargeDetector(usable_kwh=45, idle_timeout_s=1200)
    samples = (
        stream([30, 30, 50, 60, 60, 60], start_ts=0, step=600)
        + stream([45, 40], start_ts=4000, step=600)
        + stream([40, 55, 70, 70, 70], start_ts=6000, step=600)
    )
    evs = run(det, samples)
    assert len(evs) == 2
    assert (evs[0].soc_start, evs[0].soc_end) == (30, 60)
    assert (evs[1].soc_start, evs[1].soc_end) == (40, 70)


# ----- plugged_in: Steckersignal ueberstimmt idle_timeout_s ----------------

def test_plugged_in_true_verhindert_idle_timeout_split():
    # idle_timeout_s=120, aber grosse Sample-Abstaende (300s) -- ohne
    # Steckersignal wuerde das laengst in mehrere Sessions zerfallen.
    det = ChargeDetector(idle_timeout_s=120)
    samples = stream([30, 40, 50, 60], start_ts=0, step=300, plug=True)
    assert run(det, samples) == []
    ev = run(det, stream([60], start_ts=1200, step=300, plug=False))[0]
    assert (ev.soc_start, ev.soc_end) == (30, 60)


def test_plugged_in_false_beendet_sofort_trotz_kurzer_standzeit():
    # step/start_ts hochskaliert (Faktor 10), siehe Kommentar in
    # test_heimladen_beendet_fremdsession() -- die implizite Ladeleistung
    # war sonst unplausibel hoch (siehe const.py::MAX_PLAUSIBLE_CHARGE_KW).
    det = ChargeDetector(idle_timeout_s=9999)
    samples = stream([30, 40, 50], start_ts=0, step=600, plug=True)
    assert run(det, samples) == []
    ev = run(det, stream([50], start_ts=1800, step=600, plug=False))[0]
    assert (ev.soc_start, ev.soc_end) == (30, 50)


def test_plugged_in_none_faellt_auf_idle_timeout_zurueck():
    # Kein Steckersensor konfiguriert (plugged_in immer None) -- unveraendertes
    # Verhalten wie vor Einfuehrung des Signals. step/start_ts/idle_timeout_s
    # hochskaliert (Faktor 10), siehe Kommentar in
    # test_heimladen_beendet_fremdsession().
    det = ChargeDetector(idle_timeout_s=1200)
    samples = stream([30, 40, 50], start_ts=0, step=600) + stream([50], start_ts=3000)
    ev = run(det, samples)[0]
    assert (ev.soc_start, ev.soc_end) == (30, 50)


# ----- home_connected: am eigenen Ladepunkt angesteckt -> keine Fremdladung --

def test_home_connected_true_unterdrueckt_rebalancing_nach_ladeende():
    # Issue #7: SoC steigt nach Ladeende (Ladeleistung 0, home_charging False)
    # ueber Stunden 60 -> 61 -> 62 -> ... -> 70, waehrend das Fahrzeug am
    # eigenen Ladepunkt haengt. Auch ein ueber start_delta hinausgehender
    # Sprung darf KEINE Fremdladung ausloesen.
    det = ChargeDetector(start_delta=3.0, idle_timeout_s=1200)
    samples = stream([60, 61, 62, 70, 75], step=600, connected=True)
    assert run(det, samples) == []
    assert det.active is False


def test_home_connected_true_fuehrt_anker_nach():
    # Nach dem unterdrueckten Anstieg gilt der neue SoC als Anker: ist das
    # Fahrzeug spaeter nicht mehr am Ladepunkt (connected False), zaehlt nur
    # der Anstieg AB dort -- nicht nochmal der alte Rebalancing-Anstieg.
    det = ChargeDetector(start_delta=3.0, idle_timeout_s=1200)
    assert run(det, stream([60, 70], step=600, connected=True)) == []
    assert run(det, stream([71], start_ts=1200, step=600, connected=False)) == []
    assert det.active is False


def test_home_connected_false_und_none_startet_weiter_fremdladung():
    # Regressionsschutz: ohne bestaetigtes "am eigenen Ladepunkt" (False oder
    # None = kein Ladepunkt-Status) bleibt die Erkennung unveraendert.
    for connected in (False, None):
        det = ChargeDetector(start_delta=3.0, idle_timeout_s=1200)
        run(det, stream([30, 40, 50, 60], step=600, connected=connected))
        assert det.active is True, connected


def test_plugged_in_true_allein_unterdrueckt_fremdladung_nicht():
    # Regressionsschutz fuer die Fehlannahme "steckt noch -> keine
    # Fremdladung": der Stecker-Sensor ist auch an einer fremden Ladesaeule
    # True, dort ist der SoC-Anstieg genau die zu erkennende Fremdladung.
    det = ChargeDetector(start_delta=3.0, idle_timeout_s=1200)
    run(det, stream([30, 40, 50, 60], step=600, plug=True))
    assert det.active is True


def test_soc_anstieg_bei_bestaetigt_ausgesteckt_startet_keine_ladung():
    # Bestaetigt ausgesteckt (z.B. Rekuperation waehrend der Fahrt) -- ein
    # SoC-Anstieg darf dann keine Fremdladung starten.
    det = ChargeDetector(start_delta=3.0)
    samples = stream([70, 73], start_ts=0, step=30, plug=False)
    assert run(det, samples) == []


def test_soc_anstieg_bei_ausgesteckt_verschiebt_anker_statt_erneut_zu_triggern():
    # Nach einem ignorierten Anstieg (Rekuperation) darf derselbe Anstieg bei
    # der naechsten Messung nicht nochmal ausgewertet werden -- der Anker
    # wird auf den neuen (hoeheren) Wert nachgefuehrt.
    det = ChargeDetector(start_delta=3.0)
    run(det, stream([70, 73], start_ts=0, step=30, plug=False))
    # Kein weiterer Anstieg -- bleibt bei 73, keine Ladung.
    assert run(det, stream([73], start_ts=60, plug=False)) == []


def test_soc_anstieg_bei_eingesteckt_startet_ladung_normal():
    # Gegenprobe: mit bestaetigt eingestecktem Stecker startet derselbe
    # SoC-Anstieg ganz normal eine Fremdladung. step/start_ts/idle_timeout_s
    # hochskaliert (Faktor 10), siehe Kommentar in
    # test_heimladen_beendet_fremdsession().
    det = ChargeDetector(start_delta=3.0, idle_timeout_s=600)
    run(det, stream([70, 73], start_ts=0, step=300, plug=True))
    ev = run(det, stream([73], start_ts=2000, plug=False))[0]
    assert (ev.soc_start, ev.soc_end) == (70, 73)


def test_unplausibel_grosser_sprung_bei_ausgesteckt_startet_trotzdem_ladung():
    # Ein SoC-Sprung >= regen_implausible_delta_pct ist trotz bestaetigt
    # ausgestecktem Fahrzeug KEINE plausible Rekuperation mehr, sondern eine
    # waehrend einer Erkennungsluecke (z.B. mehrtaegiger Telemetrie-Ausfall)
    # verpasste Fremdladung -- muss trotzdem eine Erkennung starten. step
    # zwischen den beiden Samples ist deshalb bewusst auf realistische 3 Tage
    # gesetzt (statt vorher 30s) -- sonst waere die implizite Ladeleistung
    # selbst unplausibel und wuerde von MAX_PLAUSIBLE_CHARGE_KW verworfen,
    # obwohl genau dieser Fall (grosse Luecke, daher geringe rechnerische
    # Rate) davon ausgenommen bleiben soll.
    det = ChargeDetector(start_delta=3.0, idle_timeout_s=60, regen_implausible_delta_pct=15.0)
    run(det, stream([59, 98], start_ts=0, step=259200, plug=False))
    ev = run(det, stream([98], start_ts=259500, plug=False))[0]
    assert (ev.soc_start, ev.soc_end) == (59, 98)


def test_sprung_knapp_unter_der_schwelle_bleibt_regen():
    # Grenzfall: knapp UNTER der Schwelle bleibt es beim bisherigen
    # Rekuperations-Verhalten (keine Ladung).
    det = ChargeDetector(start_delta=3.0, regen_implausible_delta_pct=15.0)
    samples = stream([70, 84.9], start_ts=0, step=30, plug=False)
    assert run(det, samples) == []


def test_sprung_genau_auf_der_schwelle_startet_ladung():
    # Grenzfall: genau die Schwelle selbst zaehlt schon als unplausibel
    # (">=", siehe _update_idle()). step wie bei test_unplausibel_grosser_
    # sprung_bei_ausgesteckt_startet_trotzdem_ladung() auf realistische 3
    # Tage gesetzt, sonst waere die implizite Ladeleistung selbst
    # unplausibel (siehe const.py::MAX_PLAUSIBLE_CHARGE_KW).
    det = ChargeDetector(start_delta=3.0, idle_timeout_s=60, regen_implausible_delta_pct=15.0)
    run(det, stream([70, 85], start_ts=0, step=259200, plug=False))
    ev = run(det, stream([85], start_ts=259500, plug=False))[0]
    assert (ev.soc_start, ev.soc_end) == (70, 85)


def test_active_property_zeigt_idle_zu_ladung_uebergang():
    """Der Coordinator nutzt .active, um eine laufende Fremdladung von
    Heimladen zu unterscheiden (siehe coordinator.py::
    _check_soc_thresholds) -- die Eigenschaft muss also genau am
    idle->aktiv-Uebergang von False auf True kippen, analog
    TripDetector.active."""
    det = ChargeDetector(start_delta=3.0, idle_timeout_s=60)
    assert det.active is False

    det.update(ChargeSample(ts=0, soc=70, home_charging=False))  # Anker-Init
    assert det.active is False

    det.update(ChargeSample(ts=300, soc=70, home_charging=False))  # kein Anstieg
    assert det.active is False

    det.update(ChargeSample(ts=600, soc=73, home_charging=False))  # Ladung beginnt
    assert det.active is True

    det.update(ChargeSample(ts=900, soc=75, home_charging=False))  # laedt weiter
    assert det.active is True

    det.update(ChargeSample(ts=1000, soc=75, home_charging=False))  # 100s Timeout -> Ende
    assert det.active is False


# ----- SignalDebouncer: Flacker-/Aussetzer-Filterung -------------------------

def test_plug_debouncer_unbekannt_vor_erster_bestaetigung():
    d = SignalDebouncer(debounce_s=100)
    assert d.update(0, True) is None
    assert d.update(50, True) is None


def test_plug_debouncer_bestaetigt_nach_debounce_s():
    d = SignalDebouncer(debounce_s=100)
    d.update(0, True)
    assert d.update(99, True) is None
    assert d.update(100, True) is True


def test_plug_debouncer_ignoriert_unbekannten_rohwert():
    d = SignalDebouncer(debounce_s=100)
    d.update(0, True)
    d.update(100, True)
    assert d.update(150, None) is True  # unavailable/unknown -> haelt Stand


def test_plug_debouncer_kurzer_blip_schlaegt_nicht_durch():
    d = SignalDebouncer(debounce_s=100)
    d.update(0, True)
    d.update(100, True)
    assert d.update(150, False) is True  # Blip beginnt
    assert d.update(155, True) is True  # Blip endet nach 5s -> verworfen
    assert d.update(200, False) is True  # neuer Off-Versuch, Uhr laeuft neu
    assert d.update(255, False) is True  # 55s < 100s debounce


def test_plug_debouncer_echter_wechsel_schlaegt_nach_debounce_s_durch():
    d = SignalDebouncer(debounce_s=100)
    d.update(0, True)
    d.update(100, True)
    d.update(150, False)
    assert d.update(250, False) is False


def test_plug_debouncer_get_load_state_roundtrip():
    d = SignalDebouncer(debounce_s=100)
    d.update(0, True)
    d.update(100, True)
    d.update(150, False)
    state = d.get_state()

    d2 = SignalDebouncer(debounce_s=100)
    d2.load_state(state)
    assert d2.update(250, False) is False


def test_fahrt_beendet_ladung():
    # step hochskaliert (Faktor 10), siehe Kommentar in
    # test_heimladen_beendet_fremdsession().
    det = ChargeDetector(usable_kwh=45, idle_timeout_s=9999, drop_ends=1.0)
    ev = run(det, stream([30, 50, 65, 62], step=600))[0]
    assert ev.soc_end == 65


def test_as_dict_schema():
    # step/idle_timeout_s hochskaliert (Faktor 10), siehe Kommentar in
    # test_heimladen_beendet_fremdsession().
    det = ChargeDetector(usable_kwh=45, idle_timeout_s=1200)
    d = run(det, stream([20, 20, 40, 60, 60, 60], step=600))[0].as_dict()
    assert set(d) == {
        "start_ts", "end_ts", "soc_start", "soc_end", "delta_soc",
        "energy_kwh", "energy_batt_kwh", "losses_kwh",
        "energy_source", "duration_min", "kind",
    }
    assert d["energy_kwh"] >= d["energy_batt_kwh"]


# ----- Plausibilitaets-Check auf die implizite Ladeleistung ----------------
# (const.py::MAX_PLAUSIBLE_CHARGE_KW, siehe ChargeDetector._finalize()) --
# Produktionsfall 2026-09-23: rohe SoC-Sensor-Spikes (siehe packages/eauto/
# soc.yaml) wurden faelschlich als abgeschlossene Fremdladung gemeldet, z.B.
# 3 Prozentpunkte in 12 Millisekunden und 23 Prozentpunkte in 7 Sekunden --
# beides physikalisch unmoeglich.

def test_instantaner_soc_spike_wird_als_unplausibel_verworfen():
    # Reproduziert den realen Produktionsfall: 3 Prozentpunkte praktisch
    # augenblicklich (12ms) -- keine Ladung, ein Sensor-Glitch.
    det = ChargeDetector(usable_kwh=50, start_delta=3.0, idle_timeout_s=9999)
    samples = [
        ChargeSample(ts=0.0, soc=47.0, home_charging=False),
        ChargeSample(ts=0.012, soc=50.0, home_charging=False),
        ChargeSample(ts=0.024, soc=47.0, home_charging=False),  # sofortige Korrektur -> finalize
    ]
    assert run(det, samples) == []


def test_kurzer_grosser_sprung_wird_als_unplausibel_verworfen():
    # Zweiter realer Produktionsfall: 23 Prozentpunkte in 7 Sekunden.
    det = ChargeDetector(usable_kwh=50, start_delta=3.0, idle_timeout_s=9999)
    samples = [
        ChargeSample(ts=0.0, soc=26.0, home_charging=False),
        ChargeSample(ts=3.5, soc=49.0, home_charging=False),
        ChargeSample(ts=7.0, soc=26.0, home_charging=False),  # sofortige Korrektur -> finalize
    ]
    assert run(det, samples) == []


def test_realistische_dc_schnellladung_bleibt_plausibel():
    # Gegenprobe: 30 Prozentpunkte in 15 Minuten (~68 kW effektiv) ist echte,
    # schnelle DC-Ladung -- darf NICHT durch MAX_PLAUSIBLE_CHARGE_KW verworfen
    # werden.
    det = ChargeDetector(usable_kwh=50, start_delta=3.0, idle_timeout_s=9999)
    ev = run(det, stream([20, 35, 50, 48], start_ts=0, step=450))[0]
    assert (ev.soc_start, ev.soc_end) == (20, 50)


def test_spike_mitten_in_laufender_ladung_wird_ignoriert():
    # Nutzerfrage 2026-09-23: "spikes nach oben werden genauso abgefangen?"
    # -- ein Spike MITTEN in einer schon laenger laufenden, echten Ladung
    # wuerde von der bereits verstrichenen echten Ladezeit "verduennt" und
    # die _finalize()-Durchschnittsrate bliebe unauffaellig, obwohl der
    # einzelne Sprung selbst unmoeglich ist (siehe _update_charging()).
    # Peak/Ladeende muessen den fuer sich unplausiblen Spike (40->95 in nur
    # 1s) ignorieren, nicht als tatsaechlichen neuen Peak uebernehmen.
    det = ChargeDetector(usable_kwh=50, start_delta=3.0, idle_timeout_s=9999, drop_ends=1.0)
    samples = [
        ChargeSample(ts=0, soc=20, home_charging=False),
        ChargeSample(ts=1800, soc=30, home_charging=False),
        ChargeSample(ts=3600, soc=40, home_charging=False),
        ChargeSample(ts=3601, soc=95, home_charging=False),  # unplausibler Spike
        ChargeSample(ts=4500, soc=41, home_charging=False),  # echte Fortsetzung
        ChargeSample(ts=5400, soc=38, home_charging=False),  # Abfall -> finalize
    ]
    ev = run(det, samples)[0]
    assert (ev.soc_start, ev.soc_end) == (20, 41)


def test_charge_get_state_load_state_ueberlebt_simulierten_neustart():
    """Ein HA-Neustart darf eine bereits laufende (noch nicht
    abgeschlossene) Fremdladung nicht verwerfen -- get_state()/load_state()
    muss denselben Ablauf liefern wie ohne Neustart dazwischen."""
    socs = [80, 80.5, 81.0, 82.0, 83.0, 81.5]  # letzter Wert fällt >drop_ends unter peak -> finalize
    samples = stream(socs, start_ts=0)

    det_ref = ChargeDetector(usable_kwh=45, idle_timeout_s=9999, start_delta=1.0, noise=0.5, drop_ends=1.0)
    events_ref = run(det_ref, samples)

    det_a = ChargeDetector(usable_kwh=45, idle_timeout_s=9999, start_delta=1.0, noise=0.5, drop_ends=1.0)
    events_a = run(det_a, samples[:3])  # Session ist an dieser Stelle bereits aktiv
    state = det_a.get_state()

    det_b = ChargeDetector(usable_kwh=45, idle_timeout_s=9999, start_delta=1.0, noise=0.5, drop_ends=1.0)
    det_b.load_state(state)
    events_b = run(det_b, samples[3:])

    d_ref = [e.as_dict() for e in events_ref]
    d_sim = [e.as_dict() for e in (events_a + events_b)]
    assert d_ref == d_sim
    assert d_ref[0]["soc_start"] == 80
    assert d_ref[0]["soc_end"] == 83.0


def test_charge_load_state_ohne_gespeicherten_zustand_ist_no_op():
    det = ChargeDetector(usable_kwh=45)
    det.load_state(None)
    det.load_state({})
    assert det.get_state()["active"] is False
    assert det.get_state()["anchor_soc"] is None


# ----- EfficiencyCalibrator: Ladewirkungsgrad aus echten Heim-Ladesessions ---

def test_kalibrierung_erfolgreich():
    cal = EfficiencyCalibrator(usable_kwh=45)
    cal.start(soc=30, wallbox_kwh=100.0)
    eff = cal.end(soc=50, wallbox_kwh=110.2)
    # 20% von 45 kWh = 9 kWh Batterie, 10.2 kWh AC -> 9 / 10.2
    assert eff == pytest.approx(9.0 / 10.2, abs=0.001)


def test_kalibrierung_zu_kurze_session_wird_verworfen():
    cal = EfficiencyCalibrator(usable_kwh=45, min_soc_delta=5.0)
    cal.start(soc=30, wallbox_kwh=100.0)
    assert cal.end(soc=32, wallbox_kwh=101.0) is None


def test_kalibrierung_ohne_wallbox_wert_wird_verworfen():
    cal = EfficiencyCalibrator(usable_kwh=45)
    cal.start(soc=30, wallbox_kwh=None)
    assert cal.end(soc=50, wallbox_kwh=110.0) is None

    cal.start(soc=30, wallbox_kwh=100.0)
    assert cal.end(soc=50, wallbox_kwh=None) is None


def test_kalibrierung_unplausibler_wert_wird_verworfen():
    cal = EfficiencyCalibrator(usable_kwh=45, min_efficiency=0.5, max_efficiency=1.0)
    cal.start(soc=30, wallbox_kwh=100.0)
    # 20% von 45 kWh = 9 kWh Batterie, aber nur 5 kWh AC gemessen -> Effizienz > 1.0, unplausibel
    assert cal.end(soc=50, wallbox_kwh=105.0) is None


def test_kalibrierung_ohne_start_wird_verworfen():
    cal = EfficiencyCalibrator(usable_kwh=45)
    assert cal.end(soc=50, wallbox_kwh=110.0) is None


def test_kalibrierung_reset_nach_end():
    cal = EfficiencyCalibrator(usable_kwh=45)
    cal.start(soc=30, wallbox_kwh=100.0)
    cal.end(soc=50, wallbox_kwh=110.2)
    # Anker wurde zurueckgesetzt -> ohne neuen start() liefert end() None
    assert cal.end(soc=60, wallbox_kwh=120.0) is None


def test_average_efficiency_leer():
    assert average_efficiency([]) is None


def test_average_efficiency_rollierend():
    samples = [0.80, 0.82, 0.84, 0.86, 0.88, 0.90, 0.92, 0.94, 0.96, 0.98, 1.00]
    # 11 Werte, max_samples=10 -> der aelteste (0.80) faellt raus
    avg = average_efficiency(samples, max_samples=10)
    assert avg == pytest.approx(sum(samples[1:]) / 10, abs=0.0001)


# ----- pop_pending: Auswahl bei mehreren gleichzeitig offenen Ladungen ------

def test_pop_pending_leere_liste():
    assert pop_pending([], None) is None
    assert pop_pending([], 123) is None


def test_pop_pending_ohne_start_ts_nimmt_die_aelteste():
    pending = [{"start_ts": 100, "kind": "a"}, {"start_ts": 200, "kind": "b"}]
    popped = pop_pending(pending, None)
    assert popped == {"start_ts": 100, "kind": "a"}
    assert pending == [{"start_ts": 200, "kind": "b"}]


def test_pop_pending_mit_start_ts_trifft_die_richtige():
    pending = [{"start_ts": 100, "kind": "a"}, {"start_ts": 200, "kind": "b"}, {"start_ts": 300, "kind": "c"}]
    popped = pop_pending(pending, 200)
    assert popped == {"start_ts": 200, "kind": "b"}
    assert pending == [{"start_ts": 100, "kind": "a"}, {"start_ts": 300, "kind": "c"}]


def test_pop_pending_unbekannter_start_ts_liefert_none_und_laesst_liste_unveraendert():
    pending = [{"start_ts": 100, "kind": "a"}]
    assert pop_pending(pending, 999) is None
    assert pending == [{"start_ts": 100, "kind": "a"}]


# ----- merge_pending: faelschlich per idle_timeout_s gesplittete Ladung ----

def test_merge_pending_leere_liste_haengt_an():
    pending = []
    merge_pending(pending, {"start_ts": 100, "end_ts": 200, "soc_start": 40.0, "soc_end": 42.0,
                             "energy_kwh": 1.0, "energy_batt_kwh": 0.9, "energy_source": "soc"})
    assert len(pending) == 1


def test_merge_pending_ohne_soc_abfall_wird_zusammengefuehrt():
    pending = [{"start_ts": 100, "end_ts": 200, "soc_start": 40.0, "soc_end": 47.0,
                "energy_kwh": 4.0, "energy_batt_kwh": 3.5, "energy_source": "soc"}]
    merge_pending(pending, {"start_ts": 800, "end_ts": 900, "soc_start": 47.0, "soc_end": 56.0,
                             "energy_kwh": 4.0, "energy_batt_kwh": 3.5, "energy_source": "soc"})
    assert len(pending) == 1
    merged = pending[0]
    assert merged["start_ts"] == 100
    assert merged["end_ts"] == 900
    assert merged["soc_end"] == 56.0
    assert merged["delta_soc"] == 16.0
    assert merged["energy_kwh"] == 8.0
    assert merged["energy_batt_kwh"] == 7.0


def test_merge_pending_mit_soc_abfall_bleibt_getrennt():
    # SoC-Abfall dazwischen == gefahren -> zwei echte, getrennte Ladestopps
    pending = [{"start_ts": 100, "end_ts": 200, "soc_start": 40.0, "soc_end": 47.0,
                "energy_kwh": 4.0, "energy_batt_kwh": 3.5, "energy_source": "soc"}]
    merge_pending(pending, {"start_ts": 800, "end_ts": 900, "soc_start": 30.0, "soc_end": 40.0,
                             "energy_kwh": 4.0, "energy_batt_kwh": 3.5, "energy_source": "soc"})
    assert len(pending) == 2


def test_merge_pending_unterschiedliche_quelle_wird_als_mixed_markiert():
    pending = [{"start_ts": 100, "end_ts": 200, "soc_start": 40.0, "soc_end": 47.0,
                "energy_kwh": 4.0, "energy_batt_kwh": 3.5, "energy_source": "power_ac"}]
    merge_pending(pending, {"start_ts": 800, "end_ts": 900, "soc_start": 47.0, "soc_end": 56.0,
                             "energy_kwh": 4.0, "energy_batt_kwh": 3.5, "energy_source": "soc"})
    assert pending[0]["energy_source"] == "mixed"


# ----- calculate_savings: Kostenvergleich gegenueber einem Verbrenner ------

def test_calculate_savings_durchgerechnetes_beispiel():
    r = calculate_savings(
        km_driven=1000, home_kwh=150, home_price_kwh=0.30,
        fremdladen_kosten=50, verbrenner_l_100km=6.5, verbrenner_price_per_liter=1.75,
    )
    assert r == {
        "heimladen_kosten": 45.0,
        "kosten_ev_gesamt": 95.0,
        "kosten_verbrenner_geschaetzt": 113.75,
        "ersparnis": 18.75,
    }


def test_calculate_savings_ohne_heimladen_nur_fremdladungskosten():
    r = calculate_savings(
        km_driven=1000, home_kwh=None, home_price_kwh=None,
        fremdladen_kosten=50, verbrenner_l_100km=6.5, verbrenner_price_per_liter=1.75,
    )
    assert r == {
        "heimladen_kosten": 0.0,
        "kosten_ev_gesamt": 50.0,
        "kosten_verbrenner_geschaetzt": 113.75,
        "ersparnis": 63.75,
    }


@pytest.mark.parametrize("km_driven,l_100km,price", [
    (None, 6.5, 1.75),
    (1000, None, 1.75),
    (1000, 6.5, None),
])
def test_calculate_savings_fehlende_pflichtgroesse_liefert_none(km_driven, l_100km, price):
    assert calculate_savings(km_driven, 150, 0.30, 50, l_100km, price) is None


# ----- calculate_co2_savings: CO2-Bilanz gegenueber einem Verbrenner -------

def test_calculate_co2_savings_durchgerechnetes_beispiel():
    r = calculate_co2_savings(
        km_driven=1000, ev_kwh_total=200, co2_per_kwh_kg=0.38,
        verbrenner_l_100km=6.5, co2_per_liter_kg=2.33,
    )
    assert r == {
        "co2_ev_kg": 76.0,
        "co2_verbrenner_kg": 151.45,
        "co2_ersparnis_kg": 75.45,
    }


@pytest.mark.parametrize("km_driven,ev_kwh_total,co2_per_kwh,l_100km", [
    (None, 200, 0.38, 6.5),
    (1000, None, 0.38, 6.5),
    (1000, 200, None, 6.5),
    (1000, 200, 0.38, None),
])
def test_calculate_co2_savings_fehlende_pflichtgroesse_liefert_none(km_driven, ev_kwh_total, co2_per_kwh, l_100km):
    assert calculate_co2_savings(km_driven, ev_kwh_total, co2_per_kwh, l_100km, 2.33) is None


# ----- TripDetector: Fahrtenbuch-Erkennung aus dem Kilometerstand ----------

def trip_stream(odos, start_ts=0, step=60, driving=None):
    return [TripSample(ts=start_ts + i * step, odo_km=v, driving=driving) for i, v in enumerate(odos)]


def run_trips(det, samples):
    return [e for s in samples if (e := det.update(s))]


def test_fahrt_wird_erkannt_und_start_ts_ist_letzter_ruhepunkt():
    det = TripDetector(min_km=0.5, idle_timeout_s=300)
    samples = (
        trip_stream([100.0, 100.0], start_ts=0, step=60)  # steht, 0s/60s
        + trip_stream([105.0, 112.3, 120.0], start_ts=120, step=60)  # faehrt
        + trip_stream([120.0], start_ts=541)  # 301s Stillstand -> finalize
    )
    ev = run_trips(det, samples)[0]
    assert ev.start_ts == 60  # letzter Ruhepunkt VOR Fahrtbeginn, nicht der erste Fahrt-Sample
    assert ev.end_ts == 240
    assert (ev.odo_start, ev.odo_end) == (100.0, 120.0)
    assert ev.km == 20.0


def test_kleine_strecke_unter_min_km_wird_verworfen():
    det = TripDetector(min_km=0.5, idle_timeout_s=300)
    samples = trip_stream([50.0, 50.0], step=60) + trip_stream([50.2], start_ts=120) + trip_stream([50.2], start_ts=500)
    assert run_trips(det, samples) == []


def test_kilometerstand_ruecksprung_im_stand_korrumpiert_anker_nicht():
    # Kurzer Sensor-Glitch im Stand (z.B. Odometer meldet kurzzeitig 0) darf
    # den Anker nicht auf den Glitch-Wert absinken lassen -- sonst sieht die
    # naechste echte Fahrt (ab dem korrekten, hoeheren Wert) faelschlich
    # riesig aus, weil start_odo aus dem Anker kommt.
    det = TripDetector(min_km=0.5, idle_timeout_s=300)
    samples = (
        trip_stream([1000.0, 1000.0], step=60)  # steht bei 1000 km
        + trip_stream([0.0], start_ts=120)  # Glitch: kurz 0 km
        + trip_stream([1005.0], start_ts=180)  # echte Fahrt ab 1000 km
        + trip_stream([1005.0], start_ts=541)  # Stillstand -> finalize
    )
    ev = run_trips(det, samples)[0]
    assert (ev.odo_start, ev.odo_end) == (1000.0, 1005.0)
    assert ev.km == 5.0


def test_zwei_fahrten_getrennt_durch_standzeit():
    det = TripDetector(min_km=0.5, idle_timeout_s=120)
    samples = (
        trip_stream([0.0, 0.0], step=60)
        + trip_stream([10.0], start_ts=120)
        + trip_stream([10.0], start_ts=241)  # 121s Stillstand -> Fahrt 1 endet
        + trip_stream([10.0], start_ts=360)  # weiterhin Stillstand (Anker wird nachgefuehrt)
        + trip_stream([15.0], start_ts=420)  # neue Fahrt beginnt
        + trip_stream([15.0], start_ts=541)  # 121s Stillstand -> Fahrt 2 endet
    )
    evs = run_trips(det, samples)
    assert len(evs) == 2
    assert (evs[0].odo_start, evs[0].odo_end) == (0.0, 10.0)
    assert (evs[1].odo_start, evs[1].odo_end) == (10.0, 15.0)


# ----- driving: Motor-/Fahr-Signal ergaenzt den Odometer-Vergleich --------

def test_driving_true_startet_fahrt_ohne_odometer_anstieg():
    # Odometer bleibt unveraendert (grob/selten aktualisierte Hersteller-API)
    # -- ohne driving-Signal wuerde das nie als Fahrt erkannt.
    det = TripDetector(min_km=0.5, idle_timeout_s=300)
    samples = (
        trip_stream([100.0, 100.0], step=60)
        + trip_stream([100.0, 100.0], start_ts=120, step=60, driving=True)
        + trip_stream([102.0], start_ts=250, driving=False)
        + trip_stream([102.0], start_ts=600, driving=False)  # 350s Standzeit -> finalize
    )
    ev = run_trips(det, samples)[0]
    assert (ev.odo_start, ev.odo_end) == (100.0, 102.0)


def test_driving_false_beendet_fahrt_nicht_sofort_sondern_nach_idle_timeout():
    # Kurzes Motor-Aus (z.B. Stopp-Start an der Ampel) mitten in der Fahrt
    # darf sie nicht beenden -- anders als plugged_in=False bei ChargeDetector.
    det = TripDetector(min_km=0.5, idle_timeout_s=120)
    samples = (
        trip_stream([50.0, 50.0], step=60, driving=False)
        + trip_stream([50.0], start_ts=120, driving=True)  # Fahrt beginnt
        + trip_stream([55.0], start_ts=150, driving=False)  # kurzer Stopp
        + trip_stream([55.0], start_ts=180, driving=True)  # faehrt weiter
        + trip_stream([60.0], start_ts=240, driving=False)
    )
    assert run_trips(det, samples) == []  # noch keine 120s Standzeit erreicht
    ev = run_trips(det, trip_stream([60.0], start_ts=370, driving=False))[0]
    assert (ev.odo_start, ev.odo_end) == (50.0, 60.0)


def test_driving_none_faellt_auf_odometer_vergleich_zurueck():
    # Kein Motor-Sensor konfiguriert (driving immer None) -- unveraendertes
    # Verhalten wie vor Einfuehrung des Signals.
    det = TripDetector(min_km=0.5, idle_timeout_s=120)
    samples = trip_stream([10.0, 10.0], step=60) + trip_stream([15.0], start_ts=120) + trip_stream([15.0], start_ts=300)
    ev = run_trips(det, samples)[0]
    assert (ev.odo_start, ev.odo_end) == (10.0, 15.0)


def test_trip_get_state_load_state_ueberlebt_simulierten_neustart():
    """Wie bei ChargeDetector: eine noch nicht abgeschlossene Fahrt darf
    einen HA-Neustart nicht verwerfen."""
    samples = trip_stream([200.0, 200.0], step=60) + trip_stream([205.0], start_ts=120) + trip_stream([205.0], start_ts=460)

    det_ref = TripDetector(min_km=0.5, idle_timeout_s=300)
    events_ref = run_trips(det_ref, samples)

    det_a = TripDetector(min_km=0.5, idle_timeout_s=300)
    events_a = run_trips(det_a, samples[:3])  # Fahrt ist an dieser Stelle bereits aktiv
    state = det_a.get_state()

    det_b = TripDetector(min_km=0.5, idle_timeout_s=300)
    det_b.load_state(state)
    events_b = run_trips(det_b, samples[3:])

    d_ref = [e.as_dict() for e in events_ref]
    d_sim = [e.as_dict() for e in (events_a + events_b)]
    assert d_ref == d_sim
    assert d_ref[0]["odo_start"] == 200.0
    assert d_ref[0]["odo_end"] == 205.0


def test_trip_load_state_ohne_gespeicherten_zustand_ist_no_op():
    det = TripDetector()
    det.load_state(None)
    det.load_state({})
    assert det._active is False
    assert det._anchor_odo is None


def test_trip_as_dict_schema():
    det = TripDetector(min_km=0.5, idle_timeout_s=120)
    samples = trip_stream([0.0, 0.0], step=60) + trip_stream([5.0], start_ts=120) + trip_stream([5.0], start_ts=300)
    d = run_trips(det, samples)[0].as_dict()
    assert set(d) == {"start_ts", "end_ts", "odo_start", "odo_end", "km", "duration_min"}


def test_active_property_zeigt_idle_zu_fahrt_uebergang():
    """Der Coordinator nutzt .active, um beim idle->aktiv-Uebergang einen
    GPS-/Zonen-Schnappschuss als Start-Ort-Vorschlag einzufrieren (siehe
    coordinator.py::_run_trip_detection) -- die Eigenschaft muss also genau
    an diesem Uebergang und nur dort von False auf True kippen."""
    det = TripDetector(min_km=0.5, idle_timeout_s=120)
    assert det.active is False

    det.update(TripSample(ts=0, odo_km=100.0))  # Anker-Initialisierung
    assert det.active is False

    det.update(TripSample(ts=60, odo_km=100.0))  # weiterhin Stillstand
    assert det.active is False

    det.update(TripSample(ts=120, odo_km=105.0))  # Fahrt beginnt
    assert det.active is True

    det.update(TripSample(ts=180, odo_km=110.0))  # faehrt weiter
    assert det.active is True

    det.update(TripSample(ts=310, odo_km=110.0))  # 130s Stillstand -> Fahrt endet
    assert det.active is False


# ----- weekday_usage_profile: Wochentags-Nutzungsprofil --------------------

def test_weekday_usage_profile_zu_kurzer_zeitraum_liefert_none():
    # 2024-01-01 ist ein Montag; nur 5 Tage Beobachtung -- unter min_days=7.
    assert weekday_usage_profile({}, "2024-01-01", "2024-01-05") is None


def test_weekday_usage_profile_genau_eine_woche():
    daily = {"2024-01-01": 12.0}  # Montag
    profil = weekday_usage_profile(daily, "2024-01-01", "2024-01-07")
    assert profil == {0: 12.0, 1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0, 5: 0.0, 6: 0.0}


def test_weekday_usage_profile_tage_ohne_fahrt_zaehlen_mit_null():
    # Zwei Wochen, nur am ersten Montag eine Fahrt -- der zweite Montag
    # (ohne Fahrt) muss den Schnitt trotzdem auf die Haelfte druecken.
    daily = {"2024-01-01": 12.0}
    profil = weekday_usage_profile(daily, "2024-01-01", "2024-01-14")
    assert profil[0] == 6.0
    assert profil[6] == 0.0


def test_weekday_usage_profile_durchschnitt_ueber_mehrere_wochen():
    daily = {
        "2024-01-01": 10.0, "2024-01-08": 20.0,  # zwei Montage
        "2024-01-06": 5.0, "2024-01-13": 15.0,   # zwei Samstage
    }
    profil = weekday_usage_profile(daily, "2024-01-01", "2024-01-14")
    assert profil[0] == 15.0  # (10+20)/2
    assert profil[5] == 10.0  # (5+15)/2
    assert profil[1] == 0.0


# ----- trip_weekday_kwh_parts()/weekday_usage_profile_from_totals(): --------
# Baseline-Variante von weekday_usage_profile() (siehe Fahrtenbuch/History-
# Archivierung, coordinator.py::_apply_trip_baselines()).

def test_trip_weekday_kwh_parts_exakter_verbrauch():
    assert trip_weekday_kwh_parts({"verbrauch_kwh": 12.0, "km": 50.0}) == ("exact", 12.0)


def test_trip_weekday_kwh_parts_ohne_verbrauch_faellt_auf_km_zurueck():
    assert trip_weekday_kwh_parts({"km": 50.0}) == ("est_km", 50.0)


def test_trip_weekday_kwh_parts_ohne_beides_liefert_none():
    assert trip_weekday_kwh_parts({}) is None


def test_weekday_usage_profile_from_totals_exakte_werte_entsprechen_voller_liste():
    # Montag (wd=0) zweimal mit bekanntem Verbrauch, Samstag (wd=5) zweimal --
    # muss dieselben Werte liefern wie die volle-Liste-Variante oben.
    weekday_kwh = {"0": 30.0, "5": 20.0}
    result = weekday_usage_profile_from_totals(weekday_kwh, {}, None, "2024-01-01", "2024-01-14")
    assert result[0] == 15.0
    assert result[5] == 10.0
    assert result[1] == 0.0


def test_weekday_usage_profile_from_totals_schaetzung_nutzt_aktuellen_verbrauch():
    # Fahrten ohne bekannten Verbrauch: km-Summe wird ERST HIER mit dem
    # AKTUELLEN Durchschnittsverbrauch multipliziert (siehe Docstring) --
    # nicht mit einem beim Einsortieren eingefrorenen Wert.
    weekday_km = {"0": 100.0}  # 100 km an Montagen, kein bekannter Verbrauch
    result = weekday_usage_profile_from_totals({}, weekday_km, 20.0, "2024-01-01", "2024-01-07", min_days=7)
    # 100 km * 20 kWh/100km = 20 kWh, auf einen einzigen Montag in der Woche verteilt.
    assert result[0] == 20.0


def test_weekday_usage_profile_from_totals_ohne_avg_consumption_traegt_estimat_nichts_bei():
    weekday_km = {"0": 100.0}
    result = weekday_usage_profile_from_totals({}, weekday_km, None, "2024-01-01", "2024-01-07", min_days=7)
    assert result[0] == 0.0


def test_weekday_usage_profile_from_totals_zu_kurzer_zeitraum_liefert_none():
    assert weekday_usage_profile_from_totals({}, {}, None, "2024-01-01", "2024-01-03", min_days=7) is None


# ----- charge_before_pv_decision: Lade-Empfehlung ---------------------------

def test_charge_before_pv_decision_ohne_prognose_akku_reicht():
    assert charge_before_pv_decision(available_kwh=20.0, needed_kwh=15.0) is False


def test_charge_before_pv_decision_ohne_prognose_akku_reicht_nicht():
    assert charge_before_pv_decision(available_kwh=10.0, needed_kwh=15.0) is True


def test_charge_before_pv_decision_mit_prognose_schliesst_luecke():
    # Akku allein reicht nicht (10 < 15), aber PV-Prognose deckt die Luecke.
    assert charge_before_pv_decision(available_kwh=10.0, needed_kwh=15.0, pv_forecast_kwh=8.0) is False


def test_charge_before_pv_decision_mit_prognose_luecke_bleibt():
    # PV-Prognose reicht nicht aus, um die Luecke zu schliessen.
    assert charge_before_pv_decision(available_kwh=10.0, needed_kwh=15.0, pv_forecast_kwh=2.0) is True


# ----- remaining_today_kwh: Rest-Bedarf fuer heute -------------------------

def test_remaining_today_kwh_normalfall():
    assert remaining_today_kwh(weekday_avg_kwh=10.0, kwh_used_today=4.0) == 6.0


def test_remaining_today_kwh_bereits_mehr_gefahren_als_schnitt_clamped_auf_null():
    assert remaining_today_kwh(weekday_avg_kwh=10.0, kwh_used_today=15.0) == 0.0


def test_remaining_today_kwh_noch_nichts_gefahren():
    assert remaining_today_kwh(weekday_avg_kwh=10.0, kwh_used_today=0.0) == 10.0


# ----- remaining_today_kwh: weicher Abbau ueber den Tagesverlauf -----------
# Nutzerwunsch 2026-09-23: "der soc ist bei knapp 44%. haben 20:00 uhr. da
# muss doch nix mehr nachgeladen werden" -- Option 2 ("weicher Abbau").

def test_remaining_today_kwh_ohne_tageszeit_unveraendert():
    # day_fraction_elapsed default 0.0 -> identisch zum alten, flachen
    # Verhalten (Rueckwaertskompatibilitaet fuer evtl. andere Aufrufer).
    assert remaining_today_kwh(10.0, 4.0) == 6.0


def test_remaining_today_kwh_produktionsfall_20_uhr_kein_rest_mehr():
    # Realer Fall: Mittwochsschnitt 15 kWh, 12,5 kWh bereits verbraucht,
    # 20 Uhr (20/24 des Tages vergangen). Skalierter Durchschnitt 15 * 4/24
    # = 2,5 kWh, davon 12,5 kWh abgezogen -> auf 0 geklammert statt negativ.
    assert remaining_today_kwh(15.0, 12.5, day_fraction_elapsed=20 / 24) == 0.0


def test_remaining_today_kwh_mittags_noch_teilrest():
    # 12 Uhr (halber Tag vergangen), nichts verbraucht -> nur die Haelfte
    # des Durchschnitts gilt noch als moeglicher Rest.
    assert remaining_today_kwh(10.0, 0.0, day_fraction_elapsed=0.5) == 5.0


def test_remaining_today_kwh_tag_praktisch_vorbei_clamped_auf_null():
    # Kurz vor Mitternacht: nahezu der gesamte Durchschnitt ist "abgebaut",
    # unabhaengig davon, ob heute ueberhaupt schon gefahren wurde.
    assert remaining_today_kwh(10.0, 0.0, day_fraction_elapsed=0.99) == pytest.approx(0.1, abs=0.01)


def test_remaining_today_kwh_day_fraction_wird_auf_0_1_geklammert():
    # Ausserhalb des gueltigen Bereichs uebergebene Werte (z.B. durch einen
    # Rundungsfehler) duerfen nicht zu negativem oder > 100% Abbau fuehren.
    assert remaining_today_kwh(10.0, 0.0, day_fraction_elapsed=1.5) == 0.0
    assert remaining_today_kwh(10.0, 4.0, day_fraction_elapsed=-0.5) == 6.0


# ----- net_need_after_pv_kwh: Bedarf abzueglich erwarteter PV --------------

def test_net_need_after_pv_kwh_normalfall():
    assert net_need_after_pv_kwh(need_kwh=10.0, pv_forecast_kwh=4.0) == 6.0


def test_net_need_after_pv_kwh_pv_deckt_mehr_als_bedarf_clamped_auf_null():
    assert net_need_after_pv_kwh(need_kwh=10.0, pv_forecast_kwh=15.0) == 0.0


def test_net_need_after_pv_kwh_ohne_pv_bedarf_unveraendert():
    assert net_need_after_pv_kwh(need_kwh=10.0, pv_forecast_kwh=0.0) == 10.0


# ----- weekday_usage_profile_window_kwh: Fenster-Summe ueber Wochentage ----

def test_weekday_usage_profile_window_kwh_ein_tag_entspricht_rohwert():
    # Regressionscheck gegen usage_profile_tomorrow(): num_days=1 muss exakt
    # dem rohen Wochentagswert entsprechen.
    profile = {0: 5.0, 1: 6.0, 2: 7.0, 3: 8.0, 4: 9.0, 5: 3.0, 6: 2.0}
    assert weekday_usage_profile_window_kwh(profile, start_weekday=3, num_days=1) == 8.0


def test_weekday_usage_profile_window_kwh_wraparound_sonntag_montag():
    profile = {0: 5.0, 1: 6.0, 2: 7.0, 3: 8.0, 4: 9.0, 5: 3.0, 6: 2.0}
    # Start Samstag (5), 3 Tage: Samstag(3.0) + Sonntag(2.0) + Montag(5.0).
    assert weekday_usage_profile_window_kwh(profile, start_weekday=5, num_days=3) == 10.0


def test_weekday_usage_profile_window_kwh_unvollstaendiges_profil():
    profile = {0: 5.0, 1: 6.0}
    # Start Sonntag (6, fehlt im Profil -> 0.0) + Montag (0, Wraparound, 5.0).
    assert weekday_usage_profile_window_kwh(profile, start_weekday=6, num_days=2) == 5.0


# ----- normalize_evcc_mode: evcc 0.316.0 "smart"/alwaysCharge Ruecknormalisierung --

def test_normalize_evcc_mode_smart_mit_always_charge_on_gibt_minpv():
    assert normalize_evcc_mode("smart", "on") == "minpv"


def test_normalize_evcc_mode_smart_mit_always_charge_once_gibt_minpv():
    assert normalize_evcc_mode("smart", "once") == "minpv"


def test_normalize_evcc_mode_smart_mit_always_charge_off_gibt_pv():
    assert normalize_evcc_mode("smart", "off") == "pv"


def test_normalize_evcc_mode_smart_ohne_always_charge_gibt_pv():
    # Fehlendes always_charge (None) -> wie "off" behandeln, nicht faelschlich
    # als minpv interpretieren.
    assert normalize_evcc_mode("smart", None) == "pv"


def test_normalize_evcc_mode_now_und_off_unveraendert():
    assert normalize_evcc_mode("now", None) == "now"
    assert normalize_evcc_mode("off", None) == "off"


def test_normalize_evcc_mode_alte_evcc_version_ohne_smart_unveraendert():
    # Aeltere evcc-Versionen (vor 0.316.0) melden weiterhin direkt pv/minpv,
    # kein always_charge-Feld vorhanden -- unveraendert durchreichen.
    assert normalize_evcc_mode("pv", None) == "pv"
    assert normalize_evcc_mode("minpv", None) == "minpv"


def test_normalize_evcc_mode_none_gibt_none():
    assert normalize_evcc_mode(None, None) is None


# ----- determine_evcc_mode: 3-Stufen-Dringlichkeit -------------------------

def test_determine_evcc_mode_genug_puffer_gibt_pv():
    assert determine_evcc_mode(available_kwh=20.0, min_kwh=5.0, target_kwh=15.0) == "pv"


def test_determine_evcc_mode_zwischen_min_und_target_gibt_minpv():
    assert determine_evcc_mode(available_kwh=10.0, min_kwh=5.0, target_kwh=15.0) == "minpv"


def test_determine_evcc_mode_unter_min_gibt_now():
    assert determine_evcc_mode(available_kwh=3.0, min_kwh=5.0, target_kwh=15.0) == "now"


def test_determine_evcc_mode_gleichstand_an_target_schwelle_gibt_pv():
    assert determine_evcc_mode(available_kwh=15.0, min_kwh=5.0, target_kwh=15.0) == "pv"


def test_determine_evcc_mode_gleichstand_an_min_schwelle_gibt_minpv():
    assert determine_evcc_mode(available_kwh=5.0, min_kwh=5.0, target_kwh=15.0) == "minpv"


def test_determine_evcc_mode_inkonsistente_werte_min_groesser_target_faellt_auf_now_zurueck():
    # min_kwh > target_kwh (Annahme verletzt) -- verfuegbar liegt unter beiden.
    assert determine_evcc_mode(available_kwh=3.0, min_kwh=15.0, target_kwh=5.0) == "now"


def test_determine_evcc_mode_nullwerte():
    assert determine_evcc_mode(available_kwh=0.0, min_kwh=0.0, target_kwh=0.0) == "pv"


# ----- kwh_to_soc_percent: kWh -> SoC% -------------------------------------

def test_kwh_to_soc_percent_normale_umrechnung():
    assert kwh_to_soc_percent(kwh=22.5, usable_kwh=45.0) == 50


def test_kwh_to_soc_percent_rundung():
    assert kwh_to_soc_percent(kwh=15.2, usable_kwh=45.0) == 34  # 33.77... -> 34


# ----- soc_reached_full_charge: Vollladungs-Schwellwert --------------------

def test_soc_reached_full_charge_ueber_schwellwert():
    assert soc_reached_full_charge(soc=100.0, threshold=98.0) is True


def test_soc_reached_full_charge_genau_am_schwellwert():
    assert soc_reached_full_charge(soc=98.0, threshold=98.0) is True


def test_soc_reached_full_charge_unter_schwellwert():
    assert soc_reached_full_charge(soc=97.9, threshold=98.0) is False


# ----- weekly_balancing_due: Faelligkeit der Balancing-Vollladung ----------

_ONE_DAY = 86400.0


def test_weekly_balancing_due_ohne_zeitstempel_ist_sofort_faellig():
    # Frische Installation -- kein letzter Zeitstempel bekannt.
    assert weekly_balancing_due(last_full_ts=None, now_ts=1_000_000.0, interval_days=7) is True


def test_weekly_balancing_due_innerhalb_des_intervalls_nicht_faellig():
    now_ts = 1_000_000.0
    last_full_ts = now_ts - 3 * _ONE_DAY
    assert weekly_balancing_due(last_full_ts, now_ts, interval_days=7) is False


def test_weekly_balancing_due_nach_ablauf_des_intervalls_faellig():
    now_ts = 1_000_000.0
    last_full_ts = now_ts - 8 * _ONE_DAY
    assert weekly_balancing_due(last_full_ts, now_ts, interval_days=7) is True


def test_weekly_balancing_due_genau_am_intervall_faellig():
    now_ts = 1_000_000.0
    last_full_ts = now_ts - 7 * _ONE_DAY
    assert weekly_balancing_due(last_full_ts, now_ts, interval_days=7) is True


# ----- apply_weekly_balancing_override: Ziel-SoC/Modus-Ueberstimmung -------

def test_apply_weekly_balancing_override_nicht_faellig_lässt_unveraendert():
    assert apply_weekly_balancing_override(mode="pv", target_soc=80, due=False) == ("pv", 80)


def test_apply_weekly_balancing_override_faellig_ueberstimmt_mit_minpv_100():
    assert apply_weekly_balancing_override(mode="pv", target_soc=80, due=True) == ("minpv", 100)


def test_apply_weekly_balancing_override_faellig_ueberstimmt_auch_now_modus():
    assert apply_weekly_balancing_override(mode="now", target_soc=None, due=True) == ("minpv", 100)


# ----- weekly_balancing_time_ok: Tageszeit-Gate fuers Erzwingen ------------

def test_weekly_balancing_time_ok_pv_prognose_konfiguriert_noch_rest_nicht_ok():
    # Produktionsvorfall 2026-09-27: Vollladung wurde mittags erzwungen,
    # obwohl noch reichlich PV zu erwarten war.
    assert weekly_balancing_time_ok(
        pv_rest_heute_kwh=5.0, now_local_hour=13, pv_rest_threshold_kwh=0.3, fallback_hour=23,
    ) is False


def test_weekly_balancing_time_ok_pv_prognose_konfiguriert_rest_aufgebraucht_ok():
    assert weekly_balancing_time_ok(
        pv_rest_heute_kwh=0.1, now_local_hour=13, pv_rest_threshold_kwh=0.3, fallback_hour=23,
    ) is True


def test_weekly_balancing_time_ok_pv_prognose_konfiguriert_genau_an_schwelle_ok():
    assert weekly_balancing_time_ok(
        pv_rest_heute_kwh=0.3, now_local_hour=13, pv_rest_threshold_kwh=0.3, fallback_hour=23,
    ) is True


def test_weekly_balancing_time_ok_ohne_pv_prognose_vor_fallback_stunde_nicht_ok():
    assert weekly_balancing_time_ok(
        pv_rest_heute_kwh=None, now_local_hour=22, pv_rest_threshold_kwh=0.3, fallback_hour=23,
    ) is False


def test_weekly_balancing_time_ok_ohne_pv_prognose_ab_fallback_stunde_ok():
    assert weekly_balancing_time_ok(
        pv_rest_heute_kwh=None, now_local_hour=23, pv_rest_threshold_kwh=0.3, fallback_hour=23,
    ) is True


# ----- match_evcc_vehicle: Zuordnung eigener Name <-> evcc-Fahrzeug -------------
# (glow-dashboard#19: evcc "Peugeot e-Rifter" gegen eigenes "e-Rifter" traf
# frueher nicht, weil nur "evcc-Titel in unserem Namen" geprueft wurde)

def _evcc_vehicles(**titel):
    return {key.replace("_", ":"): {"title": t} for key, t in titel.items()}


def test_match_evcc_vehicle_exakter_treffer():
    m = match_evcc_vehicle(_evcc_vehicles(db_8="eRifter"), "eRifter")
    assert (m.status, m.key, m.title) == ("treffer", "db:8", "eRifter")


def test_match_evcc_vehicle_evcc_titel_laenger_als_unser_name():
    # Der Fehlerfall aus dem Bug: unser Name steckt IM evcc-Titel.
    m = match_evcc_vehicle(_evcc_vehicles(db_8="Peugeot e-Rifter"), "e-Rifter")
    assert (m.status, m.key) == ("treffer", "db:8")


def test_match_evcc_vehicle_evcc_titel_kuerzer_als_unser_name():
    # Bisheriges Verhalten (Richtung "evcc-Titel in unserem Namen") bleibt.
    m = match_evcc_vehicle(_evcc_vehicles(db_8="iD3"), "VW ID.3")
    assert (m.status, m.key) == ("treffer", "db:8")


def test_match_evcc_vehicle_sonderzeichen_und_diakritika():
    m = match_evcc_vehicle(_evcc_vehicles(db_1="Škoda Enyaq iV"), "skoda-enyaq")
    assert m.status == "treffer" and m.key == "db:1"


def test_match_evcc_vehicle_mindestlaenge_verhindert_zufallstreffer():
    # "id" (2 Zeichen) steckt in fast jedem Titel -- darf nicht matchen.
    m = match_evcc_vehicle(_evcc_vehicles(db_1="Hyundai Ioniq", db_2="VW ID4"), "ID")
    assert m.status == "kein_treffer"
    assert m.key is None
    # Echte Kurztitel mit 3 Zeichen sind dagegen zulaessig.
    assert match_evcc_vehicle(_evcc_vehicles(db_1="EV6", db_2="Zoe"), "Zoe").key == "db:2"


def test_match_evcc_vehicle_mehrere_teilstring_treffer_sind_mehrdeutig():
    # Nicht den ersten nehmen, sondern melden (mit den passenden Kandidaten).
    m = match_evcc_vehicle(_evcc_vehicles(db_1="Peugeot e-Rifter", db_2="Opel Combo e-Rifter"), "e-Rifter")
    assert m.status == "mehrdeutig"
    assert m.key is None
    assert set(m.kandidaten) == {"Peugeot e-Rifter", "Opel Combo e-Rifter"}


def test_match_evcc_vehicle_exakter_treffer_gewinnt_vor_teilstring():
    m = match_evcc_vehicle(_evcc_vehicles(db_1="e-Rifter", db_2="Peugeot e-Rifter"), "e-Rifter")
    assert (m.status, m.key) == ("treffer", "db:1")


def test_match_evcc_vehicle_mehrere_exakte_treffer_sind_mehrdeutig():
    m = match_evcc_vehicle(_evcc_vehicles(db_1="eRifter", db_2="e-Rifter"), "eRifter")
    assert m.status == "mehrdeutig"


def test_match_evcc_vehicle_kein_treffer_nennt_alle_evcc_titel():
    m = match_evcc_vehicle(_evcc_vehicles(db_1="Tesla Model 3", db_2="Zoe"), "Peugeot eRifter")
    assert m.status == "kein_treffer"
    assert set(m.kandidaten) == {"Tesla Model 3", "Zoe"}
    assert m.erwartet_roh == "Peugeot eRifter"
    assert m.erwartet_norm == "peugeoterifter"


def test_match_evcc_vehicle_ein_einziges_fahrzeug_ist_kein_freifahrtschein():
    # Bewusst KEIN Rueckfall "evcc kennt genau eins -> das nehmen".
    m = match_evcc_vehicle(_evcc_vehicles(db_8="Tesla Model 3"), "eRifter")
    assert m.status == "kein_treffer"
    assert m.key is None


def test_match_evcc_vehicle_ohne_fahrzeuge_oder_ohne_titel():
    assert match_evcc_vehicle({}, "eRifter").status == "keine_fahrzeuge"
    assert match_evcc_vehicle(None, "eRifter").status == "keine_fahrzeuge"
    assert match_evcc_vehicle({"db:1": {"title": ""}, "db:2": {}}, "eRifter").status == "keine_fahrzeuge"


def test_match_evcc_vehicle_leerer_erwarteter_name():
    m = match_evcc_vehicle(_evcc_vehicles(db_1="eRifter"), "")
    assert m.status == "kein_treffer"
    assert m.erwartet_norm == ""


# ----- normalize_vehicle_label: robustes Fahrzeug-Matching (Issue #2) ------

def test_normalize_vehicle_label_punkt_leerzeichen_und_kompakt_gleich():
    # Produktionsvorfall 2026-09-27 (Jochen754, VW iD3): "ID.3", "ID 3" und
    # "id3" muessen alle dasselbe ergeben.
    assert normalize_vehicle_label("ID.3") == normalize_vehicle_label("ID 3") == normalize_vehicle_label("id3")


def test_normalize_vehicle_label_diakritika_transliteriert():
    assert normalize_vehicle_label("Škoda") == normalize_vehicle_label("Skoda")


def test_normalize_vehicle_label_grossschreibung_und_bindestrich():
    assert normalize_vehicle_label("e-Rifter") == normalize_vehicle_label("eRifter") == "erifter"


def test_normalize_vehicle_label_leerer_string():
    assert normalize_vehicle_label("") == ""


# ----- apply_realtime_pv_override: Echtzeit-PV-Hochstufung pv->minpv -------

def test_apply_realtime_pv_override_kein_ueberschuss_bleibt_pv():
    assert apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=0.0, wallbox_min_power_w=1380.0
    ) == "pv"
    assert apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=-500.0, wallbox_min_power_w=1380.0
    ) == "pv"


def test_apply_realtime_pv_override_ueberschuss_knapp_unter_schwelle_hebt_auf_minpv():
    assert apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=1200.0, wallbox_min_power_w=1380.0
    ) == "minpv"


def test_apply_realtime_pv_override_ueberschuss_deutlich_ueber_schwelle_bleibt_pv():
    assert apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=2000.0, wallbox_min_power_w=1380.0
    ) == "pv"


def test_apply_realtime_pv_override_hysterese_kein_sofortiger_ruecksprung():
    wallbox_min_power_w = 1380.0
    hysteresis_w = 100.0
    # Knapp unter der Schwelle -> Hochstufung.
    effective = apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=1200.0, wallbox_min_power_w=wallbox_min_power_w,
        hysteresis_w=hysteresis_w, last_effective_mode=None,
    )
    assert effective == "minpv"
    # Knapp wieder ueber derselben Schwelle (1390 > 1380) -- KEIN Ruecksprung,
    # da noch unter Schwelle + Hysterese (1480).
    effective = apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=1390.0, wallbox_min_power_w=wallbox_min_power_w,
        hysteresis_w=hysteresis_w, last_effective_mode=effective,
    )
    assert effective == "minpv"
    # Deutlich ueber Schwelle + Hysterese -> jetzt erst Ruecksprung auf pv.
    effective = apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=1500.0, wallbox_min_power_w=wallbox_min_power_w,
        hysteresis_w=hysteresis_w, last_effective_mode=effective,
    )
    assert effective == "pv"


def test_apply_realtime_pv_override_base_mode_minpv_bleibt_immer_minpv():
    assert apply_realtime_pv_override(
        base_mode="minpv", pv_surplus_w=5000.0, wallbox_min_power_w=1380.0
    ) == "minpv"
    assert apply_realtime_pv_override(
        base_mode="minpv", pv_surplus_w=0.0, wallbox_min_power_w=1380.0
    ) == "minpv"


def test_apply_realtime_pv_override_base_mode_now_bleibt_immer_now():
    assert apply_realtime_pv_override(
        base_mode="now", pv_surplus_w=5000.0, wallbox_min_power_w=1380.0
    ) == "now"
    assert apply_realtime_pv_override(
        base_mode="now", pv_surplus_w=0.0, wallbox_min_power_w=1380.0
    ) == "now"


# ----- blended_charge_price / wirtschaftliche Kappung (Nutzerwunsch
# 2026-09-24: "ich würde schon netzstrom dazu nehmen, aber nur wenn
# wirtschaftlich passt") -- PV-Strom ist NICHT kostenlos, er kostet die
# entgangene Einspeiseverguetung.

def test_blended_charge_price_reiner_netzbezug_bei_null_ueberschuss():
    assert blended_charge_price(0.0, 1380.0, feedin_price=0.081, grid_price=0.298) == 0.298


def test_blended_charge_price_reine_pv_ab_schwelle():
    assert blended_charge_price(1380.0, 1380.0, feedin_price=0.081, grid_price=0.298) == 0.081
    # Ueberschuss ueber der Mindestleistung wird gekappt, kein Effekt mehr.
    assert blended_charge_price(5000.0, 1380.0, feedin_price=0.081, grid_price=0.298) == 0.081


def test_blended_charge_price_gemischt():
    # 500W PV (0.081) + 880W Netz (0.298) von 1380W gesamt.
    price = blended_charge_price(500.0, 1380.0, feedin_price=0.081, grid_price=0.298)
    assert price == round((500 * 0.081 + 880 * 0.298) / 1380.0, 4)


def test_min_solar_share_price_ceiling_grenzfaelle():
    # 0% Solaranteil -> reiner Netzpreis, 100% -> reine Einspeiseverguetung.
    assert min_solar_share_price_ceiling(0.0, feedin_price=0.081, grid_price=0.298) == 0.298
    assert min_solar_share_price_ceiling(100.0, feedin_price=0.081, grid_price=0.298) == 0.081


def test_min_solar_share_price_ceiling_50_prozent_ist_mittelwert():
    assert min_solar_share_price_ceiling(50.0, feedin_price=0.081, grid_price=0.298) == round(
        (0.081 + 0.298) / 2, 4
    )


def test_min_solar_share_price_ceiling_klemmt_ausserhalb_0_bis_100():
    assert min_solar_share_price_ceiling(-10.0, feedin_price=0.081, grid_price=0.298) == 0.298
    assert min_solar_share_price_ceiling(150.0, feedin_price=0.081, grid_price=0.298) == 0.081


# ----- home_charging_tick_split / Solaranteil-Schaetzung ohne evcc
# (Nutzeranforderung 2026-09-27: "gleiche Kosten ermitteln koennen, bzw
# genauso richtig wie evcc es macht. Sonst macht das keinen Sinn" -- KEINE
# grobe Naeherung.) ---------------------------------------------------------

def test_home_charging_tick_split_ueberschuss_groesser_als_bedarf():
    # 3 kWh PV-Delta, 1 kWh Hausverbrauch-Delta -> 2 kWh Ueberschuss,
    # Auto braucht nur 0.5 kWh -> komplett aus Solar.
    assert home_charging_tick_split(3.0, 1.0, 0.5) == (0.5, 0.0)


def test_home_charging_tick_split_ueberschuss_kleiner_als_bedarf():
    # 1.2 kWh Ueberschuss (2.0 - 0.8), Auto braucht 2.0 kWh -> 1.2 Solar
    # + 0.8 Netz.
    assert home_charging_tick_split(2.0, 0.8, 2.0) == (1.2, 0.8)


def test_home_charging_tick_split_kein_ueberschuss():
    # Hausverbrauch frisst die komplette PV auf (und mehr) -> alles Netz.
    assert home_charging_tick_split(0.5, 0.9, 1.0) == (0.0, 1.0)


def test_home_charging_tick_split_auto_delta_null_oder_negativ():
    # Kein Ladefortschritt seit dem letzten Tick -- gueltiger, leerer Tick,
    # kein None.
    assert home_charging_tick_split(1.0, 0.2, 0.0) == (0.0, 0.0)
    assert home_charging_tick_split(1.0, 0.2, -0.1) == (0.0, 0.0)


def test_home_charging_tick_split_fehlender_sensor_liefert_none():
    assert home_charging_tick_split(None, 0.2, 0.5) is None
    assert home_charging_tick_split(1.0, None, 0.5) is None
    assert home_charging_tick_split(1.0, 0.2, None) is None


def test_apply_realtime_pv_override_kappung_verhindert_minpv_bei_zu_teurem_mischpreis():
    # Mischpreis bei 500W/1380W/0.081/0.298 liegt bei ~0.2194 -- eine
    # Obergrenze knapp darunter darf NICHT auf minpv hochstufen.
    assert apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=500.0, wallbox_min_power_w=1380.0,
        feedin_price=0.081, grid_price=0.298, max_blended_price=0.20,
    ) == "pv"


def test_apply_realtime_pv_override_kappung_erlaubt_minpv_bei_akzeptablem_mischpreis():
    assert apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=500.0, wallbox_min_power_w=1380.0,
        feedin_price=0.081, grid_price=0.298, max_blended_price=0.25,
    ) == "minpv"


def test_apply_realtime_pv_override_ohne_kappungswert_bleibt_reine_watt_schwelle():
    # feedin_price/grid_price gesetzt, aber KEIN max_blended_price -- die
    # Kappung greift nicht, reines Watt-Verhalten wie zuvor.
    assert apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=500.0, wallbox_min_power_w=1380.0,
        feedin_price=0.081, grid_price=0.298, max_blended_price=None,
    ) == "minpv"


def test_apply_realtime_pv_override_ohne_tarife_bleibt_reine_watt_schwelle():
    # max_blended_price gesetzt, aber KEINE Tarife bekannt -- Kappung kann
    # nicht greifen, reines Watt-Verhalten.
    assert apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=500.0, wallbox_min_power_w=1380.0,
        feedin_price=None, grid_price=None, max_blended_price=0.01,
    ) == "minpv"


def test_apply_realtime_pv_override_kappung_wirkt_auch_im_hysterese_haltezustand():
    # last_effective_mode == "minpv" UND Ueberschuss im Totband (bliebe
    # ohne Kappung bei "minpv") -- die wirtschaftliche Kappung greift
    # trotzdem und faellt auf "pv" zurueck.
    assert apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=1400.0, wallbox_min_power_w=1380.0,
        hysteresis_w=100.0, last_effective_mode="minpv",
        feedin_price=0.081, grid_price=0.298, max_blended_price=0.01,
    ) == "pv"


# ----- apply_opportunistic_surplus_target: Ziel-Anhebung bei Ueberschuss --

def test_opportunistic_surplus_target_aktiviert_erst_nach_hold_zeit():
    # Bedingung erfuellt (mode="pv", echter Ueberschuss UND echte PV-
    # Erzeugung), aber noch nicht lange genug -> bleibt inaktiv, Timer startet.
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=2000.0, pv_power_w=2000.0,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
    )
    assert (soc, active) == (13, False)
    assert pending == 1000.0
    # Noch nicht lange genug (100s von 300s).
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=2000.0, pv_power_w=2000.0,
        was_active=False, pending_since_ts=pending, now_ts=1100.0, min_hold_s=300.0,
    )
    assert (soc, active) == (13, False)
    assert pending == 1000.0
    # Hold-Zeit erreicht -> jetzt aktiv, Ziel auf 100 angehoben.
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=2000.0, pv_power_w=2000.0,
        was_active=False, pending_since_ts=pending, now_ts=1300.0, min_hold_s=300.0,
    )
    assert (soc, active) == (100, True)
    assert pending is None


def test_opportunistic_surplus_target_ceiling_soc_deckelt_statt_100():
    # ceiling_soc (Nutzerwunsch 2026-09-29: max. Ziel-SoC fuer die
    # automatische Ladung, "um nicht immer bis 100% zu laden") -- die
    # Anhebung darf nur bis zu diesem Wert gehen, nicht bis 100.
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=2000.0, pv_power_w=2000.0,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
        ceiling_soc=80,
    )
    assert (soc, active) == (13, False)
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=2000.0, pv_power_w=2000.0,
        was_active=False, pending_since_ts=pending, now_ts=1300.0, min_hold_s=300.0,
        ceiling_soc=80,
    )
    assert (soc, active, pending) == (80, True, None)


def test_opportunistic_surplus_target_bereits_bei_ceiling_soc_bleibt_inaktiv():
    # target_soc == ceiling_soc (nicht < ceiling_soc): es gibt nichts mehr
    # anzuheben -- darf gar nicht erst versuchen zu aktivieren.
    assert apply_opportunistic_surplus_target(
        mode="pv", target_soc=80, pv_surplus_w=2000.0, pv_power_w=2000.0,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
        ceiling_soc=80,
    ) == (80, False, None)


def test_opportunistic_surplus_target_greift_auch_unter_wallbox_mindestleistung():
    # Ueberschuss reicht NICHT fuer reines PV-Laden (z.B. 1280W bei 1400W
    # Wallbox-Mindestleistung) -- soll trotzdem aktivieren, da die separate
    # apply_realtime_pv_override()-Ebene daraus automatisch "minpv" (kleiner
    # Netz-Zuschuss fuer die Differenz) macht, statt den Rest ungenutzt zu
    # lassen (Nutzerentscheidung 2026-09-20).
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=1280.0, pv_power_w=1280.0,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
    )
    assert (active, pending) == (False, 1000.0)
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=1280.0, pv_power_w=1280.0,
        was_active=False, pending_since_ts=pending, now_ts=1300.0, min_hold_s=300.0,
    )
    assert (soc, active) == (100, True)


def test_opportunistic_surplus_target_kurzer_ausschlag_verfaellt_ohne_wirkung():
    # Bedingung kurz erfuellt...
    _, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=2000.0, pv_power_w=2000.0,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
    )
    assert (active, pending) == (False, 1000.0)
    # ...dann wieder hinfaellig, bevor die Hold-Zeit um ist -> Timer verfaellt.
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=0.0, pv_power_w=0.0,
        was_active=False, pending_since_ts=pending, now_ts=1100.0, min_hold_s=300.0,
    )
    assert (soc, active, pending) == (13, False, None)


def test_opportunistic_surplus_target_deaktiviert_erst_nach_hold_zeit():
    # Bereits aktiv (target 100), Ueberschuss faellt auf 0/negativ (echtes
    # Ende des Ueberschusses, nicht nur unter die Wallbox-Mindestleistung).
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=0.0, pv_power_w=0.0,
        was_active=True, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
    )
    assert (soc, active) == (100, True)  # noch aktiv, Hold-Zeit laeuft erst
    assert pending == 1000.0
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=0.0, pv_power_w=0.0,
        was_active=True, pending_since_ts=pending, now_ts=1300.0, min_hold_s=300.0,
    )
    assert (soc, active, pending) == (13, False, None)


def test_opportunistic_surplus_target_nur_bei_modus_pv():
    # mode="minpv"/"now" -> nie aktivieren, egal wie viel Ueberschuss da ist
    # (Tagesbedarf selbst noch nicht gedeckt, keine Ueberschuss-Nutzung mehr).
    assert apply_opportunistic_surplus_target(
        mode="minpv", target_soc=50, pv_surplus_w=5000.0, pv_power_w=5000.0,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
    ) == (50, False, None)
    assert apply_opportunistic_surplus_target(
        mode="now", target_soc=50, pv_surplus_w=5000.0, pv_power_w=5000.0,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
    ) == (50, False, None)


def test_opportunistic_surplus_target_bereits_bei_100_bleibt_inaktiv():
    assert apply_opportunistic_surplus_target(
        mode="pv", target_soc=100, pv_surplus_w=5000.0, pv_power_w=5000.0,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
    ) == (100, False, None)


def test_opportunistic_surplus_target_pv_surplus_none_deaktiviert():
    assert apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=None, pv_power_w=2000.0,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
    ) == (13, False, None)


def test_opportunistic_surplus_target_negativer_ueberschuss_deaktiviert():
    assert apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=-50.0, pv_power_w=2000.0,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
    ) == (13, False, None)


def test_opportunistic_surplus_target_nachtrauschen_ohne_echte_pv_deaktiviert():
    # Produktionsvorfall 2026-09-21: pv_surplus_w (= -gridPower) war durch
    # reines Bilanzrauschen (Speicher deckte Hausverbrauch fast exakt) fuer
    # mehrere Minuten leicht positiv (3-13W), obwohl die tatsaechliche PV-
    # Erzeugung nachts exakt 0W war -- darf NICHT aktivieren, auch nicht nach
    # Ablauf der Hold-Zeit.
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=12.0, pv_power_w=0.0,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
    )
    assert (soc, active, pending) == (13, False, None)
    soc, active, pending = apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=12.0, pv_power_w=0.0,
        was_active=False, pending_since_ts=None, now_ts=1400.0, min_hold_s=300.0,
    )
    assert (soc, active, pending) == (13, False, None)


def test_opportunistic_surplus_target_pv_power_none_deaktiviert():
    # Kein evcc-State (noch) verfuegbar -> konservativ nicht aktivieren,
    # trotz positivem pv_surplus_w.
    assert apply_opportunistic_surplus_target(
        mode="pv", target_soc=13, pv_surplus_w=2000.0, pv_power_w=None,
        was_active=False, pending_since_ts=None, now_ts=1000.0, min_hold_s=300.0,
    ) == (13, False, None)


def test_kwh_to_soc_percent_clamped_ueber_100():
    assert kwh_to_soc_percent(kwh=60.0, usable_kwh=45.0) == 100


def test_kwh_to_soc_percent_clamped_unter_0():
    assert kwh_to_soc_percent(kwh=-5.0, usable_kwh=45.0) == 0


def test_kwh_to_soc_percent_usable_kwh_null_gibt_none():
    assert kwh_to_soc_percent(kwh=10.0, usable_kwh=0.0) is None


def test_kwh_to_soc_percent_usable_kwh_negativ_gibt_none():
    assert kwh_to_soc_percent(kwh=10.0, usable_kwh=-5.0) is None


# ----- house_weekday_usage_profile: einfaches Haus-Nutzungsprofil ----------

def test_house_weekday_usage_profile_normale_durchschnittsbildung():
    totals = {"0": 20.0, "1": 30.0}
    counts = {"0": 2, "1": 3}
    result = house_weekday_usage_profile(totals, counts)
    assert result == {0: 10.0, 1: 10.0}


def test_house_weekday_usage_profile_leere_eingabe_gibt_none():
    assert house_weekday_usage_profile({}, {}) is None


def test_house_weekday_usage_profile_none_eingabe_gibt_none():
    assert house_weekday_usage_profile(None, None) is None


def test_house_weekday_usage_profile_unbeobachtete_wochentage_fehlen_statt_null():
    totals = {"0": 20.0}
    counts = {"0": 2}
    result = house_weekday_usage_profile(totals, counts)
    assert result == {0: 10.0}
    assert 1 not in result
    assert 6 not in result


# ----- weekday_profile_from_recent_days / append_recent_weekday_day /
# remove_weekday_day: gleitendes Fenster statt Lebenszeit-Durchschnitt
# (Nutzerwunsch 2026-09-23: "recency-gewichtung ... passt sich schneller an
# geaendertes fahrverhalten an").

def test_weekday_profile_from_recent_days_normale_durchschnittsbildung():
    days = {"0": [{"date": "2026-09-01", "kwh": 10.0}, {"date": "2026-09-08", "kwh": 20.0}]}
    assert weekday_profile_from_recent_days(days) == {0: 15.0}


def test_weekday_profile_from_recent_days_unbeobachtete_wochentage_fehlen():
    days = {"0": [{"date": "2026-09-01", "kwh": 10.0}]}
    result = weekday_profile_from_recent_days(days)
    assert result == {0: 10.0}
    assert 1 not in result


def test_weekday_profile_from_recent_days_leer_oder_none_gibt_none():
    assert weekday_profile_from_recent_days({}) is None
    assert weekday_profile_from_recent_days(None) is None


def test_append_recent_weekday_day_neuer_tag_wird_angehaengt():
    days = {"0": [{"date": "2026-09-01", "kwh": 10.0}]}
    result = append_recent_weekday_day(days, weekday=0, date_iso="2026-09-08", kwh=20.0, window=8)
    assert result["0"] == [{"date": "2026-09-01", "kwh": 10.0}, {"date": "2026-09-08", "kwh": 20.0}]


def test_append_recent_weekday_day_addiert_zu_selbem_datum_statt_zu_duplizieren():
    # Mehrere Buchungen am selben Tag (z.B. mehrere bestaetigte Live-SoC-
    # Abfaelle) muessen sich aufsummieren, nicht den Eintrag ersetzen.
    days = {"0": [{"date": "2026-09-01", "kwh": 3.0}]}
    result = append_recent_weekday_day(days, weekday=0, date_iso="2026-09-01", kwh=2.0, window=8)
    assert result["0"] == [{"date": "2026-09-01", "kwh": 5.0}]


def test_append_recent_weekday_day_kappt_auf_fenstergroesse():
    days = {"0": [{"date": f"2026-08-{d:02d}", "kwh": 1.0} for d in range(1, 9)]}  # 8 Eintraege
    result = append_recent_weekday_day(days, weekday=0, date_iso="2026-09-01", kwh=5.0, window=8)
    assert len(result["0"]) == 8
    assert result["0"][0]["date"] == "2026-08-02"  # aeltester (08-01) rausgefallen
    assert result["0"][-1] == {"date": "2026-09-01", "kwh": 5.0}


def test_append_recent_weekday_day_leere_liste_wird_neu_angelegt():
    result = append_recent_weekday_day({}, weekday=3, date_iso="2026-09-01", kwh=7.0, window=8)
    assert result == {"3": [{"date": "2026-09-01", "kwh": 7.0}]}


def test_append_recent_weekday_day_aendert_andere_wochentage_nicht():
    days = {"1": [{"date": "2026-09-02", "kwh": 4.0}]}
    result = append_recent_weekday_day(days, weekday=0, date_iso="2026-09-01", kwh=1.0, window=8)
    assert result["1"] == [{"date": "2026-09-02", "kwh": 4.0}]


def test_remove_weekday_day_entfernt_passenden_eintrag():
    days = {
        "0": [{"date": "2026-09-01", "kwh": 10.0}, {"date": "2026-09-08", "kwh": 20.0}],
        "1": [{"date": "2026-09-02", "kwh": 5.0}],
    }
    result = remove_weekday_day(days, "2026-09-01")
    assert result["0"] == [{"date": "2026-09-08", "kwh": 20.0}]
    assert result["1"] == [{"date": "2026-09-02", "kwh": 5.0}]


def test_remove_weekday_day_ohne_treffer_unveraendert():
    days = {"0": [{"date": "2026-09-01", "kwh": 10.0}]}
    assert remove_weekday_day(days, "2026-01-01") == days


# ----- weekday_plug_window_profile_from_recent_days / append_recent_
# weekday_plug_window: Steck-Zeitfenster-Beobachtungsfeature (Nutzerwunsch
# 2026-09-23: "wann und wie lange am tag das auto angeschlossen ist",
# bewusst "erstmal nur zur beobachtung").

def test_weekday_plug_window_profile_from_recent_days_normale_durchschnittsbildung():
    days = {"0": [
        {"date": "2026-09-01", "stunden": 8.0, "erster_connect": "18:00", "letzter_disconnect": "07:00"},
        {"date": "2026-09-08", "stunden": 10.0, "erster_connect": "17:00", "letzter_disconnect": "07:30"},
    ]}
    assert weekday_plug_window_profile_from_recent_days(days) == {0: 9.0}


def test_weekday_plug_window_profile_from_recent_days_leer_oder_none_gibt_none():
    assert weekday_plug_window_profile_from_recent_days({}) is None
    assert weekday_plug_window_profile_from_recent_days(None) is None


def test_append_recent_weekday_plug_window_neuer_tag_wird_angehaengt():
    result = append_recent_weekday_plug_window(
        {}, weekday=0, date_iso="2026-09-01", connected_hours=8.5,
        erster_connect="18:15", letzter_disconnect="07:02", window=8,
    )
    assert result["0"] == [{
        "date": "2026-09-01", "stunden": 8.5, "erster_connect": "18:15", "letzter_disconnect": "07:02",
        "erste_abfahrt": None, "abfahrt_unsicher": False, "urlaub": False,
    }]


def test_append_recent_weekday_plug_window_addiert_stunden_zu_selbem_datum():
    # Simuliert einen HA-Neustart mitten am Tag: derselbe Kalendertag wird
    # ein zweites Mal (teilweise) gebucht, statt den ersten Teil zu
    # verlieren.
    days = {"0": [{"date": "2026-09-01", "stunden": 3.0, "erster_connect": "18:00", "letzter_disconnect": None}]}
    result = append_recent_weekday_plug_window(
        days, weekday=0, date_iso="2026-09-01", connected_hours=2.0,
        erster_connect="20:00", letzter_disconnect="23:00", window=8,
    )
    # Fruehere Connect-Zeit bleibt (18:00 < 20:00), Disconnect wird uebernommen.
    assert result["0"] == [{
        "date": "2026-09-01", "stunden": 5.0, "erster_connect": "18:00", "letzter_disconnect": "23:00",
        "erste_abfahrt": None, "abfahrt_unsicher": False, "urlaub": False,
    }]


def test_append_recent_weekday_plug_window_kappt_auf_fenstergroesse():
    days = {"0": [
        {"date": f"2026-08-{d:02d}", "stunden": 1.0, "erster_connect": None, "letzter_disconnect": None}
        for d in range(1, 9)
    ]}
    result = append_recent_weekday_plug_window(
        days, weekday=0, date_iso="2026-09-01", connected_hours=5.0,
        erster_connect=None, letzter_disconnect=None, window=8,
    )
    assert len(result["0"]) == 8
    assert result["0"][0]["date"] == "2026-08-02"  # aeltester (08-01) rausgefallen
    assert result["0"][-1]["date"] == "2026-09-01"


def test_remove_weekday_day_letzter_eintrag_entfernt_ganzen_wochentag():
    days = {"0": [{"date": "2026-09-01", "kwh": 10.0}]}
    result = remove_weekday_day(days, "2026-09-01")
    assert "0" not in result


# ----- vehicle_discharge_update: Live-SoC-Ratchet fuer Gesamt-Netto-Verbrauch --
# Ein Rueckgang wird erst gebucht, wenn ein zweiter, naher Messwert nach
# mindestens confirm_seconds folgt -- Schutz gegen kurzzeitige, stark
# abweichende SoC-Ausreisser (siehe Docstring/Produktionsvorfall).

def test_vehicle_discharge_update_erster_aufruf_initialisiert_ohne_buchung():
    new_ref, kwh, pending, pending_since = vehicle_discharge_update(
        None, 84.0, usable_kwh=50.0, noise_pct=0.5, ts=0.0,
        pending_soc=None, pending_since=None, confirm_seconds=60.0,
    )
    assert new_ref == 84.0
    assert kwh == 0.0
    assert pending is None
    assert pending_since is None


def test_vehicle_discharge_update_einzelner_abfall_bucht_noch_nicht():
    """Ein einzelner, noch unbestaetigter Abfall darf NICHT sofort gebucht
    werden -- genau das war die Luecke, die kurze Sensor-Ausreisser (in der
    Praxis beobachtet: ein SoC-Sprung 68% -> 37% fuer 2 Sekunden) dauerhaft
    als echten Verbrauch einbrannte."""
    new_ref, kwh, pending, pending_since = vehicle_discharge_update(
        84.0, 82.0, usable_kwh=50.0, noise_pct=0.5, ts=100.0,
        pending_soc=None, pending_since=None, confirm_seconds=60.0,
    )
    assert new_ref == 84.0  # Referenz bleibt unveraendert, bis bestaetigt
    assert kwh == 0.0
    assert pending == 82.0
    assert pending_since == 100.0


def test_vehicle_discharge_update_kurzer_ausreisser_erholt_sich_wird_verworfen():
    """Der Sensor faellt kurz auf 82.0 (Kandidat), erholt sich aber im
    naechsten Messwert wieder auf 84.0 -- der Kandidat wird verworfen,
    nichts wird gebucht."""
    ref, kwh1, pending, pending_since = vehicle_discharge_update(
        84.0, 82.0, usable_kwh=50.0, noise_pct=0.5, ts=100.0,
        pending_soc=None, pending_since=None, confirm_seconds=60.0,
    )
    assert kwh1 == 0.0
    ref, kwh2, pending, pending_since = vehicle_discharge_update(
        ref, 84.0, usable_kwh=50.0, noise_pct=0.5, ts=101.0,
        pending_soc=pending, pending_since=pending_since, confirm_seconds=60.0,
    )
    assert ref == 84.0
    assert kwh2 == 0.0
    assert pending is None
    assert pending_since is None


def test_vehicle_discharge_update_bestaetigter_rueckgang_nach_confirm_seconds_bucht_differenz():
    ref, kwh1, pending, pending_since = vehicle_discharge_update(
        84.0, 82.0, usable_kwh=50.0, noise_pct=0.5, ts=0.0,
        pending_soc=None, pending_since=None, confirm_seconds=60.0,
    )
    assert kwh1 == 0.0  # noch nicht bestaetigt
    ref, kwh2, pending, pending_since = vehicle_discharge_update(
        ref, 82.0, usable_kwh=50.0, noise_pct=0.5, ts=60.0,
        pending_soc=pending, pending_since=pending_since, confirm_seconds=60.0,
    )
    assert ref == 82.0
    assert kwh2 == 1.0  # 2% von 50 kWh
    assert pending is None
    assert pending_since is None


def test_vehicle_discharge_update_bestaetigung_vor_confirm_seconds_bucht_noch_nicht():
    ref, kwh1, pending, pending_since = vehicle_discharge_update(
        84.0, 82.0, usable_kwh=50.0, noise_pct=0.5, ts=0.0,
        pending_soc=None, pending_since=None, confirm_seconds=60.0,
    )
    ref, kwh2, pending, pending_since = vehicle_discharge_update(
        ref, 82.0, usable_kwh=50.0, noise_pct=0.5, ts=30.0,
        pending_soc=pending, pending_since=pending_since, confirm_seconds=60.0,
    )
    assert kwh2 == 0.0  # erst 30s vergangen, noch nicht bestaetigt
    assert pending == 82.0
    assert pending_since == 0.0  # Fenster laeuft weiter seit dem ERSTEN Auftreten


def test_vehicle_discharge_update_neuer_abweichender_kandidat_startet_fenster_neu():
    ref, kwh1, pending, pending_since = vehicle_discharge_update(
        84.0, 82.0, usable_kwh=50.0, noise_pct=0.5, ts=0.0,
        pending_soc=None, pending_since=None, confirm_seconds=60.0,
    )
    # Zweiter Messwert weicht selbst deutlich vom ERSTEN Kandidaten ab
    # (kein Ausreisser-Rueckkehr zur Norm, sondern ein weiterer, anderer
    # Rueckgang) -- das Bestaetigungsfenster startet fuer DIESEN neuen
    # Kandidaten neu.
    ref, kwh2, pending, pending_since = vehicle_discharge_update(
        ref, 79.0, usable_kwh=50.0, noise_pct=0.5, ts=1.0,
        pending_soc=pending, pending_since=pending_since, confirm_seconds=60.0,
    )
    assert kwh2 == 0.0
    assert pending == 79.0
    assert pending_since == 1.0


def test_vehicle_discharge_update_bestaetigter_anstieg_hebt_referenz_ohne_buchung():
    new_ref, kwh, pending, pending_since = vehicle_discharge_update(
        82.0, 90.0, usable_kwh=50.0, noise_pct=0.5, ts=0.0,
        pending_soc=None, pending_since=None, confirm_seconds=60.0,
    )
    assert new_ref == 90.0
    assert kwh == 0.0
    assert pending is None
    assert pending_since is None


def test_vehicle_discharge_update_anstieg_verwirft_laufenden_pending_abfall():
    ref, kwh1, pending, pending_since = vehicle_discharge_update(
        84.0, 82.0, usable_kwh=50.0, noise_pct=0.5, ts=0.0,
        pending_soc=None, pending_since=None, confirm_seconds=60.0,
    )
    assert pending == 82.0
    ref, kwh2, pending, pending_since = vehicle_discharge_update(
        ref, 90.0, usable_kwh=50.0, noise_pct=0.5, ts=1.0,
        pending_soc=pending, pending_since=pending_since, confirm_seconds=60.0,
    )
    assert ref == 90.0
    assert kwh2 == 0.0
    assert pending is None
    assert pending_since is None


def test_vehicle_discharge_update_innerhalb_rauschtoleranz_bleibt_referenz_unveraendert():
    new_ref, kwh, pending, pending_since = vehicle_discharge_update(
        84.0, 83.7, usable_kwh=50.0, noise_pct=0.5, ts=0.0,
        pending_soc=None, pending_since=None, confirm_seconds=60.0,
    )
    assert new_ref == 84.0
    assert kwh == 0.0
    assert pending is None


def test_vehicle_discharge_update_kleine_schritte_summieren_sich_ueber_rauschschwelle():
    """Mehrere Schritte je innerhalb der Rauschtoleranz duerfen sich NICHT
    gegenseitig 'verlieren' -- die Referenz bleibt beim urspruenglichen
    Hochpunkt stehen, bis die kumulierte Differenz noise_pct uebersteigt
    UND der resultierende Rueckgang ueber confirm_seconds bestaetigt ist."""
    ref, kwh1, pending, pending_since = vehicle_discharge_update(
        84.0, 83.7, usable_kwh=50.0, noise_pct=0.5, ts=0.0,
        pending_soc=None, pending_since=None, confirm_seconds=60.0,
    )
    assert kwh1 == 0.0
    assert pending is None  # noch innerhalb Toleranz zu 84.0
    ref, kwh2, pending, pending_since = vehicle_discharge_update(
        ref, 83.6, usable_kwh=50.0, noise_pct=0.5, ts=10.0,
        pending_soc=pending, pending_since=pending_since, confirm_seconds=60.0,
    )
    assert kwh2 == 0.0
    assert ref == 84.0  # weiterhin unveraendert, da 83.6 noch innerhalb 84 - 0.5
    ref, kwh3, pending, pending_since = vehicle_discharge_update(
        ref, 83.4, usable_kwh=50.0, noise_pct=0.5, ts=20.0,
        pending_soc=pending, pending_since=pending_since, confirm_seconds=60.0,
    )
    assert kwh3 == 0.0  # noch nicht bestaetigt
    assert pending == 83.4
    ref, kwh4, pending, pending_since = vehicle_discharge_update(
        ref, 83.4, usable_kwh=50.0, noise_pct=0.5, ts=90.0,
        pending_soc=pending, pending_since=pending_since, confirm_seconds=60.0,
    )
    assert ref == 83.4
    assert kwh4 == round(0.6 / 100.0 * 50.0, 4)  # volle 0,6% seit der alten Referenz 84.0


def test_vehicle_discharge_update_genau_an_der_rauschschwelle_bucht_nicht():
    new_ref, kwh, pending, pending_since = vehicle_discharge_update(
        84.0, 83.5, usable_kwh=50.0, noise_pct=0.5, ts=0.0,
        pending_soc=None, pending_since=None, confirm_seconds=60.0,
    )
    assert new_ref == 84.0
    assert kwh == 0.0


# ----- clamp_weekday_contribution: automatische Ausreisser-Daempfung ------

def test_clamp_weekday_contribution_ohne_schnitt_kein_clamping():
    assert clamp_weekday_contribution("exact", 100.0, None, factor=3.0, kwh_per_100km=None) == 100.0


def test_clamp_weekday_contribution_schnitt_null_kein_clamping():
    assert clamp_weekday_contribution("exact", 100.0, 0.0, factor=3.0, kwh_per_100km=None) == 100.0


def test_clamp_weekday_contribution_exact_unter_schwelle_unveraendert():
    result = clamp_weekday_contribution("exact", 20.0, avg_kwh_for_weekday=10.0, factor=3.0, kwh_per_100km=None)
    assert result == 20.0


def test_clamp_weekday_contribution_exact_genau_an_schwelle_kein_clamping():
    result = clamp_weekday_contribution("exact", 30.0, avg_kwh_for_weekday=10.0, factor=3.0, kwh_per_100km=None)
    assert result == 30.0


def test_clamp_weekday_contribution_exact_ueber_schwelle_wird_gekappt():
    result = clamp_weekday_contribution("exact", 60.0, avg_kwh_for_weekday=10.0, factor=3.0, kwh_per_100km=None)
    assert result == 30.0  # 3x10 kWh Schwelle


def test_clamp_weekday_contribution_est_km_unter_schwelle_unveraendert():
    # 50 km * 20 kWh/100km = 10 kWh Aequivalent, Schwelle 3*10=30 kWh -> kein Clamp
    result = clamp_weekday_contribution("est_km", 50.0, avg_kwh_for_weekday=10.0, factor=3.0, kwh_per_100km=20.0)
    assert result == 50.0


def test_clamp_weekday_contribution_est_km_ueber_schwelle_proportional_gekappt():
    # 200 km * 20 kWh/100km = 40 kWh Aequivalent, Schwelle 3*10=30 kWh -> Faktor 30/40=0.75
    result = clamp_weekday_contribution("est_km", 200.0, avg_kwh_for_weekday=10.0, factor=3.0, kwh_per_100km=20.0)
    assert result == 150.0  # 200 * 0.75, Ergebnis bleibt in km, nicht kWh


def test_clamp_weekday_contribution_est_km_ohne_kwh_per_100km_kein_clamping():
    result = clamp_weekday_contribution("est_km", 500.0, avg_kwh_for_weekday=10.0, factor=3.0, kwh_per_100km=None)
    assert result == 500.0


# ----- charge_cost: Fremdladungs-Gesamtkosten inkl. Start-/Blockiergebuehr --

def test_charge_cost_ohne_gebuehr():
    assert charge_cost(kwh=20.0, price_kwh=0.5) == 10.0


def test_charge_cost_mit_gebuehr():
    assert charge_cost(kwh=20.0, price_kwh=0.5, start_fee=1.5) == 11.5


def test_charge_cost_rundet_auf_zwei_nachkommastellen():
    assert charge_cost(kwh=10.333, price_kwh=0.333, start_fee=0.001) == 3.44


def test_charge_cost_mit_blockiergebuehr():
    assert charge_cost(kwh=20.0, price_kwh=0.5, block_fee=5.0) == 15.0


def test_charge_cost_mit_start_und_blockiergebuehr():
    assert charge_cost(kwh=20.0, price_kwh=0.5, start_fee=1.5, block_fee=5.0) == 16.5


def test_charge_cost_mit_zeitgebuehr():
    assert charge_cost(kwh=20.0, price_kwh=0.5, time_fee=3.0) == 13.0


def test_charge_cost_mit_allen_drei_gebuehren():
    assert charge_cost(kwh=20.0, price_kwh=0.5, start_fee=1.5, block_fee=5.0, time_fee=3.0) == 19.5


# ----- Hilfsfunktion fuer Fahrtenbuch-Eintraege (rolling_km_per_day) -----------

def _fahrt(start_ts, km, verbrauch_kwh=None):
    rec = {"start_ts": start_ts, "km": km}
    if verbrauch_kwh is not None:
        rec["verbrauch_kwh"] = verbrauch_kwh
    return rec


# ----- rolling_km_per_day: rollierendes Fahrtempo fuer leasing_status() -----

def test_rolling_km_per_day_durchgerechnetes_beispiel():
    now = 30 * 86400.0
    fahrten = [
        {"start_ts": now - 5 * 86400, "km": 100.0},
        {"start_ts": now - 10 * 86400, "km": 50.0},
    ]
    assert rolling_km_per_day(fahrten, now_ts=now, window_days=30) == round(150.0 / 30, 2)


def test_rolling_km_per_day_fahrten_ausserhalb_des_fensters_zaehlen_nicht():
    now = 30 * 86400.0
    fahrten = [
        {"start_ts": now - 5 * 86400, "km": 100.0},
        {"start_ts": now - 40 * 86400, "km": 1000.0},  # ausserhalb des 30-Tage-Fensters
    ]
    assert rolling_km_per_day(fahrten, now_ts=now, window_days=30) == round(100.0 / 30, 2)


def test_rolling_km_per_day_ohne_fahrten_im_fenster_liefert_none():
    assert rolling_km_per_day([], now_ts=1_000_000.0, window_days=30) is None


def test_rolling_km_per_day_ignoriert_fehlende_felder():
    fahrten = [{"start_ts": None, "km": 100.0}, {"start_ts": 1000.0, "km": None}]
    assert rolling_km_per_day(fahrten, now_ts=1_000_000.0, window_days=30) is None


# ----- update_period_baseline: Perioden-Baselines + "prev" bei Rollover ----

def test_update_period_baseline_erster_aufruf_setzt_baseline_ohne_prev():
    # Frische Installation / erste Periode ueberhaupt -- Baseline wird
    # gesetzt, aber "prev" fehlt bewusst (kein Fantasiewert).
    result = update_period_baseline({}, {"month": "2026-08"}, 100.0, "kwh")
    assert result == {"month": {"key": "2026-08", "kwh": 100.0}}
    assert "prev" not in result["month"]


def test_update_period_baseline_gleicher_schluessel_bleibt_unveraendert():
    # Kein Rollover (Schluessel unveraendert) -- die Baseline bleibt exakt
    # wie sie war, "kWh in der Periode" wird vom Aufrufer weiterhin ueber
    # aktueller Gesamtstand minus dieser Baseline gebildet.
    periods = {"month": {"key": "2026-08", "kwh": 100.0}}
    result = update_period_baseline(periods, {"month": "2026-08"}, 142.0, "kwh")
    assert result == {"month": {"key": "2026-08", "kwh": 100.0}}


def test_update_period_baseline_rollover_setzt_neue_baseline_und_prev():
    # Echter Rollover (Monatswechsel): neue Baseline = aktueller Stand,
    # "prev" = aktueller Stand minus ALTE Baseline (der Verbrauch der
    # gerade abgeschlossenen Periode).
    periods = {"month": {"key": "2026-08", "kwh": 100.0}}
    result = update_period_baseline(periods, {"month": "2026-09"}, 142.0, "kwh")
    assert result == {"month": {"key": "2026-09", "kwh": 142.0, "prev": 42.0}}


def test_update_period_baseline_mehrere_perioden_unabhaengig():
    # Tag rollt ueber, Monat nicht -- nur der Tag-Eintrag aendert sich.
    periods = {
        "day": {"key": "2026-08-17", "kwh": 90.0},
        "month": {"key": "2026-08", "kwh": 100.0},
    }
    result = update_period_baseline(periods, {"day": "2026-08-18", "month": "2026-08"}, 142.0, "kwh")
    assert result["day"] == {"key": "2026-08-18", "kwh": 142.0, "prev": 52.0}
    assert result["month"] == {"key": "2026-08", "kwh": 100.0}


def test_update_period_baseline_zwei_rollover_hintereinander_nutzen_jeweils_aktuelle_baseline():
    # Zweiter Rollover muss gegen die Baseline des ERSTEN Rollovers rechnen,
    # nicht gegen die urspruengliche -- sonst waere "prev" nach mehreren
    # Rollovers falsch.
    periods = {"day": {"key": "2026-08-16", "kwh": 50.0}}
    after_first = update_period_baseline(periods, {"day": "2026-08-17"}, 90.0, "kwh")
    assert after_first["day"] == {"key": "2026-08-17", "kwh": 90.0, "prev": 40.0}
    after_second = update_period_baseline(after_first, {"day": "2026-08-18"}, 142.0, "kwh")
    assert after_second["day"] == {"key": "2026-08-18", "kwh": 142.0, "prev": 52.0}


def test_update_period_baseline_feldname_ist_parametrisierbar():
    # cost_periods nutzt "cost", kwh_periods nutzt "kwh" -- derselbe
    # Mechanismus, unterschiedlicher, vom Aufrufer bestimmter Feldname.
    periods = {"month": {"key": "2026-08", "cost": 20.0}}
    result = update_period_baseline(periods, {"month": "2026-09"}, 35.0, "cost")
    assert result == {"month": {"key": "2026-09", "cost": 35.0, "prev": 15.0}}


def test_update_period_baseline_ist_eine_reine_funktion():
    # Das uebergebene dict wird nicht mutiert -- der Aufrufer entscheidet
    # ueber Zuweisung/Persistierung des Rueckgabewerts.
    periods = {"month": {"key": "2026-08", "kwh": 100.0}}
    update_period_baseline(periods, {"month": "2026-09"}, 142.0, "kwh")
    assert periods == {"month": {"key": "2026-08", "kwh": 100.0}}


# ----- calculate_range_km: Restreichweite aus SoC und Realverbrauch --------

def test_calculate_range_km_durchgerechnetes_beispiel():
    # 60% von 50 kWh = 30 kWh Akku, bei 15 kWh/100km -> 200 km.
    assert calculate_range_km(soc_pct=60.0, usable_kwh=50.0, consumption_kwh_per_100km=15.0) == 200.0


@pytest.mark.parametrize("soc_pct,consumption", [
    (None, 15.0),
    (60.0, None),
    (60.0, 0.0),
    (60.0, -5.0),
])
def test_calculate_range_km_fehlende_oder_unplausible_eingabe_liefert_none(soc_pct, consumption):
    assert calculate_range_km(soc_pct=soc_pct, usable_kwh=50.0, consumption_kwh_per_100km=consumption) is None


# ----- range_km_to_soc_percent: Kehrfunktion zu calculate_range_km ----------

def test_range_km_to_soc_percent_kehrt_calculate_range_km_um():
    # 200 km bei 15 kWh/100km -> 30 kWh -> bei 50 kWh nutzbar = 60%.
    assert range_km_to_soc_percent(target_range_km=200.0, usable_kwh=50.0, consumption_kwh_per_100km=15.0) == 60


def test_range_km_to_soc_percent_klemmt_ueber_100():
    # 500 km waeren 75 kWh -- mehr als die 50 kWh nutzbare Kapazitaet gibt her.
    assert range_km_to_soc_percent(target_range_km=500.0, usable_kwh=50.0, consumption_kwh_per_100km=15.0) == 100


@pytest.mark.parametrize("consumption,usable_kwh", [
    (None, 50.0),
    (0.0, 50.0),
    (-5.0, 50.0),
    (15.0, 0.0),
    (15.0, -5.0),
])
def test_range_km_to_soc_percent_fehlende_oder_unplausible_eingabe_liefert_none(consumption, usable_kwh):
    assert range_km_to_soc_percent(
        target_range_km=100.0, usable_kwh=usable_kwh, consumption_kwh_per_100km=consumption
    ) is None


# ----- max_achievable_target_soc: Erreichbarkeits-Plausibilitaetspruefung --

def test_max_achievable_target_soc_durchgerechnetes_beispiel():
    # 20 kWh verfuegbar + 3 Stunden bei 7 kW Ladeleistung = 41 kWh, bei
    # 50 kWh nutzbar -> 82%.
    assert max_achievable_target_soc(
        available_kwh=20.0, usable_kwh=50.0, max_charge_power_kw=7.0, hours_available=3.0
    ) == 82


def test_max_achievable_target_soc_klemmt_auf_100():
    assert max_achievable_target_soc(
        available_kwh=45.0, usable_kwh=50.0, max_charge_power_kw=11.0, hours_available=5.0
    ) == 100


def test_max_achievable_target_soc_negative_stunden_wie_null_behandelt():
    # Zielzeit in der Vergangenheit -- nur der Status quo ist "erreichbar".
    assert max_achievable_target_soc(
        available_kwh=25.0, usable_kwh=50.0, max_charge_power_kw=7.0, hours_available=-2.0
    ) == 50


def test_max_achievable_target_soc_usable_kwh_null_gibt_none():
    assert max_achievable_target_soc(
        available_kwh=20.0, usable_kwh=0.0, max_charge_power_kw=7.0, hours_available=3.0
    ) is None


# ----- is_plausible_trip_consumption: Ausreisser aus SoC-Delta erkennen ----

def test_is_plausible_trip_consumption_normaler_verbrauch_ist_plausibel():
    # 15.6 kWh auf 84.3 km = 18.5 kWh/100km -- typischer EV-Verbrauch.
    assert is_plausible_trip_consumption(15.6, 84.3) is True


def test_is_plausible_trip_consumption_eingefrorener_soc_ist_unplausibel():
    # Beobachteter Fall: 147.1 km, aber wegen WiCAN-Ausfall nur 5.5 kWh
    # (statt real ~29 kWh) aus dem SoC-Delta geschaetzt.
    assert is_plausible_trip_consumption(5.5, 147.1) is False


def test_is_plausible_trip_consumption_zu_hoher_verbrauch_ist_unplausibel():
    assert is_plausible_trip_consumption(50.0, 50.0) is False  # 100 kWh/100km


@pytest.mark.parametrize("kwh,km", [(None, 50.0), (10.0, None), (10.0, 0.0), (10.0, -5.0)])
def test_is_plausible_trip_consumption_ohne_pruefbare_daten_liefert_true(kwh, km):
    assert is_plausible_trip_consumption(kwh, km) is True


def test_is_plausible_trip_consumption_kurze_strecke_wird_nicht_geprueft():
    # 1km/1% SoC-Delta ergibt rechnerisch 50 kWh/100km -- reines Artefakt der
    # Ganzprozent-Quantisierung, kein Sensorproblem. Unter min_km ausgenommen.
    assert is_plausible_trip_consumption(0.5, 1.0) is True
    assert is_plausible_trip_consumption(0.1, 4.9) is True
    assert is_plausible_trip_consumption(0.1, 5.0) is False


def test_is_plausible_trip_consumption_grenzwerte_inklusiv():
    assert is_plausible_trip_consumption(8.0, 100.0, 8.0, 40.0) is True
    assert is_plausible_trip_consumption(40.0, 100.0, 8.0, 40.0) is True
    assert is_plausible_trip_consumption(7.99, 100.0, 8.0, 40.0) is False


# ----- trip_end_soc_correction: nachtraegliche Fahrtende-Korrektur --------
# Schwelle (max_delta) und Fenster (window_s) wie in const.py kalibriert:
# 1.5 Prozentpunkte, 24h (seit 1.1.3-beta.5: 45 min) -- siehe dortigen Kommentar fuer die Herleitung
# aus echten Produktionsdaten (Groesse, nicht Dauer, unterscheidet
# Nachzuegler von echten Ereignissen).

def test_trip_end_soc_correction_kleiner_rueckgang_wird_uebernommen():
    corrected = trip_end_soc_correction(
        last_trip_end_ts=1000.0, last_trip_soc_end=29.0, new_soc=28.0,
        ts=1000.0 + 3600.0, max_delta=1.5, window_s=86400.0,
    )
    assert corrected == 28.0


def test_trip_end_soc_correction_funktioniert_auch_nach_vielen_stunden():
    """Kernverhalten: die Dauer allein schliesst eine Korrektur nicht aus,
    solange sie innerhalb des Fensters bleibt -- 20 Stunden sind in der
    Praxis genauso haeufig wie 20 Minuten (siehe const.py-Diagnose)."""
    corrected = trip_end_soc_correction(
        last_trip_end_ts=0.0, last_trip_soc_end=29.0, new_soc=28.0,
        ts=20 * 3600.0, max_delta=1.5, window_s=86400.0,
    )
    assert corrected == 28.0


def test_trip_end_soc_correction_zu_grosser_ruckgang_bleibt_unangetastet():
    """Groesse, nicht Dauer, ist die Sicherheitsgrenze -- ein grosser
    Ruckgang wird selbst kurz nach Fahrtende NICHT uebernommen (z.B. ein
    SoC-Glitch oder eine unerkannte zweite Fahrt)."""
    corrected = trip_end_soc_correction(
        last_trip_end_ts=1000.0, last_trip_soc_end=29.0, new_soc=5.0,
        ts=1000.0 + 60.0, max_delta=1.5, window_s=86400.0,
    )
    assert corrected is None


def test_trip_end_soc_correction_genau_an_der_schwelle_wird_uebernommen():
    corrected = trip_end_soc_correction(
        last_trip_end_ts=1000.0, last_trip_soc_end=29.0, new_soc=27.5,
        ts=1000.0 + 60.0, max_delta=1.5, window_s=86400.0,
    )
    assert corrected == 27.5


def test_trip_end_soc_correction_knapp_ueber_der_schwelle_bleibt_unangetastet():
    corrected = trip_end_soc_correction(
        last_trip_end_ts=1000.0, last_trip_soc_end=29.0, new_soc=27.4,
        ts=1000.0 + 60.0, max_delta=1.5, window_s=86400.0,
    )
    assert corrected is None


def test_trip_end_soc_correction_anstieg_wird_ignoriert():
    """Ein Anstieg ist Ladung, ein eigenstaendiges Ereignis -- keine
    Fahrtende-Korrektur."""
    corrected = trip_end_soc_correction(
        last_trip_end_ts=1000.0, last_trip_soc_end=29.0, new_soc=30.0,
        ts=1000.0 + 60.0, max_delta=1.5, window_s=86400.0,
    )
    assert corrected is None


def test_trip_end_soc_correction_ausserhalb_des_fensters_bleibt_unangetastet():
    corrected = trip_end_soc_correction(
        last_trip_end_ts=0.0, last_trip_soc_end=29.0, new_soc=28.5,
        ts=86400.0 + 1.0, max_delta=1.5, window_s=86400.0,
    )
    assert corrected is None


def test_trip_end_soc_correction_ohne_vorherige_fahrt_gibt_none():
    assert trip_end_soc_correction(None, None, 28.0, 1000.0, 1.5, 86400.0) is None
    assert trip_end_soc_correction(1000.0, None, 28.0, 1060.0, 1.5, 86400.0) is None


# ----- battery_capacity_samples / home_capacity_sample /                  --
# ----- estimate_battery_capacity_kwh ----------------------------------------

def test_battery_capacity_samples_filtert_kleine_huebe_und_fehlende_felder_raus():
    history = [
        {"kwh": 22.33, "delta_soc": 38.0, "erfasst_ts": 100},   # 58.76 kWh -> zaehlt
        {"kwh": 1.0, "delta_soc": 2.0, "erfasst_ts": 200},       # zu kleiner Hub -> raus
        {"kwh": 25.65, "delta_soc": -45.0, "erfasst_ts": 300},   # negativer delta_soc, |45| zaehlt
        {"kwh": None, "delta_soc": 30.0, "erfasst_ts": 400},     # kein kwh -> raus
        {"kwh": 10.0, "delta_soc": None, "erfasst_ts": 500},     # kein delta_soc -> raus
        {"kwh": 10.0, "delta_soc": 30.0},                        # kein erfasst_ts -> raus
    ]
    samples = battery_capacity_samples(history, min_soc_delta=20.0)
    assert samples == [
        {"value": 58.76, "ts": 100},
        {"value": 57.0, "ts": 300},
    ]


# ----- home_capacity_sample --------------------------------------------------

def test_home_capacity_sample_durchgerechnetes_beispiel():
    # 20 kWh Wallbox-Delta * 0.9 Wirkungsgrad = 18 kWh Batterie; 30% SoC-Hub
    # -> 18 / 0.3 = 60 kWh implizite Kapazitaet.
    assert home_capacity_sample(
        anchor_soc=30.0, anchor_wallbox_kwh=100.0,
        soc=60.0, wallbox_kwh=120.0,
        efficiency=0.9, min_soc_delta=20.0,
    ) == 60.0


def test_home_capacity_sample_zu_kleiner_hub_liefert_none():
    assert home_capacity_sample(
        anchor_soc=60.0, anchor_wallbox_kwh=100.0,
        soc=65.0, wallbox_kwh=103.0,
        efficiency=0.9, min_soc_delta=20.0,
    ) is None


@pytest.mark.parametrize("anchor_soc,anchor_kwh,soc,kwh,eff", [
    (None, 100.0, 60.0, 120.0, 0.9),
    (30.0, None, 60.0, 120.0, 0.9),
    (30.0, 100.0, None, 120.0, 0.9),
    (30.0, 100.0, 60.0, None, 0.9),
    (30.0, 100.0, 60.0, 120.0, None),
    (30.0, 100.0, 60.0, 120.0, 0.0),
])
def test_home_capacity_sample_fehlende_werte_liefert_none(anchor_soc, anchor_kwh, soc, kwh, eff):
    assert home_capacity_sample(anchor_soc, anchor_kwh, soc, kwh, eff, min_soc_delta=20.0) is None


def test_home_capacity_sample_wallbox_ohne_zuwachs_liefert_none():
    # z.B. Session sofort wieder abgebrochen, keine Energie geflossen.
    assert home_capacity_sample(
        anchor_soc=30.0, anchor_wallbox_kwh=100.0,
        soc=60.0, wallbox_kwh=100.0,
        efficiency=0.9, min_soc_delta=20.0,
    ) is None


# ----- estimate_battery_capacity_kwh -----------------------------------------

def test_estimate_battery_capacity_kwh_sortiert_gemischte_quellen_nach_ts():
    # Absichtlich NICHT vorsortiert -- muss selbst nach ts absteigend
    # sortieren, unabhaengig davon, aus welcher Quelle (Fremd-/Heimladung)
    # ein Sample stammt.
    samples = [
        {"value": 40.0, "ts": 100},   # alt, Ausreisser
        {"value": 60.0, "ts": 400},   # neueste
        {"value": 58.0, "ts": 300},
        {"value": 56.0, "ts": 200},
    ]
    assert estimate_battery_capacity_kwh(samples, max_samples=3, min_samples=2) == 58.0


def test_estimate_battery_capacity_kwh_unter_min_samples_liefert_none():
    assert estimate_battery_capacity_kwh([{"value": 55.0, "ts": 1}], max_samples=5, min_samples=2) is None


def test_estimate_battery_capacity_kwh_leere_liste_liefert_none():
    assert estimate_battery_capacity_kwh([], max_samples=5, min_samples=2) is None


# ----- temperature_bucket / consumption_by_temp_bucket ----------------------

@pytest.mark.parametrize("temp,expected", [
    (-5.0, "<0°C"),
    (0.0, "0-10°C"),
    (5.0, "0-10°C"),
    (10.0, "10-20°C"),
    (15.0, "10-20°C"),
    (20.0, ">20°C"),
    (25.0, ">20°C"),
])
def test_temperature_bucket_zuordnung(temp, expected):
    assert temperature_bucket(temp, boundaries=(0.0, 10.0, 20.0)) == expected


def test_temperature_bucket_ohne_temperatur_liefert_none():
    assert temperature_bucket(None) is None


def test_consumption_by_temp_bucket_gruppiert_und_summiert():
    fahrten = [
        {"verbrauch_kwh": 3.0, "km": 20.0, "temp_start": -5.0},   # 15.0 kWh/100km, <0°C
        {"verbrauch_kwh": 4.0, "km": 20.0, "temp_start": -2.0},   # 20.0 kWh/100km, <0°C
        {"verbrauch_kwh": 3.5, "km": 20.0, "temp_start": -1.0},   # 17.5 kWh/100km, <0°C
        {"verbrauch_kwh": 2.0, "km": 20.0, "temp_start": 15.0},   # 10.0 kWh/100km, nur 1x -> raus
    ]
    result = consumption_by_temp_bucket(fahrten, boundaries=(0.0, 10.0, 20.0), min_samples=3)
    # Summe kWh / Summe km je Band (10.5 / 60 * 100), NICHT Mittelwert der
    # Einzelverhaeltnisse -- bei identischen km je Fahrt hier zufaellig
    # dasselbe Ergebnis, siehe naechster Test fuer den Unterschied.
    assert result == {"<0°C": 17.5}


def test_consumption_by_temp_bucket_gewichtet_nach_strecke_statt_gleich():
    """Kernverhalten der Summe/Summe-Umstellung: eine kurze, durch SoC-
    Quantisierung stark verrauschte Fahrt darf eine lange, praezise Fahrt
    nicht im selben Mass verzerren wie ein reiner Mittelwert der
    Einzelverhaeltnisse es taete."""
    fahrten = [
        {"verbrauch_kwh": 0.5, "km": 1.0, "temp_start": -5.0},     # 50 kWh/100km (Rauschen, kurze Fahrt)
        {"verbrauch_kwh": 15.0, "km": 100.0, "temp_start": -3.0},  # 15 kWh/100km (lange, praezise Fahrt)
        {"verbrauch_kwh": 15.5, "km": 100.0, "temp_start": -2.0},  # 15.5 kWh/100km
    ]
    result = consumption_by_temp_bucket(fahrten, boundaries=(0.0, 10.0, 20.0), min_samples=3)
    summe_summe = round((0.5 + 15.0 + 15.5) / (1.0 + 100.0 + 100.0) * 100.0, 2)
    mittelwert_verhaeltnisse = round((50.0 + 15.0 + 15.5) / 3, 2)
    assert result == {"<0°C": summe_summe}
    assert result["<0°C"] != mittelwert_verhaeltnisse  # deutlich weniger von der kurzen Fahrt verzerrt


def test_consumption_by_temp_bucket_ohne_pruefbare_daten_ausgeschlossen():
    fahrten = [
        {"verbrauch_kwh": None, "km": 20.0, "temp_start": 5.0},
        {"verbrauch_kwh": 3.0, "km": None, "temp_start": 5.0},
        {"verbrauch_kwh": 3.0, "km": 20.0, "temp_start": None},
    ]
    assert consumption_by_temp_bucket(fahrten, min_samples=1) == {}


def test_temp_bucket_contribution_entspricht_voller_liste_berechnung():
    rec = {"verbrauch_kwh": 3.0, "km": 20.0, "temp_start": -5.0}
    assert temp_bucket_contribution(rec) == ("<0°C", 3.0, 20.0)


def test_temp_bucket_contribution_ohne_pruefbare_daten_liefert_none():
    assert temp_bucket_contribution({"verbrauch_kwh": None, "km": 20.0, "temp_start": 5.0}) is None
    assert temp_bucket_contribution({"verbrauch_kwh": 3.0, "km": None, "temp_start": 5.0}) is None
    assert temp_bucket_contribution({"verbrauch_kwh": 3.0, "km": 20.0, "temp_start": None}) is None


def test_consumption_by_temp_bucket_from_totals_entspricht_voller_liste():
    # Dieselben drei Fahrten wie test_consumption_by_temp_bucket_gruppiert_und_summiert(),
    # aber als laufend gepflegte Summe/Anzahl je Band (siehe
    # coordinator.py::_apply_trip_baselines()) statt als volle Liste.
    totals = {"<0°C": {"sum_kwh": 3.0 + 4.0 + 3.5, "sum_km": 60.0, "count": 3}}
    result = consumption_by_temp_bucket_from_totals(totals, min_samples=3)
    assert result == {"<0°C": 17.5}


def test_consumption_by_temp_bucket_from_totals_unter_min_samples_ausgeschlossen():
    totals = {"<0°C": {"sum_kwh": 15.0, "sum_km": 100.0, "count": 2}}
    assert consumption_by_temp_bucket_from_totals(totals, min_samples=3) == {}


# ----- trip_consumption_contribution()/trip_avg_consumption_kwh_from_totals():
# Baseline-Variante von coordinator._trip_avg_consumption_kwh().

def test_trip_consumption_contribution_exakter_verbrauch():
    assert trip_consumption_contribution({"verbrauch_kwh": 12.0}) == ("exact", 12.0)


def test_trip_consumption_contribution_aus_delta_soc():
    # -40% SoC -> Bruchteil 0.4 (die nutzbare Kapazitaet wird ERST beim
    # Lesen angewendet, siehe trip_avg_consumption_kwh_from_totals()).
    kind, value = trip_consumption_contribution({"delta_soc": -40.0})
    assert kind == "delta_soc"
    assert value == pytest.approx(0.4)


def test_trip_consumption_contribution_ohne_beides_liefert_none():
    assert trip_consumption_contribution({}) is None


def test_trip_avg_consumption_kwh_from_totals_mischung_exakt_und_geschaetzt():
    # Ein Eintrag mit exaktem Verbrauch (12 kWh) + einer nur mit delta_soc
    # (Bruchteil 0.4, bei 45 kWh nutzbarer Kapazitaet -> 18 kWh) -> Schnitt
    # (12+18)/2 = 15.0, identisch zur alten Live-Berechnung mit denselben
    # zwei Fahrten.
    result = trip_avg_consumption_kwh_from_totals(
        exact_sum_kwh=12.0, exact_count=1, deltasoc_sum_frac=0.4, deltasoc_count=1, usable_kwh=45.0,
    )
    assert result == 15.0


def test_trip_avg_consumption_kwh_from_totals_ohne_eintraege_liefert_none():
    assert trip_avg_consumption_kwh_from_totals(0.0, 0, 0.0, 0, 45.0) is None


# ----- equivalent_full_cycles ------------------------------------------------

def test_equivalent_full_cycles_ein_voller_zyklus():
    # 0->100 laden, 100->0 fahren: zusammen 200 Prozentpunkte -> 1 Zyklus.
    fahrten = [{"delta_soc": -100.0}]
    history = [{"delta_soc": 100.0}]
    assert equivalent_full_cycles(fahrten, history) == 1.0


def test_equivalent_full_cycles_summiert_mehrere_teilzyklen():
    fahrten = [{"delta_soc": -30.0}, {"delta_soc": -20.0}]  # 50 Prozentpunkte Entladung
    history = [{"delta_soc": 40.0}, {"delta_soc": 10.0}]     # 50 Prozentpunkte Ladung
    assert equivalent_full_cycles(fahrten, history) == 0.5


def test_equivalent_full_cycles_negative_ladung_wird_geklemmt():
    # Rekuperation waehrend einer Fremdladung (kaum real, aber ein negativer
    # delta_soc auf der Lade-Seite darf die Zyklen nicht senken).
    fahrten = [{"delta_soc": -10.0}]
    history = [{"delta_soc": -5.0}]
    assert equivalent_full_cycles(fahrten, history) == 0.05  # nur die 10 der Entladung zaehlen


def test_equivalent_full_cycles_ignoriert_fehlende_delta_soc():
    fahrten = [{"delta_soc": -10.0}, {"delta_soc": None}, {"km": 5.0}]
    history = [{"delta_soc": 10.0}, {"delta_soc": None}]
    assert equivalent_full_cycles(fahrten, history) == 0.1


def test_equivalent_full_cycles_leere_listen_liefert_null():
    assert equivalent_full_cycles([], []) == 0.0


def test_equivalent_full_cycles_beruecksichtigt_heimladungen():
    fahrten = [{"delta_soc": -100.0}]
    history = []
    # Alle 100 Prozentpunkte Ladung kommen aus Heim-Sessions statt Fremdladungen.
    assert equivalent_full_cycles(fahrten, history, home_charge_pct_total=100.0) == 1.0


def test_equivalent_full_cycles_negativer_heimladungs_gesamtwert_wird_geklemmt():
    fahrten = [{"delta_soc": -10.0}]
    history = []
    assert equivalent_full_cycles(fahrten, history, home_charge_pct_total=-5.0) == 0.05


def test_trip_discharge_pct_und_charge_pct_of_history_entry():
    assert trip_discharge_pct({"delta_soc": -30.0}) == 30.0
    assert trip_discharge_pct({}) == 0.0
    assert charge_pct_of_history_entry({"delta_soc": 40.0}) == 40.0
    assert charge_pct_of_history_entry({"delta_soc": -10.0}) == 0.0  # geklemmt
    assert charge_pct_of_history_entry({}) == 0.0


def test_equivalent_full_cycles_from_totals_nutzt_live_soc_ratchet_statt_fahrtenbuch():
    # Seit 2026-09-22 kommt die Entladeseite aus dem Live-SoC-Ratchet (kWh),
    # umgerechnet ueber die FESTE konfigurierte nutzbare Kapazitaet -- nicht
    # mehr aus der Fahrtenbuch-delta_soc-Summe (die Fahrten ohne delta_soc,
    # z.B. durch eine WiCAN-Luecke, stillschweigend uebersprungen haette).
    usable_kwh = 50.0
    vehicle_discharge_kwh_total = 50.0  # = 100 Prozentpunkte bei 50 kWh nutzbar
    result = equivalent_full_cycles_from_totals(
        vehicle_discharge_kwh_total, history_charge_pct_total=90.0, home_charge_pct_total=10.0,
        usable_kwh=usable_kwh,
    )
    assert result == 1.0  # (100 + 90 + 10) / 200


def test_equivalent_full_cycles_from_totals_usable_kwh_null_gibt_null_entladeanteil():
    result = equivalent_full_cycles_from_totals(
        100.0, history_charge_pct_total=90.0, home_charge_pct_total=10.0, usable_kwh=0.0,
    )
    assert result == 0.5  # nur (90 + 10) / 200, Entladeseite faellt auf 0 zurueck


def test_equivalent_full_cycles_from_totals_bleibt_unveraendert_wenn_alte_eintraege_verschwinden():
    # Der ganze Sinn der Baseline: wird die history-Detail-Liste spaeter
    # gekuerzt (siehe split_by_age()), bleibt equivalent_full_cycles_from_
    # totals() trotzdem beim ALTEN (korrekten) Ergebnis -- die Summen selbst
    # wurden nie rueckwirkend veraendert, nur die (hier gar nicht mehr
    # verwendete) Detail-Liste. Der Live-SoC-Ratchet haengt ohnehin nie an
    # dieser Liste.
    result_vor_kuerzung = equivalent_full_cycles_from_totals(50.0, 90.0, home_charge_pct_total=10.0, usable_kwh=50.0)
    result_nach_kuerzung = equivalent_full_cycles_from_totals(50.0, 90.0, home_charge_pct_total=10.0, usable_kwh=50.0)
    assert result_vor_kuerzung == result_nach_kuerzung == 1.0


# ----- home_session_solar_and_cost -------------------------------------------

def test_home_session_solar_and_cost_kwh_gewichteter_solaranteil():
    sessions = [
        {"kwh": 2.0, "solar_pct": 100.0},   # klein, viel Solar
        {"kwh": 20.0, "solar_pct": 0.0},    # gross, kein Solar
    ]
    # (2*100 + 20*0) / 22 = 9.09...
    result = home_session_solar_and_cost(sessions)
    assert result["solar_pct"] == 9.1
    assert "kosten_gesamt" not in result
    assert "preis_je_kwh" not in result


def test_home_session_solar_and_cost_kosten_werden_summiert_nicht_gewichtet():
    sessions = [
        {"kwh": 10.0, "kosten": 2.0},
        {"kwh": 5.0, "kosten": 1.0},
    ]
    result = home_session_solar_and_cost(sessions)
    assert result["kosten_gesamt"] == 3.0
    assert result["preis_je_kwh"] == round(3.0 / 15.0, 4)
    assert "solar_pct" not in result


def test_home_session_solar_and_cost_fehlende_felder_werden_ausgelassen_nicht_null():
    sessions = [
        {"kwh": 10.0},                                # weder solar_pct noch kosten
        {"kwh": 5.0, "solar_pct": 50.0},               # nur solar_pct
        {"kwh": 8.0, "kosten": 4.0},                   # nur kosten
    ]
    result = home_session_solar_and_cost(sessions)
    assert result["solar_pct"] == 50.0
    assert result["kosten_gesamt"] == 4.0
    assert result["preis_je_kwh"] == round(4.0 / 8.0, 4)


def test_home_session_solar_and_cost_ignoriert_sessions_ohne_oder_mit_null_kwh():
    sessions = [
        {"kwh": None, "solar_pct": 80.0, "kosten": 1.0},
        {"kwh": 0.0, "solar_pct": 80.0, "kosten": 1.0},
    ]
    assert home_session_solar_and_cost(sessions) == {}


def test_home_session_solar_and_cost_leere_liste_liefert_leeres_dict():
    assert home_session_solar_and_cost([]) == {}


# ----- aggregate_sessions_by_vehicle ------------------------------------------

def test_aggregate_sessions_by_vehicle_summiert_je_fahrzeug():
    sessions = [
        {"vehicle": "erifter", "chargedEnergy": 10.0, "price": 2.0, "chargeDuration": 3_600_000_000_000},
        {"vehicle": "erifter", "chargedEnergy": 5.0, "price": 1.0, "chargeDuration": 1_800_000_000_000},
        {"vehicle": "id4", "chargedEnergy": 20.0, "price": 4.0, "chargeDuration": 7_200_000_000_000},
    ]
    result = aggregate_sessions_by_vehicle(sessions)
    assert result["erifter"] == {"chargedEnergy": 15.0, "cost": 3.0, "chargeDuration": 5400.0}
    assert result["id4"] == {"chargedEnergy": 20.0, "cost": 4.0, "chargeDuration": 7200.0}


def test_aggregate_sessions_by_vehicle_ignoriert_sessions_ohne_fahrzeug():
    sessions = [
        {"vehicle": "", "chargedEnergy": 10.0, "price": 2.0},
        {"chargedEnergy": 5.0, "price": 1.0},  # kein "vehicle"-Feld
        {"vehicle": "erifter", "chargedEnergy": 1.0, "price": 0.5},
    ]
    result = aggregate_sessions_by_vehicle(sessions)
    assert list(result.keys()) == ["erifter"]


def test_aggregate_sessions_by_vehicle_ungueltige_werte_zaehlen_als_null():
    sessions = [
        {"vehicle": "erifter", "chargedEnergy": None, "price": "n/a", "chargeDuration": -5},
    ]
    result = aggregate_sessions_by_vehicle(sessions)
    assert result["erifter"] == {"chargedEnergy": 0.0, "cost": 0.0, "chargeDuration": 0.0}


def test_aggregate_sessions_by_vehicle_leere_liste_liefert_leeres_dict():
    assert aggregate_sessions_by_vehicle([]) == {}


# ----- charging_location_breakdown -------------------------------------------

def test_charging_location_breakdown_nur_heim():
    result = charging_location_breakdown(
        home_kwh=100.0, home_cost=25.0, extern_kwh=0.0, extern_cost=0.0,
        km_driven=500.0, home_solar_pct=60.0,
    )
    assert result["heim"] == {
        "kwh": 100.0, "kosten": 25.0, "kwh_anteil_pct": 100.0,
        "kosten_anteil_pct": 100.0, "preis_je_kwh": 0.25, "solar_pct": 60.0,
    }
    # Fremd hat kwh=0/kosten=0 -- Rohwerte bleiben, aber kein Anteil/Preis.
    assert result["fremd"] == {"kwh": 0.0, "kosten": 0.0}
    assert result["eur_je_100km"] == 5.0


def test_charging_location_breakdown_nur_fremd():
    result = charging_location_breakdown(
        home_kwh=0.0, home_cost=0.0, extern_kwh=50.0, extern_cost=30.0,
        km_driven=250.0,
    )
    assert result["fremd"] == {
        "kwh": 50.0, "kosten": 30.0, "kwh_anteil_pct": 100.0,
        "kosten_anteil_pct": 100.0, "preis_je_kwh": 0.6,
    }
    assert result["heim"] == {"kwh": 0.0, "kosten": 0.0}
    assert "solar_pct" not in result.get("heim", {})
    assert result["eur_je_100km"] == 12.0


def test_charging_location_breakdown_gemischt_anteile_summieren_zu_100():
    result = charging_location_breakdown(
        home_kwh=70.0, home_cost=14.0, extern_kwh=30.0, extern_cost=21.0,
        km_driven=400.0, home_solar_pct=45.0,
    )
    assert result["heim"]["kwh_anteil_pct"] + result["fremd"]["kwh_anteil_pct"] == 100.0
    assert result["heim"]["kosten_anteil_pct"] + result["fremd"]["kosten_anteil_pct"] == 100.0
    assert result["heim"]["preis_je_kwh"] == 0.2
    assert result["fremd"]["preis_je_kwh"] == 0.7
    assert result["heim"]["solar_pct"] == 45.0
    # (14+21) / 400 * 100 = 8.75
    assert result["eur_je_100km"] == 8.75


def test_charging_location_breakdown_km_null_liefert_kein_eur_je_100km():
    result = charging_location_breakdown(
        home_kwh=10.0, home_cost=2.0, extern_kwh=5.0, extern_cost=3.0, km_driven=0.0,
    )
    assert "eur_je_100km" not in result


def test_charging_location_breakdown_km_none_liefert_kein_eur_je_100km():
    result = charging_location_breakdown(
        home_kwh=10.0, home_cost=2.0, extern_kwh=5.0, extern_cost=3.0, km_driven=None,
    )
    assert "eur_je_100km" not in result


def test_charging_location_breakdown_kwh_null_an_einem_ort_kein_anteil_kein_preis():
    result = charging_location_breakdown(
        home_kwh=0.0, home_cost=None, extern_kwh=40.0, extern_cost=20.0, km_driven=200.0,
    )
    assert result["heim"] == {"kwh": 0.0}
    assert "kwh_anteil_pct" not in result["heim"]
    assert "preis_je_kwh" not in result["heim"]
    assert result["fremd"]["kwh_anteil_pct"] == 100.0


def test_charging_location_breakdown_fehlender_solaranteil_wird_ausgelassen():
    result = charging_location_breakdown(
        home_kwh=10.0, home_cost=2.0, extern_kwh=5.0, extern_cost=1.0,
        km_driven=100.0, home_solar_pct=None,
    )
    assert "solar_pct" not in result["heim"]


def test_charging_location_breakdown_fehlende_kosten_lassen_eur_je_100km_trotzdem_zu():
    # home_cost unbekannt (nicht 0!) -- eur_je_100km rechnet trotzdem mit
    # dem, was bekannt ist (analog calculate_savings()).
    result = charging_location_breakdown(
        home_kwh=10.0, home_cost=None, extern_kwh=20.0, extern_cost=10.0, km_driven=100.0,
    )
    assert "kosten" not in result["heim"]
    assert result["eur_je_100km"] == 10.0


def test_charging_location_breakdown_alles_none_liefert_leeres_dict():
    result = charging_location_breakdown(
        home_kwh=None, home_cost=None, extern_kwh=None, extern_cost=None, km_driven=None,
    )
    assert result == {}


def test_charging_location_breakdown_leere_eingaben_liefert_partielles_dict():
    # home komplett unbekannt (None, nicht 0) -- die Gesamtsumme besteht
    # dann nur aus dem bekannten Fremd-Anteil, der folgerichtig 100% ist
    # (analog calculate_savings(): fehlende Heimladen-Daten blockieren die
    # Rechnung mit dem, was bekannt ist, nicht).
    result = charging_location_breakdown(
        home_kwh=None, home_cost=None, extern_kwh=15.0, extern_cost=None, km_driven=None,
    )
    assert result == {
        "fremd": {"kwh": 15.0, "kwh_anteil_pct": 100.0},
        "gesamt_autarkie_pct": 0.0,
    }


def test_charging_location_breakdown_extra_cost_fliesst_nur_in_eur_je_100km():
    # extra_cost (z.B. Ladekarten-Grundgebuehr) darf die Ladeort-Anteile/
    # den Preis je kWh NICHT verzerren -- nur eur_je_100km beruecksichtigt
    # sie (fahrzeugweit, keinem Ladeort zuzuordnen).
    ohne_extra = charging_location_breakdown(
        home_kwh=None, home_cost=None, extern_kwh=20.0, extern_cost=10.0, km_driven=100.0,
    )
    mit_extra = charging_location_breakdown(
        home_kwh=None, home_cost=None, extern_kwh=20.0, extern_cost=10.0, km_driven=100.0,
        extra_cost=5.0,
    )
    assert mit_extra["fremd"] == ohne_extra["fremd"]
    assert ohne_extra["eur_je_100km"] == 10.0
    assert mit_extra["eur_je_100km"] == 15.0


def test_charging_location_breakdown_nur_extra_cost_liefert_trotzdem_eur_je_100km():
    # Auch ganz ohne bekannte Heim-/Fremdkosten zaehlt extra_cost allein
    # schon fuer eur_je_100km.
    result = charging_location_breakdown(
        home_kwh=None, home_cost=None, extern_kwh=None, extern_cost=None, km_driven=50.0,
        extra_cost=10.0,
    )
    assert result == {"eur_je_100km": 20.0}


# ----- charging_location_breakdown: gesamt_autarkie_pct ---------------------

def test_charging_location_breakdown_gesamt_autarkie_nur_heim_entspricht_solar_pct():
    # Nur Heimladung -- Gesamt-Autarkie entspricht direkt dem Heim-Solaranteil.
    result = charging_location_breakdown(
        home_kwh=100.0, home_cost=25.0, extern_kwh=0.0, extern_cost=0.0,
        km_driven=500.0, home_solar_pct=60.0,
    )
    assert result["gesamt_autarkie_pct"] == 60.0


def test_charging_location_breakdown_gesamt_autarkie_gemischt():
    # 70 kWh Heim @ 45% Solar = 31.5 kWh Solar, 30 kWh Fremd (0% Solar) ->
    # 31.5 / 100 kWh Gesamt = 31.5%.
    result = charging_location_breakdown(
        home_kwh=70.0, home_cost=14.0, extern_kwh=30.0, extern_cost=21.0,
        km_driven=400.0, home_solar_pct=45.0,
    )
    assert result["gesamt_autarkie_pct"] == 31.5


def test_charging_location_breakdown_gesamt_autarkie_nur_fremd_ist_null():
    # Reine Fremdladung zaehlt komplett als 0% Solar -- kein Heimanteil,
    # der etwas beitragen koennte.
    result = charging_location_breakdown(
        home_kwh=0.0, home_cost=0.0, extern_kwh=50.0, extern_cost=30.0,
        km_driven=250.0,
    )
    assert result["gesamt_autarkie_pct"] == 0.0


def test_charging_location_breakdown_gesamt_autarkie_fehlender_solar_pct_zaehlt_als_null():
    # home_kwh > 0, aber home_solar_pct unbekannt (None) -- zaehlt
    # konservativ als 0% Solar fuer den Heimanteil, wird NICHT ganz
    # ausgelassen (anders als das "solar_pct"-Attribut selbst, siehe
    # test_charging_location_breakdown_fehlender_solaranteil_wird_ausgelassen).
    result = charging_location_breakdown(
        home_kwh=10.0, home_cost=2.0, extern_kwh=10.0, extern_cost=5.0,
        km_driven=100.0, home_solar_pct=None,
    )
    assert result["gesamt_autarkie_pct"] == 0.0


def test_charging_location_breakdown_gesamt_autarkie_ohne_jede_ladung_fehlt_ganz():
    result = charging_location_breakdown(
        home_kwh=0.0, home_cost=0.0, extern_kwh=0.0, extern_cost=0.0, km_driven=None,
    )
    assert "gesamt_autarkie_pct" not in result


def test_charging_location_breakdown_gesamt_autarkie_geklemmt_auf_100():
    # Rundungsartefakte/inkonsistente Eingaben duerfen die Autarkie nicht
    # rechnerisch ueber 100% treiben.
    result = charging_location_breakdown(
        home_kwh=10.0, home_cost=2.0, extern_kwh=0.0, extern_cost=0.0,
        km_driven=100.0, home_solar_pct=150.0,
    )
    assert result["gesamt_autarkie_pct"] == 100.0


# ----- normalize_anbieter / bekannte_anbieter / anbieter_breakdown:
# Fremdladung-Anbieter (WO geladen, NICHT die Ladekarte/WOMIT bezahlt) -------

def test_normalize_anbieter_trimmt_und_kleinschreibt():
    assert normalize_anbieter("  EnBW  ") == "enbw"
    assert normalize_anbieter("Ionity") == "ionity"


def test_normalize_anbieter_leer_oder_none_liefert_none():
    assert normalize_anbieter(None) is None
    assert normalize_anbieter("") is None
    assert normalize_anbieter("   ") is None


def test_bekannte_anbieter_dedupliziert_case_insensitiv_neueste_zuerst():
    # history ist bereits neueste-zuerst sortiert (siehe
    # coordinator.py::async_log_charge()) -- "EnBW" (juengste Schreibweise)
    # gewinnt gegen die aeltere "enbw"-Schreibweise.
    history = [
        {"anbieter": "Ionity"},
        {"anbieter": "EnBW"},
        {"anbieter": "enbw"},
    ]
    assert bekannte_anbieter(history) == ["Ionity", "EnBW"]


def test_bekannte_anbieter_ignoriert_ladungen_ohne_anbieter():
    history = [{"anbieter": None}, {}, {"anbieter": "Aral pulse"}]
    assert bekannte_anbieter(history) == ["Aral pulse"]


def test_bekannte_anbieter_limit():
    history = [{"anbieter": "A"}, {"anbieter": "B"}, {"anbieter": "C"}]
    assert bekannte_anbieter(history, limit=2) == ["A", "B"]


def test_bekannte_anbieter_leere_historie_liefert_leere_liste():
    assert bekannte_anbieter([]) == []
    assert bekannte_anbieter(None) == []


def test_anbieter_breakdown_klassifiziert_je_anbieter():
    history = [
        {"anbieter": "EnBW", "kwh": 10.0, "kosten": 5.0},
        {"anbieter": "Ionity", "kwh": 30.0, "kosten": 21.0},
    ]
    result = anbieter_breakdown(history)
    assert result["EnBW"]["kwh"] == 10.0
    assert result["EnBW"]["anzahl"] == 1
    assert result["EnBW"]["kwh_anteil_pct"] == 25.0
    assert result["EnBW"]["preis_je_kwh"] == 0.5
    assert result["Ionity"]["kwh"] == 30.0
    assert result["Ionity"]["kwh_anteil_pct"] == 75.0


def test_anbieter_breakdown_ohne_anbieter_landet_unter_unbekannt_statt_verworfen():
    history = [
        {"anbieter": "EnBW", "kwh": 10.0, "kosten": 5.0},
        {"kwh": 20.0, "kosten": 10.0},  # kein anbieter-Feld
        {"anbieter": "", "kwh": 5.0, "kosten": 2.0},  # leerer Anbieter
    ]
    result = anbieter_breakdown(history)
    assert UNBEKANNTER_ANBIETER in result
    assert result[UNBEKANNTER_ANBIETER]["anzahl"] == 2
    assert result[UNBEKANNTER_ANBIETER]["kwh"] == 25.0
    assert "EnBW" in result


def test_anbieter_breakdown_case_insensitiv_zusammengefuehrt_neueste_schreibweise_gewinnt():
    # history neueste-zuerst: "EnBW" ist jungste Schreibweise, "enbw" aelter.
    history = [
        {"anbieter": "EnBW", "kwh": 10.0, "kosten": 5.0},
        {"anbieter": "enbw", "kwh": 5.0, "kosten": 2.5},
    ]
    result = anbieter_breakdown(history)
    assert list(result.keys()) == ["EnBW"]
    assert result["EnBW"]["kwh"] == 15.0
    assert result["EnBW"]["anzahl"] == 2


def test_anbieter_breakdown_fehlende_einzelfelder_werden_ausgelassen_nicht_null():
    # Eine Ladung ohne kwh traegt nichts zur kWh-Summe bei, zaehlt aber
    # trotzdem mit (anzahl), und die Kosten-Summe bleibt unberuehrt.
    history = [
        {"anbieter": "EnBW", "kosten": 5.0},  # kein kwh
        {"anbieter": "EnBW", "kwh": 10.0, "kosten": 4.0},
    ]
    result = anbieter_breakdown(history)
    assert result["EnBW"]["kwh"] == 10.0
    assert result["EnBW"]["kosten"] == 9.0
    assert result["EnBW"]["anzahl"] == 2
    assert result["EnBW"]["preis_je_kwh"] == 0.9


def test_anbieter_breakdown_leere_historie_liefert_leeres_dict():
    assert anbieter_breakdown([]) == {}
    assert anbieter_breakdown(None) == {}


def test_anbieter_breakdown_ladekarten_grundgebuehr_fliesst_nicht_ein():
    # anbieter_breakdown() kennt Ladekarten gar nicht -- es aggregiert nur
    # rec["kosten"] (die tatsaechlichen Ladungskosten), niemals extra_cost.
    history = [{"anbieter": "EnBW", "kwh": 10.0, "kosten": 5.0}]
    result = anbieter_breakdown(history)
    assert result["EnBW"]["kosten"] == 5.0


# ----- apply_anbieter_delta()/anbieter_breakdown_from_totals(): Baseline-
# Variante von anbieter_breakdown() (siehe Fahrtenbuch/History-Archivierung).

def test_apply_anbieter_delta_addiert_und_ergebnis_entspricht_voller_liste():
    history = [
        {"anbieter": "EnBW", "kwh": 10.0, "kosten": 5.0, "erfasst_ts": 100},
        {"anbieter": "Ionity", "kwh": 30.0, "kosten": 21.0, "erfasst_ts": 200},
    ]
    totals = {}
    for rec in history:
        totals = apply_anbieter_delta(totals, rec, 1)
    result = anbieter_breakdown_from_totals(totals)
    erwartet = anbieter_breakdown(history)
    assert result == erwartet


def test_apply_anbieter_delta_entfernen_macht_hinzufuegen_rueckgaengig():
    rec = {"anbieter": "EnBW", "kwh": 10.0, "kosten": 5.0, "erfasst_ts": 100}
    totals = apply_anbieter_delta({}, rec, 1)
    totals = apply_anbieter_delta(totals, rec, -1)
    assert totals == {}


def test_apply_anbieter_delta_case_insensitiv_zusammengefuehrt():
    totals = apply_anbieter_delta({}, {"anbieter": "enbw", "kwh": 5.0, "kosten": 2.5, "erfasst_ts": 100}, 1)
    # Juengere Ladung mit anderer Schreibweise: kwh/kosten/anzahl summieren
    # sich, Label wechselt auf die juengere Schreibweise (hoeherer erfasst_ts).
    totals = apply_anbieter_delta(totals, {"anbieter": "EnBW", "kwh": 10.0, "kosten": 5.0, "erfasst_ts": 200}, 1)
    result = anbieter_breakdown_from_totals(totals)
    assert list(result.keys()) == ["EnBW"]
    assert result["EnBW"]["kwh"] == 15.0
    assert result["EnBW"]["anzahl"] == 2


def test_apply_anbieter_delta_reine_funktion_mutiert_eingabe_nicht():
    original = {}
    apply_anbieter_delta(original, {"anbieter": "EnBW", "kwh": 1.0, "erfasst_ts": 1}, 1)
    assert original == {}


def test_anbieter_breakdown_from_totals_leer_liefert_leeres_dict():
    assert anbieter_breakdown_from_totals({}) == {}
    assert anbieter_breakdown_from_totals(None) == {}


# ----- ladekarte_accrued_cost / ladekarten_summary: Ladekarten-Grundgebuehren
# (inkl. Gebuehrenstufen, z.B. reduzierter Einfuehrungspreis) -----------------

def test_ladekarte_accrued_cost_durchgerechnetes_beispiel():
    # 30 Tage aktiv (inklusive Start- und Endtag) bei einer Monatslaenge
    # von genau 30 Tagen -- exakt eine Monatsgebuehr.
    kosten = ladekarte_accrued_cost(
        "2026-01-01", None, [{"ab_datum": "2026-01-01", "gebuehr": 9.90}], heute="2026-01-30",
        avg_days_per_month=30.0,
    )
    assert kosten == 9.90


def test_ladekarte_accrued_cost_vor_vertragsbeginn_liefert_null():
    kosten = ladekarte_accrued_cost(
        "2026-02-01", None, [{"ab_datum": "2026-02-01", "gebuehr": 9.90}],
        heute="2026-01-15", avg_days_per_month=30.0,
    )
    assert kosten == 0.0


def test_ladekarte_accrued_cost_gekuendigt_zaehlt_nur_bis_enddatum():
    # Karte zum 2026-01-15 gekuendigt -- Tage danach (bis "heute") zaehlen
    # nicht mehr, auch wenn heute viel spaeter liegt.
    kosten = ladekarte_accrued_cost(
        "2026-01-01", "2026-01-15", [{"ab_datum": "2026-01-01", "gebuehr": 30.0}],
        heute="2026-06-01", avg_days_per_month=30.0,
    )
    # (15 - 1) Tage + 1 = 15 aktive Tage von 30 Tagen Monatslaenge.
    assert kosten == 15.0


def test_ladekarte_accrued_cost_enddatum_vor_startdatum_liefert_null():
    kosten = ladekarte_accrued_cost(
        "2026-02-01", "2026-01-01", [{"ab_datum": "2026-02-01", "gebuehr": 9.90}], heute="2026-03-01",
    )
    assert kosten == 0.0


def test_ladekarte_accrued_cost_nicht_parsbares_datum_liefert_null_statt_exception():
    gebuehren = [{"ab_datum": "2026-01-01", "gebuehr": 9.90}]
    assert ladekarte_accrued_cost(None, None, gebuehren, heute="2026-01-01") == 0.0
    assert ladekarte_accrued_cost("keinDatum", None, gebuehren, heute="2026-01-01") == 0.0
    assert ladekarte_accrued_cost("2026-01-01", "keinDatum", gebuehren, heute="2026-01-15") == 0.0


def test_ladekarte_accrued_cost_ohne_gebuehren_liefert_null():
    assert ladekarte_accrued_cost("2026-01-01", None, [], heute="2026-01-15") == 0.0
    assert ladekarte_accrued_cost("2026-01-01", None, None, heute="2026-01-15") == 0.0


def test_ladekarte_accrued_cost_reduzierter_einfuehrungspreis_dann_regulaerer_preis():
    # Feldfall: 2,90 EUR/Monat fuer die ersten 30 Tage, danach 5,90 EUR/Monat.
    # Stufen absichtlich NICHT sortiert eingegeben -- Reihenfolge ist egal.
    gebuehren = [
        {"ab_datum": "2026-02-01", "gebuehr": 5.90},
        {"ab_datum": "2026-01-01", "gebuehr": 2.90},
    ]
    # Genau am Stufenwechsel (60 Tage: 31 Tage zu 2.90, 29 Tage zu 5.90).
    kosten = ladekarte_accrued_cost(
        "2026-01-01", None, gebuehren, heute="2026-03-01", avg_days_per_month=30.0,
    )
    erwartet = round(2.90 * 31 / 30.0 + 5.90 * 29 / 30.0, 2)
    assert kosten == erwartet
    # Vor dem Stufenwechsel: nur der Einfuehrungspreis zaehlt.
    kosten_vorher = ladekarte_accrued_cost(
        "2026-01-01", None, gebuehren, heute="2026-01-20", avg_days_per_month=30.0,
    )
    assert kosten_vorher == round(2.90 * 20 / 30.0, 2)


def test_ladekarte_accrued_cost_tage_vor_erster_stufe_zaehlen_nicht():
    # start_datum liegt vor der fruehesten Gebuehrenstufe -- die Tage
    # dazwischen haben keine bekannte Gebuehr, zaehlen mit 0 statt geraten.
    gebuehren = [{"ab_datum": "2026-01-11", "gebuehr": 10.0}]
    kosten = ladekarte_accrued_cost(
        "2026-01-01", None, gebuehren, heute="2026-01-20", avg_days_per_month=30.0,
    )
    # Nur 2026-01-11 bis 2026-01-20 = 10 Tage zaehlen.
    assert kosten == round(10.0 * 10 / 30.0, 2)


def test_ladekarte_accrued_cost_kaputte_einzelstufe_wird_uebersprungen():
    gebuehren = [
        {"ab_datum": "nixdatum", "gebuehr": 999.0},
        {"ab_datum": "2026-01-01", "gebuehr": 10.0},
    ]
    kosten = ladekarte_accrued_cost(
        "2026-01-01", None, gebuehren, heute="2026-01-10", avg_days_per_month=30.0,
    )
    assert kosten == round(10.0 * 10 / 30.0, 2)


def test_ladekarte_current_fee_waehlt_die_zeitlich_juengste_gueltige_stufe():
    gebuehren = [
        {"ab_datum": "2026-01-01", "gebuehr": 2.90},
        {"ab_datum": "2026-02-01", "gebuehr": 5.90},
    ]
    assert ladekarte_current_fee(gebuehren, heute="2026-01-15") == 2.90
    assert ladekarte_current_fee(gebuehren, heute="2026-02-15") == 5.90


def test_ladekarte_current_fee_vor_erster_stufe_liefert_die_fruehste():
    gebuehren = [{"ab_datum": "2026-02-01", "gebuehr": 5.90}]
    assert ladekarte_current_fee(gebuehren, heute="2026-01-01") == 5.90


def test_ladekarte_current_fee_ohne_gebuehren_liefert_none():
    assert ladekarte_current_fee([], heute="2026-01-01") is None
    assert ladekarte_current_fee(None, heute="2026-01-01") is None


def test_ladekarten_summary_leere_liste_liefert_leeres_dict():
    assert ladekarten_summary([], heute="2026-01-01") == {}


def test_ladekarten_summary_mehrere_karten_summieren_sich():
    karten = [
        {"id": 1, "name": "Karte A", "gebuehren": [{"ab_datum": "2026-01-01", "gebuehr": 30.0}],
         "start_datum": "2026-01-01", "end_datum": None},
        {"id": 2, "name": "Karte B", "gebuehren": [{"ab_datum": "2026-01-01", "gebuehr": 15.0}],
         "start_datum": "2026-01-01", "end_datum": None},
    ]
    result = ladekarten_summary(karten, heute="2026-01-30", avg_days_per_month=30.0)
    assert result["gesamt"] == 45.0
    assert result["karten"][0]["kosten"] == 30.0
    assert result["karten"][1]["kosten"] == 15.0
    assert result["karten"][0]["aktuelle_gebuehr"] == 30.0
    # Eingabefelder bleiben erhalten (Panel braucht Name/Gebuehr/Daten
    # weiterhin, nicht nur die berechneten Kosten).
    assert result["karten"][0]["name"] == "Karte A"


def test_ladekarten_summary_karte_mit_kaputtem_datum_bricht_nicht_alles_ab():
    karten = [
        {"id": 1, "name": "Kaputt", "gebuehren": [{"ab_datum": "2026-01-01", "gebuehr": 30.0}],
         "start_datum": "nixdaten", "end_datum": None},
        {"id": 2, "name": "Gut", "gebuehren": [{"ab_datum": "2026-01-01", "gebuehr": 15.0}],
         "start_datum": "2026-01-01", "end_datum": None},
    ]
    result = ladekarten_summary(karten, heute="2026-01-30", avg_days_per_month=30.0)
    assert result["karten"][0]["kosten"] == 0.0
    assert result["karten"][1]["kosten"] == 15.0
    assert result["gesamt"] == 15.0


def test_ladekarten_summary_alte_karte_ohne_gebuehren_feld_faellt_auf_monatliche_gebuehr_zurueck():
    # Ruecklauf-Kompatibilitaet: Karten aus der Zeit vor Gebuehrenstufen
    # (bis v0.67.0) haben nur "monatliche_gebuehr", kein "gebuehren".
    karten = [{"id": 1, "name": "Alt", "monatliche_gebuehr": 30.0, "start_datum": "2026-01-01", "end_datum": None}]
    result = ladekarten_summary(karten, heute="2026-01-30", avg_days_per_month=30.0)
    assert result["karten"][0]["kosten"] == 30.0
    assert result["karten"][0]["aktuelle_gebuehr"] == 30.0
    assert result["karten"][0]["gebuehren"] == [{"ab_datum": "2026-01-01", "gebuehr": 30.0}]


# ----- ac_dc_breakdown: Fremdladungen nach AC/DC (aus Durchschnittsleistung) --

def test_ac_dc_breakdown_klassifiziert_nach_durchschnittsleistung():
    history = [
        # 10 kWh in 60 min = 10 kW -- AC.
        {"kwh": 10.0, "kosten": 5.0, "dauer_min": 60.0},
        # 30 kWh in 20 min = 90 kW -- DC.
        {"kwh": 30.0, "kosten": 15.0, "dauer_min": 20.0},
    ]
    result = ac_dc_breakdown(history)
    assert result["ac"]["kwh"] == 10.0
    assert result["ac"]["anzahl"] == 1
    assert result["dc"]["kwh"] == 30.0
    assert result["dc"]["anzahl"] == 1
    assert result["ac"]["kwh_anteil_pct"] == 25.0
    assert result["dc"]["kwh_anteil_pct"] == 75.0
    assert result["ac"]["preis_je_kwh"] == 0.5
    assert result["dc"]["preis_je_kwh"] == 0.5


def test_ac_dc_breakdown_grenzfall_genau_auf_schwelle_bleibt_ac():
    # Exakt ac_max_kw gilt noch als AC (siehe Docstring: "ueber ac_max_kw"
    # ist DC, nicht "ab").
    history = [{"kwh": 22.0, "kosten": 10.0, "dauer_min": 60.0}]
    result = ac_dc_breakdown(history, ac_max_kw=22.0)
    assert "ac" in result
    assert "dc" not in result


def test_ac_dc_breakdown_ignoriert_eintraege_ohne_ladedauer():
    # Rein manuell ohne Endzeit erfasst (siehe async_log_charge()) -- kann
    # nicht eingeordnet werden, wird ausgelassen statt geraten.
    history = [
        {"kwh": 10.0, "kosten": 5.0},
        {"kwh": 30.0, "kosten": 15.0, "dauer_min": 20.0},
    ]
    result = ac_dc_breakdown(history)
    assert result["dc"]["anzahl"] == 1
    assert sum(b["anzahl"] for b in result.values()) == 1


def test_ac_dc_breakdown_leere_historie_liefert_leeres_dict():
    assert ac_dc_breakdown([]) == {}
    assert ac_dc_breakdown(None) == {}


def test_ac_dc_bucket_key_klassifiziert_wie_ac_dc_breakdown():
    assert ac_dc_bucket_key({"kwh": 10.0, "dauer_min": 60.0}) == "ac"
    assert ac_dc_bucket_key({"kwh": 30.0, "dauer_min": 20.0}) == "dc"
    assert ac_dc_bucket_key({"kwh": 10.0}) is None
    assert ac_dc_bucket_key({}) is None


# ----- apply_ac_dc_delta()/ac_dc_breakdown_from_totals(): Baseline-Variante
# von ac_dc_breakdown() (siehe Fahrtenbuch/History-Archivierung).

def test_apply_ac_dc_delta_addiert_und_ergebnis_entspricht_voller_liste():
    history = [
        {"kwh": 10.0, "kosten": 5.0, "dauer_min": 60.0},
        {"kwh": 30.0, "kosten": 15.0, "dauer_min": 20.0},
    ]
    totals = {}
    for rec in history:
        totals = apply_ac_dc_delta(totals, rec, 1)
    assert ac_dc_breakdown_from_totals(totals) == ac_dc_breakdown(history)


def test_apply_ac_dc_delta_entfernen_macht_hinzufuegen_rueckgaengig():
    rec = {"kwh": 10.0, "kosten": 5.0, "dauer_min": 60.0}
    totals = apply_ac_dc_delta({}, rec, 1)
    totals = apply_ac_dc_delta(totals, rec, -1)
    assert totals == {}


def test_apply_ac_dc_delta_reklassifizierung_bei_bearbeiteter_dauer():
    # Bearbeiten kann die Klassifizierung aendern (siehe async_edit_charge()):
    # alten Stand entfernen, neuen Stand hinzufuegen -- wie beim Delta-Muster
    # bei "totals" fuer async_edit_trip()/async_edit_charge().
    old_rec = {"kwh": 10.0, "kosten": 5.0, "dauer_min": 60.0}  # AC
    new_rec = {"kwh": 10.0, "kosten": 5.0, "dauer_min": 5.0}   # DC (120 kW)
    totals = apply_ac_dc_delta({}, old_rec, 1)
    totals = apply_ac_dc_delta(totals, old_rec, -1)
    totals = apply_ac_dc_delta(totals, new_rec, 1)
    result = ac_dc_breakdown_from_totals(totals)
    assert "ac" not in result
    assert result["dc"]["anzahl"] == 1


def test_apply_ac_dc_delta_ohne_einordenbare_daten_aendert_nichts():
    totals = apply_ac_dc_delta({}, {"kwh": 10.0}, 1)
    assert totals == {}


def test_ac_dc_breakdown_from_totals_leer_liefert_leeres_dict():
    assert ac_dc_breakdown_from_totals({}) == {}
    assert ac_dc_breakdown_from_totals(None) == {}


# ----- leasing_status ---------------------------------------------------------
# Gemeinsame Vertragsbasis fuer die meisten Tests: 2026-01-01 bis 2027-01-01
# (365 Tage), heute = 2026-04-11 (100 vergangene, 265 verbleibende Tage).

_L_START = "2026-01-01"
_L_END = "2027-01-01"  # 365 Tage Vertragslaufzeit
_L_HEUTE = "2026-04-11"  # Tag 100


def test_leasing_status_im_budget():
    result = leasing_status(
        aktueller_km=14000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=20000.0, heute=_L_HEUTE,
        preis_minder_km=0.05,
    )
    assert result["gefahrene_vertrags_km"] == 4000.0
    assert result["vertrag_tage"] == 365
    assert result["vergangene_tage"] == 100
    assert result["verbleibende_tage"] == 265
    assert result["soll_km_bis_heute"] == 5479.5
    assert result["km_vor_ruecklauf"] == -1479.5
    assert result["status"] == "im_budget"
    assert result["linear"]["tempo_km_pro_tag"] == 40.0
    assert result["linear"]["erwartete_end_km"] == 14600.0
    assert result["linear"]["erwartete_mehr_bzw_minder_km"] == -5400.0
    assert result["linear"]["gutschrift_eur"] == 270.0  # 5400 * 0.05
    assert "mehrkosten_eur" not in result["linear"]
    assert result["verbleibendes_tagesbudget_km"] == 60.4
    assert "rollierend" not in result


def test_leasing_status_spiegelt_vertragseingaben_fuer_die_anzeige():
    result = leasing_status(
        aktueller_km=14000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=20000.0, heute=_L_HEUTE,
        preis_mehr_km=0.30, preis_minder_km=0.05,
    )
    assert result["vertrag_start_km"] == 10000.0
    assert result["vertrag_start_datum"] == _L_START
    assert result["vertrag_end_datum"] == _L_END
    assert result["vertrag_inkl_km"] == 20000.0
    assert result["preis_mehr_km"] == 0.30
    assert result["preis_minder_km"] == 0.05
    assert result["resterlaubte_km"] == 16000.0  # 20000 - 4000 gefahrene km


def test_leasing_status_ohne_preise_keine_preis_felder():
    result = leasing_status(
        aktueller_km=14000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=20000.0, heute=_L_HEUTE,
    )
    assert "preis_mehr_km" not in result
    assert "preis_minder_km" not in result


def test_leasing_status_knapp():
    result = leasing_status(
        aktueller_km=15000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=20000.0, heute=_L_HEUTE,
    )
    assert result["linear"]["erwartete_end_km"] == 18250.0  # 91.25 % von 20000
    assert result["status"] == "knapp"


def test_leasing_status_ueber():
    result = leasing_status(
        aktueller_km=17000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=20000.0, heute=_L_HEUTE,
        preis_mehr_km=0.20,
    )
    assert result["linear"]["erwartete_end_km"] == 25550.0  # 127.75 % von 20000
    assert result["status"] == "ueber"
    assert result["linear"]["erwartete_mehr_bzw_minder_km"] == 5550.0
    assert result["linear"]["mehrkosten_eur"] == 1110.0  # 5550 * 0.20
    assert "gutschrift_eur" not in result["linear"]


# ----- Leasing: vertragliche Toleranz als Freibetrag (Issue #9) -------------

def _leasing_basis(**kw):
    """Ueber-Szenario der bestehenden Tests: 17000 km bei 20000 inkl. -> lineare
    Projektion 25550 km, also +5550 km Mehrkilometer."""
    args = dict(
        aktueller_km=17000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=20000.0, heute=_L_HEUTE,
    )
    args.update(kw)
    return leasing_status(**args)


def test_leasing_toleranz_mehr_innerhalb_kostet_nichts():
    result = _leasing_basis(preis_mehr_km=0.20, toleranz_mehr_km=6000.0)
    lin = result["linear"]
    assert lin["erwartete_mehr_bzw_minder_km"] == 5550.0
    assert lin["kostenpflichtige_km"] == 0.0
    assert lin["innerhalb_toleranz"] is True
    # Explizit 0.0 statt weggelassen (Panel: "0,00 -- innerhalb Toleranz").
    assert lin["mehrkosten_eur"] == 0.0
    assert "gutschrift_eur" not in lin
    assert result["toleranz_mehr_km"] == 6000.0


def test_leasing_toleranz_mehr_knapp_darueber_berechnet_nur_den_ueberschuss():
    result = _leasing_basis(preis_mehr_km=0.20, toleranz_mehr_km=2500.0)
    lin = result["linear"]
    assert lin["kostenpflichtige_km"] == 3050.0  # 5550 - 2500
    assert lin["innerhalb_toleranz"] is False
    assert lin["mehrkosten_eur"] == 610.0  # 3050 * 0.20
    # Die Diffs der Projektion selbst bleiben unberuehrt (reine Hochrechnung).
    assert lin["erwartete_mehr_bzw_minder_km"] == 5550.0


def test_leasing_toleranz_asymmetrisch_wirkt_nur_auf_die_eigene_seite():
    # Nur die Minder-Toleranz gesetzt: die Mehr-Seite verhaelt sich wie heute.
    result = _leasing_basis(preis_mehr_km=0.20, toleranz_minder_km=1000.0)
    lin = result["linear"]
    assert lin["mehrkosten_eur"] == 1110.0  # 5550 * 0.20, volle Berechnung
    assert "kostenpflichtige_km" not in lin
    assert "innerhalb_toleranz" not in lin
    assert result["toleranz_minder_km"] == 1000.0
    assert "toleranz_mehr_km" not in result


def test_leasing_toleranz_minder_seite_analog():
    # 14000 km bei 20000 inkl. -> lineare Projektion 14600, also -5400 km.
    basis = dict(
        aktueller_km=14000.0, preis_minder_km=0.05,
    )
    innerhalb = _leasing_basis(toleranz_minder_km=6000.0, **basis)["linear"]
    assert innerhalb["kostenpflichtige_km"] == 0.0
    assert innerhalb["innerhalb_toleranz"] is True
    assert innerhalb["gutschrift_eur"] == 0.0
    teils = _leasing_basis(toleranz_minder_km=1000.0, **basis)["linear"]
    assert teils["kostenpflichtige_km"] == 4400.0  # 5400 - 1000
    assert teils["innerhalb_toleranz"] is False
    assert teils["gutschrift_eur"] == 220.0  # 4400 * 0.05
    assert "mehrkosten_eur" not in teils


def test_leasing_toleranz_ohne_preis_keine_euro_felder_aber_kennzeichnung():
    lin = _leasing_basis(toleranz_mehr_km=6000.0)["linear"]
    assert "mehrkosten_eur" not in lin
    assert lin["innerhalb_toleranz"] is True
    assert lin["kostenpflichtige_km"] == 0.0


def test_leasing_toleranz_none_null_und_negativ_identisch_zu_vorher():
    # Regressionsschutz: Bestandsinstallationen ohne Toleranz duerfen sich
    # nicht veraendern -- None, 0 und (defensiv geklemmte) negative Werte
    # liefern exakt dasselbe Ergebnis wie ganz ohne Parameter.
    ohne = _leasing_basis(preis_mehr_km=0.20, preis_minder_km=0.05)
    for wert in (None, 0.0, -500.0):
        assert _leasing_basis(
            preis_mehr_km=0.20, preis_minder_km=0.05,
            toleranz_mehr_km=wert, toleranz_minder_km=wert,
        ) == ohne, wert
    assert "toleranz_mehr_km" not in ohne
    assert "toleranz_minder_km" not in ohne


def test_leasing_toleranz_wirkt_auch_auf_rollierende_projektion():
    result = _leasing_basis(
        preis_mehr_km=0.20, toleranz_mehr_km=2500.0, rollierendes_tempo_km_pro_tag=60.0,
    )
    roll = result["rollierend"]
    # 7000 gefahren + 60 * 265 = 22900 -> +2900 km, davon 400 kostenpflichtig.
    assert roll["erwartete_mehr_bzw_minder_km"] == 2900.0
    assert roll["kostenpflichtige_km"] == 400.0
    assert roll["mehrkosten_eur"] == 80.0


def test_leasing_status_ueber_erst_jenseits_der_toleranz():
    # Ohne Toleranz ist 127,75 % "ueber" (siehe test_leasing_status_ueber);
    # mit 6000 km Toleranz (30 %) liegt die Projektion noch im kostenlosen
    # Bereich -> nur noch "knapp" (Kontingent aufgebraucht, nichts zu zahlen).
    assert _leasing_basis()["status"] == "ueber"
    assert _leasing_basis(toleranz_mehr_km=6000.0)["status"] == "knapp"
    # Mit kleinerer Toleranz (12,5 % + 2 %-Puffer = 114,5 %) bleibt es "ueber".
    assert _leasing_basis(toleranz_mehr_km=2500.0)["status"] == "ueber"


def test_leasing_status_grenze_inkl_toleranz():
    # inkl. 36500 km / 365 Tage = 100 km/Tag; an Tag 100 erwartet jede
    # gefahrene km genau 3,65 km am Vertragsende. Mit toleranz_pct=0 und
    # 1000 km Toleranz liegt die Grenze bei 37500 km Endstand.
    basis = dict(
        vertrag_start_km=10000.0, vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=36500.0, heute=_L_HEUTE, toleranz_pct=0.0, toleranz_mehr_km=1000.0,
    )
    knapp = leasing_status(aktueller_km=10000.0 + 10273.0, **basis)
    ueber = leasing_status(aktueller_km=10000.0 + 10274.0, **basis)
    assert knapp["linear"]["erwartete_end_km"] <= 37500.0
    assert knapp["status"] == "knapp"
    assert ueber["linear"]["erwartete_end_km"] > 37500.0
    assert ueber["status"] == "ueber"


def test_leasing_toleranz_aendert_budgetfelder_nicht():
    # resterlaubte_km/verbleibendes_tagesbudget_km bleiben am Vertragswert.
    ohne = _leasing_basis()
    mit = _leasing_basis(toleranz_mehr_km=2500.0, toleranz_minder_km=2500.0)
    for key in ("resterlaubte_km", "verbleibendes_tagesbudget_km", "soll_km_bis_heute", "km_vor_ruecklauf"):
        assert mit[key] == ohne[key], key


def test_leasing_status_exakt_auf_soll():
    # inkl_gesamt_km so gewaehlt, dass die Soll-Linie an Tag 100 exakt 10000
    # ergibt (36500 / 365 Tage = 100 km/Tag, keine Rundungsreste).
    result = leasing_status(
        aktueller_km=20000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=36500.0, heute=_L_HEUTE,
    )
    assert result["gefahrene_vertrags_km"] == 10000.0
    assert result["soll_km_bis_heute"] == 10000.0
    assert result["km_vor_ruecklauf"] == 0.0


def test_leasing_status_linear_vs_rollierend_divergierend():
    result = leasing_status(
        aktueller_km=15000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=36500.0, heute=_L_HEUTE,
        rollierendes_tempo_km_pro_tag=150.0,
    )
    # linear (50 km/Tag seit Vertragsstart) liegt klar im Budget...
    assert result["linear"]["erwartete_end_km"] == 18250.0
    assert result["linear"]["erwartete_mehr_bzw_minder_km"] < 0
    # ...waehrend das zuletzt gefahrene (rollierende) Tempo klar drueber landet.
    assert result["rollierend"]["tempo_km_pro_tag"] == 150.0
    assert result["rollierend"]["erwartete_end_km"] == 44750.0
    assert result["rollierend"]["erwartete_mehr_bzw_minder_km"] > 0
    # status haengt NUR an der linearen Hochrechnung (siehe Docstring).
    assert result["status"] == "im_budget"


def test_leasing_status_minderkilometer_ohne_preis_keine_gutschrift():
    result = leasing_status(
        aktueller_km=14000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=20000.0, heute=_L_HEUTE,
    )
    assert result["linear"]["erwartete_mehr_bzw_minder_km"] < 0
    assert "gutschrift_eur" not in result["linear"]
    assert "mehrkosten_eur" not in result["linear"]


def test_leasing_status_vertrag_noch_nicht_gestartet():
    result = leasing_status(
        aktueller_km=10000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=20000.0, heute="2025-12-01",
    )
    assert result["vergangene_tage"] == 0
    assert result["verbleibende_tage"] == 365
    assert result["soll_km_bis_heute"] == 0.0
    assert result["gefahrene_vertrags_km"] == 0.0
    assert result["km_vor_ruecklauf"] == 0.0
    assert "linear" not in result
    assert result["status"] == "im_budget"


def test_leasing_status_vertrag_schon_beendet():
    result = leasing_status(
        aktueller_km=25000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=20000.0, heute="2027-06-01",
    )
    assert result["vergangene_tage"] == 365
    assert result["verbleibende_tage"] == 0
    assert result["soll_km_bis_heute"] == 20000.0
    assert "verbleibendes_tagesbudget_km" not in result
    # Hochrechnung an Tag "vertrag_tage" mit 0 Resttagen == der Ist-Stand.
    assert result["linear"]["erwartete_end_km"] == 15000.0


def test_leasing_status_verbleibende_tage_null_am_stichtag():
    result = leasing_status(
        aktueller_km=18000.0, vertrag_start_km=10000.0,
        vertrag_start_datum=_L_START, vertrag_end_datum=_L_END,
        inkl_gesamt_km=20000.0, heute=_L_END,
    )
    assert result["verbleibende_tage"] == 0
    assert "verbleibendes_tagesbudget_km" not in result


@pytest.mark.parametrize("kwargs", [
    dict(aktueller_km=None, vertrag_start_km=10000.0, vertrag_start_datum=_L_START,
         vertrag_end_datum=_L_END, inkl_gesamt_km=20000.0, heute=_L_HEUTE),
    dict(aktueller_km=14000.0, vertrag_start_km=None, vertrag_start_datum=_L_START,
         vertrag_end_datum=_L_END, inkl_gesamt_km=20000.0, heute=_L_HEUTE),
    dict(aktueller_km=14000.0, vertrag_start_km=10000.0, vertrag_start_datum=None,
         vertrag_end_datum=_L_END, inkl_gesamt_km=20000.0, heute=_L_HEUTE),
    dict(aktueller_km=14000.0, vertrag_start_km=10000.0, vertrag_start_datum=_L_START,
         vertrag_end_datum=None, inkl_gesamt_km=20000.0, heute=_L_HEUTE),
    dict(aktueller_km=14000.0, vertrag_start_km=10000.0, vertrag_start_datum=_L_START,
         vertrag_end_datum=_L_END, inkl_gesamt_km=None, heute=_L_HEUTE),
    dict(aktueller_km=14000.0, vertrag_start_km=10000.0, vertrag_start_datum=_L_START,
         vertrag_end_datum=_L_END, inkl_gesamt_km=0.0, heute=_L_HEUTE),
    dict(aktueller_km=14000.0, vertrag_start_km=10000.0, vertrag_start_datum="nicht-iso",
         vertrag_end_datum=_L_END, inkl_gesamt_km=20000.0, heute=_L_HEUTE),
    dict(aktueller_km=14000.0, vertrag_start_km=10000.0, vertrag_start_datum=_L_END,
         vertrag_end_datum=_L_START, inkl_gesamt_km=20000.0, heute=_L_HEUTE),
])
def test_leasing_status_fehlende_oder_ungueltige_pflichtfelder_liefert_leeres_dict(kwargs):
    assert leasing_status(**kwargs) == {}


# ----- split_by_age(): Grundlage der Fahrtenbuch/History-Archivierung -------
# (siehe coordinator.py::_async_truncate_lifetime_lists()) -----------------

def test_split_by_age_teilt_nach_schwelle():
    records = [{"ts": 100}, {"ts": 50}, {"ts": 200}]
    aktuell, alt = split_by_age(records, "ts", cutoff_ts=100)
    assert aktuell == [{"ts": 100}, {"ts": 200}]
    assert alt == [{"ts": 50}]


def test_split_by_age_behaelt_reihenfolge():
    records = [{"ts": 300}, {"ts": 100}, {"ts": 400}]
    aktuell, _ = split_by_age(records, "ts", cutoff_ts=0)
    assert aktuell == records  # unveraendert, nicht neu sortiert


def test_split_by_age_fehlendes_feld_gilt_als_alt():
    records = [{"ts": 500}, {"andere_spalte": 1}]
    aktuell, alt = split_by_age(records, "ts", cutoff_ts=0)
    assert aktuell == [{"ts": 500}]
    assert alt == [{"andere_spalte": 1}]


def test_split_by_age_leere_liste():
    assert split_by_age([], "ts", cutoff_ts=100) == ([], [])


def test_split_by_age_mutiert_eingabe_nicht():
    records = [{"ts": 100}]
    split_by_age(records, "ts", cutoff_ts=0)
    assert records == [{"ts": 100}]


def test_split_by_age_ist_idempotent():
    records = [{"ts": 100}, {"ts": 50}, {"ts": 200}]
    aktuell, alt = split_by_age(records, "ts", cutoff_ts=100)
    # Erneutes Anwenden auf das "aktuell"-Ergebnis mit demselben (oder
    # einem frueheren) cutoff_ts liefert keine weiteren "alt"-Eintraege.
    aktuell2, alt2 = split_by_age(aktuell, "ts", cutoff_ts=100)
    assert aktuell2 == aktuell
    assert alt2 == []


# ----- Kernanforderung: kumulative Kennzahlen bleiben nach dem Archivieren
# alter Detail-Eintraege UNVERAENDERT -----------------------------------
#
# Simuliert eine mehrjaehrige Historie, baut die Lebenszeit-Baselines
# (siehe coordinator.py::_apply_trip_baselines()/_apply_charge_baselines())
# einmal record-fuer-record auf und zeigt:
#   1. Die Baseline-Funktionen liefern zum Zeitpunkt der vollen Historie
#      EXAKT dieselben Werte wie die alten volle-Liste-Funktionen.
#   2. Nach einem simulierten Kuerzen (split_by_age(), analog
#      _async_truncate_lifetime_lists()) liefern die Baseline-Funktionen
#      WEITERHIN dieselben Werte -- sie lesen die (jetzt kuerzere) Liste
#      gar nicht mehr.
#   3. Zum Vergleich: wuerde man (falsch) die alten volle-Liste-Funktionen
#      auf der gekuerzten Liste weiterlaufen lassen, kaeme ein ANDERES
#      (zu kleines) Ergebnis heraus -- das ist genau die Verfaelschung,
#      die die Baselines verhindern.

_JAHRE_SEKUNDEN = 3 * 365 * 86400  # simulierte Gesamtlaenge: 3 Jahre


def _synthetische_fahrten(anzahl=36):
    # Ueber 3 Jahre verteilt, abwechselnd mit exaktem Verbrauch/nur
    # delta_soc, mit/ohne Temperatur -- ein Querschnitt der echten Felder.
    fahrten = []
    for i in range(anzahl):
        ts = i * (_JAHRE_SEKUNDEN // anzahl)
        rec = {"start_ts": ts, "km": 20.0 + i}
        if i % 2 == 0:
            rec["verbrauch_kwh"] = 3.0 + (i % 5)
            rec["delta_soc"] = -(rec["verbrauch_kwh"] / 45.0 * 100.0)
        else:
            rec["delta_soc"] = -(10.0 + i % 15)
        if i % 3 == 0:
            rec["temp_start"] = -5.0 + (i % 30)
        fahrten.append(rec)
    return fahrten


def _synthetische_history(anzahl=24):
    anbieter_liste = ["EnBW", "Ionity", None, "Aral pulse"]
    history = []
    for i in range(anzahl):
        ts = i * (_JAHRE_SEKUNDEN // anzahl)
        rec = {
            "erfasst_ts": ts,
            "kwh": 10.0 + i,
            "kosten": round((10.0 + i) * 0.45, 2),
            "dauer_min": 20.0 if i % 2 == 0 else 90.0,  # abwechselnd DC/AC
            "delta_soc": 30.0 + (i % 40),
            "anbieter": anbieter_liste[i % len(anbieter_liste)],
        }
        history.append(rec)
    return history


def test_baselines_entsprechen_voller_liste_und_bleiben_nach_kuerzung_unveraendert():
    fahrten = _synthetische_fahrten()
    history = _synthetische_history()
    home_charge_pct_total = 42.0
    usable_kwh = 45.0

    # --- 1. Ausgangswerte ueber die volle Liste (alte Berechnung) ---
    cycles_voll = equivalent_full_cycles(fahrten, history, home_charge_pct_total)
    ac_dc_voll = ac_dc_breakdown(history)
    anbieter_voll = anbieter_breakdown(history)
    temp_voll = consumption_by_temp_bucket(fahrten)

    def _trip_avg_alt(fahrten):
        # Nachbau der ALTEN coordinator._trip_avg_consumption_kwh()-Formel,
        # als unabhaengige Referenz (siehe dortigen Docstring vor der
        # Baseline-Umstellung).
        values = []
        for rec in fahrten:
            v = rec.get("verbrauch_kwh")
            if v is not None:
                values.append(float(v))
                continue
            d = rec.get("delta_soc")
            if d is not None:
                values.append(max(0.0, -d) / 100.0 * usable_kwh)
        return round(sum(values) / len(values), 2) if values else None

    trip_avg_voll = _trip_avg_alt(fahrten)

    # --- 2. Baselines einmal record-fuer-record aus der VOLLEN Historie
    # aufbauen (entspricht _migrate_lifetime_baselines()) --- Hinweis:
    # equivalent_full_cycles_from_totals() wird hier bewusst NICHT mehr
    # mitgeprueft -- seine Entladeseite haengt seit 2026-09-22 am Live-SoC-
    # Ratchet, nicht mehr an dieser fahrten-Liste (siehe dedizierte Tests
    # oben, test_equivalent_full_cycles_from_totals_*).
    exact_sum, exact_count = 0.0, 0
    deltasoc_sum, deltasoc_count = 0.0, 0
    temp_totals = {}
    for rec in fahrten:
        contribution = trip_consumption_contribution(rec)
        if contribution is not None:
            kind, value = contribution
            if kind == "exact":
                exact_sum += value
                exact_count += 1
            else:
                deltasoc_sum += value
                deltasoc_count += 1
        temp_contribution = temp_bucket_contribution(rec)
        if temp_contribution is not None:
            bucket, kwh, km = temp_contribution
            entry = temp_totals.setdefault(bucket, {"sum_kwh": 0.0, "sum_km": 0.0, "count": 0})
            entry["sum_kwh"] += kwh
            entry["sum_km"] += km
            entry["count"] += 1

    charge_total = 0.0
    ac_dc_totals, anbieter_totals = {}, {}
    for rec in history:
        charge_total += charge_pct_of_history_entry(rec)
        ac_dc_totals = apply_ac_dc_delta(ac_dc_totals, rec, 1)
        anbieter_totals = apply_anbieter_delta(anbieter_totals, rec, 1)

    # --- 3. Baseline-Ergebnisse muessen den Ausgangswerten entsprechen ---
    assert ac_dc_breakdown_from_totals(ac_dc_totals) == ac_dc_voll
    assert anbieter_breakdown_from_totals(anbieter_totals) == anbieter_voll
    assert consumption_by_temp_bucket_from_totals(temp_totals) == temp_voll
    assert trip_avg_consumption_kwh_from_totals(
        exact_sum, exact_count, deltasoc_sum, deltasoc_count, usable_kwh
    ) == trip_avg_voll

    # --- 4. Simuliertes Kuerzen: nur die juengere Haelfte bleibt in der
    # "heissen" Liste, der Rest waere jetzt im Archiv ---
    cutoff = _JAHRE_SEKUNDEN // 2
    fahrten_aktuell, fahrten_alt = split_by_age(fahrten, "start_ts", cutoff)
    history_aktuell, history_alt = split_by_age(history, "erfasst_ts", cutoff)
    assert fahrten_alt and history_alt  # Testaufbau: tatsaechlich etwas gekuerzt

    # --- 5. Baseline-Ergebnisse sind UNVERAENDERT -- sie haengen nicht an
    # der (jetzt kuerzeren) Liste, sondern an den bereits berechneten Summen ---
    assert ac_dc_breakdown_from_totals(ac_dc_totals) == ac_dc_voll
    assert anbieter_breakdown_from_totals(anbieter_totals) == anbieter_voll
    assert consumption_by_temp_bucket_from_totals(temp_totals) == temp_voll
    assert trip_avg_consumption_kwh_from_totals(
        exact_sum, exact_count, deltasoc_sum, deltasoc_count, usable_kwh
    ) == trip_avg_voll

    # --- 6. Gegenprobe: die ALTEN volle-Liste-Funktionen auf der jetzt
    # gekuerzten Liste weiterlaufen zu lassen, waere FALSCH -- sie liefern
    # ein anderes (zu kleines) Ergebnis. Das ist die Verfaelschung, die
    # Aufgabe 2 verhindern soll.
    cycles_gekuerzt = equivalent_full_cycles(fahrten_aktuell, history_aktuell, home_charge_pct_total)
    assert cycles_gekuerzt != cycles_voll
    assert ac_dc_breakdown(history_aktuell) != ac_dc_voll
    assert anbieter_breakdown(history_aktuell) != anbieter_voll


def test_split_by_age_idempotent_auf_bereits_gekuerzter_liste():
    # Zweiter taeglicher Lauf ohne neu hinzugekommene alte Eintraege darf
    # nichts mehr veraendern (siehe _async_truncate_lifetime_lists()).
    fahrten = _synthetische_fahrten()
    cutoff = _JAHRE_SEKUNDEN // 2
    aktuell, _ = split_by_age(fahrten, "start_ts", cutoff)
    aktuell2, alt2 = split_by_age(aktuell, "start_ts", cutoff)
    assert aktuell2 == aktuell
    assert alt2 == []


# ----- add_months()/wartung_festes_datum_fortschreiben(): Kalendermonate --

def test_add_months_kappt_auf_monatsende_nicht_leapyear():
    # 2026 ist kein Schaltjahr -- Februar hat nur 28 Tage.
    assert add_months(date(2026, 1, 31), 1) == date(2026, 2, 28)


def test_add_months_kappt_auf_monatsende_leapyear():
    # 2028 ist ein Schaltjahr -- Februar hat 29 Tage.
    assert add_months(date(2028, 1, 31), 1) == date(2028, 2, 29)


def test_add_months_kappt_auf_kuerzeren_monat():
    assert add_months(date(2026, 3, 31), 1) == date(2026, 4, 30)


def test_add_months_ganze_jahre_bleibt_exakt():
    assert add_months(date(2029, 7, 15), 24) == date(2031, 7, 15)


def test_add_months_ueberschreitet_jahresgrenze():
    assert add_months(date(2026, 1, 15), 13) == date(2027, 2, 15)


def test_wartung_festes_datum_fortschreiben_verschiebt_ab_erledigt_monat():
    # Das im Prompt genannte Beispiel: faellig 07/29, Intervall 24 Monate,
    # erledigt 09/29 -> naechste Faelligkeit 09/31 (Takt ab Erledigt-Monat,
    # nicht ab dem alten festen Datum).
    result = wartung_festes_datum_fortschreiben(
        festes_datum="2029-07-15", zeit_intervall_monate=24, erledigt_datum="2029-09-01",
    )
    assert result == "2031-09-01"


def test_wartung_festes_datum_fortschreiben_verfrueht_erledigt_zieht_takt_vor():
    # Bewusste Entscheidung: eine VERFRUEHTE Erledigung (Monate vor dem
    # eigentlichen festen Termin) zieht die naechste Faelligkeit ebenso
    # nach vorne, statt den urspruenglichen Rhythmus beizubehalten.
    result = wartung_festes_datum_fortschreiben(
        festes_datum="2029-07-15", zeit_intervall_monate=24, erledigt_datum="2029-06-01",
    )
    assert result == "2031-06-01"


def test_wartung_festes_datum_fortschreiben_ohne_intervall_bleibt_unveraendert():
    assert wartung_festes_datum_fortschreiben(
        festes_datum="2029-07-15", zeit_intervall_monate=None, erledigt_datum="2029-06-01",
    ) is None


def test_wartung_festes_datum_fortschreiben_ohne_festes_datum_liefert_none():
    assert wartung_festes_datum_fortschreiben(
        festes_datum=None, zeit_intervall_monate=24, erledigt_datum="2029-06-01",
    ) is None


# ----- wartung_status()/wartung_uebersicht(): Fahrzeugwartung -------------

def test_wartung_status_nur_km_kriterium():
    result = wartung_status(
        aktueller_km=10000.0, km_pro_tag=100.0,
        last_done={"km": 10000.0}, km_intervall=5000.0,
        zeit_intervall_monate=None, festes_datum=None, heute="2026-01-01",
    )
    assert result["status"] == "ok"
    assert result["rest_km"] == 5000.0
    assert result["naechste_quelle"] == "km"
    assert result["rest_tage"] == 50
    assert result["faellig_datum"] == "2026-02-20"


def test_wartung_status_nur_zeit_kriterium():
    result = wartung_status(
        aktueller_km=None, km_pro_tag=None,
        last_done={"datum": "2026-01-01"}, km_intervall=None,
        zeit_intervall_monate=1, festes_datum=None, heute="2026-01-01",
    )
    assert result["status"] == "ok"
    assert result["naechste_quelle"] == "zeit"
    # add_months(2026-01-01, 1) = 2026-02-01, echter Kalendersprung (Januar
    # hat 31 Tage) -- keine 30-Tage-Naeherung.
    assert result["rest_tage"] == 31
    assert result["faellig_datum"] == "2026-02-01"
    assert "rest_km" not in result


def test_wartung_status_nur_festes_datum_kriterium_ohne_last_done():
    # festes_datum braucht KEIN last_done (bereits bekannter Termin).
    result = wartung_status(
        aktueller_km=None, km_pro_tag=None, last_done=None,
        km_intervall=None, zeit_intervall_monate=None,
        festes_datum="2026-03-01", heute="2026-01-01",
    )
    assert result["status"] == "ok"
    assert result["naechste_quelle"] == "fest"
    assert result["rest_tage"] == 59
    assert result["faellig_datum"] == "2026-03-01"


def test_wartung_status_kombiniert_km_gewinnt_wenn_frueher():
    result = wartung_status(
        aktueller_km=10000.0, km_pro_tag=100.0,
        last_done={"km": 10000.0, "datum": "2026-01-01"},
        km_intervall=1000.0,  # rest_km=1000, /100 pro Tag = 10 Tage -> 2026-01-11
        zeit_intervall_monate=2,  # add_months(2026-01-01, 2) = 2026-03-01, 59 Tage entfernt
        festes_datum=None, heute="2026-01-01",
    )
    assert result["naechste_quelle"] == "km"
    assert result["rest_tage"] == 10
    assert result["faellig_datum"] == "2026-01-11"
    assert result["status"] == "bald_faellig"
    assert result["rest_km"] == 1000.0


def test_wartung_status_kombiniert_zeit_gewinnt_wenn_frueher():
    result = wartung_status(
        aktueller_km=10000.0, km_pro_tag=10.0,
        last_done={"km": 10000.0, "datum": "2025-12-31"},
        km_intervall=1000.0,  # rest_km=1000, /10 pro Tag = 100 Tage -> weit weg
        zeit_intervall_monate=1,  # add_months(2025-12-31, 1) = 2026-01-31, nur 30 Tage entfernt
        festes_datum=None, heute="2026-01-01",
    )
    assert result["naechste_quelle"] == "zeit"
    assert result["rest_tage"] == 30
    assert result["faellig_datum"] == "2026-01-31"
    assert result["status"] == "bald_faellig"
    assert result["rest_km"] == 1000.0  # bleibt als Zusatzinfo erhalten


@pytest.mark.parametrize("km_pro_tag", [0.0, None])
def test_wartung_status_km_pro_tag_null_faellt_auf_zeitkriterium_zurueck(km_pro_tag):
    result = wartung_status(
        aktueller_km=10000.0, km_pro_tag=km_pro_tag,
        last_done={"km": 10000.0, "datum": "2026-01-01"},
        km_intervall=500.0, zeit_intervall_monate=1,
        festes_datum=None, heute="2026-01-01",
    )
    assert result["naechste_quelle"] == "zeit"
    assert result["rest_tage"] == 31  # add_months(2026-01-01, 1) = 2026-02-01
    assert result["status"] == "ok"
    assert result["rest_km"] == 500.0  # Restkilometer bleiben bekannt ...


@pytest.mark.parametrize("km_pro_tag", [0.0, None])
def test_wartung_status_km_pro_tag_null_und_nur_km_kriterium_nutzt_km_schwelle(km_pro_tag):
    # Ohne jedes Zeit-vergleichbare Kriterium faellt die Entscheidung auf
    # die km-Schwelle zurueck -- kein Prognosedatum, keine ZeroDivisionError.
    result = wartung_status(
        aktueller_km=10000.0, km_pro_tag=km_pro_tag,
        last_done={"km": 10000.0}, km_intervall=500.0,
        zeit_intervall_monate=None, festes_datum=None, heute="2026-01-01",
        bald_faellig_km=1000.0,
    )
    assert result["status"] == "bald_faellig"  # rest_km=500 <= 1000
    assert result["naechste_quelle"] == "km"
    assert result["rest_km"] == 500.0
    assert "rest_tage" not in result
    assert "faellig_datum" not in result


def test_wartung_status_ueberfaellig():
    result = wartung_status(
        aktueller_km=None, km_pro_tag=None, last_done=None,
        km_intervall=None, zeit_intervall_monate=None,
        festes_datum="2025-12-01", heute="2026-01-01",
    )
    assert result["status"] == "ueberfaellig"
    assert result["rest_tage"] == -31


def test_wartung_status_bald_faellig_schwelle_grenzfall():
    genau_an_schwelle = wartung_status(
        aktueller_km=None, km_pro_tag=None, last_done=None,
        km_intervall=None, zeit_intervall_monate=None,
        festes_datum="2026-01-11", heute="2026-01-01", bald_faellig_tage=10,
    )
    assert genau_an_schwelle["rest_tage"] == 10
    assert genau_an_schwelle["status"] == "bald_faellig"

    knapp_darueber = wartung_status(
        aktueller_km=None, km_pro_tag=None, last_done=None,
        km_intervall=None, zeit_intervall_monate=None,
        festes_datum="2026-01-12", heute="2026-01-01", bald_faellig_tage=10,
    )
    assert knapp_darueber["rest_tage"] == 11
    assert knapp_darueber["status"] == "ok"


def test_wartung_status_kein_last_done_nur_festes_datum_greift():
    # km_intervall/zeit_intervall_monate sind gesetzt, aber ohne last_done
    # unbrauchbar -- nur festes_datum liefert ein Ergebnis.
    result = wartung_status(
        aktueller_km=10000.0, km_pro_tag=50.0, last_done=None,
        km_intervall=1000.0, zeit_intervall_monate=36,
        festes_datum="2026-02-01", heute="2026-01-01",
    )
    assert result["naechste_quelle"] == "fest"
    assert "rest_km" not in result


def test_wartung_status_kein_last_done_und_kein_festes_datum_liefert_unbekannt():
    result = wartung_status(
        aktueller_km=10000.0, km_pro_tag=50.0, last_done=None,
        km_intervall=1000.0, zeit_intervall_monate=36,
        festes_datum=None, heute="2026-01-01",
    )
    assert result == {"status": "unbekannt"}


def test_wartung_status_ganz_ohne_kriterien_liefert_unbekannt():
    result = wartung_status(
        aktueller_km=10000.0, km_pro_tag=50.0, last_done={"km": 9000.0, "datum": "2026-01-01"},
        km_intervall=None, zeit_intervall_monate=None, festes_datum=None, heute="2026-01-01",
    )
    assert result == {"status": "unbekannt"}


def test_wartung_uebersicht_leere_liste_liefert_leeres_dict():
    assert wartung_uebersicht([], 10000.0, 50.0, "2026-01-01") == {}


def test_wartung_uebersicht_zaehlt_nur_aktive_punkte_und_findet_naechste():
    punkte = [
        {"id": 1, "name": "OK-Punkt", "festes_datum": "2027-01-01"},
        {"id": 2, "name": "Bald faellig", "festes_datum": "2026-01-15"},
        {"id": 3, "name": "Ueberfaellig, wenig", "festes_datum": "2025-12-27"},  # -5 Tage
        {"id": 4, "name": "Ueberfaellig, viel", "festes_datum": "2025-12-12"},  # -20 Tage, dringender
        {"id": 5, "name": "Inaktiv ueberfaellig", "festes_datum": "2025-01-01", "aktiv": False},
        {"id": 6, "name": "Unbekannt"},
    ]
    result = wartung_uebersicht(punkte, 10000.0, 50.0, "2026-01-01")
    assert len(result["punkte"]) == 6
    assert result["anzahl_bald_faellig"] == 1
    assert result["anzahl_ueberfaellig"] == 2  # Punkt 5 (inaktiv) zaehlt nicht mit
    assert result["naechste"]["id"] == 4  # am staerksten ueberfaellig gewinnt gegen Punkt 3
    # Rohfelder des Eingabepunkts bleiben im Ergebnis erhalten.
    assert result["naechste"]["name"] == "Ueberfaellig, viel"


def test_wartung_uebersicht_ohne_jede_dringlichkeit_liefert_keine_naechste():
    punkte = [{"id": 1, "name": "Alles gut", "festes_datum": "2030-01-01"}]
    result = wartung_uebersicht(punkte, 10000.0, 50.0, "2026-01-01")
    assert result["anzahl_bald_faellig"] == 0
    assert result["anzahl_ueberfaellig"] == 0
    assert result["naechste"] is None


def test_wartung_uebersicht_reminder_override_loest_frueher_bald_faellig_aus():
    # Globaler Standard (bald_faellig_tage=30) wuerde bei 40 Tagen Rest noch
    # "ok" liefern -- der Punkt-eigene reminder_tage=45 ueberschreibt das.
    punkte = [{
        "id": 1, "name": "Mit Override", "festes_datum": "2026-02-10",  # 40 Tage ab 2026-01-01
        "reminder_tage": 45,
    }]
    result = wartung_uebersicht(punkte, 10000.0, 50.0, "2026-01-01", bald_faellig_tage=30.0)
    assert result["punkte"][0]["status"] == "bald_faellig"
    assert result["anzahl_bald_faellig"] == 1


def test_wartung_uebersicht_ohne_reminder_override_nutzt_globalen_standard():
    # Derselbe Punkt OHNE reminder_tage-Override bleibt beim globalen
    # Standard (30 Tage) -- 40 Tage Rest sind dann noch "ok".
    punkte = [{"id": 1, "name": "Ohne Override", "festes_datum": "2026-02-10"}]
    result = wartung_uebersicht(punkte, 10000.0, 50.0, "2026-01-01", bald_faellig_tage=30.0)
    assert result["punkte"][0]["status"] == "ok"
    assert result["anzahl_bald_faellig"] == 0


def test_wartung_uebersicht_reminder_km_override():
    punkte = [{
        "id": 1, "name": "km-Override", "km_intervall": 1000.0,
        "last_done": {"km": 9000.0}, "reminder_km": 1500.0,
    }]
    # rest_km = 9000+1000-10000 = 0 -> ueberfaellig so oder so, also ein
    # klareres Beispiel mit rest_km=500 gegen einen ANGEHOBENEN Schwellwert:
    punkte[0]["last_done"]["km"] = 9500.0
    result = wartung_uebersicht(punkte, 10000.0, None, "2026-01-01", bald_faellig_km=200.0)
    # rest_km = 9500+1000-10000 = 500 -- globaler Standard (200) waere "ok",
    # der Punkt-eigene reminder_km=1500 macht daraus "bald_faellig".
    assert result["punkte"][0]["rest_km"] == 500.0
    assert result["punkte"][0]["status"] == "bald_faellig"


def test_kurzer_soc_dip_mit_rueckkehr_startet_keine_ladung():
    # Produktionsfall 2026-09-29: SoC stand auf 79%, fiel fuer 2.5s auf 74%
    # (Wach-Fenster-Glitch) und kehrte auf 78/79% zurueck -- keine Ladung.
    det = ChargeDetector(usable_kwh=50, start_delta=2.0, idle_timeout_s=600)
    samples = [
        ChargeSample(ts=0.0, soc=79.0, home_charging=False),
        ChargeSample(ts=6000.0, soc=74.0, home_charging=False),
        ChargeSample(ts=6002.5, soc=78.0, home_charging=False),
        ChargeSample(ts=6005.0, soc=79.0, home_charging=False),
        ChargeSample(ts=6072.0, soc=79.0, home_charging=False),
        ChargeSample(ts=7000.0, soc=79.0, home_charging=False),
    ]
    assert run(det, samples) == []
    assert not det.active


def test_echte_ladung_nach_dip_wird_weiter_erkannt():
    det = ChargeDetector(usable_kwh=50, start_delta=2.0, idle_timeout_s=9999)
    ev = run(det, stream([60, 62, 70, 80, 78], start_ts=0, step=600))
    assert ev and (ev[0].soc_start, ev[0].soc_end) == (60, 80)


def _grobe_meldungen(start_soc, stufen, abstaende_s, ticks_s=60):
    """Echte Meldungen (fresh=True) in Stufen, dazwischen 60-s-Ticks mit
    unveraendertem SoC (fresh=False) -- wie coordinator._periodic_check()."""
    out = [ChargeSample(ts=0.0, soc=start_soc, home_charging=False)]
    ts, soc = 0.0, start_soc
    for delta, gap in zip(stufen, abstaende_s, strict=True):
        t = ts + ticks_s
        while t < ts + gap:
            out.append(ChargeSample(ts=t, soc=soc, home_charging=False, fresh=False))
            t += ticks_s
        ts += gap
        soc += delta
        out.append(ChargeSample(ts=ts, soc=soc, home_charging=False))
    return out, ts, soc


def test_grob_meldender_cloud_soc_in_stufen_wird_trotz_ticks_erkannt():
    # Issue #56: DC-Schnellladung, SoC in Stufen +14..+4 pp alle 3-5 min, dazwischen
    # 60-s-Ticks mit unveraendertem Wert. Ohne ChargeSample.fresh zog jeder Tick den
    # Zeit-Anker nach, jede Stufe sah wie ein Sprung in <= 60 s aus.
    det = ChargeDetector(usable_kwh=58, charge_efficiency=0.88, start_delta=3.0, noise=0.5,
                         drop_ends=1.0, idle_timeout_s=600)
    samples, ts, soc = _grobe_meldungen(
        34.0, [14, 5, 7, 5, 5, 6, 4], [240, 180, 240, 300, 180, 240, 300])
    # Ladeende: nur noch Ticks, bis idle_timeout_s greift
    samples += [ChargeSample(ts=ts + 60 * i, soc=soc, home_charging=False, fresh=False)
                for i in range(1, 12)]
    ev = run(det, samples)
    assert len(ev) == 1
    assert (ev[0].soc_start, ev[0].soc_end) == (34.0, 80.0)


def test_tick_ohne_neue_meldung_aendert_anker_ts_nicht():
    det = ChargeDetector(usable_kwh=58)
    det.update(ChargeSample(ts=0.0, soc=50.0, home_charging=False))
    det.update(ChargeSample(ts=60.0, soc=50.0, home_charging=False, fresh=False))
    assert det.get_state()["anchor_ts"] == 0.0
    det.update(ChargeSample(ts=120.0, soc=50.0, home_charging=False))
    assert det.get_state()["anchor_ts"] == 120.0


def test_glitch_nach_dip_bleibt_mit_fresh_ticks_abgewiesen():
    # Vorfall 2026-09-29 mit zwischengeschalteten Ticks: Dip und Rueckkehr sind
    # echte Meldungen im Abstand von 2.5 s -> weiterhin Sensor-Glitch.
    det = ChargeDetector(usable_kwh=50, start_delta=2.0, idle_timeout_s=600)
    samples = [
        ChargeSample(ts=0.0, soc=79.0, home_charging=False),
        ChargeSample(ts=6000.0, soc=74.0, home_charging=False),
        ChargeSample(ts=6002.5, soc=78.0, home_charging=False),
        ChargeSample(ts=6060.0, soc=78.0, home_charging=False, fresh=False),
        ChargeSample(ts=6120.0, soc=78.0, home_charging=False, fresh=False),
    ]
    assert run(det, samples) == []
    assert not det.active


def test_feine_soc_quelle_unveraendert_mit_ticks():
    det = ChargeDetector(usable_kwh=58, start_delta=3.0, idle_timeout_s=600)
    samples = []
    ts = 0.0
    for soc in [60, 61, 62, 63, 64, 65, 66, 67, 68]:
        samples.append(ChargeSample(ts=ts, soc=float(soc), home_charging=False))
        samples.append(ChargeSample(ts=ts + 60, soc=float(soc), home_charging=False, fresh=False))
        ts += 120
    samples += [ChargeSample(ts=ts + 60 * i, soc=68.0, home_charging=False, fresh=False)
                for i in range(1, 12)]
    ev = run(det, samples)
    assert len(ev) == 1 and (ev[0].soc_start, ev[0].soc_end) == (60.0, 68.0)


def test_verwerfung_startschritt_wird_gemeldet_und_geleert():
    det = ChargeDetector(usable_kwh=50, start_delta=2.0, idle_timeout_s=600)
    run(det, [
        ChargeSample(ts=0.0, soc=79.0, home_charging=False),
        ChargeSample(ts=6000.0, soc=74.0, home_charging=False),
        ChargeSample(ts=6002.5, soc=78.0, home_charging=False),
    ])
    rej = det.pop_rejections()
    assert len(rej) == 1
    assert (rej[0]["stelle"], rej[0]["soc_von"], rej[0]["soc_bis"]) == ("start", 74.0, 78.0)
    assert rej[0]["kw"] > rej[0]["limit_kw"]
    assert det.pop_rejections() == []


def test_verwerfung_schrittcheck_wird_gemeldet():
    det = ChargeDetector(usable_kwh=50, start_delta=2.0, idle_timeout_s=9999)
    run(det, stream([60, 62, 64], start_ts=0, step=600))
    assert det.active and det.pop_rejections() == []
    det.update(ChargeSample(ts=1202.0, soc=90.0, home_charging=False))
    rej = det.pop_rejections()
    assert [(r["stelle"], r["soc_von"], r["soc_bis"]) for r in rej] == [("schritt", 64.0, 90.0)]


def test_verwerfung_session_rate_wird_gemeldet():
    # Einzelschritte plausibel (60->63 ueber 1 h), aber die integrierte Leistung
    # (100 kW) ergibt eine unmoegliche Gesamtrate -> Verwerfung in _finalize().
    det = ChargeDetector(usable_kwh=50, start_delta=2.0, idle_timeout_s=9999, max_plausible_charge_kw=20.0)
    det.update(ChargeSample(ts=0.0, soc=60.0, home_charging=False, power_kw=100.0))
    det.update(ChargeSample(ts=3600.0, soc=63.0, home_charging=False, power_kw=100.0))
    assert det.active
    det.update(ChargeSample(ts=7000.0, soc=63.0, home_charging=False, power_kw=100.0))
    assert det.update(ChargeSample(ts=7100.0, soc=60.0, home_charging=False, power_kw=0.0)) is None
    rej = det.pop_rejections()
    assert [(r["stelle"], r["soc_von"], r["soc_bis"]) for r in rej] == [("session", 60.0, 63.0)]


def test_rejection_throttle_dedupe_und_intervall():
    th = RejectionThrottle(min_interval_s=600.0)
    r = {"stelle": "schritt", "soc_von": 64.0, "soc_bis": 90.0}
    assert th.allow(r, 0.0)
    assert not th.allow(r, 60.0)  # gleiche Verwerfung (Tick-Wiederholung)
    r2 = {"stelle": "schritt", "soc_von": 64.0, "soc_bis": 91.0}
    assert not th.allow(r2, 120.0)  # andere Werte, aber < 600 s je Stelle
    assert th.allow(r2, 700.0)
    assert th.allow({"stelle": "start", "soc_von": 1.0, "soc_bis": 9.0}, 710.0)  # andere Stelle


def test_format_rejection_text():
    txt = format_rejection({"stelle": "start", "soc_von": 34.0, "soc_bis": 48.0,
                            "dt_s": 60.0, "kw": 553.7, "limit_kw": 150.0})
    assert txt == "Start: SoC 34->48%, 60 s, ~554 kW > 150 kW, verworfen"
    inf = format_rejection({"stelle": "session", "soc_von": 10.0, "soc_bis": 50.0,
                            "dt_s": 0.0, "kw": float("inf"), "limit_kw": 150.0})
    assert "unendlich kW" in inf


def test_tankerkoenig_meldung_erst_nach_karenzzeit():
    # Start-Rennen: Sensoren noch ohne State -> vor Ablauf der Karenzzeit
    # keine Meldung.
    assert tankerkoenig_should_notify(False, False, False) is False
    assert tankerkoenig_should_notify(False, False, True) is True


def test_tankerkoenig_meldung_nur_einmal_und_nie_mit_preis():
    assert tankerkoenig_should_notify(False, True, True) is False
    assert tankerkoenig_should_notify(True, False, True) is False


def test_watt_to_kw_normalfall_und_null():
    assert watt_to_kw(6100) == 6.1
    assert watt_to_kw(6100.0) == pytest.approx(6.1)
    assert watt_to_kw(0) == 0.0


def test_watt_to_kw_fehlende_oder_ungueltige_werte():
    assert watt_to_kw(None) is None
    assert watt_to_kw("6100") is None
    assert watt_to_kw(True) is None
    assert watt_to_kw(float("nan")) is None
    assert watt_to_kw(float("inf")) is None


def test_watt_to_kw_negativ_wird_auf_null_begrenzt():
    assert watt_to_kw(-50) == 0.0


def test_wh_to_kwh_umrechnung_und_ungueltig():
    assert wh_to_kwh(250.0) == 0.25
    assert wh_to_kwh(0) == 0.0
    assert wh_to_kwh(None) is None
    assert wh_to_kwh(False) is None
    # anders als watt_to_kw() keine Begrenzung nach unten
    assert wh_to_kwh(-1000) == -1.0


def _sess(created, finished="2026-10-03T12:00:00+02:00", vehicle="eRifter", energy=10.0, price=2.0):
    return {"created": created, "finished": finished, "vehicle": vehicle, "chargedEnergy": energy, "price": price}


def test_parse_evcc_timestamp_nanosekunden_und_ungueltig():
    assert parse_evcc_timestamp("2026-10-03T10:45:57.530763933+02:00") == pytest.approx(1791017157.530763)
    assert parse_evcc_timestamp(None) is None
    assert parse_evcc_timestamp("kaputt") is None
    # Go-Nullzeit (laufende Session) ist ein gueltiger, aber <= 0 Epoch
    assert parse_evcc_timestamp("0001-01-01T00:00:00Z") < 0


def test_wasserzeichen_alle_sessions_neuer():
    sessions = [_sess("2026-10-01T10:00:00+02:00", energy=5), _sess("2026-10-02T10:00:00+02:00", energy=7, price=1)]
    wm, kwh, cost = accumulate_new_sessions(sessions, {}, {}, {})
    assert kwh == {"eRifter": 12.0} and cost == {"eRifter": 3.0}
    assert wm["eRifter"] == parse_evcc_timestamp("2026-10-02T10:00:00+02:00")


def test_wasserzeichen_alle_sessions_aelter_zaehlt_nichts():
    sessions = [_sess("2026-10-01T10:00:00+02:00")]
    wm0 = {"eRifter": parse_evcc_timestamp("2026-10-02T00:00:00+02:00")}
    wm, kwh, cost = accumulate_new_sessions(sessions, wm0, {"eRifter": 50.0}, {"eRifter": 9.0})
    assert kwh == {"eRifter": 50.0} and cost == {"eRifter": 9.0} and wm == wm0


def test_wasserzeichen_gemischt_und_idempotent():
    sessions = [_sess("2026-10-01T10:00:00+02:00", energy=5), _sess("2026-10-03T10:00:00+02:00", energy=7)]
    wm0 = {"eRifter": parse_evcc_timestamp("2026-10-02T00:00:00+02:00")}
    wm, kwh, _ = accumulate_new_sessions(sessions, wm0, {"eRifter": 100.0}, {})
    assert kwh["eRifter"] == 107.0
    wm2, kwh2, _ = accumulate_new_sessions(sessions, wm, kwh, {})
    assert kwh2 == kwh and wm2 == wm


def test_wasserzeichen_leere_liste_und_eingabe_unveraendert():
    acc = {"eRifter": 3.0}
    wm, kwh, cost = accumulate_new_sessions([], {}, acc, {})
    assert kwh == {"eRifter": 3.0} and wm == {} and cost == {}
    assert acc == {"eRifter": 3.0}


def test_wasserzeichen_robust_bei_fehlendem_created_und_fahrzeug():
    sessions = [
        {"vehicle": "eRifter", "finished": "2026-10-03T12:00:00+02:00", "chargedEnergy": 9},  # kein created
        {"created": "murks", "finished": "2026-10-03T12:00:00+02:00", "vehicle": "eRifter", "chargedEnergy": 9},
        _sess("2026-10-01T10:00:00+02:00", vehicle=""),
        "kein dict",
        _sess("2026-10-01T10:00:00+02:00", energy="x", price=None),
    ]
    wm, kwh, cost = accumulate_new_sessions(sessions, {}, {}, {})
    assert kwh == {"eRifter": 0.0} and cost == {"eRifter": 0.0}


def test_wasserzeichen_laufende_session_wird_nicht_eingefroren():
    laufend = _sess("2026-10-03T10:00:00+02:00", finished="0001-01-01T00:00:00Z", energy=4)
    wm, kwh, _ = accumulate_new_sessions([laufend], {}, {}, {})
    assert kwh == {} and wm == {}
    assert open_session_sums([laufend], wm) == {"eRifter": {"chargedEnergy": 4.0, "cost": 2.0}}
    # nach Ende wird sie gezaehlt und taucht nicht mehr als "offen" auf
    fertig = dict(laufend, finished="2026-10-03T12:00:00+02:00", chargedEnergy=11)
    wm, kwh, _ = accumulate_new_sessions([fertig], wm, kwh, {})
    assert kwh == {"eRifter": 11.0}
    assert open_session_sums([fertig], wm) == {}


def test_wasserzeichen_pro_fahrzeug_getrennt():
    sessions = [
        _sess("2026-10-01T10:00:00+02:00", vehicle="A", energy=1),
        _sess("2026-10-02T10:00:00+02:00", vehicle="B", energy=2),
    ]
    wm, kwh, _ = accumulate_new_sessions(sessions, {}, {}, {})
    assert kwh == {"A": 1.0, "B": 2.0}
    assert set(wm) == {"A", "B"}


def test_wasserzeichen_summe_bleibt_trotz_herausfallender_sessions():
    # Kern von Issue #5: evccs Log verliert die aelteste Session -- die
    # persistierte Summe darf nicht sinken.
    s1, s2, s3 = (_sess(f"2026-10-0{d}T10:00:00+02:00", energy=10) for d in (1, 2, 3))
    wm, kwh, _ = accumulate_new_sessions([s1, s2], {}, {}, {})
    assert kwh["eRifter"] == 20.0
    wm, kwh, _ = accumulate_new_sessions([s2, s3], wm, kwh, {})
    assert kwh["eRifter"] == 30.0


def test_session_totals_since_filter_und_baseline_reparatur_beispiel():
    sessions = [
        _sess("2026-09-01T10:00:00+02:00", energy=100, price=20),
        _sess("2026-10-01T10:00:00+02:00", energy=10, price=2),
        _sess("2026-10-02T10:00:00+02:00", energy=5, price=1),
    ]
    since = parse_evcc_timestamp("2026-09-27T00:00:00+02:00")
    assert session_totals_since(sessions, "eRifter", None) == (115.0, 23.0)
    assert session_totals_since(sessions, "eRifter", since) == (15.0, 3.0)
    assert session_totals_since(sessions, "anderes", since) == (0.0, 0.0)


def _rec(start_ts=None, erfasst_ts=0, kosten=1.0, kwh=1.0, preis=0.5):
    rec = {"erfasst_ts": erfasst_ts, "kosten": kosten, "kwh": kwh, "preis_kwh": preis}
    if start_ts is not None:
        rec["start_ts"] = start_ts
    return rec


def test_charge_ts_fallback_und_ungueltig():
    assert charge_ts({"start_ts": 5, "erfasst_ts": 9}) == 5.0
    assert charge_ts({"erfasst_ts": 9}) == 9.0
    assert charge_ts({"start_ts": None, "erfasst_ts": 9}) == 9.0
    assert charge_ts({"start_ts": True}) is None
    assert charge_ts({}) is None


def test_latest_charge_nachgetragener_aelterer_eintrag_vorn_in_der_liste():
    # history ist "neuester ERFASSTER zuerst" -- der aeltere Nachtrag steht vorn.
    nachtrag = _rec(start_ts=1000, erfasst_ts=9000, preis=0.99)
    echte_letzte = _rec(start_ts=5000, erfasst_ts=5100, preis=0.40)
    assert latest_charge([nachtrag, echte_letzte]) is echte_letzte


def test_latest_charge_ohne_start_ts_faellt_auf_erfasst_ts_zurueck():
    manuell = _rec(erfasst_ts=7000)
    mit_start = _rec(start_ts=6000, erfasst_ts=6100)
    assert latest_charge([mit_start, manuell]) is manuell


def test_latest_charge_gleichstand_entscheidet_erfasst_ts():
    a = _rec(start_ts=100, erfasst_ts=200)
    b = _rec(start_ts=100, erfasst_ts=300)
    assert latest_charge([a, b]) is b
    assert latest_charge([b, a]) is b


def test_latest_charge_leer_und_ohne_zeitangabe():
    assert latest_charge([]) is None
    assert latest_charge([{"kwh": 1}, "kein dict"]) is None


def test_period_key_und_start_roundtrip_iso_woche():
    d = date(2026, 1, 1)  # Donnerstag -> ISO-Woche 1/2026
    assert period_key_for_date("week", d) == "2026-W01"
    assert period_key_for_date("week", date(2027, 1, 1)) == "2026-W53"  # Jahreswechsel-Woche
    assert period_start_date("week", "2026-W01") == date(2025, 12, 29)
    assert period_start_date("month", "2026-10") == date(2026, 10, 1)
    assert period_start_date("year", "2026") == date(2026, 1, 1)
    assert period_start_date("day", "kaputt") is None


def test_previous_period_date_grenzen():
    assert previous_period_date("day", date(2026, 3, 1)) == date(2026, 2, 28)
    assert previous_period_date("month", date(2026, 1, 15)) == date(2025, 12, 31)
    assert previous_period_date("year", date(2026, 6, 1)) == date(2025, 12, 31)
    assert period_key_for_date("week", previous_period_date("week", date(2026, 1, 3))) == "2025-W52"


def _to_date(ts):
    return date.fromtimestamp(ts)


def test_charges_sum_in_period_verschiedene_monate_und_nachtrag():
    def ts(y, m, d):
        return datetime(y, m, d, 12, 0).timestamp()

    history = [
        _rec(start_ts=ts(2026, 10, 2), erfasst_ts=ts(2026, 10, 2), kosten=10.0, kwh=20.0),
        _rec(start_ts=ts(2026, 8, 15), erfasst_ts=ts(2026, 10, 3), kosten=30.0, kwh=60.0),  # Nachtrag
        _rec(erfasst_ts=ts(2026, 10, 1), kosten=5.0, kwh=10.0),  # ohne start_ts -> erfasst_ts
        {"erfasst_ts": ts(2026, 10, 1), "start_ts": ts(2026, 10, 1), "kosten": "kaputt"},
    ]
    assert charges_sum_in_period(history, "kosten", "month", "2026-10", _to_date) == 15.0
    assert charges_sum_in_period(history, "kosten", "month", "2026-08", _to_date) == 30.0
    assert charges_sum_in_period(history, "kwh", "year", "2026", _to_date) == 90.0
    assert charges_sum_in_period(history, "kosten", "day", "2026-10-02", _to_date) == 10.0
    assert charges_sum_in_period([], "kosten", "month", "2026-10", _to_date) == 0.0


def test_split_period_baseline_entry_zerlegt_und_begrenzt():
    day0 = lambda d: float(__import__("datetime").datetime.combine(d, __import__("datetime").time.min).timestamp())  # noqa: E731
    start = day0(date(2026, 10, 3))
    history = [{"erfasst_ts": start + 100, "kosten": 30.0}, {"erfasst_ts": start - 100, "kosten": 100.0}]
    entry = {"key": "2026-10-03", "cost": 100.0, "prev": 100.0}
    out = split_period_baseline_entry(entry, "cost", "kosten", "day", history, 130.0, day0)
    assert out["cost"] == 0.0  # 100 - (130 - 30)
    assert out["prev"] == 0.0  # 100 - 100 (gestern erfasst)
    assert entry == {"key": "2026-10-03", "cost": 100.0, "prev": 100.0}  # Eingabe unveraendert
    # nie negativ
    out2 = split_period_baseline_entry({"key": "2026-10-03", "cost": 5.0}, "cost", "kosten", "day", history, 500.0, day0)
    assert out2["cost"] == 0.0


def test_wartung_status_ueberlauf_bei_winziger_tagesfahrleistung():
    from engine import wartung_status

    result = wartung_status(
        aktueller_km=2000, km_pro_tag=0.003, last_done={"km": 1000, "datum": "2026-01-01"},
        km_intervall=30000, zeit_intervall_monate=None, festes_datum=None, heute="2026-10-04",
    )
    assert result["rest_km"] == 29000
    assert result.get("faellig_datum") is None or isinstance(result.get("faellig_datum"), str)


def test_wartung_uebersicht_vergleicht_tage_nicht_mit_km():
    from engine import wartung_uebersicht

    # A: zeitbasiert bald faellig in 25 Tagen; B: nur km-basiert, 10 km Rest (bei 40 km/Tag ~0.25 Tage)
    a = {"id": 1, "name": "A", "zeit_intervall_monate": 12, "last_done": {"datum": "2025-10-29"}}
    b = {"id": 2, "name": "B", "km_intervall": 15000, "last_done": {"km": 1000}}
    r = wartung_uebersicht([a, b], aktueller_km=15990, km_pro_tag=None, heute="2026-10-04")
    assert r["naechste"] is not None
    assert r["naechste"]["name"] == "B"  # 10 km Rest ist dringender als 25 Tage


def test_weekly_balancing_override_faellig_nicht_erzwungen_hebt_nur_ziel_an():
    assert apply_weekly_balancing_override("pv", 0, True, forced=False) == ("pv", 100)


def test_weekly_balancing_override_faellig_erzwungen_minpv_100():
    assert apply_weekly_balancing_override("pv", 0, True, forced=True) == ("minpv", 100)


def test_weekly_balancing_override_nicht_faellig_unveraendert():
    assert apply_weekly_balancing_override("pv", 40, False, forced=True) == ("pv", 40)


def test_surplus_target_senkt_hoeheres_ziel_nicht_unter_ceiling():
    target, active, _ = apply_opportunistic_surplus_target(
        "pv", 100, 500.0, 2000.0, True, None, 1000.0, 300.0, ceiling_soc=80
    )
    assert active is True
    assert target == 100


# ----- restore_surplus_target_active: Wiederherstellung nach Reload (Issue #27) ---

def test_restore_surplus_target_frisch_aktiv_ist_true():
    assert restore_surplus_target_active(True, 1000.0, 1100.0, 900.0) is True


def test_restore_surplus_target_genau_an_max_age_ist_true():
    assert restore_surplus_target_active(True, 1000.0, 1900.0, 900.0) is True


def test_restore_surplus_target_veraltet_ist_false():
    assert restore_surplus_target_active(True, 1000.0, 1900.1, 900.0) is False


def test_restore_surplus_target_nicht_aktiv_ist_false():
    assert restore_surplus_target_active(False, 1000.0, 1100.0, 900.0) is False
    assert restore_surplus_target_active(None, 1000.0, 1100.0, 900.0) is False


def test_restore_surplus_target_zeitstempel_fehlt_oder_ungueltig_ist_false():
    assert restore_surplus_target_active(True, None, 1100.0, 900.0) is False
    assert restore_surplus_target_active(True, "1000", 1100.0, 900.0) is False
    assert restore_surplus_target_active(True, True, 1100.0, 900.0) is False
    assert restore_surplus_target_active(True, float("nan"), 1100.0, 900.0) is False


def test_restore_surplus_target_zeitstempel_in_der_zukunft_ist_false():
    assert restore_surplus_target_active(True, 2000.0, 1100.0, 900.0) is False


def test_restore_surplus_target_flag_muss_exakt_true_sein():
    assert restore_surplus_target_active(1, 1000.0, 1100.0, 900.0) is False


# ----- weekly_balancing_time_ok: PV reicht fuer den Bedarf? (Nutzerentscheidung 2026-10-12) -----

def test_weekly_balancing_time_ok_pv_reicht_nicht_erzwingt_trotz_rest():
    assert weekly_balancing_time_ok(
        5.0, 0, 0.3, 23, pv_fuer_auto_kwh=5.0, need_kwh=20.0, margin=1.2
    ) is True


def test_weekly_balancing_time_ok_pv_reicht_erzwingt_nicht():
    assert weekly_balancing_time_ok(
        30.0, 0, 0.3, 23, pv_fuer_auto_kwh=30.0, need_kwh=20.0, margin=1.2
    ) is False


def test_weekly_balancing_time_ok_pv_reicht_knapp_nicht_mit_sicherheitsfaktor():
    assert weekly_balancing_time_ok(
        22.0, 12, 0.3, 23, pv_fuer_auto_kwh=22.0, need_kwh=20.0, margin=1.2
    ) is True


def test_weekly_balancing_time_ok_ohne_prognose_nacht_bis_morgens():
    assert weekly_balancing_time_ok(None, 0, 0.3, 23) is True
    assert weekly_balancing_time_ok(None, 5, 0.3, 23) is True
    assert weekly_balancing_time_ok(None, 6, 0.3, 23) is False
    assert weekly_balancing_time_ok(None, 23, 0.3, 23) is True


def test_weekly_balancing_time_ok_abends_morgen_reicht_nicht_erzwungen():
    """Heute-Prognose 0 (Sonnenuntergang), morgen genug PV: nicht erzwingen."""
    assert weekly_balancing_time_ok(
        0.0, 20, 0.3, 23, pv_fuer_auto_kwh=0.0, need_kwh=20.0, margin=1.2, pv_morgen_kwh=40.0
    ) is False


def test_weekly_balancing_time_ok_abends_morgen_zu_wenig_erzwungen():
    assert weekly_balancing_time_ok(
        0.0, 20, 0.3, 23, pv_fuer_auto_kwh=0.0, need_kwh=20.0, margin=1.2, pv_morgen_kwh=5.0
    ) is True


def test_weekly_balancing_time_ok_abends_ohne_morgen_prognose_wie_bisher():
    assert weekly_balancing_time_ok(0.0, 20, 0.3, 23, need_kwh=20.0, margin=1.2) is True


# ----- vollladung_confirm: Ausreisser duerfen keine Vollladung buchen (2026-10-12) -----

def test_vollladung_confirm_einzelner_ausreisser_ist_nicht_erreicht():
    reached, pending = vollladung_confirm(98.0, 98.0, None, 1000.0, 120.0)
    assert reached is False
    assert pending == 1000.0
    # SoC faellt zurueck -> Warten verfaellt
    reached, pending = vollladung_confirm(85.0, 98.0, pending, 1004.0, 120.0)
    assert reached is False
    assert pending is None


def test_vollladung_confirm_durchgehend_ueber_schwelle_ist_erreicht():
    _, pending = vollladung_confirm(98.0, 98.0, None, 1000.0, 120.0)
    reached, pending = vollladung_confirm(99.0, 98.0, pending, 1119.0, 120.0)
    assert reached is False
    reached, pending = vollladung_confirm(100.0, 98.0, pending, 1120.0, 120.0)
    assert reached is True
    assert pending == 1000.0


def test_vollladung_confirm_unter_schwelle_bleibt_none():
    assert vollladung_confirm(87.0, 98.0, None, 1000.0, 120.0) == (False, None)


def test_vollladung_confirm_zukuenftiger_beginn_startet_neu():
    assert vollladung_confirm(99.0, 98.0, 5000.0, 1000.0, 120.0) == (False, 1000.0)


# ----- Hausprofil: negative Tageswerte duerfen den Wochentag nicht vergiften (2026-10) -----

def test_clamp_weekday_contribution_negativer_schnitt_laesst_wert_unveraendert():
    assert clamp_weekday_contribution("exact", 27.97, -39.15, 3.0, None) == 27.97
    assert clamp_weekday_contribution("exact", 27.97, 0.0, 3.0, None) == 27.97


def test_clamp_weekday_contribution_positiver_schnitt_daempft_weiter():
    assert clamp_weekday_contribution("exact", 100.0, 20.0, 3.0, None) == 60.0


def test_drop_negative_weekday_days_entfernt_nur_negative():
    from engine import drop_negative_weekday_days

    days = {
        "0": [{"date": "2026-09-22", "kwh": 22.77}, {"date": "2026-09-28", "kwh": -69.75},
              {"date": "2026-10-12", "kwh": -117.45}],
        "1": [{"date": "2026-09-29", "kwh": 17.97}],
    }
    repaired, removed = drop_negative_weekday_days(days)
    assert removed == 2
    assert repaired["0"] == [{"date": "2026-09-22", "kwh": 22.77}]
    assert repaired["1"] == days["1"]
    assert drop_negative_weekday_days(repaired) == (repaired, 0)


# ----- Morgen-Abfahrt (Steckerprofil): Statistik je Wochentag ----------------

_DEP = dict(
    window_start_min=240, window_end_min=720, outlier_k=3.0, min_dev_min=45,
    min_samples=4, consistency_min=0.6, p10_min_n=10, max_outlier_share=0.25,
)


def _dep_entries(times, **extra):
    return [{"date": f"2026-09-{i + 1:02d}", "erste_abfahrt": t, **extra} for i, t in enumerate(times)]


def test_parse_hhmm_minutes():
    assert parse_hhmm_minutes("07:05") == 425
    assert parse_hhmm_minutes("7:05") == 425
    assert parse_hhmm_minutes("24:00") is None
    assert parse_hhmm_minutes("07:60") is None
    assert parse_hhmm_minutes(None) is None
    assert parse_hhmm_minutes("abc") is None


def test_departure_stats_ausreisser_wird_markiert_nicht_gemittelt():
    # 7 x ca. 07:00, 1 x 10:00 -> 10:00 ist Ausreisser, typisch bleibt 07:0x
    entries = _dep_entries(["07:00", "07:02", "06:58", "07:05", "07:00", "07:01", "07:03", "10:00"])
    stats = plug_departure_stats(entries, **_DEP)
    assert stats["status"] == "ok"
    assert stats["n_gueltig"] == 8
    assert stats["n_ausreisser"] == 1
    assert stats["typisch"] == "07:01"
    assert stats["frueh"] == "06:58"
    assert stats["konfidenz"] == 0.88


def test_departure_stats_zweigipflig_ist_uneinheitlich():
    stats = plug_departure_stats(_dep_entries(["07:00"] * 4 + ["10:00"] * 4), **_DEP)
    assert stats["status"] == "uneinheitlich"
    assert stats["typisch"] is None and stats["frueh"] is None
    assert stats["konfidenz"] == 0.0


def test_departure_stats_unter_mindestanzahl_keine_zeit():
    stats = plug_departure_stats(_dep_entries(["07:00", "07:05", "07:10"]), **_DEP)
    assert stats["status"] == "nicht_belastbar"
    assert stats["typisch"] is None
    assert stats["n_gueltig"] == 3


def test_departure_stats_ohne_messung_ist_keine_messung_nicht_null():
    entries = [{"date": "2026-09-01", "stunden": 8.0}, {"date": "2026-09-08", "erste_abfahrt": None}]
    stats = plug_departure_stats(entries, **_DEP)
    assert stats["status"] == "keine_messung"
    assert stats["n_gueltig"] == 0


def test_departure_stats_urlaub_und_unsicher_zaehlen_nicht():
    entries = (
        _dep_entries(["07:00", "07:05", "07:10", "07:15"])
        + _dep_entries(["03:30"], urlaub=True)
        + _dep_entries(["09:00"], abfahrt_unsicher=True)
    )
    stats = plug_departure_stats(entries, **_DEP)
    assert stats["n_gueltig"] == 4
    assert stats["status"] == "ok"


def test_departure_stats_ausserhalb_morgenfenster_zaehlt_nicht():
    stats = plug_departure_stats(_dep_entries(["03:59", "12:00", "14:30"]), **_DEP)
    assert stats["n_gueltig"] == 0


def test_departure_stats_frueh_ist_p10_ab_zehn_messungen():
    times = [f"07:{m:02d}" for m in range(0, 40, 4)]  # 10 Werte 07:00..07:36
    stats = plug_departure_stats(_dep_entries(times), **_DEP)
    assert stats["n_ausreisser"] == 0
    assert stats["frueh"] == "07:00"  # ceil(0.1*10)=1. Wert
    times12 = [f"07:{m:02d}" for m in range(0, 36, 3)]  # 12 Werte
    stats12 = plug_departure_stats(_dep_entries(times12), **_DEP)
    assert stats12["frueh"] == "07:03"  # ceil(0.1*12)=2. Wert, nicht der Einzelextremwert


def test_departure_profile_alle_wochentage_und_urlaubszaehler():
    days = {
        "1": _dep_entries(["07:00"] * 4),
        "2": _dep_entries(["08:00"], urlaub=True),
    }
    profile = plug_departure_profile(days, 240, 720, 3.0, 45, 4, 0.6, 10, 0.25)
    assert sorted(profile["wochentage"]) == list(range(7))
    assert profile["wochentage"][1]["typisch"] == "07:00"
    assert profile["wochentage"][0]["status"] == "keine_messung"
    assert profile["urlaub_nicht_gewertet"] == 1


def test_append_plug_window_merge_abfahrtsfelder():
    days = {"0": [{
        "date": "2026-09-01", "stunden": 1.0, "erster_connect": None, "letzter_disconnect": None,
        "erste_abfahrt": "07:30", "abfahrt_unsicher": False, "urlaub": False,
    }]}
    result = append_recent_weekday_plug_window(
        days, weekday=0, date_iso="2026-09-01", connected_hours=1.0, erster_connect=None,
        letzter_disconnect=None, window=12, erste_abfahrt="07:10", abfahrt_unsicher=True, urlaub=True,
    )
    assert result["0"][0]["erste_abfahrt"] == "07:10"  # fruehere gewinnt
    assert result["0"][0]["abfahrt_unsicher"] is True and result["0"][0]["urlaub"] is True


def test_append_plug_window_fenstergroesse_12_und_alte_eintraege_ohne_felder_bleiben_gueltig():
    days = {"0": [
        {"date": f"2026-06-{d:02d}", "stunden": 1.0, "erster_connect": None, "letzter_disconnect": "07:00"}
        for d in range(1, 13)
    ]}
    result = append_recent_weekday_plug_window(
        days, weekday=0, date_iso="2026-09-01", connected_hours=2.0, erster_connect=None,
        letzter_disconnect=None, window=12,
    )
    assert len(result["0"]) == 12
    assert result["0"][0]["date"] == "2026-06-02"
    # Altdaten ohne die neuen Felder liefern keine Abfahrtsmessung ...
    assert plug_departure_stats(result["0"], **_DEP)["n_gueltig"] == 0
    # ... und das Stunden-Profil bleibt unveraendert (Mittel der "stunden").
    assert weekday_plug_window_profile_from_recent_days(result) == {0: round((11 * 1.0 + 2.0) / 12, 2)}


# ----- Fruehe Ausreisser sichtbar machen (frueh_roh, Ausreisseranteil) --------

def test_frueh_roh_gleich_frueh_wenn_nur_spaeter_ausreisser():
    entries = _dep_entries(["07:00", "07:02", "06:58", "07:05", "07:00", "07:01", "07:03", "10:00"])
    stats = plug_departure_stats(entries, **_DEP)
    assert stats["status"] == "ok"
    assert stats["frueh_roh"] == stats["frueh"] == "06:58"
    assert stats["n_ausreisser"] == 1
    assert stats["n_ausreisser_frueh"] == 0


def test_frueh_roh_zeigt_einzelnen_fruehen_ausreisser():
    entries = _dep_entries(["07:00", "07:02", "06:58", "07:05", "07:00", "07:01", "07:03", "05:30"])
    stats = plug_departure_stats(entries, **_DEP)
    assert stats["status"] == "ok"
    assert stats["frueh"] == "06:58"
    assert stats["frueh_roh"] == "05:30"
    assert stats["n_ausreisser"] == 1
    assert stats["n_ausreisser_frueh"] == 1


def test_drei_von_acht_frueh_ist_uneinheitlich_obwohl_konfidenz_ueber_schwelle():
    stats = plug_departure_stats(_dep_entries(["07:00"] * 5 + ["05:30"] * 3), **_DEP)
    assert stats["konfidenz"] == 0.62          # 5/8 -- nach der Konfidenzregel allein waere es "ok"
    assert stats["status"] == "uneinheitlich"  # Ausreisseranteil 3/8 = 0,375 > 0,25
    assert stats["typisch"] is None and stats["frueh"] is None
    assert stats["frueh_roh"] == "05:30"
    assert stats["n_ausreisser"] == 3 and stats["n_ausreisser_frueh"] == 3


def test_ausreisseranteil_genau_25_prozent_ist_noch_ok():
    stats = plug_departure_stats(_dep_entries(["07:00"] * 6 + ["10:00"] * 2), **_DEP)
    assert stats["n_ausreisser"] == 2
    assert stats["status"] == "ok"
    assert stats["typisch"] == "07:00"
    assert stats["frueh_roh"] == "07:00"
    assert stats["n_ausreisser_frueh"] == 0


def test_knapp_ueber_25_prozent_kippt_auf_uneinheitlich():
    stats = plug_departure_stats(_dep_entries(["07:00"] * 5 + ["10:00"] * 2), **_DEP)  # 2/7 = 0,29
    assert stats["status"] == "uneinheitlich"


def test_frueh_roh_none_unter_mindestanzahl():
    stats = plug_departure_stats(_dep_entries(["07:00", "05:30", "07:05"]), **_DEP)
    assert stats["status"] == "nicht_belastbar"
    assert stats["frueh_roh"] is None and stats["frueh_roh_min"] is None


def test_frueh_roh_bei_zweigipfliger_verteilung_gesetzt():
    stats = plug_departure_stats(_dep_entries(["07:00"] * 4 + ["10:00"] * 4), **_DEP)
    assert stats["status"] == "uneinheitlich"
    assert stats["frueh_roh"] == "07:00"


def test_frueh_roh_ignoriert_urlaub_und_unsichere_werte():
    entries = (
        _dep_entries(["07:00", "07:05", "07:10", "07:15"])
        + _dep_entries(["04:10"], urlaub=True)
        + _dep_entries(["04:20"], abfahrt_unsicher=True)
    )
    stats = plug_departure_stats(entries, **_DEP)
    assert stats["frueh_roh"] == "07:00"
    assert stats["n_gueltig"] == 4 and stats["n_ausreisser_frueh"] == 0


def test_ausreisser_spaeter_als_median_zaehlen_nicht_als_frueh():
    entries = _dep_entries(["07:00"] * 6 + ["10:00", "11:00"])
    stats = plug_departure_stats(entries, **_DEP)
    assert stats["n_ausreisser"] == 2 and stats["n_ausreisser_frueh"] == 0


# ----- km-Umrechnung (0.99.50) -----------------------------------------------

def test_soc_to_km_und_kwh_to_km():
    from engine import kwh_to_km, soc_to_km

    assert soc_to_km(80, 45, 18) == 200.0
    assert kwh_to_km(12.5, 20) == 62.5
    assert kwh_to_km(-3, 20) == 0.0  # nie negativ
    assert soc_to_km(0, 45, 18) == 0.0


@pytest.mark.parametrize("args", [
    (None, 45, 18), (80, None, 18), (80, 0, 18), (80, -1, 18), (80, 45, None), (80, 45, 0), (80, 45, -5),
])
def test_soc_to_km_none_faelle(args):
    from engine import soc_to_km

    assert soc_to_km(*args) is None


def test_kwh_to_km_none_faelle():
    from engine import kwh_to_km

    assert kwh_to_km(None, 18) is None
    assert kwh_to_km(5, None) is None
    assert kwh_to_km(5, 0) is None


@pytest.mark.parametrize("km,expected", [
    (0, 0), (2.4, 0), (2.5, 5), (97.4, 95), (97.5, 100), (99, 100), (99.9, 100), (100, 100),
    (104.9, 100), (105, 110), (234.9, 230), (235, 240), (-3, 0),
])
def test_round_km_display_grenzen(km, expected):
    from engine import round_km_display

    assert round_km_display(km) == expected


def test_round_km_display_none():
    from engine import round_km_display

    assert round_km_display(None) is None
    assert round_km_display(float("nan")) is None


def test_soc_to_km_passt_zu_calculate_range_km():
    from engine import calculate_range_km, soc_to_km

    for soc in (0, 7, 33.3, 80, 100):
        assert soc_to_km(soc, 45, 17.3) == calculate_range_km(soc, 45, 17.3)


# ----- apply_usage_buffer (0.99.52) -----------------------------------------

def test_apply_usage_buffer_km_pfad_fester_zuschlag():
    from engine import apply_usage_buffer

    res = apply_usage_buffer(10.0, 30.0, 20.0, 20.0)  # 30 km * 20 kWh/100 km = 6 kWh
    assert res == {"kwh": 16.0, "art": "km", "puffer_kwh": 6.0}


def test_apply_usage_buffer_km_wird_nicht_prozentual_gekuerzt_bedarf_null_ist_boden():
    from engine import apply_usage_buffer

    res = apply_usage_buffer(0.0, 30.0, 20.0, 22.0)
    assert res["art"] == "km"
    assert res["kwh"] == 6.6 and res["puffer_kwh"] == 6.6


def test_apply_usage_buffer_prozent_rueckfall():
    from engine import apply_usage_buffer

    for cons in (None, 0.0, -5.0):
        res = apply_usage_buffer(10.0, 30.0, 20.0, cons)
        assert res == {"kwh": 12.0, "art": "prozent", "puffer_kwh": 2.0}
    # kein km-Wert -> ebenfalls %-Pfad
    assert apply_usage_buffer(10.0, None, 50.0, 20.0)["kwh"] == 15.0


def test_apply_usage_buffer_randwerte_nie_negativ_und_gerundet():
    from engine import apply_usage_buffer

    assert apply_usage_buffer(-3.0, 0.0, 20.0, 20.0)["kwh"] == 0.0  # km 0 gilt als gesetzt
    assert apply_usage_buffer(5.0, 0.0, 20.0, 20.0) == {"kwh": 5.0, "art": "km", "puffer_kwh": 0.0}
    assert apply_usage_buffer(5.0, -10.0, 20.0, 20.0)["art"] == "prozent"  # negativ -> Rueckfall
    assert apply_usage_buffer(-3.0, None, -50.0, None)["kwh"] == 0.0
    assert apply_usage_buffer(1.0, 33.0, 0.0, 17.33)["kwh"] == round(1.0 + 33.0 * 17.33 / 100.0, 2)


# ----- zu_langsam / evcc_now_entschaerfen (0.99.53) -------------------------

def _ent(basis="now", available=20.0, sofort=16.0, min_kwh=26.0, sonne_unten=True, stunden=18.0, p=1.38, **kw):
    from engine import evcc_now_entschaerfen

    return evcc_now_entschaerfen(basis, available, sofort, min_kwh, sonne_unten, stunden, p, **kw)


def test_zu_langsam_formel():
    from engine import zu_langsam

    assert zu_langsam(2.76, 2.5, 1.38, 0.5) is True  # 2 h + 0,5 h >= 2,5 h (Grenze zaehlt)
    assert zu_langsam(2.76, 2.6, 1.38, 0.5) is False
    assert zu_langsam(1.0, 5.0, 0.0, 0.5) is True  # unbrauchbare Mindestleistung


@pytest.mark.parametrize("basis", ["pv", "minpv"])
def test_entschaerfen_anderer_basismodus_unveraendert(basis):
    assert _ent(basis=basis) == {"modus": basis, "grund": None, "halt": None}


def test_entschaerfen_tag_und_genug_zeit_wartet():
    r = _ent(sonne_unten=False)
    assert (r["modus"], r["grund"]) == ("pv", "wartet_auf_sonnenuntergang")


def test_entschaerfen_nacht_genug_zeit_minpv_zu_wenig_zeit_now():
    assert (_ent(sonne_unten=True)["modus"], _ent(sonne_unten=True)["grund"]) == ("minpv", "nachladen_sanft")
    r = _ent(available=16.0, sonne_unten=True, stunden=7.0)
    assert (r["modus"], r["grund"], r["halt"]) == ("now", "frist", "frist")


def test_entschaerfen_sofort_defizit_klein_minpv_gross_now():
    r = _ent(available=15.0)  # Defizit 1 kWh -> 0,72 h + 0,5 < 2 h
    assert (r["modus"], r["grund"]) == ("minpv", "sofort_sanft")
    r = _ent(available=10.0)  # Defizit 6 kWh -> 4,3 h + 0,5 >= 2 h
    assert (r["modus"], r["grund"], r["halt"]) == ("now", "sofort_zu_langsam", "sofort_zu_langsam")


def test_entschaerfen_sommerfall_fristdruck_oeffnet_tor():
    # 12 kWh bei 1,4 kW: 8,57 h + 0,5 h = 9,07 h vor 05:30 -> ab ca. 20:25 (Sonne noch oben)
    args = dict(available=8.0, sofort=8.0, min_kwh=20.0, sonne_unten=False, p=1.4)
    assert _ent(stunden=9.2, **args)["modus"] == "pv"
    r = _ent(stunden=9.0, **args)
    assert (r["modus"], r["grund"]) == ("now", "frist")


def test_entschaerfen_sonne_unbekannt_ist_minpv_nicht_now():
    r = _ent(sonne_unten=None)
    assert (r["modus"], r["grund"]) == ("minpv", "nachladen_sanft")
    assert _ent(sonne_unten=None, available=16.0, stunden=7.0)["modus"] == "now"  # nur durch Fristdruck


def test_entschaerfen_haltezeit_ohne_flattern_frist():
    # Fristdruck startet "now"; waehrend es laedt schrumpft das Defizit schneller als
    # die Mindestleistung annimmt -- ohne Halt wuerde es zurueckfallen, mit Halt nicht.
    args = dict(sofort=8.0, min_kwh=20.0, sonne_unten=True, p=1.4)
    r = _ent(available=8.0, stunden=9.0, **args)
    assert r["modus"] == "now"
    ohne = _ent(available=9.0, stunden=8.5, **args)
    assert ohne["modus"] == "minpv"  # Grenze: ohne Halt faellt es zurueck
    halt = r["halt"]
    for available, stunden in ((9.0, 8.5), (12.0, 8.0), (19.9, 7.0)):
        r = _ent(available=available, stunden=stunden, halt=halt, **args)
        assert (r["modus"], r["grund"]) == ("now", "frist")
        halt = r["halt"]
    r = _ent(basis="pv", available=20.0, halt=halt, **args)  # Ziel erreicht -> Halt weg
    assert r["modus"] == "pv" and r["halt"] is None


def test_entschaerfen_haltezeit_sofort_bis_schwelle():
    args = dict(sofort=16.0, min_kwh=26.0, sonne_unten=True)
    halt = _ent(available=10.0, **args)["halt"]
    assert halt == "sofort_zu_langsam"
    assert _ent(available=15.0, halt=halt, **args)["modus"] == "now"  # ohne Halt waere es minpv
    r = _ent(available=16.0, halt=halt, **args)  # Schwelle erreicht
    assert r["halt"] is None and r["modus"] != "now"


def test_entschaerfen_phasen_verschieben_grenze():
    kw = dict(available=16.0, sofort=16.0, min_kwh=22.0, sonne_unten=True, stunden=4.8)
    assert _ent(p=1.38, **kw)["modus"] == "now"  # 6/1,38 + 0,5 = 4,85 >= 4,8
    assert _ent(p=4.14, **kw)["modus"] == "minpv"  # 3 Phasen: 1,95 h


def test_entschaerfen_sofort_nie_ueber_min():
    # sofort > min (z.B. grosser PV-Ueberschuss fuer morgen) wird auf min gekappt:
    # bei available >= min gibt es kein sofort-Defizit mehr
    r = _ent(available=10.0, sofort=30.0, min_kwh=10.0, sonne_unten=False)
    assert r["grund"] == "wartet_auf_sonnenuntergang"


# ----- apply_realtime_pv_override: Schutzbedingungen (0.99.54) ---------------

def _ov(surplus, pv_power=None, last=None, share=15.0, **kw):
    return apply_realtime_pv_override(
        base_mode="pv", pv_surplus_w=surplus, wallbox_min_power_w=1400.0, hysteresis_w=100.0,
        last_effective_mode=last, pv_power_w=pv_power, min_surplus_share_pct=share, **kw,
    )


def test_override_nacht_ohne_erzeugung_bleibt_pv():
    assert _ov(10.0, pv_power=0.0) == "pv"
    assert _ov(600.0, pv_power=0.0, last="minpv") == "pv"


def test_override_ohne_pv_messung_altes_verhalten_mit_mindestanteil():
    assert _ov(600.0, pv_power=None) == "minpv"
    assert _ov(10.0, pv_power=None) == "pv"  # Mindestanteil gilt weiter
    assert _ov(10.0, pv_power=None, share=0.0) == "minpv"  # Default = alt


def test_override_daemmerung_kleiner_ueberschuss_bleibt_pv():
    assert _ov(25.0, pv_power=30.0) == "pv"


def test_override_wolke_stuft_wie_bisher_hoch():
    assert _ov(600.0, pv_power=3000.0) == "minpv"


def test_override_mindestanteil_schwelle_und_totband():
    assert _ov(209.0, pv_power=500.0) == "pv"
    assert _ov(210.0, pv_power=500.0) == "minpv"
    assert _ov(110.0, pv_power=500.0, last="minpv") == "minpv"  # Totband haelt
    assert _ov(109.0, pv_power=500.0, last="minpv") == "pv"
    assert _ov(150.0, pv_power=500.0, last="pv") == "pv"  # kein Hochstufen unter Schwelle


def test_override_totband_nie_unter_null():
    assert _ov(5.0, pv_power=500.0, last="minpv", share=5.0) == "minpv"  # 70 W - 100 -> 0


def test_override_speisender_hausspeicher_bleibt_pv():
    assert _ov(2000.0, pv_power=200.0) == "pv"


def test_override_preis_kappung_strenger_gewinnt():
    assert _ov(600.0, pv_power=3000.0, feedin_price=0.081, grid_price=0.298, max_blended_price=0.1) == "pv"
    assert _ov(600.0, pv_power=3000.0, feedin_price=0.081, grid_price=0.298, max_blended_price=1.0) == "minpv"


def test_override_speicherexport_in_daemmerung_bleibt_pv():
    # Vorfall 2026-10-19: 716 W Netzeinspeisung, aber nur 38 W PV (Speicher entlaedt).
    assert _ov(716.0, pv_power=38.0) == "pv"
    assert _ov(716.0, pv_power=38.0, last="minpv") == "pv"


def test_override_speicherexport_preis_kappung_rechnet_auf_pv_anteil():
    # 716 W Export bei 700 W PV und 50 % Solaranteil bei 1400 W Wallbox: knapp
    # unter der Grenze -> pv; mit deutlich mehr echter PV -> minpv.
    kw = dict(feedin_price=0.081, grid_price=0.298, max_blended_price=0.1895)
    assert _ov(716.0, pv_power=300.0, share=0.0, **kw) == "pv"  # nur 300 W PV = 21 % Solaranteil
    assert _ov(716.0, pv_power=3000.0, share=0.0, **kw) == "minpv"  # voller Export ist PV


def test_override_ueberschuss_gleich_pv_leistung_und_schwelle():
    assert _ov(206.0, pv_power=206.0) == "pv"  # unter 15 % von 1400 W = 210 W
    assert _ov(210.0, pv_power=210.0) == "minpv"
    assert _ov(900.0, pv_power=210.0) == "minpv"  # gedeckelt auf 210 W, Schwelle erreicht


def test_override_totband_mit_deckelung():
    assert _ov(900.0, pv_power=80.0, last="minpv") == "pv"  # 80 W < 210 - 100 -> zurueck


def test_cap_surplus_to_generation():
    assert cap_surplus_to_generation(716.0, 38.0) == 38.0
    assert cap_surplus_to_generation(300.0, 900.0) == 300.0
    assert cap_surplus_to_generation(-1386.0, 38.0) == -1386.0  # Netzbezug bleibt negativ
    assert cap_surplus_to_generation(500.0, None) == 500.0
    assert cap_surplus_to_generation(500.0, -3.0) == 0.0  # negative PV-Werte nie als Erzeugung


# ----- apply_opportunistic_surplus_target: Halten bei Wolken (0.99.56) -------

def _zt(mode="pv", target=26, surplus=300.0, pv=500.0, active=True, pending=None, now=0.0, sonne=None, ceiling=80):
    return apply_opportunistic_surplus_target(
        mode=mode, target_soc=target, pv_surplus_w=surplus, pv_power_w=pv,
        was_active=active, pending_since_ts=pending, now_ts=now, min_hold_s=300.0,
        ceiling_soc=ceiling, sonne_unten=sonne,
    )


def test_ziel_halten_ohne_ueberschuss_bei_pv_leistung_20_minuten():
    active, pending = True, None
    for t in range(0, 1200, 60):
        soc, active, pending = _zt(surplus=-100.0, pv=400.0, active=active, pending=pending, now=float(t))
        assert (soc, active, pending) == (80, True, None)


def test_ziel_wolkenverlauf_eine_aktivierung_kein_abfall():
    active, pending, wechsel = False, None, 0
    for i, t in enumerate(range(0, 3900, 30)):
        # erst 5 min durchgehend Ueberschuss (Aktivierung), dann 60 min Wolken
        surplus = 300.0 if (i < 11 or (i // 2) % 2 == 0) else -200.0
        _, neu, pending = _zt(surplus=surplus, pv=500.0, active=active, pending=pending, now=float(t))
        wechsel += neu != active
        active = neu
    assert active is True and wechsel == 1


def test_ziel_pv_leistung_null_haelt_unter_5_min_faellt_danach():
    soc, active, pending = _zt(pv=0.0, now=1000.0)
    assert (soc, active, pending) == (80, True, 1000.0)
    soc, active, pending = _zt(pv=0.0, pending=pending, now=1299.0)
    assert (soc, active) == (80, True)
    soc, active, pending = _zt(pv=0.0, pending=pending, now=1300.0)
    assert (soc, active, pending) == (26, False, None)


def test_ziel_pv_leistung_none_wie_null():
    _, active, pending = _zt(pv=None, now=0.0)
    assert (active, pending) == (True, 0.0)
    _, active, _ = _zt(pv=None, pending=pending, now=300.0)
    assert active is False


def test_ziel_pv_wieder_da_verwirft_timer():
    _, active, pending = _zt(pv=0.0, now=0.0)
    _, active, pending = _zt(pv=300.0, pending=pending, now=200.0)
    assert (active, pending) == (True, None)
    _, active, pending = _zt(pv=0.0, pending=pending, now=250.0)
    assert pending == 250.0  # kein Punktesammeln: Timer startet neu


def test_ziel_sonne_unten_sofort_aus_auch_bei_pv_leistung():
    soc, active, pending = _zt(pv=800.0, surplus=500.0, sonne=True)
    assert (soc, active, pending) == (26, False, None)


def test_ziel_sonne_unbekannt_gilt_als_oben():
    assert _zt(sonne=None)[1] is True and _zt(sonne=False)[1] is True


def test_ziel_basismodus_nicht_pv_sofort_aus():
    for mode in ("minpv", "now"):
        soc, active, pending = _zt(mode=mode)
        assert (soc, active, pending) == (26, False, None)


def test_ziel_aktivierung_unveraendert():
    assert _zt(active=False, now=0.0)[1:] == (False, 0.0)
    _, active, _ = _zt(active=False, pending=0.0, now=300.0)
    assert active is True
    assert _zt(active=False, surplus=-50.0, pv=500.0)[1:] == (False, None)  # Ueberschuss noetig
    assert _zt(active=False, surplus=300.0, pv=0.0)[1:] == (False, None)  # PV-Leistung noetig


def test_ziel_nacht_phantomueberschuss_aktiviert_nie():
    active, pending = False, None
    for t in range(0, 7200, 60):
        _, active, pending = _zt(surplus=12.0, pv=0.0, active=active, pending=pending, now=float(t))
        assert active is False
    _, a, _ = _zt(surplus=12.0, pv=0.0, active=False, sonne=True, now=0.0)
    assert a is False


def test_ziel_balancing_100_bleibt_beim_halten():
    soc, active, _ = _zt(target=100, surplus=-100.0, pv=400.0)
    assert (soc, active) == (100, True)


# ----- pv_mode_target / sticky_min_soc (0.99.56) -----------------------------

def test_pv_mode_target_pv_immer_maximum():
    from engine import pv_mode_target
    assert pv_mode_target("pv", 12, 80) == 80
    assert pv_mode_target("pv", 80, 80) == 80
    assert pv_mode_target("pv", 100, 80) == 100  # Balancing gewinnt
    assert pv_mode_target("pv", 0, 80) == 80


def test_pv_mode_target_andere_modi_und_none_unveraendert():
    from engine import pv_mode_target
    assert pv_mode_target("minpv", 12, 80) == 12
    assert pv_mode_target("now", 12, 80) == 12
    assert pv_mode_target("pv", None, 80) is None


def test_sticky_min_soc_unter_schwelle_bleibt_alt():
    from engine import sticky_min_soc
    assert sticky_min_soc(22, 23, True) == 23
    assert sticky_min_soc(19, 23, True) == 23
    assert sticky_min_soc(24, 23, True) == 23  # symmetrisch


def test_sticky_min_soc_ab_5_punkten_neu():
    from engine import sticky_min_soc
    assert sticky_min_soc(18, 23, True) == 18
    assert sticky_min_soc(28, 23, True) == 28


def test_sticky_min_soc_ausnahmen_schreiben_immer():
    from engine import sticky_min_soc
    assert sticky_min_soc(22, 23, False) == 22  # Modus/Ziel hat sich geaendert
    assert sticky_min_soc(0, 2, True) == 0
    assert sticky_min_soc(2, 0, True) == 2
    assert sticky_min_soc(None, 23, True) is None
    assert sticky_min_soc(22, None, True) == 22


# ----- wartung_status(): abweichendes Erstintervall (Issue #48) --------------

def _ws(km, last_km, last_datum, heute, erledigt, **kw):
    return wartung_status(
        aktueller_km=km, km_pro_tag=None, last_done={"km": last_km, "datum": last_datum},
        km_intervall=25000.0, zeit_intervall_monate=24, festes_datum=None, heute=heute,
        erst_km_intervall=12500.0, erst_zeit_intervall_monate=12, erledigt_anzahl=erledigt, **kw,
    )


def test_wartung_erstintervall_km_gilt_vor_dem_ersten_erledigen():
    # Erstzulassung 0 km / 2026-01-01: erste Inspektion bei 12.500 km, nicht 25.000
    r = _ws(12000.0, 0.0, "2026-01-01", "2026-03-01", 0)
    assert r["intervall_phase"] == "erst"
    assert r["rest_km"] == 500.0
    assert r["km_intervall_wirksam"] == 12500.0 and r["zeit_intervall_wirksam"] == 12


def test_wartung_erstintervall_zeit_gilt_vor_dem_ersten_erledigen():
    r = _ws(1000.0, 0.0, "2026-01-01", "2026-12-20", 0)
    assert r["naechste_quelle"] == "zeit" and r["faellig_datum"] == "2027-01-01"
    assert r["status"] == "bald_faellig"


def test_wartung_regulaere_intervalle_nach_dem_ersten_erledigen():
    # erledigt bei 12.500 km / 2027-01-01 -> naechste bei 37.500 km / 2029-01-01
    r = _ws(13000.0, 12500.0, "2027-01-01", "2027-02-01", 1)
    assert r["intervall_phase"] == "regulaer"
    assert r["rest_km"] == 24500.0
    assert r["faellig_datum"] == "2029-01-01"
    assert r["km_intervall_wirksam"] == 25000.0 and r["zeit_intervall_wirksam"] == 24


def test_wartung_erstintervall_nur_km_zeit_bleibt_regulaer():
    r = wartung_status(
        aktueller_km=0.0, km_pro_tag=None, last_done={"km": 0.0, "datum": "2026-01-01"},
        km_intervall=25000.0, zeit_intervall_monate=24, festes_datum=None, heute="2026-01-02",
        erst_km_intervall=12500.0, erledigt_anzahl=0,
    )
    assert r["km_intervall_wirksam"] == 12500.0 and r["zeit_intervall_wirksam"] == 24
    assert r["faellig_datum"] == "2028-01-01"


def test_wartung_ohne_erstwerte_unveraendert_und_ohne_zusatzfelder():
    r = wartung_status(
        aktueller_km=10000.0, km_pro_tag=None, last_done={"km": 10000.0}, km_intervall=5000.0,
        zeit_intervall_monate=None, festes_datum=None, heute="2026-01-01", erledigt_anzahl=0,
    )
    assert r == {"status": "ok", "naechste_quelle": "km", "rest_km": 5000.0}


def test_wartung_uebersicht_reicht_erstintervall_durch():
    punkt = {
        "id": 1, "name": "Inspektion", "km_intervall": 25000.0, "zeit_intervall_monate": 24,
        "erst_km_intervall": 12500.0, "erst_zeit_intervall_monate": 12, "erledigt_anzahl": 0,
        "last_done": {"km": 0.0, "datum": "2026-01-01"}, "aktiv": True,
    }
    r = wartung_uebersicht([punkt], 12000.0, None, "2026-03-01")
    assert r["punkte"][0]["intervall_phase"] == "erst" and r["punkte"][0]["rest_km"] == 500.0
    punkt["erledigt_anzahl"] = 1
    r = wartung_uebersicht([punkt], 12000.0, None, "2026-03-01")
    assert r["punkte"][0]["intervall_phase"] == "regulaer" and r["punkte"][0]["rest_km"] == 13000.0


# ----- Abfahrtszeit fuer jeden Nutzungsfall (0.99.61) ------------------------

_TZ = timezone(timedelta(hours=2))
_MO = datetime(2026, 10, 19, tzinfo=_TZ)  # Montag


def _tage(wochentage: dict, n: int = 6) -> dict:
    """{wd: [Abfahrten-Listen je Tag]} -> weekday_days fuer plug_departure_profile()."""
    out = {}
    for wd, listen in wochentage.items():
        eintraege = []
        for i in range(n):
            zeiten = listen[i % len(listen)]
            eintraege.append({
                "date": f"2026-0{1 + i}-01", "stunden": 8.0, "erster_connect": "17:00", "letzter_disconnect": "07:00",
                "erste_abfahrt": zeiten[0] if zeiten else None, "abfahrt_unsicher": False, "urlaub": False,
                "abfahrten": [{"hhmm": z, "unsicher": False} for z in zeiten],
            })
        out[str(wd)] = eintraege
    return out


def _profil(wochentage: dict) -> dict:
    return plug_departure_profile(_tage(wochentage), 0, 1440, 3.0, 45, 4, 0.6, 10, 0.25)["wochentage"]


def _dl(now, profil, entity=None, fallback=None):
    return next_departure_deadline(now, profil, entity, fallback if fallback is not None else [None] * 7)


def _hhmm(dt):
    return None if dt is None else dt.strftime("%a %H:%M")


def test_abfahrt_fruehschicht_morgens():
    profil = _profil({wd: [["06:00"]] for wd in range(5)})
    dl, quelle = _dl(_MO.replace(hour=20), profil)  # Montagabend -> Dienstag
    assert (_hhmm(dl), quelle) == ("Tue 06:00", "profil")


def test_abfahrt_mittagsschicht_wird_jetzt_gemessen():
    profil = _profil({wd: [["13:00"]] for wd in range(5)})
    assert profil[0]["n_gueltig"] == 6 and profil[0]["status"] == "ok"
    dl, quelle = _dl(_MO.replace(hour=9), profil, fallback=[360] * 7)
    assert (_hhmm(dl), quelle) == ("Mon 13:00", "profil")  # nicht der 06:00-Rueckfall


def test_abfahrt_spaetschicht_und_nachtschicht():
    spaet = _profil({wd: [["15:00"]] for wd in range(5)})
    assert _hhmm(_dl(_MO.replace(hour=8), spaet)[0]) == "Mon 15:00"
    nacht = _profil({wd: [["22:00"]] for wd in range(5)})
    assert _hhmm(_dl(_MO.replace(hour=10), nacht)[0]) == "Mon 22:00"
    assert _hhmm(_dl(_MO.replace(hour=23), nacht)[0]) == "Tue 22:00"


def test_abfahrt_wechselschicht_nimmt_den_fruehesten_wert():
    # Frueh-/Spaetwoche im Wechsel: uneinheitlich, aber frueh_roh (frueheste Zeit) zaehlt
    profil = _profil({wd: [["06:00"], ["14:00"]] for wd in range(5)})
    assert profil[0]["status"] == "uneinheitlich" and profil[0]["frueh_roh"] == "06:00"
    assert _hhmm(_dl(_MO.replace(hour=7), profil)[0]) == "Tue 06:00"


def test_abfahrt_mehrere_fahrten_pro_tag_naechste_ab_jetzt():
    profil = _profil({wd: [["07:30", "12:30", "17:45"]] for wd in range(5)})
    assert _hhmm(_dl(_MO.replace(hour=6), profil)[0]) == "Mon 07:30"
    assert _hhmm(_dl(_MO.replace(hour=10), profil)[0]) == "Mon 12:30"
    assert _hhmm(_dl(_MO.replace(hour=13), profil)[0]) == "Mon 17:45"
    assert _hhmm(_dl(_MO.replace(hour=18), profil)[0]) == "Tue 07:30"


def test_abfahrt_ohne_daten_rueckfall_je_wochentag_oder_keine_frist():
    leer = _profil({})
    dl, quelle = _dl(_MO.replace(hour=20), leer, fallback=[360, 480, 360, 360, 360, 360, 360])
    assert (_hhmm(dl), quelle) == ("Tue 08:00", "fallback")  # Wochentags-Rueckfall
    dl, quelle = _dl(_MO.replace(hour=20), leer, fallback=[None] * 7)
    assert (dl, quelle) == (None, "keine")  # unregelmaessig: keine Frist


def test_abfahrt_entitaet_geht_vor_profil_und_faellt_sonst_zurueck():
    profil = _profil({wd: [["06:00"]] for wd in range(5)})
    wecker = _MO.replace(hour=21, minute=30) + timedelta(hours=9)  # Di 06:30? -> bewusst Di 06:30 = 21:30 + 9 h
    dl, quelle = _dl(_MO.replace(hour=21, minute=30), profil, entity=wecker)
    assert quelle == "entitaet" and dl == wecker
    dl, quelle = _dl(_MO.replace(hour=21, minute=30), profil, entity=None)
    assert quelle == "profil"


def test_departure_from_state_formate():
    now = _MO.replace(hour=10)
    assert departure_from_state("2026-10-19T14:30:00+02:00", {}, now) == _MO.replace(hour=14, minute=30)
    assert departure_from_state("2026-10-19 14:30:00", {}, now) == _MO.replace(hour=14, minute=30)  # ohne Zone
    assert departure_from_state("on", {"start_time": "2026-10-19 16:00:00"}, now) == _MO.replace(hour=16)  # Kalender
    assert departure_from_state("14:30:00", {}, now) == _MO.replace(hour=14, minute=30)  # Uhrzeit heute
    assert departure_from_state("06:30", {}, now) == (_MO + timedelta(days=1)).replace(hour=6, minute=30)  # naechstes Mal
    assert departure_from_state("6:30:00", {}, now) == (_MO + timedelta(days=1)).replace(hour=6, minute=30)


def test_departure_from_state_ungueltig_vergangen_oder_zu_weit():
    now = _MO.replace(hour=10)
    assert departure_from_state("unknown", {}, now) is None
    assert departure_from_state("unavailable", {}, now) is None
    assert departure_from_state("kein datum", {}, now) is None
    assert departure_from_state("2026-10-19T08:00:00+02:00", {}, now) is None  # Vergangenheit
    assert departure_from_state("2026-10-25T08:00:00+02:00", {}, now) is None  # > 36 h
    assert departure_from_state("25:99", {}, now) is None


def test_merge_departures_dedupe_sortiert_und_gekappt():
    a = [{"hhmm": "12:30", "unsicher": False}, {"hhmm": "07:30", "unsicher": False}]
    b = [{"hhmm": "07:30", "unsicher": True}, {"hhmm": "x", "unsicher": False}]
    assert _merge_departures(a, b) == [{"hhmm": "07:30", "unsicher": True}, {"hhmm": "12:30", "unsicher": False}]
    viele = [{"hhmm": f"{h:02d}:00", "unsicher": False} for h in range(1, 12)]
    assert len(_merge_departures(viele, None)) == 6


def test_abfahrt_unsichere_folgefahrt_zaehlt_nicht_in_der_statistik():
    tage = _tage({0: [["07:30", "12:30"]]})
    for eintrag in tage["0"][:3]:
        eintrag["abfahrten"][1]["unsicher"] = True
    prof = plug_departure_profile(tage, 0, 1440, 3.0, 45, 4, 0.6, 10, 0.25)["wochentage"][0]
    assert prof["folge"][0]["n_gueltig"] == 3 and prof["folge"][0]["status"] == "nicht_belastbar"


# ----- Abfahrtsprofil rueckwirkend aus dem Fahrtenbuch (0.99.61) -------------

def _trip(start, ort="Home", delay_min=5.0, urlaub=False, dauer_min=20):
    ts = start.timestamp()
    return {"start_ts": ts, "end_ts": ts + dauer_min * 60, "erfasst_ts": ts + (dauer_min + delay_min) * 60,
            "start_ort": ort, "urlaub": urlaub, "km": 5.0}


def test_departures_from_trips_filtert_und_fasst_zusammen():
    d = lambda day, h, m=0: datetime(2026, 10, day, h, m)  # noqa: E731
    trips = [
        _trip(d(14, 7, 42)),
        _trip(d(14, 7, 43)),                       # <45 min nach der ersten -> eine Abfahrt
        _trip(d(14, 12, 30)),                      # 2. Abfahrt
        _trip(d(14, 9, 0, ), ort="Autohaus"),      # startet nicht zu Hause
        _trip(d(15, 7, 40), urlaub=True),          # Urlaub
        _trip(d(16, 7, 40), delay_min=120.0),      # verspaetet erfasst -> unzuverlaessig
        _trip(d(17, 6, 10), ort="HOME"),           # Gross-/Kleinschreibung egal
        _trip(d(18, 8, 0)),                        # gemessen -> uebersprungen
        _trip(d(20, 11, 8)),                       # heute -> zaehlt nicht
    ]
    result = departures_from_trips(trips, {"home"}, "2026-10-20", skip_dates={"2026-10-18"})
    assert result == {"2026-10-14": ["07:42", "12:30"], "2026-10-17": ["06:10"]}


def test_departures_from_trips_leere_eingabe_und_eigener_heimname():
    assert departures_from_trips([], {"home"}, "2026-10-20") == {}
    trips = [_trip(datetime(2026, 10, 14, 7, 42), ort="Zuhause"), {"start_ort": "Home"}]
    assert departures_from_trips(trips, {"zuhause"}, "2026-10-20") == {"2026-10-14": ["07:42"]}


def test_nachgerechnete_tage_zaehlen_nicht_in_der_steckdauer():
    tage = {"0": [
        {"date": "2026-10-05", "stunden": 8.0, "quelle": "fahrtenbuch"},
        {"date": "2026-10-12", "stunden": 10.0},
    ]}
    assert weekday_plug_window_profile_from_recent_days(tage) == {0: 10.0}


def test_folge_abfahrt_uneinheitlich_setzt_keine_harte_frist():
    # Bericht: nach 12 Uhr ging die Steuerung auf "now" (11 kW) statt sanft zu laden. Ursache: die
    # fruehste Zeit (frueh_roh, inkl. Ausreisser) einer UNEINHEITLICHEN 2. Abfahrt wurde als Frist
    # genommen -- eine seltene Besorgung um 12:10 machte aus 12:00 eine Frist in 10 Minuten.
    zweite = ["12:10", "14:30", "15:00", "16:45", "13:20", "17:30"]
    tage = {"0": [], "1": []}
    for i, t in enumerate(zweite):
        tage["0"].append({
            "date": f"2026-0{1 + i}-05", "stunden": 8.0, "erste_abfahrt": "07:30",
            "abfahrt_unsicher": False, "urlaub": False,
            "abfahrten": [{"hhmm": "07:30", "unsicher": False}, {"hhmm": t, "unsicher": False}],
        })
        tage["1"].append({
            "date": f"2026-0{1 + i}-06", "stunden": 8.0, "erste_abfahrt": "07:30",
            "abfahrt_unsicher": False, "urlaub": False,
            "abfahrten": [{"hhmm": "07:30", "unsicher": False}],
        })
    profil = plug_departure_profile(tage, 0, 1440, 3.0, 45, 4, 0.6, 10, 0.25)["wochentage"]
    assert profil[0]["folge"][0]["status"] == "uneinheitlich"  # Voraussetzung des Falls
    dl, quelle = _dl(_MO.replace(hour=12), profil)
    assert (_hhmm(dl), quelle) == ("Tue 07:30", "profil")  # keine Frist um 12:10


def test_folge_abfahrt_konsistent_zaehlt_als_frist():
    tage = {"0": []}
    for i, t in enumerate(["12:30", "12:35", "12:28", "12:32", "12:30"]):
        tage["0"].append({
            "date": f"2026-0{1 + i}-05", "stunden": 8.0, "erste_abfahrt": "07:30",
            "abfahrt_unsicher": False, "urlaub": False,
            "abfahrten": [{"hhmm": "07:30", "unsicher": False}, {"hhmm": t, "unsicher": False}],
        })
    profil = plug_departure_profile(tage, 0, 1440, 3.0, 45, 4, 0.6, 10, 0.25)["wochentage"]
    assert profil[0]["folge"][0]["status"] == "ok"
    assert _hhmm(_dl(_MO.replace(hour=10), profil)[0]) == "Mon 12:28"  # fruehester Nicht-Ausreisser


def test_entschaerfen_nach_mitternacht_abfahrt_heute_in_stunden_bleibt_sanft():
    # Bericht: nach 0:00 ging die Steuerung auf "now" (11 kW) statt sanft zu laden. Um 0:00 springt der
    # Rest-Bedarf heute auf den vollen Tagesschnitt; die Abfahrt (07:30) liegt aber 7,4 h entfernt.
    r = _ent(available=10.0, stunden=7.4, abfahrt_heute=True)  # Defizit 6 kWh -> 4,3 h + 0,5 < 7,4 h
    assert (r["modus"], r["grund"], r["halt"]) == ("minpv", "sofort_sanft", None)


def test_entschaerfen_nach_mitternacht_zu_grosses_defizit_oder_knappe_zeit_bleibt_now():
    # Auch mit Abfahrt heute: reicht der Mindeststrom bis dahin nicht, bleibt es bei "now"
    r = _ent(available=10.0, stunden=3.0, abfahrt_heute=True)  # Horizont max(2, 3) = 3 h < 4,8 h
    assert (r["modus"], r["grund"]) == ("now", "sofort_zu_langsam")
    r = _ent(available=-10.0, sofort=40.0, stunden=7.4, abfahrt_heute=True)  # 50 kWh = 36 h > 8 h Deckel
    assert (r["modus"], r["grund"]) == ("now", "sofort_zu_langsam")


def test_entschaerfen_tagsueber_abfahrt_erst_morgen_behaelt_kurzen_horizont():
    # Mittags mit Abfahrt morgen 06:00 (18 h): heute kann das Auto noch gebraucht werden -> weiter "now"
    r = _ent(available=10.0, stunden=18.0, abfahrt_heute=False)
    assert (r["modus"], r["grund"]) == ("now", "sofort_zu_langsam")
    r = _ent(available=10.0, stunden=None)  # unbekannte Frist wie bisher
    assert (r["modus"], r["grund"]) == ("now", "sofort_zu_langsam")


# ----- Nachlauf der Balancing-Vollladung bis 100 % (0.99.64) -----------------

def test_vollladung_nachlauf_aktiv_bis_100_zeit_und_abstecken():
    from engine import vollladung_nachlauf_aktiv

    nl = {"seit_ts": 1000.0, "erzwungen": True}
    args = (5400.0, 99.5)
    assert vollladung_nachlauf_aktiv(nl, 98.2, 1100.0, *args) is True
    assert vollladung_nachlauf_aktiv(nl, 99.4, 1100.0, *args) is True
    assert vollladung_nachlauf_aktiv(nl, 99.5, 1100.0, *args) is False  # fast 100 % erreicht
    assert vollladung_nachlauf_aktiv(nl, 100.0, 1100.0, *args) is False
    assert vollladung_nachlauf_aktiv(nl, 99.0, 1000.0 + 5401, *args) is False  # Zeitlimit (Auto hoert bei 99 % auf)
    assert vollladung_nachlauf_aktiv(nl, 99.0, 1100.0, *args, plugged=False) is False  # abgesteckt
    assert vollladung_nachlauf_aktiv(nl, 99.0, 1100.0, *args, plugged=None) is True  # unbekannt: weiter
    assert vollladung_nachlauf_aktiv(None, 99.0, 1100.0, *args) is False
    assert vollladung_nachlauf_aktiv({}, 99.0, 1100.0, *args) is False
    assert vollladung_nachlauf_aktiv(nl, None, 1100.0, *args) is False  # SoC unbekannt


# ----- erst minpv, dann spaet "now" (0.99.66) ---------------------------------

def test_entschaerfen_frist_erst_minpv_und_now_erst_gegen_ende():
    # Issue #65: Defizit 9,25 kWh, 5,85 h bis zur Frist, minpv einphasig 1,38 kW (zu langsam),
    # "now" schafft ~9,4 kW. Frueher sofort "now" (Mindestleistung als Massstab), jetzt erst minpv.
    kw = dict(available=10.35, sofort=5.0, min_kwh=19.6, sonne_unten=True, stunden=5.85, p=1.38)
    alt = _ent(**kw)  # ohne p_now: wie bisher
    assert (alt["modus"], alt["grund"]) == ("now", "frist")
    neu = _ent(p_now_kw=9.35, **kw)
    assert (neu["modus"], neu["grund"], neu["halt"]) == ("minpv", "nachladen_sanft", None)


def test_entschaerfen_frist_spaetester_start_von_now():
    # Spaeter am Morgen, minpv hat ein Stueck geliefert: erst wenn "now" gerade noch rechtzeitig
    # (plus 0,5 h Reserve) schafft, geht es auf "now". Defizit 2,6 kWh / 9,35 kW = 0,28 h + 0,5 h.
    kw = dict(available=17.0, sofort=5.0, min_kwh=19.6, sonne_unten=True, p=1.38, p_now_kw=9.35)
    assert _ent(stunden=0.9, **kw)["modus"] == "minpv"
    r = _ent(stunden=0.7, **kw)
    assert (r["modus"], r["grund"], r["halt"]) == ("now", "frist", "frist")


def test_entschaerfen_frist_p_now_nicht_groesser_als_mindestleistung_wird_ignoriert():
    kw = dict(available=10.35, sofort=5.0, min_kwh=19.6, sonne_unten=True, stunden=5.85, p=1.38)
    assert _ent(p_now_kw=1.0, **kw)["modus"] == "now"
    assert _ent(p_now_kw=None, **kw)["modus"] == "now"


def test_temperature_bucket_stable_flackert_nicht_um_die_grenze():
    b = (0.0, 10.0, 20.0)
    last = temperature_bucket_stable(9.8, b, None)
    assert last == "0-10°C"  # ohne Vorgaenger: wie temperature_bucket()
    for temp in (10.2, 9.9, 10.4, 9.6, 10.5):  # schwankt um 10 °C, bleibt im Band
        assert temperature_bucket_stable(temp, b, last) == "0-10°C"
    assert temperature_bucket_stable(11.5, b, last) == "10-20°C"  # klar darueber: Wechsel
    last = "10-20°C"
    for temp in (9.8, 10.4, 9.6):  # schwankt zurueck, bleibt im oberen Band
        assert temperature_bucket_stable(temp, b, last) == "10-20°C"
    assert temperature_bucket_stable(8.5, b, last) == "0-10°C"  # klar darunter: Wechsel
    assert temperature_bucket_stable(None, b, last) is None
    assert temperature_bucket_stable(15.0, b, "0-10°C") == "10-20°C"  # Vorgaenger nicht an dieser Grenze


# ----- last_trip_end_ort: Startort-Vorschlag aus der letzten Fahrt (#95) ------

def test_last_trip_end_ort_bestaetigte_fahrt():
    from engine import last_trip_end_ort

    fahrten = [
        {"start_ts": 100.0, "end_ts": 200.0, "end_ort": "Buero"},
        {"start_ts": 300.0, "end_ts": 400.0, "end_ort": "Zuhause"},
    ]
    assert last_trip_end_ort(fahrten, []) == "Zuhause"


def test_last_trip_end_ort_zeitlich_letzte_zaehlt_nicht_die_letzte_in_der_liste():
    from engine import last_trip_end_ort

    fahrten = [
        {"start_ts": 300.0, "end_ts": 400.0, "end_ort": "Zuhause"},
        {"start_ts": 100.0, "end_ts": 200.0, "end_ort": "Buero"},  # spaeter nachgetragen
    ]
    assert last_trip_end_ort(fahrten, []) == "Zuhause"


def test_last_trip_end_ort_offene_fahrt_als_ersatz_wenn_juenger():
    from engine import last_trip_end_ort

    fahrten = [{"start_ts": 100.0, "end_ts": 200.0, "end_ort": "Buero"}]
    pending = [{"start_ts": 300.0, "end_ts": 400.0, "end_ort_vorschlag": "Supermarkt"}]
    assert last_trip_end_ort(fahrten, pending) == "Supermarkt"


def test_last_trip_end_ort_bestaetigte_fahrt_hat_vorrang_bei_gleicher_zeit():
    from engine import last_trip_end_ort

    fahrten = [{"start_ts": 300.0, "end_ts": 400.0, "end_ort": "Zuhause"}]
    pending = [{"start_ts": 300.0, "end_ts": 400.0, "end_ort_vorschlag": "unterwegs"}]
    assert last_trip_end_ort(fahrten, pending) == "Zuhause"


def test_last_trip_end_ort_letzte_fahrt_ohne_endort_kein_rueckgriff_auf_aeltere():
    from engine import last_trip_end_ort

    fahrten = [
        {"start_ts": 100.0, "end_ts": 200.0, "end_ort": "Buero"},
        {"start_ts": 300.0, "end_ts": 400.0, "end_ort": ""},
    ]
    assert last_trip_end_ort(fahrten, []) is None


def test_last_trip_end_ort_leer_und_unbrauchbare_eintraege():
    from engine import last_trip_end_ort

    assert last_trip_end_ort(None, None) is None
    assert last_trip_end_ort([], []) is None
    assert last_trip_end_ort([{"end_ort": "X"}, "kaputt", None], []) is None  # ohne Zeitstempel
    assert last_trip_end_ort([{"start_ts": 1.0, "end_ts": 2.0, "end_ort": "  Zuhause  "}], []) == "Zuhause"


def test_last_trip_end_ort_ohne_end_ts_gilt_start_ts():
    from engine import last_trip_end_ort

    assert last_trip_end_ort([{"start_ts": 500.0, "end_ort": "Zuhause"}], []) == "Zuhause"


# ----- Haltezeit "frist" gilt nur fuer ihre Frist (Fall 2026-11-13) -----------

def _dt(day, hour, minute=0):
    return datetime(2026, 11, day, hour, minute, tzinfo=timezone.utc)


def test_halt_frist_gilt_gleiche_frist_in_der_zukunft():
    from engine import halt_frist_gilt

    assert halt_frist_gilt(_dt(13, 7, 34), _dt(13, 7, 34), _dt(13, 2, 0)) is True
    assert halt_frist_gilt(_dt(13, 7, 34), _dt(13, 7, 33), _dt(13, 2, 0)) is True  # Statistik rutscht um 1 min


def test_halt_frist_gilt_nicht_mehr_nach_ablauf_der_frist():
    from engine import halt_frist_gilt

    assert halt_frist_gilt(_dt(13, 7, 34), _dt(14, 9, 15), _dt(13, 8, 39)) is False  # Frist vorbei, naechste morgen


def test_halt_frist_gilt_nicht_bei_anderem_tag_oder_fehlenden_angaben():
    from engine import halt_frist_gilt

    assert halt_frist_gilt(_dt(13, 7, 34), _dt(14, 9, 15), _dt(13, 2, 0)) is False  # Frist auf anderen Tag gerutscht
    assert halt_frist_gilt(None, _dt(13, 7, 34), _dt(13, 2, 0)) is False  # Haltezeit aus aelterer Version
    assert halt_frist_gilt(_dt(13, 7, 34), None, _dt(13, 2, 0)) is False  # keine Frist mehr bekannt


def _entsch(halt, halt_frist_gueltig, hours=24.0):
    from engine import evcc_now_entschaerfen

    # verfuegbar 7,0 < min 10,7; sofort 5,9 <= verfuegbar; Sonne oben; viel Zeit bis zur Abfahrt
    return evcc_now_entschaerfen(
        "now", 7.0, 5.9, 10.7, False, hours, 1.4, halt=halt, halt_frist_gueltig=halt_frist_gueltig, p_now_kw=9.0,
    )


def test_halt_frist_haelt_now_solange_die_frist_gilt():
    assert _entsch("frist", True, hours=0.5)["modus"] == "now"
    assert _entsch("frist", True, hours=24.0)["modus"] == "now"  # bisheriges Verhalten bei gueltiger Frist


def test_halt_frist_wird_freigegeben_wenn_die_frist_nicht_mehr_gilt():
    out = _entsch("frist", False, hours=24.0)
    assert out == {"modus": "pv", "grund": "wartet_auf_sonnenuntergang", "halt": None}


def test_halt_frist_ungueltig_aber_echter_fristdruck_setzt_now_erneut():
    out = _entsch("frist", False, hours=0.5)  # 3,7 kWh in 0,5 h mit 9 kW nicht mehr sicher
    assert (out["modus"], out["grund"], out["halt"]) == ("now", "frist", "frist")


def test_halt_sofort_zu_langsam_bleibt_unveraendert_auch_bei_ungueltiger_frist():
    from engine import evcc_now_entschaerfen

    out = evcc_now_entschaerfen(
        "now", 5.0, 8.0, 10.7, False, 24.0, 1.4, halt="sofort_zu_langsam", halt_frist_gueltig=False,
    )
    assert (out["modus"], out["grund"]) == ("now", "sofort_zu_langsam")


# ----- tomorrow_need_due: Bedarf von morgen erst am Abend ---------------------

def test_tomorrow_need_due_nachts_nach_mitternacht_nicht():
    from engine import tomorrow_need_due

    # 00:43, Sonne unten: noch der heutige Tag, nicht "Abend davor"
    assert tomorrow_need_due(True, 0) is False
    assert tomorrow_need_due(True, 6) is False
    assert tomorrow_need_due(True, 11) is False


def test_tomorrow_need_due_tagsueber_nicht_und_abends_ja():
    from engine import tomorrow_need_due

    assert tomorrow_need_due(False, 14) is False  # Sonne oben
    assert tomorrow_need_due(True, 16) is True  # Sonnenuntergang im Winter
    assert tomorrow_need_due(True, 23) is True


def test_tomorrow_need_due_ohne_sonnenstand_ab_rueckfallstunde():
    from engine import tomorrow_need_due

    assert tomorrow_need_due(None, 17) is False
    assert tomorrow_need_due(None, 18) is True
    assert tomorrow_need_due(None, 2) is False


# ----- deduct_weekday_day / departures_from_trips: Sonderfahrt ----------------

def test_deduct_weekday_day_zieht_ab_und_laesst_rest_stehen():
    from engine import deduct_weekday_day

    days = {"1": [{"date": "2026-11-10", "kwh": 5.0}, {"date": "2026-11-17", "kwh": 20.0}]}
    neu, genommen = deduct_weekday_day(days, "2026-11-17", 16.0)
    assert genommen == 16.0
    assert neu["1"] == [{"date": "2026-11-10", "kwh": 5.0}, {"date": "2026-11-17", "kwh": 4.0}]
    assert days["1"][1]["kwh"] == 20.0  # Eingabe bleibt unveraendert


def test_deduct_weekday_day_nie_unter_null():
    from engine import deduct_weekday_day

    neu, genommen = deduct_weekday_day({"1": [{"date": "2026-11-17", "kwh": 3.0}]}, "2026-11-17", 16.0)
    assert genommen == 3.0
    assert neu["1"] == [{"date": "2026-11-17", "kwh": 0.0}]


def test_deduct_weekday_day_ohne_eintrag_zieht_nichts_ab():
    from engine import deduct_weekday_day

    days = {"1": [{"date": "2026-11-10", "kwh": 5.0}]}
    neu, genommen = deduct_weekday_day(days, "2026-11-17", 16.0)
    assert genommen == 0.0
    assert neu == days
    assert deduct_weekday_day({}, "2026-11-17", 1.0) == ({}, 0.0)


def test_departures_from_trips_ueberspringt_sonderfahrt():
    from engine import departures_from_trips

    tz = timezone.utc
    t1 = datetime(2026, 11, 10, 7, 30, tzinfo=tz).timestamp()
    t2 = datetime(2026, 11, 10, 18, 0, tzinfo=tz).timestamp()
    trips = [
        {"start_ort": "Zuhause", "start_ts": t1},
        {"start_ort": "Zuhause", "start_ts": t2, "sonderfahrt": True},
    ]
    res = departures_from_trips(trips, {"zuhause"}, "2026-11-17", tz=tz)
    assert res == {"2026-11-10": ["07:30"]}


# ----- Urlaubskalender: Zeitraeume ---------------------------------------------

def test_vacation_ranges_add_fasst_ueberlappende_und_angrenzende_zusammen():
    from engine import vacation_ranges_add

    r = vacation_ranges_add([], "2026-12-24", "2026-12-26")
    r = vacation_ranges_add(r, "2026-12-27", "2026-12-28")  # direkt anschliessend
    r = vacation_ranges_add(r, "2026-12-26", "2027-01-02")  # ueberlappend
    assert r == [{"von": "2026-12-24", "bis": "2027-01-02"}]


def test_vacation_ranges_add_sortiert_und_dreht_grenzen():
    from engine import vacation_ranges_add

    r = vacation_ranges_add([{"von": "2026-12-01", "bis": "2026-12-03"}], "2026-11-10", "2026-11-08")
    assert r == [{"von": "2026-11-08", "bis": "2026-11-10"}, {"von": "2026-12-01", "bis": "2026-12-03"}]


def test_vacation_ranges_remove_teilt_zeitraum():
    from engine import vacation_ranges_remove

    r = vacation_ranges_remove([{"von": "2026-12-20", "bis": "2026-12-31"}], "2026-12-24", "2026-12-26")
    assert r == [{"von": "2026-12-20", "bis": "2026-12-23"}, {"von": "2026-12-27", "bis": "2026-12-31"}]


def test_vacation_ranges_remove_einzelner_tag_und_ganzer_zeitraum():
    from engine import vacation_ranges_remove

    assert vacation_ranges_remove([{"von": "2026-12-24", "bis": "2026-12-24"}], "2026-12-24", "2026-12-24") == []
    assert vacation_ranges_remove([{"von": "2026-12-24", "bis": "2026-12-26"}], "2026-12-01", "2027-01-31") == []
    rest = vacation_ranges_remove([{"von": "2026-12-24", "bis": "2026-12-26"}], "2027-01-01", "2027-01-05")
    assert rest == [{"von": "2026-12-24", "bis": "2026-12-26"}]


def test_vacation_ranges_contains_grenzen_eingeschlossen():
    from engine import vacation_ranges_contains

    r = [{"von": "2026-12-24", "bis": "2026-12-26"}]
    assert vacation_ranges_contains(r, "2026-12-24") is True
    assert vacation_ranges_contains(r, "2026-12-26") is True
    assert vacation_ranges_contains(r, "2026-12-23") is False
    assert vacation_ranges_contains(r, "2026-12-27") is False
    assert vacation_ranges_contains(None, "2026-12-24") is False


def test_normalize_vacation_ranges_verwirft_kaputte_eintraege():
    from engine import normalize_vacation_ranges

    r = normalize_vacation_ranges([{"von": "kaputt", "bis": "2026-12-01"}, {"bis": "2026-12-01"}, None,
                                   {"von": "2026-12-01", "bis": "2026-12-02"}])
    assert r == [{"von": "2026-12-01", "bis": "2026-12-02"}]


# ----- Urlaubs-Kalender: Termine als Zeitfenster -------------------------------

def test_calendar_events_zeitfenster_mit_uhrzeit():
    from datetime import timezone as tzmod

    from engine import calendar_events_to_intervals

    tz = tzmod(timedelta(hours=1))
    r = calendar_events_to_intervals(
        [{"start": "2026-12-24T14:00:00+01:00", "end": "2026-12-28T10:00:00+01:00"}], tz
    )
    assert r == [[datetime(2026, 12, 24, 14, 0, tzinfo=tz).timestamp(), datetime(2026, 12, 28, 10, 0, tzinfo=tz).timestamp()]]


def test_calendar_events_ganztaegig_ende_exklusiv_und_lokale_tage():
    from datetime import timezone as tzmod

    from engine import calendar_events_to_intervals, intervals_contain

    tz = tzmod(timedelta(hours=1))
    r = calendar_events_to_intervals([{"start": "2026-12-24", "end": "2026-12-27"}], tz)
    assert intervals_contain(r, datetime(2026, 12, 24, 0, 0, tzinfo=tz).timestamp())
    assert intervals_contain(r, datetime(2026, 12, 26, 23, 59, tzinfo=tz).timestamp())
    assert not intervals_contain(r, datetime(2026, 12, 27, 0, 0, tzinfo=tz).timestamp())
    assert not intervals_contain(r, datetime(2026, 12, 23, 23, 59, tzinfo=tz).timestamp())


def test_calendar_events_ohne_zeitzone_gilt_lokal_und_kaputtes_faellt_weg():
    from datetime import timezone as tzmod

    from engine import calendar_events_to_intervals

    tz = tzmod(timedelta(hours=2))
    r = calendar_events_to_intervals(
        [
            {"start": "2026-07-01T08:00:00", "end": "2026-07-01T09:00:00"},
            {"start": "kaputt", "end": "2026-07-02"},
            {"start": "2026-07-03T10:00:00", "end": "2026-07-03T10:00:00"},  # leer
            None,
        ],
        tz,
    )
    assert r == [[datetime(2026, 7, 1, 8, 0, tzinfo=tz).timestamp(), datetime(2026, 7, 1, 9, 0, tzinfo=tz).timestamp()]]


def test_calendar_events_ueberlappende_termine_werden_zusammengefasst():
    from datetime import timezone as tzmod

    from engine import calendar_events_to_intervals

    tz = tzmod(timedelta(hours=1))
    r = calendar_events_to_intervals(
        [
            {"start": "2026-12-24", "end": "2026-12-26"},
            {"start": "2026-12-25T12:00:00+01:00", "end": "2026-12-28"},
        ],
        tz,
    )
    assert len(r) == 1
    assert r[0][0] == datetime(2026, 12, 24, 0, 0, tzinfo=tz).timestamp()
    assert r[0][1] == datetime(2026, 12, 28, 0, 0, tzinfo=tz).timestamp()


def test_intervals_coverage_s():
    from engine import intervals_coverage_s

    assert intervals_coverage_s([[100.0, 200.0]], 150.0, 300.0) == 50.0
    assert intervals_coverage_s([[100.0, 200.0]], 0.0, 50.0) == 0.0
    assert intervals_coverage_s([[0.0, 10.0], [20.0, 30.0]], 0.0, 100.0) == 20.0
    assert intervals_coverage_s(None, 0.0, 100.0) == 0.0


# ----- live_soc_consumption_kwh_100km: Reichweite aus dem Live-SoC-Zaehler ----------

_LIVE_KW = dict(
    window_days=60, min_day_km=15.0, min_total_km=80.0, plausible_min=8.0, plausible_max=40.0,
    temp_sigma_c=4.0, half_life_days=30.0, kernel_min_km=30.0,
)


def _tag(today, vor_tagen, km, kwh, temp=None):
    rec = {"d": (today - timedelta(days=vor_tagen)).isoformat(), "km": km, "kwh": kwh, "tw": 0.0, "tk": 0.0}
    if temp is not None:
        rec["tw"], rec["tk"] = temp * kwh, kwh
    return rec


def test_live_soc_verbrauch_einfaches_beispiel():
    from engine import live_soc_consumption_kwh_100km

    today = date(2026, 11, 17)
    days = [_tag(today, i, 40.0, 8.0) for i in range(1, 4)]
    assert live_soc_consumption_kwh_100km(days, today, None, **_LIVE_KW) == (20.0, 3)


def test_live_soc_verbrauch_kurzstreckentage_zaehlen_nicht():
    from engine import live_soc_consumption_kwh_100km

    today = date(2026, 11, 17)
    days = [_tag(today, i, 40.0, 8.0) for i in range(1, 4)] + [_tag(today, i, 5.0, 3.0) for i in range(4, 12)]
    assert live_soc_consumption_kwh_100km(days, today, None, **_LIVE_KW) == (20.0, 3)


def test_live_soc_verbrauch_zu_wenig_km_gibt_none():
    from engine import live_soc_consumption_kwh_100km

    today = date(2026, 11, 17)
    assert live_soc_consumption_kwh_100km([_tag(today, 1, 40.0, 8.0)], today, None, **_LIVE_KW) is None
    assert live_soc_consumption_kwh_100km([], today, None, **_LIVE_KW) is None
    assert live_soc_consumption_kwh_100km(None, today, None, **_LIVE_KW) is None


def test_live_soc_verbrauch_unplausible_und_zu_alte_tage_zaehlen_nicht():
    from engine import live_soc_consumption_kwh_100km

    today = date(2026, 11, 17)
    days = [_tag(today, i, 40.0, 8.0) for i in range(1, 4)]
    days += [_tag(today, 5, 40.0, 0.5), _tag(today, 6, 40.0, 30.0)]  # 1,25 und 75 kWh/100km
    days += [_tag(today, 90, 40.0, 8.0)]  # ausserhalb des Fensters
    assert live_soc_consumption_kwh_100km(days, today, None, **_LIVE_KW) == (20.0, 3)


def test_live_soc_verbrauch_temperatur_wirkt_glatt_ohne_sprung():
    from engine import live_soc_consumption_kwh_100km

    today = date(2026, 11, 17)
    days = (
        [_tag(today, i, 60.0, 18.0, temp=2.0) for i in range(1, 4)]  # kalt: 30 kWh/100km
        + [_tag(today, i, 60.0, 12.0, temp=18.0) for i in range(4, 7)]  # warm: 20 kWh/100km
    )
    kalt = live_soc_consumption_kwh_100km(days, today, 2.0, **_LIVE_KW)[0]
    warm = live_soc_consumption_kwh_100km(days, today, 18.0, **_LIVE_KW)[0]
    mitte = live_soc_consumption_kwh_100km(days, today, 10.0, **_LIVE_KW)[0]
    assert kalt > 28.0 and warm < 22.0
    assert warm < mitte < kalt
    # kein Sprung an einer frueheren Bandgrenze: 9,9 und 10,1 Grad liegen dicht beieinander
    unter = live_soc_consumption_kwh_100km(days, today, 9.9, **_LIVE_KW)[0]
    ueber = live_soc_consumption_kwh_100km(days, today, 10.1, **_LIVE_KW)[0]
    assert abs(unter - ueber) < 1.0  # 0,2 Grad: nur der echte Verlauf, kein Sprung von rund 10 kWh/100km


def test_live_soc_verbrauch_ohne_tage_bei_der_temperatur_gilt_nur_aktualitaet():
    from engine import live_soc_consumption_kwh_100km

    today = date(2026, 11, 17)
    days = (
        [_tag(today, i, 60.0, 18.0, temp=2.0) for i in range(1, 3)]
        + [_tag(today, i, 60.0, 12.0, temp=18.0) for i in range(3, 5)]
    )
    ohne_kern = live_soc_consumption_kwh_100km(days, today, None, **_LIVE_KW)[0]
    # -15 Grad: weit weg von allen Tagen, der Temperaturkern wuerde ins Leere greifen
    assert live_soc_consumption_kwh_100km(days, today, -15.0, **_LIVE_KW)[0] == ohne_kern


def test_live_soc_verbrauch_neuere_tage_zaehlen_mehr():
    from engine import live_soc_consumption_kwh_100km

    today = date(2026, 11, 17)
    days = [_tag(today, 1, 60.0, 18.0), _tag(today, 2, 60.0, 18.0), _tag(today, 50, 60.0, 12.0)]
    gewichtet = live_soc_consumption_kwh_100km(days, today, None, **_LIVE_KW)[0]
    assert 25.0 < gewichtet < 30.0  # naeher an den neuen 30 als am alten 20


# ----- Toleranz fuer die SoC-Rundung (1.1.2) ------------------------------

def test_entschaerfen_toleranz_gleicht_soc_rundung_aus():
    # Fall 2026-12-28: 14,0 kWh (28 %) bei Soll 14,04 kWh: ein Defizit von 0,04 kWh ist Rundung, kein Bedarf
    r = _ent(available=14.0, sofort=14.04, min_kwh=14.04, sonne_unten=False, stunden=16.0, toleranz_kwh=0.25)
    assert r["modus"] == "pv" and r["halt"] is None
    # ohne Toleranz (bisheriges Verhalten): sanft nachladen statt "pv"
    r = _ent(available=14.0, sofort=14.04, min_kwh=14.04, sonne_unten=False, stunden=16.0)
    assert r["modus"] == "minpv"


def test_entschaerfen_toleranz_loest_die_haltezeit():
    # Haltezeit "sofort_zu_langsam" bleibt ohne Toleranz stehen, mit Toleranz endet sie bei 14,0 von 14,04 kWh
    r = _ent(available=14.0, sofort=14.04, min_kwh=14.04, sonne_unten=False, stunden=16.0, halt="sofort_zu_langsam")
    assert (r["modus"], r["halt"]) == ("now", "sofort_zu_langsam")
    r = _ent(
        available=14.0, sofort=14.04, min_kwh=14.04, sonne_unten=False, stunden=16.0, halt="sofort_zu_langsam",
        toleranz_kwh=0.25,
    )
    assert (r["modus"], r["halt"]) == ("pv", None)
    # ein echtes Defizit (ueber der Toleranz) haelt die Haltezeit weiter
    r = _ent(
        available=13.5, sofort=14.04, min_kwh=14.04, sonne_unten=False, stunden=16.0, halt="sofort_zu_langsam",
        toleranz_kwh=0.25,
    )
    assert (r["modus"], r["halt"]) == ("now", "sofort_zu_langsam")


# ----- Einzelner frueher Ausreisser setzt nicht die Frist (Issue #138) --------

_DEP_TAG = dict(_DEP, window_start_min=0, window_end_min=1440)


def test_issue_138_sonntag_00_06_unter_elf_messungen():
    times = ["09:39", "11:23", "10:13", "13:28", "00:06", "09:39", "13:33", "13:51", "11:16", "13:40", "10:33"]
    stats = plug_departure_stats(_dep_entries(times), **_DEP_TAG)
    assert stats["n_gueltig"] == 11 and stats["n_ausreisser_frueh"] == 1
    assert stats["frueh_roh"] == "09:39"  # nicht 00:06
    assert stats["status"] == "uneinheitlich"


def test_zwei_fruehe_tage_unter_elf_zaehlen_weiter():
    times = ["07:00"] * 9 + ["05:30", "05:35"]
    stats = plug_departure_stats(_dep_entries(times), **_DEP)
    assert stats["frueh_roh"] == "05:35"  # nur ein Wert (10 % von 11) bleibt aussen vor


def test_ausreisser_unter_zehn_messungen_bleibt_massgeblich():
    stats = plug_departure_stats(_dep_entries(["07:00"] * 8 + ["05:30"]), **_DEP)
    assert stats["n_gueltig"] == 9 and stats["frueh_roh"] == "05:30"


def test_streuung_ohne_ausreisser_wird_nicht_verschoben():
    times = ["07:00", "07:05", "07:10", "07:15", "07:20", "07:25", "07:30", "07:35", "07:40", "07:45", "07:50"]
    stats = plug_departure_stats(_dep_entries(times), **_DEP)
    assert stats["n_ausreisser"] == 0 and stats["frueh_roh"] == "07:00"

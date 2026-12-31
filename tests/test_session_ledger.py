"""Session-Verzeichnis fuer evccs Ladelogbuch (engine.accumulate_sessions_ledger,
Issue #126): nachtraeglich zugeordnete und geaenderte Sessions werden nachgebucht."""
from engine import accumulate_new_sessions, accumulate_sessions_ledger


def session(day, energy, vehicle="Test EV", sid=None, finished_hour=12):
    return {
        "id": sid if sid is not None else day,
        "created": f"2026-01-{day:02d}T08:00:00+00:00",
        "finished": f"2026-01-{day:02d}T{finished_hour:02d}:00:00+00:00",
        "vehicle": vehicle, "chargedEnergy": energy, "price": energy * 0.25,
    }


def run(sessions, prev=None, seed=False):
    prev = prev or {"watermarks": {}, "kwh": {}, "cost": {}, "ledger": {}}
    return accumulate_sessions_ledger(sessions, prev["watermarks"], prev["kwh"], prev["cost"], prev["ledger"], seed)


def test_fall1_nachtraegliche_zuordnung_wird_nachgebucht():
    a, b = session(1, 20, ""), session(2, 10)
    r1 = run([a, b])
    assert r1["kwh"] == {"Test EV": 10.0} and r1["nachgebucht"] == 0
    a["vehicle"] = "Test EV"
    r2 = run([a, b], r1)
    assert r2["kwh"] == {"Test EV": 30.0}
    assert r2["cost"]["Test EV"] == 7.5
    assert r2["nachgebucht"] == 1 and r2["nachgebucht_kwh"] == 20.0


def test_fall2_aktualisierte_session_bucht_die_differenz():
    p = session(3, 0.05)
    r1 = run([p])
    p["finished"] = "2026-01-03T22:00:00+00:00"
    p["chargedEnergy"], p["price"] = 7, 1.75
    r2 = run([p], r1)
    assert round(r2["kwh"]["Test EV"], 6) == 7.0
    assert round(r2["cost"]["Test EV"], 6) == 1.75
    assert r2["nachgebucht"] == 1 and round(r2["nachgebucht_kwh"], 3) == 6.95


def test_idempotent_und_keine_doppelbuchung():
    sessions = [session(1, 5), session(2, 7)]
    r1 = run(sessions)
    r2 = run(sessions, r1)
    assert r2["kwh"] == r1["kwh"] == {"Test EV": 12.0}
    assert r2["nachgebucht"] == 0 and r2["ledger"] == r1["ledger"]


def test_verschwundene_session_bleibt_in_der_summe_und_wird_nicht_doppelt_gezaehlt():
    s1, s2 = session(1, 5), session(2, 7)
    r1 = run([s1, s2])
    r2 = run([s2], r1)                 # s1 rollt aus dem evcc-Log
    assert r2["kwh"] == {"Test EV": 12.0}
    r3 = run([s1, s2], r2)             # kurzzeitig gekuerztes Log, s1 ist wieder da
    assert r3["kwh"] == {"Test EV": 12.0} and r3["nachgebucht"] == 0


def test_laufende_session_zaehlt_nicht():
    laufend = session(4, 3)
    laufend["finished"] = "0001-01-01T00:00:00Z"
    assert run([laufend])["kwh"] == {}


def test_fahrzeugwechsel_verschiebt_den_betrag():
    s = session(1, 10, "Alt")
    r1 = run([s])
    s["vehicle"] = "Neu"
    r2 = run([s], r1)
    assert r2["kwh"]["Alt"] == 0.0 and r2["kwh"]["Neu"] == 10.0


def test_neue_evcc_id_nach_db_reset_wird_nicht_mit_alter_verwechselt():
    s_alt = session(1, 5, sid=1)
    r1 = run([s_alt])
    s_neu = session(2, 8, sid=1)       # gleiche ID, anderes created
    r2 = run([s_neu], r1)
    assert r2["kwh"] == {"Test EV": 13.0}


def test_migration_seed_bucht_nichts_zweimal():
    sessions = [session(1, 5), session(2, 7), session(3, 9)]
    # Bestand: alle drei waren schon gezaehlt (Laufsumme 21), Wasserzeichen am juengsten
    _, kwh0, cost0 = accumulate_new_sessions(sessions, {}, {}, {})
    wm0 = accumulate_new_sessions(sessions, {}, {}, {})[0]
    r = accumulate_sessions_ledger(sessions, wm0, kwh0, cost0, {}, seed=True)
    assert r["kwh"] == {"Test EV": 21.0} and r["nachgebucht"] == 0
    assert len(r["ledger"]) == 3
    # danach greift die Korrektur: eine bekannte Session wird groesser
    sessions[1]["chargedEnergy"] = 10
    r2 = accumulate_sessions_ledger(sessions, r["watermarks"], r["kwh"], r["cost"], r["ledger"])
    assert r2["kwh"] == {"Test EV": 24.0}


def test_migration_neue_session_ueber_wasserzeichen_wird_normal_gebucht():
    alt = session(1, 5)
    wm0, kwh0, cost0 = accumulate_new_sessions([alt], {}, {}, {})
    neu = session(5, 4)
    r = accumulate_sessions_ledger([alt, neu], wm0, kwh0, cost0, {}, seed=True)
    assert r["kwh"] == {"Test EV": 9.0} and r["nachgebucht"] == 0


def test_eingaben_bleiben_unveraendert_und_verzeichnis_ist_begrenzt():
    ledger = {"x@1": ["Test EV", 1.0, 0.25, 1.0]}
    kwh = {"Test EV": 1.0}
    accumulate_sessions_ledger([session(1, 5)], {}, kwh, {}, ledger)
    assert ledger == {"x@1": ["Test EV", 1.0, 0.25, 1.0]} and kwh == {"Test EV": 1.0}


def test_posten_fuer_periodengerechte_zuordnung():
    # Session von Tag 1 ist neu zugeordnet, Wasserzeichen steht schon bei Tag 5.
    r1 = run([session(5, 10)])
    r2 = run([session(1, 20), session(5, 10)], r1)
    assert [(p[0], p[2], p[3]) for p in r2["nachgebucht_posten"]] == [("Test EV", 20, 5.0)]
    # Aenderung einer bekannten Session: nur die Differenz, mit created der Session.
    r3 = run([session(1, 21.5), session(5, 10)], r2)
    assert [(p[0], p[2], round(p[3], 3)) for p in r3["nachgebucht_posten"]] == [("Test EV", 1.5, 0.375)]
    # Normale neue Session (neuer als das Wasserzeichen): kein Posten.
    r4 = run([session(1, 21.5), session(5, 10), session(7, 3)], r3)
    assert r4["nachgebucht_posten"] == []


def test_shift_period_baselines_nur_fuer_fruehere_perioden():
    from engine import shift_period_baselines_for_retro

    periods = {
        "day": {"key": "d1", "kwh": 100.0},
        "month": {"key": "m1", "kwh": 80.0},
        "year": {"key": "OLD", "kwh": 10.0},   # veraltet: bleibt unberuehrt
    }
    keys = {"day": "d1", "month": "m1", "year": "y1"}
    starts = {"day": 1000.0, "month": 500.0, "year": 100.0}
    # Session begann bei 700: vor "day" (1000), aber im Monat (>= 500).
    items = [("Test EV", 700.0, 2.0, 0.5), ("Anderes", 700.0, 9.0, 9.0)]
    out = shift_period_baselines_for_retro(periods, keys, starts, items, "Test EV", "kwh", 2)
    assert out["day"]["kwh"] == 102.0      # Tageswert bleibt gleich
    assert out["month"]["kwh"] == 80.0     # Monatswert steigt
    assert out["year"]["kwh"] == 10.0

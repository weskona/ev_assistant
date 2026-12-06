"""home_sessions: kumulative evcc-Zwischenstaende duerfen eine Session nicht
mehrfach zaehlen (Beobachtung 2026-12-06: 308 Eintraege, 1443 kWh bei 67 echten
Sessions und 432 kWh im Zaehler)."""
from datetime import datetime, timezone

from engine import collapse_home_sessions_by_evcc, home_session_continues, home_session_solar_and_cost


def _ts(day, hh, mm):
    return datetime(2026, 12, day, hh, mm, tzinfo=timezone.utc).timestamp()


def _evcc(created, finished, vehicle="eRifter"):
    def fmt(v):
        return "0001-01-01T00:00:00Z" if v is None else v.isoformat()
    return {"vehicle": vehicle, "created": fmt(created), "finished": fmt(finished)}


def _dt(day, hh, mm):
    return datetime(2026, 12, day, hh, mm, tzinfo=timezone.utc)


# ----- Neu: Ersetzen statt Anhaengen -------------------------------------

def test_offener_zwischenstand_wird_ersetzt():
    prev = {"ts": _ts(2, 21, 1), "kwh": 10.86, "kosten": 3.23, "offen": True}
    rec = {"ts": _ts(2, 21, 6), "kwh": 10.96, "kosten": 3.26, "offen": True, "ab_kwh": 10.86}
    assert home_session_continues(prev, rec)


def test_neue_evcc_session_wird_nicht_ersetzt_auch_wenn_sie_groesser_wird():
    """evcc beginnt bei angestecktem Auto eine neue Session (sessionEnergy
    faengt bei ~0 an): 1,9 kWh am Mittag, 8,3 kWh am Abend sind zwei Sessions."""
    prev = {"ts": _ts(4, 13, 13), "kwh": 1.86, "kosten": 0.55, "offen": True}
    rec = {"ts": _ts(5, 3, 39), "kwh": 8.3, "kosten": 2.47, "offen": True, "ab_kwh": 0.02}
    assert not home_session_continues(prev, rec)


def test_ohne_abschnittsstart_wird_nichts_ersetzt():
    prev = {"ts": _ts(2, 21, 1), "kwh": 10.86, "offen": True}
    assert not home_session_continues(prev, {"ts": _ts(2, 21, 6), "kwh": 10.96})


def test_neue_session_mit_kleinerer_kwh_wird_angehaengt():
    prev = {"ts": _ts(2, 21, 23), "kwh": 11.32, "kosten": 3.4, "offen": True}
    rec = {"ts": _ts(3, 17, 6), "kwh": 2.15, "kosten": 0.64, "offen": True, "ab_kwh": 0.0}
    assert not home_session_continues(prev, rec)


def test_abgeschlossener_eintrag_oder_altbestand_wird_nie_ersetzt():
    rec = {"ts": _ts(2, 21, 6), "kwh": 10.96, "ab_kwh": 10.86}
    assert not home_session_continues({"ts": _ts(2, 21, 1), "kwh": 10.86}, rec)  # ohne Marke
    assert not home_session_continues({"ts": _ts(2, 21, 1), "kwh": 10.86, "offen": False}, rec)
    assert not home_session_continues(None, rec)


def test_zu_grosser_abstand_oder_gesunkene_kosten_trennt():
    prev = {"ts": _ts(2, 8, 0), "kwh": 5.0, "kosten": 1.0, "offen": True}
    assert not home_session_continues(prev, {"ts": _ts(2, 21, 0), "kwh": 6.0, "kosten": 1.2, "ab_kwh": 5.0})  # 13 h
    assert not home_session_continues(prev, {"ts": _ts(2, 9, 0), "kwh": 6.0, "kosten": 0.5, "ab_kwh": 5.0})


# ----- Bestand: je evcc-Session nur der juengste Stand --------------------

def _bestand():
    """Neueste zuerst, wie home_sessions."""
    return [
        {"ts": _ts(5, 3, 39), "kwh": 8.3, "solar_pct": 0.0, "kosten": 2.47},       # laufende Session
        {"ts": _ts(3, 17, 6), "kwh": 2.15, "solar_pct": 0.0, "kosten": 0.64},      # eigene Session
        {"ts": _ts(2, 21, 23), "kwh": 11.32, "solar_pct": 0.0, "kosten": 3.37},
        {"ts": _ts(2, 21, 6), "kwh": 10.96, "solar_pct": 0.0, "kosten": 3.26},
        {"ts": _ts(2, 21, 1), "kwh": 10.86, "solar_pct": 0.0, "kosten": 3.23},
        {"ts": _ts(2, 20, 54), "kwh": 10.86, "solar_pct": 0.0, "kosten": 3.23},
        {"ts": _ts(2, 14, 31), "kwh": 3.44, "solar_pct": 0.1, "kosten": 1.02},     # eigene Session
    ]


def _evcc_sessions():
    return [
        _evcc(_dt(2, 14, 0), _dt(2, 14, 40)),
        _evcc(_dt(2, 20, 40), _dt(3, 6, 0)),
        _evcc(_dt(3, 17, 0), _dt(3, 17, 30)),
        _evcc(_dt(5, 3, 0), None),   # laeuft noch (Go-Nullzeit)
    ]


def test_bestand_wird_je_evcc_session_zusammengefasst():
    records = _bestand()
    cleaned, removed = collapse_home_sessions_by_evcc(records, _evcc_sessions(), "eRifter")
    assert removed == 3
    assert [r["kwh"] for r in cleaned] == [8.3, 2.15, 11.32, 3.44]  # Reihenfolge bleibt
    assert round(sum(r["kosten"] for r in cleaned), 2) == 7.5
    assert home_session_solar_and_cost(cleaned)["kosten_gesamt"] == 7.5


def test_eintrag_ohne_passende_session_und_anderes_fahrzeug_bleiben():
    records = _bestand() + [{"ts": _ts(1, 12, 0), "kwh": 4.0}]  # kein evcc-Fenster
    sessions = _evcc_sessions() + [_evcc(_dt(1, 11, 0), _dt(1, 13, 0), vehicle="Zweitwagen")]
    cleaned, removed = collapse_home_sessions_by_evcc(records, sessions, "eRifter")
    assert removed == 3
    assert {"ts": _ts(1, 12, 0), "kwh": 4.0} in cleaned


def test_ohne_evcc_sessions_bleibt_alles():
    records = _bestand()
    assert collapse_home_sessions_by_evcc(records, [], "eRifter") == (records, 0)
    assert collapse_home_sessions_by_evcc(records, [{"vehicle": "x", "created": "kaputt"}], None) == (records, 0)


def test_zwei_verschiedene_sessions_werden_nicht_zusammengelegt_auch_wenn_die_zweite_groesser_ist():
    records = [
        {"ts": _ts(3, 23, 45), "kwh": 8.32, "kosten": 2.48},
        {"ts": _ts(3, 17, 6), "kwh": 2.15, "kosten": 0.64},
    ]
    sessions = [_evcc(_dt(3, 17, 0), _dt(3, 17, 30)), _evcc(_dt(3, 23, 0), _dt(4, 0, 0))]
    cleaned, removed = collapse_home_sessions_by_evcc(records, sessions, "eRifter")
    assert removed == 0 and cleaned == records


def test_bereinigung_ist_idempotent():
    once, _ = collapse_home_sessions_by_evcc(_bestand(), _evcc_sessions(), "eRifter")
    twice, removed = collapse_home_sessions_by_evcc(once, _evcc_sessions(), "eRifter")
    assert removed == 0 and twice == once

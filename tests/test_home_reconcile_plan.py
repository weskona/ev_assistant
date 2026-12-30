"""Vorschau des Abgleichs der Heimladen-Laufsumme (engine.plan_home_sessions_reconciliation,
Issue #126): nur Mindest-Korrektur, die Laufsumme wird nie gesenkt."""
from engine import plan_home_sessions_reconciliation


def s(day, energy, vehicle="Test EV", price=None, finished=True):
    return {
        "id": day, "created": f"2026-01-{day:02d}T08:00:00+00:00",
        "finished": f"2026-01-{day:02d}T12:00:00+00:00" if finished else "0001-01-01T00:00:00Z",
        "vehicle": vehicle, "chargedEnergy": energy, "price": energy * 0.25 if price is None else price,
    }


def test_fehlende_energie_wird_als_differenz_gezeigt():
    plan = plan_home_sessions_reconciliation([s(1, 20), s(2, 10)], {"Test EV": 10.0}, {"Test EV": 2.5})
    assert len(plan) == 1
    row = plan[0]
    assert row["differenz_kwh"] == 20.0 and row["differenz_kosten"] == 5.0
    assert row["log_kwh"] == 30.0 and row["gebucht_kwh"] == 10.0
    assert row["aelteste"] == "2026-01-01" and row["sessions"] == 2 and row["korrigierbar"] is True


def test_laufsumme_ueber_log_wird_nie_gesenkt():
    # Verschwundene Sessions bleiben in der Laufsumme: Differenz 0, nicht negativ.
    row = plan_home_sessions_reconciliation([s(1, 10)], {"Test EV": 90.0}, {"Test EV": 20.0})[0]
    assert row["differenz_kwh"] == 0.0 and row["differenz_kosten"] == 0.0 and row["korrigierbar"] is False


def test_laufende_und_fahrzeuglose_sessions_zaehlen_nicht():
    plan = plan_home_sessions_reconciliation(
        [s(1, 10), s(2, 50, finished=False), s(3, 40, vehicle="")], {"Test EV": 10.0}, {"Test EV": 2.5}
    )
    assert len(plan) == 1 and plan[0]["log_kwh"] == 10.0 and plan[0]["korrigierbar"] is False


def test_mehrere_fahrzeuge_sortiert_und_unbekannte_laufsumme_ist_null():
    plan = plan_home_sessions_reconciliation([s(1, 5, "B"), s(2, 8, "A")], {"B": 5.0}, {})
    assert [r["fahrzeug"] for r in plan] == ["A", "B"]
    assert plan[0]["differenz_kwh"] == 8.0 and plan[1]["differenz_kwh"] == 0.0


def test_leere_eingabe():
    assert plan_home_sessions_reconciliation([], {}, {}) == []
    assert plan_home_sessions_reconciliation(None, None, None) == []


# --- periodengerechter Teil (plan_home_period_catchup) ---
from engine import plan_home_period_catchup  # noqa: E402

_START = {"month": 1767225600.0, "year": 1767225600.0 - 86400 * 30}  # 2026-01-01 bzw. 30 Tage frueher


def test_periode_zu_niedrig_zeigt_mindestdifferenz():
    sessions = [s(1, 20), s(2, 10)]  # beide am 1./2. Januar 2026
    rows = plan_home_period_catchup(sessions, "Test EV", _START, {
        "month": {"kwh": 10.0, "kosten": 2.5}, "year": {"kwh": 30.0, "kosten": 7.5},
    })
    month, year = rows
    assert month["differenz_kwh"] == 20.0 and month["differenz_kosten"] == 5.0 and month["sessions"] == 2
    assert year["differenz_kwh"] == 0.0 and year["differenz_kosten"] == 0.0


def test_periode_nur_sessions_ab_periodenbeginn_und_nur_dieses_fahrzeug():
    sessions = [s(1, 20), s(2, 10, "Anderes"), s(3, 5)]
    start = {"month": 1767225600.0 + 2 * 86400}
    rows = plan_home_period_catchup(sessions, "Test EV", start, {"month": {"kwh": 0.0, "kosten": 0.0}})
    assert rows[0]["sessions"] == 1 and rows[0]["differenz_kwh"] == 5.0


def test_periode_ohne_wert_und_laufende_session_werden_ausgelassen():
    rows = plan_home_period_catchup([s(1, 20, finished=False)], "Test EV", _START, {"month": {"kwh": 0.0, "kosten": 0.0}})
    assert [r["periode"] for r in rows] == ["month"] and rows[0]["sessions"] == 0 and rows[0]["differenz_kwh"] == 0.0

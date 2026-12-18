"""Datenbasis je Temperaturband (engine.trips_by_temp_bucket_from_totals):
Fahrten und km auch fuer Baender unter der Mindestanzahl, die Berechnung
des Verbrauchs bleibt unveraendert."""
from engine import consumption_by_temp_bucket_from_totals, trips_by_temp_bucket_from_totals

TOTALS = {
    "0-10°C": {"sum_kwh": 50.0, "sum_km": 212.44, "count": 14},
    "<0°C": {"sum_kwh": 6.0, "sum_km": 18.0, "count": 2},
}


def test_alle_baender_mit_mindestens_einer_fahrt():
    assert trips_by_temp_bucket_from_totals(TOTALS) == {
        "0-10°C": {"fahrten": 14, "km": 212.4},
        "<0°C": {"fahrten": 2, "km": 18.0},
    }


def test_leere_und_kaputte_eintraege_werden_uebergangen():
    totals = {
        "10-20°C": {"sum_kwh": 0.0, "sum_km": 0.0, "count": 0},
        ">20°C": "kaputt",
        "0-10°C": {"count": 3},
    }
    assert trips_by_temp_bucket_from_totals(totals) == {"0-10°C": {"fahrten": 3, "km": 0.0}}
    assert trips_by_temp_bucket_from_totals(None) == {}
    assert trips_by_temp_bucket_from_totals({}) == {}


def test_verbrauch_bleibt_auf_baender_ab_mindestanzahl_beschraenkt():
    assert set(consumption_by_temp_bucket_from_totals(TOTALS, 3)) == {"0-10°C"}

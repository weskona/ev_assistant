"""Eigene Heim-Sessions (ohne evcc) in evccs Form fuers Panel (Issue #127)."""
from engine import home_sessions_as_evcc_sessions


def test_umwandlung_in_evcc_form():
    out = home_sessions_as_evcc_sessions([{"ts": 1798320900.45, "kwh": 35.24, "solar_pct": 0.0, "kosten": 8.95}])
    assert len(out) == 1
    s = out[0]
    assert s["chargedEnergy"] == 35.24 and s["price"] == 8.95 and s["solarPercentage"] == 0.0
    assert s["created"] == s["finished"] and s["created"].startswith("2026-12-26")
    assert s["vehicle"] == "" and s["id"] == "home-1798320900"


def test_optionale_felder_fehlen_und_offene_session():
    out = home_sessions_as_evcc_sessions([{"ts": 1798320900, "kwh": 5, "offen": True}])
    assert "price" not in out[0] and "solarPercentage" not in out[0] and "finished" not in out[0]


def test_ungueltige_eintraege_werden_ausgelassen_reihenfolge_bleibt():
    recs = [{"ts": 200, "kwh": 2}, {"kwh": 1}, {"ts": 150, "kwh": 0}, "x", {"ts": 100, "kwh": 1}, {"ts": True, "kwh": 1}]
    out = home_sessions_as_evcc_sessions(recs)
    assert [o["chargedEnergy"] for o in out] == [2.0, 1.0]
    assert home_sessions_as_evcc_sessions(None) == []

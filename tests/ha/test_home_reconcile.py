"""Dienst reconcile_home_sessions (Issue #126): Vorschau aendert nichts,
"anwenden" bucht die Differenz und schiebt die Perioden-Baselines mit."""
from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry


@pytest.fixture(autouse=True)
async def _entries_entladen(hass):
    yield
    from custom_components.ev_assistant.const import DOMAIN

    for entry in hass.config_entries.async_entries(DOMAIN):
        await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()


def _s(day, energy, vehicle="Test EV"):
    return {
        "id": day, "created": f"2026-01-{day:02d}T08:00:00+00:00",
        "finished": f"2026-01-{day:02d}T12:00:00+00:00",
        "vehicle": vehicle, "chargedEnergy": energy, "price": energy * 0.25,
    }


async def _setup(hass, sessions, ok=True):
    from custom_components.ev_assistant.const import (
        CONF_SOC_ENTITY,
        CONF_USABLE_KWH,
        CONF_VEHICLE_HERSTELLER,
        CONF_VEHICLE_MODELL,
        DOMAIN,
    )

    entry = MockConfigEntry(domain=DOMAIN, entry_id="reco", data={
        CONF_VEHICLE_HERSTELLER: "Peugeot", CONF_VEHICLE_MODELL: "eRifter",
        CONF_SOC_ENTITY: "sensor.test_soc", CONF_USABLE_KWH: 50.0,
    })
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    coordinator = hass.data[DOMAIN][entry.entry_id]
    client = AsyncMock()
    client.async_get_sessions = AsyncMock(return_value=sessions)
    client.last_sessions_ok = ok
    coordinator._evcc_client = client
    coordinator._evcc_vehicle_key = lambda: "Test EV"
    return coordinator


async def test_vorschau_aendert_nichts(hass):
    c = await _setup(hass, [_s(1, 20), _s(2, 10)])
    c.data["home_kwh_accumulated"] = {"Test EV": 10.0}
    c.data["home_cost_accumulated"] = {"Test EV": 2.5}
    c.data["home_session_ledger_seeded"] = True
    # Verzeichnis kennt beide Sessions schon (alte Fehlbuchung unreparierbar).
    from engine import accumulate_sessions_ledger

    r = accumulate_sessions_ledger([_s(1, 20), _s(2, 10)], {}, {}, {}, {}, seed=True)
    c.data["home_session_ledger"], c.data["home_session_watermark"] = r["ledger"], r["watermarks"]
    result = await c.async_reconcile_home_sessions(apply=False)
    assert result["applied"] is False
    row = result["fahrzeuge"][0]
    assert row["differenz_kwh"] == 20.0 and row["dieser_eintrag"] is True
    assert c.data["home_kwh_accumulated"] == {"Test EV": 10.0}
    assert c.data.get("home_totals_vor_abgleich") is None


async def test_anwenden_bucht_differenz_und_sichert_alten_stand(hass):
    c = await _setup(hass, [_s(1, 20), _s(2, 10)])
    from engine import accumulate_sessions_ledger

    r = accumulate_sessions_ledger([_s(1, 20), _s(2, 10)], {}, {}, {}, {}, seed=True)
    c.data["home_session_ledger"], c.data["home_session_watermark"] = r["ledger"], r["watermarks"]
    c.data["home_session_ledger_seeded"] = True
    c.data["home_kwh_accumulated"] = {"Test EV": 10.0}
    c.data["home_cost_accumulated"] = {"Test EV": 2.5}
    c.data["kwh_periods"] = {"day": {"key": "x", "kwh": 4.0}}
    result = await c.async_reconcile_home_sessions(apply=True)
    assert result["applied"] is True
    assert c.data["home_kwh_accumulated"]["Test EV"] == 30.0
    assert c.data["home_cost_accumulated"]["Test EV"] == 7.5
    assert c.data["home_totals_vor_abgleich"]["kwh"] == 10.0
    assert c.data["kwh_periods"]["day"]["kwh"] == 24.0  # Baseline mitgeschoben
    # Zweiter Lauf: nichts mehr zu tun.
    again = await c.async_reconcile_home_sessions(apply=True)
    assert again["applied"] is False and c.data["home_kwh_accumulated"]["Test EV"] == 30.0


async def test_ohne_lesbares_log_passiert_nichts(hass):
    c = await _setup(hass, [], ok=False)
    c.data["home_kwh_accumulated"] = {"Test EV": 10.0}
    result = await c.async_reconcile_home_sessions(apply=True)
    assert result["applied"] is False and "grund" in result
    assert c.data["home_kwh_accumulated"] == {"Test EV": 10.0}


async def test_dienst_ist_registriert_und_liefert_antwort(hass):
    from custom_components.ev_assistant.const import DOMAIN

    c = await _setup(hass, [_s(1, 5)])
    assert hass.services.has_service(DOMAIN, "reconcile_home_sessions")
    resp = await hass.services.async_call(
        DOMAIN, "reconcile_home_sessions", {"config_entry_id": c.entry.entry_id},
        blocking=True, return_response=True,
    )
    assert resp["applied"] is False and "fahrzeuge" in resp


async def test_ohne_evcc_liefert_das_panel_die_heim_sessions(hass):
    """Issue #127: ohne evcc-Client kommen die eigenen Heim-Sessions in evccs Form."""
    c = await _setup(hass, [])
    c._evcc_client = None
    c.data["home_sessions"] = [{"ts": 1798320900.0, "kwh": 35.24, "solar_pct": 0.0, "kosten": 8.95}]
    sessions = await c.async_get_evcc_sessions()
    assert len(sessions) == 1 and sessions[0]["chargedEnergy"] == 35.24 and sessions[0]["price"] == 8.95


def _s_now(minutes_after_month_start, energy):
    from datetime import timedelta

    from homeassistant.util import dt as dt_util

    now = dt_util.now()
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0) + timedelta(minutes=minutes_after_month_start)
    return {
        "id": minutes_after_month_start, "created": start.isoformat(),
        "finished": (start + timedelta(minutes=30)).isoformat(),
        "vehicle": "Test EV", "chargedEnergy": energy, "price": energy * 0.25,
    }


async def _setup_perioden(hass, sessions, kwh_acc, cost_acc, month_base_kwh, month_base_cost, seeded_ledger=True):
    from engine import accumulate_sessions_ledger

    c = await _setup(hass, sessions)
    c._evcc_sessions_loaded = True
    c._evcc_state = {}
    if seeded_ledger:
        r = accumulate_sessions_ledger(sessions, {}, {}, {}, {}, seed=True)
        c.data["home_session_ledger"], c.data["home_session_watermark"] = r["ledger"], r["watermarks"]
        c.data["home_session_ledger_seeded"] = True
    c.data["home_kwh_accumulated"] = {"Test EV": kwh_acc}
    c.data["home_cost_accumulated"] = {"Test EV": cost_acc}
    c.data["savings_home_kwh_start"] = 0.0
    c.data["savings_home_cost_start"] = 0.0
    keys = c._period_keys()
    c.data["kwh_periods"] = {n: {"key": keys[n], "kwh": month_base_kwh} for n in ("month", "year")}
    c.data["cost_periods"] = {n: {"key": keys[n], "cost": month_base_cost} for n in ("month", "year")}
    # Tag/Woche mit Baseline 0: sonst legt der Abgleich sie neu an und zaehlt Sessions vom
    # Monatsersten mit, sobald dieser noch in der laufenden Woche/am heutigen Tag liegt
    # (Test haengt sonst vom Datum ab, z. B. am 1. Januar).
    for n in ("day", "week"):
        c.data["kwh_periods"][n] = {"key": keys[n], "kwh": 0.0}
        c.data["cost_periods"][n] = {"key": keys[n], "cost": 0.0}
    return c


async def test_abgleich_bucht_perioden_mit_sessions_des_zeitraums(hass):
    """Issue #126 (mtchecker): alle Sessions im aktuellen Monat -> Monat/Jahr steigen mit."""
    sessions = [_s_now(1, 20), _s_now(2, 10)]
    c = await _setup_perioden(hass, sessions, kwh_acc=10.0, cost_acc=2.5, month_base_kwh=0.0, month_base_cost=0.0)
    preview = await c.async_reconcile_home_sessions(apply=False)
    month = next(r for r in preview["perioden"] if r["periode"] == "month")
    assert month["differenz_kwh"] == 20.0 and month["wert_kwh"] == 10.0
    assert (await c.async_reconcile_home_sessions(apply=True))["applied"] is True
    assert c.data["home_kwh_accumulated"]["Test EV"] == 30.0
    for name in ("month", "year"):
        assert c._ev_kwh_nonexternal_total_since_setup() - c.data["kwh_periods"][name]["kwh"] == 30.0
        assert round(c._ev_cost_nonexternal_total_since_setup() - c.data["cost_periods"][name]["cost"], 2) == 7.5
    assert c.data["home_totals_vor_abgleich"]["delta_kwh"] == 20.0


async def test_nachziehen_nach_frueherem_abgleich_ohne_summe_zu_erhoehen(hass):
    """Beta-2-Abgleich hat die Korrektur aus allen Perioden herausgerechnet: Gesamtsumme
    stimmt (30), Monat zeigt nur 10. Erneuter Lauf zieht die Periode nach, Summe bleibt."""
    sessions = [_s_now(1, 20), _s_now(2, 10)]
    c = await _setup_perioden(hass, sessions, kwh_acc=30.0, cost_acc=7.5, month_base_kwh=20.0, month_base_cost=5.0)
    result = await c.async_reconcile_home_sessions(apply=True)
    assert result["applied"] is True
    assert c.data["home_kwh_accumulated"]["Test EV"] == 30.0
    assert c._ev_kwh_nonexternal_total_since_setup() - c.data["kwh_periods"]["month"]["kwh"] == 30.0
    # Wiederholung ist ein No-op.
    again = await c.async_reconcile_home_sessions(apply=True)
    assert again["applied"] is False and again["grund"] == "nichts zu korrigieren"
    assert c._ev_kwh_nonexternal_total_since_setup() - c.data["kwh_periods"]["month"]["kwh"] == 30.0


async def test_automatische_nachbuchung_aendert_aktuelle_periode_nicht(hass):
    """Eine nachtraeglich zugeordnete Session aus einer frueheren Periode erhoeht
    die Laufsumme, aber nicht den Wert der laufenden Periode (Issue #126)."""
    from homeassistant.util import dt as dt_util

    from custom_components.ev_assistant.const import DOMAIN  # noqa: F401

    now = dt_util.now()
    old = now.replace(year=now.year - 1, month=6, day=15, hour=8, minute=0, second=0, microsecond=0)
    old_s = {
        "id": 1, "created": old.isoformat(), "finished": (old.replace(hour=12)).isoformat(),
        "vehicle": "Test EV", "chargedEnergy": 20.0, "price": 5.0,
    }
    recent = (now.replace(hour=0, minute=0, second=0, microsecond=0)).isoformat()
    new_s = {
        "id": 2, "created": recent, "finished": recent,
        "vehicle": "Test EV", "chargedEnergy": 10.0, "price": 2.5,
    }
    c = await _setup(hass, [new_s])
    c._accumulate_home_sessions([new_s])
    c._update_kwh_periods()
    c._update_cost_periods()
    total_vorher = c.data["home_kwh_accumulated"]["Test EV"]
    year_baseline = c.data["kwh_periods"]["year"]["kwh"]
    assert c.data["kwh_periods"]["year"]["key"] == c._period_keys()["year"]
    # alte Session erscheint nachtraeglich fuer das Fahrzeug
    c._accumulate_home_sessions([old_s, new_s])
    assert round(c.data["home_kwh_accumulated"]["Test EV"] - total_vorher, 3) == 20.0
    # Jahres- und Monats-Baseline sind mitgewandert (Session liegt davor)
    assert round(c.data["kwh_periods"]["year"]["kwh"] - year_baseline, 3) == 20.0
    assert round(c.data["cost_periods"]["year"]["cost"], 3) >= 5.0

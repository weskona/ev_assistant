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

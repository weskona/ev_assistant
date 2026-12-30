"""Datenschutz (HACS-Aufnahme): Exporte nicht oeffentlich in www/, Orte nicht in Attributen,
gefaehrliche Dienste nur fuer Administratoren."""
import os
from unittest.mock import MagicMock

import pytest
from homeassistant.exceptions import Unauthorized


def test_legacy_exporte_werden_aus_www_verschoben_nicht_geloescht(tmp_path):
    from custom_components.ev_assistant.data_transfer import move_legacy_public_exports

    www, ziel = tmp_path / "www", tmp_path / "exports"
    www.mkdir()
    for n in ("ev_assistant_backup_abc.json", "ev_assistant_fahrtenbuch_abc.csv",
              "ev_assistant_event_log_abc.txt", "mein_bild.png", "ev_assistant_backup_x.exe"):
        (www / n).write_text("x")
    moved = move_legacy_public_exports(str(www), str(ziel))
    assert sorted(moved) == ["ev_assistant_backup_abc.json", "ev_assistant_event_log_abc.txt", "ev_assistant_fahrtenbuch_abc.csv"]
    assert sorted(os.listdir(www)) == ["ev_assistant_backup_x.exe", "mein_bild.png"]
    assert (ziel / "ev_assistant_backup_abc.json").read_text() == "x"
    assert move_legacy_public_exports(str(tmp_path / "gibt_es_nicht"), str(ziel)) == []


def test_attribute_enthalten_keine_orte_und_keinen_anbieter():
    from custom_components.ev_assistant.sensor import LastCostSensor, LastTripSensor

    coord = MagicMock()
    coord.data = {
        "history": [{"kwh": 5.0, "kosten": 2.0, "erfasst_ts": 10, "anbieter": "Ionity", "karte_id": 3}],
        "fahrten": [{"km": 12.0, "start_ort": "Zuhause", "end_ort": "Arzt Dr. X", "start_ts": 5.0}],
    }
    cost = LastCostSensor.__new__(LastCostSensor)
    cost.coordinator = coord
    attrs = cost.extra_state_attributes
    assert "anbieter" not in attrs and attrs["kwh"] == 5.0 and attrs["karte_id"] == 3
    trip = LastTripSensor.__new__(LastTripSensor)
    trip.coordinator = coord
    tattrs = trip.extra_state_attributes
    assert "start_ort" not in tattrs and "end_ort" not in tattrs and tattrs["km"] == 12.0


async def test_backup_restore_und_reset_nur_fuer_admins(hass):
    from homeassistant.core import Context

    from custom_components.ev_assistant import _register_services
    from custom_components.ev_assistant.const import DOMAIN

    _register_services(hass)
    user = MagicMock(is_admin=False)

    async def _get(uid):
        return user

    hass.auth.async_get_user = _get
    for service, data in (
        ("export_backup", {"config_entry_id": "x"}),
        ("restore_backup", {"config_entry_id": "x", "backup_data": "{}"}),
        ("reset_lifetime_kpis", {"config_entry_id": "x"}),
    ):
        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN, service, data, blocking=True, return_response=service == "export_backup",
                context=Context(user_id="nichtadmin"),
            )
    # ohne Benutzer (Automation/Skript) und als Admin: kein Unauthorized (unbekannte Entry -> leeres Ergebnis)
    user.is_admin = True
    res = await hass.services.async_call(
        DOMAIN, "export_backup", {"config_entry_id": "x"}, blocking=True, return_response=True,
        context=Context(user_id="admin"),
    )
    assert res == {}


def test_ereignisprotokoll_ws_nur_fuer_admins():
    from custom_components.ev_assistant import websocket_api as ws

    conn = MagicMock()
    conn.user.is_admin = False
    with pytest.raises(Unauthorized):
        ws._handle_event_log(MagicMock(), conn, {"id": 1, "type": "ev_assistant/event_log", "config_entry_id": "x"})


async def test_export_event_log_dienst_nur_fuer_admins(hass):
    from homeassistant.core import Context

    from custom_components.ev_assistant import _register_services
    from custom_components.ev_assistant.const import DOMAIN

    _register_services(hass)

    async def _get(uid):
        return MagicMock(is_admin=False)

    hass.auth.async_get_user = _get
    with pytest.raises(Unauthorized):
        await hass.services.async_call(
            DOMAIN, "export_event_log", {"config_entry_id": "x"}, blocking=True,
            return_response=True, context=Context(user_id="u"),
        )

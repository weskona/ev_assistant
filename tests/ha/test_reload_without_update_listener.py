"""Kein Update-Listener mehr (HA-Warnung "should use it for scheduling a reload"):
Aenderungen an entry.data stossen das Neuladen ausdruecklich an."""
from unittest.mock import patch

from homeassistant.config_entries import ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry


def test_kein_update_listener_im_setup():
    from pathlib import Path

    import custom_components.ev_assistant as pkg

    src = (Path(pkg.__file__)).read_text(encoding="utf-8")
    assert "add_update_listener" not in src


async def test_setter_laedt_geladenen_eintrag_neu_und_ungeladenen_nicht(hass):
    from custom_components.ev_assistant.const import DOMAIN
    from custom_components.ev_assistant.coordinator import EvAssistantCoordinator

    entry = MockConfigEntry(domain=DOMAIN, data={}, entry_id="reload1")
    entry.add_to_hass(hass)
    coordinator = EvAssistantCoordinator.__new__(EvAssistantCoordinator)
    coordinator.hass, coordinator.entry = hass, entry
    with patch.object(hass.config_entries, "async_schedule_reload") as sched:
        coordinator._schedule_entry_reload()  # nicht geladen
        sched.assert_not_called()
        entry.mock_state(hass, ConfigEntryState.LOADED)
        coordinator._schedule_entry_reload()
        sched.assert_called_once_with("reload1")

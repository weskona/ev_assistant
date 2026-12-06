"""home_sessions: ein offener evcc-Zwischenstand wird ersetzt statt angehaengt,
und der Bestand wird einmalig je evcc-Session bereinigt."""
from datetime import datetime, timezone

from pytest_homeassistant_custom_component.common import MockConfigEntry


async def _make_coordinator(hass, coordinators, entry_id="hsd1"):
    from custom_components.ev_assistant.const import DOMAIN
    from custom_components.ev_assistant.coordinator import EvAssistantCoordinator

    entry = MockConfigEntry(domain=DOMAIN, data={}, options={}, entry_id=entry_id)
    entry.add_to_hass(hass)
    coordinator = EvAssistantCoordinator(hass, entry)
    coordinators.append(coordinator)
    await coordinator.async_setup()
    return coordinator


def _ts(day, hh, mm):
    return datetime(2026, 12, day, hh, mm, tzinfo=timezone.utc).timestamp()


async def test_zwischenstaende_einer_session_zaehlen_einmal(hass, coordinators):
    coordinator = await _make_coordinator(hass, coordinators)
    coordinator.data["home_sessions"] = []
    await coordinator._record_home_session({"ts": _ts(2, 20, 54), "kwh": 10.86, "kosten": 3.23, "offen": True})
    await coordinator._record_home_session({"ts": _ts(2, 21, 6), "kwh": 10.96, "kosten": 3.26, "offen": True, "ab_kwh": 10.86})
    await coordinator._record_home_session({"ts": _ts(2, 21, 23), "kwh": 11.32, "kosten": 3.37, "ab_kwh": 10.96})  # abgesteckt
    assert [r["kwh"] for r in coordinator.data["home_sessions"]] == [11.32]
    # Neue Session danach (kleiner): eigener Eintrag
    await coordinator._record_home_session({"ts": _ts(3, 17, 6), "kwh": 2.15, "kosten": 0.64, "offen": True, "ab_kwh": 0.0})
    assert [r["kwh"] for r in coordinator.data["home_sessions"]] == [2.15, 11.32]
    stats = coordinator.home_session_stats()
    assert stats["kosten_gesamt"] == 4.01


async def test_bestand_wird_einmalig_bereinigt_mit_sicherung_und_ereignis(hass, coordinators):
    coordinator = await _make_coordinator(hass, coordinators, "hsd2")
    raw = [
        {"ts": _ts(2, 21, 23), "kwh": 11.32, "kosten": 3.37},
        {"ts": _ts(2, 21, 6), "kwh": 10.96, "kosten": 3.26},
        {"ts": _ts(2, 20, 54), "kwh": 10.86, "kosten": 3.23},
        {"ts": _ts(1, 12, 0), "kwh": 4.0, "kosten": 1.0},   # ohne evcc-Fenster
    ]
    coordinator.data["home_sessions"] = [dict(r) for r in raw]
    sessions = [{
        "vehicle": "eRifter",
        "created": datetime(2026, 12, 2, 20, 40, tzinfo=timezone.utc).isoformat(),
        "finished": datetime(2026, 12, 3, 6, 0, tzinfo=timezone.utc).isoformat(),
    }]
    version = coordinator._home_capacity_version

    assert coordinator._repair_home_sessions_duplicates([]) is False   # leeres Logbuch: nichts tun, kein Flag
    assert coordinator.data["home_sessions_dedup_repaired"] is False

    assert coordinator._repair_home_sessions_duplicates(sessions) is True
    assert [r["kwh"] for r in coordinator.data["home_sessions"]] == [11.32, 4.0]
    assert coordinator.data["home_sessions_vor_bereinigung"] == raw
    assert coordinator._home_capacity_version == version + 1
    assert any(e["kategorie"] == "home_sessions_bereinigt" for e in coordinator.data["event_log"])

    # Einmalig: zweiter Aufruf aendert nichts mehr.
    assert coordinator._repair_home_sessions_duplicates(sessions) is False
    assert len(coordinator.data["home_sessions"]) == 2


async def test_bereinigung_ohne_treffer_setzt_nur_das_flag(hass, coordinators):
    coordinator = await _make_coordinator(hass, coordinators, "hsd3")
    coordinator.data["home_sessions"] = [{"ts": _ts(1, 12, 0), "kwh": 4.0}]
    sessions = [{
        "vehicle": "eRifter",
        "created": datetime(2026, 12, 2, 20, 40, tzinfo=timezone.utc).isoformat(),
        "finished": datetime(2026, 12, 3, 6, 0, tzinfo=timezone.utc).isoformat(),
    }]
    assert coordinator._repair_home_sessions_duplicates(sessions) is True
    assert coordinator.data["home_sessions_dedup_repaired"] is True
    assert "home_sessions_vor_bereinigung" not in coordinator.data
    assert len(coordinator.data["home_sessions"]) == 1

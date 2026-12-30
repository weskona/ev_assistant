"""Glow-Karte als Dashboard-Karte zuschaltbar (settings_get/settings_set,
frontend.add_extra_js_url). Standard aus; nur Administratoren duerfen schalten."""
from unittest.mock import MagicMock, patch


async def test_standard_ist_aus_und_kaputte_datei_gilt_als_aus(hass):
    from custom_components.ev_assistant import glow_card

    assert await glow_card.async_get_settings(hass) == {"glow_card": False}
    with patch.object(glow_card.Store, "async_load", return_value={"glow_card": "ja"}):
        assert await glow_card.async_get_settings(hass) == {"glow_card": False}
    with patch.object(glow_card.Store, "async_load", side_effect=ValueError("kaputt")):
        assert await glow_card.async_get_settings(hass) == {"glow_card": False}


async def test_einschalten_laedt_karte_global_und_ausschalten_entfernt_sie(hass):
    from custom_components.ev_assistant import glow_card

    with patch("homeassistant.components.frontend.add_extra_js_url") as add, \
         patch("homeassistant.components.frontend.remove_extra_js_url") as rem:
        await glow_card.async_apply_glow_card(hass, True, "1.2.3")
        await glow_card.async_apply_glow_card(hass, True, "1.2.3")  # doppelt: nur einmal laden
        add.assert_called_once_with(hass, "/ev_assistant_static/mg-car-dashboard.js?v=1.2.3")
        rem.assert_not_called()
        await glow_card.async_apply_glow_card(hass, False, "1.2.3")
        rem.assert_called_once_with(hass, "/ev_assistant_static/mg-car-dashboard.js?v=1.2.3")
        await glow_card.async_apply_glow_card(hass, False, "1.2.3")
        rem.assert_called_once()


async def test_neue_version_tauscht_die_url(hass):
    from custom_components.ev_assistant import glow_card

    with patch("homeassistant.components.frontend.add_extra_js_url") as add, \
         patch("homeassistant.components.frontend.remove_extra_js_url") as rem:
        await glow_card.async_apply_glow_card(hass, True, "1.0")
        await glow_card.async_apply_glow_card(hass, True, "2.0")
        assert add.call_count == 2
        rem.assert_called_once_with(hass, "/ev_assistant_static/mg-car-dashboard.js?v=1.0")


async def test_fehler_im_frontend_stoert_nie(hass):
    from custom_components.ev_assistant import glow_card

    with patch("homeassistant.components.frontend.add_extra_js_url", side_effect=RuntimeError("x")):
        await glow_card.async_apply_glow_card(hass, True, "1.0")  # wirft nicht


async def test_settings_set_speichert_wendet_an_und_antwortet(hass):
    from custom_components.ev_assistant import glow_card

    conn = MagicMock()
    conn.user.is_admin = True
    with patch("homeassistant.components.frontend.add_extra_js_url") as add:
        glow_card._handle_settings_set(hass, conn, {"id": 5, "type": "ev_assistant/settings_set", "glow_card": True})
    await hass.async_block_till_done()
    conn.send_result.assert_called_once_with(5, {"glow_card": True})
    add.assert_called_once()
    assert await glow_card.async_get_settings(hass) == {"glow_card": True}
    conn2 = MagicMock()
    glow_card._handle_settings_get(hass, conn2, {"id": 6, "type": "ev_assistant/settings_get"})
    await hass.async_block_till_done()
    conn2.send_result.assert_called_once_with(6, {"glow_card": True})


async def test_settings_set_ohne_wert_ist_ein_fehler(hass):
    from custom_components.ev_assistant import glow_card

    conn = MagicMock()
    conn.user.is_admin = True
    glow_card._handle_settings_set(hass, conn, {"id": 1, "type": "ev_assistant/settings_set"})
    await hass.async_block_till_done()
    conn.send_error.assert_called_once()
    conn.send_result.assert_not_called()


async def test_settings_set_ist_nur_fuer_administratoren(hass):
    """Ein Nicht-Administrator bekommt Unauthorized (HA macht daraus die Fehlermeldung) und aendert nichts."""
    import pytest
    from homeassistant.exceptions import Unauthorized

    from custom_components.ev_assistant import glow_card

    conn = MagicMock()
    conn.user.is_admin = False
    with pytest.raises(Unauthorized):
        glow_card._handle_settings_set(hass, conn, {"id": 9, "type": "ev_assistant/settings_set", "glow_card": True})
    await hass.async_block_till_done()
    assert await glow_card.async_get_settings(hass) == {"glow_card": False}

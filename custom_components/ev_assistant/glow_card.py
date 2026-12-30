"""Glow-Karte als Dashboard-Karte zuschaltbar (Issue #12), wie bei Tariffy.

Die Karte (frontend/mg-car-dashboard.js) ist ohnehin das Seitenleisten-Panel.
Auf Wunsch laedt Home Assistant sie zusaetzlich auf jeder Seite
(`frontend.add_extra_js_url`), damit `type: custom:mg-car-dashboard` auch auf
normalen Dashboards funktioniert, ohne dass jemand eine Lovelace-Ressource
anlegt. Der Schalter gilt fuer die ganze Instanz (kein Fahrzeug) und liegt in
einem eigenen Store; Standard ist aus, damit sich ohne Zutun nichts aendert."""
from __future__ import annotations

import asyncio
import logging
from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import DOMAIN

_LOGGER = logging.getLogger(__name__)

SETTINGS_STORAGE_KEY = "ev_assistant.settings"
SETTINGS_VERSION = 1
CARD_FILE = "mg-car-dashboard.js"
CARD_STATIC_URL = "/ev_assistant_static"
SETTINGS_GET = "ev_assistant/settings_get"
SETTINGS_SET = "ev_assistant/settings_set"
_LOCK_KEY = "_ev_settings_lock"
_CARD_APPLIED_KEY = "_ev_card_applied"
DEFAULT_SETTINGS: dict[str, Any] = {"glow_card": False}


def _store(hass: HomeAssistant) -> Store:
    return Store(hass, SETTINGS_VERSION, SETTINGS_STORAGE_KEY)


async def async_get_settings(hass: HomeAssistant) -> dict[str, Any]:
    """Gespeicherte Einstellungen (fehlende oder kaputte Werte -> Standard)."""
    try:
        data = await _store(hass).async_load()
    except Exception as err:  # noqa: BLE001 - kaputte Datei darf nichts blockieren
        _LOGGER.warning("EV Assistant: Einstellungen nicht lesbar (%s), Standard wird verwendet", err)
        data = None
    result = dict(DEFAULT_SETTINGS)
    if isinstance(data, dict) and isinstance(data.get("glow_card"), bool):
        result["glow_card"] = data["glow_card"]
    return result


def _card_url(version: str) -> str:
    return f"{CARD_STATIC_URL}/{CARD_FILE}?v={version}"


async def async_apply_glow_card(hass: HomeAssistant, enabled: bool, version: str) -> None:
    """Karte global laden bzw. nicht mehr laden. Wirft nie.

    Das Abschalten wirkt ab dem naechsten Laden der Seite (ein schon geladenes
    Skript laesst sich im Browser nicht entladen)."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    try:
        from homeassistant.components import frontend

        url = _card_url(version)
        applied = domain_data.get(_CARD_APPLIED_KEY)
        if applied and (not enabled or applied != url):
            frontend.remove_extra_js_url(hass, applied)
            domain_data.pop(_CARD_APPLIED_KEY, None)
        if enabled and domain_data.get(_CARD_APPLIED_KEY) != url:
            frontend.add_extra_js_url(hass, url)
            domain_data[_CARD_APPLIED_KEY] = url
    except Exception as err:  # noqa: BLE001 - die Zusatzfunktion darf das Setup nie stoeren
        _LOGGER.warning("EV Assistant: Glow-Karte fuer Dashboards konnte nicht umgeschaltet werden (%s)", err)


async def async_setup_glow_card(hass: HomeAssistant, version: str) -> None:
    """Beim Start den gespeicherten Schalter anwenden."""
    settings = await async_get_settings(hass)
    await async_apply_glow_card(hass, settings["glow_card"], version)


def async_unload_glow_card(hass: HomeAssistant) -> None:
    """Beim Entladen des letzten Eintrags die Zusatz-URL entfernen (die Einstellung bleibt gespeichert)."""
    domain_data = hass.data.get(DOMAIN, {})
    applied = domain_data.pop(_CARD_APPLIED_KEY, None)
    if not applied:
        return
    try:
        from homeassistant.components import frontend

        frontend.remove_extra_js_url(hass, applied)
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("EV Assistant: Zusatz-URL der Karte nicht entfernt: %s", err)


def integration_version(hass: HomeAssistant) -> str:
    from homeassistant.loader import async_get_loaded_integration

    try:
        return str(async_get_loaded_integration(hass, DOMAIN).version)
    except Exception:  # noqa: BLE001
        return "0"


@websocket_api.websocket_command({vol.Required("type"): SETTINGS_GET})
@websocket_api.async_response
async def _handle_settings_get(hass: HomeAssistant, connection, msg) -> None:
    connection.send_result(msg["id"], await async_get_settings(hass))


@websocket_api.require_admin
@websocket_api.websocket_command({
    vol.Required("type"): SETTINGS_SET,
    vol.Optional("glow_card"): bool,
})
@websocket_api.async_response
async def _handle_settings_set(hass: HomeAssistant, connection, msg) -> None:
    """Instanzweite Einstellungen aendern (nur Administratoren)."""
    if "glow_card" not in msg:
        connection.send_error(msg["id"], websocket_api.ERR_INVALID_FORMAT, "nothing to change")
        return
    # eine Aenderung nach der anderen: zwei schnelle Aufrufe duerfen sich nicht ueberschreiben
    async with hass.data.setdefault(DOMAIN, {}).setdefault(_LOCK_KEY, asyncio.Lock()):
        new = await async_get_settings(hass)
        new["glow_card"] = msg["glow_card"]
        await _store(hass).async_save(new)
        await async_apply_glow_card(hass, new["glow_card"], integration_version(hass))
    connection.send_result(msg["id"], new)


def async_register_commands(hass: HomeAssistant) -> None:
    websocket_api.async_register_command(hass, _handle_settings_get)
    websocket_api.async_register_command(hass, _handle_settings_set)

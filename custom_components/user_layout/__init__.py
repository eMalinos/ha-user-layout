"""Let an admin set another user's default dashboard and sidebar.

The layout lives in the same per-user frontend data that the user's own
profile page writes, so the frontend picks it up natively.
"""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.frontend.storage import async_user_store
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, SupportsResponse
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_admin_service

DOMAIN = "user_layout"

ATTR_USER_ID = "user_id"
ATTR_DEFAULT_PANEL = "default_panel"
ATTR_PANEL_ORDER = "panel_order"
ATTR_HIDDEN_PANELS = "hidden_panels"

_PANEL_LIST = vol.All(cv.ensure_list, [cv.string])

SET_SCHEMA = vol.Schema(
    {
        vol.Required(ATTR_USER_ID): cv.string,
        vol.Optional(ATTR_DEFAULT_PANEL): vol.Any(None, cv.string),
        vol.Optional(ATTR_PANEL_ORDER): _PANEL_LIST,
        vol.Optional(ATTR_HIDDEN_PANELS): _PANEL_LIST,
    }
)
GET_SCHEMA = vol.Schema({vol.Required(ATTR_USER_ID): cv.string})


async def _user_data(hass: HomeAssistant, user_id: str) -> Any:
    """Return the frontend user store of a real, non-system user.

    This is the only place that uses Home Assistant's internal
    frontend.storage API; if it changes, fix it here.
    """
    user = await hass.auth.async_get_user(user_id)
    if user is None or user.system_generated:
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="invalid_user",
            translation_placeholders={"user_id": user_id},
        )
    return await async_user_store(hass, user_id)


async def async_get_layout(hass: HomeAssistant, user_id: str) -> dict[str, Any]:
    """Read a user's default panel, sidebar order and hidden sidebar items."""
    data = (await _user_data(hass, user_id)).data
    core = data.get("core") or {}
    sidebar = data.get("sidebar") or {}
    return {
        ATTR_DEFAULT_PANEL: core.get("default_panel"),
        ATTR_PANEL_ORDER: sidebar.get("panelOrder") or [],
        ATTR_HIDDEN_PANELS: sidebar.get("hiddenPanels") or [],
    }


async def async_set_layout(
    hass: HomeAssistant, user_id: str, changes: dict[str, Any]
) -> None:
    """Write the given layout keys; keys not given and other data stay as they are.

    An empty or None default panel removes the user's choice, so the
    system default applies again.
    """
    store = await _user_data(hass, user_id)
    if ATTR_DEFAULT_PANEL in changes:
        core = dict(store.data.get("core") or {})
        if changes[ATTR_DEFAULT_PANEL]:
            core["default_panel"] = changes[ATTR_DEFAULT_PANEL]
        else:
            core.pop("default_panel", None)
        await store.async_set_item("core", core)
    sidebar_changes = {
        frontend_key: changes[key]
        for key, frontend_key in (
            (ATTR_PANEL_ORDER, "panelOrder"),
            (ATTR_HIDDEN_PANELS, "hiddenPanels"),
        )
        if key in changes
    }
    if sidebar_changes:
        sidebar = {**(store.data.get("sidebar") or {}), **sidebar_changes}
        await store.async_set_item("sidebar", sidebar)


async def _handle_set(call: ServiceCall) -> None:
    data = dict(call.data)
    await async_set_layout(call.hass, data.pop(ATTR_USER_ID), data)


async def _handle_get(call: ServiceCall) -> dict[str, Any]:
    return await async_get_layout(call.hass, call.data[ATTR_USER_ID])


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Register the admin-only services."""
    async_register_admin_service(hass, DOMAIN, "set", _handle_set, SET_SCHEMA)
    async_register_admin_service(
        hass,
        DOMAIN,
        "get",
        _handle_get,
        GET_SCHEMA,
        supports_response=SupportsResponse.ONLY,
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Remove the services."""
    hass.services.async_remove(DOMAIN, "set")
    hass.services.async_remove(DOMAIN, "get")
    return True

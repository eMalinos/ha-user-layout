"""Tests for the user_layout services, options flow and unload."""

import pytest
from homeassistant.core import Context, HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import ServiceValidationError, Unauthorized
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.user_layout import DOMAIN
from custom_components.user_layout.config_flow import SYSTEM_DEFAULT


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Allow loading custom integrations in every test."""


@pytest.fixture
async def entry(hass: HomeAssistant) -> MockConfigEntry:
    entry = MockConfigEntry(domain=DOMAIN, title="User Layout")
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


@pytest.fixture
async def tablet(hass: HomeAssistant, hass_storage, hass_owner_user):
    """A non-admin user whose frontend data already holds foreign keys."""
    user = await hass.auth.async_create_user("Tablet", group_ids=["system-users"])
    assert not user.is_admin
    hass_storage[f"frontend.user_data_{user.id}"] = {
        "version": 1,
        "key": f"frontend.user_data_{user.id}",
        "data": {
            "core": {"showEntityIdPicker": True, "default_panel": "old"},
            "sidebar": {"panelOrder": ["map"], "hiddenPanels": [], "extra": 1},
            "language": {"language": "cs"},
        },
    }
    return user


async def _get(hass, user_id, context=None):
    return await hass.services.async_call(
        DOMAIN,
        "get",
        {"user_id": user_id},
        blocking=True,
        return_response=True,
        context=context,
    )


async def _set(hass, data, context=None):
    await hass.services.async_call(DOMAIN, "set", data, blocking=True, context=context)


async def test_set_merges_and_get_returns(hass, entry, tablet, hass_admin_user):
    from homeassistant.components.frontend.storage import async_user_store

    admin = Context(user_id=hass_admin_user.id)
    await _set(
        hass,
        {
            "user_id": tablet.id,
            "default_panel": "dashboard-tablet",
            "hidden_panels": ["logbook", "history"],
        },
        admin,
    )
    data = (await async_user_store(hass, tablet.id)).data
    assert data["core"] == {
        "showEntityIdPicker": True,
        "default_panel": "dashboard-tablet",
    }
    assert data["sidebar"] == {
        "panelOrder": ["map"],
        "hiddenPanels": ["logbook", "history"],
        "extra": 1,
    }
    assert data["language"] == {"language": "cs"}
    assert await _get(hass, tablet.id, admin) == {
        "default_panel": "dashboard-tablet",
        "panel_order": ["map"],
        "hidden_panels": ["logbook", "history"],
    }


@pytest.mark.parametrize("value", ["", None])
async def test_empty_default_panel_removes_key(hass, entry, tablet, value):
    await _set(hass, {"user_id": tablet.id, "default_panel": value})
    assert await _get(hass, tablet.id) == {
        "default_panel": None,
        "panel_order": ["map"],
        "hidden_panels": [],
    }


async def test_get_missing_data(hass, entry):
    user = await hass.auth.async_create_user("Fresh")
    assert await _get(hass, user.id) == {
        "default_panel": None,
        "panel_order": [],
        "hidden_panels": [],
    }


async def test_non_admin_unauthorized(hass, entry, tablet, hass_read_only_user):
    context = Context(user_id=hass_read_only_user.id)
    with pytest.raises(Unauthorized):
        await _set(hass, {"user_id": tablet.id, "default_panel": "x"}, context)
    with pytest.raises(Unauthorized):
        await _get(hass, tablet.id, context)


async def test_unknown_and_system_user(hass, entry):
    system = await hass.auth.async_create_system_user("Bot")
    for user_id in ("missing", system.id):
        with pytest.raises(ServiceValidationError):
            await _set(hass, {"user_id": user_id, "default_panel": "x"})
        with pytest.raises(ServiceValidationError):
            await _get(hass, user_id)


async def test_options_flow_writes_user_data(hass, entry, tablet):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["step_id"] == "init"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"user_id": tablet.id}
    )
    assert result["step_id"] == "layout"
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        {
            "default_panel": SYSTEM_DEFAULT,
            "hidden_panels": ["history"],
            "panel_order": ["energy", " ", "map"],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {}
    assert await _get(hass, tablet.id) == {
        "default_panel": None,
        "panel_order": ["energy", "map"],
        "hidden_panels": ["history"],
    }


async def test_config_flow_single_instance(hass):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": "user"}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_unload_removes_services(hass, entry):
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert not hass.services.has_service(DOMAIN, "set")
    assert not hass.services.has_service(DOMAIN, "get")


async def _layout_form(hass, entry, user_id):
    result = await hass.config_entries.options.async_init(entry.entry_id)
    return await hass.config_entries.options.async_configure(
        result["flow_id"], {"user_id": user_id}
    )


def _options(result, field):
    for key, selector in result["data_schema"].schema.items():
        if str(key) == field:
            return {option["value"] for option in selector.config["options"]}
    raise KeyError(field)


async def test_options_flow_clearing_fields_clears_data(hass, entry, tablet):
    await _set(hass, {"user_id": tablet.id, "hidden_panels": ["history"]})
    result = await _layout_form(hass, entry, tablet.id)
    # An emptied multi-value field is left out of the submitted data.
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {"default_panel": SYSTEM_DEFAULT}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert await _get(hass, tablet.id) == {
        "default_panel": None,
        "panel_order": [],
        "hidden_panels": [],
    }


async def test_options_flow_panel_choices(hass, entry, tablet, hass_admin_user):
    from homeassistant.components.frontend import async_register_built_in_panel

    async_register_built_in_panel(
        hass,
        "lovelace",
        "Admin only",
        frontend_url_path="admin-only",
        require_admin=True,
    )
    async_register_built_in_panel(
        hass,
        "lovelace",
        "Off sidebar",
        frontend_url_path="off-sidebar",
        show_in_sidebar=False,
    )
    async_register_built_in_panel(hass, "lovelace", "Kiosk", frontend_url_path="kiosk")

    result = await _layout_form(hass, entry, tablet.id)
    default_options = _options(result, "default_panel")
    hidden_options = _options(result, "hidden_panels")
    assert {"kiosk", "off-sidebar"} <= default_options
    assert "admin-only" not in default_options
    assert "kiosk" in hidden_options
    assert "off-sidebar" not in hidden_options
    assert "admin-only" not in hidden_options

    result = await _layout_form(hass, entry, hass_admin_user.id)
    assert "admin-only" in _options(result, "default_panel")
    assert "admin-only" in _options(result, "hidden_panels")

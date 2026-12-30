"""Config flow (one instance, no fields) and options flow editing a user's layout."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.frontend import DATA_PANELS
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
    SelectSelectorMode,
    TextSelector,
    TextSelectorConfig,
)

from . import (
    ATTR_DEFAULT_PANEL,
    ATTR_HIDDEN_PANELS,
    ATTR_PANEL_ORDER,
    ATTR_USER_ID,
    DOMAIN,
    async_get_layout,
    async_set_layout,
)

# Select value standing for "no personal choice, use the system default".
SYSTEM_DEFAULT = "__system_default__"


def _option(panel: Any) -> SelectOptionDict:
    return SelectOptionDict(
        value=panel.frontend_url_path,
        label=panel.sidebar_title or panel.frontend_url_path,
    )


class UserLayoutConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create the single User Layout entry (single_config_entry in manifest)."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> UserLayoutOptionsFlow:
        return UserLayoutOptionsFlow()

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is None:
            return self.async_show_form(step_id="user")
        return self.async_create_entry(title="User Layout", data={})


class UserLayoutOptionsFlow(OptionsFlow):
    """Pick a user, then edit their layout.

    Nothing is stored in the entry options: the user's own frontend data is
    the source of truth, written through the same function as the service.
    """

    _user_id: str
    _user_name: str
    _user_is_admin: bool

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            self._user_id = user_input[ATTR_USER_ID]
            user = await self.hass.auth.async_get_user(self._user_id)
            self._user_name = user.name if user and user.name else self._user_id
            self._user_is_admin = bool(user and user.is_admin)
            return await self.async_step_layout()
        users = [
            SelectOptionDict(value=user.id, label=user.name or user.id)
            for user in await self.hass.auth.async_get_users()
            if user.is_active and not user.system_generated
        ]
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(ATTR_USER_ID): SelectSelector(
                        SelectSelectorConfig(
                            options=users, mode=SelectSelectorMode.DROPDOWN
                        )
                    )
                }
            ),
        )

    async def async_step_layout(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            default_panel = user_input.get(ATTR_DEFAULT_PANEL, SYSTEM_DEFAULT)
            await async_set_layout(
                self.hass,
                self._user_id,
                {
                    ATTR_DEFAULT_PANEL: None
                    if default_panel == SYSTEM_DEFAULT
                    else default_panel,
                    ATTR_HIDDEN_PANELS: user_input.get(ATTR_HIDDEN_PANELS, []),
                    ATTR_PANEL_ORDER: [
                        path.strip()
                        for path in user_input.get(ATTR_PANEL_ORDER, [])
                        if path.strip()
                    ],
                },
            )
            return self.async_create_entry(data={})

        layout = await async_get_layout(self.hass, self._user_id)
        # Only panels the user can open; admin-only panels only for admins.
        user_panels = [
            panel
            for panel in self.hass.data.get(DATA_PANELS, {}).values()
            if panel.sidebar_title and (self._user_is_admin or not panel.require_admin)
        ]
        panels = [_option(panel) for panel in user_panels]
        sidebar_panels = [
            _option(panel) for panel in user_panels if panel.show_in_sidebar
        ]
        return self.async_show_form(
            step_id="layout",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        ATTR_DEFAULT_PANEL,
                        default=layout[ATTR_DEFAULT_PANEL] or SYSTEM_DEFAULT,
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=[
                                SelectOptionDict(
                                    value=SYSTEM_DEFAULT, label="System default"
                                ),
                                *panels,
                            ],
                            mode=SelectSelectorMode.DROPDOWN,
                            custom_value=True,
                            translation_key="default_panel",
                        )
                    ),
                    # suggested_value, not default: an emptied field must
                    # clear the stored value instead of restoring it.
                    vol.Optional(
                        ATTR_HIDDEN_PANELS,
                        description={"suggested_value": layout[ATTR_HIDDEN_PANELS]},
                    ): SelectSelector(
                        SelectSelectorConfig(
                            options=sidebar_panels,
                            multiple=True,
                            custom_value=True,
                            mode=SelectSelectorMode.DROPDOWN,
                        )
                    ),
                    vol.Optional(
                        ATTR_PANEL_ORDER,
                        description={"suggested_value": layout[ATTR_PANEL_ORDER]},
                    ): TextSelector(TextSelectorConfig(multiple=True)),
                }
            ),
            description_placeholders={"user": self._user_name},
        )

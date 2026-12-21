"""Zero-click Config Flow and optional Power-User Options Flow for Lumina Mood."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components.binary_sensor import DOMAIN as BINARY_SENSOR_DOMAIN
from homeassistant.components.light import DOMAIN as LIGHT_DOMAIN
from homeassistant.components.media_player import DOMAIN as MEDIA_PLAYER_DOMAIN
from homeassistant.components.sensor import DOMAIN as SENSOR_DOMAIN
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers import selector

from .const import (
    CONF_ACCENT_LIGHTS,
    CONF_AREA_IDS,
    CONF_AUTO_DISCOVER,
    CONF_DOOR_SENSORS,
    CONF_EMERGENCY_ALL_HA_LIGHTS,
    CONF_ENTRY_TYPE,
    CONF_EXCLUDED_LIGHTS,
    CONF_EXTRA_EMERGENCY_LIGHTS,
    CONF_FAKER_EXCLUDED_AREAS,
    CONF_ILLUMINANCE_SENSORS,
    CONF_MEDIA_PLAYERS,
    CONF_NAME,
    CONF_OCCUPANCY_SENSORS,
    CONF_PRIMARY_LIGHTS,
    CONF_SECONDARY_LIGHTS,
    CONF_TV_OFF_LIGHTS,
    CONF_WEATHER_ENTITY,
    DEFAULT_HUB_NAME,
    DOMAIN,
    ENTRY_TYPE_HUB,
    ENTRY_TYPE_ROOM,
    HUB_UNIQUE_ID,
)
from .discovery import (
    discover_areas_devices,
    get_areas_title,
    normalize_area_ids,
)


class LuminaMoodConfigFlow(ConfigFlow, domain=DOMAIN):
    """Zero-click setup for Rooms / Open-Plan Zones and the Central Home Controller."""

    VERSION = 1

    def _hub_already_configured(self) -> bool:
        """Return True if the Central Home Controller entry already exists."""
        return any(
            e.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_HUB or e.unique_id == HUB_UNIQUE_ID
            for e in self._async_current_entries()
        )

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Show Room vs Central Home menu (or jump straight to Room once Hub exists)."""
        if self._hub_already_configured():
            return await self.async_step_room(user_input)
        return self.async_show_menu(
            step_id="user",
            menu_options=["room", "hub"],
        )

    async def async_step_room(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Single-step zero-click Room / Open-Plan Zone setup."""
        errors: dict[str, str] = {}

        if user_input is not None:
            area_ids = list(normalize_area_ids(user_input))
            custom_name = (user_input.get(CONF_NAME) or "").strip()

            if not area_ids and not custom_name:
                errors["base"] = "area_or_name_required"
            else:
                if len(area_ids) == 1:
                    unique_key = f"area_{area_ids[0]}"
                elif area_ids:
                    unique_key = f"areas_{'_'.join(sorted(area_ids))}"
                else:
                    unique_key = f"room_{custom_name.lower()}"

                await self.async_set_unique_id(unique_key)
                self._abort_if_unique_id_configured()

                room_name = custom_name or get_areas_title(self.hass, area_ids)
                return self.async_create_entry(
                    title=room_name,
                    data={
                        CONF_ENTRY_TYPE: ENTRY_TYPE_ROOM,
                        CONF_AREA_IDS: area_ids,
                        CONF_NAME: room_name,
                        CONF_AUTO_DISCOVER: bool(area_ids),
                    },
                )

        schema = vol.Schema(
            {
                vol.Optional(CONF_AREA_IDS): selector.AreaSelector(
                    selector.AreaSelectorConfig(multiple=True)
                ),
                vol.Optional(CONF_NAME): selector.TextSelector(),
            }
        )

        return self.async_show_form(
            step_id="room",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_hub(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """One-click Central Home Controller setup for whole-home Night & Emergency modes."""
        await self.async_set_unique_id(HUB_UNIQUE_ID)
        self._abort_if_unique_id_configured()

        if user_input is not None:
            hub_name = (user_input.get(CONF_NAME) or "").strip() or DEFAULT_HUB_NAME
            return self.async_create_entry(
                title=hub_name,
                data={
                    CONF_ENTRY_TYPE: ENTRY_TYPE_HUB,
                    CONF_NAME: hub_name,
                },
            )

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_NAME,
                    default=DEFAULT_HUB_NAME,
                ): selector.TextSelector(),
            }
        )
        return self.async_show_form(step_id="hub", data_schema=schema)

    async def async_step_integration_discovery(
        self, discovery_info: dict[str, Any]
    ) -> ConfigFlowResult:
        """Auto-discovered 1-click prompt to enable the Central Home Controller."""
        await self.async_set_unique_id(HUB_UNIQUE_ID)
        self._abort_if_unique_id_configured()
        self.context["title_placeholders"] = {"name": DEFAULT_HUB_NAME}
        return await self.async_step_hub()

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> LuminaMoodOptionsFlow:
        """Return optional customization flow."""
        return LuminaMoodOptionsFlow()


class LuminaMoodOptionsFlow(OptionsFlow):
    """Optional power-user customization for Rooms or the Central Home Controller."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Route to Hub or Room options."""
        if self.config_entry.data.get(CONF_ENTRY_TYPE) == ENTRY_TYPE_HUB:
            return await self._async_step_hub_options(user_input)
        return await self._async_step_room_options(user_input)

    async def _async_step_hub_options(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Optional Emergency Mode light settings for the Central Home Controller."""
        current = {**self.config_entry.data, **self.config_entry.options}
        if user_input is not None:
            return self.async_create_entry(title="", data=dict(user_input))

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_EXTRA_EMERGENCY_LIGHTS,
                    default=list(current.get(CONF_EXTRA_EMERGENCY_LIGHTS) or ()),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=LIGHT_DOMAIN, multiple=True)
                ),
                vol.Optional(
                    CONF_EMERGENCY_ALL_HA_LIGHTS,
                    default=bool(current.get(CONF_EMERGENCY_ALL_HA_LIGHTS, False)),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_FAKER_EXCLUDED_AREAS,
                    default=list(current.get(CONF_FAKER_EXCLUDED_AREAS) or ()),
                ): selector.AreaSelector(
                    selector.AreaSelectorConfig(multiple=True)
                ),
            }
        )
        return self.async_show_form(step_id="hub_options", data_schema=schema)

    async def async_step_hub_options(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle Hub options form submission."""
        return await self._async_step_hub_options(user_input)

    async def _async_step_room_options(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Allow optional overrides without ever requiring manual configuration."""
        current = {**self.config_entry.data, **self.config_entry.options}
        area_ids = list(normalize_area_ids(current))
        discovered = discover_areas_devices(
            self.hass,
            area_ids,
            excluded_lights=set(current.get(CONF_EXCLUDED_LIGHTS) or ()),
        )

        if user_input is not None:
            cleaned = dict(user_input)
            # When auto_discover is enabled, do NOT freeze unchanged auto-discovered
            # lists into options—that way HA Labels and new Area devices keep syncing!
            if cleaned.get(CONF_AUTO_DISCOVER, True):
                new_areas = list(normalize_area_ids(cleaned))
                new_excluded = set(cleaned.get(CONF_EXCLUDED_LIGHTS) or ())
                fresh = discover_areas_devices(
                    self.hass, new_areas, excluded_lights=new_excluded
                )
                for key, auto_vals in (
                    (CONF_OCCUPANCY_SENSORS, fresh.occupancy_sensors),
                    (CONF_DOOR_SENSORS, fresh.door_sensors),
                    (CONF_ILLUMINANCE_SENSORS, fresh.illuminance_sensors),
                    (CONF_PRIMARY_LIGHTS, fresh.primary_lights),
                    (CONF_SECONDARY_LIGHTS, fresh.secondary_lights),
                    (CONF_ACCENT_LIGHTS, fresh.accent_lights),
                    (CONF_TV_OFF_LIGHTS, fresh.tv_off_lights),
                    (CONF_MEDIA_PLAYERS, fresh.media_players),
                ):
                    submitted = cleaned.get(key)
                    if submitted is not None and set(submitted) == set(auto_vals):
                        cleaned.pop(key, None)
                if cleaned.get(CONF_WEATHER_ENTITY) == fresh.weather_entity:
                    cleaned.pop(CONF_WEATHER_ENTITY, None)
            return self.async_create_entry(title="", data=cleaned)

        def _default_list(key: str, fallback: tuple[str, ...]) -> list[str]:
            val = current.get(key)
            if val:
                return list(val)
            return list(fallback)

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_AREA_IDS,
                    default=area_ids,
                ): selector.AreaSelector(selector.AreaSelectorConfig(multiple=True)),
                vol.Optional(
                    CONF_AUTO_DISCOVER,
                    default=current.get(CONF_AUTO_DISCOVER, bool(area_ids)),
                ): selector.BooleanSelector(),
                vol.Optional(
                    CONF_OCCUPANCY_SENSORS,
                    default=_default_list(
                        CONF_OCCUPANCY_SENSORS, discovered.occupancy_sensors
                    ),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain=BINARY_SENSOR_DOMAIN,
                        multiple=True,
                    )
                ),
                vol.Optional(
                    CONF_DOOR_SENSORS,
                    default=_default_list(
                        CONF_DOOR_SENSORS, discovered.door_sensors
                    ),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain=BINARY_SENSOR_DOMAIN,
                        multiple=True,
                    )
                ),
                vol.Optional(
                    CONF_ILLUMINANCE_SENSORS,
                    default=_default_list(
                        CONF_ILLUMINANCE_SENSORS, discovered.illuminance_sensors
                    ),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain=SENSOR_DOMAIN,
                        device_class=SensorDeviceClass.ILLUMINANCE,
                        multiple=True,
                    )
                ),
                vol.Optional(
                    CONF_PRIMARY_LIGHTS,
                    default=_default_list(
                        CONF_PRIMARY_LIGHTS, discovered.primary_lights
                    ),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=LIGHT_DOMAIN, multiple=True)
                ),
                vol.Optional(
                    CONF_SECONDARY_LIGHTS,
                    default=_default_list(
                        CONF_SECONDARY_LIGHTS, discovered.secondary_lights
                    ),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=LIGHT_DOMAIN, multiple=True)
                ),
                vol.Optional(
                    CONF_ACCENT_LIGHTS,
                    default=_default_list(CONF_ACCENT_LIGHTS, discovered.accent_lights),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=LIGHT_DOMAIN, multiple=True)
                ),
                vol.Optional(
                    CONF_EXCLUDED_LIGHTS,
                    default=list(current.get(CONF_EXCLUDED_LIGHTS) or ()),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=LIGHT_DOMAIN, multiple=True)
                ),
                vol.Optional(
                    CONF_TV_OFF_LIGHTS,
                    default=_default_list(
                        CONF_TV_OFF_LIGHTS, discovered.tv_off_lights
                    ),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain=LIGHT_DOMAIN, multiple=True)
                ),
                vol.Optional(
                    CONF_MEDIA_PLAYERS,
                    default=_default_list(CONF_MEDIA_PLAYERS, discovered.media_players),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain=[MEDIA_PLAYER_DOMAIN, "remote", BINARY_SENSOR_DOMAIN],
                        multiple=True,
                    )
                ),
                vol.Optional(
                    CONF_WEATHER_ENTITY,
                    description={
                        "suggested_value": current.get(CONF_WEATHER_ENTITY)
                        or discovered.weather_entity
                    },
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(domain="weather", multiple=False)
                ),
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema)

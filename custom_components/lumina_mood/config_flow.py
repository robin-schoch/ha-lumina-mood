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
    CONF_EXCLUDED_LIGHTS,
    CONF_ILLUMINANCE_SENSORS,
    CONF_MEDIA_PLAYERS,
    CONF_NAME,
    CONF_OCCUPANCY_SENSORS,
    CONF_PRIMARY_LIGHTS,
    CONF_SECONDARY_LIGHTS,
    CONF_WEATHER_ENTITY,
    DOMAIN,
)
from .discovery import (
    discover_areas_devices,
    get_areas_title,
    normalize_area_ids,
)


class LuminaMoodConfigFlow(ConfigFlow, domain=DOMAIN):
    """Single-step zero-click setup: pick one or more Home Assistant Areas and you are done."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the single zero-click setup step."""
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
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> LuminaMoodOptionsFlow:
        """Return optional customization flow."""
        return LuminaMoodOptionsFlow()


class LuminaMoodOptionsFlow(OptionsFlow):
    """Optional power-user customization of discovered areas, sensors, and light roles."""

    async def async_step_init(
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
                    (CONF_MEDIA_PLAYERS, fresh.media_players),
                ):
                    submitted = cleaned.get(key)
                    if submitted is not None and set(submitted) == set(auto_vals):
                        cleaned[key] = []
                if cleaned.get(CONF_WEATHER_ENTITY) == fresh.weather_entity:
                    cleaned[CONF_WEATHER_ENTITY] = None
            return self.async_create_entry(title="", data=cleaned)

        def _default_list(key: str, fallback: tuple[str, ...]) -> list[str]:
            val = current.get(key)
            if val is not None:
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
                    CONF_MEDIA_PLAYERS,
                    default=_default_list(CONF_MEDIA_PLAYERS, discovered.media_players),
                ): selector.EntitySelector(
                    selector.EntitySelectorConfig(
                        domain=MEDIA_PLAYER_DOMAIN, multiple=True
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

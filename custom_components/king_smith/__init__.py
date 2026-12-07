"""The Walkingpad integration."""

from __future__ import annotations

import logging

import voluptuous as vol

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry, ConfigType
from homeassistant.const import CONF_MAC, CONF_NAME, Platform
from homeassistant.core import HomeAssistant, ServiceCall, callback
from homeassistant.exceptions import ConfigEntryNotReady

from .const import DOMAIN
from .coordinator import WalkingPadCoordinator
from .walking_pad import WalkingPadApi

PLATFORMS: list[Platform] = [Platform.SWITCH, Platform.NUMBER, Platform.SENSOR]

SERVICE_CONNECT = "connect"
CONNECT_SCHEMA = vol.Schema({})
SERVICE_START_BELT = "start_belt"
START_BELT_SCHEMA = vol.Schema({})

_LOGGER = logging.getLogger(__name__)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the King Smith domain."""
    async_register_domain_actions(hass)
    return True


@callback
def async_register_domain_actions(hass: HomeAssistant) -> None:
    """Register the domain actions.

    Registered at domain setup so the actions stay available even while the
    config entry retries (the pad is powered off or not advertising); the
    handlers look the device up lazily.
    """

    async def async_connect(service: ServiceCall) -> None:
        """Connect to the Walking Pad now."""
        entry_data = next(iter(hass.data.get(DOMAIN, {}).values()), None)
        if entry_data is None:
            _LOGGER.warning("connect called but the Walking Pad is not set up")
            return
        await entry_data["device"].force_connect()

    hass.services.async_register(
        DOMAIN,
        SERVICE_CONNECT,
        async_connect,
        schema=CONNECT_SCHEMA,
    )

    async def async_start_belt(service: ServiceCall) -> None:
        """Start the Walking Pad belt."""
        entry_data = next(iter(hass.data.get(DOMAIN, {}).values()), None)
        if entry_data is None:
            _LOGGER.warning("start_belt called but the Walking Pad is not set up")
            return
        await entry_data["device"].start_belt()

    hass.services.async_register(
        DOMAIN,
        SERVICE_START_BELT,
        async_start_belt,
        schema=START_BELT_SCHEMA,
    )


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Walkingpad from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    address = entry.data.get(CONF_MAC)

    ble_device = bluetooth.async_ble_device_from_address(
        hass, entry.data.get(CONF_MAC), connectable=True
    )
    if ble_device is None:
        # Check if any HA scanner on:
        count_scanners = bluetooth.async_scanner_count(hass, connectable=True)
        if count_scanners < 1:
            raise ConfigEntryNotReady(
                "No bluetooth scanner detected. \
                Enable the bluetooth integration or ensure an esphome device \
                is running as a bluetooth proxy"
            )
        raise ConfigEntryNotReady(f"Could not find Walkingpad with address {address}")

    name = entry.data.get(CONF_NAME) or DOMAIN
    walking_pad = WalkingPadApi(name, ble_device, hass)

    hass.data[DOMAIN][entry.entry_id] = {
        "device": walking_pad,
        "coordinator": WalkingPadCoordinator(hass, walking_pad, entry.entry_id),
    }
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    if unload_ok := await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        hass.data[DOMAIN].pop(entry.entry_id)

    bluetooth.async_rediscover_address(hass, entry.data.get(CONF_MAC))

    return unload_ok


async def async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload config entry."""
    await async_unload_entry(hass, entry)
    await async_setup_entry(hass, entry)

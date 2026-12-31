"""Tests for Udiconnect Plus setup and migration."""

from __future__ import annotations

import aiohttp
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er
from homeassistant.setup import async_setup_component
from pytest_homeassistant_custom_component.common import MockConfigEntry
from pytest_homeassistant_custom_component.typing import WebSocketGenerator

from custom_components.udiconnect_plus.const import CONF_DEVICE_UUID, DOMAIN

from .conftest import (
    LOGIN_URL,
    SALA_KEY,
    TEST_EMAIL,
    TEST_PASSWORD,
    TEST_UUID,
    CloudMock,
    entity_id,
    get_device,
    setup_integration,
)


async def test_setup_and_unload(
    hass: HomeAssistant, cloud: CloudMock, mock_config_entry: MockConfigEntry
) -> None:
    assert await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.LOADED

    assert hass.states.get(entity_id("cover", "persiana_sala")) is not None
    assert hass.states.get(entity_id("cover", "persiana_quarto")) is not None
    assert (
        hass.states.get(entity_id("cover", "fechadura_entrada", area="escritorio"))
        is None
    )
    assert (
        hass.states.get(entity_id("binary_sensor", "persiana_sala_connectivity"))
        is not None
    )
    assert (
        hass.states.get(entity_id("binary_sensor", "persiana_sala_low_battery"))
        is not None
    )
    assert (
        hass.states.get(
            entity_id(
                "binary_sensor", "fechadura_entrada_connectivity", area="escritorio"
            )
        )
        is not None
    )
    assert hass.states.get(entity_id("update", "persiana_sala_firmware")) is not None

    device = get_device(hass, mock_config_entry, SALA_KEY)
    assert device is not None
    assert device.name == "Persiana Sala"
    assert device.manufacturer == "Udinese"
    assert device.model == "UDIN-4205"
    assert device.sw_version == "2.1.3.0"
    assert device.connections == {(dr.CONNECTION_NETWORK_MAC, "aa:bb:cc:dd:ee:01")}

    assert await hass.config_entries.async_unload(mock_config_entry.entry_id)
    await hass.async_block_till_done()
    assert mock_config_entry.state is ConfigEntryState.NOT_LOADED


async def test_setup_invalid_auth_starts_reauth(
    hass: HomeAssistant, cloud: CloudMock, mock_config_entry: MockConfigEntry
) -> None:
    cloud.login_status = 401
    assert not await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_ERROR

    flows = hass.config_entries.flow.async_progress_by_handler(DOMAIN)
    assert len(flows) == 1
    assert flows[0]["context"]["source"] == SOURCE_REAUTH


async def test_setup_cloud_unreachable_retries(
    hass: HomeAssistant,
    cloud: CloudMock,
    mock_config_entry: MockConfigEntry,
    aioclient_mock,
) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.post(LOGIN_URL, exc=aiohttp.ClientConnectionError("down"))
    assert not await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_setup_degraded_payload_retries(
    hass: HomeAssistant, cloud: CloudMock, mock_config_entry: MockConfigEntry
) -> None:
    cloud.payload = {"account": {}}
    assert not await setup_integration(hass, mock_config_entry)
    assert mock_config_entry.state is ConfigEntryState.SETUP_RETRY


async def test_migrate_legacy_v1_entry(hass: HomeAssistant, cloud: CloudMock) -> None:
    legacy = MockConfigEntry(
        domain=DOMAIN,
        title=f"Udiconnect Plus ({TEST_EMAIL})",
        version=1,
        data={"E-Mail": TEST_EMAIL, "Password": TEST_PASSWORD},
    )
    legacy.add_to_hass(hass)

    registry = er.async_get(hass)
    registry.async_get_or_create(
        "cover",
        DOMAIN,
        "udiconnect_plus_device_id_101",
        config_entry=legacy,
        suggested_object_id="persiana_sala_antiga",
    )

    assert await hass.config_entries.async_setup(legacy.entry_id)
    await hass.async_block_till_done()

    assert legacy.state is ConfigEntryState.LOADED
    assert legacy.version == 3
    assert legacy.unique_id == TEST_EMAIL
    assert legacy.data[CONF_EMAIL] == TEST_EMAIL
    assert legacy.data[CONF_PASSWORD] == TEST_PASSWORD
    assert len(legacy.data[CONF_DEVICE_UUID]) == 36
    assert "E-Mail" not in legacy.data

    entry = registry.async_get("cover.persiana_sala_antiga")
    assert entry is not None
    assert entry.unique_id == SALA_KEY
    assert hass.states.get("cover.persiana_sala_antiga").state == "open"


async def test_migrate_legacy_entry_without_credentials_fails(
    hass: HomeAssistant, cloud: CloudMock
) -> None:
    legacy = MockConfigEntry(domain=DOMAIN, version=1, data={"E-Mail": TEST_EMAIL})
    legacy.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(legacy.entry_id)
    assert legacy.state is ConfigEntryState.MIGRATION_ERROR


async def test_future_version_is_not_downgraded(
    hass: HomeAssistant, cloud: CloudMock
) -> None:
    future = MockConfigEntry(
        domain=DOMAIN,
        version=4,
        data={
            CONF_EMAIL: TEST_EMAIL,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_DEVICE_UUID: "x",
        },
    )
    future.add_to_hass(hass)
    assert not await hass.config_entries.async_setup(future.entry_id)
    assert future.state is ConfigEntryState.MIGRATION_ERROR


def _v2_entry() -> MockConfigEntry:
    """Return a config entry as 1.0.2 created it."""
    return MockConfigEntry(
        domain=DOMAIN,
        title=TEST_EMAIL,
        unique_id=TEST_EMAIL,
        version=2,
        data={
            CONF_EMAIL: TEST_EMAIL,
            CONF_PASSWORD: TEST_PASSWORD,
            CONF_DEVICE_UUID: TEST_UUID,
        },
    )


async def test_migrate_device_id_registry_entries(
    hass: HomeAssistant, cloud: CloudMock
) -> None:
    entry = _v2_entry()
    entry.add_to_hass(hass)

    device_registry = dr.async_get(hass)
    entity_registry = er.async_get(hass)
    device = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "101")}
    )
    for domain, unique_id, object_id in (
        ("cover", "101", "sala"),
        ("binary_sensor", "101_connectivity", "sala_online"),
        ("binary_sensor", "101_low_battery", "sala_battery"),
        ("update", "101_firmware", "sala_firmware"),
        ("cover", "90001", "sala_before_renumbering"),
        ("cover", "102", "quarto"),
    ):
        entity_registry.async_get_or_create(
            domain,
            DOMAIN,
            unique_id,
            config_entry=entry,
            suggested_object_id=object_id,
        )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.version == 3
    assert {
        entity_id: entity_registry.async_get(entity_id).unique_id
        for entity_id in (
            "cover.sala",
            "binary_sensor.sala_online",
            "binary_sensor.sala_battery",
            "update.sala_firmware",
        )
    } == {
        "cover.sala": SALA_KEY,
        "binary_sensor.sala_online": f"{SALA_KEY}_connectivity",
        "binary_sensor.sala_battery": f"{SALA_KEY}_low_battery",
        "update.sala_firmware": f"{SALA_KEY}_firmware",
    }
    assert hass.states.get("cover.sala").state == "open"

    # an id the cloud no longer reports cannot be mapped
    stale = entity_registry.async_get("cover.sala_before_renumbering")
    assert stale.unique_id == "90001"
    # no deviceUS: the deviceId stays
    assert entity_registry.async_get("cover.quarto").unique_id == "102"

    # nothing was created next to the migrated entries
    entries = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    assert len([e for e in entries if e.unique_id.startswith(SALA_KEY)]) == 4
    assert device_registry.async_get(device.id).identifiers == {(DOMAIN, SALA_KEY)}
    devices = dr.async_entries_for_config_entry(device_registry, entry.entry_id)
    assert len(devices) == 3


async def test_migrate_device_that_is_already_duplicated(
    hass: HomeAssistant, cloud: CloudMock
) -> None:
    # What a renumbering leaves behind on 1.0.2: the old and the new id on the
    # same device, each with its own entities.
    entry = _v2_entry()
    entry.add_to_hass(hass)

    device_registry = dr.async_get(hass)
    entity_registry = er.async_get(hass)
    device = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, "90001"), (DOMAIN, "101")},
        connections={(dr.CONNECTION_NETWORK_MAC, "aa:bb:cc:dd:ee:01")},
    )
    for unique_id, object_id in (("90001", "sala"), ("101", "sala_2")):
        entity_registry.async_get_or_create(
            "cover",
            DOMAIN,
            unique_id,
            config_entry=entry,
            device_id=device.id,
            suggested_object_id=object_id,
        )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entity_registry.async_get("cover.sala").unique_id == "90001"
    assert entity_registry.async_get("cover.sala_2").unique_id == SALA_KEY
    assert hass.states.get("cover.sala_2").state == "open"
    assert device_registry.async_get(device.id).identifiers == {
        (DOMAIN, "90001"),
        (DOMAIN, SALA_KEY),
    }
    devices = dr.async_entries_for_config_entry(device_registry, entry.entry_id)
    assert len(devices) == 3
    entries = er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    assert len([e for e in entries if e.domain == "cover"]) == 3  # plus the quarto


async def test_migrate_device_ids_skips_ids_already_taken(
    hass: HomeAssistant, cloud: CloudMock
) -> None:
    entry = _v2_entry()
    entry.add_to_hass(hass)

    device_registry = dr.async_get(hass)
    entity_registry = er.async_get(hass)
    old_device = device_registry.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, "101")}
    )
    device_registry.async_get_or_create(
        config_entry_id=entry.entry_id, identifiers={(DOMAIN, SALA_KEY)}
    )
    for unique_id, object_id in (("101", "sala_old"), (SALA_KEY, "sala")):
        entity_registry.async_get_or_create(
            "cover",
            DOMAIN,
            unique_id,
            config_entry=entry,
            suggested_object_id=object_id,
        )

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entity_registry.async_get("cover.sala_old").unique_id == "101"
    assert entity_registry.async_get("cover.sala").unique_id == SALA_KEY
    assert device_registry.async_get(old_device.id).identifiers == {(DOMAIN, "101")}


async def test_remove_stale_device(
    hass: HomeAssistant,
    hass_ws_client: WebSocketGenerator,
    cloud: CloudMock,
    setup_entry: MockConfigEntry,
) -> None:
    assert await async_setup_component(hass, "config", {})
    device = get_device(hass, setup_entry, SALA_KEY)
    assert device is not None

    client = await hass_ws_client(hass)
    await client.send_json_auto_id(
        {
            "type": "config/device_registry/remove_config_entry",
            "config_entry_id": setup_entry.entry_id,
            "device_id": device.id,
        }
    )
    response = await client.receive_json()
    assert not response["success"]  # still reported by the cloud

    cloud.payload["account"]["homeList"][0]["deviceList"].pop(0)
    await setup_entry.runtime_data.async_refresh()
    await client.send_json_auto_id(
        {
            "type": "config/device_registry/remove_config_entry",
            "config_entry_id": setup_entry.entry_id,
            "device_id": device.id,
        }
    )
    response = await client.receive_json()
    assert response["success"]
    assert get_device(hass, setup_entry, SALA_KEY) is None

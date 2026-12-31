# Udiconnect Plus for Home Assistant

[![hacs_badge](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://hacs.xyz)
[![Validate](https://github.com/henriquekraemer/udiconnect-plus-ha/actions/workflows/validate.yml/badge.svg)](https://github.com/henriquekraemer/udiconnect-plus-ha/actions/workflows/validate.yml)

Unofficial Home Assistant integration for Udinese blind and curtain motors that use the
**Udiconnect Plus** app. The motors only officially integrate with Alexa and Google Home;
this integration talks to the same cloud API the app uses.

## Features

- Discovers every blind/curtain on the account, across all homes
- `cover` entity with open, close, stop and position (0-100%), showing opening/closing
  while the motor moves
- Diagnostic entities per device: connectivity, low battery and a firmware `update` entity
- UI configuration with reauth and reconfigure; polling interval in the options
- Automatic re-login when the token expires; tolerant of the cloud's 503s, timeouts and
  incomplete responses
- Diagnostics download with the redacted raw payload, for bug reports
- Migrates config entries and entities from
  [rezendeneto/udiconnect-plus-ha](https://github.com/rezendeneto/udiconnect-plus-ha)

## Compatibility

Every device the Udiconnect Plus app shows as a curtain (category `Curtain` or `Blind`,
whatever its `controllerType`) gets a cover entity; the API is the same for all of them.
For other categories `controllerType` decides. What has actually been exercised:

| Model | What it is | Status | Open/close/position | Stop | Sensors, firmware entity |
|---|---|---|---|---|---|
| UDIN-4205 | Wi-Fi command for blind motors | **Tested** by the maintainer (firmware 2.1.3.0) | Yes | Yes | Yes |
| UDIN-4204 | Udiconnect Flex Wi-Fi command | **Reported** working with the same API (user of the original integration, 2026-04) | Yes | Not yet confirmed | Not yet confirmed |
| UDIN-4202 | Wi-Fi command for UDM35S/UDM45S motors | **Reported** working with the same API (user of the original integration, 2026-04) | Yes | Not yet confirmed | Not yet confirmed |
| UDM35W Bolt | Motor with built-in Wi-Fi | Untested | Expected | Expected | Expected |
| UDM35W Blind | Motor with built-in Wi-Fi | Untested | Expected | Expected | Expected |

*Tested* means verified end to end on a real device: position polarity, stop, cloud
response times and the diagnostic entities. *Reported* means someone confirmed basic
control through the same cloud endpoints, but not with this integration or not every
feature. *Expected* means the device uses the Udiconnect Plus app and the same cloud, so
it should work, but nobody has confirmed it.

Locks and other non-curtain devices on the account only get the diagnostic entities.

To move a model up this table, open an issue with the diagnostics download (Settings >
Devices & services > Udiconnect Plus > three-dot menu > Download diagnostics) or the
output of `scripts/probe_api.py --raw`. Both are redacted. Mention which features you
tried: open, close, stop, a position in between, and whether the sensors make sense.

## Installation

### HACS

[![Open your Home Assistant instance and open this repository in HACS.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=henriquekraemer&repository=udiconnect-plus-ha&category=integration)

1. HACS → search for **Udiconnect Plus**, or use the button above
2. Download it and restart Home Assistant

Installs made earlier through the custom repository keep working and keep getting
updates; there is nothing to change.

### Manual

Copy `custom_components/udiconnect_plus` into `<config>/custom_components/` and restart.

## Configuration

[![Open your Home Assistant instance and start setting up Udiconnect Plus.](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=udiconnect_plus)

Settings → Devices & services → Add integration → **Udiconnect Plus**, then enter the
e-mail and password of your Udiconnect Plus account.

Each motor becomes a device with:

| Entity | Description |
|---|---|
| `cover.<name>` | Position control (0 = closed, 100 = open), open/close/stop; device class follows the cloud `category` (blind, curtain, shutter) |
| `binary_sensor.<name>_connectivity` | Device online |
| `binary_sensor.<name>_low_battery` | `lowBattery` flag from the cloud |
| `update.<name>_firmware` | Installed vs. latest firmware (read-only; update from the app) |

Translations: English, Portuguese (Brazil and Portugal) and Spanish.

Cover attributes: `device_id`, `home_id`, `home_name`, `category`, `is_calibrating`.
Devices that are not curtains by `category` or `controllerType` (locks, for example) only
get the diagnostic entities.

### Options

**Polling interval** (default 60 s, minimum 10 s). After a command the integration polls
every 5 s on its own until the motor reaches the target position, so a longer interval
only delays changes made from the app, Alexa or a remote.

**Control mode** (experimental, default *Cloud only*, which is how the integration always
worked). The motors also talk plain UDP on the local network: they broadcast their
position and acknowledge commands on port 20911 and accept *stop* and *move to position*
on port 20910. The local modes use that channel:

| Mode | Commands | State |
|---|---|---|
| Cloud only | Cloud | Cloud. Nothing is opened locally |
| Local network, cloud if the motor does not confirm | LAN first; if the motor does not acknowledge within a few seconds, the same command is sent through the cloud | Motor broadcasts, with the cloud as fallback |
| Local network only | LAN; an error if the motor does not acknowledge | Motor broadcasts, with the cloud as fallback |

A command counts only when the motor acknowledges it, and for a move only when it echoes
the requested target. Both commands are absolute, so resending one is harmless, and a
newer command for the same motor replaces one still waiting. With the fallback, a motor
not heard on the network lately gets the command through the cloud right away. The local
modes keep working if the cloud goes down while Home Assistant is running; starting up
still needs the cloud. Changing the mode reloads the integration.

Things to know before enabling it:

- Tested only on the UDIN-4208 (firmware 1.2.4.0) and the UDIN-4205 (firmware 2.1.3.0).
  Other models may not accept the same frames. If you try one, please report the model and firmware.
- Home Assistant must be on the same network and broadcast domain as the motors, and
  able to receive UDP broadcasts on port 20911 (host networking if it runs in a container).
- The motors do not authenticate frames on this port: any device on the same network can
  move them. Keep the motors on a network you trust.
- The integration sends nothing else to the motors than a read-only discovery broadcast,
  *stop* and *move to position*.
- Battery, firmware and online state still come from the cloud, so adding or removing a
  device still needs it.

To change the password without waiting for a reauthentication prompt, use **Reconfigure**
on the integration entry. Devices that disappear from the account can be deleted from the
device page.

### Coming from the original integration

Remove the old integration and its custom repository in HACS, install this one and
restart. The config entry and the `cover.*` entities are migrated in place, keeping
entity ids and history.

## Troubleshooting

Enable debug logging in `configuration.yaml`:

```yaml
logger:
  logs:
    custom_components.udiconnect_plus: debug
```

Download diagnostics (Settings → Devices & services → Udiconnect Plus → three-dot menu →
Download diagnostics) and attach it to the issue. It contains the raw item for each device
with credentials, tokens, MAC, SSID and coordinates redacted.

Entities show up as *unavailable* when the cloud reports the device offline or the last
poll failed. The cloud has periodic hiccups (503, connection reset, timeouts); the
integration recovers on the next successful poll.

A cover is also *unavailable* while the motor's limits are not set (state `255`, which the
app shows as "configure"). The connectivity sensor can still say *connected* in that case.
Set the limits in the app; the cover comes back on the next poll.

If every entity of a device shows up twice, one working and one permanently
unavailable, the cloud gave the device a new `deviceId` while version 1.0.2 or older
was installed. Later versions do not create the second set, but they cannot merge the
one that already exists: delete the unavailable entities (Settings → Devices &
services → Entities) and, if automations or dashboards use the original entity ids,
rename the remaining entities back to them.

## API notes

The cloud is the Yale Connect platform (ASSA ABLOY) with the Udinese brand tenant.
Everything below comes from observing the Android app.

- Base URL: `https://api.connectservices.assaabloy.com/api/YaleConnect`
- `POST /Account/Login` → `accessToken`, sent back as the `access-token` header
- `POST /App/SyncAccount` → `status.code`, `account.maintenanceMode`,
  `account.homeList[]` (`homeId`, `description`) → `deviceList[]` with `deviceId` (int),
  `deviceUS` (GUID), `description`, `controllerType` (`Curtain`), `category` (`Blind`),
  `deviceModelDescription` (e.g. `UDIN-4205`), `currentFirmwareVersion`,
  `lastestFirmwareVersion` (sic), `state` (position 0-100), `isOnline`, `isCalibrating`,
  `lowBattery`, `newFirmwareAvailable`, `deviceParameters.physicalAddress` (MAC),
  `deviceParameters.state` (second copy of `state`, the one the app reads)
- `state` 255 means the limits are not set, according to the app's code; it has not been
  observed in a payload. Any other value outside 0-100 is treated as an unknown position
- `POST /Curtain/SetPositionCurtain` handles every command, selected by `action`:
  - `{"action": "CurtainSetPosition", "deviceId": 123, "position": 50}`; always send
    `position`; when it is missing the cloud uses 0
  - `{"action": "CurtainStop", "deviceId": 123}`
  - response: `{"result": true|false}`
- `deviceId` is what commands take, but the cloud can assign a new one to a device
  that is already registered. `deviceUS` stays the same, so it is what identifies the
  device in Home Assistant; `deviceId` is read from the latest poll when a command is
  sent.

Observed on a UDIN-4205: commands are acknowledged in about a second; `state` keeps the
old value until the motor arrives (full travel ~19 s) and then jumps to the new position,
with no intermediate values. After a stop the resting position shows up within ~2 s.

### Probing the API

`scripts/probe_api.py` logs in and prints the (redacted) `SyncAccount` payload without
Home Assistant:

```bash
cp .env.example .env   # fill in UDI_EMAIL and UDI_PASSWORD
pip install aiohttp
python3 scripts/probe_api.py
python3 scripts/probe_api.py --raw payload.json
```

`--set DEVICE_ID POSITION` and `--stop DEVICE_ID` send commands to a real motor.

## Development

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements_dev.txt
ruff check . && ruff format --check .
pytest
```

Tests run against a fake cloud (`tests/conftest.py`) built on
`pytest-homeassistant-custom-component`.

## Credits and disclaimer

Written from scratch. The endpoints and payload fields were first documented by
[rezendeneto/udiconnect-plus-ha](https://github.com/rezendeneto/udiconnect-plus-ha) and its
contributors.

Not affiliated with Udinese, ASSA ABLOY or Yale. Provided as is, for personal use; using
it may be against the manufacturer's terms of service. [MIT license](LICENSE).

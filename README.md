<p align="center"><img src="custom_components/ialarm_mk/brand/icon@2x.png" width="160" alt="iAlarm MK"></p>

🇬🇧 English · [🇮🇹 Italiano](README.it.md)

# iAlarm MK for Home Assistant

Custom integration for **iAlarm MK** alarm panels (**iAlarm MK** app): alarm control panel, status of every sensor,
decoded panel messages, event log and sensor health monitoring (low battery, sensors that stopped responding).
It talks to the panel through its cloud, with real-time (push) updates.

> Unofficial project, not affiliated with the manufacturer. The iAlarm MK name and logo belong to their owners.

## Installation

**HACS (custom repository)** — HACS → ⋮ → *Custom repositories* → add
`https://github.com/superkekko/ialarm-mk-homeassistant` as an *Integration*, install it and restart Home Assistant.

**Manual** — copy the `custom_components/ialarm_mk` folder into `config/custom_components/` and restart.

Then: *Settings → Devices & services → Add integration → iAlarm-MK* (the integration is listed as “iAlarm-MK”), entering the **panel ID** and the password of the iAlarm MK app.
To see the sensors keep **"Monitor sensors status"** enabled (it can be changed later from the integration options).

## What you get

| Entity | Description |
|---|---|
| `iAlarm-MK` alarm panel | Alarm control panel (arm away/home, disarm). Attributes: open zones, zones in alarm, zones with low battery, last event |
| `binary_sensor.ialarmmk_<zone>_<id>` | One per sensor: open/closed. The full status (Closed, Open, Alarm, Not responding, Bypassed, Low battery) is in the `status_text` attribute, together with decoded flags (`open`, `alarm`, `bypassed`, `low_battery`, `lost`, `raw_state`, `zone_number`) |
| `binary_sensor.<zone>_battery` | Sensor low battery (diagnostic) |
| `sensor.ialarmmk_sensors_summary` | At-a-glance summary ("All closed", "1 open, 1 low battery") with a ready-made `markdown` table for Lovelace |
| `sensor.ialarmmk_last_event` | Last message received from the panel, decoded (Italian/English), plus the last 20 events |
| `event.ialarmmk_panel_events` | One event entity: every panel message appears here (and in the history) with the category as event type (`alarm`, `arm`, `battery`…) and `description`, `cid`, `zone_name` as attributes. Same data as the `ialarm_mk_event` bus event |
| `sensor.ialarmmk_event_log` | Event log stored in the panel (the same list as the app), with zone/user |
| `sensor.ialarmmk_sensor_health` | Sensors with problems: consecutive days without communication, low battery |
| `sensor.ialarmmk_diagnostics` | Connection status with the panel, last error, panel version and configuration |
| `switch.ialarmmk_<zone>_<id>_bypass` | *Experimental, disabled by default.* Zone bypass |

The log is also available as an action: `ialarm_mk.get_log` (Developer tools → Actions), returning the decoded rows.

### Lovelace card

```yaml
type: markdown
title: Alarm sensors
content: >
  **{{ states('sensor.ialarmmk_sensors_summary') }}**

  {{ state_attr('sensor.ialarmmk_sensors_summary', 'markdown') }}
```

### Panel messages as triggers

The `event.ialarmmk_panel_events` entity can be used as a trigger too. Every message received also fires the `ialarm_mk_event` event with `category` (`alarm`, `tamper`, `fire`, `medical`, `panic`,
`trouble`, `battery`, `power`, `comm`, `arm`, `disarm`, `bypass`, `test`, `info`), `description`, `cid` and the raw data:

```yaml
trigger:
  - platform: event
    event_type: ialarm_mk_event
    event_data:
      category: tamper
action:
  - service: notify.notify
    data:
      message: "Alarm: {{ trigger.event.data.description }}"
```

More than 150 Contact ID codes are decoded (burglary, fire, panic, gas, water, tamper, AC loss, battery, sensor
communication loss, arming/disarming, bypass, tests) including their restore events.

### Sensor health

The panel checks every sensor once a day. The integration counts consecutive "sensor communication loss" days from the
log and opens an issue under **Settings → Repairs** after 3 days (or on low battery); it closes by itself when the sensor
responds again. A sensor that is silent for days usually has a dead battery. Phone notification:

```yaml
alias: Alarm - sensor problem
trigger:
  - platform: numeric_state
    entity_id: sensor.ialarmmk_sensor_health
    above: 0
action:
  - service: notify.notify
    data:
      title: Alarm
      message: "{{ state_attr('sensor.ialarmmk_sensor_health', 'summary') }}"
```

## Compatibility

Works through the iAlarm MK cloud, so it targets panels registered in the **iAlarm MK** app (ID + password).

**How it connects:** the panel itself connects out to the manufacturer's cloud server **`ip.ialarm.it`** (currently
`47.91.74.102`), TCP port **18034** (the same server and port shown in the app under *Server*). Home Assistant connects to
the same server with the panel ID and password. The panel does not listen on any local port, so a local-only mode is not
possible: the internet connection and the manufacturer's service must be available. The hostname is resolved at startup;
if it cannot be resolved, the last known IP is used.
Tested on: **iAlarm MK7** (the panel reports `panel_type` 0, `panel_version` 104). Other models and firmware are
unverified: if it works for you, please open an issue with your model and the `panel_type` / `panel_version` shown in
the attributes of `sensor.ialarmmk_diagnostics`.

## Notes

* The meaning of the zone state bits is inferred from the library's behavior: check `raw_state` while opening and
  closing a sensor, and open an issue if you see differences.
* Days of communication loss are computed from the last 100 log rows, so they are a minimum.
* The zone bypass switches are experimental and have not been verified on every panel.
* The action domain is `ialarm_mk` (with an underscore) because the integration domain contains a hyphen.

## Contributing

The `main` branch is protected: changes come through **pull requests** and need the owner's approval (see
`.github/CODEOWNERS` and `.github/ruleset-main.json`). Open an *issue* for bugs or requests, attaching debug logs
(`logger: custom_components.ialarm_mk: debug`) without password or panel ID.

## License and credits

* Integration code: **MIT** — © 2025 ServiceA3, © 2026 superkekko (modifications). See [LICENSE](LICENSE).
* Library `custom_components/ialarm_mk/libpyialarmmk`: **GNU GPL v3** — © 2022 ServiceA3, © 2018 Andrea Tuccia, with
  2026 modifications. See [the license](custom_components/ialarm_mk/libpyialarmmk/LICENSE). Since the integration
  bundles and uses this library, distributing the whole must also comply with the GPLv3 (keep copyright notices and
  licenses, state changes, make the source available).
* The iAlarm MK logo is a trademark of its owners and is used only to identify the product; it is not covered by the
  licenses above.

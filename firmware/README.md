[← Back to Argus-7 README](../README.md)

# Firmware

ESPHome firmware for the Elecrow CrowPanel Advance 7.0" V1.4 (ESP32-S3), built on ESP-IDF. The device name is `argus-7`. It needs ESPHome `2026.12` or newer and builds with its default ESP-IDF `6.1.1`.

## Files

| File | Contents |
| :--- | :--- |
| [`argus-7.yaml`](argus-7.yaml) | Main configuration: boot steps, display, touch, LVGL, Wi-Fi and API |
| [`user_config.yaml`](user_config.yaml) | Your values: rooms, entities, units, radar area, battery divider, network and server addresses |
| [`secrets.yaml.example`](secrets.yaml.example) | Template for the Wi-Fi password and the API encryption key |
| [`argus_helpers.h`](argus_helpers.h) | Shared C++ helpers: label writers, unit conversion, backlight curve, STC8 writes, LVGL SRAM guard |
| [`battery_gauge.h`](battery_gauge.h) | Battery percentage and USB detection. Tested by `tests/battery_gauge_test.cpp` |
| [`packages/`](packages/) | `audio_voice_media`, `ha_sync_hud`, `power_env_sensors` and `radar_presence` |
| [`components/`](components/) | Modified copies of the ESPHome `ld2450` and `micro_wake_word` components |
| [`models/`](models/) | `okay_nabu` wake word model |
| [`fonts/`](fonts/) | Icon font and the CJK glyph lists |
| [`sounds/`](sounds/) | 48 kHz mono FLAC chimes and alerts |

## Modified ESPHome components

`components/` holds copies of the ESPHome `2026.12.1` `ld2450` and `micro_wake_word` components with the changes below. To move to a newer ESPHome, copy its versions of both components here, then apply these changes again. Each change has an `Argus-7` comment in the code.

| Component | Change |
| :--- | :--- |
| `ld2450` | Drop stale UART bytes at setup |
| `ld2450` | Clamp X to ±6000 mm, Y to 0 to 8000 mm, and speed to ±10000. Treat a distance above 8000 mm as no target |
| `ld2450` | Count a moving target only when its distance is valid. Keep the target counts consistent |
| `ld2450` | Log a bad frame footer as a warning only when it repeats on a live link |
| `micro_wake_word` | Tensor arenas prefer internal RAM. The model stays in flash |
| `micro_wake_word` | Onset count (`get_onset_count`, `set_onset_threshold`) for the loud-media dip, and a near-miss debug log |
| `micro_wake_word` | Inference task priority 4 (upstream: 3) |
| `micro_wake_word` | Ring buffer in internal RAM first. `ring_buffer_duration: 1s` in `packages/audio_voice_media.yaml` sets its length |
| `micro_wake_word` | Drop microphone audio unless the component is detecting |
| `micro_wake_word` | Hide `-Wmaybe-uninitialized` in `micro-opus` and `-Wshadow` in `esp-tflite-micro` |
| `micro_wake_word` | Set `CMAKE_POLICY_VERSION_MINIMUM=3.10` for the build, because `esp-nn` and `esp-tflite-micro` ask for CMake 3.5 |

## Boot order

ESPHome runs the `on_boot` steps from the highest priority to the lowest.

| Priority | Steps |
| :--- | :--- |
| 750 | Start the PCF8563 clock. Initialize the backlight and turn the buzzer and amplifier off through the STC8 coprocessor. Hold the I2S pins low. Read the clock. |
| 450 | Hold back internal RAM, so that LVGL puts its 192 KB draw buffer in PSRAM. |
| 350 | Release that RAM before Wi-Fi starts. |
| 200 | Restart if the Wi-Fi driver did not start. Record Wi-Fi disconnect reasons for the diagnostics page. |
| -100 | Turn the backlight on, set the volume, unmute media, and set up the screen. |

The amplifier stays off until audio plays, and turns off again after the audio stops. At shutdown the firmware turns the buzzer and amplifier off, then the backlight.

## Behavior

- **Memory**: Wi-Fi and lwIP buffers stay in internal RAM (`CONFIG_SPIRAM_TRY_ALLOCATE_WIFI_LWIP` is off). Keep at least 120 KB of internal DIRAM free. The latest build (ESPHome `2026.12.1`, ESP-IDF `6.1.1`) uses `53.6%` flash and leaves `201,461 B` DIRAM free.
- **Volume**: 0 to 100%. Each boot sets 65% (`default_volume` in `packages/audio_voice_media.yaml`).
- **Wake chime**: after the wake word, a 0.3 s chime plays. The microphone ignores input for 300 ms (`va_chime_guard_ms`), so the chime does not start the command.
- **Speaker**: one internal 3 W 8 ohm cavity speaker. Music Assistant applies the 300 Hz high-pass and cavity EQ. The firmware does not.
- **Radar**: the LD2450 runs at 256000 baud on `GPIO43/44`. The link counts as lost after 10 s without a valid frame. When the radar sees no one, the screen turns off after the screen sleep delay (15 s by default, or Never).
- **Battery**: read on `GPIO2` through a 100k/100k divider. The ESP32 has no USB sense line, so [`battery_gauge.h`](battery_gauge.h) finds a cable change from a voltage step of 0.030 V or more, or from the 20-minute trend. A plugged-in cell shows 100% at 4.10 V or more. With no cell, the divider reads above 4.40 V. Readings taken during audio are skipped. The charger (TP4059) has no enable pin and no connection to the ESP32, so the firmware cannot limit or stop charging.
- **Wi-Fi**: one network with a static address. Wi-Fi and the API use `reboot_timeout: 0s`, so a lost connection does not restart the device. `post_connect_roaming: false` stops scans that can interrupt audio. Set it to `true` with several access points. `api: max_connections: 6` (with `CONFIG_LWIP_MAX_SOCKETS: "12"`) lets Home Assistant and log viewers connect concurrently.
- **Weather card**: shows outdoor values only. The temperature shows `--°` before data arrives, and detail rows appear only when their entity has a value. Set the entities, attributes and units in `user_config.yaml`.
- **Thermostat**: the CLIMATE tab sets the target, mode and eco preset of `climate_entity` through Home Assistant actions. The modes and presets come from the thermostat itself. The panel sends no target while the thermostat is off or in eco. Details: [`../UI/README.md`](../UI/README.md#thermostat).

## Build

Run these commands from the repository root.

1. Copy the secrets template, then edit `user_config.yaml`.

   ```bash
   cp firmware/secrets.yaml.example firmware/secrets.yaml
   ```

2. Check the configuration and the UI.

   ```bash
   python3 tools/preflight_validation.py --offline
   ```

3. Compile the firmware.

   ```bash
   docker run --rm -v "$PWD":/config ghcr.io/esphome/esphome:stable compile /config/firmware/argus-7.yaml
   ```

# Argus-7

Argus-7 is a local voice and smart-home terminal for the Elecrow CrowPanel Advance 7.0" (ESP32-S3). It runs ESPHome and LVGL 9, connects to Home Assistant, and uses no cloud service.

- **Voice**: listens for `okay_nabu` or a bottom-bar push-to-talk button, ducks media by `-35 dB` during voice turns, and uses Home Assistant Assist for speech recognition and intents.
- **Local commands**: example sentences control lights in up to three rooms at once, the thermostat, music playback and volume, weather, and the panel's own pages without an LLM.
- **Touch dashboard**: four tabs (`HOME`, `LIGHTS`, `CLIMATE`, `SETTINGS`) in a dark charcoal and lavender theme with a unified bottom dock (clock, tabs, push-to-talk button, and battery status), plus a purple terminal `DIAGNOSTICS` page with six telemetry cards.
- **Presence**: a 24 GHz mmWave radar wakes and sleeps the screen, and a TSL2591 ambient light sensor drives automatic backlight control.
- **Music**: plays from Music Assistant through the internal 3 W 8 ohm cavity speaker with `128x128` album art, playback controls, a volume slider, CJK/Cyrillic/Vietnamese track labels, and cavity high-pass/EQ applied in Music Assistant.

## Hardware

| Part | Connection | Notes |
| :--- | :--- | :--- |
| Elecrow CrowPanel Advance 7.0" V1.4 | - | ESP32-S3-WROOM-1-N16R8, 800x480 ST7262 LCD, GT911 touch |
| STC8H1K28 coprocessor (on board) | I2C `0x30` | Backlight, buzzer and amplifier power |
| PCF8563 clock (on board) | I2C `0x51` | Keeps time offline |
| NS4168 amplifier (on board) | I2S `GPIO4/5/6` | Mono Class-D |
| PDM microphone (on board) | `GPIO19/20` | Uses the USB data pins, so there is no USB serial log |
| HLK-LD2450 radar | UART `GPIO43/44` | 256000 baud |
| AHT20 and TSL2591 | I2C `0x38`, `0x29` | Temperature, humidity and light |
| 3 W 8 ohm cavity speaker | Amplifier | The only speaker |
| 1S Li-ion cell (optional) | `GPIO2` | Read through a 100k/100k divider |

I2C uses `GPIO15` (SDA) and `GPIO16` (SCL). The enclosure model is [`hardware/ArgusHub.FCStd`](hardware/ArgusHub.FCStd) (FreeCAD).

## Getting started

You need Home Assistant with a voice pipeline, and Docker or ESPHome 2026.11 or newer. Music Assistant is optional.

1. Copy the secrets template and fill it in. Git ignores the copy.

   ```bash
   cp firmware/secrets.yaml.example firmware/secrets.yaml
   ```

2. Edit [`firmware/user_config.yaml`](firmware/user_config.yaml). Set your network addresses, room names, Home Assistant entities and units.
3. Check the configuration. This also runs the UI check.

   ```bash
   python3 tools/preflight_validation.py --offline
   ```

4. Compile the firmware.

   ```bash
   docker run --rm -v "$PWD":/config ghcr.io/esphome/esphome:stable compile /config/firmware/argus-7.yaml
   ```

5. Flash the firmware, then add the device in Home Assistant.
6. For voice commands, copy what you need from [`integrations/`](integrations/). Change the example entity IDs and room names to yours.

## Layout

| Folder | Contents |
| :--- | :--- |
| [`firmware/`](firmware/) | ESPHome configuration, components, wake word model, sounds |
| [`UI/`](UI/) | LVGL dashboard, diagnostics page, fonts and early design exports |
| [`integrations/`](integrations/) | Example Home Assistant and Music Assistant configuration |
| [`tools/`](tools/) | Validation, UI check, font and music lookup scripts |
| [`hardware/`](hardware/) | Enclosure model |

## Authors

- [@molequest](https://github.com/molequest)
- [@ProDevStani](https://github.com/ProDevStani)

## License

Copyright (C) 2026 the Argus-7 authors listed above.

Argus-7 is licensed under the [GNU General Public License](LICENSE), version 3 or, at your option, any later version (`GPL-3.0-or-later`). It comes with no warranty. Bundled third-party files keep their own licenses, listed in [THIRD_PARTY.md](THIRD_PARTY.md).

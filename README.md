# Argus-7

A local-first voice and smart-home terminal built on the Elecrow CrowPanel Advance 7.0" (ESP32-S3). It runs ESPHome and LVGL 9, talks to Home Assistant, and needs no cloud service.

- **Voice**: on-device wake word (`okay_nabu`), then Home Assistant Assist for speech and intents
- **Touch dashboard**: lights, climate, weather and media, with a second page of live diagnostics
- **Presence**: 24 GHz mmWave radar wakes and sleeps the screen
- **Music**: plays from Music Assistant, with separate sound profiles for the internal and external speakers
- **Away from home**: falls back to a hotspot and reaches Home Assistant over WireGuard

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
| 3 W 8 ohm cavity speaker | Amplifier | Or a 4 ohm bookshelf speaker in Party Mode |
| 1S Li-ion cell (optional) | `GPIO2` | Read through a 100k/100k divider |

I2C uses `GPIO15` (SDA) and `GPIO16` (SCL). The enclosure model is [`hardware/ArgusHub.FCStd`](hardware/ArgusHub.FCStd) (FreeCAD).

## Getting started

You need Home Assistant with a voice pipeline, and Docker or ESPHome 2026.11 or newer. Music Assistant is optional.

1. Create your secrets file and fill it in. Git ignores it.
   ```bash
   cp firmware/secrets.yaml.example firmware/secrets.yaml
   ```
2. Edit [`firmware/user_config.yaml`](firmware/user_config.yaml): network addresses, room names and Home Assistant entities.
3. Check the configuration.
   ```bash
   python3 tools/preflight_validation.py --offline
   ```
4. Compile it.
   ```bash
   docker run --rm -v "$PWD":/config ghcr.io/esphome/esphome:stable compile /config/firmware/argus-7.yaml
   ```
5. Flash the result, then add the device in Home Assistant.
6. For the voice commands, copy what you need from [`integrations/`](integrations/) and change the example entity IDs to yours.

## Layout

| Folder | Contents |
| :--- | :--- |
| [`firmware/`](firmware/) | ESPHome configuration, components, wake word model, sounds |
| [`UI/`](UI/) | LVGL dashboard, diagnostics page, fonts and design prototypes |
| [`integrations/`](integrations/) | Example Home Assistant and Music Assistant configuration |
| [`tools/`](tools/) | Validation, font and music-lookup scripts |
| [`hardware/`](hardware/) | Enclosure model |

## Authors

- **Grisha Shapiro** ([@molequest](https://github.com/molequest)): firmware, voice and audio, integrations, diagnostics page
- **Stani Saldana** ([@ProDevStani](https://github.com/ProDevStani)): dashboard design, UI prototypes, enclosure

## License

Copyright (C) 2026 Grisha Shapiro and Stani Saldana.

Argus-7 is licensed under the [GNU General Public License](LICENSE), version 3 or, at your option, any later version (`GPL-3.0-or-later`). It comes with no warranty. Bundled third-party files keep their own licenses, listed in [THIRD_PARTY.md](THIRD_PARTY.md).

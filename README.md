# Argus-7

**Local-first voice and smart-home terminal for the Elecrow CrowPanel Advance 7.0" (ESP32-S3), built on ESPHome and LVGL 9.**

[![CI](https://github.com/molequest/argus-7/actions/workflows/ci.yml/badge.svg)](https://github.com/molequest/argus-7/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/molequest/argus-7)](https://github.com/molequest/argus-7/releases/latest)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/License-GPL--3.0--or--later-blue.svg)](LICENSE)
[![ESPHome](https://img.shields.io/badge/ESPHome-2026.12%2B-000000?logo=esphome&logoColor=white)](https://esphome.io/)
[![Hardware](https://img.shields.io/badge/ESP32--S3-LVGL%209-8E7CC3)](firmware/README.md)

Argus-7 combines a custom LVGL 9 touch dashboard, hardware mmWave presence detection, adaptive ambient lighting, and an offline `okay_nabu` wake-word pipeline on a 7-inch 800x480 RGB display. It integrates directly with Home Assistant over the encrypted Native API and streams audio and album artwork from Music Assistant with zero cloud dependencies.

---

## System Architecture

```mermaid
flowchart LR
  subgraph Panel["CrowPanel Advance 7.0 (ESP32-S3)"]
    LCD["800x480 RGB LCD + LVGL 9 (14 MHz)"]
    SENS["HLK-LD2450 Radar + TSL2591 + AHT20"]
    AUD["PDM Mic (okay_nabu) + NS4168 Amp (-35 dB Ducking)"]
  end

  HA["Home Assistant (:6053 Native API)"]
  ASSIST["Assist + Wyoming STT/TTS + Local Sentences"]
  MA["Music Assistant (:8095 Thumbnails + Cavity DSP)"]

  SENS -->|"Presence Wake & Auto-Brightness"| LCD
  AUD <-->|"Voice Stream & Chimes"| ASSIST
  Panel <-->|"Encrypted Native API"| HA
  MA -->|"48 kHz Mono Audio + 128x128 Art"| Panel
```

---

## Features

- **Touch Dashboard (`HOME`, `LIGHTS`, `CLIMATE`, `SETTINGS`)**: Dark charcoal and lavender interface with a unified `46 px` bottom dock (live clock, navigation tabs, push-to-talk button, and battery/USB status).
  - **HOME**: Local room temperature and humidity dials, outdoor weather card with dynamic detail rows and today's high and low, and a full-width `NOW PLAYING` bar with `128x128` album art, CJK/Cyrillic/Vietnamese track labels, transport controls, and volume slider.
  - **LIGHTS**: Six-room control grid synced live with Home Assistant for power state, brightness slider, RGB color tinting, warmth slider, and quick color presets.
  - **CLIMATE**: House thermostat dial (state-driven arc and status colors, `-`/`+` steppers) beside `MODE` (mode and ECO) and `QUICK SET` sections with `67°F`/`70°F`/`72°F` or `19°C`/`21°C`/`22°C` quick targets).
  - **SETTINGS**: Display units (`°F`/`°C`, 12/24h), auto-brightness, screen sleep timeout, speaker, microphone and wake-word switches, voice response mode, network status, and power controls.
- **Diagnostics HUD**: High-contrast purple terminal view (`page_hud`) with six telemetry cards (`SYSTEM`, `RADAR`, `VOICE`, `ENVIRONMENT`, `NETWORK`, `AUDIO`) and a live voice/media status strip.
- **Local Voice Pipeline**: Always-on `okay_nabu` wake word and bottom-dock push-to-talk trigger `-35 dB` media ducking during voice turns. Custom Home Assistant sentences control multi-room lighting (up to three rooms at once), thermostat, music playback, weather, units, and panel navigation without an LLM.
- **Presence & Ambient Automation**: 24 GHz HLK-LD2450 mmWave radar wakes and sleeps the display automatically, while a TSL2591 light sensor drives logarithmic auto-brightness.
- **Music Assistant Playback**: Drives the internal 3 W 8 Ω cavity speaker with Music Assistant high-pass and parametric EQ profiles (`integrations/musicassistant/mass_dsp_profiles.json`).

---

## Hardware

| Component | Interface | Notes |
| :--- | :--- | :--- |
| **Elecrow CrowPanel Advance 7.0" V1.4** | — | ESP32-S3-WROOM-1-N16R8, 800x480 ST7262 RGB LCD, GT911 touch |
| **STC8H1K28 Coprocessor** (onboard) | I2C `0x30` | Backlight PWM, buzzer, and amplifier power control |
| **PCF8563 RTC** (onboard) | I2C `0x51` | Offline hardware clock |
| **NS4168 Amplifier** (onboard) | I2S `GPIO4/5/6` | Mono Class-D output to 3 W 8 Ω cavity speaker |
| **PDM Microphone** (onboard) | `GPIO19/20` | Shares USB pins (`logger: baud_rate: 0` required) |
| **HLK-LD2450 mmWave Radar** | UART `GPIO43/44` | 256000 baud multi-target presence tracking |
| **AHT20 + TSL2591 Sensors** | I2C `0x38`, `0x29` | Ambient temperature, humidity, and lux |
| **1S Li-ion Battery** (optional) | ADC `GPIO2` | 100k/100k voltage divider (auto-detects USB power above `4.40 V`) |

I2C bus uses `GPIO15` (SDA) and `GPIO16` (SCL). The FreeCAD enclosure model lives at [`hardware/ArgusHub.FCStd`](hardware/ArgusHub.FCStd).

---

## Quick Start

### Prerequisites

- [Home Assistant](https://www.home-assistant.io/) with an Assist voice pipeline (Wyoming STT/TTS recommended)
- Docker or ESPHome `2026.12` or newer
- [Music Assistant](https://music-assistant.io/) (optional, for media playback and album art)

### Setup & Flash

1. **Create your local secrets file** (gitignored):

   ```bash
   cp firmware/secrets.yaml.example firmware/secrets.yaml
   ```

2. **Configure your environment** in [`firmware/user_config.yaml`](firmware/user_config.yaml) (or override via an external ESPHome wrapper config) with your Wi-Fi settings, room names, Home Assistant entities, and preferred units.

3. **Run preflight validation** (checks hardware guards, LVGL layout, font glyph coverage, and `esphome config`):

   ```bash
   python3 tools/preflight_validation.py --offline
   ```

4. **Compile the firmware**:

   ```bash
   docker run --rm -v "$PWD":/config ghcr.io/esphome/esphome:stable compile /config/firmware/argus-7.yaml
   ```

5. **Flash the panel** via USB-C for the first install (or OTA afterward), then adopt the device in Home Assistant.

6. **Install Home Assistant & Music Assistant integrations** from [`integrations/`](integrations/) and adjust the example entity IDs to match your setup.

---

## Validation

Every pull request and push to `main` runs automated checks in [GitHub Actions](.github/workflows/ci.yml):

| Check | Command | Purpose |
| :--- | :--- | :--- |
| **ESPHome Config** | `esphome config firmware/argus-7.yaml` | Validates YAML substitutions, packages, and component schemas |
| **UI Static Check** | `python3 tools/ui_check.py` | Verifies screen bounds, unique IDs, touch targets (`>= 36 px`), glyph coverage, and label widths |
| **Firmware Preflight** | `python3 tools/preflight_validation.py --offline` | Enforces memory/display invariants (`14 MHz` RGB clock, PSRAM draw buffer, Wi-Fi DIRAM isolation) |
| **Type Safety** | `mypy --strict tools/ integrations/homeassistant/scripts/sync_mass_dsp.py` | Enforces strict PEP 484 typing across all Python tooling |

---

## Repository Layout

| Path | Description |
| :--- | :--- |
| [`firmware/`](firmware/README.md) | ESPHome configuration, C++ helpers, custom `ld2450` and `micro_wake_word` components, `okay_nabu` model, and audio chimes |
| [`UI/`](UI/README.md) | LVGL 9 dashboard (`canvas.yaml`), room tile template, diagnostics HUD, C++/LVGL state bridge, and fonts |
| [`integrations/`](integrations/README.md) | Home Assistant `intent_script` examples, custom English sentences, music/thermostat scripts, and Music Assistant cavity DSP profiles |
| [`tools/`](tools/README.md) | Preflight validator, UI layout/glyph checker, Music Assistant fuzzy resolver, speaker power estimator, and CJK glyphset generator |
| [`hardware/`](hardware/) | FreeCAD enclosure design (`ArgusHub.FCStd`) |
| [`CONTRIBUTING.md`](CONTRIBUTING.md) | Contributor setup, validation commands, and PR guidelines |
| [`CHANGELOG.md`](CHANGELOG.md) | Release notes and notable milestones |
| [`SECURITY.md`](SECURITY.md) | Security architecture and vulnerability reporting |
| [`THIRD_PARTY.md`](THIRD_PARTY.md) | Upstream components, fonts, models, and audio asset licenses |

---

## Authors

- [@molequest](https://github.com/molequest)
- [@ProDevStani](https://github.com/ProDevStani)

## License

Copyright (C) 2026 the Argus-7 authors listed above.

Argus-7 is licensed under the [GNU General Public License](LICENSE), version 3 or, at your option, any later version (`GPL-3.0-or-later`). Bundled third-party components, models, fonts, and sound assets retain their respective licenses as documented in [THIRD_PARTY.md](THIRD_PARTY.md).

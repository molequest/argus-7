# Contributing to Argus-7

Contributions, bug reports, and feature ideas are welcome.

## Development Setup

1. Clone the repository and create a local secrets file:

   ```bash
   cp firmware/secrets.yaml.example firmware/secrets.yaml
   ```

2. Install Python `3.11+` and optional development dependencies (`mypy`, `pillow`, `pyyaml`) for local UI and type checks.
3. Use Docker (`ghcr.io/esphome/esphome:stable`) or a local ESPHome `2026.12+` installation to validate and compile firmware.

## Required Checks

Run these checks before opening a pull request:

```bash
# Firmware invariants, UI bounds/glyphs, and ESPHome schema
python3 tools/preflight_validation.py --offline

# Standalone UI layout and glyph check
python3 tools/ui_check.py

# Strict type checking for all Python scripts
mypy --strict tools/ integrations/homeassistant/scripts/sync_mass_dsp.py
```

## Public Repository Hygiene

- **Keep personal data out of tracked files.** Never commit real Wi-Fi SSIDs, passwords, API keys, private IP addresses, hostnames, or personal Home Assistant entity IDs.
- Put generic placeholder values in [`firmware/user_config.yaml`](firmware/user_config.yaml) and keep credentials in gitignored `firmware/secrets.yaml`.
- Maintain existing hardware and memory invariants documented in [`firmware/README.md`](firmware/README.md), including the `14 MHz` RGB pixel clock, PSRAM LVGL draw buffer, and Wi-Fi internal DIRAM isolation.

## Submitting Changes

1. Create a focused branch from `main`.
2. Verify that all checks above pass without errors or new warnings.
3. Open a pull request describing the change, affected files, and whether it was tested on hardware.

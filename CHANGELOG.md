# Changelog

All notable changes to Argus-7 are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- `Microphone` switch in `SETTINGS` and Home Assistant. Off keeps the mic muted, stops the wake word and push-to-talk, dims the `Wake Word` switch, and shows a red microphone-off icon on the push-to-talk button.
- Today's high and low as the last weather detail row (`weather_high_entity`, `weather_low_entity`).

### Changed
- Build with ESPHome `2026.12` and its default ESP-IDF `6.1.1`. The modified `ld2450` and `micro_wake_word` components now start from the ESPHome `2026.12.1` versions. See `firmware/README.md` for the Argus-7 changes.
- The weather icon and temperature are centered, with the condition and "feels like" centered below them.
- `CLIMATE`: the dial takes the left half, with the steppers in its open bottom. `MODE` and `QUICK SET` sections take the right half. The status line takes the dial color.
- One secondary button style (dark fill, grey border, lavender when active) across all tabs. Lit `LIGHTS` tiles get a lavender border.
- Every slider has a 28 px track. The slider and `CLIMATE` dial knobs are 44 px, and grow to 56 px with a lavender ring while pressed, so they show around a finger.
- `LIGHTS`: the brightness text sits left of its slider.
- `SETTINGS`: Display and Audio rows share one spacing, and the Speaker and Wake Word icons are gone. The read-only `HOME` dials have no knob.
- The panel waits for ESPHome's `on_client_synced` instead of a fixed 500 ms after Home Assistant connects.
- Wi-Fi roaming scans are off (`post_connect_roaming: false`), because they can interrupt audio. Turn them on in a home with several access points.
- A weekly workflow compiles the firmware with the stable and beta ESPHome releases.

### Fixed
- The battery icon follows the USB cable within seconds, and no longer flips between USB and battery while plugged in.
- The battery percentage no longer stops near 86% on USB or rises after the cable is unplugged.
- Long spoken answers no longer go silent about 12 s after Home Assistant finishes the command.
- A command started soon after another one is no longer stopped by the failsafe of the first.
- Cancelling a command or turning the panel off no longer plays the success chime.
- Turning `Wake Word` on starts it at once. Before, it could take up to 2 s.
- The diagnostics page shows the microphone as off after a reconnect, a restart, or a `Wake Word` change.

### Removed
- Removed the room temperature and humidity card from the `CLIMATE` tab and the `ROOM` header from the `HOME` room card.

## [1.0.0] - 2026-12-15

### Added
- Split `CLIMATE` screen into dedicated room sensor and house thermostat cards with state-driven dial colors and quick-target presets (`67°F`/`70°F`/`72°F`, auto-converting to `19°C`/`21°C`/`22°C`).
- Live Home Assistant state synchronization for all six `LIGHTS` tiles, covering power state, brightness sliders, RGB color swatches/tints, warmth slider, and active color presets.
- Multi-room voice intents (`LightAreas`, up to three rooms), thermostat voice control (`ThermostatControl`), and Music Assistant fuzzy catalog resolver.
- Automated UI static analyzer (`tools/ui_check.py`) checking widget bounds, unique IDs, `36 px` touch targets, font glyph coverage, and rendered label widths.
- GitHub community templates, `CONTRIBUTING.md`, `SECURITY.md`, and Dependabot configuration.

### Changed
- Redesigned dashboard (`HOME`, `LIGHTS`, `CLIMATE`, `SETTINGS`) with a dark charcoal and muted lavender palette, `13 px` margins, enlarged `128x128` album art, expanded weather details, and a unified `46 px` bottom dock.
- Restyled `DIAGNOSTICS` (`page_hud`) with a six-card purple terminal layout and stripped redundant brackets/parentheses from telemetry labels.
- Raised ESPHome native API `max_connections` to `6` and `CONFIG_LWIP_MAX_SOCKETS` to `12` for concurrent Home Assistant and log viewer sessions.
- Consolidated `firmware/` packages, removed unused assets and legacy WireGuard/hotspot fallback paths, and updated `micro_wake_word` for ESPHome `2026.11`.

### Removed
- Removed the `HOUSE` temperature section from the `CLIMATE` tab and dropped the unused `comfortaa_40` font.

[Unreleased]: https://github.com/molequest/argus-7/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/molequest/argus-7/releases/tag/v1.0.0

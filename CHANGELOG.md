# Changelog

All notable changes to Argus-7 are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

### Added
- After one requested song, similar songs follow until the music is stopped. The song itself always plays first.

### Fixed
- The log no longer fills with `Zero reading on both 'TSL2591' sensors` warnings in a dark room.
- The screen no longer jumps to full brightness when a dark room gives the light sensor only an infrared reading.
- The screen no longer drops to minimum brightness when direct sunlight saturates the light sensor.
- With Celsius selected, the temperature dials use the 10 to 32 °C range after a restart. Before, they used 0 to 100.
- Album covers load with Music Assistant 2.10, which refuses the picture size that the panel asked for before.
- The music card shows a music note when a song has no cover. Before, it showed a skateboarder.
- A new song writes fewer lines to the log, so that reading the log does not slow the panel down.
- Album art returns when the same track plays again after idle, or when a stream starts late.
- The presence line on the diagnostics page keeps the same wording, and stays `OFFLINE` while the radar link is down.
- Setting `Screen Sleep Delay` to `Never` no longer wakes a panel that is off.
- The room power switches also work for rooms that use a `switch` entity.
- `People Detected` counts one person as 1, and returns to 0 when the room is empty.
- `Battery Level` follows every 1% step, and the other sensors no longer skip their last change.
- A failed room sensor no longer leaves its last temperature and humidity on the screen.
- When the light sensor fails, the diagnostics page shows the fault and the screen stays readable.
- The wake word no longer starts twice, or while a voice command is starting.
- Long voice commands and commands in a noisy room run. Before, the panel canceled them 6 seconds after speech started.
- The push-to-talk button ends a voice session without starting a new one, and does nothing while the panel is off.
- The timer message clears after 10 seconds.
- The tap that wakes the screen no longer presses the button under the finger.
- A screen brightness set in Home Assistant stays, and turns `Auto Brightness (Lux)` off.
- Turning the screen on from Home Assistant no longer shows a frozen dashboard.
- The radar lines on the diagnostics page return after a lost radar link comes back.
- The play button and song text go back to the real state when playback does not start.
- A room tile goes back to the real state after 10 seconds when the light does not follow.
- A panel that is off stays off when Home Assistant is offline for more than 10 minutes.
- "Shuffle the album" shuffles the album. Before, it played in order.
- Voice requests with the full name of Playboi Carti, Kanye West, or Chief Keef find the song. Before, they could play the artist.

## [1.0.0] - 2026-12-21

First stable release, with the redesigned dashboard.

### Added
- Dashboard with four tabs (`HOME`, `LIGHTS`, `CLIMATE`, `SETTINGS`) in a dark charcoal and lavender theme, with `128x128` album art and a `46 px` bottom dock.
- `HOME` weather card with the condition, "feels like", detail rows, and today's high and low (`weather_high_entity`, `weather_low_entity`).
- `LIGHTS` page with six room tiles that follow Home Assistant: power, brightness, color, warmth, and presets. Lit tiles get a lavender border.
- `CLIMATE` page with a thermostat dial, `-` and `+` steppers, `MODE`, and `QUICK SET` targets (`67°F`/`70°F`/`72°F` or `19°C`/`21°C`/`22°C`).
- `Microphone` switch in `SETTINGS` and Home Assistant. Off keeps the mic muted, stops the wake word and push-to-talk, and shows a red microphone-off icon.
- Diagnostics page with six cards in a purple terminal theme.
- Local voice commands for up to three rooms at once (`LightAreas`), the thermostat (`ThermostatControl`), music, and genre mixes.
- Static UI check (`tools/ui_check.py`) for widget bounds, unique IDs, `36 px` touch targets, glyph coverage, and label widths.
- Weekly workflow that compiles the firmware with the stable and beta ESPHome releases.
- Community templates, `CONTRIBUTING.md`, `SECURITY.md`, and Dependabot configuration.

### Changed
- Build with ESPHome `2026.12` and its default ESP-IDF `6.1.1`. The modified `ld2450` and `micro_wake_word` components start from the ESPHome `2026.12.1` versions. See `firmware/README.md` for the Argus-7 changes.
- Every slider has a 28 px track. The slider and `CLIMATE` dial knobs are 44 px, and grow to 56 px with a lavender ring while pressed.
- One secondary button style across all tabs: dark fill, grey border, and lavender when active.
- Up to `6` native API connections and `12` lwIP sockets, for Home Assistant and log viewers at the same time.
- The panel waits for ESPHome's `on_client_synced` instead of a fixed 500 ms after Home Assistant connects.
- Wi-Fi roaming scans are off (`post_connect_roaming: false`), because they can interrupt audio. Turn them on in a home with several access points.

### Fixed
- Room brightness sliders empty when the lights are off.
- The battery icon follows the USB cable within seconds, and no longer flips between USB and battery while plugged in.
- The battery percentage no longer stops near 86% on USB or rises after the cable is unplugged.
- Long spoken answers no longer go silent about 12 s after Home Assistant finishes the command.
- A command started soon after another one is no longer stopped by the failsafe of the first.
- Cancelling a command or turning the panel off no longer plays the success chime.
- Turning `Wake Word` on starts it at once. Before, it could take up to 2 s.
- The diagnostics page shows the microphone as off after a reconnect, a restart, or a `Wake Word` change.

### Removed
- The room and house temperature sections of the `CLIMATE` tab. Room temperature and humidity are on `HOME`.
- The WireGuard and hotspot fallback paths, unused assets, and the `comfortaa_40` font.

[Unreleased]: https://github.com/molequest/argus-7/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/molequest/argus-7/releases/tag/v1.0.0

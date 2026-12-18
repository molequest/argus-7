[← Back to Argus-7 README](../README.md)

# UI

This folder holds the LVGL pages, the code that connects them to sensors and Home Assistant, and the fonts.

## Files

| File | Contents |
| :--- | :--- |
| [`canvas.yaml`](canvas.yaml) | Home dashboard page (`canvas_1`) |
| [`room_tile.yaml`](room_tile.yaml) | One room tile on the LIGHTS page. `canvas.yaml` includes it six times with the vars `room`, `room_name`, `x` and `y` |
| [`hud.yaml`](hud.yaml) | Diagnostics page (`page_hud`) with six cards: system, radar, voice, environment, network and audio |
| [`bridge.yaml`](bridge.yaml) | Scripts and handlers that move sensor and Home Assistant state into the widgets, and send touches back |
| [`fonts.yaml`](fonts.yaml) | Font and glyph definitions |
| [`prototypes/`](prototypes/) | Early LVGL Designer exports, kept for reference |

## Pages

The display is 800x480 in its native orientation. GT911 touch is read every 16 ms.

- **Home dashboard** (`canvas_1`) has four tabs:
  - **HOME**: top row holds the room temperature and humidity dials and `WEATHER`. Bottom row holds full-width `NOW PLAYING` (`128x128` album art, CJK/Cyrillic/Vietnamese song and artist labels, previous/play-pause/next controls, and a volume slider). See [Weather card](#weather-card).
  - **LIGHTS**: all six rooms on one page as two-column tiles (`room_tile.yaml`). A lit room's tile has a lavender border. Each tile has a switch, brightness slider, OFF/brightness readout, and a shared warmth and 7-color panel synced live from Home Assistant. See [Lights](#lights).
  - **CLIMATE**: one full-width card (`climateThermostatCard`). The left half holds the house thermostat dial with state-driven colors and `-` and `+` steppers. The right half holds `MODE` (mode cycling and ECO) and `QUICK SET` `67°F`/`70°F`/`72°F` (`19°C`/`21°C`/`22°C`) quick-target presets. See [Thermostat](#thermostat).
  - **SETTINGS**: four cards for Display & Units (temperature and time units, auto brightness, sleep delay), Audio & Voice (speaker, microphone and wake-word switches, voice reply mode), Network (Wi-Fi, address, signal, Home Assistant link), and System (off, restart, diagnostics), synced live with Home Assistant entities.
- A unified `46 px` bottom dock holds the clock on the left, the four tabs in the center, and the push-to-talk microphone button and battery status on the right. The battery icon shows the charge level while discharging, a bolt inside the battery while charging, and a plug with "USB" when no cell is fitted.
- **Diagnostics** (`page_hud`) uses a dark purple terminal palette with a `DIAGNOSTICS` header, live clock, `HOME`/`OFF`/`RESTART` buttons, six uniform cards (`SYSTEM`, `RADAR`, `VOICE`, `ENVIRONMENT`, `NETWORK`, `AUDIO`), and a bottom voice/media status strip. It opens from SETTINGS > DIAGNOSTICS, or by voice ("show the debug screen").

Room names, entities and units come from substitutions in [`../firmware/user_config.yaml`](../firmware/user_config.yaml). Nothing in this folder holds a home value.

Before data arrives, values show `--`. Buttons, dropdowns and switches are at least 36 px on each side. Sliders get a 16 px touch margin around the drawn bar.

## Visual Conventions

- Cards: `0x2A2C34` with a 60% white border and `13 px` corners. Small capital headers appear only on cards with more than one group of controls (SETTINGS, and `MODE` and `QUICK SET` on CLIMATE).
- Primary actions (play, previous, next, `-` and `+`) are round lavender buttons.
- Secondary buttons have a dark fill, `10 px` corners and a 2 px grey border. When active or selected they turn lavender (`argus::style_secondary_button`). Red is only for OFF, RESTART, and the muted microphone on the push-to-talk button.
- A knob on a dial means it can be dragged. The read-only HOME dials have none.

## Thermostat

The CLIMATE tab controls the `climate_entity` thermostat. Home Assistant stays the source of truth.

- Drag the dial to change the target. The number follows your finger, and the target goes to Home Assistant when you lift it.
- The `-` and `+` buttons change the target by one degree. Several taps in a row send one value.
- The panel shows its own value for up to 15 seconds, until Home Assistant reports it. If Home Assistant does not, the dial goes back to the real target.
- The panel sends no target while the thermostat is off or in its eco preset, because many thermostats refuse it then.
- The status line shows what the thermostat is doing: HEATING, COOLING, IDLE or OFF, and ECO when that preset is on. It takes the dial color, and grey when off or offline.
- The dial arc color reflects live thermostat state (orange while heating, lavender while cooling, green in eco, muted lavender while idle, dark grey when off or offline).
- Three quick-target preset buttons (`67°F`, `70°F`, `72°F`) sit under `QUICK SET` and automatically convert to `19°C`, `21°C`, and `22°C` when Celsius is selected.
- The mode button steps through the thermostat's own modes, from its `hvac_modes` attribute. With heat and off, one tap switches between them. Taps in a row pick a mode, and the panel sends one value.
- The ECO button appears only when the thermostat has an `eco` preset. It switches between `eco` and `none`, or the first other preset. Without it, the mode button fills the `MODE` row.

## Lights

The LIGHTS tab shows one tile for each room, in two columns.

- The switch turns the room on or off. The text under the room name shows OFF, or the brightness while the room is on.
- The slider sets the brightness and turns the room on when dragged. Power state, brightness, RGB tinting (palette icon, tile border, slider indicator), warmth, and active color presets stay synced live with Home Assistant (`brightness`, `rgb_color`, `color_temp_kelvin`).
- The color button opens a panel with a warmth slider and seven colors for that room. Tap DONE or outside the panel to close it.

Widget IDs follow the room number, for example `room3_toggle` and `room3_brightness`.

## Weather card

The HOME weather card shows an icon and the outdoor temperature, centered, with the condition name and "feels like" centered below. Next to that, left-aligned, it lists humidity, wind with its direction, visibility, next sunrise or sunset (`sun_entity`), rain, UV, cloud cover, and today's high and low as the last row. When Home Assistant has no dedicated feels-like sensor, the panel computes it from outdoor temperature, humidity and wind. A row appears only when data is available. Set the entities in `user_config.yaml`. Wind direction and visibility come from the weather entity's attributes.

## Fonts

| Font | Use |
| :--- | :--- |
| Comfortaa 15 to 80 | Dashboard text and numbers |
| Inter | Diagnostics page |
| Material Design Icons 30 and 48 | Mute, music, battery, Wi-Fi, and weather icons |
| Noto Sans JP, SC and KR | Japanese, Chinese and Korean song titles and artists. Added to Comfortaa 15 and 20 (media labels) and to Inter 13 |

Most fonts use `ignore_missing_glyphs: true`. A character that the font does not hold draws as nothing, and the build gives no error. [`../tools/ui_check.py`](../tools/ui_check.py) finds these cases.

#[← Back to Argus-7 README](../README.md)

# UI check

Run the check after each UI change. The preflight tool and CI also run it.

```bash
python3 tools/ui_check.py
```

It reads both pages and follows each `!include`, so it also checks the six room tabs. It checks that:

- each widget fits inside its parent and the 800x480 screen
- widget IDs are unique across both pages
- each font that a widget uses is defined, and every defined font is used
- buttons, dropdowns and switches are at least 36 px on each side
- static text, and text that lambdas write to labels, uses only characters that the font holds
- static label text fits the label width, measured with the real font
- user-facing text says Off or OFF, never Standby
- code uses `lv_obj_set_hidden()` and not a flag call with `LV_OBJ_FLAG_HIDDEN`

The width check needs Pillow and the font files that `esphome config` downloads to `firmware/.esphome/font/`. Without them it is skipped. Use `--font-dir` to point at another font cache.

The check cannot see overlapping widgets or how text looks on the panel. Look at the panel after a layout change.

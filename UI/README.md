# UI

This folder holds the LVGL pages, the code that connects them to sensors and Home Assistant, and the fonts.

## Files

| File | Contents |
| :--- | :--- |
| [`canvas.yaml`](canvas.yaml) | Home dashboard page (`canvas_1`) |
| [`room_tab.yaml`](room_tab.yaml) | One room tab on the LIGHTS page. `canvas.yaml` includes it six times with the vars `room` and `room_name` |
| [`hud.yaml`](hud.yaml) | Diagnostics page (`page_hud`) with six cards: memory, radar, voice, environment, network and audio |
| [`bridge.yaml`](bridge.yaml) | Scripts and handlers that move sensor and Home Assistant state into the widgets, and send touches back |
| [`fonts.yaml`](fonts.yaml) | Font and glyph definitions |
| [`prototypes/`](prototypes/) | Early LVGL Designer exports, kept for reference |

## Pages

The display is 800x480 in its native orientation. GT911 touch is read every 16 ms.

- **Home dashboard** (`canvas_1`) has four tabs:
  - **HOME**: whole-house and half-house light switches, now playing with volume, a climate summary, and outdoor weather.
  - **LIGHTS**: one tab for each of six rooms, with on/off, brightness, warmth and color. Widget IDs follow the room number, for example `room3_toggle`.
  - **CLIMATE**: the thermostat, room temperature and humidity, and 4-hour trend charts. See [Thermostat](#thermostat).
  - **SETTINGS**: temperature and time units, speaker and microphone mute, restart, screen off, the diagnostics page, and the Wi-Fi network, address and signal.
- A header bar shows the Wi-Fi signal, battery and time. The battery icon shows the charge level, also while charging. With no cell fitted, it shows a plug and "USB".
- A microphone button in the lower right starts push-to-talk.
- **Diagnostics** (`page_hud`) opens from SETTINGS > DEBUG, or by voice ("show the debug screen").

Room names, entities and units come from substitutions in [`../firmware/user_config.yaml`](../firmware/user_config.yaml). Nothing in this folder holds a home value.

Before data arrives, values show `--`. Buttons, dropdowns and switches are at least 36 px on each side. Sliders get a 16 px touch margin around the drawn bar.

## Thermostat

The CLIMATE tab controls the `climate_entity` thermostat. Home Assistant stays the source of truth.

- Drag the dial to change the target. The number follows your finger, and the target goes to Home Assistant when you lift it.
- The `-` and `+` buttons change the target by one degree. Several taps in a row send one value.
- The panel shows its own value for up to 15 seconds, until Home Assistant reports it. If Home Assistant does not, the dial goes back to the real target.
- The panel sends no target while the thermostat is off or in its eco preset, because many thermostats refuse it then.
- The status line shows what the thermostat is doing: HEATING, COOLING, IDLE or OFF, and ECO when that preset is on.
- The mode button switches between `climate_on_mode` and off. The ECO button switches between `climate_eco_preset` and `climate_normal_preset`. Leave `climate_eco_preset` empty to hide the ECO button.

## Fonts

| Font | Use |
| :--- | :--- |
| Comfortaa 12 to 80 | Dashboard text and numbers |
| Inter | Diagnostics page |
| Alfa Slab One 25 | Header title only. It holds only the letters in "ARGUS HUB" |
| Material Design Icons 30 | Mute, music, battery and Wi-Fi icons |
| Noto Sans JP, SC and KR | Japanese, Chinese and Korean song titles and artists. Added to Comfortaa 13 and 17 and to Inter 13 |

Most fonts use `ignore_missing_glyphs: true`. A character that the font does not hold draws as nothing, and the build gives no error. [`../tools/ui_check.py`](../tools/ui_check.py) finds these cases.

## UI check

Run the check after each UI change. The preflight tool and CI also run it.

```bash
python3 tools/ui_check.py
```

It reads both pages and follows each `!include`, so it also checks the six room tabs. It checks that:

- each widget fits inside its parent and the 800x480 screen
- widget IDs are unique across both pages
- each font that a widget uses is defined
- buttons, dropdowns and switches are at least 36 px on each side
- static text, and text that lambdas write to labels, uses only characters that the font holds
- static label text fits the label width, measured with the real font
- user-facing text says Off or OFF, never Standby
- code uses `lv_obj_set_hidden()` and not a flag call with `LV_OBJ_FLAG_HIDDEN`

The width check needs Pillow and the font files that `esphome config` downloads to `firmware/.esphome/font/`. Without them it is skipped. Use `--font-dir` to point at another font cache.

The check cannot see overlapping widgets or how text looks on the panel. Look at the panel after a layout change.

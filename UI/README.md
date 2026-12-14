# UI

This folder holds the LVGL pages, the code that connects them to sensors and Home Assistant, and the fonts.

## Files

| File | Contents |
| :--- | :--- |
| [`canvas.yaml`](canvas.yaml) | Home dashboard page (`canvas_1`) |
| [`hud.yaml`](hud.yaml) | Diagnostics page (`page_hud`) with six cards: memory, radar, voice, environment, network and audio |
| [`bridge.yaml`](bridge.yaml) | Scripts and handlers that move sensor and Home Assistant state into the widgets, and send touches back |
| [`fonts.yaml`](fonts.yaml) | Font and glyph definitions |
| [`prototypes/`](prototypes/) | Early LVGL Designer exports, kept for reference |

## Pages

The display is 800x480 in its native orientation. GT911 touch is read every 16 ms.

- **Home dashboard** (`canvas_1`) has four tabs:
  - **HOME**: whole-house and half-house light switches, now playing with volume, a climate summary, and outdoor weather.
  - **LIGHTS**: one tab for each of six rooms, with on/off, brightness, warmth and color.
  - **CLIMATE**: the thermostat target, room temperature and humidity, and 4-hour trend charts.
  - **SETTINGS**: temperature and time units, speaker and microphone mute, restart, screen off, Wi-Fi details and the diagnostics page.
- A header bar shows the Wi-Fi signal, battery and time. A button in the lower right starts push-to-talk.
- **Diagnostics** (`page_hud`) opens from SETTINGS > DEBUG, or by voice ("show the debug screen").

Room names, entities and units come from substitutions in [`../firmware/user_config.yaml`](../firmware/user_config.yaml). Nothing in this folder holds a home value.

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

It checks that:

- each widget fits inside its parent and the 800x480 screen
- widget IDs are unique across both pages
- each font that a widget uses is defined
- static text, and text that lambdas write to labels, uses only characters that the font holds
- user-facing text says Off or OFF, never Standby
- code uses `lv_obj_set_hidden()` and not a flag call with `LV_OBJ_FLAG_HIDDEN`

The check cannot see how text looks on the panel. Look at the panel after a layout change.

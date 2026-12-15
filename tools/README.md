[← Back to Argus-7 README](../README.md)

# Tools

Python scripts for checks, modeling, fonts and music lookup. All of them pass `mypy --strict`. Run the commands below from the repository root.

| Script | Use |
| :--- | :--- |
| [`preflight_validation.py`](preflight_validation.py) | Checks the firmware and UI before a build or flash |
| [`ui_check.py`](ui_check.py) | Checks the LVGL pages: layout, IDs, fonts, glyphs and wording |
| [`resolve_music_assistant.py`](resolve_music_assistant.py) | Turns a spoken music request into a Music Assistant item. Runs in Home Assistant |
| [`acoustic_frequency_calc.py`](acoustic_frequency_calc.py) | Models amplifier power, the high-pass cutoff and a volume ceiling for the speaker |
| [`generate_font_glyphsets.py`](generate_font_glyphsets.py) | Builds the CJK glyph lists in `firmware/fonts/` |

## preflight_validation.py

The script runs these checks in order and stops at the first failure:

1. Required display, memory and Wi-Fi settings are present, and settings that break the display are absent.
2. The LVGL SRAM guard calls are present, and no lambda keeps a pointer to a temporary Wi-Fi SSID string.
3. The UI check passes (`ui_check.py`).
4. `esphome config` accepts the configuration. The script uses a local ESPHome, or a temporary Docker container.
5. Without `--offline`: the device answers a ping, and its OTA port `3232` is open.

```bash
python3 tools/preflight_validation.py --offline
python3 tools/preflight_validation.py --host 192.168.1.50
```

The network check uses ICMP and the OTA port only. It does not open the ESPHome API port.

## ui_check.py

```bash
python3 tools/ui_check.py
python3 tools/ui_check.py --font-dir path/to/.esphome/font
```

It reads the pages `UI/canvas.yaml` and `UI/hud.yaml`, and each file that they include with `!include`, such as the six room tiles from `UI/room_tile.yaml`. It also reads the other `UI/*.yaml` files and the firmware packages for lambdas that write labels. It reports:

- a widget that goes past its parent or the 800x480 screen
- a widget ID that is used twice
- a font that is not defined, or a font in `UI/fonts.yaml` that no widget uses
- a button, dropdown or switch that is less than 36 px on a side
- text with characters that its font does not hold, in YAML or in a lambda that writes a label
- static label text that is wider than its label
- user-facing text that says Standby instead of Off
- a flag call with `LV_OBJ_FLAG_HIDDEN` instead of `lv_obj_set_hidden()`

Fonts with `ignore_missing_glyphs: true` draw a missing character as nothing, and the build gives no error. This check finds those cases before a flash. Fonts that use Google glyphsets are not checked for glyphs, because the script cannot list their characters.

The width check measures text with Pillow and the real font files. `esphome config` downloads the Google Fonts to `firmware/.esphome/font/`. Use `--font-dir` for another font cache. Without Pillow or the font files, the check skips the width test and says so. Labels with `long_mode: DOT` or a scroll mode are not measured, because they shorten long text on purpose.

## resolve_music_assistant.py

Home Assistant runs this script through `shell_command.resolve_mass_music`. It only finds the item and prints JSON. The `play_music_worker` script starts playback. `--speaker` and `--dry-run` are accepted for the shell command and do nothing here.

- It removes leading phrases such as "can you play" or "music by", and a trailing "please".
- It fixes some common speech-to-text errors, for example "place no ..." becomes "snow ...".
- It compares names without accents, punctuation or case, then by tokens. Then it uses a fuzzy score that mixes `difflib` with a simple metaphone key. The minimum score is 0.70 to 0.85, by media type.
- "Music" or "my music" returns a shuffle of the whole library (`builtin://playlist/random_tracks`).
- For "*title* by *artist*", it tries the whole phrase, then the artist, then an album by that artist, then a track search.
- `--sync-cache` writes a local catalog of artists, albums and playlists (SQLite FTS5) to `/config/.storage/`. Catalog hits take a few milliseconds. Tracks and misses go to a live Music Assistant search.

```bash
python3 tools/resolve_music_assistant.py --query "OK Computer by Radiohead" --mode play
python3 tools/resolve_music_assistant.py --sync-cache
```

## acoustic_frequency_calc.py

The script gives an estimate, not a measurement. The firmware does not use its volume ceiling.

- Peak swing: the rail voltage minus 0.25 V for each of the two output transistors.
- Maximum clean power: peak swing squared, divided by twice the load impedance.
- High-pass cutoff: 0.67 times the cavity resonance (450 Hz by default).
- Volume ceiling: the square root of half of min(1, rated power / maximum clean power), at most 80%.

```bash
python3 tools/acoustic_frequency_calc.py --voltage 5.0 --impedance 8.0 --power-rating 3.0
```

With these values, it gives 1.27 W maximum clean power, a 301.5 Hz cutoff and a 70.7% ceiling.

## generate_font_glyphsets.py

The script collects the CJK characters used in your Music Assistant library and adds the common Japanese and Chinese sets. It writes separate lists for Noto Sans JP, SC and KR, without characters that the base glyphsets already hold. ESPHome fails the build on a duplicate glyph.

```bash
python3 tools/generate_font_glyphsets.py --out-dir firmware/fonts/
```

The defaults for `--cache`, `--db` and the `--font-*` paths point to a home server layout. Set them for your system.

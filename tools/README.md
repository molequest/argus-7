# Helper Scripts & Utilities

This directory provides Python helper tools, acoustic calculations, font generation, and voice query resolution for Argus-7.

All scripts in this directory are fully typed and pass `mypy --strict`.

---

## Tool Summary

| Tool | Purpose | Usage Context |
| :--- | :--- | :---: |
| **[`preflight_validation.py`](./preflight_validation.py)** | Pre-flash YAML syntax validation and network port checks. | CLI / CI |
| **[`acoustic_frequency_calc.py`](./acoustic_frequency_calc.py)** | Amplifier rail limits, transducer air stiffness, and resonance modeling. | Modeling |
| **[`resolve_music_assistant.py`](./resolve_music_assistant.py)** | Phonetic matching, SQLite FTS5 caching, and Music Assistant playback. | Home Assistant Core |
| **[`generate_font_glyphsets.py`](./generate_font_glyphsets.py)** | Font glyphset harvesting, deduplication against base sets, and YAML export. | Development |

---

### 1. Configuration Validation (`preflight_validation.py`)

Checks YAML syntax, pin assignments, and substitution macros using `esphome config` (installed locally, or in a temporary Docker container), and verifies network ports over TCP.

**Usage**:
```bash
# Offline syntax check:
python3 preflight_validation.py --config ../firmware/argus-7.yaml --offline

# Syntax check with target device port ping:
python3 preflight_validation.py --config ../firmware/argus-7.yaml --host 192.168.1.50
```

---

### 2. Acoustic Saturation Calculator (`acoustic_frequency_calc.py`)

Calculates power limits and safe operating envelopes for the **NS4168** Class-D amplifier driving internal or external speakers.

- **Rail Saturation Power**: Calculates maximum unclipped RMS power from rail voltage ($V_{\text{rail}}$) and load impedance ($R_{\text{load}}$):
  $$P_{\text{RMS}} = \frac{V_{\text{RMS}}^2}{R_{\text{load}}} = \frac{(V_{\text{rail}} / \sqrt{2})^2}{R_{\text{load}}}$$
- **Acoustic Air Stiffness**: Models small-cavity air stiffness to determine high-pass filter cutoff frequencies ($f_{\text{HPF}} \ge 300\text{ Hz}$).
- **Headroom Margin**: Enforces a 1.5 dB digital headroom margin to prevent rail clipping.

**Usage**:
```bash
# Model 5.0V rail into 8.0-ohm cavity speaker:
python3 acoustic_frequency_calc.py --voltage 5.0 --impedance 8.0 --power-rating 3.0

# Model 5.0V rail into 4.0-ohm bookshelf load:
python3 acoustic_frequency_calc.py --voltage 5.0 --impedance 4.0 --power-rating 15.0
```

---

### 3. Music Assistant Query Resolver (`resolve_music_assistant.py`)

Turns a spoken music request into a Music Assistant artist, album, playlist or track. It only resolves: the Home Assistant `play_music_worker` script starts playback, and `--speaker` and `--dry-run` are accepted for its shell command.

- **Matching Logic**:
  1. *Exact and token match*: names are compared after removing accents, punctuation and case, then by tokens and substrings.
  2. *Fuzzy match*: a `difflib` ratio mixed with a simplified metaphone key (minimum score 0.70 to 0.85, depending on the media type).
- **Spoken Alias Normalization**: Maps common Whisper speech transcription patterns (e.g., `"place no {query}"` -> `"Snow {query}"`).
- **SQLite FTS5 Catalog**: `--sync-cache` writes `/config/.storage/mass_catalog.sqlite` (artists, albums and playlists, no tracks) and `mass_catalog_cache.json`. Catalog hits take a few ms; track queries and misses fall back to a live Music Assistant search.

**Usage**:
```bash
# Test fuzzy resolution from CLI:
python3 resolve_music_assistant.py --query "Snow Strippers" --mode play

# Force refresh of local SQLite catalog cache:
python3 resolve_music_assistant.py --sync-cache
```

---

### 4. Font Glyphset Harvester (`generate_font_glyphsets.py`)

Harvests CJK, Cyrillic, and extended Latin glyphsets from media catalogs and reference tables.

- **Deduplication**: Removes characters already present in ESPHome base glyphsets to prevent duplicate glyph errors during build.
- **Partitioning**: Generates disjoint glyphset files for `Noto+Sans+JP@400`, `Noto+Sans+SC@400`, and `Noto+Sans+KR@400`.

**Usage**:
```bash
python3 generate_font_glyphsets.py --output-dir ../firmware/fonts/
```

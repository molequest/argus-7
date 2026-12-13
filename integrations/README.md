# Edge Integrations & Voice Pipeline

This directory contains the server-side configurations connecting Argus-7 to Home Assistant, Wyoming voice services, and Music Assistant.

---

## Edge Architecture

```
                      +-----------------------------+
                      |   Argus-7 Embedded HMI      |
                      |   (CrowPanel Advance 7.0")  |
                      +--------------+--------------+
                                     |
                Native ESPHome API   |   TCP 6053
                                     v
                      +-----------------------------+
                      |   Home Assistant Core       |
                      |   (Host Networking :8123)   |
                      +--------------+--------------+
                                     |
     +-------------------------------+-------------------------------+
     |                               |                               |
     v                               v                               v
+------------------+        +------------------+        +------------------+
| Wyoming Whisper  |        |  Wyoming Kokoro  |        | Music Assistant  |
| STT Engine       |        |  TTS Synthesis   |        | Streaming Server |
| (RTX 2080 Ti)    |        | (Piper fallback) |        | (Cavity/DSP)     |
+------------------+        +------------------+        +------------------+
```

---

## Directory Contents

Entity IDs, room names and speaker aliases are examples; change them to match your Home Assistant.

- **[`homeassistant/`](./homeassistant/)**:
  - `configuration.yaml`: Example to merge into your own config. Native `intent_script:` definitions for deterministic intent matching (`PlayMusic`, `ShuffleMusic`, `ControlMusic`, `GetWeather`), including the 0-100% volume clamp and temperature unit conversion.
  - `custom_sentences/en/music.yaml`: Sentence patterns and slots for playback, shuffle, track navigation (`next`, `previous`, `pause`, `play`), and volume.
  - `custom_sentences/en/weather.yaml`: Sentence patterns for weather queries, outside temperature, and precipitation forecasts.
  - `custom_sentences/en/help.yaml`: Sentence patterns for hub capabilities and command discovery.
  - `custom_sentences/en/temperature_unit.yaml`: Sentence patterns for Fahrenheit/Celsius unit switching.
  - `automations.yaml`: Example to merge into your own automations. The 4-hour catalog refresh.
  - `scripts.yaml`: Media playback and control worker scripts (`play_music`, `play_music_worker`, `control_music`) with non-blocking error handling (`continue_on_error: true`).
  - `scripts/sync_mass_dsp.py`: Applies the Music Assistant DSP for the internal 8Ω cavity speaker (300Hz HPF and cavity EQ), or prints it with `inspect`. Saving needs a Music Assistant token with admin rights.
- **[`musicassistant/`](./musicassistant/)**:
  - `mass_dsp_profiles.json`: DSP notes for the CQRobot 3W 8Ω internal cavity speaker (300Hz HPF).

---

## Voice Pipeline Specifications

1. **Wyoming Whisper STT**:
   - `large-v3-turbo` on an NVIDIA RTX 2080 Ti via CUDA (about 480 ms).
   - Single-pass greedy decoding (`beam_size: 1`) to minimize latency.
2. **Deterministic Intent Processing**:
   - `custom_sentences/en/` matches commands locally in Home Assistant Core memory in ~25 ms, bypassing LLM processing for media and weather commands.
3. **Audio Safeguards**:
   - Volume is clamped to 0-100% in scripts and templates. The 300Hz high-pass keeps the cavity speaker out of its resonance.
4. **Firmware Speech Handling**:
   - `on_stt_end` normalizes common conversational preambles (`"please "`, `"can you "`).
   - `on_tts_start` checks response content to ensure weather and sensor readings remain audible at standard volume.

---

## Navigation

- [Project README](../README.md)
- [Firmware Configuration (`firmware/`)](../firmware/)
- [UI Architecture & Touch HMI (`UI/`)](../UI/)
- [Diagnostic & Pre-Flight Tooling (`tools/`)](../tools/)

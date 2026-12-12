# Third-party files

These files come from other projects and keep their original licenses.

| Files | Source | License |
| :--- | :--- | :--- |
| `firmware/components/ld2450/`, `firmware/components/micro_wake_word/` | [ESPHome](https://github.com/esphome/esphome), modified for Argus-7 | GPLv3 for C++, MIT for Python ([text](LICENSES/ESPHome.txt)) |
| `firmware/models/okay_nabu/` | [micro-wake-word-models](https://github.com/esphome/micro-wake-word-models) by Kevin Ahrendt, unmodified | [Apache-2.0](LICENSES/Apache-2.0.txt) |
| `firmware/fonts/materialdesignicons-webfont.ttf` | [Material Design Icons](https://pictogrammers.com/library/mdi/) | [Apache-2.0](LICENSES/Apache-2.0.txt) |
| `firmware/sounds/acknowledge.flac` | [Home Assistant](https://github.com/home-assistant/core) `acknowledge.mp3`, converted to FLAC | [Apache-2.0](LICENSES/Apache-2.0.txt) |
| `firmware/sounds/` `jack_connected`, `jack_disconnected`, `mute_switch_off`, `mute_switch_on`, `timer_finished`, `wake_word_triggered` | [Home Assistant Voice Preview Edition Sounds](https://github.com/esphome/home-assistant-voice-pe/tree/dev/sounds) (c) 2024 by [Clayton Charles Tapp](https://www.cctaudio.com/), unmodified | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `firmware/sounds/wake_word_short.flac` | `wake_word_triggered.flac` from the same set, cut to 0.3 s with a fade | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) |
| `firmware/sounds/error_chime.flac` | Exact source file not confirmed | To be confirmed before release |

ESPHome downloads the Google Fonts and other libraries at build time; they are not part of this repository.

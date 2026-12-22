[← Back to Argus-7 README](../README.md)

# Integrations

Example Home Assistant and Music Assistant configuration for Argus-7. Entity IDs, room names and speaker names are examples. Change them to match your Home Assistant.

## How a voice command runs

1. The panel hears the wake word and streams audio to Home Assistant over the ESPHome API.
2. The Assist pipeline turns the audio into text with a speech-to-text service, for example Wyoming faster-whisper.
3. Home Assistant matches the text against its built-in sentences and the custom sentences here. A match runs an `intent_script` or a built-in intent, with no LLM.
4. Text that matches nothing goes to the conversation agent of the pipeline, if one is set.
5. A text-to-speech service, for example Wyoming Kokoro or Piper, speaks the reply on the panel.

The panel reads each reply. If the reply looks like a failure ("sorry", "couldn't find", "unavailable"), it plays the error chime. The "Voice Response Mode" setting on the device has three options:

- **Always Speak**: speak every reply.
- **Smart**: play a chime for a done action, and speak answers and errors.
- **Chimes Only**: never speak, only chime.

## Files

| File | Contents |
| :--- | :--- |
| [`homeassistant/configuration.yaml`](homeassistant/configuration.yaml) | `intent_script` handlers and `shell_command` entries to merge into your configuration |
| [`homeassistant/scripts.yaml`](homeassistant/scripts.yaml) | `play_music`, `play_music_worker`, `control_music`, `resolve_music_speaker` and `thermostat_control` |
| [`homeassistant/automations.yaml`](homeassistant/automations.yaml) | Refreshes the music catalog cache at startup and every 4 hours |
| [`homeassistant/custom_sentences/en/`](homeassistant/custom_sentences/en/) | Sentence files, listed below |
| [`homeassistant/scripts/sync_mass_dsp.py`](homeassistant/scripts/sync_mass_dsp.py) | Applies the speaker DSP in Music Assistant, or prints it with `inspect`. Saving needs a Music Assistant admin token |
| [`musicassistant/mass_dsp_profiles.json`](musicassistant/mass_dsp_profiles.json) | DSP notes for the internal 3 W 8 ohm cavity speaker: 300 Hz 24 dB/oct high-pass, -2.5 dB preamp, and 4-band cavity EQ |

The music resolver script is in [`../tools/resolve_music_assistant.py`](../tools/resolve_music_assistant.py). Copy it to `/config/scripts/` in Home Assistant.

## Sentences

| File | Intent | Examples |
| :--- | :--- | :--- |
| `light_multi_area.yaml` | `LightAreas` | "turn on the living room and kitchen lights", "dim the office, kitchen and dining room lights to 30 percent" |
| `light_all.yaml` | `HassTurnOn`, `HassTurnOff` | "turn on all the lights", "whole house lights off" |
| `music.yaml` | `PlayMusic`, `ShuffleMusic`, `ControlMusic`, `WhatsPlaying`, `TransferMusic` | "play OK Computer by Radiohead", "shuffle my music", "turn the volume up by 20", "max volume", "skip this one" |
| `thermostat.yaml` | `ThermostatControl` | "set the thermostat to 68", "turn up the heat", "turn on eco mode", "what's the thermostat set to" |
| `weather.yaml` | `GetWeather` | "what's the weather", "will it rain today" |
| `temperature_unit.yaml` | `SetTemperatureUnit` | "switch to Celsius" |
| `navigation.yaml` | `ArgusSwitchView` | "show the debug screen", "switch to the home screen" |
| `help.yaml` | `HubCapabilities` and other help intents | "what can you do" |

Home Assistant's built-in sentences handle one room or one device, for example "turn off the kitchen lights". `LightAreas` adds two or three rooms in one command, because the built-in sentences accept only one area.

## Music

- `play_music` picks the speaker and runs the resolver. The resolver turns the spoken name into an artist, album, playlist or track in Music Assistant. "Music" or "my music" shuffles the whole library.
- `play_music_worker` then starts playback in the background.
- When a voice command started the request, the worker waits up to 12 seconds for playback. If nothing plays, the satellite says "Sorry, *name* did not start playing."
- After one requested song, similar songs follow until the music is stopped. The song itself always plays first. A release with up to 4 songs counts as one song, unless the request says "album".
- Similar songs need a music provider in Music Assistant that supports them. Without one, other songs of the artist follow, if the library has any. Tested with Home Assistant `2026.12` and Music Assistant `2.10`.
- `control_music` handles pause, resume, next, previous, volume and mute. It returns a status, so a missing player, an unsupported command or a volume that did not change gets a spoken reply.
- Volume is limited to 0 to 100%. "Volume up" and "volume down" change it by 10 points, or by the number in "by 20".

## Thermostat

- `thermostat_control` sets, raises or lowers the target, turns the thermostat on or off, turns eco on or off, and reports the state. Set its `ent` variable to your climate entity.
- It reads the modes, presets and temperature range from the thermostat. "Turn on" uses `climate.turn_on` when the thermostat supports it, or the first mode that is not off.
- A new target first turns the thermostat on and leaves eco, because many thermostats refuse a target while off or in eco.
- "Up" and "down" change the target by 2 °F or 1 °C, or by the number in "by 3 degrees". A target outside the thermostat's range gets a spoken reply and no change.
- The `ThermostatControl` intent script speaks the script's reply, for example "Set the thermostat to 68 degrees."

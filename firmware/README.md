# Firmware Subsystem: Argus-7

- **Node**: `argus-7`
- **Hardware**: Elecrow CrowPanel Advance 7.0" ESP32-S3 HMI (V1.4)
- **Framework**: ESPHome on ESP-IDF

---

## File Manifest

| File | Purpose |
| :--- | :--- |
| **[`argus-7.yaml`](./argus-7.yaml)** | Main ESPHome firmware configuration. |
| **[`user_config.yaml`](./user_config.yaml)** | User-level substitutions (room name, entity IDs, radar bounds). |
| **[`secrets.yaml.example`](./secrets.yaml.example)** | Template for Wi-Fi credentials, WireGuard keys, and API passwords. |
| **[`argus_helpers.h`](./argus_helpers.h)** | Shared C++ helpers: HUD line writers, backlight curve, STC8 writes, LVGL SRAM guard. |
| **[`packages/`](./packages/)** | `audio_voice_media`, `ha_sync_hud`, `power_env_sensors` and `radar_presence` packages. |
| **[`components/`](./components/)** | Local copies of the `ld2450` and `micro_wake_word` components. |
| **[`models/`](./models/)** | `okay_nabu` wake word model. |
| **[`fonts/`](./fonts/)** | Harvested CJK, Hangul, and Cyrillic font glyphset files. |
| **[`sounds/`](./sounds/)** | Embedded 48kHz mono FLAC sound assets (chimes and alerts). |

---

## Hardware Initialization Sequence

The firmware initializes peripherals in a priority-sequenced boot flow to prevent display flicker and eliminate audio transients:

```
Power On / Reset
  │
  ├── [Priority 750: Pre-Component Hardware Initialization]
  │     1. Clear PCF8563 RTC STOP bit (Reg 0x00 = 0x00) over I2C Bus A (0x51).
  │     2. Set CrowPanel backlight to ~35% ambient level (cmd 158 to STC8H @ 0x30).
  │     3. Silence piezo buzzer (cmd 247 to STC8H @ 0x30).
  │     4. Force NS4168 amplifier into Standby (cmd 249 to STC8H @ 0x30).
  │     5. Drive I2S lines (GPIO4 DOUT, GPIO5 BCLK, GPIO6 LRCLK) LOW as outputs to ground EMI.
  │
  ├── [Priority 600: ESP-IDF Driver Setup]
  │     1. Initialize shared 400kHz I2C Bus A on GPIO15 (SDA) and GPIO16 (SCL).
  │     2. Mount Octal PSRAM framebuffer and start ST7262 LCD controller.
  │     3. Connect Goodix GT911 touch driver.
  │     4. Initialize HLK-LD2450 radar UART interface on GPIO43/44.
  │
  └── [Priority -100: Application & Network Initialization]
        1. Synchronize system clock from PCF8563 RTC.
        2. Unmute NS4168 audio amplifier (cmd 248 to STC8H @ 0x30) once clocks are stable.
        3. Establish Wi-Fi connection and bring up WireGuard VPN interface.
        4. Connect to Home Assistant Native API.
        5. Start MicroWakeWord pipeline in PSRAM and render LVGL dashboard.
```

---

## Subsystem Details

1. **Memory Allocation**:
   - `lvgl: buffer_size: 25%`; an SRAM guard holds internal memory back during LVGL setup so Wi-Fi can start.
   - `loop_task_stack_size: 16384` with lwIP sockets in SPIRAM; about 200 KB of internal DIRAM stays free (200,868 B on the last build).
2. **Battery Telemetry & USB Power Fallback**:
   - Monitored via `GPIO2` (ADC1_CH1) with a 1:2 voltage divider (100kΩ / 100kΩ).
   - USB power is detected when the charger holds the cell at its float voltage (about 4.05-4.17 V on this ADC), when the voltage rises, or when no cell is fitted (the divider floats above 4.40 V; shown as `100%`, `"PWR: USB"`). Readings taken while audio plays are skipped.
3. **Dual-Profile Acoustic Switching**:
   - Runtime toggle between Business Mode (8Ω internal speaker, 300Hz HPF) and Party Mode (4Ω external speaker, 45Hz subsonic protection).
   - Volume capped at 85% in Party Mode, 100% in Business Mode; the filters themselves are Music Assistant DSP profiles.
4. **Radar Presence Tracking**:
   - UART multi-target tracking on GPIO43/44 at 256,000 baud.
   - 10-second watchdog heartbeat resets presence state if radar communication stalls.
5. **Multi-Network Failover & WireGuard VPN**:
   - Prioritized Wi-Fi list (Home LAN -> Hotspot).
   - Direct WireGuard VPN tunnel back to the Home Assistant host for remote voice control off-LAN.
   - `reboot_timeout: 0s` configured on both Wi-Fi and API to prevent unexpected reboots.

---

## Building & Flashing

1. Set up local secrets, then edit `user_config.yaml` for your network and Home Assistant entities:
   ```bash
   cp secrets.yaml.example secrets.yaml
   ```
2. Validate configuration:
   ```bash
   python3 ../tools/preflight_validation.py --config argus-7.yaml --offline
   ```
3. Compile firmware:
   ```bash
   docker run --rm -v "$(git rev-parse --show-toplevel)":/config ghcr.io/esphome/esphome:stable compile /config/firmware/argus-7.yaml
   ```

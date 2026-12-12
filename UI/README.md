# User Interface & Touch HMI

This directory contains the LVGL interface configurations for the Argus-7 terminal (CrowPanel Advance 7.0" capacitive touch display).

---

## File Manifest

| File | Type | Description |
| :--- | :--- | :--- |
| **[`canvas.yaml`](./canvas.yaml)** | LVGL Page | Primary Home Dashboard (`canvas_1`): clock, lighting controls, media card, and system controls. |
| **[`hud.yaml`](./hud.yaml)** | LVGL Page | Telemetry HUD (`page_hud`): 6-card diagnostic layout showing environment, radar tracking, memory, and network stats. |
| **[`bridge.yaml`](./bridge.yaml)** | Event Bridge | Logic synchronizing hardware sensors, RTC clock updates, and Home Assistant entities to the UI. |
| **[`fonts.yaml`](./fonts.yaml)** | Typography | Font definitions for Inter, Comfortaa, Alfa Slab One, and CJK glyphsets. |
| **[`prototypes/`](./prototypes/)** | Design Prototypes | Baseline LVGL Designer exports (`Iteration 1` to `Iteration 4`) preserved for reference. |

---

## Display & Touch Specifications

- **Display**: 7.0" 800×480 RGB TFT LCD driven by an ST7262 parallel controller, in its native orientation (`lvgl: rotation: ${display_rotation}`, `0`) via the `mipi_rgb` PSRAM blitter.
- **Touch Controller**: Goodix GT911 capacitive touch over I2C Bus A (`0x5D`), polled at 16ms; with no rotation, so the raw `gt911` `transform` axes stay unflipped.
- **Dual-View Navigation**:
  - `canvas_1` (Home Dashboard): Default view with quick controls, media card, and room environmental telemetry.
  - `page_hud` (Telemetry HUD): 6-card diagnostic view showing live heap stats, radar target coordinates, Wi-Fi RSSI, and DSP profiles.
  - Screen transitions switch between `canvas_1` and `page_hud` via navigation buttons without rebuilding UI trees.
- **Performance Settings**:
  - LVGL draw buffer at `buffer_size: 25%`.
  - Containers use `scrollbar_mode: "OFF"` and `scroll_dir: NONE` with 10px padding to avoid extra redraw overhead.
  - Marquee text scrolling activates only on the currently visible page to conserve bus bandwidth during media playback.

---

## Typography

Fonts defined in `fonts.yaml`:
- **`Alfa Slab One` (25 pt)**: Header text.
- **`Comfortaa` (12, 13, 17, 20b, 25, 40, 47, 80 pt)**: Body text, tab labels, and telemetry values.
- **Glyphs**: Pure ASCII labels throughout, with specific Unicode symbols loaded for media controls (`▸`) and status indicators.

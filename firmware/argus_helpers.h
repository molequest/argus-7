// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

#include "esphome.h"
#include <algorithm>
#include <cctype>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <ctime>
#include <esp_heap_caps.h>
#include <esp_system.h>
#include <string>
#include <vector>

namespace argus {

static inline void *&lvgl_sram_guard_ptr() {
  static void *ptr = nullptr;
  return ptr;
}

static inline void acquire_lvgl_sram_guard() {
  void *&guard = lvgl_sram_guard_ptr();
  if (guard != nullptr) return;
  const size_t largest = heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
  constexpr size_t kHeadroomBytes = 96U * 1024U;
  constexpr size_t kThresholdBytes = 160U * 1024U;
  if (largest >= kThresholdBytes) {
    const size_t reserve = largest - kHeadroomBytes;
    guard = heap_caps_malloc(reserve, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
    if (guard != nullptr) {
      ESP_LOGI("mem", "Reserved %zu B internal SRAM across LVGL setup (largest=%zu B)", reserve, largest);
    } else {
      ESP_LOGW("mem", "Failed to reserve %zu B internal SRAM guard (largest=%zu B)", reserve, largest);
    }
  }
}

static inline void release_lvgl_sram_guard() {
  void *&guard = lvgl_sram_guard_ptr();
  if (guard != nullptr) {
    heap_caps_free(guard);
    guard = nullptr;
    ESP_LOGI("mem", "Released LVGL SRAM guard (largest internal=%zu B)",
             heap_caps_get_largest_free_block(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT));
  }
}

struct WifiSnapshot {
  std::string live_ssid;
  std::string target_ssid;
  std::string ip;
  int8_t rssi{esphome::wifi::WIFI_RSSI_DISCONNECTED};
};

static inline WifiSnapshot read_wifi_snapshot() {
  WifiSnapshot snap;
  if (esphome::wifi::global_wifi_component != nullptr) {
    char ssid_buf[esphome::wifi::SSID_BUFFER_SIZE] = {0};
    snap.live_ssid = esphome::wifi::global_wifi_component->wifi_ssid_to(ssid_buf);
    snap.rssi = esphome::wifi::global_wifi_component->wifi_rssi();
    const esphome::wifi::WiFiAP sta = esphome::wifi::global_wifi_component->get_sta();
    snap.target_ssid = sta.get_ssid().str();
  }
  for (const auto &ip : esphome::network::get_ip_addresses()) {
    char buf[esphome::network::IP_ADDRESS_BUFFER_SIZE];
    ip.str_to(buf);
    if (std::strcmp(buf, "0.0.0.0") != 0) {
      snap.ip = buf;
      break;
    }
  }
  return snap;
}

static inline esphome::i2c::ErrorCode stc8_write(esphome::i2c::I2CBus *bus, uint8_t cmd, const char *ctx = nullptr) {
  if (bus == nullptr) return esphome::i2c::ERROR_INVALID_ARGUMENT;
  const esphome::i2c::ErrorCode err = bus->write(0x30U, &cmd, 1U);
  if (err != esphome::i2c::ERROR_OK && ctx != nullptr) {
    ESP_LOGW("i2c", "STC8 write 0x%02X (%s) failed: code %d", cmd, ctx, static_cast<int>(err));
  }
  return err;
}

static inline void set_label(lv_obj_t *obj, const char *text, uint32_t color_hex) {
  if (obj == nullptr) return;
  if (text != nullptr) lv_label_set_text(obj, text);
  lv_obj_set_style_text_color(obj, lv_color_hex(color_hex), LV_PART_MAIN);
}

static inline void set_text_cached(lv_obj_t *obj, std::string &cache, const std::string &val) {
  if (obj != nullptr && cache != val) {
    cache = val;
    lv_label_set_text(obj, val.c_str());
  }
}

// Home Assistant sends a list attribute as Python text, for example "['heat', 'off']" or
// "[<HVACMode.HEAT: 'heat'>, <HVACMode.OFF: 'off'>]". Return the quoted words in order.
static inline std::vector<std::string> parse_ha_list(const std::string &text) {
  std::vector<std::string> out;
  size_t pos = 0;
  while ((pos = text.find('\'', pos)) != std::string::npos) {
    const size_t end = text.find('\'', pos + 1);
    if (end == std::string::npos) break;
    out.push_back(text.substr(pos + 1, end - pos - 1));
    pos = end + 1;
  }
  return out;
}

// The thermostat's eco preset and the preset that leaves it, read from its preset list.
// Both are empty when the thermostat has no eco preset.
static inline void eco_presets(const std::string &list, std::string &eco, std::string &normal) {
  eco.clear();
  normal.clear();
  const std::vector<std::string> presets = parse_ha_list(list);
  for (const std::string &p : presets) {
    if (p == "eco") eco = p;
  }
  if (eco.empty()) return;
  for (const std::string &p : presets) {
    if (p == "none") {
      normal = p;
      return;
    }
  }
  for (const std::string &p : presets) {
    if (p != eco) {
      normal = p;
      return;
    }
  }
}

// Room tile state: "OFF", or the brightness in percent while on ("ON" when the brightness is unknown)
static inline void set_room_state(lv_obj_t *lbl, bool on, int pct) {
  if (lbl == nullptr) return;
  if (!on) {
    set_label(lbl, "OFF", 0x7C8294U);
    return;
  }
  char buf[16];
  if (pct > 0) {
    snprintf(buf, sizeof(buf), "%d%%", std::min(pct, 100));
  } else {
    snprintf(buf, sizeof(buf), "ON");
  }
  set_label(lbl, buf, 0xE5C07BU);
}

// Room tile slider: the empty end while the room is off, or the brightness while on. It stays in place
// when the brightness is unknown, a finger is on it, or a dragged value waits to be sent (pending >= 0).
static inline void set_room_slider(lv_obj_t *slider, bool on, int pct, int pending) {
  if (slider == nullptr || pending >= 0 || lv_obj_has_state(slider, LV_STATE_PRESSED)) return;
  if (on && pct <= 0) return;
  const int target = on ? pct : static_cast<int>(lv_slider_get_min_value(slider));
  if (lv_slider_get_value(slider) != target) lv_slider_set_value(slider, target, LV_ANIM_OFF);
}

// Sets the text only when the label shows something else. Comparing with the label itself, not a
// per-writer cache, stays right when more than one place writes the same label.
static inline void set_text_if_changed(lv_obj_t *obj, const char *text) {
  if (obj == nullptr || text == nullptr) return;
  const char *cur = lv_label_get_text(obj);
  if (cur != nullptr && std::strcmp(cur, text) == 0) return;
  lv_label_set_text(obj, text);
}

static inline void set_color_cached(lv_obj_t *obj, uint32_t &cache, uint32_t color_hex) {
  if (obj != nullptr && cache != color_hex) {
    cache = color_hex;
    lv_obj_set_style_text_color(obj, lv_color_hex(color_hex), LV_PART_MAIN);
  }
}

static inline void set_label_cached(lv_obj_t *obj, std::string &txt_cache, uint32_t &col_cache,
                                    const std::string &text, uint32_t color_hex) {
  set_text_cached(obj, txt_cache, text);
  set_color_cached(obj, col_cache, color_hex);
}

static inline void set_marquee(lv_obj_t *obj, bool enable,
                               lv_label_long_mode_t off_mode = LV_LABEL_LONG_MODE_CLIP) {
  if (obj == nullptr) return;
  if (enable) {
    lv_label_set_long_mode(obj, LV_LABEL_LONG_MODE_SCROLL_CIRCULAR);
    lv_anim_t *a = lv_anim_get(obj, nullptr);
    if (a != nullptr) {
      a->repeat_cnt = LV_ANIM_REPEAT_INFINITE;
      a->repeat_delay = 3000U;
      a->act_time = -3000;
    }
  } else {
    lv_anim_delete(obj, nullptr);
    lv_label_set_long_mode(obj, off_mode);
  }
}

static inline void reset_album_art_ui(lv_obj_t *img, lv_obj_t *default_icon, lv_obj_t *container) {
  if (img != nullptr) lv_obj_set_hidden(img, true);
  if (default_icon != nullptr) lv_obj_set_hidden(default_icon, false);
  if (container != nullptr) {
    lv_obj_set_style_border_width(container, 1, LV_PART_MAIN);
    lv_obj_set_style_border_color(container, lv_color_hex(0xE5C07BU), LV_PART_MAIN);
    lv_obj_set_style_radius(container, 8, LV_PART_MAIN);
  }
}

static inline void set_play_icon(lv_obj_t *lbl, bool playing) {
  if (lbl != nullptr) lv_label_set_text(lbl, playing ? "\U000F03E4" : "\U000F040A");
}

// Temperature unit conversion for values from Home Assistant. The unit is a substitution
// such as "C", "F", or "°F": any text with an F means Fahrenheit.
static inline bool unit_is_fahrenheit(const char *unit) { return unit != nullptr && std::strchr(unit, 'F') != nullptr; }

static inline float to_fahrenheit(float value, const char *unit) {
  return unit_is_fahrenheit(unit) ? value : (value * 1.8f) + 32.0f;
}

static inline float to_celsius(float value, const char *unit) {
  return unit_is_fahrenheit(unit) ? (value - 32.0f) / 1.8f : value;
}

static inline float to_mph(float val, const char *unit) {
  if (unit == nullptr || std::isnan(val)) return val;
  if (std::strstr(unit, "km") != nullptr) return val / 1.60934f;
  if (std::strstr(unit, "m/s") != nullptr) return val * 2.23694f;
  return val;
}

static inline float calc_feels_like_c(float temp_c, float rh_pct, float wind_mph) {
  const float tf = (temp_c * 1.8f) + 32.0f;
  if (tf <= 50.0f && !std::isnan(wind_mph) && wind_mph >= 3.0f) {
    const float w_pow = std::pow(wind_mph, 0.16f);
    const float wc_f = 35.74f + (0.6215f * tf) - (35.75f * w_pow) + (0.4275f * tf * w_pow);
    return (wc_f - 32.0f) / 1.8f;
  }
  if (tf >= 80.0f && !std::isnan(rh_pct) && rh_pct >= 40.0f) {
    const float r = std::clamp(rh_pct, 0.0f, 100.0f);
    const float hi_f = -42.379f + (2.04901523f * tf) + (10.14333127f * r) -
                       (0.22475541f * tf * r) - (0.00683783f * tf * tf) -
                       (0.05481717f * r * r) + (0.00122874f * tf * tf * r) +
                       (0.00085282f * tf * r * r) - (0.00000199f * tf * tf * r * r);
    return (hi_f - 32.0f) / 1.8f;
  }
  if (!std::isnan(rh_pct)) {
    const float ws_ms = std::isnan(wind_mph) ? 0.0f : (wind_mph * 0.44704f);
    const float e = (std::clamp(rh_pct, 0.0f, 100.0f) / 100.0f) * 6.105f *
                    std::exp((17.27f * temp_c) / (237.7f + temp_c));
    return temp_c + (0.33f * e) - (0.70f * ws_ms) - 4.00f;
  }
  return temp_c;
}

static inline std::string format_sun_time(const std::string &iso, bool is_24hr) {
  int y = 0, mo = 0, d = 0, h = 0, mi = 0, s = 0;
  if (std::sscanf(iso.c_str(), "%d-%d-%dT%d:%d:%d", &y, &mo, &d, &h, &mi, &s) != 6) {
    return "";
  }
  y -= (mo <= 2) ? 1 : 0;
  const int era = (y >= 0 ? y : y - 399) / 400;
  const int yoe = y - (era * 400);
  const int doy = ((153 * (mo + (mo > 2 ? -3 : 9)) + 2) / 5) + d - 1;
  const int doe = (yoe * 365) + (yoe / 4) - (yoe / 100) + doy;
  const int64_t days = (static_cast<int64_t>(era) * 146097LL) + doe - 719468LL;
  const time_t epoch = static_cast<time_t>((days * 86400LL) + (h * 3600LL) + (mi * 60LL) + s);
  struct tm local_tm{};
  if (localtime_r(&epoch, &local_tm) == nullptr) return "";
  char buf[16];
  if (is_24hr) {
    std::snprintf(buf, sizeof(buf), "%02d:%02d", local_tm.tm_hour, local_tm.tm_min);
  } else {
    const int hr12 = (local_tm.tm_hour % 12 == 0) ? 12 : (local_tm.tm_hour % 12);
    const char *ampm = (local_tm.tm_hour >= 12) ? "PM" : "AM";
    std::snprintf(buf, sizeof(buf), "%d:%02d %s", hr12, local_tm.tm_min, ampm);
  }
  return std::string(buf);
}

// Below this smoothed lux the auto backlight sits at its floor, and the HUD shows [Night]
static constexpr float kNightLux = 1.5f;

static inline float lux_to_brightness(float lux) {
  constexpr float kMaxLux = 300.0f;
  constexpr float kMinBr = 0.05f;
  constexpr float kMaxBr = 1.00f;
  float target = kMinBr;
  if (!std::isnan(lux) && lux >= kNightLux) {
    const float clamped = (lux > kMaxLux) ? kMaxLux : lux;
    const float norm = log10f(1.0f + (clamped - kNightLux) / 4.0f) /
                       log10f(1.0f + (kMaxLux - kNightLux) / 4.0f);
    target = kMinBr + norm * (kMaxBr - kMinBr);
  }
  return std::clamp(target, kMinBr, kMaxBr);
}

// Corrects two TSL2591 readings that the driver cannot turn into lux. With no visible count but some
// infrared, it divides by zero and returns infinity, although the room is dark. At a full ADC count
// it returns NaN, although the light is very bright. A failed sensor sends nothing, and the timeout
// filter in power_env_sensors.yaml reports it.
static inline float clean_lux(float lux, float full, float infrared) {
  constexpr float kAdcFull = 36863.0f;      // 100 ms integration time
  constexpr float kSaturatedLux = 6000.0f;  // Upper limit at medium gain
  if (std::isinf(lux)) return 0.0f;
  if (std::isnan(lux) && (full >= kAdcFull || infrared >= kAdcFull)) return kSaturatedLux;
  return lux;
}

// HUD presence line. The occupancy sensor, the link check and the live diagnostics all write it.
static inline void set_hud_presence_label(lv_obj_t *obj, bool radar_up, bool occupied, bool close) {
  if (obj == nullptr) return;
  const char *txt = !radar_up ? "Presence: OFFLINE"
      : (!occupied ? "Presence: CLEAR" : (close ? "Presence: DETECTED CLOSE" : "Presence: DETECTED FAR"));
  const lv_color_t col = lv_color_hex((!radar_up || !occupied) ? 0xEF4444U : (close ? 0xC4B5FDU : 0x4ADE80U));
  set_text_if_changed(obj, txt);
  if (!lv_color_eq(lv_obj_get_style_text_color(obj, LV_PART_MAIN), col)) {
    lv_obj_set_style_text_color(obj, col, LV_PART_MAIN);
  }
}

// HUD ambient and backlight lines. The light sensor handler, the live diagnostics and the HUD
// refresh all write them, so the text comes from here only.
static inline void set_hud_lux_label(lv_obj_t *obj, float lux, bool fault) {
  if (fault) {
    set_text_if_changed(obj, "Ambient: --.- lx Fault");
    return;
  }
  char buf[48];
  std::snprintf(buf, sizeof(buf), "Ambient: %.1f lx", lux);
  set_text_if_changed(obj, buf);
}

static inline void set_hud_backlight_label(lv_obj_t *obj, float brightness, bool auto_mode, float lux) {
  char buf[48];
  std::snprintf(buf, sizeof(buf), "Backlight: %.0f%% %s%s", brightness * 100.0f,
                auto_mode ? "Auto" : "Manual", (lux < kNightLux) ? " Night" : "");
  set_text_if_changed(obj, buf);
}

// HUD free-memory lines, written when the HUD opens and by the live diagnostics
static inline void set_hud_memory_labels(lv_obj_t *heap_obj, lv_obj_t *psram_obj) {
  char buf[32];
  std::snprintf(buf, sizeof(buf), "Heap Free: %.1f KB",
                static_cast<float>(heap_caps_get_free_size(MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT)) / 1024.0f);
  set_text_if_changed(heap_obj, buf);
  std::snprintf(buf, sizeof(buf), "PSRAM Free: %.2f MB",
                static_cast<float>(heap_caps_get_free_size(MALLOC_CAP_SPIRAM)) / (1024.0f * 1024.0f));
  set_text_if_changed(psram_obj, buf);
}

// HUD Home Assistant link line. Each text has one color, so the color only changes with the text.
static inline void set_hud_ha_link_label(lv_obj_t *obj, bool connected) {
  if (obj == nullptr) return;
  const char *text = connected ? "HA Link: CONNECTED" : "HA Link: DISCONNECTED";
  const char *cur = lv_label_get_text(obj);
  if (cur != nullptr && std::strcmp(cur, text) == 0) return;
  set_label(obj, text, connected ? 0x4ADE80U : 0xEF4444U);
}

static inline std::string sanitize_line(const std::string &in) {
  std::string clean;
  clean.reserve(in.size());
  for (const char c : in) {
    const unsigned char uc = static_cast<unsigned char>(c);
    clean += (c == '\n' || c == '\r' || uc == 0x7FU || (uc < 32U && c != '\t')) ? ' ' : c;
  }
  return clean;
}

// Lowercases ASCII and turns curly apostrophes (U+2019) into ' so "can’t" matches "can't"
static inline std::string fold_reply(const std::string &in) {
  std::string out;
  out.reserve(in.size());
  for (size_t i = 0; i < in.size(); ++i) {
    if (in.compare(i, 3, "\xE2\x80\x99") == 0) {
      out += '\'';
      i += 2;
      continue;
    }
    out += static_cast<char>(std::tolower(static_cast<unsigned char>(in[i])));
  }
  return out;
}

// True when phrase appears as whole words, so "error" does not match inside "terror"
static inline bool has_phrase(const std::string &text, const char *phrase) {
  const size_t len = std::strlen(phrase);
  if (len == 0U) return false;
  for (size_t pos = text.find(phrase); pos != std::string::npos; pos = text.find(phrase, pos + 1U)) {
    const size_t end = pos + len;
    const bool starts_word = pos == 0U || !std::isalnum(static_cast<unsigned char>(text[pos - 1U]));
    const bool ends_word = end >= text.size() || !std::isalnum(static_cast<unsigned char>(text[end]));
    if (starts_word && ends_word) return true;
  }
  return false;
}

// Replaces every copy of name in text with spaces; names under 3 characters are left alone
static inline void blank_name(std::string &text, const std::string &name) {
  if (name.size() < 3U) return;
  for (size_t pos = text.find(name); pos != std::string::npos; pos = text.find(name, pos + name.size())) {
    text.replace(pos, name.size(), name.size(), ' ');
  }
}

static inline std::string wifi_disc_text(int reason, unsigned long count) {
  struct DiscEntry {
    int code;
    const char *label;
  };
  static constexpr DiscEntry kDiscLabels[] = {
      {2, "Auth Exp"},   {14, "MIC Fail"}, {15, "4-Way TO"},  {16, "GrpKey TO"},
      {17, "IE Diff"},   {23, "802.1X"},   {24, "Cipher Rej"},{200, "Beacon"},
      {201, "No AP"},    {202, "Auth"},    {203, "Assoc"},    {204, "EAP TO"},
      {205, "Conn"},     {208, "HS TO"},   {210, "Sec"},      {211, "Assoc Exp"},
  };
  for (const auto &entry : kDiscLabels) {
    if (entry.code == reason) {
      return esphome::str_sprintf("Err: %s #%d x%lu", entry.label, reason, count);
    }
  }
  return esphome::str_sprintf("Err: WiFi #%d x%lu", reason, count);
}

static inline bool is_media_busy(esphome::media_player::MediaPlayerState st) {
  return st == esphome::media_player::MEDIA_PLAYER_STATE_PLAYING ||
         st == esphome::media_player::MEDIA_PLAYER_STATE_ANNOUNCING;
}

// The one secondary button style: dark fill and a grey border, or lavender fill and border when active.
// Skips the style writes when the button already shows the requested state.
static inline void style_secondary_button(lv_obj_t *btn, bool active) {
  if (btn == nullptr) return;
  const lv_color_t bg = lv_color_hex(active ? 0x8E7CC3U : 0x1E1F24U);
  if (lv_color_eq(lv_obj_get_style_bg_color(btn, LV_PART_MAIN), bg) &&
      lv_obj_get_style_border_width(btn, LV_PART_MAIN) == 2) {
    return;
  }
  lv_obj_set_style_bg_color(btn, bg, LV_PART_MAIN);
  lv_obj_set_style_border_color(btn, lv_color_hex(active ? 0x8E7CC3U : 0x7C8294U), LV_PART_MAIN);
  lv_obj_set_style_border_width(btn, 2, LV_PART_MAIN);
  lv_obj_set_style_border_opa(btn, LV_OPA_100, LV_PART_MAIN);
}

static inline void style_toggle_pair(lv_obj_t *active, lv_obj_t *inactive) {
  style_secondary_button(active, true);
  style_secondary_button(inactive, false);
}

// A light tile's border turns lavender while its room is on
static inline void style_room_tile(lv_obj_t *tile, bool on) {
  if (tile == nullptr) return;
  const lv_color_t col = lv_color_hex(on ? 0x8E7CC3U : 0xFFFFFFU);
  if (lv_color_eq(lv_obj_get_style_border_color(tile, LV_PART_MAIN), col)) return;
  lv_obj_set_style_border_color(tile, col, LV_PART_MAIN);
  lv_obj_set_style_border_opa(tile, on ? LV_OPA_100 : LV_OPA_60, LV_PART_MAIN);
}

static inline bool set_checked(lv_obj_t *obj, bool checked) {
  if (obj == nullptr || lv_obj_has_state(obj, LV_STATE_CHECKED) == checked) return false;
  if (checked) lv_obj_add_state(obj, LV_STATE_CHECKED);
  else lv_obj_remove_state(obj, LV_STATE_CHECKED);
  return true;
}

static inline void set_i2s_pull(gpio_pull_mode_t mode) {
  gpio_set_pull_mode(GPIO_NUM_4, mode);
  gpio_set_pull_mode(GPIO_NUM_5, mode);
  gpio_set_pull_mode(GPIO_NUM_6, mode);
}

static inline void media_playback_flags(esphome::media_player::MediaPlayerState local_st, const std::string &ha_st,
                                        bool &is_playing, bool &is_paused) {
  is_paused = (local_st == esphome::media_player::MEDIA_PLAYER_STATE_PAUSED) || (ha_st == "paused");
  is_playing = !is_paused && ((local_st == esphome::media_player::MEDIA_PLAYER_STATE_PLAYING) || (ha_st == "playing"));
}

static inline void set_hud_voice_mode_label(lv_obj_t *obj, const std::string &mode) {
  if (mode == "Chimes Only (Silent TTS)") {
    set_label(obj, "Voice Response: Chimes Only", 0x988EB2U);
  } else if (mode == "Always Speak (Full TTS)") {
    set_label(obj, "Voice Response: Always Speak", 0x4ADE80U);
  } else {
    set_label(obj, "Voice Response: Smart", 0xC4B5FDU);
  }
}

static inline void set_hud_wake_label(lv_obj_t *obj, bool enabled, float cutoff) {
  if (!enabled) {
    set_label(obj, "Wake Word: Muted", 0x988EB2U);
    return;
  }
  char buf[40];
  std::snprintf(buf, sizeof(buf), "Wake Word: Okay Nabu %.2f", cutoff);
  set_label(obj, buf, 0xEDE9F8U);
}

static inline bool parse_ha_rgb(const std::string &text, uint32_t &out_hex) {
  if (text.empty() || text == "None" || text == "unknown" || text == "unavailable") return false;
  int r = 0, g = 0, b = 0;
  if (std::sscanf(text.c_str(), " ( %d , %d , %d )", &r, &g, &b) != 3 &&
      std::sscanf(text.c_str(), " [ %d , %d , %d ]", &r, &g, &b) != 3) {
    return false;
  }
  const uint32_t ur = static_cast<uint32_t>(std::clamp(r, 0, 255));
  const uint32_t ug = static_cast<uint32_t>(std::clamp(g, 0, 255));
  const uint32_t ub = static_cast<uint32_t>(std::clamp(b, 0, 255));
  out_hex = (ur << 16) | (ug << 8) | ub;
  return true;
}

static inline int kelvin_to_warmth(float kelvin) {
  return std::clamp(static_cast<int>(roundf((kelvin - 2200.0f) / 48.0f)), 0, 100);
}

static inline void style_room_color_swatch(lv_obj_t *btn, lv_obj_t *icon, lv_obj_t *slider,
                                           bool on, bool has_rgb, uint32_t rgb) {
  if (on) {
    const uint32_t accent = has_rgb ? rgb : 0x8E7CC3U;
    if (icon != nullptr) lv_obj_set_style_text_color(icon, lv_color_hex(has_rgb ? rgb : 0xFFFFFFU), LV_PART_MAIN);
    if (btn != nullptr) {
      lv_obj_set_style_border_color(btn, lv_color_hex(accent), LV_PART_MAIN);
      lv_obj_set_style_border_opa(btn, LV_OPA_100, LV_PART_MAIN);
    }
    if (slider != nullptr) lv_obj_set_style_bg_color(slider, lv_color_hex(accent), LV_PART_INDICATOR);
  } else {
    if (icon != nullptr) lv_obj_set_style_text_color(icon, lv_color_hex(0x7C8294U), LV_PART_MAIN);
    if (btn != nullptr) {
      lv_obj_set_style_border_color(btn, lv_color_hex(0x7C8294U), LV_PART_MAIN);
      lv_obj_set_style_border_opa(btn, LV_OPA_100, LV_PART_MAIN);
    }
    if (slider != nullptr) lv_obj_set_style_bg_color(slider, lv_color_hex(0x52576AU), LV_PART_INDICATOR);
  }
}

static inline void highlight_color_presets(lv_obj_t *const btns[7], bool on, bool has_rgb, uint32_t rgb) {
  static constexpr uint32_t kPresets[7] = {
    0xFFE600U, 0xFF1E1EU, 0xFF69B4U, 0xA020F0U, 0x0096FFU, 0x00E664U, 0xFFFFFFU
  };
  int best_idx = -1;
  if (on && has_rgb) {
    const int r = static_cast<int>((rgb >> 16) & 0xFFU);
    const int g = static_cast<int>((rgb >> 8) & 0xFFU);
    const int b = static_cast<int>(rgb & 0xFFU);
    int best_diff = 61;
    for (int i = 0; i < 7; ++i) {
      const int pr = static_cast<int>((kPresets[i] >> 16) & 0xFFU);
      const int pg = static_cast<int>((kPresets[i] >> 8) & 0xFFU);
      const int pb = static_cast<int>(kPresets[i] & 0xFFU);
      const int diff = std::abs(r - pr) + std::abs(g - pg) + std::abs(b - pb);
      if (diff < best_diff) {
        best_diff = diff;
        best_idx = i;
      }
    }
  }
  for (int i = 0; i < 7; ++i) {
    if (btns[i] == nullptr) continue;
    const bool active = (i == best_idx);
    lv_obj_set_style_border_width(btns[i], active ? 4 : 2, LV_PART_MAIN);
    lv_obj_set_style_border_color(btns[i], lv_color_hex(active ? 0xFFFFFFU : 0x52576AU), LV_PART_MAIN);
    lv_obj_set_style_border_opa(btns[i], active ? LV_OPA_100 : LV_OPA_80, LV_PART_MAIN);
  }
}

}  // namespace argus

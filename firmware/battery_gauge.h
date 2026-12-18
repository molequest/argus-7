// SPDX-License-Identifier: GPL-3.0-or-later
// Battery estimator. The board has no USB sense line to the ESP32, so the cell voltage is the only
// input. Plain C++ with no ESPHome headers, so tests/battery_gauge_test.cpp runs it on a computer.
#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>

namespace argus {

class BatteryGauge {
 public:
  bool plugged() const { return plugged_; }
  int percent() const { return shown_; }
  float smoothed_percent() const { return pct_; }

  void reset() { *this = BatteryGauge(); }

  // Audio load pulls the cell down for an unknown time. Keep the step baseline, drop the trend.
  void pause_for_audio() { trend_count_ = 0; recent_count_ = 0; revert_until_ms_ = 0; }

  // Feed one reading per second. `backlight` is 0 to 1. `blanked` marks readings near a load change.
  // `was_plugged` is the state before a restart. Returns true when the state or percentage changed.
  bool update(uint32_t now_ms, float v, float backlight, bool blanked, bool was_plugged) {
    if (!started_) {
      started_ = true;
      plugged_ = v >= kBootPluggedV || was_plugged;
      base_v_ = v;
      base_bl_ = backlight;
      ocv_ = open_circuit(v, backlight);
      pct_ = to_percent(ocv_, v);
      shown_ = static_cast<int>(std::lround(pct_));
      return true;
    }
    if (blanked) {
      // Hold the baseline, so a cable change during a load change still shows afterwards
      recent_count_ = 0;
      return false;
    }

    const bool before = plugged_;
    const int before_pct = shown_;
    detect_step_(now_ms, v, backlight);
    track_trend_(now_ms, v, backlight);

    const float target = open_circuit(v, backlight);
    // Keep the estimate continuous when the cable changes, then let the difference fade out
    if (before != plugged_) bias_ = ocv_ - target;
    bias_ *= kBiasKeep;
    ocv_ += 0.08f * ((target + bias_) - ocv_);
    pct_ = to_percent(ocv_, v);
    step_shown_(now_ms);
    return before != plugged_ || before_pct != shown_;
  }

 private:
  static constexpr float kBootPluggedV = 4.05f;
  static constexpr float kFloatV = 4.10f;       // charger float voltage as read by this ADC
  static constexpr float kStepV = 0.030f;       // smallest cable step seen is 0.040 V
  static constexpr float kBacklightV = 0.055f;  // cell sag from full backlight, on battery
  static constexpr float kBiasKeep = 0.9985f;   // per second, about 11 minutes to fade
  static constexpr uint32_t kRevertMs = 45000U;
  static constexpr uint32_t kOppositeMs = 600000U;
  static constexpr int kRecent = 4;
  static constexpr int kTrend = 21;  // minute averages, so 20 minutes

  float open_circuit(float v, float backlight) const {
    if (!plugged_) return v + 0.030f + kBacklightV * backlight;
    const float taper = v > 4.05f ? std::clamp((4.15f - v) / 0.10f, 0.0f, 1.0f) : 1.0f;
    return v - 0.045f * taper * charge_rate_;
  }

  float to_percent(float ocv, float v) const {
    if (plugged_ && v >= kFloatV) return 100.0f;
    constexpr int n = 12;
    constexpr float volts[n] = {3.30f, 3.50f, 3.60f, 3.67f, 3.72f, 3.76f,
                                3.81f, 3.87f, 3.93f, 4.00f, 4.07f, 4.13f};
    constexpr float pct[n] = {0.0f, 5.0f, 10.0f, 20.0f, 30.0f, 40.0f,
                              50.0f, 60.0f, 70.0f, 80.0f, 90.0f, 100.0f};
    if (ocv <= volts[0]) return 0.0f;
    for (int i = 0; i < n - 1; ++i) {
      if (ocv <= volts[i + 1]) {
        return pct[i] + (ocv - volts[i]) / (volts[i + 1] - volts[i]) * (pct[i + 1] - pct[i]);
      }
    }
    return 100.0f;
  }

  void set_plugged_(bool plugged) {
    plugged_ = plugged;
    charge_rate_ = 1.0f;
    trend_count_ = 0;
    minute_n_ = 0;
    opposite_since_ms_ = 0;
  }

  // Compare the mean of the last four readings with a slow baseline
  void detect_step_(uint32_t now_ms, float v, float backlight) {
    recent_[recent_pos_] = v;
    recent_pos_ = (recent_pos_ + 1) % kRecent;
    if (recent_count_ < kRecent && ++recent_count_ < kRecent) return;
    float mean = 0.0f;
    for (float r : recent_) mean += r / kRecent;

    const float step = mean - base_v_;
    const float load = kBacklightV * (backlight - base_bl_);  // more light, lower voltage
    if (revert_until_ms_ != 0U) {
      if (static_cast<int32_t>(now_ms - revert_until_ms_) >= 0) {
        revert_until_ms_ = 0U;
      } else if (std::fabs(mean - revert_v_) < 0.010f && std::fabs(backlight - base_bl_) < 0.02f) {
        // The voltage went back, so a short load caused the step and not the cable
        set_plugged_(!plugged_);
        revert_until_ms_ = 0U;
        base_v_ = mean;
        return;
      }
    }
    const bool unplug = plugged_ && step <= -(kStepV + std::max(load, 0.0f));
    const bool plug = !plugged_ && step >= kStepV + std::max(-load, 0.0f);
    if (unplug || plug) {
      revert_v_ = base_v_;
      revert_until_ms_ = now_ms + kRevertMs;
      set_plugged_(plug);
      base_v_ = mean;
      base_bl_ = backlight;
      return;
    }
    base_v_ += 0.05f * step;
    base_bl_ += 0.05f * (backlight - base_bl_);
  }

  // Slow check for a cable change that made no clear step, and for the charge rate
  void track_trend_(uint32_t now_ms, float v, float backlight) {
    if (minute_n_ == 0) {
      minute_start_ms_ = now_ms;
      minute_v_ = minute_bl_ = 0.0f;
    }
    minute_v_ += v;
    minute_bl_ += backlight;
    ++minute_n_;
    if (now_ms - minute_start_ms_ < 60000U) return;
    if (trend_count_ == kTrend) {
      std::copy(trend_v_ + 1, trend_v_ + kTrend, trend_v_);
      std::copy(trend_bl_ + 1, trend_bl_ + kTrend, trend_bl_);
      --trend_count_;
    }
    trend_v_[trend_count_] = minute_v_ / minute_n_;
    trend_bl_[trend_count_] = minute_bl_ / minute_n_;
    ++trend_count_;
    minute_n_ = 0;

    const int last = trend_count_ - 1;
    if (plugged_ && last >= 10) {
      // A fast charge rises 0.015 V or more in 10 minutes. A full or idle cell does not rise.
      charge_rate_ = std::clamp((trend_v_[last] - trend_v_[last - 10]) / 0.015f, 0.0f, 1.0f);
    }
    if (trend_count_ < kTrend) return;
    const float raw = trend_v_[last] - trend_v_[0];
    const float level = raw + kBacklightV * (trend_bl_[last] - trend_bl_[0]);
    // A full cell settles by about 0.02 V after the charger stops
    const float fall = trend_v_[0] > 4.09f ? 0.040f : 0.022f;
    if (plugged_ && std::max(raw, level) <= -fall) {
      set_plugged_(false);
    } else if (!plugged_ && std::min(raw, level) >= -0.004f) {
      // On battery even an idle panel falls about 0.025 V in this time
      set_plugged_(true);
    }
  }

  // Charging only counts up and battery only counts down, unless the estimate disagrees for long
  void step_shown_(uint32_t now_ms) {
    const float diff = pct_ - static_cast<float>(shown_);
    const bool forward = plugged_ ? diff >= 0.8f : diff <= -0.8f;
    if (forward) {
      opposite_since_ms_ = 0U;
      shown_ += plugged_ ? 1 : -1;
    } else if (std::fabs(diff) >= 6.0f) {
      if (opposite_since_ms_ == 0U) opposite_since_ms_ = now_ms | 1U;
      else if (now_ms - opposite_since_ms_ >= kOppositeMs) shown_ += diff > 0.0f ? 1 : -1;
    } else {
      opposite_since_ms_ = 0U;
    }
    shown_ = std::clamp(shown_, 0, 100);
  }

  bool started_{false}, plugged_{false};
  float base_v_{0.0f}, base_bl_{0.0f}, recent_[kRecent]{};
  int recent_pos_{0}, recent_count_{0};
  float revert_v_{0.0f};
  uint32_t revert_until_ms_{0U}, opposite_since_ms_{0U}, minute_start_ms_{0U};
  float minute_v_{0.0f}, minute_bl_{0.0f}, trend_v_[kTrend]{}, trend_bl_[kTrend]{};
  int minute_n_{0}, trend_count_{0};
  float charge_rate_{1.0f}, ocv_{0.0f}, bias_{0.0f}, pct_{100.0f};
  int shown_{100};
};

}  // namespace argus

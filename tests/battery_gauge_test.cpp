// SPDX-License-Identifier: GPL-3.0-or-later
// Voltages follow Home Assistant history of a CrowPanel 7.0 (2026-12-14 to 2026-12-18).
// g++ -std=c++20 -Wall -Wextra -Werror tests/battery_gauge_test.cpp -o /tmp/bg && /tmp/bg
#include "../firmware/battery_gauge.h"

#include <cstdio>
#include <random>

static int failures = 0;
static void check(bool ok, const char *what, int seed) {
  if (!ok) { ++failures; std::printf("FAIL seed %d: %s\n", seed, what); }
}

struct Sim {
  argus::BatteryGauge g;
  std::mt19937 rng;
  float sigma;
  uint32_t t{1000U};
  float bl{0.4f};
  int flips{0};
  uint32_t flip_ms{0U};
  int lo{100}, hi{0};
  Sim(int seed, float s) : rng(seed), sigma(s) {}
  void mark() { flips = 0; lo = 100; hi = 0; }
  // Move from `a` to `b` volts over `sec` seconds
  void run(float a, float b, int sec, bool blank = false, bool was = false) {
    std::normal_distribution<float> n(0.0f, sigma);
    for (int i = 0; i < sec; ++i, t += 1000U) {
      const bool p = g.plugged();
      g.update(t, a + (b - a) * i / sec + n(rng), bl, blank, was);
      if (t > 1000U && p != g.plugged()) { ++flips; flip_ms = t; }
      lo = std::min(lo, g.percent());
      hi = std::max(hi, g.percent());
    }
  }
};

int main() {
  for (int seed = 1; seed <= 40; ++seed) {
    for (float sigma : {0.003f, 0.008f}) {
      {  // Weak supply: hours near 4.05-4.07 V, then unplugged
        Sim s(seed, sigma);
        s.run(4.050f, 4.070f, 12 * 3600, false, true);
        check(s.flips == 0 && s.g.plugged(), "holds USB on a 4.07 V plateau", seed);
        check(s.g.percent() >= 88, "plateau is not capped at 86%", seed);
        const int at_unplug = s.g.percent();
        const uint32_t t0 = s.t;
        s.mark();
        s.run(4.030f, 4.008f, 60);
        check(!s.g.plugged() && s.flip_ms - t0 <= 8000U, "unplug shows within 8 s", seed);
        s.run(4.008f, 3.986f, 120); s.run(3.986f, 3.940f, 600); s.run(3.940f, 3.862f, 2800);
        check(s.flips == 1, "one change for one unplug", seed);
        check(s.hi <= at_unplug, "no rise after unplug", seed);
        check(s.g.percent() < 75 && s.g.percent() > 50, "percentage follows the cell down", seed);
        const uint32_t t1 = s.t;
        const int at_plug = s.g.percent();
        s.mark();
        s.run(3.950f, 3.980f, 60);
        check(s.g.plugged() && s.flip_ms - t1 <= 8000U, "plug shows within 8 s", seed);
        check(s.lo >= at_plug, "no drop after plug", seed);
        s.run(3.980f, 4.104f, 2400); s.run(4.125f, 4.137f, 1800);
        check(s.flips == 1 && s.g.percent() == 100, "charges to 100%", seed);
        s.mark();
        s.run(4.137f, 4.107f, 1500); s.run(4.107f, 4.104f, 7200);
        check(s.flips == 0 && s.lo == 100, "stays at 100% after the charger stops", seed);
      }
      {  // Full cell: unplug steps from 4.138 to 4.085 V
        Sim s(seed, sigma);
        s.run(4.138f, 4.138f, 600);
        const uint32_t t0 = s.t;
        s.run(4.085f, 4.056f, 60); s.run(4.056f, 4.010f, 400);
        check(s.flips == 1 && s.flip_ms - t0 <= 8000U, "full cell unplug within 8 s", seed);
      }
      {  // The cable is pulled as the screen wakes
        Sim s(seed, sigma);
        s.bl = 0.05f;
        s.run(4.070f, 4.070f, 600);
        s.bl = 0.4f;
        s.run(4.010f, 4.009f, 4, true);
        s.run(4.008f, 3.990f, 120);
        check(!s.g.plugged() && s.flips == 1, "unplug during a backlight change", seed);
      }
      {  // Backlight changes on battery are not a cable change
        Sim s(seed, sigma);
        s.bl = 1.0f;
        s.run(3.800f, 3.795f, 600);
        s.bl = 0.05f;
        s.run(3.847f, 3.847f, 4, true); s.run(3.847f, 3.840f, 600);
        s.bl = 1.0f;
        s.run(3.788f, 3.788f, 4, true); s.run(3.788f, 3.780f, 600);
        check(s.flips == 0 && !s.g.plugged(), "backlight steps on battery", seed);
      }
      {  // A 10 s load while plugged in corrects itself
        Sim s(seed, sigma);
        s.run(4.070f, 4.070f, 600);
        s.run(4.030f, 4.030f, 10);
        s.run(4.070f, 4.070f, 60);
        check(s.g.plugged(), "short load dip returns to USB", seed);
      }
      {  // Restart with a wrong remembered state corrects itself
        Sim s(seed, sigma);
        s.run(3.850f, 3.800f, 2400, false, true);
        check(!s.g.plugged(), "wrong remembered USB state is corrected", seed);
      }
      {  // Plugged in, but remembered as on battery
        Sim s(seed, sigma);
        s.run(4.030f, 4.031f, 2400);
        check(s.g.plugged(), "flat voltage means USB", seed);
      }
      {  // Restart while charging below 4.05 V keeps the USB state
        Sim s(seed, sigma);
        s.run(3.950f, 4.000f, 1800, false, true);
        check(s.g.plugged() && s.flips == 0, "remembered USB state is kept", seed);
      }
    }
  }
  std::printf("%s (%d failures)\n", failures ? "FAIL" : "BATTERY_GAUGE_OK", failures);
  return failures ? 1 : 0;
}

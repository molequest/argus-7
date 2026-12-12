#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Calculates electrical power limits and filter cutoffs for the NS4168 amplifier and speaker."""

from __future__ import annotations

import argparse
import math
import sys
from typing import Dict


def calculate_acoustic_parameters(
    rail_voltage: float,
    load_impedance_ohms: float,
    speaker_power_rating_w: float,
    rds_on_drop_v: float = 0.25,
    resonant_freq_hz: float = 450.0,
) -> Dict[str, float]:
    """Calculate max voltage swing, RMS power, and recommended HPF cutoff."""
    v_peak_max = rail_voltage - (2.0 * rds_on_drop_v)
    p_max_unclipped_w = (v_peak_max ** 2) / (2.0 * load_impedance_ohms)
    power_utilization_ratio = p_max_unclipped_w / speaker_power_rating_w

    # Cap linear volume clamp at 80% and enforce 3 dB (-50% power) headroom against thermal limit
    thermal_scale = min(1.0, speaker_power_rating_w / p_max_unclipped_w) if p_max_unclipped_w > 0.0 else 0.0
    recommended_volume_clamp_pct = min(80.0, math.sqrt(thermal_scale * 0.5) * 100.0)
    recommended_hpf_hz = resonant_freq_hz * 0.67

    return {
        "rail_voltage_v": rail_voltage,
        "load_impedance_ohms": load_impedance_ohms,
        "v_peak_max_v": round(v_peak_max, 3),
        "p_max_unclipped_w": round(p_max_unclipped_w, 3),
        "speaker_power_rating_w": speaker_power_rating_w,
        "power_utilization_ratio": round(power_utilization_ratio, 3),
        "recommended_volume_clamp_pct": round(recommended_volume_clamp_pct, 1),
        "resonant_freq_hz": resonant_freq_hz,
        "recommended_hpf_hz": round(recommended_hpf_hz, 1),
    }


def parse_arguments() -> argparse.Namespace:
    """Parse command line arguments for the acoustic calculator."""
    parser = argparse.ArgumentParser(description="CQRobot 3W 8Ω Enclosed Cavity & NS4168 Class-D Power Calculator")
    parser.add_argument("--voltage", type=float, default=5.0, help="Amplifier power rail voltage in Volts (default: 5.0V).")
    parser.add_argument("--impedance", type=float, default=8.0, help="Speaker nominal load impedance in Ohms (default: 8.0Ω).")
    parser.add_argument("--power-rating", type=float, default=3.0, help="Speaker manufacturer continuous power rating in Watts (default: 3.0W).")
    parser.add_argument("--resonance", type=float, default=450.0, help="Enclosed cavity resonant frequency F0 in Hz (default: 450.0Hz).")
    return parser.parse_args()


def main() -> int:
    """Main calculation and reporting workflow."""
    args = parse_arguments()
    results = calculate_acoustic_parameters(
        rail_voltage=args.voltage,
        load_impedance_ohms=args.impedance,
        speaker_power_rating_w=args.power_rating,
        resonant_freq_hz=args.resonance,
    )

    print("CQRobot 3W 8-Ohm and NS4168 acoustic analysis")
    print(f"Supply Rail Voltage:           {results['rail_voltage_v']} V")
    print(f"Load Nominal Impedance:        {results['load_impedance_ohms']} Ohms")
    print(f"Max Peak Output Swing:         {results['v_peak_max_v']} V (Peak)")
    print(f"Max Unclipped RMS Power:       {results['p_max_unclipped_w']} Watts RMS")
    print(f"Transducer Rated Power:        {results['speaker_power_rating_w']} Watts")
    print(f"Cavity Resonance (F0):         {results['resonant_freq_hz']} Hz")
    print(f"Recommended High-Pass Cutoff:  >= {results['recommended_hpf_hz']} Hz (Butterworth 12dB/oct)")
    print(f"Recommended Max Volume Ceiling: {results['recommended_volume_clamp_pct']}% (Prevents Rail Saturation)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pre-flight check utility to validate ESPHome YAML syntax, hardware invariants, and reachability."""

from __future__ import annotations

import argparse
import hashlib
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import List, Optional, Tuple

GATE3_REQUIRED: Tuple[str, ...] = (
    "frequency: 14MHz",
    "pclk_inverted: true",
    "buffer_size: 25%",
    "226U",
    "power_save_mode: none",
)
GATE3_FORBIDDEN: Tuple[str, ...] = (
    "CONFIG_LCD_RGB_RESTART_IN_VSYNC",
    "CONFIG_LCD_RGB_ISR_IRAM_SAFE",
)
SRAM_GUARD_REQUIRED: Tuple[str, ...] = (
    "acquire_lvgl_sram_guard",
    "release_lvgl_sram_guard",
)
UNSAFE_STRINGREF_PATTERN: str = ".get_sta().get_ssid().c_str()"
CANVAS_BASELINE_SHA256: str = "6b53f531d7037d58624e08e2e62b2544d0459bd2c7fd65c41fb47b219958457b"


class PreFlightValidator:
    """Validates firmware syntax, Gate 3/5 invariants, and device network reachability."""

    def __init__(
        self,
        config_path: Path,
        target_host: str,
        timeout_seconds: float = 2.0,
        offline: bool = False,
        fallback_host: str = "10.10.0.2",
    ) -> None:
        """Initialize target device settings and configuration path."""
        resolved_config = config_path.resolve()
        if not resolved_config.exists():
            repo_root = Path(__file__).resolve().parent.parent
            fallback_path = repo_root / "firmware" / "argus-7.yaml"
            if fallback_path.exists():
                resolved_config = fallback_path

        self.config_path: Path = resolved_config
        self.target_host: str = target_host
        self.fallback_host: str = fallback_host
        self.timeout_seconds: float = timeout_seconds
        self.offline: bool = offline

    def check_invariants(self) -> Tuple[bool, List[str]]:
        """Check Gate 3 hardware invariants and Gate 5 canvas.yaml SHA-256 baseline."""
        errors: List[str] = []
        if not self.config_path.exists():
            return False, [f"Config missing: {self.config_path}"]

        if self.config_path.name == "argus-7.yaml":
            content = self.config_path.read_text(encoding="utf-8")
            for pat in GATE3_REQUIRED:
                if pat not in content:
                    errors.append(f"Gate 3 missing required pattern: {pat}")
            for bad in GATE3_FORBIDDEN:
                if bad in content:
                    errors.append(f"Gate 3 forbidden pattern present: {bad}")
            for pat in SRAM_GUARD_REQUIRED:
                if pat not in content:
                    errors.append(f"Missing LVGL SRAM guard call: {pat}")

        scan_files: List[Path] = [self.config_path]
        packages_dir = self.config_path.parent / "packages"
        if packages_dir.is_dir():
            scan_files.extend(sorted(packages_dir.glob("*.yaml")))
        bridge_path = self.config_path.parent.parent / "UI" / "bridge.yaml"
        if bridge_path.exists():
            scan_files.append(bridge_path)
        for path in scan_files:
            if UNSAFE_STRINGREF_PATTERN in path.read_text(encoding="utf-8"):
                errors.append(f"Unsafe temporary StringRef c_str() in {path.name}")

        canvas_path = self.config_path.parent.parent / "UI" / "canvas.yaml"
        if canvas_path.exists():
            digest = hashlib.sha256(canvas_path.read_bytes()).hexdigest()
            if digest != CANVAS_BASELINE_SHA256:
                errors.append(f"Gate 5 canvas.yaml SHA-256 mismatch: {digest}")
        else:
            errors.append(f"Gate 5 canvas.yaml not found at {canvas_path}")

        return (not errors), errors

    def validate_yaml_syntax(self) -> Tuple[bool, str]:
        """Run offline AST syntax and schema check using ESPHome."""
        if not self.config_path.exists():
            return False, f"Configuration file not found at path: {self.config_path}"

        print(f"[*] Validating YAML schema for {self.config_path.name}...")
        if shutil.which("esphome") is not None:
            cmd: List[str] = ["esphome", "config", str(self.config_path)]
        else:
            repo_root = self.config_path.parent.parent
            cmd = [
                "docker", "run", "--rm", "-v", f"{repo_root}:/config",
                "ghcr.io/esphome/esphome:stable", "config", f"/config/firmware/{self.config_path.name}",
            ]

        try:
            result = subprocess.run(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=600.0,
                check=False,
            )
            if result.returncode == 0:
                return True, "Configuration AST schema is valid!"
            return False, f"Validation failed with code {result.returncode}:\n{result.stdout}"
        except Exception as exc:  # pylint: disable=broad-except
            return False, f"Execution exception during YAML validation: {exc}"

    def check_icmp_reachability(self, host: Optional[str] = None) -> bool:
        """Test if a host responds to ICMP ping without consuming TCP :6053 sockets."""
        probe_host = host if host is not None else self.target_host
        print(f"[*] Probing ICMP reachability on {probe_host}...")
        wait_s = str(max(1, int(round(self.timeout_seconds))))
        try:
            res = subprocess.run(
                ["ping", "-c", "1", "-W", wait_s, probe_host],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=self.timeout_seconds + 2.0,
                check=False,
            )
            if res.returncode == 0:
                print(f"    [+] Host {probe_host} responded to ICMP echo.")
                return True
            print(f"    [-] Host {probe_host} did not respond to ICMP echo.")
            return False
        except (OSError, subprocess.SubprocessError) as exc:
            print(f"    [-] ICMP check failed for {probe_host}: {exc}")
            return False

    def check_network_port(self, port: int, service_name: str, host: Optional[str] = None) -> bool:
        """Test if a TCP port on a host is open."""
        probe_host = host if host is not None else self.target_host
        print(f"[*] Probing {service_name} on {probe_host}:{port}...")
        try:
            with socket.create_connection((probe_host, port), timeout=self.timeout_seconds):
                print(f"    [+] Port {port} ({service_name}) is OPEN and receptive.")
                return True
        except (socket.timeout, ConnectionRefusedError, OSError) as exc:
            print(f"    [-] Port {port} ({service_name}) is UNREACHABLE: {exc}")
            return False

    def run_full_sweep(self) -> bool:
        """Run YAML validation, invariant checks, and optional network port checks."""
        print("Argus-7 pre-flight validation")

        inv_ok, inv_errors = self.check_invariants()
        if not inv_ok:
            for err in inv_errors:
                print(f"[!] FAILED: {err}")
            return False
        print("[+] PASSED: Hardware and canvas invariants verified.")

        valid_yaml, message = self.validate_yaml_syntax()
        if not valid_yaml:
            print(f"[!] FAILED: YAML Schema Validation\n{message}")
            return False
        print(f"[+] PASSED: {message}")

        if self.offline:
            print("[+] PRE-FLIGHT CHECK STATUS: CONFIGURATION VALID (OFFLINE MODE).")
            return True

        active_host = self.target_host
        icmp_ready = self.check_icmp_reachability(active_host)
        via_wireguard = False
        if not icmp_ready and self.fallback_host and self.fallback_host != self.target_host:
            if self.check_icmp_reachability(self.fallback_host):
                active_host = self.fallback_host
                icmp_ready = True
                via_wireguard = True

        if not icmp_ready:
            print("[!] PRE-FLIGHT CHECK STATUS: DEVICE OFFLINE. VERIFY POWER OR RECOVER VIA USB-C.")
            return False

        if self.check_network_port(3232, "Safe OTA Receiver", host=active_host):
            route_note = " (OFF-LAN VIA WIREGUARD)" if via_wireguard else ""
            print(f"[+] PRE-FLIGHT CHECK STATUS: ALL GATES GREEN{route_note}. SAFE TO FLASH OVER-THE-AIR.")
            return True
        print(f"[!] WARNING: Host {active_host} online via ICMP, but OTA port 3232 is closed.")
        return False


def parse_arguments() -> argparse.Namespace:
    """Parse command-line arguments for the pre-flight verification utility."""
    parser = argparse.ArgumentParser(description="Argus-7 Pre-Flight Firmware & Network Verification Tool")
    parser.add_argument(
        "--config", type=Path, default=Path("firmware/argus-7.yaml"),
        help="Path to the target ESPHome configuration YAML file.",
    )
    parser.add_argument(
        "--host", type=str, default="192.168.1.50",
        help="IP address of the physical Argus-7 CrowPanel terminal.",
    )
    parser.add_argument(
        "--wg-host", type=str, default="10.10.0.2",
        help="Fallback WireGuard IP address to probe if LAN host is unreachable (empty disables fallback).",
    )
    parser.add_argument(
        "--timeout", type=float, default=2.0,
        help="Socket timeout duration in seconds for network reachability checks.",
    )
    parser.add_argument(
        "--offline", "--skip-network", action="store_true", dest="offline",
        help="Run offline schema and AST validation only, skipping live TCP socket probes.",
    )
    return parser.parse_args()


def main() -> int:
    """Main program entry point."""
    args = parse_arguments()
    validator = PreFlightValidator(
        config_path=args.config,
        target_host=args.host,
        timeout_seconds=args.timeout,
        offline=args.offline,
        fallback_host=args.wg_host,
    )
    return 0 if validator.run_full_sweep() else 1


if __name__ == "__main__":
    sys.exit(main())

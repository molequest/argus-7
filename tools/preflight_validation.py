#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pre-flight check utility to validate ESPHome YAML syntax, hardware invariants, and reachability."""

from __future__ import annotations

import argparse
import hashlib
import os
import shutil
import socket
import subprocess
import sys
import tempfile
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
        scratch: Optional[Path] = None
        if shutil.which("esphome") is not None:
            cmd: List[str] = ["esphome", "config", str(self.config_path)]
        else:
            repo_root = self.config_path.parent.parent
            if not (self.config_path.parent / "secrets.yaml").exists():
                # No real secrets: check a copy that uses test secrets from the example, like CI does.
                scratch = self._copy_with_test_secrets(repo_root)
                repo_root = scratch
            cmd = [
                "docker", "run", "--rm", "-v", f"{repo_root}:/config",
                "ghcr.io/esphome/esphome:stable", "config", f"/config/firmware/{self.config_path.name}",
            ]
            if scratch is not None:
                # Give the build cache back to this user, so the temp copy can be removed afterwards.
                owner = f"{os.getuid()}:{os.getgid()}"
                cmd[4:] = [
                    f"{repo_root}:/config", "--entrypoint", "sh", "ghcr.io/esphome/esphome:stable", "-c",
                    f'esphome config "/config/firmware/{self.config_path.name}"; rc=$?; '
                    f"chown -R {owner} /config; exit $rc",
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
        finally:
            if scratch is not None:
                shutil.rmtree(scratch, ignore_errors=True)

    @staticmethod
    def _copy_with_test_secrets(repo_root: Path) -> Path:
        """Copy firmware/ and UI/ to a temp folder and add secrets.yaml made from the example."""
        scratch = Path(tempfile.mkdtemp(prefix="argus7-preflight-"))
        skip = shutil.ignore_patterns(".esphome", "__pycache__", "secrets.yaml")
        shutil.copytree(repo_root / "firmware", scratch / "firmware", ignore=skip)
        shutil.copytree(repo_root / "UI", scratch / "UI", ignore=skip)
        example = (repo_root / "firmware" / "secrets.yaml.example").read_text(encoding="utf-8")
        test_key = "QUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUFBQUE="
        (scratch / "firmware" / "secrets.yaml").write_text(
            example.replace("Your_32_Byte_Base64_Key_Here", test_key), encoding="utf-8"
        )
        scratch.chmod(0o755)
        return scratch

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
        if not self.check_icmp_reachability(active_host):
            print("[!] PRE-FLIGHT CHECK STATUS: DEVICE OFFLINE. VERIFY POWER OR RECOVER VIA USB-C.")
            return False

        if self.check_network_port(3232, "Safe OTA Receiver", host=active_host):
            print("[+] PRE-FLIGHT CHECK STATUS: ALL GATES GREEN. SAFE TO FLASH OVER-THE-AIR.")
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
    )
    return 0 if validator.run_full_sweep() else 1


if __name__ == "__main__":
    sys.exit(main())

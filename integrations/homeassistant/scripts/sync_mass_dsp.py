#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Syncs Music Assistant EQ and filter DSP profiles for bookshelf or cavity speakers."""

from __future__ import annotations

import asyncio
import importlib
import json
import os
import sys
from typing import Any, Dict, Optional, Tuple

aiohttp: Any = None
MusicAssistantClient: Any = None
DSPConfig: Any = None
try:
    aiohttp = importlib.import_module("aiohttp")
    MusicAssistantClient = getattr(importlib.import_module("music_assistant_client"), "MusicAssistantClient")
    DSPConfig = getattr(importlib.import_module("music_assistant_models.dsp"), "DSPConfig")
except ImportError:
    aiohttp = None
    MusicAssistantClient = None
    DSPConfig = None

PLAYER_ID: str = "media_player.living_room_argus_7_media_player"
CONFIG_ENTRIES_PATH: str = "/config/.storage/core.config_entries"
HOST_CONFIG_ENTRIES_PATH: str = os.path.expanduser("~/homeassistant/.storage/core.config_entries")

PARTY_DSP_CONFIG: Dict[str, Any] = {
    "enabled": True,
    "input_gain": 0.0,
    "output_gain": 0.0,
    "filters": [
        {"enabled": True, "type": "high_low_pass", "mode": "high_pass", "frequency": 45.0, "slope": 18},
        {
            "enabled": True,
            "type": "parametric_eq",
            "preamp": -4.0,
            "per_channel_preamp": {},
            "bands": [
                {"frequency": 80.0, "q": 1.2, "gain": 3.5, "type": "peak", "enabled": True, "channel": "ALL"},
                {"frequency": 300.0, "q": 1.4, "gain": -2.0, "type": "peak", "enabled": True, "channel": "ALL"},
                {"frequency": 2500.0, "q": 1.0, "gain": -1.0, "type": "peak", "enabled": True, "channel": "ALL"},
                {"frequency": 9000.0, "q": 0.7, "gain": 3.0, "type": "high_shelf", "enabled": True, "channel": "ALL"},
            ],
        },
    ],
}

BUSINESS_DSP_CONFIG: Dict[str, Any] = {
    "enabled": True,
    "input_gain": 0.0,
    "output_gain": 0.0,
    "filters": [
        {"enabled": True, "type": "high_low_pass", "mode": "high_pass", "frequency": 300.0, "slope": 24},
        {
            "enabled": True,
            "type": "parametric_eq",
            "preamp": -2.5,
            "per_channel_preamp": {},
            "bands": [
                {"frequency": 550.0, "q": 1.0, "gain": 2.0, "type": "peak", "enabled": True, "channel": "ALL"},
                {"frequency": 1000.0, "q": 1.4, "gain": -2.5, "type": "peak", "enabled": True, "channel": "ALL"},
                {"frequency": 3200.0, "q": 1.8, "gain": -3.0, "type": "peak", "enabled": True, "channel": "ALL"},
                {"frequency": 8000.0, "q": 0.7, "gain": 1.5, "type": "peak", "enabled": True, "channel": "ALL"},
            ],
        },
    ],
}


class MassAuthError(RuntimeError):
    """Music Assistant credentials could not be read from Home Assistant."""


def get_mass_auth() -> Tuple[str, str]:
    """Extract Music Assistant API token and URL from Home Assistant config."""
    cfg_path = CONFIG_ENTRIES_PATH
    if not os.path.exists(cfg_path) and os.path.exists(HOST_CONFIG_ENTRIES_PATH):
        cfg_path = HOST_CONFIG_ENTRIES_PATH
    try:
        with open(cfg_path, "r", encoding="utf-8") as f:
            data: Any = json.load(f)
    except FileNotFoundError as err:
        raise MassAuthError(
            f"Home Assistant config entries file not found ({CONFIG_ENTRIES_PATH} or {HOST_CONFIG_ENTRIES_PATH})."
        ) from err
    except (OSError, ValueError) as err:
        raise MassAuthError(f"Could not read Home Assistant config entries at {cfg_path}: {err}") from err
    if not isinstance(data, dict):
        raise MassAuthError(f"Home Assistant config entries at {cfg_path} are not a JSON object.")
    for entry in data.get("data", {}).get("entries", []):
        if entry.get("domain") == "music_assistant":
            token: Optional[str] = entry.get("data", {}).get("token")
            url: str = entry.get("data", {}).get("url", "http://127.0.0.1:8095")
            if token and url:
                return url, token
    raise MassAuthError("Music Assistant credentials not found in Home Assistant configuration entries.")


async def resolve_target_player_id(client: Any) -> Optional[str]:
    """Resolve the active Argus-7 player ID in Music Assistant, with registration fallback."""
    players = getattr(client, "players", None)
    if players is not None and hasattr(players, "fetch_state"):
        try:
            await players.fetch_state()
        except Exception:
            pass

    avail_fallback: Optional[str] = None
    any_fallback: Optional[str] = None
    for p in (players if players is not None else ()):
        pid = str(getattr(p, "player_id", ""))
        if pid == PLAYER_ID:
            return PLAYER_ID
        dname = str(getattr(p, "display_name", ""))
        if "argus" in pid.lower() or "argus" in dname.lower():
            if any_fallback is None:
                any_fallback = pid
            if avail_fallback is None and bool(getattr(p, "available", True)):
                avail_fallback = pid
    return avail_fallback or any_fallback


async def sync_dsp(mode: str) -> int:
    """Apply or inspect target DSP configuration on Music Assistant server; returns the exit code."""
    mode = mode.lower().strip()
    if aiohttp is None or MusicAssistantClient is None or DSPConfig is None:
        print("Music Assistant DSP sync failed: aiohttp and music_assistant_client are not installed.", file=sys.stderr)
        return 1
    try:
        url, token = get_mass_auth()
    except MassAuthError as err:
        print(f"Music Assistant DSP sync failed: {err}", file=sys.stderr)
        return 1

    timeout = aiohttp.ClientTimeout(total=10.0)
    try:
        async with aiohttp.ClientSession(timeout=timeout) as session:
            async with MusicAssistantClient(url, session, token=token) as client:
                target_player = await resolve_target_player_id(client)
                if target_player is None:
                    print("No Argus-7 media player found in Music Assistant; skipping DSP sync.")
                    return 0

                if mode in ("inspect", "status", "get"):
                    cfg: Any = await client.config.get_player_dsp_config(target_player)
                    d: Dict[str, Any] = cfg.to_dict()
                    print(f"=== Active Music Assistant DSP Config for {target_player} ===")
                    print(f"DSP Enabled: {d.get('enabled')}")
                    for f in d.get("filters", []):
                        f_type: Optional[str] = f.get("type")
                        if f_type == "high_low_pass":
                            print(f"- Filter: {f.get('mode')} @ {f.get('frequency')}Hz (slope: {f.get('slope')}dB/oct)")
                        elif f_type == "parametric_eq":
                            print(f"- PEQ (Preamp: {f.get('preamp')}dB):")
                            for b in f.get("bands", []):
                                print(f"    • {b.get('type')}: {b.get('frequency')}Hz | Gain: {b.get('gain'):+.1f}dB | Q: {b.get('q')}")
                    return 0

                if mode in ("party", "4ohm", "big", "on"):
                    await client.config.save_player_dsp_config(target_player, DSPConfig.from_dict(PARTY_DSP_CONFIG))
                    print(f"Applied Party PEQ Profile to {target_player} (45Hz HPF, 80Hz Punch, 9kHz Air)")
                else:
                    await client.config.save_player_dsp_config(target_player, DSPConfig.from_dict(BUSINESS_DSP_CONFIG))
                    print(f"Applied Business PEQ Profile to {target_player} (300Hz HPF, Cavity Notches)")
    except Exception as err:
        # Music Assistant down or unreachable: skip quietly, the automation runs again on the next change or restart
        print(f"Music Assistant DSP sync skipped ({err}).", file=sys.stderr)
    return 0


if __name__ == "__main__":
    target_mode: str = sys.argv[1] if len(sys.argv) > 1 else "business"
    sys.exit(asyncio.run(sync_dsp(target_mode)))

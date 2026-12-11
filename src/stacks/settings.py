from dataclasses import dataclass
import json
import logging
import os
from pathlib import Path
import sys
from typing import Any, Optional

SETTINGS_FILENAME = "settings.json"


@dataclass
class UpdateSettings:
    auto_check_updates: bool = True
    skipped_version: Optional[str] = None


@dataclass
class MultiplayerConnectSettings:
    server_address: str = "127.0.0.1"
    server_port: int = 8765
    player_name: str = ""
    room_name: str = "main"


def get_settings_path() -> Path:
    if sys.platform == "win32":
        base_dir = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return base_dir / "Stacks" / SETTINGS_FILENAME
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    base_dir = Path(xdg_config) if xdg_config else (Path.home() / ".config")
    return base_dir / "stacks" / SETTINGS_FILENAME


def _read_settings_dict(path: Optional[Path] = None) -> dict[str, Any]:
    settings_path = path or get_settings_path()
    try:
        raw = json.loads(settings_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return raw if isinstance(raw, dict) else {}


def _write_settings_dict(data: dict[str, Any], path: Optional[Path] = None) -> None:
    settings_path = path or get_settings_path()
    try:
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        tmp_path = settings_path.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        os.replace(tmp_path, settings_path)
    except OSError as exc:
        logging.warning("Failed to save settings to %s: %s", settings_path, exc)


def load_update_settings(path: Optional[Path] = None) -> UpdateSettings:
    raw = _read_settings_dict(path)
    auto_check = raw.get("auto_check_updates", True)
    skipped = raw.get("skipped_version")
    return UpdateSettings(
        auto_check_updates=bool(auto_check) if isinstance(auto_check, bool) else True,
        skipped_version=str(skipped).strip() if isinstance(skipped, str) and skipped.strip() else None,
    )


def save_update_settings(settings: UpdateSettings, path: Optional[Path] = None) -> None:
    data = _read_settings_dict(path)
    data["auto_check_updates"] = bool(settings.auto_check_updates)
    if settings.skipped_version:
        data["skipped_version"] = settings.skipped_version
    else:
        data.pop("skipped_version", None)
    _write_settings_dict(data, path)


def load_multiplayer_settings(path: Optional[Path] = None) -> MultiplayerConnectSettings:
    raw = _read_settings_dict(path)
    section = raw.get("multiplayer")
    if not isinstance(section, dict):
        return MultiplayerConnectSettings()

    defaults = MultiplayerConnectSettings()

    address = section.get("server_address")
    server_address = (
        address.strip() if isinstance(address, str) and address.strip() else defaults.server_address
    )

    port = section.get("server_port")
    if isinstance(port, int) and not isinstance(port, bool) and 1 <= port <= 65535:
        server_port = port
    else:
        server_port = defaults.server_port

    name = section.get("player_name")
    player_name = name.strip() if isinstance(name, str) else defaults.player_name

    room = section.get("room_name")
    room_name = room.strip() if isinstance(room, str) and room.strip() else defaults.room_name

    return MultiplayerConnectSettings(
        server_address=server_address,
        server_port=server_port,
        player_name=player_name,
        room_name=room_name,
    )


def save_multiplayer_settings(
    settings: MultiplayerConnectSettings,
    path: Optional[Path] = None,
) -> None:
    data = _read_settings_dict(path)
    data["multiplayer"] = {
        "server_address": settings.server_address.strip() or "127.0.0.1",
        "server_port": max(1, min(65535, int(settings.server_port))),
        "player_name": settings.player_name.strip(),
        "room_name": settings.room_name.strip() or "main",
    }
    _write_settings_dict(data, path)

import copy
from dataclasses import dataclass, field
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import threading
from typing import Any, Optional

from stackslib.enums import AIDifficulty
from stackslib.exceptions import InvalidRulesError
from stackslib.rules import DEFAULT_RULES, normalize_rules

SETTINGS_FILENAME = "settings.json"

AI_DIFFICULTY_OPTIONS = ("easy", "medium", "hard")
DEFAULT_AI_DIFFICULTY = "medium"

COMPUTER_SPEED_OPTIONS = ("slow", "normal", "fast", "instant")
COMPUTER_SPEED_DELAYS_MS: dict[str, tuple[int, int, int]] = {
    # (initial_delay_ms, between_turns_ms, thinking_ms)
    "slow": (1200, 1000, 900),
    "normal": (1000, 650, 550),
    "fast": (450, 260, 220),
    "instant": (0, 0, 0),
}


@dataclass
class AppPreferences:
    computer_speed: str = "normal"
    sort_hand: bool = False
    colorblind_mode: bool = False
    reduce_animations: bool = False
    tabletop_background: bool = True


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


@dataclass
class SingleplayerSettings:
    opponents: int = 1
    ai_difficulty: str = DEFAULT_AI_DIFFICULTY
    rules: dict[str, Any] = field(default_factory=lambda: dict(DEFAULT_RULES))


def normalize_ai_difficulty(
    value: Any,
    *,
    default: Optional[str] = DEFAULT_AI_DIFFICULTY,
) -> Optional[str]:
    if isinstance(value, AIDifficulty):
        return value.name.lower()
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized in AI_DIFFICULTY_OPTIONS:
            return normalized
    return default


def get_settings_path() -> Path:
    if sys.platform == "win32":
        base_dir = Path(os.environ.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
        return base_dir / "Stacks" / SETTINGS_FILENAME
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    base_dir = Path(xdg_config) if xdg_config else (Path.home() / ".config")
    return base_dir / "stacks" / SETTINGS_FILENAME


_settings_lock = threading.Lock()
_settings_cache: dict[Path, tuple[Optional[tuple[int, int]], dict[str, Any]]] = {}


def _stat_signature(path: Path) -> Optional[tuple[int, int]]:
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _read_settings_dict(path: Optional[Path] = None) -> dict[str, Any]:
    settings_path = path or get_settings_path()
    with _settings_lock:
        sig = _stat_signature(settings_path)
        cached = _settings_cache.get(settings_path)
        if cached is not None and cached[0] == sig:
            return copy.deepcopy(cached[1])

        if sig is None:
            data: dict[str, Any] = {}
        else:
            try:
                raw = json.loads(settings_path.read_text(encoding="utf-8"))
                data = raw if isinstance(raw, dict) else {}
            except (OSError, ValueError):
                data = {}
        _settings_cache[settings_path] = (sig, copy.deepcopy(data))
        return data


def _write_settings_dict(data: dict[str, Any], path: Optional[Path] = None) -> None:
    settings_path = path or get_settings_path()
    with _settings_lock:
        sig = _stat_signature(settings_path)
        cached = _settings_cache.get(settings_path)
        if sig is not None and cached is not None and cached[0] == sig and cached[1] == data:
            return

        tmp_path: Optional[Path] = None
        try:
            settings_path.parent.mkdir(parents=True, exist_ok=True)
            serialized = json.dumps(data, indent=2) + "\n"
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=settings_path.parent,
                prefix=".settings.",
                suffix=".tmp",
                delete=False,
            ) as tmp_file:
                tmp_path = Path(tmp_file.name)
                tmp_file.write(serialized)
            os.replace(tmp_path, settings_path)
            tmp_path = None
            new_sig = _stat_signature(settings_path)
            _settings_cache[settings_path] = (new_sig, copy.deepcopy(data))
        except OSError as exc:
            logging.warning("Failed to save settings to %s: %s", settings_path, exc)
            if tmp_path is not None:
                try:
                    tmp_path.unlink(missing_ok=True)
                except OSError:
                    pass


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


def load_singleplayer_settings(path: Optional[Path] = None) -> SingleplayerSettings:
    raw = _read_settings_dict(path)
    section = raw.get("singleplayer")
    if not isinstance(section, dict):
        return SingleplayerSettings()

    raw_opponents = section.get("opponents")
    if isinstance(raw_opponents, int) and not isinstance(raw_opponents, bool):
        opponents = max(1, min(5, raw_opponents))
    else:
        opponents = 1

    ai_difficulty = (
        normalize_ai_difficulty(section.get("ai_difficulty"), default=DEFAULT_AI_DIFFICULTY)
        or DEFAULT_AI_DIFFICULTY
    )

    rules = dict(DEFAULT_RULES)
    raw_rules = section.get("rules")
    if isinstance(raw_rules, dict):
        filtered = {key: raw_rules[key] for key in DEFAULT_RULES if key in raw_rules}
        if filtered:
            try:
                rules = normalize_rules(filtered)
            except InvalidRulesError:
                for key, value in filtered.items():
                    try:
                        rules = normalize_rules({key: value}, base=rules)
                    except InvalidRulesError:
                        continue

    return SingleplayerSettings(
        opponents=opponents,
        ai_difficulty=ai_difficulty,
        rules=rules,
    )


def save_singleplayer_settings(
    settings: SingleplayerSettings,
    path: Optional[Path] = None,
) -> None:
    try:
        normalized_rules = normalize_rules(settings.rules)
    except InvalidRulesError:
        normalized_rules = dict(DEFAULT_RULES)

    ai_difficulty = (
        normalize_ai_difficulty(settings.ai_difficulty, default=DEFAULT_AI_DIFFICULTY)
        or DEFAULT_AI_DIFFICULTY
    )

    data = _read_settings_dict(path)
    data["singleplayer"] = {
        "opponents": max(1, min(5, int(settings.opponents))),
        "ai_difficulty": ai_difficulty,
        "rules": normalized_rules,
    }
    _write_settings_dict(data, path)


def load_app_preferences(path: Optional[Path] = None) -> AppPreferences:
    raw = _read_settings_dict(path)
    section = raw.get("preferences")
    if not isinstance(section, dict):
        return AppPreferences()

    raw_speed = section.get("computer_speed")
    computer_speed = (
        raw_speed if isinstance(raw_speed, str) and raw_speed in COMPUTER_SPEED_DELAYS_MS else "normal"
    )

    raw_sort = section.get("sort_hand")
    sort_hand = raw_sort if isinstance(raw_sort, bool) else False

    raw_colorblind = section.get("colorblind_mode")
    colorblind_mode = raw_colorblind if isinstance(raw_colorblind, bool) else False

    raw_reduce_animations = section.get("reduce_animations")
    reduce_animations = (
        raw_reduce_animations if isinstance(raw_reduce_animations, bool) else False
    )

    raw_tabletop_background = section.get("tabletop_background")
    tabletop_background = (
        raw_tabletop_background if isinstance(raw_tabletop_background, bool) else True
    )

    return AppPreferences(
        computer_speed=computer_speed,
        sort_hand=sort_hand,
        colorblind_mode=colorblind_mode,
        reduce_animations=reduce_animations,
        tabletop_background=tabletop_background,
    )


def save_app_preferences(
    preferences: AppPreferences,
    path: Optional[Path] = None,
) -> None:
    speed = (
        preferences.computer_speed
        if preferences.computer_speed in COMPUTER_SPEED_DELAYS_MS
        else "normal"
    )
    data = _read_settings_dict(path)
    data["preferences"] = {
        "computer_speed": speed,
        "sort_hand": bool(preferences.sort_hand),
        "colorblind_mode": bool(preferences.colorblind_mode),
        "reduce_animations": bool(preferences.reduce_animations),
        "tabletop_background": bool(preferences.tabletop_background),
    }
    _write_settings_dict(data, path)

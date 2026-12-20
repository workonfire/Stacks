from dataclasses import dataclass
import json
from typing import Any, Optional
from stackslib.rules import DEFAULT_RULES
from .. import normalize_server_version
from ..i18n import _
from ..settings import normalize_ai_difficulty
from .client import (
    should_notify_info,
    should_show_info_in_chat,
    translate_server_error,
    translate_server_info,
)


@dataclass(slots=True)
class LobbyMessageOutcome:
    kind: str
    rules_update: Optional[tuple[dict[str, Any], dict[str, Any]]] = None
    players_changed: bool = False
    close_rules_dialog: bool = False
    game_state: Optional[dict[str, Any]] = None
    game_play: Optional[tuple[str, dict[str, Any]]] = None
    game_event: Optional[dict[str, Any]] = None
    game_info: Optional[str] = None
    game_error: Optional[str] = None
    chat_message: Optional[tuple[str, str]] = None
    system_message: Optional[tuple[str, bool, bool]] = None  # (text, is_error, notify)


class LobbyState:
    """Pure state and protocol parser for a multiplayer lobby room."""

    def __init__(self, player_name: str, room_name: str):
        self.player_name = player_name.lower()
        self.room_name = room_name or "main"
        self._joined_suffix = f" joined {self.room_name}."
        self._left_suffix = f" left {self.room_name}."
        self.connected = False
        self.game_active = False
        self.server_version: Optional[str] = None
        self.players: list[dict[str, Any]] = []
        self.rules: dict[str, Any] = dict(DEFAULT_RULES)

    def human_players_count(self) -> int:
        return sum(1 for player in self.players if not player.get("is_computer", False))

    def has_custom_rules(self) -> bool:
        return any(self.rules[k] != DEFAULT_RULES[k] for k in DEFAULT_RULES)

    def can_manage_lobby(self) -> bool:
        return self.connected and not self.game_active

    def update_rules(
        self,
        rules: dict[str, Any],
    ) -> Optional[tuple[dict[str, Any], dict[str, Any]]]:
        prev_rules = dict(self.rules)
        merged = dict(DEFAULT_RULES)
        for key, value in rules.items():
            if key in merged:
                merged[key] = value
        if merged == prev_rules:
            return None
        self.rules = merged
        return prev_rules, merged

    def set_players(self, players: list[dict[str, Any]]) -> bool:
        deduped: list[dict[str, Any]] = []
        seen: set[str] = set()
        for player in players:
            name = str(player.get("name", "")).strip()
            if not name:
                continue
            key = name.lower()
            if key in seen:
                continue
            seen.add(key)
            is_computer = bool(player.get("is_computer", False))
            ai_difficulty = (
                normalize_ai_difficulty(player.get("ai_difficulty"), default=None)
                if is_computer
                else None
            )
            deduped.append({
                "name": name,
                "is_computer": is_computer,
                "ai_difficulty": ai_difficulty,
            })
        changed = deduped != self.players
        self.players = deduped
        return changed

    def merge_inactive_state_players(self, state: dict[str, Any]) -> bool:
        merged: list[dict[str, Any]] = []
        seen: set[str] = set()

        def add_player(
            raw_name: Any,
            is_computer: bool = False,
            ai_difficulty: Any = None,
        ):
            name = str(raw_name or "").strip()
            if not name:
                return
            key = name.lower()
            if key not in seen:
                seen.add(key)
                merged.append({
                    "name": name,
                    "is_computer": bool(is_computer),
                    "ai_difficulty": (
                        normalize_ai_difficulty(ai_difficulty, default=None)
                        if is_computer
                        else None
                    ),
                })

        for player in state.get("players") or []:
            add_player(
                player.get("name"),
                bool(player.get("is_computer", False)),
                player.get("ai_difficulty"),
            )
        for player in self.players:
            add_player(
                player.get("name"),
                bool(player.get("is_computer", False)),
                player.get("ai_difficulty"),
            )
        you_info = state.get("you") or {}
        add_player(you_info.get("name") or self.player_name, False, None)

        changed = merged != self.players
        self.players = merged
        return changed

    def sync_players_from_info(self, text: str) -> bool:
        stripped = text.strip()
        joined_suffix = self._joined_suffix
        left_suffix = self._left_suffix

        if stripped.endswith(joined_suffix):
            name = stripped[: -len(joined_suffix)].strip()
            if name and not any(p["name"].lower() == name.lower() for p in self.players):
                self.players.append({
                    "name": name,
                    "is_computer": False,
                    "ai_difficulty": None,
                })
                return True
        elif stripped.endswith(left_suffix):
            name = stripped[: -len(left_suffix)].strip()
            if name:
                new_players = [
                    p for p in self.players if p["name"].lower() != name.lower()
                ]
                if len(new_players) != len(self.players):
                    self.players = new_players
                    return True
        return False

    def handle_raw_message(self, raw_message: str) -> LobbyMessageOutcome:
        try:
            message = json.loads(raw_message)
        except json.JSONDecodeError:
            return LobbyMessageOutcome(
                kind="invalid",
                system_message=(_("Server sent invalid data."), True, True),
            )

        message_type = str(message.get("type") or "")
        outcome = LobbyMessageOutcome(kind=message_type)

        if message_type == "lobby":
            was_game_active = self.game_active
            self.game_active = False
            if "server_version" in message:
                self.server_version = normalize_server_version(message.get("server_version"))
            if isinstance(message.get("rules"), dict):
                outcome.rules_update = self.update_rules(message["rules"])
            players_changed = self.set_players(message.get("players", []))
            outcome.players_changed = players_changed or was_game_active
        elif message_type == "state":
            if "server_version" in message:
                self.server_version = normalize_server_version(message.get("server_version"))
            state = message.get("state", {})
            if isinstance(state.get("rules"), dict):
                outcome.rules_update = self.update_rules(state["rules"])
            was_game_active = self.game_active
            is_active = bool(state.get("active"))
            if is_active:
                self.game_active = True
                outcome.close_rules_dialog = True
                players_changed = self.set_players(state.get("players", []))
            else:
                self.game_active = False
                players_changed = self.merge_inactive_state_players(state)
            outcome.players_changed = players_changed or (was_game_active != self.game_active)
            outcome.game_state = state
        elif message_type == "play":
            outcome.game_play = (
                str(message.get("player", "")),
                message.get("card") or {},
            )
        elif message_type == "event":
            outcome.game_event = message.get("event") or {}
        elif message_type == "chat":
            outcome.chat_message = (
                str(message.get("player", "")),
                str(message.get("message", "")),
            )
        elif message_type == "info":
            text = str(message.get("message", ""))
            outcome.players_changed = self.sync_players_from_info(text)
            if should_show_info_in_chat(text):
                outcome.system_message = (
                    translate_server_info(text, self.room_name),
                    False,
                    should_notify_info(text),
                )
            outcome.game_info = text
        elif message_type == "error":
            text = translate_server_error(str(message.get("message", "")))
            outcome.system_message = (text, True, True)
            outcome.game_error = text

        return outcome

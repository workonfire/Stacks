import asyncio
import json
import logging
import re
import threading
from typing import Any, Callable, Optional
from urllib.parse import urlparse

from gi.repository import GLib
from stackslib.enums import CardColor
from stackslib.game import Card
from stackslib.protocol import card_to_dict
from .. import is_server_version_compatible, normalize_server_version
from ..i18n import _, _n
from ..settings import normalize_ai_difficulty

MAX_CHAT_MESSAGE_LENGTH = 256

_DREW_INFO_RE = re.compile(r"\bdrew\s+(?:a\s+card|\d+\s+cards)\b", re.IGNORECASE)
_MUST_DRAW_ERROR_RE = re.compile(
    r"^You must play a draw card or draw (\d+) cards?\.$"
)
_MUST_DRAW_ONLY_ERROR_RE = re.compile(
    r"^You must draw (\d+) cards?\.$"
)
_INVALID_DIFFICULTY_ERROR_RE = re.compile(r"^Invalid AI difficulty: .+$")


def build_server_uri(address: str, port: Optional[int] = None) -> str:
    cleaned = address.strip()
    if not cleaned:
        return ""

    if "://" in cleaned:
        scheme, rest = cleaned.split("://", 1)
        scheme = scheme.lower()
        if scheme not in ("ws", "wss"):
            scheme = "ws"
    else:
        scheme = "ws"
        rest = cleaned

    if "/" not in rest and not rest.startswith("[") and rest.count(":") >= 2:
        rest = f"[{rest}]"

    parsed = urlparse(f"{scheme}://{rest}")
    hostname = parsed.hostname
    if not hostname:
        return f"{scheme}://{rest}"

    try:
        effective_port = parsed.port
    except ValueError:
        effective_port = None
    if effective_port is None:
        effective_port = port

    host_part = f"[{hostname}]" if ":" in hostname else hostname
    netloc = f"{host_part}:{effective_port}" if effective_port is not None else host_part

    uri = f"{scheme}://{netloc}{parsed.path}"
    if parsed.query:
        uri += f"?{parsed.query}"
    return uri


def parse_server_uri(server_uri: str) -> tuple[str, str]:
    parsed = urlparse(server_uri)
    if parsed.hostname is None:
        return server_uri, ""
    port = parsed.port
    if port is None:
        port = 443 if parsed.scheme == "wss" else 80
    return parsed.hostname, str(port)


def should_show_info_in_chat(message: str) -> bool:
    lower = message.strip().lower()
    if _DREW_INFO_RE.search(lower):
        return False
    if lower.endswith(" passed.") or lower.endswith(" passed") or " passed " in lower:
        return False
    if " was skipped" in lower or "turns were skipped" in lower or "turn was skipped" in lower:
        return False
    if "use /chat" in lower:
        return False
    return True


def should_notify_info(message: str) -> bool:
    stripped = message.strip().rstrip(".")
    lower = stripped.lower()
    if lower.endswith(" won") or lower.endswith(" lost"):
        return False
    if lower.startswith("game ended"):
        return False
    return True


def translate_server_info(text: str, room_name: str) -> str:
    stripped = text.strip()
    if stripped == "Game started.":
        return _("Game started.")
    if stripped == "Game ended because fewer than two players remain.":
        return _("Game ended because fewer than two players remain.")
    if stripped == "Game ended because no human players remain.":
        return _("Game ended because no human players remain.")
    joined_suffix = f" joined {room_name}."
    if stripped.endswith(joined_suffix):
        name = stripped[: -len(joined_suffix)].strip()
        if name:
            return _("{name} joined {room}.").format(name=name, room=room_name)
    left_suffix = f" left {room_name}."
    if stripped.endswith(left_suffix):
        name = stripped[: -len(left_suffix)].strip()
        if name:
            return _("{name} left {room}.").format(name=name, room=room_name)
    if stripped.endswith(" updated the room rules."):
        name = stripped[: -len(" updated the room rules.")].strip()
        if name:
            return _("{name} updated the room rules.").format(name=name)
    if stripped.endswith(" reset the room rules to server defaults."):
        name = stripped[: -len(" reset the room rules to server defaults.")].strip()
        if name:
            return _("{name} reset the room rules to server defaults.").format(name=name)
    if stripped.endswith(" won."):
        name = stripped[: -len(" won.")].strip()
        if name:
            return _("{name} won.").format(name=name)
    return text


def translate_server_error(text: str) -> str:
    stripped = text.strip()
    known = {
        "First message must be a join action.": lambda: _("First message must be a join action."),
        "Player name is required.": lambda: _("Player name is required."),
        "Internal server error.": lambda: _("Internal server error."),
        "Invalid JSON.": lambda: _("Invalid JSON."),
        "Game has already started.": lambda: _("Game has already started."),
        "This game has already started.": lambda: _("This game has already started."),
        "That player name is already taken in this room.": lambda: _(
            "That player name is already taken in this room."
        ),
        "At least two players are required.": lambda: _("At least two players are required."),
        "Chat message cannot be empty.": lambda: _("Chat message cannot be empty."),
        "It is not your turn.": lambda: _("It is not your turn."),
        "Wild cards require a color.": lambda: _("Wild cards require a color."),
        "Invalid card or color.": lambda: _("Invalid card or color."),
        "Game has not started.": lambda: _("Game has not started."),
        "Game is over.": lambda: _("Game is over."),
        "Rules are required.": lambda: _("Rules are required."),
        "Starting cards can't be lower than 2.": lambda: _(
            "Starting cards can't be lower than 2."
        ),
        "Computer count must be a positive integer.": lambda: _(
            "Computer count must be a positive integer."
        ),
        "Cannot specify a single name when adding multiple computers.": lambda: _(
            "Cannot specify a single name when adding multiple computers."
        ),
        "Computer name cannot be empty.": lambda: _("Computer name cannot be empty."),
        "Computer player not found.": lambda: _("Computer player not found."),
        "Only computer players can be removed.": lambda: _(
            "Only computer players can be removed."
        ),
        "There are no computer players in this room.": lambda: _(
            "There are no computer players in this room."
        ),
        "You already have a playable card.": lambda: _("You already have a playable card."),
        "You can only draw one card per turn.": lambda: _(
            "You can only draw one card per turn."
        ),
        "Passing turns is disabled by the game rules.": lambda: _(
            "Passing turns is disabled by the game rules."
        ),
        "You must play a skip card or pass to accept the skip.": lambda: _(
            "You must play a skip card or pass to accept the skip."
        ),
        "Rules 'skip_multiple_turns' and 'skip_multiple_players' cannot both be enabled.": lambda: _(
            "Rules 'skip_multiple_turns' and 'skip_multiple_players' cannot both be enabled."
        ),
    }
    translator = known.get(stripped)
    if translator is not None:
        return translator()
    must_draw_match = _MUST_DRAW_ERROR_RE.match(stripped)
    if must_draw_match is not None:
        count = int(must_draw_match.group(1))
        return _n(
            "You must play a draw card or draw {count} card.",
            "You must play a draw card or draw {count} cards.",
            count,
        ).format(count=count)
    must_draw_only_match = _MUST_DRAW_ONLY_ERROR_RE.match(stripped)
    if must_draw_only_match is not None:
        count = int(must_draw_only_match.group(1))
        return _n(
            "You must draw {count} card.",
            "You must draw {count} cards.",
            count,
        ).format(count=count)
    if _INVALID_DIFFICULTY_ERROR_RE.match(stripped) is not None:
        return _("Invalid AI difficulty. Choose Easy, Medium, or Hard.")
    return text


class MultiplayerClient:
    """Manages the WebSocket session with a stackslib server on a background thread."""

    def __init__(
        self,
        server_uri: str,
        player_name: str,
        room_name: str,
        *,
        on_join_succeeded: Callable[[list[str], bool, dict[str, Any]], None],
        on_join_failed: Callable[[str], None],
        on_version_mismatch: Optional[Callable[[Optional[str]], None]] = None,
        on_raw_message: Callable[[str], None],
        on_disconnected: Callable[[], None],
        on_connection_error: Callable[[str], None],
        on_send_error: Callable[[str], None],
        allow_version_mismatch: bool = False,
    ):
        self.server_uri = build_server_uri(server_uri)
        self.player_name = player_name.lower()
        self.room_name = room_name or "main"
        self.allow_version_mismatch = allow_version_mismatch
        self._on_join_succeeded = on_join_succeeded
        self._on_join_failed = on_join_failed
        self._on_version_mismatch = on_version_mismatch
        self._on_raw_message = on_raw_message
        self._on_disconnected = on_disconnected
        self._on_connection_error = on_connection_error
        self._on_send_error = on_send_error

        self.websocket: Any | None = None
        self.loop: Optional[asyncio.AbstractEventLoop] = None
        self._session_task: Optional[asyncio.Task[Any]] = None
        self._state_lock = threading.Lock()
        self.active = True
        self._joined = False
        self._session_id = 0

    def _stop_active_session(self):
        with self._state_lock:
            loop = self.loop
            ws = self.websocket
            task = self._session_task
            self.loop = None
            self.websocket = None
            self._session_task = None
        if loop is not None and not loop.is_closed():
            if ws is not None:
                try:
                    asyncio.run_coroutine_threadsafe(self._disconnect_async(ws, task), loop)
                    return
                except Exception:
                    pass
            if task is not None:
                try:
                    loop.call_soon_threadsafe(task.cancel)
                except Exception:
                    pass

    def connect(
        self,
        *,
        join_rules: Optional[dict[str, Any]] = None,
        allow_version_mismatch: Optional[bool] = None,
        open_timeout: Optional[float] = None,
    ):
        self._stop_active_session()
        self._session_id += 1
        session_id = self._session_id
        self.active = True
        self._joined = False
        if allow_version_mismatch is not None:
            self.allow_version_mismatch = allow_version_mismatch
        rules_copy = dict(join_rules) if join_rules is not None else None
        thread = threading.Thread(
            target=self._run_loop,
            args=(session_id, rules_copy, open_timeout),
            daemon=True,
        )
        thread.start()

    def disconnect(self):
        self.active = False
        self._session_id += 1
        self._stop_active_session()

    def send_start(self):
        self.send({"action": "start"})

    def send_set_rules(self, rules: dict[str, Any]):
        self.send({"action": "set_rules", "rules": rules})

    def send_reset_rules(self):
        self.send({"action": "reset_rules"})

    def send_add_computer(
        self,
        count: int = 1,
        name: Optional[str] = None,
        difficulty: Optional[str] = None,
    ):
        payload: dict[str, Any] = {"action": "add_computer"}
        if name is not None:
            cleaned = name.strip()
            if cleaned:
                payload["name"] = cleaned
        elif count != 1:
            payload["count"] = count
        normalized_difficulty = normalize_ai_difficulty(difficulty, default=None)
        if normalized_difficulty is not None:
            payload["difficulty"] = normalized_difficulty
        self.send(payload)

    def send_remove_computer(self, name: Optional[str] = None):
        payload: dict[str, Any] = {"action": "remove_computer"}
        if name is not None:
            cleaned = name.strip()
            if cleaned:
                payload["name"] = cleaned
        self.send(payload)

    def send_chat(self, text: str) -> bool:
        cleaned = text.strip()
        if not cleaned or len(cleaned) > MAX_CHAT_MESSAGE_LENGTH:
            return False
        self.send({"action": "chat", "message": cleaned})
        return True

    def send_play_card(self, card: Card, color: Optional[CardColor] = None):
        payload: dict[str, Any] = {
            "action": "play",
            "card": card_to_dict(card),
        }
        if color is not None:
            payload["color"] = color.name
        self.send(payload)

    def send_draw_card(self):
        self.send({"action": "draw"})

    def send_pass_turn(self):
        self.send({"action": "pass"})

    def send(self, message: dict[str, Any]):
        with self._state_lock:
            loop = self.loop
            ws = self.websocket
            session_id = self._session_id
        if loop is None or ws is None or loop.is_closed():
            self._on_send_error(_("Not connected."))
            return
        try:
            asyncio.run_coroutine_threadsafe(
                self._send_async(message, ws=ws, session_id=session_id),
                loop,
            )
        except Exception as error:
            self._on_send_error(_("Connection error: {message}").format(message=error))

    def _is_current_session(self, session_id: int) -> bool:
        return self.active and self._session_id == session_id

    def _run_loop(
        self,
        session_id: int,
        join_rules: Optional[dict[str, Any]] = None,
        open_timeout: Optional[float] = None,
    ):
        asyncio.run(self._session(session_id, join_rules, open_timeout))

    async def _session(
        self,
        session_id: int,
        join_rules: Optional[dict[str, Any]] = None,
        open_timeout: Optional[float] = None,
    ):
        join_rejected = False
        joined_this_session = False
        try:
            import websockets

            loop = asyncio.get_running_loop()
            if not self._is_current_session(session_id):
                return
            with self._state_lock:
                if not self._is_current_session(session_id):
                    return
                self.loop = loop
                self._session_task = asyncio.current_task()

            connect_kwargs: dict[str, Any] = {}
            if open_timeout is not None:
                connect_kwargs["open_timeout"] = open_timeout

            async with websockets.connect(self.server_uri, **connect_kwargs) as websocket:
                if not self._is_current_session(session_id):
                    return
                with self._state_lock:
                    if not self._is_current_session(session_id):
                        return
                    self.websocket = websocket

                join_payload: dict[str, Any] = {
                    "action": "join",
                    "name": self.player_name,
                    "room": self.room_name,
                }
                if join_rules:
                    join_payload["rules"] = join_rules
                await self._send_async(join_payload)

                initial_messages: list[str] = []
                lobby_message: Optional[dict[str, Any]] = None

                while lobby_message is None:
                    raw_msg = await websocket.recv()
                    if not self._is_current_session(session_id):
                        return
                    try:
                        parsed = json.loads(raw_msg)
                    except json.JSONDecodeError:
                        parsed = {}

                    msg_type = parsed.get("type")
                    if msg_type == "error":
                        join_rejected = True
                        raw_error = str(parsed.get("message") or "")
                        error_text = (
                            translate_server_error(raw_error)
                            if raw_error
                            else _("Failed to join room.")
                        )
                        GLib.idle_add(self._deliver_join_failed, session_id, error_text)
                        return

                    initial_messages.append(raw_msg)
                    if msg_type in ("lobby", "state"):
                        lobby_message = parsed
                        break

                server_version = normalize_server_version(
                    lobby_message.get("server_version") if lobby_message is not None else None
                )
                if not self.allow_version_mismatch and not is_server_version_compatible(
                    server_version
                ):
                    join_rejected = True
                    await self._disconnect_async(websocket)
                    if self._is_current_session(session_id):
                        GLib.idle_add(
                            self._deliver_version_mismatch, session_id, server_version
                        )
                    return

                is_new_room = False
                initial_rules: dict[str, Any] = {}
                if lobby_message is not None and lobby_message.get("type") == "lobby":
                    players = lobby_message.get("players") or []
                    is_new_room = (
                        len(players) == 1
                        and str(players[0].get("name", "")).strip().lower() == self.player_name
                        and not bool(players[0].get("is_computer", False))
                    )
                    if isinstance(lobby_message.get("rules"), dict):
                        initial_rules = dict(lobby_message["rules"])

                joined_this_session = True
                self._joined = True
                GLib.idle_add(
                    self._deliver_join_succeeded,
                    session_id,
                    initial_messages,
                    is_new_room,
                    initial_rules,
                )

                async for raw_message in websocket:
                    if not self._is_current_session(session_id):
                        break
                    GLib.idle_add(self._deliver_raw_message, session_id, raw_message)
        except asyncio.CancelledError:
            return
        except Exception as error:
            if not self._is_current_session(session_id):
                return
            if not joined_this_session:
                join_rejected = True
                GLib.idle_add(
                    self._deliver_join_failed,
                    session_id,
                    _("Connection error: {message}").format(message=error),
                )
            else:
                logging.warning("Multiplayer connection lost: %s", error)
        finally:
            with self._state_lock:
                if self._session_id == session_id:
                    self.websocket = None
                    self.loop = None
                    self._session_task = None
            if not join_rejected and joined_this_session and self._is_current_session(session_id):
                GLib.idle_add(self._deliver_disconnected, session_id)

    async def _disconnect_async(
        self,
        ws: Any,
        task: Optional[asyncio.Task[Any]] = None,
    ):
        try:
            await asyncio.wait_for(ws.send(json.dumps({"action": "leave"})), timeout=0.3)
        except Exception:
            pass
        try:
            await asyncio.wait_for(ws.close(), timeout=0.35)
        except Exception:
            pass
        if task is not None and not task.done():
            task.cancel()

    async def _send_async(
        self,
        message: dict[str, Any],
        *,
        ws: Any | None = None,
        session_id: Optional[int] = None,
    ):
        target_ws = ws if ws is not None else self.websocket
        if target_ws is None:
            if session_id is not None and self._is_current_session(session_id):
                GLib.idle_add(self._deliver_send_error, session_id, _("Not connected."))
            return
        try:
            await target_ws.send(json.dumps(message))
        except Exception as error:
            if session_id is None:
                raise
            if self._is_current_session(session_id):
                GLib.idle_add(
                    self._deliver_send_error,
                    session_id,
                    _("Connection error: {message}").format(message=error),
                )

    def _deliver_join_succeeded(
        self,
        session_id: int,
        initial_messages: list[str],
        is_new_room: bool,
        initial_rules: dict[str, Any],
    ) -> bool:
        if self._is_current_session(session_id):
            self._on_join_succeeded(initial_messages, is_new_room, initial_rules)
        return False

    def _deliver_join_failed(self, session_id: int, message: str) -> bool:
        if not self._is_current_session(session_id):
            return False
        self.active = False
        self._on_join_failed(message)
        return False

    def _deliver_version_mismatch(
        self,
        session_id: int,
        server_version: Optional[str],
    ) -> bool:
        if not self._is_current_session(session_id):
            return False
        self.active = False
        if self._on_version_mismatch is not None:
            self._on_version_mismatch(server_version)
        return False

    def _deliver_raw_message(self, session_id: int, raw_message: str) -> bool:
        if self._is_current_session(session_id):
            self._on_raw_message(raw_message)
        return False

    def _deliver_send_error(self, session_id: int, message: str) -> bool:
        if self._is_current_session(session_id):
            self._on_send_error(message)
        return False

    def _deliver_disconnected(self, session_id: int) -> bool:
        if not self._is_current_session(session_id):
            return False
        self.active = False
        self._on_disconnected()
        return False

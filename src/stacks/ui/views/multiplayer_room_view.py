from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, Gio, GLib, Pango
from ...i18n import _, _n
from ...multiplayer.client import MultiplayerClient, parse_server_uri
from ...multiplayer.lobby import LobbyState
from ...settings import AI_DIFFICULTY_OPTIONS
from ..size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)
from ..widgets.chat import ChatPanel
from ..widgets.dialogs import RoomRulesDialog, show_add_custom_computer_dialog
from ..widgets.lobby import LobbyPlayersPanel

# (view_spacing, view_margin, content_spacing, header_spacing, avatar_size)
_LOBBY_VIEW_METRICS: dict[str, tuple[int, int, int, int, int]] = {
    SIZE_TIER_NORMAL: (16, 16, 16, 14, 44),
    SIZE_TIER_MEDIUM: (12, 12, 12, 11, 38),
    SIZE_TIER_COMPACT: (10, 10, 10, 9, 34),
}


@dataclass
class RoomCallbacks:
    on_join_success: Optional[Callable[[bool, dict[str, Any]], None]] = None
    on_join_failed: Optional[Callable[[str], None]] = None
    on_version_mismatch: Optional[Callable[[Optional[str]], None]] = None
    on_connection_error: Optional[Callable[[str], None]] = None
    on_connection_changed: Optional[Callable[[bool], None]] = None
    on_chat_activity: Optional[Callable[[dict[str, Any]], None]] = None
    on_game_state: Optional[Callable[[dict[str, Any]], None]] = None
    on_game_play: Optional[Callable[[str, dict[str, Any]], None]] = None
    on_game_event: Optional[Callable[[dict[str, Any]], None]] = None
    on_game_info: Optional[Callable[[str], None]] = None
    on_game_error: Optional[Callable[[str], None]] = None


class MultiplayerRoomView(Gtk.Box):
    STATUS_CLASSES = ("status-connecting", "status-connected", "status-disconnected")
    RECONNECT_INTERVAL_SECONDS = 3
    RECONNECT_MAX_INTERVAL_SECONDS = 30
    RECONNECT_OPEN_TIMEOUT = 5.0

    def __init__(
        self,
        server_uri: str,
        player_name: str,
        room_name: str,
        callbacks: Optional[RoomCallbacks] = None,
        allow_version_mismatch: bool = False,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        for setter in (
            self.set_margin_top,
            self.set_margin_bottom,
            self.set_margin_start,
            self.set_margin_end,
        ):
            setter(16)

        self.server_uri = server_uri
        self.lobby = LobbyState(player_name=player_name, room_name=room_name)
        self.player_name = self.lobby.player_name
        self.room_name = self.lobby.room_name
        self.callbacks = callbacks or RoomCallbacks()

        self._rules_dialog: Optional[RoomRulesDialog] = None
        self._has_joined_once = False
        self._disconnected_by_user = False
        self._reconnect_timer_id: Optional[int] = None
        self._reconnect_in_progress = False
        self._reconnect_attempt = 0
        self._saved_rules: Optional[dict[str, Any]] = None
        self._saved_computers: list[tuple[str, Optional[str]]] = []
        self._rules_btn_handler_id: Optional[int] = None
        self._start_btn_handler_id: Optional[int] = None
        self._size_tier = SIZE_TIER_NORMAL

        self.client = MultiplayerClient(
            server_uri=self.server_uri,
            player_name=self.player_name,
            room_name=self.room_name,
            on_join_succeeded=self._handle_join_succeeded,
            on_join_failed=self._handle_join_failed,
            on_version_mismatch=self._handle_version_mismatch,
            on_raw_message=self._handle_message,
            on_disconnected=self._handle_disconnected,
            on_connection_error=self._show_connection_error,
            on_send_error=lambda msg: self._append_system_message(msg, is_error=True),
            allow_version_mismatch=allow_version_mismatch,
        )

        self._setup_lobby_actions()
        self._build_layout()
        self._sync_rules_button_style()
        self._update_players()

    def _setup_lobby_actions(self):
        action_group = Gio.SimpleActionGroup()
        for difficulty in AI_DIFFICULTY_OPTIONS:
            action = Gio.SimpleAction.new(f"add-computer-{difficulty}", None)
            action.connect(
                "activate",
                lambda _a, _p, d=difficulty: self.client.send_add_computer(difficulty=d),
            )
            action_group.add_action(action)

        custom_action = Gio.SimpleAction.new("add-custom-computer", None)
        custom_action.connect("activate", lambda _a, _p: self.on_add_custom_computer(None))
        action_group.add_action(custom_action)

        self.insert_action_group("lobby", action_group)

    @property
    def connected(self) -> bool:
        return self.lobby.connected

    def _build_layout(self):
        self._header_card = self._build_header_card()
        self.append(self._header_card)

        self._content_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        self._content_box.set_vexpand(True)
        self._content_box.append(self._build_players_panel())
        self._content_box.append(self._build_chat_card())
        self.append(self._content_box)

        self.append(self._build_actions_bar())

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        view_spacing, view_margin, content_spacing, header_spacing, avatar_size = _LOBBY_VIEW_METRICS[normalized]
        self.set_spacing(view_spacing)
        for setter in (
            self.set_margin_top,
            self.set_margin_bottom,
            self.set_margin_start,
            self.set_margin_end,
        ):
            setter(view_margin)
        self._content_box.set_spacing(content_spacing)
        self._header_card.set_spacing(header_spacing)
        self._room_avatar.set_size(avatar_size)
        self.players_panel.set_size_tier(normalized)

    def _build_header_card(self) -> Gtk.Box:
        header_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        header_card.add_css_class("card")
        header_card.add_css_class("lobby-header-card")
        self._room_avatar = Adw.Avatar.new(44, self.room_name, True)
        header_card.append(self._room_avatar)

        room_info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        room_info_box.set_hexpand(True)
        room_info_box.set_valign(Gtk.Align.CENTER)

        room_title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        room_title_row.set_valign(Gtk.Align.CENTER)

        title_label = Gtk.Label(label=f"#{self.room_name}")
        title_label.add_css_class("title-2")
        title_label.set_halign(Gtk.Align.START)
        title_label.set_ellipsize(Pango.EllipsizeMode.END)
        room_title_row.append(title_label)

        user_pill = Gtk.Label(label=f"@{self.player_name}")
        user_pill.add_css_class("lobby-user-pill")
        user_pill.set_valign(Gtk.Align.CENTER)
        user_pill.set_ellipsize(Pango.EllipsizeMode.END)
        user_pill.set_max_width_chars(18)
        room_title_row.append(user_pill)
        room_info_box.append(room_title_row)

        server_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        server_row.set_valign(Gtk.Align.CENTER)

        server_icon = Gtk.Image.new_from_icon_name("network-server-symbolic")
        server_icon.set_pixel_size(14)
        server_icon.add_css_class("dim-label")
        server_row.append(server_icon)

        host, port = parse_server_uri(self.server_uri)
        server_label = Gtk.Label(label=f"{host}:{port}" if port else host)
        for cls in ("dim-label", "caption", "monospace"):
            server_label.add_css_class(cls)
        server_label.set_halign(Gtk.Align.START)
        server_label.set_ellipsize(Pango.EllipsizeMode.END)
        server_row.append(server_label)
        room_info_box.append(server_row)
        header_card.append(room_info_box)

        rules_btn_content = Adw.ButtonContent()
        rules_btn_content.set_icon_name("emblem-system-symbolic")
        rules_btn_content.set_label(_("Rules"))

        self.rules_btn = Gtk.Button()
        self.rules_btn.set_child(rules_btn_content)
        self.rules_btn.set_valign(Gtk.Align.CENTER)
        self.rules_btn.set_tooltip_text(_("View or edit room rules"))
        self._rules_btn_handler_id = self.rules_btn.connect("clicked", self.on_rules_clicked)
        header_card.append(self.rules_btn)

        self.status_pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.status_pill.set_valign(Gtk.Align.CENTER)
        self.status_pill.add_css_class("lobby-status-pill")
        self.status_pill.add_css_class("status-connecting")

        status_dot = Gtk.Box()
        status_dot.set_valign(Gtk.Align.CENTER)
        status_dot.add_css_class("lobby-status-dot")
        self.status_pill.append(status_dot)

        self.status_label = Gtk.Label(label=_("Connecting..."))
        self.status_pill.append(self.status_label)
        header_card.append(self.status_pill)

        return header_card

    def _build_players_panel(self) -> LobbyPlayersPanel:
        self.players_panel = LobbyPlayersPanel(
            player_name=self.player_name,
            on_add_default_computer=lambda difficulty: self.client.send_add_computer(
                difficulty=difficulty
            ),
            on_remove_computer=lambda name: self.client.send_remove_computer(name=name),
        )
        self.players_count_pill = self.players_panel.players_count_pill
        self.players_list = self.players_panel.players_list
        self.add_computer_btn = self.players_panel.add_computer_btn
        return self.players_panel

    def _build_chat_card(self) -> Gtk.Box:
        chat_card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        chat_card.set_hexpand(True)
        chat_card.set_vexpand(True)
        chat_card.set_overflow(Gtk.Overflow.HIDDEN)
        chat_card.add_css_class("card")
        chat_card.add_css_class("lobby-chat-card")

        chat_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        chat_header.add_css_class("lobby-chat-header")

        chat_icon = Gtk.Image.new_from_icon_name("chat-message-new-symbolic")
        chat_icon.set_pixel_size(16)
        chat_icon.add_css_class("dim-label")
        chat_header.append(chat_icon)

        chat_title = Gtk.Label(label=_("Chat"))
        chat_title.add_css_class("heading")
        chat_title.set_halign(Gtk.Align.START)
        chat_header.append(chat_title)
        chat_card.append(chat_header)

        chat_card.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        self.chat_panel = ChatPanel(max_width_chars=44, on_send=self.client.send_chat)
        self.chat_entry = self.chat_panel.chat_entry
        chat_card.append(self.chat_panel)

        return chat_card

    def _build_actions_bar(self) -> Gtk.Box:
        actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        actions_box.set_hexpand(True)

        self.footer_hint_label = Gtk.Label(label=_("Waiting for players to join..."))
        self.footer_hint_label.add_css_class("dim-label")
        self.footer_hint_label.add_css_class("caption")
        self.footer_hint_label.set_halign(Gtk.Align.START)
        self.footer_hint_label.set_hexpand(True)
        self.footer_hint_label.set_ellipsize(Pango.EllipsizeMode.END)
        actions_box.append(self.footer_hint_label)

        start_btn_content = Adw.ButtonContent()
        start_btn_content.set_label(_("Start Game"))
        start_btn_content.set_icon_name("media-playback-start-symbolic")

        self.start_game_btn = Gtk.Button()
        self.start_game_btn.set_child(start_btn_content)
        self.start_game_btn.add_css_class("pill")
        self.start_game_btn.add_css_class("suggested-action")
        self.start_game_btn.set_sensitive(False)
        self._start_btn_handler_id = self.start_game_btn.connect("clicked", self.on_start_game)
        actions_box.append(self.start_game_btn)

        return actions_box

    def connect_to_server(self):
        self._disconnected_by_user = False
        self._reconnect_attempt = 0
        self.client.connect()

    def reconnect_allowing_version_mismatch(self):
        if self._disconnected_by_user or self.lobby.connected:
            return
        self._cancel_reconnect_timer()
        self._reconnect_attempt = 0
        self._reconnect_in_progress = True
        self.client.connect(
            join_rules=self._saved_rules,
            allow_version_mismatch=True,
            open_timeout=self.RECONNECT_OPEN_TIMEOUT,
        )

    def disconnect(self):
        self._disconnected_by_user = True
        self._reconnect_in_progress = False
        self._reconnect_attempt = 0
        self._cancel_reconnect_timer()
        self._close_rules_dialog()
        self.client.disconnect()
        self.callbacks = RoomCallbacks()
        self.insert_action_group("lobby", None)
        if self._rules_btn_handler_id is not None:
            self.rules_btn.disconnect(self._rules_btn_handler_id)
            self._rules_btn_handler_id = None
        if self._start_btn_handler_id is not None:
            self.start_game_btn.disconnect(self._start_btn_handler_id)
            self._start_btn_handler_id = None
        self.players_panel.clear()
        self.chat_panel.set_on_send(None)
        self.chat_panel.clear()

    def _cancel_reconnect_timer(self):
        if self._reconnect_timer_id is not None:
            GLib.source_remove(self._reconnect_timer_id)
            self._reconnect_timer_id = None

    def _schedule_reconnect(self):
        if (
            self._disconnected_by_user
            or self.lobby.connected
            or self._reconnect_in_progress
            or self._reconnect_timer_id is not None
        ):
            return
        delay = min(
            self.RECONNECT_MAX_INTERVAL_SECONDS,
            self.RECONNECT_INTERVAL_SECONDS * (2 ** self._reconnect_attempt),
        )
        self._reconnect_attempt += 1
        self._reconnect_timer_id = GLib.timeout_add_seconds(
            delay,
            self._on_reconnect_timer,
        )

    def _on_reconnect_timer(self) -> bool:
        self._reconnect_timer_id = None
        if (
            self._disconnected_by_user
            or self.lobby.connected
            or self._reconnect_in_progress
        ):
            return False
        self._reconnect_in_progress = True
        self.client.connect(
            join_rules=self._saved_rules,
            open_timeout=self.RECONNECT_OPEN_TIMEOUT,
        )
        return False

    def _close_rules_dialog(self):
        if self._rules_dialog is not None:
            dialog = self._rules_dialog
            self._rules_dialog = None
            dialog.close()

    def on_rules_clicked(self, _button):
        if self._rules_dialog is not None:
            return
        root = self.get_root()
        parent = root if isinstance(root, Gtk.Window) else self

        def _on_save(selected_rules: dict[str, Any]):
            if selected_rules != self.lobby.rules:
                self.client.send_set_rules(selected_rules)

        self._rules_dialog = RoomRulesDialog(
            parent=parent,
            initial_rules=self.lobby.rules,
            can_edit=self.lobby.can_manage_lobby(),
            on_save=_on_save,
            on_reset=self.client.send_reset_rules,
            on_error=lambda msg: self._append_system_message(msg, is_error=True),
            on_closed=lambda: setattr(self, "_rules_dialog", None),
        )

    def on_start_game(self, _button):
        if self.lobby.human_players_count() >= 2:
            self.client.send_start()

    def on_add_custom_computer(self, _button):
        root = self.get_root()
        parent = root if isinstance(root, Gtk.Window) else None
        show_add_custom_computer_dialog(
            parent=parent,
            on_add_by_name=lambda name, difficulty: self.client.send_add_computer(
                name=name,
                difficulty=difficulty,
            ),
            on_add_by_count=lambda count, difficulty: self.client.send_add_computer(
                count=count,
                difficulty=difficulty,
            ),
        )

    def _handle_join_succeeded(
        self,
        initial_messages: list[str],
        is_new_room: bool,
        initial_rules: dict[str, Any],
    ):
        is_reconnect = self._has_joined_once
        self._has_joined_once = True
        self._reconnect_in_progress = False
        self._reconnect_attempt = 0
        self._cancel_reconnect_timer()

        if not is_reconnect:
            if self.callbacks.on_join_success is not None:
                self.callbacks.on_join_success(is_new_room, initial_rules)
            self._set_connected(True)
            for raw_message in initial_messages:
                self._handle_message(raw_message)
            return

        saved_rules = self._saved_rules
        saved_computers = list(self._saved_computers)
        self._saved_rules = None
        self._saved_computers = []

        self._set_connected(True)
        self._append_system_message(
            _("Reconnected to the server"),
            is_error=False,
            notify=False,
        )
        for raw_message in initial_messages:
            self._handle_message(raw_message)

        if is_new_room:
            if saved_rules is not None and self.lobby.rules != saved_rules:
                self.client.send_set_rules(saved_rules)
            for comp_name, comp_difficulty in saved_computers:
                self.client.send_add_computer(
                    name=comp_name,
                    difficulty=comp_difficulty,
                )

    def _handle_join_failed(self, message: str):
        if self._has_joined_once:
            self._reconnect_in_progress = False
            if not self._disconnected_by_user and not self.lobby.connected:
                self._schedule_reconnect()
            return
        if self.callbacks.on_join_failed is not None:
            self.callbacks.on_join_failed(message)

    def _handle_version_mismatch(self, server_version: Optional[str]):
        self._reconnect_in_progress = False
        self._cancel_reconnect_timer()
        if self.callbacks.on_version_mismatch is not None:
            self.callbacks.on_version_mismatch(server_version)

    def _sync_rules_button_style(self):
        if self.lobby.has_custom_rules():
            self.rules_btn.add_css_class("lobby-rules-custom")
        else:
            self.rules_btn.remove_css_class("lobby-rules-custom")

    def _handle_message(self, raw_message: str):
        outcome = self.lobby.handle_raw_message(raw_message)
        cb = self.callbacks

        if outcome.rules_update is not None:
            prev_rules, new_rules = outcome.rules_update
            if self._rules_dialog is not None:
                self._rules_dialog.sync_rules(prev_rules, new_rules)
            self._sync_rules_button_style()

        if outcome.close_rules_dialog:
            self._close_rules_dialog()
        if outcome.players_changed:
            self._update_players()
        if outcome.game_state is not None and cb.on_game_state is not None:
            cb.on_game_state(outcome.game_state)
        if outcome.game_play is not None and cb.on_game_play is not None:
            cb.on_game_play(*outcome.game_play)
        if outcome.game_event is not None and cb.on_game_event is not None:
            cb.on_game_event(outcome.game_event)
        if outcome.chat_message is not None:
            self._append_chat_message(*outcome.chat_message)
        if outcome.system_message is not None:
            text, is_error, notify = outcome.system_message
            self._append_system_message(text, is_error=is_error, notify=notify)
        if outcome.game_info is not None and cb.on_game_info is not None:
            cb.on_game_info(outcome.game_info)
        if outcome.game_error is not None and cb.on_game_error is not None:
            cb.on_game_error(outcome.game_error)

    def _refresh_controls(self):
        can_manage_lobby = self.lobby.can_manage_lobby()
        has_enough_humans = self.lobby.human_players_count() >= 2
        self.chat_panel.set_connected(self.lobby.connected)
        self.players_panel.set_can_manage(can_manage_lobby)
        self.start_game_btn.set_sensitive(can_manage_lobby and has_enough_humans)
        if self._rules_dialog is not None:
            self._rules_dialog.set_editable(can_manage_lobby)

    def _update_players(self):
        players = self.lobby.players
        self.players_panel.update_players(players, can_manage=self.lobby.can_manage_lobby())

        if not players:
            self.footer_hint_label.set_label(_("Waiting for players to join..."))
        elif self.lobby.human_players_count() < 2:
            self.footer_hint_label.set_label(_("Waiting for at least 2 human players to start"))
        else:
            player_count = len(players)
            self.footer_hint_label.set_label(
                _n(
                    "{count} player ready in room",
                    "{count} players ready in room",
                    player_count,
                ).format(count=player_count)
            )
        self._refresh_controls()

    def _emit_chat_activity(self, payload: dict[str, Any]):
        if self.callbacks.on_chat_activity is not None:
            self.callbacks.on_chat_activity(payload)

    def _append_chat_message(self, sender: str, text: str):
        is_own = sender.lower() == self.player_name
        timestamp = datetime.now().strftime("%H:%M")
        self.chat_panel.append_chat_message(
            sender=sender,
            text=text,
            is_own=is_own,
            timestamp=timestamp,
        )
        self._emit_chat_activity({
            "kind": "chat",
            "sender": sender,
            "text": text,
            "is_own": is_own,
            "is_error": False,
            "notify": True,
            "timestamp": timestamp,
        })

    def _append_system_message(self, message: str, is_error: bool = False, notify: bool = True):
        self.chat_panel.append_system_message(message=message, is_error=is_error)
        self._emit_chat_activity({
            "kind": "system",
            "sender": None,
            "text": message,
            "is_own": False,
            "is_error": is_error,
            "notify": notify,
            "timestamp": datetime.now().strftime("%H:%M"),
        })

    def _handle_disconnected(self):
        if self._disconnected_by_user:
            return
        self._saved_rules = dict(self.lobby.rules)
        self._saved_computers = [
            (str(player["name"]), player.get("ai_difficulty"))
            for player in self.lobby.players
            if player.get("is_computer")
        ]
        self.lobby.game_active = False
        self._append_system_message(
            _("Lost connection to the server"),
            is_error=True,
            notify=False,
        )
        self._set_connected(False)
        self._schedule_reconnect()

    def _set_connected(self, connected: bool):
        self.lobby.connected = connected
        for css_class in self.STATUS_CLASSES:
            self.status_pill.remove_css_class(css_class)
        if connected:
            self.status_pill.add_css_class("status-connected")
            self.status_label.set_text(_("Connected"))
        else:
            self.status_pill.add_css_class("status-disconnected")
            self.status_label.set_text(_("Disconnected"))
        self._refresh_controls()
        if self.callbacks.on_connection_changed is not None:
            self.callbacks.on_connection_changed(connected)

    def _show_connection_error(self, message: str):
        error_message = _("Connection error: {message}").format(message=message)
        self._append_system_message(error_message, is_error=True)
        if self.callbacks.on_connection_error is not None:
            self.callbacks.on_connection_error(error_message)

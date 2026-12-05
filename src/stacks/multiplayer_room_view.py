import json
from datetime import datetime
from typing import Any, Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GLib
from stackslib.enums import CardColor
from stackslib.game import Card
from .chat_popover import create_chat_message_row, create_system_message_row
from .i18n import _
from .multiplayer_client import (
    MultiplayerClient,
    parse_server_uri,
    should_notify_info,
    should_show_info_in_chat,
    translate_server_error,
    translate_server_info,
)


class MultiplayerRoomView(Gtk.Box):
    STATUS_CLASSES = ("status-connecting", "status-connected", "status-disconnected")

    def __init__(
        self,
        server_uri: str,
        player_name: str,
        room_name: str,
        on_join_success: Optional[Callable[[], None]] = None,
        on_join_failed: Optional[Callable[[str], None]] = None,
        on_connection_error: Optional[Callable[[str], None]] = None,
        on_connection_changed: Optional[Callable[[bool], None]] = None,
        on_chat_activity: Optional[Callable[[dict[str, Any]], None]] = None,
        on_game_state: Optional[Callable[[dict[str, Any]], None]] = None,
        on_game_play: Optional[Callable[[str, dict[str, Any]], None]] = None,
        on_game_event: Optional[Callable[[dict[str, Any]], None]] = None,
        on_game_info: Optional[Callable[[str], None]] = None,
        on_game_error: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        self.set_margin_top(16)
        self.set_margin_bottom(16)
        self.set_margin_start(16)
        self.set_margin_end(16)

        self.server_uri = server_uri
        self.player_name = player_name.lower()
        self.room_name = room_name or "main"
        self.on_join_success = on_join_success
        self.on_join_failed = on_join_failed
        self.on_connection_error = on_connection_error
        self.on_connection_changed = on_connection_changed
        self.on_chat_activity = on_chat_activity
        self.on_game_state = on_game_state
        self.on_game_play = on_game_play
        self.on_game_event = on_game_event
        self.on_game_info = on_game_info
        self.on_game_error = on_game_error

        self.connected = False
        self._game_active = False
        self._lobby_players: list[dict[str, Any]] = []

        self.client = MultiplayerClient(
            server_uri=self.server_uri,
            player_name=self.player_name,
            room_name=self.room_name,
            on_join_succeeded=self._handle_join_succeeded,
            on_join_failed=self._handle_join_failed,
            on_raw_message=self._handle_message,
            on_disconnected=lambda: self._set_connected(False),
            on_connection_error=self._show_connection_error,
            on_send_error=lambda msg: self._append_system_message(msg, is_error=True),
        )

        self._build_layout()
        self._update_players([])

    def _build_layout(self):
        self.append(self._build_header_card())

        content_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        content_box.set_vexpand(True)
        content_box.append(self._build_players_panel())
        content_box.append(self._build_chat_card())
        self.append(content_box)

        self.append(self._build_actions_bar())

    def _build_header_card(self) -> Gtk.Box:
        header_card = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        header_card.add_css_class("card")
        header_card.add_css_class("lobby-header-card")

        room_avatar = Adw.Avatar.new(44, self.room_name, True)
        header_card.append(room_avatar)

        room_info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        room_info_box.set_hexpand(True)
        room_info_box.set_valign(Gtk.Align.CENTER)

        room_title_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        room_title_row.set_valign(Gtk.Align.CENTER)

        title_label = Gtk.Label(label=f"#{self.room_name}")
        title_label.add_css_class("title-2")
        title_label.set_halign(Gtk.Align.START)
        room_title_row.append(title_label)

        user_pill = Gtk.Label(label=f"@{self.player_name}")
        user_pill.add_css_class("lobby-user-pill")
        user_pill.set_valign(Gtk.Align.CENTER)
        room_title_row.append(user_pill)
        room_info_box.append(room_title_row)

        server_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        server_row.set_valign(Gtk.Align.CENTER)

        server_icon = Gtk.Image.new_from_icon_name("network-server-symbolic")
        server_icon.set_pixel_size(14)
        server_icon.add_css_class("dim-label")
        server_row.append(server_icon)

        host, port = parse_server_uri(self.server_uri)
        server_text = f"{host}:{port}" if port else host
        server_label = Gtk.Label(label=server_text)
        server_label.add_css_class("dim-label")
        server_label.add_css_class("caption")
        server_label.add_css_class("monospace")
        server_label.set_halign(Gtk.Align.START)
        server_row.append(server_label)
        room_info_box.append(server_row)

        header_card.append(room_info_box)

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

    def _build_players_panel(self) -> Gtk.Box:
        players_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        players_panel.set_size_request(260, -1)

        players_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        players_header.set_margin_start(4)
        players_header.set_margin_end(4)

        players_icon = Gtk.Image.new_from_icon_name("system-users-symbolic")
        players_icon.set_pixel_size(16)
        players_icon.add_css_class("dim-label")
        players_header.append(players_icon)

        players_title = Gtk.Label(label=_("Players"))
        players_title.add_css_class("heading")
        players_title.set_halign(Gtk.Align.START)
        players_title.set_hexpand(True)
        players_header.append(players_title)

        self.players_count_pill = Gtk.Label(label="0")
        self.players_count_pill.add_css_class("lobby-count-pill")
        self.players_count_pill.add_css_class("numeric")
        players_header.append(self.players_count_pill)
        players_panel.append(players_header)

        players_scroll = Gtk.ScrolledWindow()
        players_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        players_scroll.set_vexpand(True)

        self.players_list = Gtk.ListBox()
        self.players_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.players_list.add_css_class("boxed-list")
        self.players_list.set_valign(Gtk.Align.START)
        players_scroll.set_child(self.players_list)
        players_panel.append(players_scroll)

        return players_panel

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

        self.chat_scroll = Gtk.ScrolledWindow()
        self.chat_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.chat_scroll.set_hexpand(True)
        self.chat_scroll.set_vexpand(True)

        self.chat_messages_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.chat_messages_box.add_css_class("lobby-chat-messages")
        self.chat_messages_box.set_valign(Gtk.Align.END)
        self.chat_scroll.set_child(self.chat_messages_box)
        chat_card.append(self.chat_scroll)

        chat_card.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        chat_input_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        chat_input_box.add_css_class("lobby-chat-input")

        self.chat_entry = Gtk.Entry()
        self.chat_entry.set_placeholder_text(_("Write a message..."))
        self.chat_entry.set_hexpand(True)
        self.chat_entry.connect("activate", self.on_send_chat)
        chat_input_box.append(self.chat_entry)

        self.send_btn = Gtk.Button(icon_name="mail-send-symbolic")
        self.send_btn.set_tooltip_text(_("Send"))
        self.send_btn.add_css_class("suggested-action")
        self.send_btn.add_css_class("circular")
        self.send_btn.set_sensitive(False)
        self.send_btn.connect("clicked", self.on_send_chat)
        chat_input_box.append(self.send_btn)
        chat_card.append(chat_input_box)

        return chat_card

    def _build_actions_bar(self) -> Gtk.Box:
        actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        actions_box.set_hexpand(True)

        self.footer_hint_label = Gtk.Label(label=_("Waiting for players to join..."))
        self.footer_hint_label.add_css_class("dim-label")
        self.footer_hint_label.add_css_class("caption")
        self.footer_hint_label.set_halign(Gtk.Align.START)
        self.footer_hint_label.set_hexpand(True)
        actions_box.append(self.footer_hint_label)

        start_btn_content = Adw.ButtonContent()
        start_btn_content.set_label(_("Start Game"))
        start_btn_content.set_icon_name("media-playback-start-symbolic")

        self.start_game_btn = Gtk.Button()
        self.start_game_btn.set_child(start_btn_content)
        self.start_game_btn.add_css_class("pill")
        self.start_game_btn.add_css_class("suggested-action")
        self.start_game_btn.set_sensitive(False)
        self.start_game_btn.connect("clicked", self.on_start_game)
        actions_box.append(self.start_game_btn)

        return actions_box

    def connect_to_server(self):
        self.client.connect()

    def disconnect(self):
        self.client.disconnect()

    def on_start_game(self, _button):
        self.client.send_start()

    def on_send_chat(self, _widget):
        text = self.chat_entry.get_text().strip()
        if not text:
            return
        self.chat_entry.set_text("")
        self.send_chat_message(text)

    def send_chat_message(self, text: str):
        self.client.send_chat(text)

    def send_play_card(self, card: Card, color: Optional[CardColor] = None):
        self.client.send_play_card(card, color)

    def send_draw_card(self):
        self.client.send_draw_card()

    def send_pass_turn(self):
        self.client.send_pass_turn()

    def _handle_join_succeeded(self, first_raw_message: str):
        if self.on_join_success is not None:
            self.on_join_success()
        self._set_connected(True)
        self._handle_message(first_raw_message)

    def _handle_join_failed(self, message: str):
        if self.on_join_failed is not None:
            self.on_join_failed(message)

    def _set_lobby_players(self, players: list[dict[str, Any]]):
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
            deduped.append({"name": name})
        self._lobby_players = deduped
        self._update_players(self._lobby_players)

    def _merge_inactive_state_players(self, state: dict[str, Any]):
        merged: list[dict[str, Any]] = []
        seen: set[str] = set()

        def add_name(raw_name: Any):
            name = str(raw_name or "").strip()
            if not name:
                return
            key = name.lower()
            if key not in seen:
                seen.add(key)
                merged.append({"name": name})

        for player in state.get("players") or []:
            add_name(player.get("name"))
        for player in self._lobby_players:
            add_name(player.get("name"))
        you_info = state.get("you") or {}
        add_name(you_info.get("name") or self.player_name)

        self._lobby_players = merged
        self._update_players(self._lobby_players)

    def _sync_lobby_players_from_info(self, text: str):
        stripped = text.strip()
        joined_suffix = f" joined {self.room_name}."
        left_suffix = f" left {self.room_name}."

        if stripped.endswith(joined_suffix):
            name = stripped[: -len(joined_suffix)].strip()
            if name and not any(p["name"].lower() == name.lower() for p in self._lobby_players):
                self._lobby_players.append({"name": name})
                self._update_players(self._lobby_players)
        elif stripped.endswith(left_suffix):
            name = stripped[: -len(left_suffix)].strip()
            if name:
                new_players = [
                    p for p in self._lobby_players if p["name"].lower() != name.lower()
                ]
                if len(new_players) != len(self._lobby_players):
                    self._lobby_players = new_players
                    self._update_players(self._lobby_players)

    def _handle_message(self, raw_message: str):
        try:
            message = json.loads(raw_message)
        except json.JSONDecodeError:
            self._append_system_message(_("Server sent invalid data."), is_error=True)
            return

        message_type = message.get("type")
        if message_type == "lobby":
            self._game_active = False
            self._set_lobby_players(message.get("players", []))
        elif message_type == "state":
            state = message.get("state", {})
            is_active = bool(state.get("active"))
            if is_active:
                self._set_lobby_players(state.get("players", []))
                if not self._game_active:
                    self._game_active = True
            else:
                self._game_active = False
                self._merge_inactive_state_players(state)
            if self.on_game_state is not None:
                self.on_game_state(state)
        elif message_type == "play":
            if self.on_game_play is not None:
                self.on_game_play(
                    str(message.get("player", "")),
                    message.get("card") or {},
                )
        elif message_type == "event":
            if self.on_game_event is not None:
                self.on_game_event(message.get("event") or {})
        elif message_type == "chat":
            self._append_chat_message(
                sender=str(message.get("player", "")),
                text=str(message.get("message", "")),
            )
        elif message_type == "info":
            text = str(message.get("message", ""))
            self._sync_lobby_players_from_info(text)
            if should_show_info_in_chat(text):
                self._append_system_message(
                    translate_server_info(text, self.room_name),
                    notify=should_notify_info(text),
                )
            if self.on_game_info is not None:
                self.on_game_info(text)
        elif message_type == "error":
            text = translate_server_error(str(message.get("message", "")))
            self._append_system_message(text, is_error=True)
            if self.on_game_error is not None:
                self.on_game_error(text)

    def _update_players(self, players: list[dict[str, Any]]):
        row = self.players_list.get_first_child()
        while row is not None:
            next_row = row.get_next_sibling()
            self.players_list.remove(row)
            row = next_row

        self.players_count_pill.set_label(str(len(players)))

        if not players:
            empty_row = Adw.ActionRow()
            empty_row.set_title(_("No players"))
            empty_row.set_subtitle(_("Waiting for players to join..."))
            empty_row.set_activatable(False)
            self.players_list.append(empty_row)
            self.footer_hint_label.set_label(_("Waiting for players to join..."))
            return

        if len(players) < 2:
            self.footer_hint_label.set_label(_("Waiting for at least 2 players to start"))
        else:
            self.footer_hint_label.set_label(
                _("{count} players ready in room").format(count=len(players))
            )

        for player in players:
            name = str(player.get("name", ""))
            is_self = name.lower() == self.player_name

            action_row = Adw.ActionRow()
            action_row.set_use_markup(False)
            action_row.set_title(name)
            action_row.set_activatable(False)

            avatar = Adw.Avatar.new(32, name, True)
            action_row.add_prefix(avatar)

            if is_self:
                you_pill = Gtk.Label(label=_("You"))
                you_pill.set_valign(Gtk.Align.CENTER)
                you_pill.add_css_class("lobby-you-pill")
                action_row.add_suffix(you_pill)

            self.players_list.append(action_row)

    def _append_chat_message(self, sender: str, text: str):
        is_own = sender.lower() == self.player_name
        timestamp = datetime.now().strftime("%H:%M")

        row_box = create_chat_message_row(
            sender=sender,
            text=text,
            is_own=is_own,
            timestamp=timestamp,
            max_width_chars=44,
        )
        self.chat_messages_box.append(row_box)
        GLib.idle_add(self._scroll_chat_bottom)
        if self.on_chat_activity is not None:
            self.on_chat_activity({
                "kind": "chat",
                "sender": sender,
                "text": text,
                "is_own": is_own,
                "is_error": False,
                "notify": True,
                "timestamp": timestamp,
            })

    def _append_system_message(self, message: str, is_error: bool = False, notify: bool = True):
        pill = create_system_message_row(message=message, is_error=is_error)
        self.chat_messages_box.append(pill)
        GLib.idle_add(self._scroll_chat_bottom)
        if self.on_chat_activity is not None:
            self.on_chat_activity({
                "kind": "system",
                "sender": None,
                "text": message,
                "is_own": False,
                "is_error": is_error,
                "notify": notify,
                "timestamp": datetime.now().strftime("%H:%M"),
            })

    def _scroll_chat_bottom(self) -> bool:
        adj = self.chat_scroll.get_vadjustment()
        adj.set_value(max(adj.get_lower(), adj.get_upper() - adj.get_page_size()))
        return False

    def _set_connected(self, connected: bool):
        self.connected = connected
        for css_class in self.STATUS_CLASSES:
            self.status_pill.remove_css_class(css_class)
        if connected:
            self.status_pill.add_css_class("status-connected")
            self.status_label.set_text(_("Connected"))
        else:
            self.status_pill.add_css_class("status-disconnected")
            self.status_label.set_text(_("Disconnected"))
        self.send_btn.set_sensitive(connected)
        self.start_game_btn.set_sensitive(connected)
        if self.on_connection_changed is not None:
            self.on_connection_changed(connected)

    def _show_connection_error(self, message: str):
        error_message = _("Connection error: {message}").format(message=message)
        self._append_system_message(error_message, is_error=True)
        if self.on_connection_error is not None:
            self.on_connection_error(error_message)

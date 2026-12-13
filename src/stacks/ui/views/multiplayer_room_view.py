from dataclasses import dataclass
from datetime import datetime
from typing import Any, Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, Gio
from ...game.difficulty import ai_difficulty_css_class, format_ai_difficulty
from ...i18n import _, _n
from ...multiplayer.client import MultiplayerClient, parse_server_uri
from ...multiplayer.lobby import LobbyState
from ...settings import AI_DIFFICULTY_OPTIONS, DEFAULT_AI_DIFFICULTY
from ..widgets.chat_popover import ChatPanel
from ..widgets.room_dialogs import RoomRulesDialog, show_add_custom_computer_dialog


@dataclass
class RoomCallbacks:
    on_join_success: Optional[Callable[[bool, dict[str, Any]], None]] = None
    on_join_failed: Optional[Callable[[str], None]] = None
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

    def __init__(
        self,
        server_uri: str,
        player_name: str,
        room_name: str,
        callbacks: Optional[RoomCallbacks] = None,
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

        self._remove_computer_buttons: list[Gtk.Button] = []
        self._rules_dialog: Optional[RoomRulesDialog] = None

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
        header_card.append(Adw.Avatar.new(44, self.room_name, True))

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
        server_label = Gtk.Label(label=f"{host}:{port}" if port else host)
        for cls in ("dim-label", "caption", "monospace"):
            server_label.add_css_class(cls)
        server_label.set_halign(Gtk.Align.START)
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
        self.rules_btn.connect("clicked", self.on_rules_clicked)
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

    def _build_players_panel(self) -> Gtk.Box:
        players_panel = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        players_panel.set_size_request(270, -1)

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

        computer_menu = Gio.Menu()
        difficulty_section = Gio.Menu()
        for difficulty in AI_DIFFICULTY_OPTIONS:
            label = format_ai_difficulty(difficulty) or difficulty.capitalize()
            difficulty_section.append(label, f"lobby.add-computer-{difficulty}")
        computer_menu.append_section(_("AI difficulty"), difficulty_section)

        custom_section = Gio.Menu()
        custom_section.append(_("Custom…"), "lobby.add-custom-computer")
        computer_menu.append_section(None, custom_section)

        add_bot_content = Adw.ButtonContent()
        add_bot_content.set_icon_name("list-add-symbolic")
        add_bot_content.set_label(_("Add Computer"))

        self.add_computer_btn = Adw.SplitButton()
        self.add_computer_btn.set_child(add_bot_content)
        self.add_computer_btn.set_menu_model(computer_menu)
        self.add_computer_btn.set_hexpand(True)
        self.add_computer_btn.set_sensitive(False)
        self.add_computer_btn.set_tooltip_text(_("Add a computer player to the room"))
        if hasattr(self.add_computer_btn, "set_dropdown_tooltip"):
            self.add_computer_btn.set_dropdown_tooltip(
                _("Choose AI difficulty or custom options")
            )
        self.add_computer_btn.connect(
            "clicked",
            lambda _b: self.client.send_add_computer(difficulty=DEFAULT_AI_DIFFICULTY),
        )
        players_panel.append(self.add_computer_btn)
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
        self._close_rules_dialog()
        self.client.disconnect()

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
        if self.callbacks.on_join_success is not None:
            self.callbacks.on_join_success(is_new_room, initial_rules)
        self._set_connected(True)
        for raw_message in initial_messages:
            self._handle_message(raw_message)

    def _handle_join_failed(self, message: str):
        if self.callbacks.on_join_failed is not None:
            self.callbacks.on_join_failed(message)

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
        self.add_computer_btn.set_sensitive(can_manage_lobby)
        self.start_game_btn.set_sensitive(can_manage_lobby and has_enough_humans)
        for btn in self._remove_computer_buttons:
            btn.set_sensitive(can_manage_lobby)
        if self._rules_dialog is not None:
            self._rules_dialog.set_editable(can_manage_lobby)

    def _build_player_row(self, player: dict[str, Any]) -> Adw.ActionRow:
        name = str(player.get("name", ""))
        is_computer = bool(player.get("is_computer", False))
        is_self = not is_computer and name.lower() == self.player_name
        ai_difficulty = player.get("ai_difficulty") if is_computer else None
        difficulty_label = format_ai_difficulty(ai_difficulty) if is_computer else None

        action_row = Adw.ActionRow()
        action_row.set_use_markup(False)
        action_row.set_title(name)
        action_row.set_activatable(False)

        avatar = Adw.Avatar.new(32, name, not is_computer)
        if is_computer:
            avatar.set_icon_name("computer-symbolic")
        action_row.add_prefix(avatar)

        if is_self:
            you_pill = Gtk.Label(label=_("You"))
            you_pill.set_valign(Gtk.Align.CENTER)
            you_pill.add_css_class("lobby-you-pill")
            action_row.add_suffix(you_pill)
        elif is_computer:
            suffix_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            suffix_box.set_valign(Gtk.Align.CENTER)

            bot_pill = Gtk.Label(label=difficulty_label or _("Bot"))
            bot_pill.set_valign(Gtk.Align.CENTER)
            bot_pill.add_css_class("lobby-bot-pill")
            if difficulty_label is not None:
                diff_class = ai_difficulty_css_class(ai_difficulty)
                if diff_class is not None:
                    bot_pill.add_css_class(diff_class)
                bot_pill.set_tooltip_text(
                    _("Computer ({difficulty})").format(difficulty=difficulty_label)
                )
            suffix_box.append(bot_pill)

            remove_btn = Gtk.Button(icon_name="window-close-symbolic")
            remove_btn.set_valign(Gtk.Align.CENTER)
            remove_btn.add_css_class("flat")
            remove_btn.add_css_class("circular")
            remove_btn.set_tooltip_text(_("Remove computer"))
            remove_btn.connect(
                "clicked",
                lambda _b, n=name: self.client.send_remove_computer(name=n),
            )
            self._remove_computer_buttons.append(remove_btn)
            suffix_box.append(remove_btn)
            action_row.add_suffix(suffix_box)

        return action_row

    def _update_players(self):
        players = self.lobby.players
        for row in list(self.players_list):
            self.players_list.remove(row)
        self._remove_computer_buttons.clear()
        self.players_count_pill.set_label(str(len(players)))

        if not players:
            empty_row = Adw.ActionRow()
            empty_row.set_title(_("No players"))
            empty_row.set_subtitle(_("Waiting for players to join..."))
            empty_row.set_activatable(False)
            self.players_list.append(empty_row)
            self.footer_hint_label.set_label(_("Waiting for players to join..."))
            self._refresh_controls()
            return

        if self.lobby.human_players_count() < 2:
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

        for player in players:
            self.players_list.append(self._build_player_row(player))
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

import gi
import logging
from typing import Any, Optional

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GLib
from stackslib.exceptions import InvalidRulesError
from stackslib.game import Game, Player
from stackslib.rules import DEFAULT_RULES, normalize_rules
from ..game.stats import GameStats
from ..i18n import _
from ..multiplayer.client import build_server_uri
from .views.game_summary_view import GameSummaryView
from .views.game_view import GameView
from .views.main_view import MainView, MultiplayerRulesSetupView, SingleplayerSetupView
from .views.multiplayer_room_view import MultiplayerRoomView
from .widgets.about_dialog import show_about
from .widgets.chat_popover import ChatNotificationCard, ChatPopover

logging.basicConfig(level=logging.DEBUG)


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.set_default_size(900, 700)
        self.set_title("Stacks")
        self.game: Optional[Game] = None
        self.human_player: Optional[Player] = None
        self._initial_new_room_rules: dict[str, Any] = dict(DEFAULT_RULES)
        self._last_game_settings: dict[str, Any] = {
            "rules": dict(DEFAULT_RULES),
            "opponents": 1,
            "vs_computer": True,
            "is_multiplayer": False,
        }
        self.connect("close-request", self.on_close_request)
        self.setup_ui()

    def setup_ui(self):
        self.navigation_view = Adw.NavigationView()

        self.main_view = MainView()
        self.main_view.singleplayer_btn.connect("clicked", self.on_singleplayer_clicked)
        self.main_view.multiplayer_btn.connect("clicked", self.on_multiplayer_clicked)
        self.main_page = Adw.NavigationPage.new(self.main_view, _("Stacks"))
        self.main_page.set_tag("main")
        self.navigation_view.add(self.main_page)

        self.singleplayer_setup_view = SingleplayerSetupView()
        self.singleplayer_setup_view.new_game_btn.connect("clicked", self.on_new_game_clicked)
        self.singleplayer_setup_page = Adw.NavigationPage.new(self.singleplayer_setup_view, _("Singleplayer"))
        self.singleplayer_setup_page.set_tag("singleplayer_setup")

        self.multiplayer_rules_setup_view = MultiplayerRulesSetupView()
        self.multiplayer_rules_setup_view.create_room_btn.connect(
            "clicked", self.on_create_multiplayer_room_clicked
        )
        self.multiplayer_rules_setup_page = Adw.NavigationPage.new(
            self.multiplayer_rules_setup_view, _("Room Rules")
        )
        self.multiplayer_rules_setup_page.set_tag("multiplayer_rules_setup")

        self.multiplayer_room_slot = Adw.Bin()
        self.multiplayer_room_page = Adw.NavigationPage.new(self.multiplayer_room_slot, _("Multiplayer"))
        self.multiplayer_room_page.set_tag("multiplayer_room")
        self.multiplayer_room_page.set_can_pop(False)

        self.game_view = GameView(on_game_finished=self.show_game_summary)
        self.game_page = Adw.NavigationPage.new(self.game_view, _("Game"))
        self.game_page.set_tag("game")
        self.game_page.set_can_pop(False)

        self.game_summary_view = GameSummaryView(
            on_play_again=self.on_play_again_clicked,
            on_back_to_menu=self.on_back_to_menu_clicked,
            on_back_to_lobby=self.on_back_to_lobby_clicked,
        )
        self.game_summary_page = Adw.NavigationPage.new(self.game_summary_view, _("Game Summary"))
        self.game_summary_page.set_tag("game_summary")
        self.game_summary_page.set_can_pop(False)

        self.multiplayer_room_view: Optional[MultiplayerRoomView] = None
        self._pending_multiplayer_room: Optional[MultiplayerRoomView] = None
        self.current_page_tag = "main"

        self.back_btn = Gtk.Button()
        icon = Gtk.Image.new_from_icon_name("go-previous-symbolic")
        self.back_btn.set_child(icon)
        self.back_btn.set_valign(Gtk.Align.CENTER)
        self.back_btn.set_tooltip_text(_("Back to Menu"))
        self.back_btn.connect("clicked", self.on_back_clicked)
        self.back_btn.set_visible(False)

        self.leave_lobby_btn = Gtk.Button(label=_("Leave lobby"))
        self.leave_lobby_btn.set_valign(Gtk.Align.CENTER)
        self.leave_lobby_btn.connect("clicked", self.on_leave_lobby_clicked)
        self.leave_lobby_btn.set_visible(False)

        self.leave_game_btn = Gtk.Button(label=_("Leave game"))
        self.leave_game_btn.set_valign(Gtk.Align.CENTER)
        self.leave_game_btn.connect("clicked", self.on_leave_game_clicked)
        self.leave_game_btn.set_visible(False)

        self.chat_popover = ChatPopover()
        self.chat_popover.connect("notify::visible", self.on_chat_popover_visible_changed)

        chat_icon_overlay = Gtk.Overlay()
        chat_icon = Gtk.Image.new_from_icon_name("chat-message-new-symbolic")
        chat_icon_overlay.set_child(chat_icon)

        self.chat_unread_dot = Gtk.Box()
        self.chat_unread_dot.add_css_class("chat-unread-dot")
        self.chat_unread_dot.set_halign(Gtk.Align.END)
        self.chat_unread_dot.set_valign(Gtk.Align.START)
        self.chat_unread_dot.set_can_target(False)
        self.chat_unread_dot.set_visible(False)
        chat_icon_overlay.add_overlay(self.chat_unread_dot)

        self.chat_menu_btn = Gtk.MenuButton()
        self.chat_menu_btn.set_child(chat_icon_overlay)
        self.chat_menu_btn.set_popover(self.chat_popover)
        self.chat_menu_btn.set_valign(Gtk.Align.CENTER)
        self.chat_menu_btn.set_tooltip_text(_("Chat"))
        self.chat_menu_btn.add_css_class("image-button")
        self.chat_menu_btn.set_visible(False)

        info_btn = Gtk.Button(icon_name="dialog-information-symbolic")
        info_btn.set_valign(Gtk.Align.CENTER)
        info_btn.set_tooltip_text(_("About"))
        info_btn.connect("clicked", self.on_info_clicked)

        self.header_bar = Adw.HeaderBar()
        self.header_bar.pack_start(self.back_btn)
        self.header_bar.pack_start(self.leave_lobby_btn)
        self.header_bar.pack_start(self.leave_game_btn)
        self.header_bar.pack_end(info_btn)
        self.header_bar.pack_end(self.chat_menu_btn)
        self.navigation_view.connect("notify::visible-page", self.on_visible_page_changed)
        self.navigation_view.connect("popped", self.on_page_popped)

        content_overlay = Gtk.Overlay()
        content_overlay.set_child(self.navigation_view)

        self.chat_notification = ChatNotificationCard(
            on_activate=self.on_chat_notification_clicked
        )
        content_overlay.add_overlay(self.chat_notification)

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(self.header_bar)
        toolbar_view.set_content(content_overlay)

        self.set_content(toolbar_view)

    def _is_page_in_stack(self, tag: str) -> bool:
        stack = self.navigation_view.get_navigation_stack()
        for i in range(stack.get_n_items()):
            page = stack.get_item(i)
            if page is not None and page.get_tag() == tag:
                return True
        return False

    def _has_active_multiplayer_page(self) -> bool:
        return (
            self._is_page_in_stack("multiplayer_room")
            or self._is_page_in_stack("multiplayer_rules_setup")
        )

    def on_close_request(self, _window) -> bool:
        self.game_view.stop_game()
        self.disconnect_multiplayer_room()
        return False

    def on_singleplayer_clicked(self, button):
        self.navigation_view.push(self.singleplayer_setup_page)

    def on_multiplayer_clicked(self, button):
        dialog = Adw.MessageDialog()
        dialog.set_heading(_("Connect to Multiplayer"))
        dialog.set_body(_("Enter the multiplayer server and room details."))

        prefs_group = Adw.PreferencesGroup()
        prefs_group.set_margin_top(12)

        self.multiplayer_server_entry = Adw.EntryRow()
        self.multiplayer_server_entry.set_title(_("Server address"))
        self.multiplayer_server_entry.set_text("127.0.0.1")
        prefs_group.add(self.multiplayer_server_entry)

        self.multiplayer_port_spin = Adw.SpinRow()
        self.multiplayer_port_spin.set_title(_("Port"))
        self.multiplayer_port_spin.set_adjustment(
            Gtk.Adjustment(value=8765, lower=1, upper=65535, step_increment=1, page_increment=100)
        )
        self.multiplayer_port_spin.set_digits(0)
        self.multiplayer_port_spin.set_numeric(True)
        prefs_group.add(self.multiplayer_port_spin)

        self.multiplayer_name_entry = Adw.EntryRow()
        self.multiplayer_name_entry.set_title(_("Player name"))
        prefs_group.add(self.multiplayer_name_entry)

        self.multiplayer_room_entry = Adw.EntryRow()
        self.multiplayer_room_entry.set_title(_("Room name"))
        self.multiplayer_room_entry.set_text("main")
        prefs_group.add(self.multiplayer_room_entry)

        dialog.set_extra_child(prefs_group)
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("connect", _("Connect"))
        dialog.set_default_response("connect")
        dialog.set_close_response("cancel")
        dialog.set_response_appearance("connect", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_transient_for(self)
        dialog.connect("response", self.on_multiplayer_dialog_response)
        dialog.present()

    def on_new_game_clicked(self, button):
        try:
            rules = self.singleplayer_setup_view.get_rules()
        except InvalidRulesError as error:
            self.show_error(str(error))
            return
        self.start_game(
            rules=rules,
            opponents=self.singleplayer_setup_view.get_opponents_count(),
            vs_computer=True,
            is_multiplayer=False,
        )

    def on_create_multiplayer_room_clicked(self, _button):
        if self.multiplayer_room_view is None:
            return
        try:
            selected_rules = self.multiplayer_rules_setup_view.get_rules()
        except InvalidRulesError as error:
            self.show_error(str(error))
            return

        if selected_rules != self._initial_new_room_rules:
            self.multiplayer_room_view.send_set_rules(selected_rules)

        self.navigation_view.replace([self.main_page, self.multiplayer_room_page])

    def start_game(
        self,
        rules: dict[str, Any],
        opponents: int = 1,
        vs_computer: bool = True,
        is_multiplayer: bool = False,
    ):
        try:
            normalized_rules = normalize_rules(rules)
        except InvalidRulesError as error:
            self.show_error(str(error))
            return

        opponents = max(1, int(opponents))
        logging.debug(
            f"[GAME] New game started: {opponents} opponent(s), rules={normalized_rules}, "
            f"vs_computer={vs_computer}, multiplayer={is_multiplayer}"
        )

        self._last_game_settings = {
            "rules": dict(normalized_rules),
            "opponents": opponents,
            "vs_computer": vs_computer,
            "is_multiplayer": is_multiplayer,
        }

        human = Player(_("You"), is_computer=False)
        if vs_computer:
            if opponents == 1:
                ai_players = [Player(_("Computer"), is_computer=True)]
            else:
                ai_players = [
                    Player(_("Computer {number}").format(number=i), is_computer=True)
                    for i in range(1, opponents + 1)
                ]
            player_list = [human, *ai_players]
        else:
            player_list = [human] + [
                Player(_("Player {number}").format(number=i + 1), is_computer=False)
                for i in range(1, opponents + 1)
            ]

        self.human_player = player_list[0]
        self.game = Game(player_list, normalized_rules)

        self.game_view.setup_game(
            self.game,
            self.human_player,
            is_multiplayer=is_multiplayer,
            parent_window=self,
        )
        if self._is_page_in_stack("game"):
            self.navigation_view.pop_to_tag("game")
        else:
            self.navigation_view.push(self.game_page)

    def show_game_summary(self, stats: GameStats):
        self.game = None
        self.human_player = None
        self.game_summary_view.set_stats(stats)
        if self._is_page_in_stack("game_summary"):
            self.navigation_view.pop_to_tag("game_summary")
        else:
            self.navigation_view.push(self.game_summary_page)

    def on_play_again_clicked(self):
        if self._is_page_in_stack("singleplayer_setup"):
            self.navigation_view.pop_to_tag("singleplayer_setup")
        else:
            self.navigation_view.pop_to_tag("main")
        self.start_game(**self._last_game_settings)

    def on_back_to_menu_clicked(self):
        self.game_view.stop_game()
        self.game = None
        self.human_player = None
        self.navigation_view.pop_to_tag("main")

    def on_back_to_lobby_clicked(self):
        self.game_view.stop_game()
        self.game = None
        self.human_player = None
        if self._is_page_in_stack("multiplayer_room"):
            self.navigation_view.pop_to_tag("multiplayer_room")
        else:
            self.navigation_view.pop_to_tag("main")

    def on_back_clicked(self, button):
        visible_tag = self.navigation_view.get_visible_page_tag()
        if visible_tag not in ("multiplayer_room", "game", "game_summary"):
            self.navigation_view.pop()

    def on_leave_lobby_clicked(self, _button):
        dialog = Adw.MessageDialog()
        dialog.set_heading(_("Leave lobby?"))
        dialog.set_body(_("Are you sure you want to leave the lobby and disconnect from the room?"))
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("leave", _("Leave lobby"))
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.set_response_appearance("leave", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_transient_for(self)
        dialog.connect("response", self.on_leave_lobby_dialog_response)
        dialog.present()

    def on_leave_lobby_dialog_response(self, _dialog, response: str):
        if response != "leave":
            return
        self.game_view.stop_game()
        self.game = None
        self.human_player = None
        self.disconnect_multiplayer_room()
        self.navigation_view.pop_to_tag("main")

    def on_page_popped(self, _navigation_view, page: Adw.NavigationPage):
        if page.get_tag() in ("multiplayer_room", "multiplayer_rules_setup"):
            if not self._has_active_multiplayer_page():
                self.disconnect_multiplayer_room()

    def on_leave_game_clicked(self, _button):
        dialog = Adw.MessageDialog()
        dialog.set_heading(_("Leave game?"))
        if self.game_view.is_multiplayer:
            dialog.set_body(_("Are you sure you want to leave the current game and disconnect from the room?"))
        else:
            dialog.set_body(_("Are you sure you want to leave the current game?"))
        dialog.add_response("cancel", _("Cancel"))
        dialog.add_response("leave", _("Leave game"))
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        dialog.set_response_appearance("leave", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_transient_for(self)
        dialog.connect("response", self.on_leave_game_dialog_response)
        dialog.present()

    def on_leave_game_dialog_response(self, _dialog, response: str):
        if response != "leave":
            return
        is_multiplayer = self.game_view.is_multiplayer
        self.game_view.stop_game()
        self.game = None
        self.human_player = None
        if is_multiplayer:
            self.disconnect_multiplayer_room()
        self.navigation_view.pop_to_tag("main")

    def on_visible_page_changed(self, navigation_view, _param):
        if not hasattr(self, "back_btn"):
            return
        visible_page_tag = navigation_view.get_visible_page_tag()
        if (
            self.multiplayer_room_view is not None
            and not self._has_active_multiplayer_page()
        ):
            self.disconnect_multiplayer_room()
        self.current_page_tag = visible_page_tag
        self.back_btn.set_visible(
            visible_page_tag not in ("main", "multiplayer_room", "game", "game_summary")
        )
        self.leave_lobby_btn.set_visible(visible_page_tag == "multiplayer_room")
        self.leave_game_btn.set_visible(visible_page_tag == "game")

        show_chat_btn = (
            self.multiplayer_room_view is not None
            and visible_page_tag in ("game", "game_summary")
        )
        self.chat_menu_btn.set_visible(show_chat_btn)
        if not show_chat_btn:
            self.chat_popover.popdown()
            self.chat_unread_dot.set_visible(False)
            self.chat_notification.dismiss()

    def on_chat_popover_visible_changed(self, popover: ChatPopover, _param):
        if popover.get_visible():
            self.chat_unread_dot.set_visible(False)
            self.chat_notification.dismiss()
            GLib.idle_add(popover.scroll_to_bottom)
            popover.chat_entry.grab_focus()

    def on_chat_notification_clicked(self):
        if self.chat_menu_btn.get_visible():
            self.chat_menu_btn.popup()

    def on_info_clicked(self, button):
        show_about(self)

    def on_multiplayer_dialog_response(self, _dialog, response: str):
        if response != "connect":
            return

        self.multiplayer_port_spin.update()
        server_address = self.multiplayer_server_entry.get_text().strip()
        server_port = int(self.multiplayer_port_spin.get_value())
        player_name = self.multiplayer_name_entry.get_text().strip().lower()
        room_name = self.multiplayer_room_entry.get_text().strip() or "main"

        if not server_address:
            self.show_error(_("Server address is required."))
            return
        if not player_name:
            self.show_error(_("Player name is required."))
            return

        server_uri = build_server_uri(server_address, server_port)
        self.connect_to_multiplayer_room(server_uri, player_name, room_name)

    def connect_to_multiplayer_room(self, server_uri: str, player_name: str, room_name: str):
        self.disconnect_multiplayer_room()

        room_view = MultiplayerRoomView(
            server_uri,
            player_name,
            room_name,
            on_join_success=lambda is_new, rules: self._on_multiplayer_join_success(
                room_view, is_new, rules
            ),
            on_join_failed=lambda msg: self._on_multiplayer_join_failed(room_view, msg),
            on_connection_error=self.show_error,
            on_connection_changed=self.on_multiplayer_connection_changed,
            on_chat_activity=self.on_multiplayer_chat_activity,
            on_game_state=self.on_multiplayer_game_state,
            on_game_play=self.on_multiplayer_game_play,
            on_game_event=self.on_multiplayer_game_event,
            on_game_info=self.on_multiplayer_game_info,
            on_game_error=self.on_multiplayer_game_error,
        )
        self._pending_multiplayer_room = room_view
        room_view.connect_to_server()

    def _on_multiplayer_join_success(
        self,
        room_view: MultiplayerRoomView,
        is_new_room: bool,
        initial_rules: dict[str, Any],
    ):
        if self._pending_multiplayer_room is not room_view:
            room_view.disconnect()
            return
        self._pending_multiplayer_room = None
        self.multiplayer_room_view = room_view
        self.chat_popover.reset(
            room_name=room_view.room_name,
            player_name=room_view.player_name,
            on_send=room_view.send_chat_message,
        )
        self.chat_unread_dot.set_visible(False)
        self.chat_notification.dismiss()

        self.multiplayer_room_slot.set_child(room_view)
        if is_new_room:
            try:
                normalized_initial = normalize_rules(initial_rules)
            except InvalidRulesError:
                normalized_initial = dict(DEFAULT_RULES)
            self._initial_new_room_rules = normalized_initial
            self.multiplayer_rules_setup_view.configure(
                room_view.room_name, normalized_initial
            )
            if self._is_page_in_stack("multiplayer_rules_setup"):
                self.navigation_view.pop_to_tag("multiplayer_rules_setup")
            else:
                self.navigation_view.push(self.multiplayer_rules_setup_page)
        else:
            if self._is_page_in_stack("multiplayer_room"):
                self.navigation_view.pop_to_tag("multiplayer_room")
            else:
                self.navigation_view.push(self.multiplayer_room_page)

    def _on_multiplayer_join_failed(self, room_view: MultiplayerRoomView, message: str):
        if self._pending_multiplayer_room is room_view:
            self._pending_multiplayer_room = None
        self.show_error(message)

    def open_multiplayer_room(self, server_uri: str, player_name: str, room_name: str):
        self.connect_to_multiplayer_room(server_uri, player_name, room_name)
        return False

    def on_multiplayer_connection_changed(self, connected: bool):
        self.chat_popover.set_connected(connected)

    def on_multiplayer_chat_activity(self, activity: dict[str, Any]):
        kind = activity.get("kind")
        text = str(activity.get("text", ""))
        is_error = bool(activity.get("is_error", False))

        if kind == "chat":
            sender = str(activity.get("sender", ""))
            self.chat_popover.append_chat_message(
                sender=sender,
                text=text,
                timestamp=activity.get("timestamp"),
            )
        else:
            self.chat_popover.append_system_message(message=text, is_error=is_error)

        if not activity.get("notify", True):
            return
        if not self.chat_menu_btn.get_visible() or self.chat_popover.get_visible():
            return
        if kind == "chat" and activity.get("is_own"):
            return

        self.chat_unread_dot.set_visible(True)
        if kind == "chat":
            sender = str(activity.get("sender", ""))
            self.chat_notification.show_message(
                title=sender,
                body=text,
                sender=sender,
                is_error=False,
            )
        else:
            self.chat_notification.show_message(
                title=_("Error") if is_error else _("Notification"),
                body=text,
                sender=None,
                is_error=is_error,
            )

    def on_multiplayer_game_state(self, state: dict[str, Any]):
        if self.multiplayer_room_view is None:
            return

        is_active = bool(state.get("active", False))
        visible_tag = self.navigation_view.get_visible_page_tag()

        if is_active:
            if not self.game_view.is_multiplayer_active:
                self.game_view.setup_multiplayer_game(
                    on_play=self.multiplayer_room_view.send_play_card,
                    on_draw=self.multiplayer_room_view.send_draw_card,
                    on_pass=self.multiplayer_room_view.send_pass_turn,
                    parent_window=self,
                )
            if visible_tag != "game":
                if not self._is_page_in_stack("multiplayer_room"):
                    self.navigation_view.replace(
                        [self.main_page, self.multiplayer_room_page, self.game_page]
                    )
                elif self._is_page_in_stack("game"):
                    self.navigation_view.pop_to_tag("game")
                else:
                    self.navigation_view.push(self.game_page)
            self.game_view.apply_multiplayer_state(state)
        elif self.game_view.is_multiplayer_active:
            self.game_view.apply_multiplayer_state(state)

    def on_multiplayer_game_play(self, player_name: str, card_dict: dict[str, Any]):
        if self.game_view.is_multiplayer_active:
            self.game_view.handle_multiplayer_play(player_name, card_dict)

    def on_multiplayer_game_event(self, event_dict: dict[str, Any]):
        if self.game_view.is_multiplayer_active:
            self.game_view.handle_multiplayer_event(event_dict)

    def on_multiplayer_game_info(self, message: str):
        if self.game_view.is_multiplayer_active:
            self.game_view.handle_multiplayer_info(message)

    def on_multiplayer_game_error(self, message: str):
        if self.navigation_view.get_visible_page_tag() == "game":
            self.show_error(message)

    def disconnect_multiplayer_room(self):
        if self._pending_multiplayer_room is not None:
            self._pending_multiplayer_room.disconnect()
            self._pending_multiplayer_room = None
        if self.multiplayer_room_view is not None:
            self.multiplayer_room_view.disconnect()
            self.multiplayer_room_view = None
        self.chat_popover.popdown()
        self.chat_popover.set_connected(False)
        self.chat_menu_btn.set_visible(False)
        self.chat_unread_dot.set_visible(False)
        self.chat_notification.dismiss()

    def show_error(self, message: str):
        dialog = Adw.MessageDialog()
        dialog.set_heading(_("Error"))
        dialog.set_body(message)
        dialog.add_response("ok", _("OK"))
        dialog.set_transient_for(self)
        dialog.present()
        return False

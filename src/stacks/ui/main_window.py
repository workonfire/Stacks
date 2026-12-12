import gi
import logging
from typing import Any, Optional

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gdk', '4.0')

from gi.repository import Gtk, Adw, Gdk, Gio, GLib
from stackslib.exceptions import InvalidRulesError
from stackslib.game import Game, Player
from stackslib.rules import DEFAULT_RULES, normalize_rules
from ..game.stats import GameStats
from ..i18n import _
from ..settings import AppPreferences, load_app_preferences
from .multiplayer_coordinator import MultiplayerCoordinator
from .update_controller import UpdateController
from .views.game_summary_view import GameSummaryView
from .views.game_view import GameView
from .views.main_view import MainView, MultiplayerRulesSetupView, SingleplayerSetupView
from .views.multiplayer_room_view import MultiplayerRoomView
from .widgets.about_dialog import show_about
from .widgets.chat_popover import ChatNotificationCard, ChatPopover
from .widgets.dialogs import (
    show_confirm_dialog,
    show_error_dialog,
    show_multiplayer_connect_dialog,
)
from .widgets.preferences_dialog import show_preferences_dialog
from .widgets.shortcuts_dialog import show_shortcuts

logging.basicConfig(level=logging.DEBUG)


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.set_default_size(900, 700)
        self.set_title("Stacks")
        self.game: Optional[Game] = None
        self.human_player: Optional[Player] = None
        self.preferences = load_app_preferences()
        self._last_game_settings: dict[str, Any] = {
            "rules": dict(DEFAULT_RULES),
            "opponents": 1,
            "vs_computer": True,
            "is_multiplayer": False,
        }
        self.connect("close-request", self.on_close_request)
        self.setup_ui()
        self.apply_preferences(self.preferences)
        self.setup_actions()
        self.setup_shortcuts()
        self.updater.start()

    @property
    def multiplayer_room_view(self) -> Optional[MultiplayerRoomView]:
        return self.multiplayer.room_view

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

        self.game_view = GameView(
            on_game_finished=self.show_game_summary,
            preferences=self.preferences,
        )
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

        self.current_page_tag = "main"

        self.updater = UpdateController(
            parent_window=self,
            get_visible_page_tag=self.navigation_view.get_visible_page_tag,
            on_install_started=self.on_update_install_started,
        )

        self.back_btn = Gtk.Button()
        self.back_btn.set_child(Gtk.Image.new_from_icon_name("go-previous-symbolic"))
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
        chat_icon_overlay.set_child(Gtk.Image.new_from_icon_name("chat-message-new-symbolic"))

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

        menu = Gio.Menu()
        prefs_section = Gio.Menu()
        prefs_section.append(_("Preferences"), "win.preferences")
        if self.updater.supported:
            prefs_section.append(_("Check for Updates"), "win.check-updates")
        menu.append_section(None, prefs_section)

        info_section = Gio.Menu()
        info_section.append(_("Keyboard shortcuts"), "win.show-shortcuts")
        info_section.append(_("About"), "win.about")
        menu.append_section(None, info_section)

        self.menu_btn = Gtk.MenuButton()
        self.menu_btn.set_icon_name("open-menu-symbolic")
        self.menu_btn.set_menu_model(menu)
        self.menu_btn.set_primary(True)
        self.menu_btn.set_valign(Gtk.Align.CENTER)
        self.menu_btn.set_tooltip_text(_("Main Menu"))

        self.header_bar = Adw.HeaderBar()
        self.header_bar.pack_start(self.back_btn)
        self.header_bar.pack_start(self.leave_lobby_btn)
        self.header_bar.pack_start(self.leave_game_btn)
        self.header_bar.pack_end(self.menu_btn)
        self.header_bar.pack_end(self.chat_menu_btn)
        self.navigation_view.connect("notify::visible-page", self.on_visible_page_changed)
        self.navigation_view.connect("popped", self.on_page_popped)

        content_overlay = Gtk.Overlay()
        content_overlay.set_child(self.navigation_view)

        self.chat_notification = ChatNotificationCard(
            on_activate=self.on_chat_notification_clicked
        )
        content_overlay.add_overlay(self.chat_notification)

        self.multiplayer = MultiplayerCoordinator(
            parent_window=self,
            navigation_view=self.navigation_view,
            main_page=self.main_page,
            rules_setup_view=self.multiplayer_rules_setup_view,
            rules_setup_page=self.multiplayer_rules_setup_page,
            room_slot=self.multiplayer_room_slot,
            room_page=self.multiplayer_room_page,
            game_view=self.game_view,
            game_page=self.game_page,
            chat_popover=self.chat_popover,
            chat_menu_btn=self.chat_menu_btn,
            chat_unread_dot=self.chat_unread_dot,
            chat_notification=self.chat_notification,
            is_page_in_stack=self._is_page_in_stack,
            show_error=self.show_error,
        )

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(self.header_bar)
        toolbar_view.add_top_bar(self.updater.banner)
        toolbar_view.set_content(content_overlay)
        self.set_content(toolbar_view)

    def setup_actions(self):
        actions = (
            ("preferences", self.on_preferences_action),
            ("show-shortcuts", self.on_show_shortcuts_action),
            ("about", self.on_about_action),
            ("close", self.on_close_action),
            ("singleplayer", self.on_singleplayer_action),
            ("multiplayer", self.on_multiplayer_action),
            ("confirm-primary", self.on_confirm_primary_action),
            ("go-back", self.on_go_back_action),
            ("leave", self.on_leave_action),
            ("toggle-chat", self.on_toggle_chat_action),
            ("room-rules", self.on_room_rules_action),
        )
        for name, callback in actions:
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)

        if self.updater.supported:
            check_action = Gio.SimpleAction.new("check-updates", None)
            check_action.connect("activate", self.on_check_updates_action)
            self.add_action(check_action)
            self.updater.bind_check_action(check_action)

    def setup_shortcuts(self):
        key_controller = Gtk.EventControllerKey()
        key_controller.connect("key-pressed", self.on_key_pressed)
        self.add_controller(key_controller)

    def _has_open_dialog(self) -> bool:
        if hasattr(self, "get_visible_dialog") and self.get_visible_dialog() is not None:
            return True
        return self.game_view.has_active_color_dialog()

    def _is_editable_focused(self) -> bool:
        focus = self.get_focus()
        if focus is None:
            return False
        if isinstance(focus, (Gtk.Editable, Gtk.TextView, Gtk.Text)):
            return True
        return focus.get_ancestor(Gtk.Editable) is not None

    def apply_preferences(self, preferences: AppPreferences):
        self.preferences = preferences
        if preferences.colorblind_mode:
            self.add_css_class("colorblind-mode")
        else:
            self.remove_css_class("colorblind-mode")
        self.game_view.set_preferences(preferences)

    def on_preferences_action(self, _action, _param):
        if not self._has_open_dialog():
            show_preferences_dialog(
                parent=self,
                preferences=self.preferences,
                on_preferences_changed=self.apply_preferences,
                updater=self.updater,
            )

    def on_show_shortcuts_action(self, _action, _param):
        if not self._has_open_dialog():
            show_shortcuts(self)

    def on_about_action(self, _action, _param):
        show_about(self)

    def on_check_updates_action(self, _action, _param):
        self.updater.check_for_updates(manual=True)

    def on_update_install_started(self):
        self.updater.shutdown()
        self.game_view.stop_game()
        self.disconnect_multiplayer_room()
        app = self.get_application()
        if app is not None:
            app.quit()
        else:
            self.close()

    def on_close_action(self, _action, _param):
        self.close()

    def on_singleplayer_action(self, _action, _param):
        if not self._has_open_dialog() and self.navigation_view.get_visible_page_tag() == "main":
            self.on_singleplayer_clicked(self.main_view.singleplayer_btn)

    def on_multiplayer_action(self, _action, _param):
        if not self._has_open_dialog() and self.navigation_view.get_visible_page_tag() == "main":
            self.on_multiplayer_clicked(self.main_view.multiplayer_btn)

    def on_confirm_primary_action(self, _action, _param):
        if self._has_open_dialog() or self.chat_popover.get_visible():
            return
        visible_tag = self.navigation_view.get_visible_page_tag()
        if visible_tag == "singleplayer_setup":
            self.on_new_game_clicked(self.singleplayer_setup_view.new_game_btn)
        elif visible_tag == "multiplayer_rules_setup":
            self.on_create_multiplayer_room_clicked(
                self.multiplayer_rules_setup_view.create_room_btn
            )
        elif visible_tag == "multiplayer_room":
            room = self.multiplayer_room_view
            if room is not None and room.start_game_btn.get_sensitive():
                room.on_start_game(room.start_game_btn)
        elif visible_tag == "game_summary":
            if self.game_summary_view.play_again_btn is not None:
                self.on_play_again_clicked()
            elif self.game_summary_view.back_to_lobby_btn is not None:
                self.on_back_to_lobby_clicked()

    def on_go_back_action(self, _action, _param):
        if self._has_open_dialog():
            return
        if self.chat_popover.get_visible():
            self.chat_popover.popdown()
            return
        visible_tag = self.navigation_view.get_visible_page_tag()
        if visible_tag not in ("main", "multiplayer_room", "game", "game_summary"):
            self.navigation_view.pop()
        elif visible_tag == "game_summary":
            if self.game_summary_view.back_to_lobby_btn is not None:
                self.on_back_to_lobby_clicked()
            else:
                self.on_back_to_menu_clicked()

    def on_leave_action(self, _action, _param):
        if self._has_open_dialog():
            return
        visible_tag = self.navigation_view.get_visible_page_tag()
        if visible_tag == "game":
            self.on_leave_game_clicked(self.leave_game_btn)
        elif visible_tag == "multiplayer_room":
            self.on_leave_lobby_clicked(self.leave_lobby_btn)

    def on_toggle_chat_action(self, _action, _param):
        if self._has_open_dialog():
            return
        if self.chat_menu_btn.get_visible():
            if self.chat_popover.get_visible():
                self.chat_popover.popdown()
            else:
                self.chat_menu_btn.popup()
        elif (
            self.navigation_view.get_visible_page_tag() == "multiplayer_room"
            and self.multiplayer_room_view is not None
        ):
            self.multiplayer_room_view.chat_entry.grab_focus()

    def on_room_rules_action(self, _action, _param):
        if self._has_open_dialog():
            return
        room = self.multiplayer_room_view
        if (
            self.navigation_view.get_visible_page_tag() == "multiplayer_room"
            and room is not None
            and room.rules_btn.get_sensitive()
        ):
            room.on_rules_clicked(room.rules_btn)

    def on_key_pressed(
        self,
        _controller: Gtk.EventControllerKey,
        keyval: int,
        _keycode: int,
        state: Gdk.ModifierType,
    ) -> bool:
        disallowed = (
            Gdk.ModifierType.CONTROL_MASK
            | Gdk.ModifierType.ALT_MASK
            | Gdk.ModifierType.SUPER_MASK
            | Gdk.ModifierType.META_MASK
        )
        if state & disallowed:
            return False
        if (
            self._has_open_dialog()
            or self.chat_popover.get_visible()
            or self._is_editable_focused()
        ):
            return False
        if self.navigation_view.get_visible_page_tag() != "game":
            return False

        if Gdk.KEY_1 <= keyval <= Gdk.KEY_9:
            return self.game_view.play_card_at_index(keyval - Gdk.KEY_1)
        if Gdk.KEY_KP_1 <= keyval <= Gdk.KEY_KP_9:
            return self.game_view.play_card_at_index(keyval - Gdk.KEY_KP_1)
        if keyval in (Gdk.KEY_d, Gdk.KEY_D):
            return self.game_view.trigger_draw()
        if keyval in (Gdk.KEY_p, Gdk.KEY_P):
            return self.game_view.trigger_pass()
        return False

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
        self.updater.shutdown()
        self.game_view.stop_game()
        self.disconnect_multiplayer_room()
        return False

    def on_singleplayer_clicked(self, _button):
        self.navigation_view.push(self.singleplayer_setup_page)

    def on_multiplayer_clicked(self, _button):
        show_multiplayer_connect_dialog(
            parent=self,
            on_connect=self.connect_to_multiplayer_room,
            on_error=self.show_error,
        )

    def on_new_game_clicked(self, _button):
        try:
            rules = self.singleplayer_setup_view.get_rules()
        except InvalidRulesError as error:
            self.show_error(str(error))
            return
        self.singleplayer_setup_view.save_settings()
        self.start_game(
            rules=rules,
            opponents=self.singleplayer_setup_view.get_opponents_count(),
            vs_computer=True,
            is_multiplayer=False,
        )

    def on_create_multiplayer_room_clicked(self, _button):
        self.multiplayer.confirm_new_room_rules()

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

    def on_back_clicked(self, _button):
        visible_tag = self.navigation_view.get_visible_page_tag()
        if visible_tag not in ("multiplayer_room", "game", "game_summary"):
            self.navigation_view.pop()

    def on_leave_lobby_clicked(self, _button):
        def _confirm_leave():
            self.game_view.stop_game()
            self.game = None
            self.human_player = None
            self.disconnect_multiplayer_room()
            self.navigation_view.pop_to_tag("main")

        show_confirm_dialog(
            parent=self,
            heading=_("Leave lobby?"),
            body=_("Are you sure you want to leave the lobby and disconnect from the room?"),
            confirm_label=_("Leave lobby"),
            on_confirm=_confirm_leave,
        )

    def on_page_popped(self, _navigation_view, page: Adw.NavigationPage):
        if page.get_tag() in ("multiplayer_room", "multiplayer_rules_setup"):
            if not self._has_active_multiplayer_page():
                self.disconnect_multiplayer_room()

    def on_leave_game_clicked(self, _button):
        body = (
            _("Are you sure you want to leave the current game and disconnect from the room?")
            if self.game_view.is_multiplayer
            else _("Are you sure you want to leave the current game?")
        )

        def _confirm_leave():
            is_multiplayer = self.game_view.is_multiplayer
            self.game_view.stop_game()
            self.game = None
            self.human_player = None
            if is_multiplayer:
                self.disconnect_multiplayer_room()
            self.navigation_view.pop_to_tag("main")

        show_confirm_dialog(
            parent=self,
            heading=_("Leave game?"),
            body=body,
            confirm_label=_("Leave game"),
            on_confirm=_confirm_leave,
        )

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
        self.updater.on_visible_page_changed(visible_page_tag)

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

    def connect_to_multiplayer_room(self, server_uri: str, player_name: str, room_name: str):
        self.multiplayer.connect(server_uri, player_name, room_name)

    def open_multiplayer_room(self, server_uri: str, player_name: str, room_name: str):
        self.connect_to_multiplayer_room(server_uri, player_name, room_name)
        return False

    def disconnect_multiplayer_room(self):
        self.multiplayer.disconnect()

    def show_error(self, message: str):
        return show_error_dialog(self, message)

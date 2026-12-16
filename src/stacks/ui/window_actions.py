from typing import TYPE_CHECKING
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Gdk", "4.0")

from gi.repository import Gdk, Gio, Gtk
from .widgets.about_dialog import show_about
from .widgets.preferences_dialog import show_preferences_dialog
from .widgets.shortcuts_dialog import show_shortcuts

if TYPE_CHECKING:
    from .main_window import MainWindow

NO_BACK_TAGS = ("main", "multiplayer_room", "game", "game_summary")


class WindowActionsController:
    """Registers window Gio.SimpleActions and handles in-game keyboard shortcuts."""

    def __init__(self, window: "MainWindow"):
        self.win = window

    def install(self):
        self._setup_actions()
        self._setup_shortcuts()

    def _setup_actions(self):
        actions = (
            ("preferences", self.on_preferences),
            ("show-shortcuts", lambda _a, _p: None if self.has_open_dialog() else show_shortcuts(self.win)),
            ("about", lambda _a, _p: show_about(self.win)),
            ("close", lambda _a, _p: self.win.close()),
            ("singleplayer", self.on_singleplayer),
            ("multiplayer", self.on_multiplayer),
            ("confirm-primary", self.on_confirm_primary),
            ("go-back", self.on_go_back),
            ("leave", self.on_leave),
            ("toggle-chat", self.on_toggle_chat),
            ("room-rules", self.on_room_rules),
        )
        for name, callback in actions:
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.win.add_action(action)

        if self.win.updater.supported:
            check_action = Gio.SimpleAction.new("check-updates", None)
            check_action.connect(
                "activate",
                lambda _a, _p: self.win.updater.check_for_updates(manual=True),
            )
            self.win.add_action(check_action)
            self.win.updater.bind_check_action(check_action)

    def _setup_shortcuts(self):
        key_controller = Gtk.EventControllerKey()
        key_controller.connect("key-pressed", self.on_key_pressed)
        self.win.add_controller(key_controller)

    def has_open_dialog(self) -> bool:
        if hasattr(self.win, "get_visible_dialog") and self.win.get_visible_dialog() is not None:
            return True
        return self.win.game_view.has_active_color_dialog()

    def _is_editable_focused(self) -> bool:
        focus = self.win.get_focus()
        if focus is None:
            return False
        if isinstance(focus, (Gtk.Editable, Gtk.TextView, Gtk.Text)):
            return True
        return focus.get_ancestor(Gtk.Editable) is not None

    def on_preferences(self, _action, _param):
        if not self.has_open_dialog():
            show_preferences_dialog(
                parent=self.win,
                preferences=self.win.preferences,
                on_preferences_changed=self.win.apply_preferences,
                updater=self.win.updater,
            )

    def on_singleplayer(self, _action, _param):
        if (
            not self.has_open_dialog()
            and self.win.navigation_view.get_visible_page_tag() == "main"
        ):
            self.win.on_singleplayer_clicked(self.win.main_view.singleplayer_btn)

    def on_multiplayer(self, _action, _param):
        if (
            not self.has_open_dialog()
            and self.win.navigation_view.get_visible_page_tag() == "main"
        ):
            self.win.on_multiplayer_clicked(self.win.main_view.multiplayer_btn)

    def on_confirm_primary(self, _action, _param):
        if self.has_open_dialog() or self.win.chat_popover.get_visible():
            return
        visible_tag = self.win.navigation_view.get_visible_page_tag()
        if visible_tag == "singleplayer_setup":
            self.win.on_new_game_clicked(self.win.singleplayer_setup_view.new_game_btn)
        elif visible_tag == "multiplayer_rules_setup":
            self.win.multiplayer.confirm_new_room_rules()
        elif visible_tag == "multiplayer_room":
            room = self.win.multiplayer_room_view
            if room is not None and room.start_game_btn.get_sensitive():
                room.on_start_game(room.start_game_btn)
        elif visible_tag == "game_summary":
            if self.win.game_summary_view.play_again_btn is not None:
                self.win.on_play_again_clicked()
            elif self.win.game_summary_view.back_to_lobby_btn is not None:
                self.win.on_back_to_lobby_clicked()

    def on_go_back(self, _action, _param):
        if self.has_open_dialog():
            return
        if self.win.chat_popover.get_visible():
            self.win.chat_popover.popdown()
            return
        visible_tag = self.win.navigation_view.get_visible_page_tag()
        if visible_tag not in NO_BACK_TAGS:
            self.win.navigation_view.pop()
        elif visible_tag == "game_summary":
            if self.win.game_summary_view.back_to_lobby_btn is not None:
                self.win.on_back_to_lobby_clicked()
            else:
                self.win.on_back_to_menu_clicked()

    def on_leave(self, _action, _param):
        if self.has_open_dialog():
            return
        visible_tag = self.win.navigation_view.get_visible_page_tag()
        if visible_tag == "game":
            self.win.on_leave_game_clicked(self.win.leave_game_btn)
        elif visible_tag == "multiplayer_room":
            self.win.on_leave_lobby_clicked(self.win.leave_lobby_btn)

    def on_toggle_chat(self, _action, _param):
        if self.has_open_dialog():
            return
        if self.win.chat_menu_btn.get_visible():
            if self.win.chat_popover.get_visible():
                self.win.chat_popover.popdown()
            else:
                self.win.chat_menu_btn.popup()
        elif (
            self.win.navigation_view.get_visible_page_tag() == "multiplayer_room"
            and self.win.multiplayer_room_view is not None
        ):
            self.win.multiplayer_room_view.chat_entry.grab_focus()

    def on_room_rules(self, _action, _param):
        if self.has_open_dialog():
            return
        room = self.win.multiplayer_room_view
        if (
            self.win.navigation_view.get_visible_page_tag() == "multiplayer_room"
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
        if (
            (state & disallowed)
            or self.has_open_dialog()
            or self.win.chat_popover.get_visible()
            or self._is_editable_focused()
            or self.win.navigation_view.get_visible_page_tag() != "game"
        ):
            return False

        gv = self.win.game_view
        if keyval in (Gdk.KEY_h, Gdk.KEY_H):
            gv.toggle_history_sidebar()
            return True
        if keyval == Gdk.KEY_Escape and gv.is_history_sidebar_open():
            gv.set_history_sidebar_open(False)
            return True
        if gv.is_history_sidebar_open():
            return False

        if Gdk.KEY_1 <= keyval <= Gdk.KEY_9:
            return gv.play_card_at_index(keyval - Gdk.KEY_1)
        if Gdk.KEY_KP_1 <= keyval <= Gdk.KEY_KP_9:
            return gv.play_card_at_index(keyval - Gdk.KEY_KP_1)
        if keyval in (Gdk.KEY_d, Gdk.KEY_D):
            return gv.trigger_draw()
        if keyval in (Gdk.KEY_p, Gdk.KEY_P):
            return gv.trigger_pass()
        return False

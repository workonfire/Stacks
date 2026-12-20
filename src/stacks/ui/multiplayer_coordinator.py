from typing import Any, Callable, Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk
from stackslib.exceptions import InvalidRulesError
from stackslib.rules import DEFAULT_RULES, normalize_rules
from ..multiplayer.info_parser import parse_multiplayer_info
from ..i18n import _
from .size_tier import SIZE_TIER_NORMAL
from .views.game_view import GameView
from .views.main_view import MultiplayerRulesSetupView
from .views.multiplayer_room_view import MultiplayerRoomView, RoomCallbacks
from .widgets.chat import ChatNotificationCard, ChatPopover
from .widgets.dialogs import show_confirm_dialog


class MultiplayerCoordinator:
    """Coordinates multiplayer room lifecycle, game state routing, and in-game chat notifications."""

    def __init__(
        self,
        *,
        parent_window: Gtk.Window,
        navigation_view: Adw.NavigationView,
        main_page: Adw.NavigationPage,
        rules_setup_view: MultiplayerRulesSetupView,
        rules_setup_page: Adw.NavigationPage,
        room_slot: Adw.Bin,
        room_page: Adw.NavigationPage,
        game_view: GameView,
        game_page: Adw.NavigationPage,
        chat_popover: ChatPopover,
        chat_menu_btn: Gtk.MenuButton,
        chat_unread_dot: Gtk.Box,
        chat_notification: ChatNotificationCard,
        is_page_in_stack: Callable[[str], bool],
        show_error: Callable[[str], Any],
        get_size_tier: Callable[[], str] = lambda: SIZE_TIER_NORMAL,
    ):
        self.parent_window = parent_window
        self.navigation_view = navigation_view
        self.main_page = main_page
        self.rules_setup_view = rules_setup_view
        self.rules_setup_page = rules_setup_page
        self.room_slot = room_slot
        self.room_page = room_page
        self.game_view = game_view
        self.game_page = game_page
        self.chat_popover = chat_popover
        self.chat_menu_btn = chat_menu_btn
        self.chat_unread_dot = chat_unread_dot
        self.chat_notification = chat_notification
        self._is_page_in_stack = is_page_in_stack
        self._show_error = show_error
        self._get_size_tier = get_size_tier

        self.room_view: Optional[MultiplayerRoomView] = None
        self._pending_room: Optional[MultiplayerRoomView] = None
        self._initial_new_room_rules: dict[str, Any] = dict(DEFAULT_RULES)
        self._awaiting_game_end_reason = False
        self._game_ended_reason_shown = False

    def connect(
        self,
        server_uri: str,
        player_name: str,
        room_name: str,
        *,
        allow_version_mismatch: bool = False,
    ):
        self.disconnect()

        room_view: Optional[MultiplayerRoomView] = None
        callbacks = RoomCallbacks(
            on_join_success=lambda is_new, rules: self._on_join_success(
                room_view, is_new, rules
            ),
            on_join_failed=lambda msg: self._on_join_failed(room_view, msg),
            on_version_mismatch=lambda version: self._on_version_mismatch(room_view, version),
            on_connection_error=self._show_error,
            on_connection_changed=lambda connected: self._on_connection_changed(
                room_view, connected
            ),
            on_chat_activity=self._on_chat_activity,
            on_game_state=self._on_game_state,
            on_game_play=self._on_game_play,
            on_game_event=self._on_game_event,
            on_game_info=self._on_game_info,
            on_game_error=self._on_game_error,
        )
        room_view = MultiplayerRoomView(
            server_uri,
            player_name,
            room_name,
            callbacks=callbacks,
            allow_version_mismatch=allow_version_mismatch,
        )
        room_view.set_size_tier(self._get_size_tier())
        self._pending_room = room_view
        room_view.connect_to_server()

    def set_size_tier(self, size_tier: str):
        if self.room_view is not None:
            self.room_view.set_size_tier(size_tier)
        if self._pending_room is not None:
            self._pending_room.set_size_tier(size_tier)

    def confirm_new_room_rules(self):
        if self.room_view is None:
            return
        try:
            selected_rules = self.rules_setup_view.get_rules()
        except InvalidRulesError as error:
            self._show_error(str(error))
            return

        if selected_rules != self._initial_new_room_rules:
            self.room_view.client.send_set_rules(selected_rules)

        self.navigation_view.replace([self.main_page, self.room_page])

    def disconnect(self):
        if self._pending_room is not None:
            self._pending_room.disconnect()
            self._pending_room = None
        if self.room_view is not None:
            self.room_view.disconnect()
            self.room_view = None
        self.room_slot.set_child(None)
        self._awaiting_game_end_reason = False
        self._game_ended_reason_shown = False
        self.chat_popover.popdown()
        self.chat_popover.set_connected(False)
        self.chat_popover.reset("", "", on_send=None)
        self.chat_menu_btn.set_visible(False)
        self.chat_unread_dot.set_visible(False)
        self.chat_notification.dismiss()

    def _navigate_to_page(self, page: Adw.NavigationPage):
        tag = page.get_tag()
        if tag and self._is_page_in_stack(tag):
            self.navigation_view.pop_to_tag(tag)
        else:
            self.navigation_view.push(page)

    def _return_to_lobby(self):
        if self._is_page_in_stack("multiplayer_room"):
            self.navigation_view.pop_to_tag("multiplayer_room")
        else:
            self.navigation_view.replace([self.main_page, self.room_page])

    def _on_join_success(
        self,
        room_view: Optional[MultiplayerRoomView],
        is_new_room: bool,
        initial_rules: dict[str, Any],
    ):
        if room_view is None or self._pending_room is not room_view:
            if room_view is not None:
                room_view.disconnect()
            return
        self._pending_room = None
        self.room_view = room_view
        self.chat_popover.reset(
            room_name=room_view.room_name,
            player_name=room_view.player_name,
            on_send=room_view.client.send_chat,
        )
        self.chat_unread_dot.set_visible(False)
        self.chat_notification.dismiss()

        self.room_slot.set_child(room_view)
        if is_new_room:
            try:
                normalized_initial = normalize_rules(initial_rules)
            except InvalidRulesError:
                normalized_initial = dict(DEFAULT_RULES)
            self._initial_new_room_rules = normalized_initial
            self.rules_setup_view.configure(room_view.room_name, normalized_initial)
            self._navigate_to_page(self.rules_setup_page)
        else:
            self._navigate_to_page(self.room_page)

    def _on_join_failed(self, room_view: Optional[MultiplayerRoomView], message: str):
        if self._pending_room is room_view:
            self._pending_room = None
        self._show_error(message)

    def _on_version_mismatch(
        self,
        room_view: Optional[MultiplayerRoomView],
        _server_version: Optional[str],
    ):
        if room_view is None:
            return
        if self._pending_room is room_view:
            self._pending_room = None
            server_uri = room_view.server_uri
            player_name = room_view.player_name
            room_name = room_view.room_name
            on_confirm = lambda: self.connect(
                server_uri,
                player_name,
                room_name,
                allow_version_mismatch=True,
            )
        elif self.room_view is room_view:
            on_confirm = room_view.reconnect_allowing_version_mismatch
        else:
            room_view.disconnect()
            return

        show_confirm_dialog(
            parent=self.parent_window,
            heading=_("Server Version Mismatch"),
            body=_(
                "The server you are trying to connect to is running a different version than the one assigned to this release of Stacks. The game may behave unexpectedly."
            ),
            confirm_label=_("Connect Anyway"),
            on_confirm=on_confirm,
            destructive=True,
        )

    def _on_connection_changed(
        self,
        room_view: Optional[MultiplayerRoomView],
        connected: bool,
    ):
        if room_view is None or self.room_view is not room_view:
            return
        self.chat_popover.set_connected(connected)
        if connected:
            return

        self._awaiting_game_end_reason = False
        self._game_ended_reason_shown = False
        if self.game_view.is_multiplayer_active:
            self.game_view.stop_game()
        if self.navigation_view.get_visible_page_tag() in (
            "game",
            "multiplayer_rules_setup",
        ):
            self._return_to_lobby()
        self._show_error(_("Lost connection to the server"))

    def _on_chat_activity(self, activity: dict[str, Any]):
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

    def _on_game_state(self, state: dict[str, Any]):
        if self.room_view is None:
            return

        is_active = bool(state.get("active", False))
        visible_tag = self.navigation_view.get_visible_page_tag()

        if is_active:
            self._awaiting_game_end_reason = False
            self._game_ended_reason_shown = False
            if not self.game_view.is_multiplayer_active:
                self.game_view.setup_multiplayer_game(
                    on_play=self.room_view.client.send_play_card,
                    on_draw=self.room_view.client.send_draw_card,
                    on_pass=self.room_view.client.send_pass_turn,
                    parent_window=self.parent_window,
                )
            if visible_tag != "game":
                if not self._is_page_in_stack("multiplayer_room"):
                    self.navigation_view.replace(
                        [self.main_page, self.room_page, self.game_page]
                    )
                else:
                    self._navigate_to_page(self.game_page)
            self.game_view.apply_multiplayer_state(state)
        elif self.game_view.is_multiplayer_active:
            self.game_view.apply_multiplayer_state(state)
            if not state.get("winner"):
                self._awaiting_game_end_reason = True
                if self.navigation_view.get_visible_page_tag() == "game":
                    self._return_to_lobby()

    def _on_game_play(self, player_name: str, card_dict: dict[str, Any]):
        if self.game_view.is_multiplayer_active:
            self.game_view.handle_multiplayer_play(player_name, card_dict)

    def _on_game_event(self, event_dict: dict[str, Any]):
        if self.game_view.is_multiplayer_active:
            self.game_view.handle_multiplayer_event(event_dict)

    def _on_game_info(self, message: str):
        parsed = parse_multiplayer_info(message)
        if parsed is not None and parsed.kind == "ended":
            if self.game_view.is_multiplayer_active or self._awaiting_game_end_reason:
                self._awaiting_game_end_reason = False
                if self.game_view.is_multiplayer_active:
                    self.game_view.stop_game()
                if self.navigation_view.get_visible_page_tag() == "game":
                    self._return_to_lobby()
                if not self._game_ended_reason_shown:
                    self._game_ended_reason_shown = True
                    self._show_error(parsed.message)
            return

        if self.game_view.is_multiplayer_active:
            self.game_view.handle_multiplayer_info(message)

    def _on_game_error(self, message: str):
        if self.game_view.is_multiplayer_active:
            self.game_view.handle_multiplayer_error()
        if self.navigation_view.get_visible_page_tag() == "game":
            self._show_error(message)

import logging
from typing import Any, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gsk', '4.0')

from gi.repository import Gtk, Adw, Gio, GLib, Gsk
from stackslib.exceptions import InvalidRulesError
from stackslib.game import Game, Player
from stackslib.rules import DEFAULT_RULES, normalize_rules
from ..game.stats import GameStats
from ..i18n import _
from ..settings import (
    DEFAULT_AI_DIFFICULTY,
    AppPreferences,
    load_app_preferences,
    normalize_ai_difficulty,
)
from .multiplayer_coordinator import MultiplayerCoordinator
from .size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    WINDOW_TIER_CSS_CLASSES,
    normalize_size_tier,
    window_tier_css_class,
)
from .update_controller import UpdateController
from .views.game_summary_view import GameSummaryView
from .views.game_view import GameView
from .views.main_view import MainView, MultiplayerRulesSetupView, SingleplayerSetupView
from .views.multiplayer_room_view import MultiplayerRoomView
from .widgets.chat import ChatNotificationCard, ChatPopover
from .widgets.table import TabletopBackdrop
from .widgets.dialogs import (
    show_confirm_dialog,
    show_error_dialog,
    show_how_to_play_dialog,
    show_multiplayer_connect_dialog,
)
from .window_actions import NO_BACK_TAGS, WindowActionsController

logging.basicConfig(level=logging.WARNING)

_NO_BACK_TAGS = NO_BACK_TAGS
DEFAULT_WINDOW_WIDTH = 900
DEFAULT_WINDOW_HEIGHT = 700
MIN_WINDOW_WIDTH = 560
MIN_WINDOW_HEIGHT = 510
MEDIUM_BREAKPOINT_MAX_WIDTH = 780
MEDIUM_BREAKPOINT_MAX_HEIGHT = 690
COMPACT_BREAKPOINT_MAX_WIDTH = 640
COMPACT_BREAKPOINT_MAX_HEIGHT = 590
_KNOWN_ACCENT_NICKS = frozenset({
    "blue",
    "teal",
    "green",
    "yellow",
    "orange",
    "red",
    "pink",
    "purple",
    "slate",
})


def _make_nav_page(
    child: Gtk.Widget,
    title: str,
    tag: str,
    *,
    can_pop: bool = True,
) -> Adw.NavigationPage:
    page = Adw.NavigationPage.new(child, title)
    page.set_tag(tag)
    if not can_pop:
        page.set_can_pop(False)
    return page


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.set_default_size(DEFAULT_WINDOW_WIDTH, DEFAULT_WINDOW_HEIGHT)
        self.set_size_request(MIN_WINDOW_WIDTH, MIN_WINDOW_HEIGHT)
        self.set_title("Stacks")
        self._window_size_tier = SIZE_TIER_NORMAL
        self._medium_breakpoint: Optional[Adw.Breakpoint] = None
        self._compact_breakpoint: Optional[Adw.Breakpoint] = None
        self.game: Optional[Game] = None
        self.human_player: Optional[Player] = None
        self.preferences = load_app_preferences()
        self._last_game_settings: dict[str, Any] = {
            "rules": dict(DEFAULT_RULES),
            "opponents": 1,
            "ai_difficulty": DEFAULT_AI_DIFFICULTY,
            "vs_computer": True,
            "is_multiplayer": False,
        }
        self.connect("close-request", self.on_close_request)
        self._active_accent_css_class: Optional[str] = None
        self._style_manager = Adw.StyleManager.get_default()
        self._style_manager.connect("notify::dark", self._sync_theme_class)
        self._sync_theme_class(self._style_manager)
        if self._style_manager.find_property("accent-color") is not None:
            self._style_manager.connect("notify::accent-color", self._sync_accent_class)
        if self._style_manager.find_property("accent-color-rgba") is not None:
            self._style_manager.connect("notify::accent-color-rgba", self._sync_accent_class)
        self._sync_accent_class(self._style_manager)
        self._gtk_settings = Gtk.Settings.get_default()
        if self._gtk_settings is not None:
            self._gtk_settings.connect(
                "notify::gtk-enable-animations",
                self._sync_reduced_motion_class,
            )
        self.setup_ui()
        self.connect_after("realize", self._sync_tabletop_backdrop_mode)
        self._setup_responsive_breakpoints()
        self.apply_preferences(self.preferences)
        self.actions_controller = WindowActionsController(self)
        self.actions_controller.install()
        self.updater.start()

    @property
    def multiplayer_room_view(self) -> Optional[MultiplayerRoomView]:
        return self.multiplayer.room_view

    def setup_ui(self):
        self.navigation_view = Adw.NavigationView()
        self._build_pages()
        self.current_page_tag = "main"

        self.updater = UpdateController(
            parent_window=self,
            get_visible_page_tag=self.navigation_view.get_visible_page_tag,
            on_install_started=self.on_update_install_started,
        )
        self._build_header_bar()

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
            get_size_tier=lambda: self._window_size_tier,
        )

        self.toolbar_view = Adw.ToolbarView()
        self.toolbar_view.add_css_class("app-tabletop-surface")
        self.toolbar_view.add_top_bar(self.header_bar)
        self.toolbar_view.add_top_bar(self.updater.banner)
        self.toolbar_view.set_content(content_overlay)

        self.tabletop_backdrop = TabletopBackdrop()
        self.tabletop_backdrop.set_enabled(False)

        window_overlay = Gtk.Overlay()
        window_overlay.set_child(self.tabletop_backdrop)
        window_overlay.add_overlay(self.toolbar_view)
        window_overlay.set_measure_overlay(self.toolbar_view, True)
        self.set_content(window_overlay)

    def _setup_responsive_breakpoints(self):
        if not hasattr(Adw, "Breakpoint") or not hasattr(self, "add_breakpoint"):
            return
        self._medium_breakpoint = Adw.Breakpoint.new(
            Adw.BreakpointCondition.parse(
                f"max-width: {MEDIUM_BREAKPOINT_MAX_WIDTH}px or max-height: {MEDIUM_BREAKPOINT_MAX_HEIGHT}px"
            )
        )
        self._compact_breakpoint = Adw.Breakpoint.new(
            Adw.BreakpointCondition.parse(
                f"max-width: {COMPACT_BREAKPOINT_MAX_WIDTH}px or max-height: {COMPACT_BREAKPOINT_MAX_HEIGHT}px"
            )
        )
        self.add_breakpoint(self._medium_breakpoint)
        self.add_breakpoint(self._compact_breakpoint)
        self.connect("notify::current-breakpoint", self._on_current_breakpoint_changed)

    def _resolve_breakpoint_tier(self) -> str:
        current = self.get_current_breakpoint()
        if current is self._compact_breakpoint:
            return SIZE_TIER_COMPACT
        if current is self._medium_breakpoint:
            return SIZE_TIER_MEDIUM
        return SIZE_TIER_NORMAL

    def _on_current_breakpoint_changed(self, _window, _param):
        self._apply_window_size_tier(self._resolve_breakpoint_tier())

    def _apply_window_size_tier(self, size_tier: str):
        size_tier = normalize_size_tier(size_tier)
        if size_tier == self._window_size_tier:
            return
        self._window_size_tier = size_tier
        target_cls = window_tier_css_class(size_tier)
        for cls in WINDOW_TIER_CSS_CLASSES:
            if cls == target_cls:
                self.add_css_class(cls)
            else:
                self.remove_css_class(cls)
        self.main_view.set_size_tier(size_tier)
        self.singleplayer_setup_view.set_size_tier(size_tier)
        self.multiplayer_rules_setup_view.set_size_tier(size_tier)
        self.game_view.set_size_tier(size_tier)
        self.game_summary_view.set_size_tier(size_tier)
        self.chat_popover.set_size_tier(size_tier)
        self.multiplayer.set_size_tier(size_tier)

    def _build_pages(self):
        self.main_view = MainView()
        self.main_view.singleplayer_btn.connect("clicked", self.on_singleplayer_clicked)
        self.main_view.multiplayer_btn.connect("clicked", self.on_multiplayer_clicked)
        self.main_view.how_to_play_btn.connect("clicked", self.on_how_to_play_clicked)
        self.main_page = _make_nav_page(self.main_view, _("Stacks"), "main")
        self.navigation_view.add(self.main_page)

        self.singleplayer_setup_view = SingleplayerSetupView()
        self.singleplayer_setup_view.new_game_btn.connect("clicked", self.on_new_game_clicked)
        self.singleplayer_setup_page = _make_nav_page(
            self.singleplayer_setup_view, _("Singleplayer"), "singleplayer_setup"
        )

        self.multiplayer_rules_setup_view = MultiplayerRulesSetupView()
        self.multiplayer_rules_setup_view.create_room_btn.connect(
            "clicked", lambda _b: self.multiplayer.confirm_new_room_rules()
        )
        self.multiplayer_rules_setup_page = _make_nav_page(
            self.multiplayer_rules_setup_view, _("Room Rules"), "multiplayer_rules_setup"
        )

        self.multiplayer_room_slot = Adw.Bin()
        self.multiplayer_room_page = _make_nav_page(
            self.multiplayer_room_slot, _("Multiplayer"), "multiplayer_room", can_pop=False
        )

        self.game_view = GameView(
            on_game_finished=self.show_game_summary,
            on_history_sidebar_changed=self.on_history_sidebar_changed,
            preferences=self.preferences,
        )
        self.game_page = _make_nav_page(self.game_view, _("Game"), "game", can_pop=False)
        self.game_page.connect(
            "showing", lambda _p: self.game_view.on_page_showing()
        )
        self.game_page.connect(
            "shown", lambda _p: self.game_view.on_page_shown()
        )

        self.game_summary_view = GameSummaryView(
            on_play_again=self.on_play_again_clicked,
            on_back_to_menu=self.on_back_to_menu_clicked,
            on_back_to_lobby=self.on_back_to_lobby_clicked,
            get_colorblind_mode=lambda: self.preferences.colorblind_mode,
        )
        self.game_summary_page = _make_nav_page(
            self.game_summary_view, _("Game Summary"), "game_summary", can_pop=False
        )
        self.game_summary_page.connect(
            "showing", lambda _p: self.game_summary_view.on_page_showing()
        )
        self.game_summary_page.connect(
            "shown", lambda _p: self.game_summary_view.on_page_shown()
        )

    def _build_header_bar(self):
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

        self._syncing_history_btn = False
        self.history_toggle_btn = Gtk.ToggleButton()
        self.history_toggle_btn.set_icon_name("document-open-recent-symbolic")
        self.history_toggle_btn.set_valign(Gtk.Align.CENTER)
        self.history_toggle_btn.set_tooltip_text(_("Move History & Card Pile"))
        self.history_toggle_btn.add_css_class("image-button")
        self.history_toggle_btn.set_visible(False)
        self.history_toggle_btn.connect("toggled", self.on_history_toggle_clicked)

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
        self.header_bar.add_css_class("app-main-headerbar")
        for btn in (self.back_btn, self.leave_lobby_btn, self.leave_game_btn):
            self.header_bar.pack_start(btn)
        self.header_bar.pack_end(self.menu_btn)
        self.header_bar.pack_end(self.chat_menu_btn)
        self.header_bar.pack_end(self.history_toggle_btn)

    def _has_open_dialog(self) -> bool:
        return self.actions_controller.has_open_dialog()

    def _sync_theme_class(self, style_manager: Adw.StyleManager, _param=None):
        if style_manager.get_dark():
            self.add_css_class("dark-theme")
            self.remove_css_class("light-theme")
        else:
            self.add_css_class("light-theme")
            self.remove_css_class("dark-theme")

    def _sync_accent_class(self, style_manager: Adw.StyleManager, _param=None):
        if self._active_accent_css_class is not None:
            self.remove_css_class(self._active_accent_css_class)
            self._active_accent_css_class = None

        if not hasattr(style_manager, "get_accent_color"):
            return

        accent_color = style_manager.get_accent_color()
        nick = getattr(accent_color, "value_nick", None)
        if nick not in _KNOWN_ACCENT_NICKS:
            return

        if (
            hasattr(style_manager, "get_accent_color_rgba")
            and hasattr(accent_color, "to_rgba")
        ):
            actual_rgba = style_manager.get_accent_color_rgba()
            expected_rgba = accent_color.to_rgba()
            if (
                abs(actual_rgba.red - expected_rgba.red) > 0.02
                or abs(actual_rgba.green - expected_rgba.green) > 0.02
                or abs(actual_rgba.blue - expected_rgba.blue) > 0.02
            ):
                return

        css_class = f"accent-{nick}"
        self.add_css_class(css_class)
        self._active_accent_css_class = css_class

    def _sync_reduced_motion_class(self, *_args):
        system_disabled = (
            self._gtk_settings is not None
            and not bool(self._gtk_settings.get_property("gtk-enable-animations"))
        )
        if self.preferences.reduce_animations or system_disabled:
            self.add_css_class("reduced-motion")
        else:
            self.remove_css_class("reduced-motion")

    def _uses_software_renderer(self) -> bool:
        return isinstance(self.get_renderer(), Gsk.CairoRenderer)

    def _sync_tabletop_backdrop_mode(self, *_args):
        use_cached = bool(self.preferences.tabletop_background) and self._uses_software_renderer()
        if use_cached:
            self.add_css_class("tabletop-bg-cached")
        else:
            self.remove_css_class("tabletop-bg-cached")
        self.tabletop_backdrop.set_enabled(use_cached)

    def apply_preferences(self, preferences: AppPreferences):
        self.preferences = preferences
        if preferences.colorblind_mode:
            self.add_css_class("colorblind-mode")
        else:
            self.remove_css_class("colorblind-mode")
        if preferences.tabletop_background:
            self.add_css_class("tabletop-bg-enabled")
        else:
            self.remove_css_class("tabletop-bg-enabled")
        self._sync_tabletop_backdrop_mode()
        if self._gtk_settings is not None:
            if preferences.reduce_animations:
                self._gtk_settings.set_property("gtk-enable-animations", False)
            else:
                self._gtk_settings.reset_property("gtk-enable-animations")
        self._sync_reduced_motion_class()
        self.game_view.set_preferences(preferences)
        if self.navigation_view.get_visible_page_tag() == "game_summary":
            self.game_summary_view.refresh()

    def on_update_install_started(self):
        self.singleplayer_setup_view.flush_saved_settings()
        self.updater.shutdown()
        self._reset_game_state(disconnect_multiplayer=True)
        self.game_view.shutdown()
        app = self.get_application()
        if app is not None:
            app.quit()
        else:
            self.close()

    def _is_page_in_stack(self, tag: str) -> bool:
        stack = self.navigation_view.get_navigation_stack()
        return any(
            (page := stack.get_item(i)) is not None and page.get_tag() == tag
            for i in range(stack.get_n_items())
        )

    def _navigate_to_page(self, page: Adw.NavigationPage):
        tag = page.get_tag()
        if tag and self._is_page_in_stack(tag):
            self.navigation_view.pop_to_tag(tag)
        else:
            self.navigation_view.push(page)

    def _has_active_multiplayer_page(self) -> bool:
        return (
            self._is_page_in_stack("multiplayer_room")
            or self._is_page_in_stack("multiplayer_rules_setup")
        )

    def _reset_game_state(self, *, disconnect_multiplayer: bool = False):
        self.game_view.stop_game()
        self.game_summary_view.clear()
        self.game = None
        self.human_player = None
        if disconnect_multiplayer:
            self.multiplayer.disconnect()

    def on_close_request(self, _window) -> bool:
        self.singleplayer_setup_view.flush_saved_settings()
        self.updater.shutdown()
        self._reset_game_state(disconnect_multiplayer=True)
        self.game_view.shutdown()
        return False

    def on_singleplayer_clicked(self, _button):
        self.navigation_view.push(self.singleplayer_setup_page)

    def on_multiplayer_clicked(self, _button):
        show_multiplayer_connect_dialog(
            parent=self,
            on_connect=self.multiplayer.connect,
            on_error=self.show_error,
        )

    def on_how_to_play_clicked(self, _button):
        if not self._has_open_dialog():
            show_how_to_play_dialog(
                parent=self,
                colorblind_mode=self.preferences.colorblind_mode,
            )

    def on_new_game_clicked(self, _button):
        try:
            rules = self.singleplayer_setup_view.get_rules()
        except InvalidRulesError as error:
            self.show_error(str(error))
            return
        self.singleplayer_setup_view.flush_saved_settings()
        self.start_game(
            rules=rules,
            opponents=self.singleplayer_setup_view.get_opponents_count(),
            ai_difficulty=self.singleplayer_setup_view.get_ai_difficulty(),
            vs_computer=True,
            is_multiplayer=False,
        )

    def start_game(
        self,
        rules: dict[str, Any],
        opponents: int = 1,
        ai_difficulty: str = DEFAULT_AI_DIFFICULTY,
        vs_computer: bool = True,
        is_multiplayer: bool = False,
    ):
        try:
            normalized_rules = normalize_rules(rules)
        except InvalidRulesError as error:
            self.show_error(str(error))
            return

        opponents = max(1, int(opponents))
        normalized_difficulty = (
            normalize_ai_difficulty(ai_difficulty, default=DEFAULT_AI_DIFFICULTY)
            or DEFAULT_AI_DIFFICULTY
        )
        logging.debug(
            f"[GAME] New game started: {opponents} opponent(s), difficulty={normalized_difficulty}, "
            f"rules={normalized_rules}, vs_computer={vs_computer}, multiplayer={is_multiplayer}"
        )

        self._last_game_settings = {
            "rules": dict(normalized_rules),
            "opponents": opponents,
            "ai_difficulty": normalized_difficulty,
            "vs_computer": vs_computer,
            "is_multiplayer": is_multiplayer,
        }

        human = Player(_("You"), is_computer=False)
        if vs_computer:
            ai_players = (
                [Player(_("Computer"), is_computer=True, ai_difficulty=normalized_difficulty)]
                if opponents == 1
                else [
                    Player(
                        _("Computer {number}").format(number=i),
                        is_computer=True,
                        ai_difficulty=normalized_difficulty,
                    )
                    for i in range(1, opponents + 1)
                ]
            )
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
        self._navigate_to_page(self.game_page)

    def show_game_summary(self, stats: GameStats):
        self.game = None
        self.human_player = None
        self.game_summary_view.set_stats(stats)
        self._navigate_to_page(self.game_summary_page)

    def on_play_again_clicked(self):
        target = "singleplayer_setup" if self._is_page_in_stack("singleplayer_setup") else "main"
        self.navigation_view.pop_to_tag(target)
        self.start_game(**self._last_game_settings)

    def on_back_to_menu_clicked(self):
        self._reset_game_state()
        self.navigation_view.pop_to_tag("main")

    def on_back_to_lobby_clicked(self):
        self._reset_game_state()
        target = "multiplayer_room" if self._is_page_in_stack("multiplayer_room") else "main"
        self.navigation_view.pop_to_tag(target)

    def on_back_clicked(self, _button):
        if self.navigation_view.get_visible_page_tag() not in _NO_BACK_TAGS:
            self.navigation_view.pop()

    def _confirm_leave(self, *, heading: str, body: str, confirm_label: str, disconnect: bool):
        def _do_leave():
            self._reset_game_state(disconnect_multiplayer=disconnect)
            self.navigation_view.pop_to_tag("main")

        show_confirm_dialog(
            parent=self,
            heading=heading,
            body=body,
            confirm_label=confirm_label,
            on_confirm=_do_leave,
        )

    def on_leave_lobby_clicked(self, _button):
        self._confirm_leave(
            heading=_("Leave lobby?"),
            body=_("Are you sure you want to leave the lobby and disconnect from the room?"),
            confirm_label=_("Leave lobby"),
            disconnect=True,
        )

    def on_page_popped(self, _navigation_view, page: Adw.NavigationPage):
        if page.get_tag() in ("multiplayer_room", "multiplayer_rules_setup"):
            if not self._has_active_multiplayer_page():
                self.multiplayer.disconnect()

    def on_leave_game_clicked(self, _button):
        is_multiplayer = self.game_view.is_multiplayer
        body = (
            _("Are you sure you want to leave the current game and disconnect from the room?")
            if is_multiplayer
            else _("Are you sure you want to leave the current game?")
        )
        self._confirm_leave(
            heading=_("Leave game?"),
            body=body,
            confirm_label=_("Leave game"),
            disconnect=is_multiplayer,
        )

    def on_visible_page_changed(self, navigation_view, _param):
        if not hasattr(self, "back_btn"):
            return
        visible_page_tag = navigation_view.get_visible_page_tag()
        if (
            self.multiplayer_room_view is not None
            and not self._has_active_multiplayer_page()
        ):
            self.multiplayer.disconnect()
        self.current_page_tag = visible_page_tag
        self.back_btn.set_visible(visible_page_tag not in _NO_BACK_TAGS)
        self.leave_lobby_btn.set_visible(visible_page_tag == "multiplayer_room")
        self.leave_game_btn.set_visible(visible_page_tag == "game")
        self.history_toggle_btn.set_visible(visible_page_tag == "game")
        if visible_page_tag != "game":
            self.game_view.set_history_sidebar_open(False)
            self._set_history_toggle_active(False)
        if visible_page_tag != "game_summary":
            self.game_summary_view.clear()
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

    def _set_history_toggle_active(self, active: bool):
        if not hasattr(self, "history_toggle_btn"):
            return
        self._syncing_history_btn = True
        try:
            self.history_toggle_btn.set_active(active)
        finally:
            self._syncing_history_btn = False

    def on_history_toggle_clicked(self, button: Gtk.ToggleButton):
        if self._syncing_history_btn:
            return
        self.game_view.set_history_sidebar_open(button.get_active())

    def on_history_sidebar_changed(self, is_open: bool):
        self._set_history_toggle_active(is_open)

    def on_chat_popover_visible_changed(self, popover: ChatPopover, _param):
        if popover.get_visible():
            self.chat_unread_dot.set_visible(False)
            self.chat_notification.dismiss()
            GLib.idle_add(popover.scroll_to_bottom)
            popover.chat_entry.grab_focus()

    def on_chat_notification_clicked(self):
        if self.chat_menu_btn.get_visible():
            self.chat_menu_btn.popup()

    def show_error(self, message: str):
        return show_error_dialog(self, message)

from typing import Callable, Optional, Sequence
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk
from stackslib.game import Card
from ....game.stats import MoveRecord
from ....i18n import _
from ...size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)
from .view import MatchHistoryView

_SIDEBAR_MIN_WIDTH_BY_TIER: dict[str, int] = {
    SIZE_TIER_NORMAL: 330,
    SIZE_TIER_MEDIUM: 315,
    SIZE_TIER_COMPACT: 295,
}


class GameHistorySidebar(Gtk.Box):
    """Overlay sidebar used during active gameplay to inspect Move History and Card Pile."""

    def __init__(self, *, on_close: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._on_close = on_close
        self._syncing_tabs = False
        self._last_moves_count = -1
        self._last_stack_count = -1
        self._size_tier = SIZE_TIER_NORMAL
        self.add_css_class("history-sidebar")
        self.set_size_request(_SIDEBAR_MIN_WIDTH_BY_TIER[SIZE_TIER_NORMAL], -1)

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.add_css_class("history-sidebar-header")

        switcher_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        switcher_box.add_css_class("linked")
        switcher_box.add_css_class("history-tab-switcher")
        switcher_box.set_hexpand(True)
        switcher_box.set_homogeneous(True)

        self._history_tab_btn = Gtk.ToggleButton(label=_("History"))
        self._history_tab_btn.set_active(True)
        self._history_tab_btn.connect("toggled", self._on_tab_toggled, "history")
        switcher_box.append(self._history_tab_btn)

        self._stack_tab_btn = Gtk.ToggleButton(label=_("Pile"))
        self._stack_tab_btn.set_group(self._history_tab_btn)
        self._stack_tab_btn.connect("toggled", self._on_tab_toggled, "stack")
        switcher_box.append(self._stack_tab_btn)
        header.append(switcher_box)

        close_btn = Gtk.Button(icon_name="window-close-symbolic")
        close_btn.add_css_class("flat")
        close_btn.add_css_class("circular")
        close_btn.set_valign(Gtk.Align.CENTER)
        close_btn.set_tooltip_text(_("Close"))
        close_btn.connect("clicked", self._on_close_clicked)
        header.append(close_btn)

        self.append(header)
        self.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        self.history_view = MatchHistoryView(compact=True)
        self.history_view.set_active(False)
        self.history_view.view_stack.connect(
            "notify::visible-child-name",
            self._on_view_stack_changed,
        )
        self.append(self.history_view)

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        self.set_size_request(_SIDEBAR_MIN_WIDTH_BY_TIER[normalized], -1)

    def set_open(self, is_open: bool):
        self.history_view.set_active(is_open)

    def set_active_tab(self, tab_name: str):
        self.history_view.set_active_tab(tab_name)
        self._sync_tab_buttons(tab_name)

    def set_counts(self, moves_count: int, stack_count: int):
        if moves_count != self._last_moves_count:
            self._last_moves_count = moves_count
            self._history_tab_btn.set_label(
                _("History ({count})").format(count=moves_count) if moves_count else _("History")
            )
        if stack_count != self._last_stack_count:
            self._last_stack_count = stack_count
            self._stack_tab_btn.set_label(
                _("Pile ({count})").format(count=stack_count) if stack_count else _("Pile")
            )

    def set_data(
        self,
        moves: Sequence[MoveRecord],
        stack: Sequence[Card],
        *,
        colorblind_mode: bool = False,
        filter_counts: Optional[tuple[int, int, int]] = None,
        defer: bool = False,
    ):
        self.set_counts(len(moves), len(stack))
        self.history_view.set_data(
            moves,
            stack,
            colorblind_mode=colorblind_mode,
            filter_counts=filter_counts,
            defer=defer,
        )

    def clear(self):
        self.set_counts(0, 0)
        self.history_view.clear()

    def _sync_tab_buttons(self, tab_name: str):
        self._syncing_tabs = True
        try:
            self._history_tab_btn.set_active(tab_name == "history")
            self._stack_tab_btn.set_active(tab_name == "stack")
        finally:
            self._syncing_tabs = False

    def _on_tab_toggled(self, button: Gtk.ToggleButton, tab_name: str):
        if self._syncing_tabs or not button.get_active():
            return
        self.history_view.set_active_tab(tab_name)

    def _on_view_stack_changed(self, _stack, _param):
        self._sync_tab_buttons(self.history_view.get_active_tab())

    def _on_close_clicked(self, _button: Gtk.Button):
        if self._on_close is not None:
            self._on_close()


def show_match_history_dialog(
    parent: Optional[Gtk.Window],
    *,
    moves: Sequence[MoveRecord],
    stack: Sequence[Card],
    initial_tab: str = "history",
    colorblind_mode: bool = False,
    filter_counts: Optional[tuple[int, int, int]] = None,
) -> Adw.Dialog:
    dialog = Adw.Dialog()
    dialog.set_title(_("Match Replay"))
    dialog.set_content_width(640)
    dialog.set_content_height(560)

    history_view = MatchHistoryView(compact=False)
    history_view.set_active(False)
    history_view.set_active_tab(initial_tab)
    history_view.set_data(
        moves,
        stack,
        colorblind_mode=colorblind_mode,
        filter_counts=filter_counts,
    )
    history_view.set_active(True)

    switcher = Adw.ViewSwitcher()
    switcher.set_stack(history_view.view_stack)
    switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)

    header_bar = Adw.HeaderBar()
    header_bar.set_title_widget(switcher)

    toolbar_view = Adw.ToolbarView()
    toolbar_view.add_top_bar(header_bar)
    toolbar_view.set_content(history_view)
    dialog.set_child(toolbar_view)

    closed_handler_id: Optional[int] = None

    def _on_closed(closed_dialog: Adw.Dialog):
        nonlocal closed_handler_id
        if closed_handler_id is not None:
            closed_dialog.disconnect(closed_handler_id)
            closed_handler_id = None
        switcher.set_stack(None)
        history_view.dispose()
        closed_dialog.set_child(None)

    closed_handler_id = dialog.connect("closed", _on_closed)
    dialog.present(parent)
    return dialog

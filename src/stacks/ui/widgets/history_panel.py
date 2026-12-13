from typing import Callable, Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk, Pango
from stackslib.game import Card
from ...game.cards import format_card
from ...game.stats import MoveRecord
from ...i18n import _, _n
from .game_widgets import create_card_preview, create_mini_card

__all__ = [
    "MatchHistoryView",
    "GameHistorySidebar",
    "show_match_history_dialog",
]


def _clear_box(box: Gtk.Box):
    child = box.get_first_child()
    while child is not None:
        next_child = child.get_next_sibling()
        box.remove(child)
        child = next_child


def _clear_flowbox(flowbox: Gtk.FlowBox):
    child = flowbox.get_first_child()
    while child is not None:
        next_child = child.get_next_sibling()
        flowbox.remove(child)
        child = next_child


class MatchHistoryView(Gtk.Box):
    """Reusable two-tab widget displaying Move History and Card Pile."""

    def __init__(self, *, compact: bool = False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_hexpand(True)
        self.set_vexpand(True)

        self._compact = compact
        self._moves: list[MoveRecord] = []
        self._stack: list[Card] = []
        self._colorblind_mode = False
        self._filter_mode = "all"  # "all", "play", "draw", "special"
        self._newest_first = True
        self._history_dirty = True
        self._stack_dirty = True
        self._active = True

        self.view_stack = Adw.ViewStack()
        self.view_stack.set_hexpand(True)
        self.view_stack.set_vexpand(True)
        self.view_stack.connect("notify::visible-child-name", self._on_visible_tab_changed)

        # --- Tab 1: Move History ---
        history_page_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        history_page_box.set_hexpand(True)
        history_page_box.set_vexpand(True)

        controls_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        controls_box.add_css_class("history-controls-bar")
        if compact:
            controls_box.add_css_class("history-controls-compact")

        filter_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        filter_box.set_hexpand(True)

        self._filter_buttons: dict[str, Gtk.ToggleButton] = {}
        filter_specs = (
            [
                ("all", _("All")),
                ("play", _("Plays")),
                ("special", _("Special")),
            ]
            if compact
            else [
                ("all", _("All")),
                ("play", _("Plays")),
                ("draw", _("Draws")),
                ("special", _("Special")),
            ]
        )
        first_btn: Optional[Gtk.ToggleButton] = None
        for key, label in filter_specs:
            btn = Gtk.ToggleButton(label=label)
            btn.add_css_class("history-filter-pill")
            btn.set_valign(Gtk.Align.CENTER)
            if first_btn is None:
                first_btn = btn
                btn.set_active(True)
            else:
                btn.set_group(first_btn)
            btn.connect("toggled", self._on_filter_toggled, key)
            self._filter_buttons[key] = btn
            filter_box.append(btn)

        controls_box.append(filter_box)

        self._sort_btn = Gtk.Button()
        self._sort_btn.add_css_class("flat")
        self._sort_btn.add_css_class("circular")
        self._sort_btn.set_valign(Gtk.Align.CENTER)
        self._sort_btn.connect("clicked", self._on_sort_toggled)
        self._update_sort_button()
        controls_box.append(self._sort_btn)

        history_page_box.append(controls_box)

        self._history_list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._history_list_box.add_css_class("history-list-box")
        if compact:
            self._history_list_box.add_css_class("history-list-compact")

        self._history_scroll = Gtk.ScrolledWindow()
        self._history_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._history_scroll.set_hexpand(True)
        self._history_scroll.set_vexpand(True)
        self._history_scroll.set_child(self._history_list_box)
        history_page_box.append(self._history_scroll)

        history_page = self.view_stack.add_titled_with_icon(
            history_page_box,
            "history",
            _("Move History"),
            "document-open-recent-symbolic",
        )
        self._history_page = history_page

        # --- Tab 2: Card Pile ---
        stack_page_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        stack_page_box.set_hexpand(True)
        stack_page_box.set_vexpand(True)

        pile_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        pile_header.add_css_class("history-controls-bar")
        if compact:
            pile_header.add_css_class("history-controls-compact")

        pile_caption = Gtk.Label(label=_("Newest card on top to starting card"))
        pile_caption.add_css_class("caption")
        pile_caption.add_css_class("dim-label")
        pile_caption.set_halign(Gtk.Align.START)
        pile_caption.set_xalign(0.0)
        pile_caption.set_ellipsize(Pango.EllipsizeMode.END)
        pile_caption.set_hexpand(True)
        pile_header.append(pile_caption)

        self._pile_count_pill = Gtk.Label(label="")
        self._pile_count_pill.add_css_class("history-count-pill")
        self._pile_count_pill.add_css_class("numeric")
        self._pile_count_pill.set_valign(Gtk.Align.CENTER)
        pile_header.append(self._pile_count_pill)
        stack_page_box.append(pile_header)

        self._pile_flowbox = Gtk.FlowBox()
        self._pile_flowbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self._pile_flowbox.set_homogeneous(True)
        self._pile_flowbox.set_valign(Gtk.Align.START)
        self._pile_flowbox.set_column_spacing(10 if compact else 14)
        self._pile_flowbox.set_row_spacing(14)
        self._pile_flowbox.set_min_children_per_line(3 if compact else 4)
        self._pile_flowbox.set_max_children_per_line(4 if compact else 6)
        self._pile_flowbox.add_css_class("history-pile-grid")
        if compact:
            self._pile_flowbox.add_css_class("history-pile-compact")

        self._pile_empty_label = Gtk.Label(label=_("No cards on table yet."))
        self._pile_empty_label.add_css_class("dim-label")
        self._pile_empty_label.set_halign(Gtk.Align.CENTER)
        self._pile_empty_label.set_valign(Gtk.Align.CENTER)
        self._pile_empty_label.set_margin_top(36)
        self._pile_empty_label.set_visible(False)

        pile_container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        pile_container.set_hexpand(True)
        pile_container.set_vexpand(True)
        pile_container.append(self._pile_empty_label)
        pile_container.append(self._pile_flowbox)

        self._pile_scroll = Gtk.ScrolledWindow()
        self._pile_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._pile_scroll.set_hexpand(True)
        self._pile_scroll.set_vexpand(True)
        self._pile_scroll.set_child(pile_container)
        stack_page_box.append(self._pile_scroll)

        stack_page = self.view_stack.add_titled_with_icon(
            stack_page_box,
            "stack",
            _("Card Pile"),
            "view-grid-symbolic",
        )
        self._stack_page = stack_page

        self.append(self.view_stack)

    def set_active(self, active: bool):
        self._active = active
        if active:
            self.refresh_visible()

    def set_active_tab(self, tab_name: str):
        if tab_name in ("history", "stack"):
            self.view_stack.set_visible_child_name(tab_name)
            if self._active:
                self.refresh_visible()

    def get_active_tab(self) -> str:
        return self.view_stack.get_visible_child_name() or "history"

    def set_data(
        self,
        moves: list[MoveRecord],
        stack: list[Card],
        *,
        colorblind_mode: bool = False,
    ):
        self._moves = list(moves)
        self._stack = list(stack)
        self._colorblind_mode = colorblind_mode
        self._history_dirty = True
        self._stack_dirty = True
        self._update_filter_labels()
        if self._active:
            self.refresh_visible()

    def refresh_visible(self):
        visible = self.get_active_tab()
        if visible == "history" and self._history_dirty:
            self._render_history()
        elif visible == "stack" and self._stack_dirty:
            self._render_stack()

    def _on_visible_tab_changed(self, _stack, _param):
        if self._active:
            self.refresh_visible()

    def _on_filter_toggled(self, button: Gtk.ToggleButton, mode: str):
        if not button.get_active() or self._filter_mode == mode:
            return
        self._filter_mode = mode
        self._history_dirty = True
        if self._active:
            self.refresh_visible()

    def _on_sort_toggled(self, _button: Gtk.Button):
        self._newest_first = not self._newest_first
        self._update_sort_button()
        self._history_dirty = True
        if self._active:
            self.refresh_visible()

    def _update_sort_button(self):
        if self._newest_first:
            self._sort_btn.set_icon_name("view-sort-descending-symbolic")
            self._sort_btn.set_tooltip_text(_("Showing newest first (click for oldest first)"))
        else:
            self._sort_btn.set_icon_name("view-sort-ascending-symbolic")
            self._sort_btn.set_tooltip_text(_("Showing oldest first (click for newest first)"))

    def _update_filter_labels(self):
        if self._compact:
            return
        total = len(self._moves)
        plays = sum(1 for m in self._moves if m.action == "play")
        draws = sum(1 for m in self._moves if m.action == "draw")
        special = sum(1 for m in self._moves if m.is_special)
        counts = {
            "all": (_("All"), total),
            "play": (_("Plays"), plays),
            "draw": (_("Draws"), draws),
            "special": (_("Special"), special),
        }
        for key, (title, count) in counts.items():
            btn = self._filter_buttons.get(key)
            if btn is not None:
                btn.set_label(f"{title} ({count})" if count > 0 else title)

    def _filtered_moves(self) -> list[MoveRecord]:
        if self._filter_mode == "play":
            items = [m for m in self._moves if m.action == "play"]
        elif self._filter_mode == "draw":
            items = [m for m in self._moves if m.action == "draw"]
        elif self._filter_mode == "special":
            items = [m for m in self._moves if m.is_special]
        else:
            items = list(self._moves)
        if self._newest_first:
            items.reverse()
        return items

    def _render_history(self):
        self._history_dirty = False
        _clear_box(self._history_list_box)

        items = self._filtered_moves()
        if not items:
            empty_text = (
                _("No moves recorded yet.")
                if not self._moves
                else _("No moves match the selected filter.")
            )
            empty_label = Gtk.Label(label=empty_text)
            empty_label.add_css_class("dim-label")
            empty_label.set_halign(Gtk.Align.CENTER)
            empty_label.set_valign(Gtk.Align.CENTER)
            empty_label.set_margin_top(36)
            empty_label.set_wrap(True)
            empty_label.set_justify(Gtk.Justification.CENTER)
            self._history_list_box.append(empty_label)
            return

        for move in items:
            self._history_list_box.append(self._build_move_row(move))

        self._history_scroll.get_vadjustment().set_value(0.0)

    def _build_move_row(self, move: MoveRecord) -> Gtk.Box:
        row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        row.add_css_class("history-move-row")
        if move.is_winning_move:
            row.add_css_class("history-move-win")

        turn_label = Gtk.Label(label=f"#{move.turn_number}", xalign=0.0)
        turn_label.add_css_class("history-turn-num")
        turn_label.add_css_class("numeric")
        turn_label.add_css_class("dim-label")
        turn_label.set_valign(Gtk.Align.CENTER)
        row.append(turn_label)

        avatar = Adw.Avatar.new(26, move.player_name, not move.is_computer)
        if move.is_computer:
            avatar.set_icon_name("computer-symbolic")
        avatar.set_valign(Gtk.Align.CENTER)
        row.append(avatar)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text_box.set_hexpand(True)
        text_box.set_valign(Gtk.Align.CENTER)

        top_line = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        name_label = Gtk.Label(label=move.player_name, xalign=0.0)
        name_label.add_css_class("caption-heading")
        name_label.set_ellipsize(Pango.EllipsizeMode.END)
        top_line.append(name_label)

        if move.is_winning_move:
            win_pill = Gtk.Label(label=_("Winning move"))
            win_pill.add_css_class("history-win-pill")
            win_pill.set_valign(Gtk.Align.CENTER)
            top_line.append(win_pill)

        text_box.append(top_line)

        msg_label = Gtk.Label(label=move.message, xalign=0.0)
        msg_label.add_css_class("caption")
        msg_label.add_css_class("dim-label")
        msg_label.set_wrap(True)
        msg_label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        text_box.append(msg_label)

        row.append(text_box)

        suffix = self._build_move_suffix(move)
        if suffix is not None:
            suffix.set_valign(Gtk.Align.CENTER)
            row.append(suffix)

        return row

    def _build_move_suffix(self, move: MoveRecord) -> Optional[Gtk.Widget]:
        if move.action == "play" and move.cards:
            top_card = move.cards[-1]
            mini = create_mini_card(
                top_card,
                colorblind_mode=self._colorblind_mode,
                width=30,
                height=44,
                icon_size=16,
            )
            if len(move.cards) > 1:
                overlay = Gtk.Overlay()
                overlay.set_child(mini)
                overlay.set_halign(Gtk.Align.CENTER)
                overlay.set_valign(Gtk.Align.CENTER)

                badge = Gtk.Label(label=f"×{len(move.cards)}")
                badge.add_css_class("history-mini-stack-badge")
                badge.add_css_class("numeric")
                badge.set_halign(Gtk.Align.END)
                badge.set_valign(Gtk.Align.START)
                overlay.add_overlay(badge)
                return overlay
            return mini

        if move.action == "draw" and move.drawn_count > 0:
            pill = Gtk.Label(label=f"+{move.drawn_count}")
            pill.add_css_class("history-action-pill")
            pill.add_css_class("numeric")
            pill.add_css_class(
                "history-pill-penalty" if move.was_penalty else "history-pill-neutral"
            )
            return pill

        if move.was_skip_accept:
            pill = Gtk.Label(label=_("Skip"))
            pill.add_css_class("history-action-pill")
            pill.add_css_class("history-pill-skip")
            return pill

        if move.action == "pass":
            pill = Gtk.Label(label=_("Pass"))
            pill.add_css_class("history-action-pill")
            pill.add_css_class("history-pill-neutral")
            return pill

        return None

    def _render_stack(self):
        self._stack_dirty = False
        _clear_flowbox(self._pile_flowbox)

        total = len(self._stack)
        self._pile_count_pill.set_label(
            _n("{count} card", "{count} cards", total).format(count=total)
        )
        if total == 0:
            self._pile_empty_label.set_visible(True)
            self._pile_flowbox.set_visible(False)
            return

        self._pile_empty_label.set_visible(False)
        self._pile_flowbox.set_visible(True)

        for idx, card in enumerate(self._stack):
            card_num = total - idx
            item = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=5)
            item.set_halign(Gtk.Align.CENTER)
            item.set_valign(Gtk.Align.START)

            preview = create_card_preview(
                card,
                colorblind_mode=self._colorblind_mode,
                compact=True,
            )
            preview.set_can_target(True)
            preview.set_tooltip_text(f"#{card_num} — {format_card(card)}")
            item.append(preview)

            if idx == 0:
                caption = Gtk.Label(label=_("Top"))
                caption.add_css_class("history-pile-top-pill")
            elif idx == total - 1 and total > 1:
                caption = Gtk.Label(label=_("Start"))
                caption.add_css_class("history-pile-start-pill")
            else:
                caption = Gtk.Label(label=f"#{card_num}")
                caption.add_css_class("caption")
                caption.add_css_class("dim-label")
                caption.add_css_class("numeric")
            caption.set_halign(Gtk.Align.CENTER)
            item.append(caption)

            self._pile_flowbox.append(item)

        self._pile_scroll.get_vadjustment().set_value(0.0)


class GameHistorySidebar(Gtk.Box):
    """Overlay sidebar used during active gameplay to inspect Move History and Card Pile."""

    def __init__(self, *, on_close: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._on_close = on_close
        self._syncing_tabs = False
        self.add_css_class("history-sidebar")
        self.set_size_request(330, -1)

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

    def set_open(self, is_open: bool):
        self.history_view.set_active(is_open)

    def set_active_tab(self, tab_name: str):
        self.history_view.set_active_tab(tab_name)
        self._sync_tab_buttons(tab_name)

    def set_data(
        self,
        moves: list[MoveRecord],
        stack: list[Card],
        *,
        colorblind_mode: bool = False,
    ):
        self._history_tab_btn.set_label(
            _("History ({count})").format(count=len(moves))
            if moves
            else _("History")
        )
        self._stack_tab_btn.set_label(
            _("Pile ({count})").format(count=len(stack))
            if stack
            else _("Pile")
        )
        self.history_view.set_data(moves, stack, colorblind_mode=colorblind_mode)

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
    moves: list[MoveRecord],
    stack: list[Card],
    initial_tab: str = "history",
    colorblind_mode: bool = False,
) -> Adw.Dialog:
    dialog = Adw.Dialog()
    dialog.set_title(_("Match Replay"))
    dialog.set_content_width(640)
    dialog.set_content_height(560)

    history_view = MatchHistoryView(compact=False)
    history_view.set_data(moves, stack, colorblind_mode=colorblind_mode)
    history_view.set_active_tab(initial_tab)
    history_view.refresh_visible()

    switcher = Adw.ViewSwitcher()
    switcher.set_stack(history_view.view_stack)
    switcher.set_policy(Adw.ViewSwitcherPolicy.WIDE)

    header_bar = Adw.HeaderBar()
    header_bar.set_title_widget(switcher)

    toolbar_view = Adw.ToolbarView()
    toolbar_view.add_top_bar(header_bar)
    toolbar_view.set_content(history_view)
    dialog.set_child(toolbar_view)

    dialog.present(parent)
    return dialog

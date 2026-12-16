from typing import Callable, Optional, Sequence
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, Gtk, Pango
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ...game.stats import MoveRecord
from ...i18n import _, _n
from .history_items import (
    MoveListItem,
    MoveRowHolder,
    PileCardListItem,
    PileItemHolder,
    card_signature,
    move_signature,
)

__all__ = [
    "MatchHistoryView",
    "GameHistorySidebar",
    "show_match_history_dialog",
]


class MatchHistoryView(Gtk.Box):
    """Reusable virtualized two-tab widget displaying Move History and Card Pile."""

    def __init__(self, *, compact: bool = False):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_hexpand(True)
        self.set_vexpand(True)

        self._compact = compact
        self._moves: Sequence[MoveRecord] = ()
        self._stack: Sequence[Card] = ()
        self._colorblind_mode = False
        self._filter_mode = "all"  # "all", "play", "draw", "special"
        self._newest_first = True
        self._history_dirty = True
        self._stack_dirty = True
        self._active = True

        self._reset_history_sync()
        self._reset_stack_sync()

        self.view_stack = Adw.ViewStack()
        self.view_stack.set_hexpand(True)
        self.view_stack.set_vexpand(True)

        self._history_page = self.view_stack.add_titled_with_icon(
            self._build_history_tab(),
            "history",
            _("Move History"),
            "document-open-recent-symbolic",
        )
        self._stack_page = self.view_stack.add_titled_with_icon(
            self._build_stack_tab(),
            "stack",
            _("Card Pile"),
            "view-grid-symbolic",
        )

        self.append(self.view_stack)
        self.view_stack.connect("notify::visible-child-name", self._on_visible_tab_changed)

    def _build_history_tab(self) -> Gtk.Box:
        page_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        page_box.set_hexpand(True)
        page_box.set_vexpand(True)

        controls_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        controls_box.add_css_class("history-controls-bar")
        if self._compact:
            controls_box.add_css_class("history-controls-compact")

        filter_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        filter_box.set_hexpand(True)

        self._filter_buttons: dict[str, Gtk.ToggleButton] = {}
        filter_specs = (
            [("all", _("All")), ("play", _("Plays")), ("special", _("Special"))]
            if self._compact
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
        page_box.append(controls_box)

        self._history_empty_label = Gtk.Label(label=_("No moves recorded yet."))
        self._history_empty_label.add_css_class("dim-label")
        self._history_empty_label.set_halign(Gtk.Align.CENTER)
        self._history_empty_label.set_valign(Gtk.Align.START)
        self._history_empty_label.set_vexpand(True)
        self._history_empty_label.set_margin_top(36)
        self._history_empty_label.set_wrap(True)
        self._history_empty_label.set_justify(Gtk.Justification.CENTER)
        self._history_empty_label.set_visible(False)
        page_box.append(self._history_empty_label)

        self._history_store = Gio.ListStore.new(MoveListItem)
        self._history_selection = Gtk.NoSelection.new(self._history_store)
        self._history_factory = Gtk.SignalListItemFactory()
        self._history_factory.connect("setup", self._on_history_setup)
        self._history_factory.connect("bind", self._on_history_bind)
        self._history_factory.connect("teardown", self._on_factory_teardown)

        self._history_listview = Gtk.ListView.new(
            self._history_selection,
            self._history_factory,
        )
        self._history_listview.add_css_class("history-listview")
        if self._compact:
            self._history_listview.add_css_class("history-list-compact")

        self._history_scroll = Gtk.ScrolledWindow()
        self._history_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._history_scroll.set_hexpand(True)
        self._history_scroll.set_vexpand(True)
        self._history_scroll.set_child(self._history_listview)
        page_box.append(self._history_scroll)
        return page_box

    def _build_stack_tab(self) -> Gtk.Box:
        page_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        page_box.set_hexpand(True)
        page_box.set_vexpand(True)

        pile_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        pile_header.add_css_class("history-controls-bar")
        if self._compact:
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
        page_box.append(pile_header)

        self._pile_empty_label = Gtk.Label(label=_("No cards on table yet."))
        self._pile_empty_label.add_css_class("dim-label")
        self._pile_empty_label.set_halign(Gtk.Align.CENTER)
        self._pile_empty_label.set_valign(Gtk.Align.START)
        self._pile_empty_label.set_vexpand(True)
        self._pile_empty_label.set_margin_top(36)
        self._pile_empty_label.set_visible(False)
        page_box.append(self._pile_empty_label)

        self._stack_store = Gio.ListStore.new(PileCardListItem)
        self._stack_selection = Gtk.NoSelection.new(self._stack_store)
        self._stack_factory = Gtk.SignalListItemFactory()
        self._stack_factory.connect("setup", self._on_stack_setup)
        self._stack_factory.connect("bind", self._on_stack_bind)
        self._stack_factory.connect("teardown", self._on_factory_teardown)

        self._pile_gridview = Gtk.GridView.new(
            self._stack_selection,
            self._stack_factory,
        )
        self._pile_gridview.set_min_columns(3 if self._compact else 4)
        self._pile_gridview.set_max_columns(4 if self._compact else 6)
        self._pile_gridview.add_css_class("history-gridview")
        if self._compact:
            self._pile_gridview.add_css_class("history-pile-compact")

        self._pile_scroll = Gtk.ScrolledWindow()
        self._pile_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._pile_scroll.set_hexpand(True)
        self._pile_scroll.set_vexpand(True)
        self._pile_scroll.set_child(self._pile_gridview)
        page_box.append(self._pile_scroll)
        return page_box

    @staticmethod
    def _configure_list_item(list_item: Gtk.ListItem):
        for method_name in ("set_activatable", "set_selectable", "set_focusable"):
            setter = getattr(list_item, method_name, None)
            if setter is not None:
                setter(False)

    def _on_history_setup(self, _factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem):
        self._configure_list_item(list_item)
        holder = MoveRowHolder()
        list_item._holder = holder
        list_item.set_child(holder.row)

    def _on_history_bind(self, _factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem):
        item = list_item.get_item()
        holder: Optional[MoveRowHolder] = getattr(list_item, "_holder", None)
        if isinstance(item, MoveListItem) and holder is not None:
            holder.bind(item.move, self._colorblind_mode)

    def _on_stack_setup(self, _factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem):
        self._configure_list_item(list_item)
        holder = PileItemHolder()
        list_item._holder = holder
        list_item.set_child(holder.root)

    def _on_stack_bind(self, _factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem):
        item = list_item.get_item()
        holder: Optional[PileItemHolder] = getattr(list_item, "_holder", None)
        if isinstance(item, PileCardListItem) and holder is not None:
            holder.bind(item, self._colorblind_mode)

    @staticmethod
    def _on_factory_teardown(_factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem):
        if hasattr(list_item, "_holder"):
            delattr(list_item, "_holder")

    def _reset_history_sync(self):
        self._synced_moves_source: Optional[Sequence[MoveRecord]] = None
        self._synced_moves_len = 0
        self._synced_last_move_sig: Optional[tuple] = None
        self._synced_history_cb: Optional[bool] = None
        self._synced_history_filter: Optional[str] = None
        self._synced_history_newest: Optional[bool] = None

    def _reset_stack_sync(self):
        self._synced_stack_source: Optional[Sequence[Card]] = None
        self._synced_stack_len = 0
        self._synced_top_card_sig: Optional[tuple[Optional[CardType], Optional[CardColor]]] = None
        self._synced_stack_cb: Optional[bool] = None

    def _release_models(self):
        if self._history_store.get_n_items() > 0:
            self._history_store.remove_all()
        if self._stack_store.get_n_items() > 0:
            self._stack_store.remove_all()
        self._reset_history_sync()
        self._reset_stack_sync()
        self._history_dirty = True
        self._stack_dirty = True

    def clear(self):
        self._moves = ()
        self._stack = ()
        self._release_models()
        self._update_filter_labels()
        self._pile_count_pill.set_label(
            _n("{count} card", "{count} cards", 0).format(count=0)
        )

    def set_active(self, active: bool):
        was_active = self._active
        self._active = active
        if active:
            self.refresh_visible()
        elif was_active:
            self._release_models()

    def set_active_tab(self, tab_name: str):
        if tab_name in ("history", "stack"):
            self.view_stack.set_visible_child_name(tab_name)
            if self._active:
                self.refresh_visible()

    def get_active_tab(self) -> str:
        return self.view_stack.get_visible_child_name() or "history"

    def set_data(
        self,
        moves: Sequence[MoveRecord],
        stack: Sequence[Card],
        *,
        colorblind_mode: bool = False,
    ):
        self._moves = moves
        self._stack = stack
        self._colorblind_mode = colorblind_mode
        self._history_dirty = True
        self._stack_dirty = True
        self._update_filter_labels()
        if self._active:
            self.refresh_visible()

    def refresh_visible(self):
        visible = self.get_active_tab()
        if visible == "history":
            if self._stack_store.get_n_items() > 0:
                self._stack_store.remove_all()
                self._reset_stack_sync()
                self._stack_dirty = True
            if self._history_dirty:
                self._render_history()
        elif visible == "stack":
            if self._history_store.get_n_items() > 0:
                self._history_store.remove_all()
                self._reset_history_sync()
                self._history_dirty = True
            if self._stack_dirty:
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
        plays = draws = special = 0
        for m in self._moves:
            if m.action == "play":
                plays += 1
            elif m.action == "draw":
                draws += 1
            if m.is_special:
                special += 1
        counts = {
            "all": (_("All"), len(self._moves)),
            "play": (_("Plays"), plays),
            "draw": (_("Draws"), draws),
            "special": (_("Special"), special),
        }
        for key, (title, count) in counts.items():
            btn = self._filter_buttons.get(key)
            if btn is not None:
                btn.set_label(f"{title} ({count})" if count > 0 else title)

    def _matches_filter(self, move: MoveRecord) -> bool:
        if self._filter_mode == "play":
            return move.action == "play"
        if self._filter_mode == "draw":
            return move.action == "draw"
        if self._filter_mode == "special":
            return move.is_special
        return True

    def _update_history_empty_state(self):
        has_items = self._history_store.get_n_items() > 0
        if has_items:
            self._history_empty_label.set_visible(False)
            self._history_scroll.set_visible(True)
            return
        empty_text = (
            _("No moves recorded yet.")
            if not self._moves
            else _("No moves match the selected filter.")
        )
        self._history_empty_label.set_label(empty_text)
        self._history_empty_label.set_visible(True)
        self._history_scroll.set_visible(False)

    def _render_history(self):
        self._history_dirty = False
        moves = self._moves
        total = len(moves)
        can_incremental = (
            self._synced_moves_source is moves
            and self._synced_history_cb == self._colorblind_mode
            and self._synced_history_filter == self._filter_mode
            and self._synced_history_newest == self._newest_first
            and total >= self._synced_moves_len > 0
        )

        if can_incremental:
            old_len = self._synced_moves_len
            prev_last = moves[old_len - 1]
            if move_signature(prev_last) != self._synced_last_move_sig and self._matches_filter(prev_last):
                n_store = self._history_store.get_n_items()
                idx = 0 if self._newest_first else (n_store - 1)
                if n_store > 0:
                    existing = self._history_store.get_item(idx)
                    if isinstance(existing, MoveListItem) and existing.move is prev_last:
                        self._history_store.splice(idx, 1, [MoveListItem(prev_last)])
                    else:
                        insert_idx = 0 if self._newest_first else n_store
                        self._history_store.splice(insert_idx, 0, [MoveListItem(prev_last)])
                else:
                    self._history_store.append(MoveListItem(prev_last))

            if total > old_len:
                new_matching = [
                    MoveListItem(moves[i])
                    for i in range(old_len, total)
                    if self._matches_filter(moves[i])
                ]
                if new_matching:
                    if self._newest_first:
                        new_matching.reverse()
                        self._history_store.splice(0, 0, new_matching)
                    else:
                        self._history_store.splice(
                            self._history_store.get_n_items(), 0, new_matching
                        )

            self._synced_moves_len = total
            self._synced_last_move_sig = move_signature(moves[-1]) if total > 0 else None
            self._update_history_empty_state()
            return

        indices = range(total - 1, -1, -1) if self._newest_first else range(total)
        items = [MoveListItem(moves[i]) for i in indices if self._matches_filter(moves[i])]
        self._history_store.splice(0, self._history_store.get_n_items(), items)
        self._synced_moves_source = moves
        self._synced_moves_len = total
        self._synced_last_move_sig = move_signature(moves[-1]) if total > 0 else None
        self._synced_history_cb = self._colorblind_mode
        self._synced_history_filter = self._filter_mode
        self._synced_history_newest = self._newest_first
        self._update_history_empty_state()
        self._history_scroll.get_vadjustment().set_value(0.0)

    def _render_stack(self):
        self._stack_dirty = False
        stack = self._stack
        total = len(stack)
        self._pile_count_pill.set_label(
            _n("{count} card", "{count} cards", total).format(count=total)
        )
        if total == 0:
            if self._stack_store.get_n_items() > 0:
                self._stack_store.remove_all()
            self._reset_stack_sync()
            self._pile_empty_label.set_visible(True)
            self._pile_scroll.set_visible(False)
            return

        self._pile_empty_label.set_visible(False)
        self._pile_scroll.set_visible(True)

        top_sig = card_signature(stack[0])
        can_incremental = (
            self._synced_stack_source is stack
            and self._synced_stack_cb == self._colorblind_mode
            and total >= self._synced_stack_len > 0
            and self._stack_store.get_n_items() == self._synced_stack_len
        )

        if can_incremental:
            old_len = self._synced_stack_len
            added = total - old_len
            if added > 0:
                new_items = [
                    PileCardListItem(stack[i], card_num=total - i, is_top=(i == 0), is_start=False)
                    for i in range(added)
                ]
                demoted_prev_top = PileCardListItem(
                    stack[added],
                    card_num=old_len,
                    is_top=False,
                    is_start=(old_len == 1),
                )
                self._stack_store.splice(0, 1, new_items + [demoted_prev_top])
            elif top_sig != self._synced_top_card_sig:
                self._stack_store.splice(
                    0,
                    1,
                    [PileCardListItem(stack[0], card_num=total, is_top=True, is_start=False)],
                )
            self._synced_stack_len = total
            self._synced_top_card_sig = top_sig
            return

        items = [
            PileCardListItem(
                card,
                card_num=total - idx,
                is_top=(idx == 0),
                is_start=(idx == total - 1 and total > 1),
            )
            for idx, card in enumerate(stack)
        ]
        self._stack_store.splice(0, self._stack_store.get_n_items(), items)
        self._synced_stack_source = stack
        self._synced_stack_len = total
        self._synced_top_card_sig = top_sig
        self._synced_stack_cb = self._colorblind_mode
        self._pile_scroll.get_vadjustment().set_value(0.0)


class GameHistorySidebar(Gtk.Box):
    """Overlay sidebar used during active gameplay to inspect Move History and Card Pile."""

    def __init__(self, *, on_close: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._on_close = on_close
        self._syncing_tabs = False
        self._last_moves_count = -1
        self._last_stack_count = -1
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
    ):
        self.set_counts(len(moves), len(stack))
        self.history_view.set_data(moves, stack, colorblind_mode=colorblind_mode)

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

    dialog.connect("closed", lambda _d: history_view.clear())
    dialog.present(parent)
    return dialog

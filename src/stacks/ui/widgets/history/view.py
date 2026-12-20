import time
from typing import Callable, Optional, Sequence
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gdk, Gio, GLib, Gtk, Pango
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ....game.stats import MoveRecord
from ....i18n import _, _n
from ..cards import CardTextureCache, get_card_texture_cache
from .avatar_cache import get_avatar_texture_cache
from .items import (
    MoveListItem,
    MoveRowHolder,
    PileCardListItem,
    PileItemHolder,
    card_signature,
    move_signature,
)

__all__ = ["MatchHistoryView"]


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
        self._current_scale: float = 1.0
        self._history_holders: set[MoveRowHolder] = set()
        self._stack_holders: set[PileItemHolder] = set()
        self._style_manager = Adw.StyleManager.get_default()
        self._dark_handler_id: Optional[int] = None
        self._high_contrast_handler_id: Optional[int] = None
        self._settings = Gtk.Settings.get_default()
        self._font_handler_id: Optional[int] = None
        self._dpi_handler_id: Optional[int] = None
        self._scale_factor_handler_id: Optional[int] = None
        self._surface: Optional[Gdk.Surface] = None
        self._surface_scale_handler_id: Optional[int] = None
        self._prewarm_idle_id: Optional[int] = None
        self._prewarm_state: Optional[dict] = None
        self._refresh_timeout_id: Optional[int] = None
        self._defer_started_ts: float = 0.0
        self._last_scroll_ts: float = 0.0
        self._programmatic_scroll = False
        self._move_item_pool: list[MoveListItem] = []
        self._move_item_pool_source: Optional[Sequence[MoveRecord]] = None
        self._filter_counts_override: Optional[tuple[int, int, int]] = None
        self._counted_moves_source: Optional[Sequence[MoveRecord]] = None
        self._counted_moves_len = 0
        self._counted_plays = 0
        self._counted_draws = 0
        self._counted_special = 0
        self._last_filter_labels: dict[str, str] = {}
        self._last_pile_count_label = ""
        self._signal_connections: list[tuple[object, int]] = []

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
        self._connect_tracked(
            self.view_stack, "notify::visible-child-name", self._on_visible_tab_changed
        )
        self._connect_tracked(self, "map", self._on_map)
        self._connect_tracked(self, "unmap", self._on_unmap)

    def _connect_tracked(self, obj, signal: str, callback, *args):
        handler_id = obj.connect(signal, callback, *args)
        self._signal_connections.append((obj, handler_id))
        return handler_id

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
            self._connect_tracked(btn, "toggled", self._on_filter_toggled, key)
            self._filter_buttons[key] = btn
            filter_box.append(btn)
        controls_box.append(filter_box)

        self._sort_btn = Gtk.Button()
        self._sort_btn.add_css_class("flat")
        self._sort_btn.add_css_class("circular")
        self._sort_btn.set_valign(Gtk.Align.CENTER)
        self._connect_tracked(self._sort_btn, "clicked", self._on_sort_toggled)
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
        self._connect_tracked(self._history_factory, "setup", self._on_history_setup)
        self._connect_tracked(self._history_factory, "bind", self._on_history_bind)
        self._connect_tracked(self._history_factory, "unbind", self._on_factory_unbind)
        self._connect_tracked(self._history_factory, "teardown", self._on_factory_teardown)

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
        self._connect_tracked(
            self._history_scroll.get_vadjustment(),
            "value-changed",
            self._on_scroll_value_changed,
        )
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
        self._connect_tracked(self._stack_factory, "setup", self._on_stack_setup)
        self._connect_tracked(self._stack_factory, "bind", self._on_stack_bind)
        self._connect_tracked(self._stack_factory, "unbind", self._on_factory_unbind)
        self._connect_tracked(self._stack_factory, "teardown", self._on_factory_teardown)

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
        self._connect_tracked(
            self._pile_scroll.get_vadjustment(),
            "value-changed",
            self._on_scroll_value_changed,
        )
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
        self._history_holders.add(holder)
        list_item.set_child(holder.row)

    def _on_history_bind(self, _factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem):
        item = list_item.get_item()
        holder: Optional[MoveRowHolder] = getattr(list_item, "_holder", None)
        if isinstance(item, MoveListItem) and holder is not None:
            holder.bind(
                item.move,
                self._colorblind_mode,
                ref_widget=self,
                scale=self._current_scale,
            )

    def _on_stack_setup(self, _factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem):
        self._configure_list_item(list_item)
        holder = PileItemHolder()
        list_item._holder = holder
        self._stack_holders.add(holder)
        list_item.set_child(holder.root)

    def _on_stack_bind(self, _factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem):
        item = list_item.get_item()
        holder: Optional[PileItemHolder] = getattr(list_item, "_holder", None)
        if isinstance(item, PileCardListItem) and holder is not None:
            holder.bind(
                item,
                self._colorblind_mode,
                ref_widget=self,
                scale=self._current_scale,
            )

    @staticmethod
    def _on_factory_unbind(_factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem):
        holder = getattr(list_item, "_holder", None)
        if holder is not None:
            holder.unbind()

    def _on_factory_teardown(self, _factory: Gtk.SignalListItemFactory, list_item: Gtk.ListItem):
        holder = getattr(list_item, "_holder", None)
        if holder is not None:
            holder.teardown()
            if isinstance(holder, MoveRowHolder):
                self._history_holders.discard(holder)
            elif isinstance(holder, PileItemHolder):
                self._stack_holders.discard(holder)
            delattr(list_item, "_holder")

    def _on_map(self, _widget: Gtk.Widget):
        # Ensure texture caches connect their style/font listeners before ours.
        get_card_texture_cache()
        get_avatar_texture_cache()
        self._current_scale = CardTextureCache.widget_scale(self)
        if self._dark_handler_id is None:
            self._dark_handler_id = self._style_manager.connect(
                "notify::dark",
                self._on_display_state_changed,
            )
        if self._high_contrast_handler_id is None:
            self._high_contrast_handler_id = self._style_manager.connect(
                "notify::high-contrast",
                self._on_display_state_changed,
            )
        if self._settings is not None:
            if self._font_handler_id is None:
                self._font_handler_id = self._settings.connect(
                    "notify::gtk-font-name",
                    self._on_display_state_changed,
                )
            if self._dpi_handler_id is None:
                self._dpi_handler_id = self._settings.connect(
                    "notify::gtk-xft-dpi",
                    self._on_display_state_changed,
                )
        if self._scale_factor_handler_id is None:
            self._scale_factor_handler_id = self.connect(
                "notify::scale-factor",
                self._on_display_state_changed,
            )
        native = self.get_native()
        surface = native.get_surface() if native is not None else None
        if surface is not None and surface is not self._surface:
            self._disconnect_surface_scale()
            self._surface = surface
            if surface.find_property("scale") is not None:
                self._surface_scale_handler_id = surface.connect(
                    "notify::scale",
                    self._on_display_state_changed,
                )
        self._refresh_bound_textures()
        if self._active:
            self._schedule_texture_prewarm()

    def _disconnect_surface_scale(self):
        if self._surface is not None and self._surface_scale_handler_id is not None:
            self._surface.disconnect(self._surface_scale_handler_id)
        self._surface = None
        self._surface_scale_handler_id = None

    def _on_unmap(self, _widget: Gtk.Widget):
        self._cancel_deferred_refresh()
        self._cancel_texture_prewarm()
        if self._dark_handler_id is not None:
            self._style_manager.disconnect(self._dark_handler_id)
            self._dark_handler_id = None
        if self._high_contrast_handler_id is not None:
            self._style_manager.disconnect(self._high_contrast_handler_id)
            self._high_contrast_handler_id = None
        if self._settings is not None:
            if self._font_handler_id is not None:
                self._settings.disconnect(self._font_handler_id)
                self._font_handler_id = None
            if self._dpi_handler_id is not None:
                self._settings.disconnect(self._dpi_handler_id)
                self._dpi_handler_id = None
        if self._scale_factor_handler_id is not None:
            self.disconnect(self._scale_factor_handler_id)
            self._scale_factor_handler_id = None
        self._disconnect_surface_scale()

    def _on_display_state_changed(self, *_args):
        self._current_scale = CardTextureCache.widget_scale(self)
        self._refresh_bound_textures()
        if self._active and self.get_mapped():
            self._schedule_texture_prewarm()

    def _refresh_bound_textures(self):
        scale = self._current_scale
        for holder in self._history_holders:
            holder.refresh_texture(ref_widget=self, scale=scale)
        for holder in self._stack_holders:
            holder.refresh_texture(ref_widget=self, scale=scale)

    def _cancel_texture_prewarm(self):
        if self._prewarm_idle_id is not None:
            GLib.source_remove(self._prewarm_idle_id)
            self._prewarm_idle_id = None
        self._prewarm_state = None

    def _schedule_texture_prewarm(self):
        self._cancel_texture_prewarm()
        if not self._active or not self.get_mapped():
            return
        tab = self.get_active_tab()
        if tab == "history":
            source = self._moves
            total = len(source)
            if total == 0:
                return
            self._prewarm_state = {
                "tab": "history",
                "source": source,
                "idx": total - 1 if self._newest_first else 0,
                "step": -1 if self._newest_first else 1,
                "remaining": total,
                "seen": set(),
                "size_tier": "mini",
                "shadow_profile": "mini_flat",
                "colorblind": self._colorblind_mode,
                "scale": self._current_scale,
            }
        elif tab == "stack":
            source = self._stack
            total = len(source)
            if total == 0:
                return
            self._prewarm_state = {
                "tab": "stack",
                "source": source,
                "idx": 0,
                "step": 1,
                "remaining": total,
                "seen": set(),
                "size_tier": "preview",
                "shadow_profile": "preview_flat",
                "colorblind": self._colorblind_mode,
                "scale": self._current_scale,
            }
        else:
            return
        self._prewarm_idle_id = GLib.idle_add(
            self._on_prewarm_idle,
            priority=GLib.PRIORITY_LOW,
        )

    def _on_prewarm_idle(self) -> bool:
        state = self._prewarm_state
        if state is None or not self._active or not self.get_mapped():
            self._prewarm_idle_id = None
            self._prewarm_state = None
            return False

        cache = get_card_texture_cache()
        tab = state["tab"]
        source = state["source"]
        idx = state["idx"]
        step = state["step"]
        remaining = state["remaining"]
        seen: set[tuple[Optional[CardType], Optional[CardColor]]] = state["seen"]
        size_tier = state["size_tier"]
        shadow_profile = state["shadow_profile"]
        colorblind = state["colorblind"]
        scale = state["scale"]

        rendered = 0
        scanned = 0
        max_render_per_tick = 4
        max_scan_per_tick = 128
        max_unique_cards = 65

        while (
            remaining > 0
            and rendered < max_render_per_tick
            and scanned < max_scan_per_tick
            and len(seen) < max_unique_cards
        ):
            if idx < 0 or idx >= len(source):
                remaining = 0
                break
            entry = source[idx]
            idx += step
            remaining -= 1
            scanned += 1

            if tab == "history":
                if entry.action != "play" or not entry.cards:
                    continue
                card = entry.cards[-1]
            else:
                card = entry

            sig = (card.card_type, card.color)
            if sig in seen:
                continue
            seen.add(sig)
            if not cache.has_texture(
                card,
                size_tier=size_tier,
                shadow_profile=shadow_profile,
                colorblind_mode=colorblind,
                scale=scale,
            ):
                cache.get_texture(
                    self,
                    card,
                    size_tier=size_tier,
                    shadow_profile=shadow_profile,
                    colorblind_mode=colorblind,
                    scale=scale,
                )
                rendered += 1

        state["idx"] = idx
        state["remaining"] = remaining
        if remaining <= 0 or len(seen) >= max_unique_cards:
            self._prewarm_idle_id = None
            self._prewarm_state = None
            return False
        return True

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

    def _on_scroll_value_changed(self, _adj: Gtk.Adjustment):
        if self._active and not self._programmatic_scroll:
            self._last_scroll_ts = time.monotonic()

    def _reset_scroll_value(self, scroll: Gtk.ScrolledWindow):
        self._programmatic_scroll = True
        try:
            scroll.get_vadjustment().set_value(0.0)
        finally:
            self._programmatic_scroll = False

    def _cancel_deferred_refresh(self):
        if self._refresh_timeout_id is not None:
            GLib.source_remove(self._refresh_timeout_id)
            self._refresh_timeout_id = None
        self._defer_started_ts = 0.0

    def _is_active_tab_synced(self) -> bool:
        visible = self.get_active_tab()
        if visible == "history":
            return self._synced_moves_source is not None and self._synced_moves_len > 0
        if visible == "stack":
            return self._synced_stack_source is not None and self._synced_stack_len > 0
        return False

    def _schedule_deferred_refresh(self, delay_ms: int = 100):
        if self._refresh_timeout_id is not None:
            return
        self._defer_started_ts = time.monotonic()
        self._refresh_timeout_id = GLib.timeout_add(
            delay_ms,
            self._on_deferred_refresh,
        )

    def _on_deferred_refresh(self) -> bool:
        if not self._active:
            self._refresh_timeout_id = None
            self._defer_started_ts = 0.0
            return False
        now = time.monotonic()
        if (now - self._last_scroll_ts) < 0.15 and (now - self._defer_started_ts) < 0.60:
            return True
        self._refresh_timeout_id = None
        self._defer_started_ts = 0.0
        self.refresh_visible()
        return False

    def _release_models(self):
        self._cancel_deferred_refresh()
        self._cancel_texture_prewarm()
        if self._history_store.get_n_items() > 0:
            self._history_store.remove_all()
        if self._stack_store.get_n_items() > 0:
            self._stack_store.remove_all()
        self._move_item_pool.clear()
        self._move_item_pool_source = None
        self._reset_history_sync()
        self._reset_stack_sync()
        self._counted_moves_source = None
        self._counted_moves_len = 0
        self._counted_plays = 0
        self._counted_draws = 0
        self._counted_special = 0
        self._history_dirty = True
        self._stack_dirty = True

    def clear(self):
        self._moves = ()
        self._stack = ()
        self._filter_counts_override = None
        self._release_models()
        self._update_filter_labels()
        zero_label = _n("{count} card", "{count} cards", 0).format(count=0)
        if zero_label != self._last_pile_count_label:
            self._last_pile_count_label = zero_label
            self._pile_count_pill.set_label(zero_label)

    def dispose(self):
        self._active = False
        self.clear()
        self._on_unmap(self)
        for holder in list(self._history_holders):
            holder.teardown()
        self._history_holders.clear()
        for holder in list(self._stack_holders):
            holder.teardown()
        self._stack_holders.clear()
        self._history_listview.set_model(None)
        self._history_listview.set_factory(None)
        self._pile_gridview.set_model(None)
        self._pile_gridview.set_factory(None)
        for obj, handler_id in self._signal_connections:
            obj.disconnect(handler_id)
        self._signal_connections.clear()

    def set_active(self, active: bool):
        was_active = self._active
        self._active = active
        if active:
            self.refresh_visible()
        elif was_active:
            self._cancel_deferred_refresh()
            self._cancel_texture_prewarm()

    def set_active_tab(self, tab_name: str):
        if tab_name in ("history", "stack"):
            changed = self.get_active_tab() != tab_name
            if changed:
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
        filter_counts: Optional[tuple[int, int, int]] = None,
        defer: bool = False,
    ):
        self._moves = moves
        self._stack = stack
        self._colorblind_mode = colorblind_mode
        self._filter_counts_override = filter_counts
        self._history_dirty = True
        self._stack_dirty = True
        self._update_filter_labels()
        if self._active:
            if defer and self._is_active_tab_synced():
                self._schedule_deferred_refresh()
            else:
                self.refresh_visible()

    def refresh_visible(self):
        self._cancel_deferred_refresh()
        visible = self.get_active_tab()
        if visible == "history":
            if self._history_dirty:
                if self._render_history():
                    self._schedule_texture_prewarm()
        elif visible == "stack":
            if self._stack_dirty:
                if self._render_stack():
                    self._schedule_texture_prewarm()

    def _on_visible_tab_changed(self, _stack, _param):
        self._cancel_texture_prewarm()
        if self._active:
            self.refresh_visible()
            if self._prewarm_idle_id is None:
                self._schedule_texture_prewarm()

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
        moves = self._moves
        total = len(moves)
        if self._filter_counts_override is not None:
            plays, draws, special = self._filter_counts_override
        else:
            if self._counted_moves_source is not moves or total < self._counted_moves_len:
                self._counted_moves_source = moves
                self._counted_moves_len = 0
                self._counted_plays = 0
                self._counted_draws = 0
                self._counted_special = 0
            if total > self._counted_moves_len:
                for i in range(self._counted_moves_len, total):
                    m = moves[i]
                    if m.action == "play":
                        self._counted_plays += 1
                    elif m.action == "draw":
                        self._counted_draws += 1
                    if m.is_special:
                        self._counted_special += 1
                self._counted_moves_len = total
            plays = self._counted_plays
            draws = self._counted_draws
            special = self._counted_special

        counts = {
            "all": (_("All"), total),
            "play": (_("Plays"), plays),
            "draw": (_("Draws"), draws),
            "special": (_("Special"), special),
        }
        for key, (title, count) in counts.items():
            btn = self._filter_buttons.get(key)
            if btn is not None:
                label = f"{title} ({count})" if count > 0 else title
                if self._last_filter_labels.get(key) != label:
                    self._last_filter_labels[key] = label
                    btn.set_label(label)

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

    def _sync_move_item_pool(self, moves: Sequence[MoveRecord]) -> list[MoveListItem]:
        total = len(moves)
        if self._move_item_pool_source is not moves or total < len(self._move_item_pool):
            self._move_item_pool = [MoveListItem(m) for m in moves]
            self._move_item_pool_source = moves
        elif total > len(self._move_item_pool):
            self._move_item_pool.extend(
                MoveListItem(moves[i]) for i in range(len(self._move_item_pool), total)
            )
        return self._move_item_pool

    def _render_history(self) -> bool:
        self._history_dirty = False
        moves = self._moves
        total = len(moves)
        pool = self._sync_move_item_pool(moves)

        can_incremental = (
            self._synced_moves_source is moves
            and self._synced_history_filter == self._filter_mode
            and self._synced_history_newest == self._newest_first
            and total >= self._synced_moves_len > 0
        )

        if can_incremental:
            changed = False
            if self._synced_history_cb != self._colorblind_mode:
                self._synced_history_cb = self._colorblind_mode
                scale = self._current_scale
                for holder in self._history_holders:
                    holder.refresh_texture(
                        ref_widget=self,
                        scale=scale,
                        colorblind_mode=self._colorblind_mode,
                    )
                changed = True

            old_len = self._synced_moves_len
            prev_last = moves[old_len - 1]
            if move_signature(prev_last) != self._synced_last_move_sig:
                fresh_item = MoveListItem(prev_last)
                pool[old_len - 1] = fresh_item
                if self._matches_filter(prev_last):
                    n_store = self._history_store.get_n_items()
                    idx = 0 if self._newest_first else (n_store - 1)
                    if n_store > 0:
                        existing = self._history_store.get_item(idx)
                        if isinstance(existing, MoveListItem) and existing.move is prev_last:
                            self._history_store.splice(idx, 1, [fresh_item])
                        else:
                            insert_idx = 0 if self._newest_first else n_store
                            self._history_store.splice(insert_idx, 0, [fresh_item])
                    else:
                        self._history_store.append(fresh_item)
                changed = True

            if total > old_len:
                if self._filter_mode == "all":
                    new_matching = pool[old_len:total]
                else:
                    new_matching = [
                        pool[i]
                        for i in range(old_len, total)
                        if self._matches_filter(moves[i])
                    ]
                if new_matching:
                    if self._newest_first:
                        new_matching = list(reversed(new_matching))
                        self._history_store.splice(0, 0, new_matching)
                    else:
                        self._history_store.splice(
                            self._history_store.get_n_items(), 0, new_matching
                        )
                    changed = True

            if changed or total != old_len:
                self._synced_moves_len = total
                self._synced_last_move_sig = move_signature(moves[-1]) if total > 0 else None
                self._update_history_empty_state()
            return changed

        if self._filter_mode == "all":
            items = list(reversed(pool)) if self._newest_first else list(pool)
        elif self._newest_first:
            items = [pool[i] for i in range(total - 1, -1, -1) if self._matches_filter(moves[i])]
        else:
            items = [pool[i] for i in range(total) if self._matches_filter(moves[i])]

        self._history_store.splice(0, self._history_store.get_n_items(), items)
        self._synced_moves_source = moves
        self._synced_moves_len = total
        self._synced_last_move_sig = move_signature(moves[-1]) if total > 0 else None
        self._synced_history_cb = self._colorblind_mode
        self._synced_history_filter = self._filter_mode
        self._synced_history_newest = self._newest_first
        self._update_history_empty_state()
        self._reset_scroll_value(self._history_scroll)
        return total > 0

    def _render_stack(self) -> bool:
        self._stack_dirty = False
        stack = self._stack
        total = len(stack)
        count_label = _n("{count} card", "{count} cards", total).format(count=total)
        if count_label != self._last_pile_count_label:
            self._last_pile_count_label = count_label
            self._pile_count_pill.set_label(count_label)
        if total == 0:
            if self._stack_store.get_n_items() > 0:
                self._stack_store.remove_all()
            self._reset_stack_sync()
            self._pile_empty_label.set_visible(True)
            self._pile_scroll.set_visible(False)
            return False

        self._pile_empty_label.set_visible(False)
        self._pile_scroll.set_visible(True)

        top_sig = card_signature(stack[0])
        can_incremental = (
            self._synced_stack_source is stack
            and total >= self._synced_stack_len > 0
            and self._stack_store.get_n_items() == self._synced_stack_len
        )

        if can_incremental:
            changed = False
            if self._synced_stack_cb != self._colorblind_mode:
                self._synced_stack_cb = self._colorblind_mode
                scale = self._current_scale
                for holder in self._stack_holders:
                    holder.refresh_texture(
                        ref_widget=self,
                        scale=scale,
                        colorblind_mode=self._colorblind_mode,
                    )
                changed = True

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
                changed = True
            elif top_sig != self._synced_top_card_sig:
                self._stack_store.splice(
                    0,
                    1,
                    [PileCardListItem(stack[0], card_num=total, is_top=True, is_start=False)],
                )
                changed = True
            self._synced_stack_len = total
            self._synced_top_card_sig = top_sig
            return changed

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
        self._reset_scroll_value(self._pile_scroll)
        return True



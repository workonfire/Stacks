from typing import Any, Callable, Iterable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, GLib, Gtk
from stackslib.game import Player
from ...size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)
from .player_card import PlayerCard

_PLAYERS_STRIP_SPACING: dict[str, int] = {
    SIZE_TIER_NORMAL: 12,
    SIZE_TIER_MEDIUM: 9,
    SIZE_TIER_COMPACT: 7,
}


class PlayersStrip(Gtk.ScrolledWindow):
    """Horizontally scrollable strip of PlayerCards with smooth centering on the active player."""

    def __init__(self, *, is_instant_scroll: Callable[[], bool]):
        super().__init__()
        self._is_instant_scroll = is_instant_scroll
        self.player_cards: dict[Any, PlayerCard] = {}
        self._scroll_anim: Optional[Adw.TimedAnimation] = None
        self._scroll_idle_id: Optional[int] = None
        self._last_scrolled_active_card: Optional[PlayerCard] = None
        self._recent_blocked_card: Optional[PlayerCard] = None
        self._size_tier = SIZE_TIER_NORMAL

        self.players_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.players_box.set_halign(Gtk.Align.CENTER)
        self.players_box.add_css_class("players-box")

        self.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.set_propagate_natural_height(True)
        self.set_overlay_scrolling(True)
        self.set_kinetic_scrolling(True)
        self.set_hexpand(True)
        self.set_child(self.players_box)

        wheel = Gtk.EventControllerScroll.new(Gtk.EventControllerScrollFlags.VERTICAL)
        wheel.connect("scroll", self._on_wheel_scroll)
        self.add_controller(wheel)

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        self.players_box.set_spacing(_PLAYERS_STRIP_SPACING[normalized])
        for card_widget in self.player_cards.values():
            card_widget.set_size_tier(normalized)

    def add_player(
        self,
        key: Any,
        player: Player,
        *,
        initial_count: Optional[int] = None,
    ) -> PlayerCard:
        card_widget = PlayerCard(player, initial_count=initial_count)
        card_widget.set_size_tier(self._size_tier)
        self.player_cards[key] = card_widget
        self.players_box.append(card_widget)
        return card_widget

    def get(self, key: Any) -> Optional[PlayerCard]:
        return self.player_cards.get(key)

    def flash_effect(self, key: Any, effect: str, duration_ms: int = 1000):
        card = self.player_cards.get(key)
        if card is not None:
            if effect == "blocked":
                self._recent_blocked_card = card
            card.flash_effect(effect, duration_ms=duration_ms)

    def consume_recent_blocked(self) -> Optional[PlayerCard]:
        card = self._recent_blocked_card
        self._recent_blocked_card = None
        return card

    def update_players(
        self,
        rows: Iterable[tuple[PlayerCard, bool, int, int]],
        *,
        animate_counts: bool,
        reduce_animations: bool,
    ):
        self._recent_blocked_card = None
        active_card: Optional[PlayerCard] = None
        for card_widget, is_active, skipped_turns, card_count in rows:
            card_widget.set_active(is_active)
            card_widget.set_skipped_turns(
                skipped_turns,
                animate=True,
                reduce_animations=reduce_animations,
            )
            card_widget.update_count(
                card_count,
                animate=animate_counts,
                reduce_animations=reduce_animations,
            )
            if is_active:
                active_card = card_widget

        if active_card is not None and active_card is not self._last_scrolled_active_card:
            self._last_scrolled_active_card = active_card
            self._schedule_scroll_into_view(active_card)

    def cancel_scroll(self):
        if self._scroll_idle_id is not None:
            GLib.source_remove(self._scroll_idle_id)
            self._scroll_idle_id = None
        if self._scroll_anim is not None:
            self._scroll_anim.pause()
            self._scroll_anim = None

    def stop_animations(self):
        self.cancel_scroll()
        for player_card in self.player_cards.values():
            player_card.stop_animations()

    def clear(self):
        self.stop_animations()
        self._last_scrolled_active_card = None
        self._recent_blocked_card = None
        for child in list(self.players_box):
            self.players_box.remove(child)
        self.player_cards.clear()

    def _on_wheel_scroll(self, _controller, _dx: float, dy: float) -> bool:
        if dy == 0:
            return False
        adj = self.get_hadjustment()
        if adj.get_upper() <= adj.get_page_size():
            return False
        self.cancel_scroll()
        step = adj.get_step_increment() or 40.0
        max_value = max(adj.get_lower(), adj.get_upper() - adj.get_page_size())
        adj.set_value(max(adj.get_lower(), min(adj.get_value() + dy * step, max_value)))
        return True

    def _schedule_scroll_into_view(self, card_widget: PlayerCard):
        self.cancel_scroll()
        self._scroll_idle_id = GLib.idle_add(self._scroll_into_view, card_widget)

    def _scroll_into_view(self, card_widget: PlayerCard) -> bool:
        self._scroll_idle_id = None
        if card_widget.get_parent() is not self.players_box or not self.get_mapped():
            return False

        adj = self.get_hadjustment()
        page_size = adj.get_page_size()
        lower = adj.get_lower()
        max_scroll = max(lower, adj.get_upper() - page_size)
        if max_scroll <= lower:
            return False

        ok, bounds = card_widget.compute_bounds(self.players_box)
        if not ok or bounds.get_width() <= 0:
            return False

        card_center_x = bounds.get_x() + bounds.get_width() / 2.0
        target_value = max(lower, min(card_center_x - page_size / 2.0, max_scroll))
        current_value = adj.get_value()
        if abs(target_value - current_value) < 1.0:
            return False

        if self._is_instant_scroll():
            adj.set_value(target_value)
            return False

        target = Adw.CallbackAnimationTarget.new(adj.set_value)
        anim = Adw.TimedAnimation.new(self, current_value, target_value, 220, target)
        anim.set_easing(Adw.Easing.EASE_OUT_CUBIC)
        self._scroll_anim = anim
        anim.play()
        return False

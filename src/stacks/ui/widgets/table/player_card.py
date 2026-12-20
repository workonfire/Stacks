from typing import Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GLib
from stackslib.game import Player
from ....i18n import _, _n
from ...size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)

# (spacing, avatar_size, status_icon_px, pill_icon_px)
_PLAYER_CARD_METRICS: dict[str, tuple[int, int, int, int]] = {
    SIZE_TIER_NORMAL: (12, 36, 16, 12),
    SIZE_TIER_MEDIUM: (9, 30, 14, 11),
    SIZE_TIER_COMPACT: (7, 26, 13, 10),
}


class PlayerCard(Gtk.Box):
    EFFECT_STYLES = {
        "blocked": ("player-blocked", "forbidden-symbolic", "status-blocked"),
        "penalty": ("player-penalty", "list-add-symbolic", "status-penalty"),
        "reversed": ("player-reversed", "arrows-bidirectional-symbolic", "status-reversed"),
        "stacked": ("player-stacked", "edit-copy-symbolic", "status-stacked"),
    }

    def __init__(self, player: Player, initial_count: Optional[int] = None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.player = player
        self.displayed_count = len(player.hand) if initial_count is None else initial_count
        self._target_count = self.displayed_count
        self._timers: dict[str, int] = {}
        self._is_active: Optional[bool] = None
        self._skipped_turns: Optional[int] = None
        self._has_last_card: Optional[bool] = None
        self._dealing = False
        self._size_tier = SIZE_TIER_NORMAL

        self.set_valign(Gtk.Align.CENTER)
        self.set_hexpand(False)
        self.add_css_class("card")
        self.add_css_class("player-card")

        self.avatar = Adw.Avatar.new(36, player.name, not player.is_computer)
        if player.is_computer:
            self.avatar.set_icon_name("computer-symbolic")
        self.append(self.avatar)

        info_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        info_box.set_valign(Gtk.Align.CENTER)
        info_box.set_hexpand(True)

        name_label = Gtk.Label(label=player.name, xalign=0)
        name_label.add_css_class("heading")
        info_box.append(name_label)

        count_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        count_row.set_valign(Gtk.Align.CENTER)

        self.cards_count_label = Gtk.Label(
            label=_("Cards: {count}").format(count=self.displayed_count),
            xalign=0,
        )
        for cls in ("dim-label", "caption", "numeric"):
            self.cards_count_label.add_css_class(cls)
        count_row.append(self.cards_count_label)

        self.delta_label = Gtk.Label(label="")
        self.delta_label.add_css_class("card-delta")
        self.delta_label.add_css_class("numeric")
        count_row.append(self.delta_label)

        info_box.append(count_row)
        self.append(info_box)

        indicator_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        indicator_box.set_valign(Gtk.Align.CENTER)

        self.last_card_pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=3)
        self.last_card_pill.set_valign(Gtk.Align.CENTER)
        self.last_card_pill.add_css_class("player-last-card-pill")
        self.last_card_pill.set_tooltip_text(_("Last card!"))
        self.last_card_pill.set_visible(False)

        self._last_card_icon = Gtk.Image.new_from_icon_name("emblem-important-symbolic")
        self._last_card_icon.set_pixel_size(12)
        self.last_card_pill.append(self._last_card_icon)

        last_card_label = Gtk.Label(label="1!")
        last_card_label.add_css_class("numeric")
        self.last_card_pill.append(last_card_label)
        indicator_box.append(self.last_card_pill)

        self.skipped_pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.skipped_pill.set_valign(Gtk.Align.CENTER)
        self.skipped_pill.add_css_class("player-skipped-pill")
        self.skipped_pill.set_visible(False)

        self._skipped_icon = Gtk.Image.new_from_icon_name("forbidden-symbolic")
        self._skipped_icon.set_pixel_size(12)
        self.skipped_pill.append(self._skipped_icon)

        self.skipped_label = Gtk.Label(label="")
        self.skipped_label.add_css_class("numeric")
        self.skipped_pill.append(self.skipped_label)
        indicator_box.append(self.skipped_pill)

        self.status_icon = Gtk.Image()
        self.status_icon.set_pixel_size(16)
        self.status_icon.add_css_class("player-status-icon")
        self.status_icon.set_visible(False)
        indicator_box.append(self.status_icon)

        self.turn_indicator = Gtk.Box()
        self.turn_indicator.set_valign(Gtk.Align.CENTER)
        self.turn_indicator.add_css_class("turn-indicator")
        indicator_box.append(self.turn_indicator)

        self.append(indicator_box)
        self._sync_last_card_indicator()

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        spacing, avatar_size, status_px, pill_px = _PLAYER_CARD_METRICS[normalized]
        self.set_spacing(spacing)
        self.avatar.set_size(avatar_size)
        self.status_icon.set_pixel_size(status_px)
        self._last_card_icon.set_pixel_size(pill_px)
        self._skipped_icon.set_pixel_size(pill_px)

    def set_active(self, active: bool):
        if self._is_active is active:
            return
        self._is_active = active
        if active:
            self.add_css_class("player-active")
        else:
            self.remove_css_class("player-active")

    @property
    def skipped_turns(self) -> int:
        return self._skipped_turns or 0

    def set_skipped_turns(
        self,
        turns: int,
        *,
        animate: bool = True,
        reduce_animations: bool = False,
    ):
        turns = max(0, int(turns))
        prev_turns = self._skipped_turns
        if prev_turns == turns:
            return
        self._skipped_turns = turns
        if turns > 0:
            self.skipped_label.set_label(str(turns))
            self.skipped_pill.set_tooltip_text(
                _n(
                    "Blocked for {count} turn",
                    "Blocked for {count} turns",
                    turns,
                ).format(count=turns)
            )
            self.skipped_pill.set_visible(True)
            self.add_css_class("player-skipped")
            if animate and not reduce_animations and prev_turns is not None:
                self._trigger_skipped_bump()
        else:
            self._cancel_timer("skipped_bump")
            self.skipped_pill.remove_css_class("skipped-pill-bump")
            self.skipped_pill.set_visible(False)
            self.remove_css_class("player-skipped")

    def _trigger_skipped_bump(self):
        self._cancel_timer("skipped_bump")
        self.skipped_pill.remove_css_class("skipped-pill-bump")
        self.skipped_pill.add_css_class("skipped-pill-bump")
        self._schedule_timer("skipped_bump", 240, self._clear_skipped_bump)

    def _clear_skipped_bump(self) -> bool:
        self._timers.pop("skipped_bump", None)
        self.skipped_pill.remove_css_class("skipped-pill-bump")
        return False

    def set_dealing_count(self, count: int, *, bump: bool = False, neutral: bool = False):
        self._dealing = True
        self._cancel_timer("count")
        self._cancel_timer("delta")
        self.delta_label.remove_css_class("delta-visible")
        self.displayed_count = max(0, int(count))
        self._target_count = self.displayed_count
        self._refresh_count_label()
        if bump:
            self._trigger_count_bump(True, neutral=neutral)

    def update_count(
        self,
        target_count: int,
        animate: bool = True,
        *,
        reduce_animations: bool = False,
    ):
        was_dealing = self._dealing
        self._dealing = False
        if not was_dealing and target_count == self._target_count and "count" not in self._timers:
            return

        delta = target_count - self._target_count
        self._target_count = target_count

        if not animate or delta == 0:
            self._cancel_timer("count")
            self.displayed_count = target_count
            self._refresh_count_label()
            return

        self._show_delta(delta)
        self._cancel_timer("count")

        if reduce_animations:
            self._cancel_timer("bump")
            self._clear_count_bump()
            self.displayed_count = target_count
            self._refresh_count_label()
            return

        if abs(delta) == 1:
            self.displayed_count = target_count
            self._refresh_count_label()
            self._trigger_count_bump(delta > 0)
        else:
            self._step_count()

    def _step_count(self) -> bool:
        self._timers.pop("count", None)
        diff = self._target_count - self.displayed_count
        if diff == 0:
            return False

        adding = diff > 0
        step = max(1, abs(diff) // 4) if abs(diff) > 6 else 1
        self.displayed_count += step if adding else -step
        self._refresh_count_label()
        self._trigger_count_bump(adding)

        if self.displayed_count != self._target_count:
            self._schedule_timer("count", 140, self._step_count)
        return False

    def _refresh_count_label(self):
        self.cards_count_label.set_label(
            _("Cards: {count}").format(count=self.displayed_count)
        )
        self._sync_last_card_indicator()

    def _sync_last_card_indicator(self):
        has_last_card = (not self._dealing) and self.displayed_count == 1
        if self._has_last_card is has_last_card:
            return
        self._has_last_card = has_last_card
        self.last_card_pill.set_visible(has_last_card)
        if has_last_card:
            self.add_css_class("player-last-card")
            # Re-adding the class restarts the finite pulse each time the pill appears.
            self.last_card_pill.add_css_class("last-card-pulsing")
        else:
            self.remove_css_class("player-last-card")
            self.last_card_pill.remove_css_class("last-card-pulsing")

    def _remove_count_bump_classes(self):
        self.cards_count_label.remove_css_class("card-count-bump-plus")
        self.cards_count_label.remove_css_class("card-count-bump-minus")
        self.cards_count_label.remove_css_class("card-count-bump-neutral")

    def _trigger_count_bump(self, adding: bool, *, neutral: bool = False):
        self._cancel_timer("bump")
        self._remove_count_bump_classes()
        if neutral:
            bump_class = "card-count-bump-neutral"
        else:
            bump_class = "card-count-bump-plus" if adding else "card-count-bump-minus"
        self.cards_count_label.add_css_class(bump_class)
        self._schedule_timer("bump", 160, self._clear_count_bump)

    def _clear_count_bump(self) -> bool:
        self._timers.pop("bump", None)
        self._remove_count_bump_classes()
        return False

    def _show_delta(self, delta: int):
        self._cancel_timer("delta")
        self.delta_label.remove_css_class("delta-plus")
        self.delta_label.remove_css_class("delta-minus")
        self.delta_label.set_label(f"+{delta}" if delta > 0 else str(delta))
        self.delta_label.add_css_class("delta-plus" if delta > 0 else "delta-minus")
        self.delta_label.add_css_class("delta-visible")
        self._schedule_timer("delta", 1400, self._hide_delta)

    def _hide_delta(self) -> bool:
        self._timers.pop("delta", None)
        self.delta_label.remove_css_class("delta-visible")
        return False

    def flash_effect(self, effect: str, duration_ms: int = 1000):
        style = self.EFFECT_STYLES.get(effect)
        if style is None:
            return

        self._clear_effect_classes()
        self._cancel_timer("effect")

        card_class, icon_name, icon_class = style
        self.add_css_class(card_class)
        self.status_icon.set_from_icon_name(icon_name)
        self.status_icon.add_css_class(icon_class)
        self.status_icon.set_visible(True)
        self.turn_indicator.set_visible(False)

        self._schedule_timer("effect", duration_ms, self._clear_effect)

    def _clear_effect(self) -> bool:
        self._timers.pop("effect", None)
        self._clear_effect_classes()
        self.status_icon.set_visible(False)
        self.turn_indicator.set_visible(True)
        return False

    def _clear_effect_classes(self):
        for card_class, _icon_name, icon_class in self.EFFECT_STYLES.values():
            self.remove_css_class(card_class)
            self.status_icon.remove_css_class(icon_class)

    def _schedule_timer(self, name: str, delay_ms: int, callback):
        self._cancel_timer(name)
        self._timers[name] = GLib.timeout_add(delay_ms, callback)

    def _cancel_timer(self, name: str):
        timer_id = self._timers.pop(name, None)
        if timer_id is not None:
            GLib.source_remove(timer_id)

    def stop_animations(self):
        for name in list(self._timers):
            self._cancel_timer(name)
        self._dealing = False
        if self.displayed_count != self._target_count:
            self.displayed_count = self._target_count
            self._refresh_count_label()
        self._clear_count_bump()
        self.delta_label.remove_css_class("delta-visible")
        self._clear_effect_classes()
        self.status_icon.set_visible(False)
        self.turn_indicator.set_visible(True)
        self.skipped_pill.remove_css_class("skipped-pill-bump")

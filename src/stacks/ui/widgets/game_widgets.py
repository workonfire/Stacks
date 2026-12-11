import logging
from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GLib
from stackslib.enums import CardType
from stackslib.game import Card, Player
from ...game.cards import CARD_LABELS, format_color
from ...i18n import _


CARD_ICON_NAMES = {
    CardType.CARD_REVERSE: "arrows-bidirectional-symbolic",
    CardType.CARD_SKIP: "cross-symbolic",
    CardType.CARD_WILDCARD: "starred-symbolic",
}


def create_card_face(card: Card, icon_size: int = 36) -> Gtk.Widget:
    icon_name = (
        "starred-symbolic"
        if card.card_type is None
        else CARD_ICON_NAMES.get(card.card_type)
    )
    if icon_name is not None:
        icon = Gtk.Image.new_from_icon_name(icon_name)
        icon.set_pixel_size(icon_size)
        icon.set_halign(Gtk.Align.CENTER)
        icon.set_valign(Gtk.Align.CENTER)
        return icon

    text = CARD_LABELS.get(card.card_type, card.card_type.name.replace('CARD_', ''))

    label = Gtk.Label(label=text)
    label.set_wrap(True)
    label.set_justify(Gtk.Justification.CENTER)
    label.set_halign(Gtk.Align.CENTER)
    label.set_valign(Gtk.Align.CENTER)
    if len(text) <= 2:
        label.add_css_class("card-label")
    else:
        label.add_css_class("card-label-text")
    return label


class CardButton(Gtk.Button):
    def __init__(self, card: Card, on_clicked: Callable):
        super().__init__()
        self.card = card
        self.set_size_request(80, 120)
        self.set_child(create_card_face(card, icon_size=36))

        color_name = card.color.name.lower() if card.color else "gray"
        self.add_css_class(f"card-{color_name}")
        self.add_css_class("card-button")

        self.connect("clicked", on_clicked)


class EventBanner(Gtk.Box):
    EVENT_CLASSES = (
        "event-neutral",
        "event-stack",
        "event-penalty",
        "event-skip",
        "event-reverse",
        "event-wild",
    )

    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._pulse_timer_id: Optional[int] = None

        self.set_halign(Gtk.Align.CENTER)
        self.add_css_class("event-banner")
        self.add_css_class("event-neutral")

        self.event_icon = Gtk.Image.new_from_icon_name("dialog-information-symbolic")
        self.event_icon.set_pixel_size(16)
        self.append(self.event_icon)

        self.event_label = Gtk.Label(label="")
        self.event_label.add_css_class("heading")
        self.append(self.event_label)

    def set_event(
        self,
        message: str,
        icon_name: str = "dialog-information-symbolic",
        style: str = "neutral",
        pulse: bool = True,
    ):
        logging.info(f"[EVENT] {message}")
        self.event_icon.set_from_icon_name(icon_name)
        self.event_label.set_label(message)

        for css_class in self.EVENT_CLASSES:
            self.remove_css_class(css_class)
        self.add_css_class(f"event-{style}")

        if pulse:
            self.stop_animations()
            self.remove_css_class("event-banner-pulse")
            self.add_css_class("event-banner-pulse")
            self._pulse_timer_id = GLib.timeout_add(240, self._clear_pulse)

    def _clear_pulse(self) -> bool:
        self._pulse_timer_id = None
        self.remove_css_class("event-banner-pulse")
        return False

    def stop_animations(self):
        if self._pulse_timer_id is not None:
            GLib.source_remove(self._pulse_timer_id)
            self._pulse_timer_id = None


class TableCardView(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._badge_timer_id: Optional[int] = None

        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.set_vexpand(False)

        last_card_label = Gtk.Label()
        last_card_label.set_markup(_("<b>Last card:</b>"))
        self.append(last_card_label)

        self.table_card_overlay = Gtk.Overlay()
        self.table_card_overlay.set_halign(Gtk.Align.CENTER)
        self.table_card_overlay.set_valign(Gtk.Align.CENTER)
        self.table_card_overlay.set_vexpand(False)

        self.stack_badge = Gtk.Label(label="")
        self.stack_badge.set_halign(Gtk.Align.END)
        self.stack_badge.set_valign(Gtk.Align.START)
        self.stack_badge.set_margin_top(4)
        self.stack_badge.set_margin_end(4)
        self.stack_badge.add_css_class("stack-badge")
        self.stack_badge.set_visible(False)
        self.table_card_overlay.add_overlay(self.stack_badge)

        self.append(self.table_card_overlay)

    @staticmethod
    def _build_card_underlay(card: Card, slot: int, animate: bool) -> Gtk.Box:
        underlay = Gtk.Box()
        underlay.set_size_request(80, 120)
        underlay.set_halign(Gtk.Align.CENTER)
        underlay.set_valign(Gtk.Align.CENTER)
        underlay.set_hexpand(False)
        underlay.set_vexpand(False)
        underlay.set_can_target(False)
        underlay.add_css_class("card-table")
        underlay.add_css_class("card-stack-underlay")
        underlay.add_css_class(f"card-stack-underlay-{slot}")
        underlay.add_css_class(
            f"card-{card.color.name.lower() if card.color else 'gray'}"
        )
        if animate:
            underlay.add_css_class(f"card-stack-underlay-{slot}-anim")
        return underlay

    def render(
        self,
        last_card: Card,
        stack_count: int = 1,
        stacked_underlays: Optional[list[Card]] = None,
        animate: bool = False,
    ):
        last_card_display = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        last_card_display.set_size_request(80, 120)
        last_card_display.set_halign(Gtk.Align.CENTER)
        last_card_display.set_valign(Gtk.Align.CENTER)
        last_card_display.set_hexpand(False)
        last_card_display.set_vexpand(False)
        last_card_display.add_css_class("card-table")
        last_card_display.add_css_class(
            f"card-{last_card.color.name.lower() if last_card.color else 'gray'}"
        )
        if animate:
            last_card_display.add_css_class(
                "card-stacked-land" if stack_count > 1 else "card-played"
            )

        face_widget = create_card_face(last_card, icon_size=36)
        face_widget.set_vexpand(True)
        last_card_display.append(face_widget)

        if last_card.color is not None:
            color_label = Gtk.Label(label=format_color(last_card.color).upper())
            color_label.add_css_class("card-color-label")
            last_card_display.append(color_label)

        if stack_count > 1:
            underlays = (
                stacked_underlays[-2:]
                if stacked_underlays
                else [last_card] * min(2, stack_count - 1)
            )
            stack_stage = Gtk.Overlay()
            stack_stage.set_halign(Gtk.Align.CENTER)
            stack_stage.set_valign(Gtk.Align.CENTER)
            stack_stage.add_css_class("table-stack-stage")

            stack_stage.set_child(
                self._build_card_underlay(underlays[0], slot=1, animate=animate)
            )
            if len(underlays) >= 2:
                stack_stage.add_overlay(
                    self._build_card_underlay(underlays[1], slot=2, animate=animate)
                )
            stack_stage.add_overlay(last_card_display)
            stack_stage.set_measure_overlay(last_card_display, True)

            self.table_card_overlay.set_child(stack_stage)
            self.stack_badge.set_label(f"×{stack_count}")
            self.stack_badge.set_visible(True)
            if animate:
                self._pulse_stack_badge()
        else:
            self.table_card_overlay.set_child(last_card_display)
            self.stack_badge.set_visible(False)

    def _pulse_stack_badge(self):
        self.stop_animations()
        self.stack_badge.remove_css_class("stack-badge-pop")
        self.stack_badge.add_css_class("stack-badge-pop")
        self._badge_timer_id = GLib.timeout_add(300, self._clear_badge_pop)

    def _clear_badge_pop(self) -> bool:
        self._badge_timer_id = None
        self.stack_badge.remove_css_class("stack-badge-pop")
        return False

    def stop_animations(self):
        if self._badge_timer_id is not None:
            GLib.source_remove(self._badge_timer_id)
            self._badge_timer_id = None
            self.stack_badge.remove_css_class("stack-badge-pop")


class PlayerCard(Gtk.Box):
    EFFECT_STYLES = {
        "blocked": ("player-blocked", "cross-symbolic", "status-blocked"),
        "penalty": ("player-penalty", "list-add-symbolic", "status-penalty"),
        "reversed": ("player-reversed", "arrows-bidirectional-symbolic", "status-reversed"),
        "stacked": ("player-stacked", "edit-copy-symbolic", "status-stacked"),
    }

    def __init__(self, player: Player, initial_count: Optional[int] = None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.player = player
        self.displayed_count = len(player.hand) if initial_count is None else initial_count
        self._target_count = self.displayed_count
        self._count_timer_id: Optional[int] = None
        self._bump_timer_id: Optional[int] = None
        self._effect_timer_id: Optional[int] = None
        self._delta_timer_id: Optional[int] = None

        self.set_valign(Gtk.Align.CENTER)
        self.add_css_class("card")
        self.add_css_class("player-card")

        avatar = Adw.Avatar.new(36, player.name, not player.is_computer)
        if player.is_computer:
            avatar.set_icon_name("computer-symbolic")
        self.append(avatar)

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
        self.cards_count_label.add_css_class("dim-label")
        self.cards_count_label.add_css_class("caption")
        self.cards_count_label.add_css_class("numeric")
        count_row.append(self.cards_count_label)

        self.delta_label = Gtk.Label(label="")
        self.delta_label.add_css_class("card-delta")
        self.delta_label.add_css_class("numeric")
        count_row.append(self.delta_label)

        info_box.append(count_row)
        self.append(info_box)

        indicator_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        indicator_box.set_valign(Gtk.Align.CENTER)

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

    def set_active(self, active: bool):
        if active:
            self.add_css_class("player-active")
        else:
            self.remove_css_class("player-active")

    def update_count(self, target_count: int, animate: bool = True):
        if target_count == self._target_count and self._count_timer_id is None:
            return

        delta = target_count - self._target_count
        self._target_count = target_count

        if not animate or delta == 0:
            self._cancel_timer("_count_timer_id")
            self.displayed_count = target_count
            self._refresh_count_label()
            return

        self._show_delta(delta)
        self._cancel_timer("_count_timer_id")

        if abs(delta) == 1:
            self.displayed_count = target_count
            self._refresh_count_label()
            self._trigger_count_bump(delta > 0)
        else:
            self._step_count()

    def _step_count(self) -> bool:
        self._count_timer_id = None
        if self.displayed_count == self._target_count:
            return False

        adding = self._target_count > self.displayed_count
        self.displayed_count += 1 if adding else -1
        self._refresh_count_label()
        self._trigger_count_bump(adding)

        if self.displayed_count != self._target_count:
            self._count_timer_id = GLib.timeout_add(140, self._step_count)
        return False

    def _refresh_count_label(self):
        self.cards_count_label.set_label(
            _("Cards: {count}").format(count=self.displayed_count)
        )

    def _trigger_count_bump(self, adding: bool):
        self._cancel_timer("_bump_timer_id")
        self.cards_count_label.remove_css_class("card-count-bump-plus")
        self.cards_count_label.remove_css_class("card-count-bump-minus")
        css_class = "card-count-bump-plus" if adding else "card-count-bump-minus"
        self.cards_count_label.add_css_class(css_class)
        self._bump_timer_id = GLib.timeout_add(160, self._clear_count_bump)

    def _clear_count_bump(self) -> bool:
        self._bump_timer_id = None
        self.cards_count_label.remove_css_class("card-count-bump-plus")
        self.cards_count_label.remove_css_class("card-count-bump-minus")
        return False

    def _show_delta(self, delta: int):
        self._cancel_timer("_delta_timer_id")
        self.delta_label.remove_css_class("delta-plus")
        self.delta_label.remove_css_class("delta-minus")
        if delta > 0:
            self.delta_label.set_label(f"+{delta}")
            self.delta_label.add_css_class("delta-plus")
        else:
            self.delta_label.set_label(str(delta))
            self.delta_label.add_css_class("delta-minus")
        self.delta_label.add_css_class("delta-visible")
        self._delta_timer_id = GLib.timeout_add(1400, self._hide_delta)

    def _hide_delta(self) -> bool:
        self._delta_timer_id = None
        self.delta_label.remove_css_class("delta-visible")
        return False

    def flash_effect(self, effect: str, duration_ms: int = 1000):
        style = self.EFFECT_STYLES.get(effect)
        if style is None:
            return

        self._clear_effect_classes()
        self._cancel_timer("_effect_timer_id")

        card_class, icon_name, icon_class = style
        self.add_css_class(card_class)
        self.status_icon.set_from_icon_name(icon_name)
        self.status_icon.add_css_class(icon_class)
        self.status_icon.set_visible(True)
        self.turn_indicator.set_visible(False)

        self._effect_timer_id = GLib.timeout_add(duration_ms, self._clear_effect)

    def _clear_effect(self) -> bool:
        self._effect_timer_id = None
        self._clear_effect_classes()
        self.status_icon.set_visible(False)
        self.turn_indicator.set_visible(True)
        return False

    def _clear_effect_classes(self):
        for card_class, _icon_name, icon_class in self.EFFECT_STYLES.values():
            self.remove_css_class(card_class)
            self.status_icon.remove_css_class(icon_class)

    def _cancel_timer(self, attr_name: str):
        timer_id = getattr(self, attr_name)
        if timer_id is not None:
            GLib.source_remove(timer_id)
            setattr(self, attr_name, None)

    def stop_animations(self):
        self._cancel_timer("_count_timer_id")
        self._cancel_timer("_bump_timer_id")
        self._cancel_timer("_effect_timer_id")
        self._cancel_timer("_delta_timer_id")

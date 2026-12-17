import logging
from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import GLib, Graphene, Gsk, Gtk
from stackslib.game import Card
from ...i18n import _
from .card_widgets import CardCanvas, build_card_box

__all__ = [
    "EventBanner",
    "TableCardView",
    "TableHaloBackdrop",
]


class EventBanner(Gtk.Box):
    EVENT_CLASSES = (
        "event-neutral",
        "event-stack",
        "event-penalty",
        "event-skip",
        "event-reverse",
        "event-wild",
    )

    def __init__(self, *, on_activate: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._pulse_timer_id: Optional[int] = None
        self._on_activate = on_activate

        self.set_halign(Gtk.Align.CENTER)
        self.add_css_class("event-banner")
        self.add_css_class("event-neutral")

        if on_activate is not None:
            self.add_css_class("clickable-pill")
            self.set_tooltip_text(_("View move history"))
            self.set_cursor_from_name("pointer")
            click = Gtk.GestureClick.new()
            click.connect("released", self._on_clicked)
            self.add_controller(click)

        self.event_icon = Gtk.Image.new_from_icon_name("dialog-information-symbolic")
        self.event_icon.set_pixel_size(16)
        self.append(self.event_icon)

        self.event_label = Gtk.Label(label="")
        self.event_label.add_css_class("heading")
        self.append(self.event_label)

    def _on_clicked(self, _gesture, _n_press, _x, _y):
        if self._on_activate is not None:
            self._on_activate()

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
        self.remove_css_class("event-banner-pulse")


class TableCardView(Gtk.Box):
    def __init__(self, *, on_activate: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._badge_timer_id: Optional[int] = None
        self._card_display: Optional[Gtk.Widget] = None
        self._last_render_key: Optional[tuple] = None
        self._on_activate = on_activate

        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.set_vexpand(False)

        last_card_label = Gtk.Label()
        last_card_label.set_markup(_("<b>Last card:</b>"))
        self.append(last_card_label)

        self.table_card_overlay = Gtk.Overlay()
        self.table_card_overlay.add_css_class("table-main-pile")
        self.table_card_overlay.set_halign(Gtk.Align.CENTER)
        self.table_card_overlay.set_valign(Gtk.Align.CENTER)
        self.table_card_overlay.set_vexpand(False)
        if on_activate is not None:
            self.table_card_overlay.add_css_class("table-pile-clickable")
            self.table_card_overlay.set_tooltip_text(_("View card pile"))
            self.table_card_overlay.set_cursor_from_name("pointer")
            click = Gtk.GestureClick.new()
            click.connect("released", self._on_clicked)
            self.table_card_overlay.add_controller(click)

        self.stack_badge = Gtk.Label(label="")
        self.stack_badge.set_halign(Gtk.Align.END)
        self.stack_badge.set_valign(Gtk.Align.START)
        self.stack_badge.set_margin_top(4)
        self.stack_badge.set_margin_end(4)
        self.stack_badge.add_css_class("stack-badge")
        self.stack_badge.set_visible(False)
        self.table_card_overlay.add_overlay(self.stack_badge)

        self.append(self.table_card_overlay)

    def _on_clicked(self, _gesture, _n_press, _x, _y):
        if self._on_activate is not None:
            self._on_activate()

    @staticmethod
    def _build_card_underlay(
        card: Card,
        slot: int,
        animate: bool,
        colorblind_mode: bool = False,
    ) -> CardCanvas:
        underlay = CardCanvas(
            card,
            size_tier="normal",
            shadow_profile="table_underlay",
            colorblind_mode=colorblind_mode,
            show_face=False,
            align=Gtk.Align.CENTER,
        )
        underlay.set_can_target(False)
        underlay.set_focusable(False)
        underlay.add_css_class("card-table")
        underlay.add_css_class("card-stack-underlay")
        underlay.add_css_class(f"card-stack-underlay-{slot}")
        if animate:
            underlay.add_css_class(f"card-stack-underlay-{slot}-anim")
        return underlay

    def render(
        self,
        last_card: Card,
        stack_count: int = 1,
        stacked_underlays: Optional[list[Card]] = None,
        animate: bool = False,
        colorblind_mode: bool = False,
    ):
        underlays_key = (
            tuple((c.card_type, c.color) for c in stacked_underlays[-2:])
            if stack_count > 1 and stacked_underlays
            else ()
        )
        render_key = (
            last_card.card_type,
            last_card.color,
            stack_count,
            underlays_key,
            colorblind_mode,
        )
        if not animate and self._last_render_key == render_key and self._card_display is not None:
            return
        self._last_render_key = render_key

        anim_classes = (
            ("card-stacked-land" if stack_count > 1 else "card-played",)
            if animate
            else ()
        )
        last_card_display = build_card_box(
            last_card,
            align=Gtk.Align.CENTER,
            colorblind_mode=colorblind_mode,
            extra_classes=anim_classes,
        )
        self._card_display = last_card_display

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
                self._build_card_underlay(
                    underlays[0],
                    slot=1,
                    animate=animate,
                    colorblind_mode=colorblind_mode,
                )
            )
            if len(underlays) >= 2:
                stack_stage.add_overlay(
                    self._build_card_underlay(
                        underlays[1],
                        slot=2,
                        animate=animate,
                        colorblind_mode=colorblind_mode,
                    )
                )
            stack_stage.add_overlay(last_card_display)
            stack_stage.set_measure_overlay(last_card_display, True)

            self.table_card_overlay.set_child(stack_stage)
            self.stack_badge.set_label(f"×{stack_count}")
            self.stack_badge.set_visible(True)
            if animate:
                self._pulse_stack_badge()
        else:
            single_stage = Gtk.Box()
            single_stage.set_halign(Gtk.Align.CENTER)
            single_stage.set_valign(Gtk.Align.CENTER)
            single_stage.add_css_class("table-stack-stage")
            single_stage.append(last_card_display)
            self.table_card_overlay.set_child(single_stage)
            self.stack_badge.set_visible(False)

    def clear(self):
        self.stop_animations()
        self._last_render_key = None
        self._card_display = None
        self.table_card_overlay.set_child(None)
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

    def get_card_target_widget(self) -> Gtk.Widget:
        if self._card_display is not None and self._card_display.get_mapped():
            return self._card_display
        return self.table_card_overlay

    def stop_animations(self):
        if self._badge_timer_id is not None:
            GLib.source_remove(self._badge_timer_id)
            self._badge_timer_id = None
            self.stack_badge.remove_css_class("stack-badge-pop")


class TableHaloBackdrop(Gtk.Widget):
    """Subtle animated radial halo centered behind the active table card stack."""

    HALO_WIDTH = 560
    HALO_HEIGHT = 440
    HALO_KEYS = ("blue", "red", "green", "yellow", "wild")

    def __init__(self, get_anchor_widget: Callable[[], Optional[Gtk.Widget]]):
        super().__init__()
        self._get_anchor_widget = get_anchor_widget
        self._enabled = True
        self._active_key: Optional[str] = None
        self._last_pos: Optional[tuple[int, int]] = None
        self._last_size: Optional[tuple[int, int]] = None
        self._reposition_idle_id: Optional[int] = None

        self.set_can_target(False)
        self.set_focusable(False)
        self.set_hexpand(True)
        self.set_vexpand(True)
        self.set_overflow(Gtk.Overflow.HIDDEN)

        self._stage: Optional[Gtk.Overlay] = Gtk.Overlay()
        self._stage.set_size_request(self.HALO_WIDTH, self.HALO_HEIGHT)
        self._stage.set_can_target(False)
        self._stage.set_focusable(False)
        self._stage.add_css_class("table-halo-stage")

        self._layers: dict[str, Gtk.Box] = {}
        for idx, key in enumerate(self.HALO_KEYS):
            layer = Gtk.Box()
            layer.set_hexpand(True)
            layer.set_vexpand(True)
            layer.set_can_target(False)
            layer.set_focusable(False)
            layer.add_css_class("table-halo-layer")
            layer.add_css_class(f"table-halo-{key}")
            if idx == 0:
                self._stage.set_child(layer)
            else:
                self._stage.add_overlay(layer)
            self._layers[key] = layer

        self._stage.set_visible(False)
        self._stage.set_parent(self)
        self.connect("map", self._on_mapped)
        self.connect("unmap", self._on_unmapped)

    def do_measure(self, _orientation: Gtk.Orientation, _for_size: int):
        return (0, 0, -1, -1)

    def do_size_allocate(self, width: int, height: int, baseline: int):
        if self._stage is None or not self._stage.get_visible():
            return

        anchor = self._get_anchor_widget()
        cx = width / 2.0
        cy = height * 0.34
        anchor_resolved = False
        if anchor is not None and anchor.get_mapped():
            ok, bounds = anchor.compute_bounds(self)
            if ok and bounds.get_width() > 0 and bounds.get_height() > 0:
                cx = bounds.get_x() + bounds.get_width() / 2.0
                cy = bounds.get_y() + bounds.get_height() / 2.0
                anchor_resolved = True

        x = int(round(cx - self.HALO_WIDTH / 2.0))
        y = int(round(cy - self.HALO_HEIGHT / 2.0))
        self._last_pos = (x, y)

        pt = Graphene.Point()
        pt.init(float(x), float(y))
        self._stage.allocate(
            self.HALO_WIDTH,
            self.HALO_HEIGHT,
            baseline,
            Gsk.Transform().translate(pt),
        )

        size_changed = self._last_size != (width, height)
        self._last_size = (width, height)
        if not anchor_resolved or size_changed:
            self.schedule_reposition()

    def do_dispose(self):
        self._cancel_reposition()
        if self._stage is not None:
            self._stage.unparent()
            self._stage = None
        Gtk.Widget.do_dispose(self)

    @staticmethod
    def _halo_key_for_card(card: Optional[Card]) -> Optional[str]:
        if card is None:
            return None
        if card.color is not None:
            key = card.color.name.lower()
            if key in ("blue", "red", "green", "yellow"):
                return key
        return "wild"

    def set_enabled(self, enabled: bool):
        self._enabled = bool(enabled)
        self._sync_visibility()
        if self._enabled and self._active_key is not None:
            self.schedule_reposition()

    def set_card(self, card: Optional[Card]):
        new_key = self._halo_key_for_card(card)
        if new_key != self._active_key:
            self._active_key = new_key
            for key, layer in self._layers.items():
                if key == new_key:
                    layer.add_css_class("halo-active")
                else:
                    layer.remove_css_class("halo-active")
        self._sync_visibility()
        if self._enabled and self._active_key is not None:
            self.schedule_reposition()

    def clear(self):
        self._cancel_reposition()
        self._active_key = None
        self._last_pos = None
        for layer in self._layers.values():
            layer.remove_css_class("halo-active")
        if self._stage is not None:
            self._stage.set_visible(False)

    def _sync_visibility(self):
        if self._stage is None:
            return
        should_show = self._enabled and self._active_key is not None
        if self._stage.get_visible() != should_show:
            self._stage.set_visible(should_show)
            if should_show:
                self.queue_allocate()

    def _on_mapped(self, _widget):
        if self._enabled and self._active_key is not None:
            self.schedule_reposition()

    def _on_unmapped(self, _widget):
        self._cancel_reposition()

    def _cancel_reposition(self):
        if self._reposition_idle_id is not None:
            GLib.source_remove(self._reposition_idle_id)
            self._reposition_idle_id = None

    def schedule_reposition(self):
        if self._reposition_idle_id is not None:
            return
        self._reposition_idle_id = GLib.idle_add(self._run_reposition)

    def _run_reposition(self) -> bool:
        self._reposition_idle_id = None
        self.sync_position()
        return False

    def sync_position(self):
        if not self._enabled or self._stage is None or not self._stage.get_visible():
            return
        self.queue_allocate()

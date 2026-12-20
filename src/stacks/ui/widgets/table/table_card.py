from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')

from gi.repository import GLib, Gtk
from stackslib.game import Card
from ....i18n import _
from ...size_tier import (
    SCALE_ANIM_CLASSES,
    SCALE_ANIM_DURATION_MS,
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
    scale_anim_class_for_transition,
)
from ..cards import CardCanvas, build_card_box

_TABLE_SPACING_BY_TIER: dict[str, int] = {
    SIZE_TIER_NORMAL: 8,
    SIZE_TIER_MEDIUM: 6,
    SIZE_TIER_COMPACT: 4,
}
_BADGE_MARGIN_BY_TIER: dict[str, int] = {
    SIZE_TIER_NORMAL: 4,
    SIZE_TIER_MEDIUM: 3,
    SIZE_TIER_COMPACT: 2,
}


class TableCardView(Gtk.Box):
    def __init__(self, *, on_activate: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._badge_timer_id: Optional[int] = None
        self._scale_anim_timer_id: Optional[int] = None
        self._card_display: Optional[Gtk.Widget] = None
        self._underlay_widgets: list[CardCanvas] = []
        self._size_tier = SIZE_TIER_NORMAL
        self._last_render_key: Optional[tuple] = None
        self._last_render_state: Optional[tuple[Card, int, list[Card], bool, bool]] = None
        self._on_activate = on_activate

        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.set_vexpand(False)

        last_card_label = Gtk.Label()
        last_card_label.set_markup(_("<b>Last card:</b>"))
        last_card_label.add_css_class("table-section-label")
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

    @property
    def size_tier(self) -> str:
        return self._size_tier

    def set_size_tier(
        self,
        size_tier: str,
        *,
        animate: bool = False,
        reduce_animations: bool = False,
    ):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        prev_tier = self._size_tier
        self._size_tier = normalized
        self.set_spacing(_TABLE_SPACING_BY_TIER[normalized])
        badge_margin = _BADGE_MARGIN_BY_TIER[normalized]
        self.stack_badge.set_margin_top(badge_margin)
        self.stack_badge.set_margin_end(badge_margin)

        if self._last_render_key is not None and len(self._last_render_key) == 7:
            self._last_render_key = self._last_render_key[:6] + (normalized,)

        for underlay in self._underlay_widgets:
            underlay.set_card(underlay.card, size_tier=normalized)

        if isinstance(self._card_display, CardCanvas):
            self._card_display.set_card(self._card_display.card, size_tier=normalized)
            self._clear_scale_anim_classes()
            anim_cls = (
                scale_anim_class_for_transition(prev_tier, normalized)
                if animate and not reduce_animations and self._card_display.get_mapped()
                else None
            )
            if anim_cls is not None:
                self._card_display.add_css_class(anim_cls)
                self._scale_anim_timer_id = GLib.timeout_add(
                    SCALE_ANIM_DURATION_MS,
                    self._on_scale_anim_timeout,
                )

    def _clear_scale_anim_classes(self):
        if self._scale_anim_timer_id is not None:
            GLib.source_remove(self._scale_anim_timer_id)
            self._scale_anim_timer_id = None
        if self._card_display is not None:
            for cls in SCALE_ANIM_CLASSES:
                self._card_display.remove_css_class(cls)

    def _on_scale_anim_timeout(self) -> bool:
        self._scale_anim_timer_id = None
        if self._card_display is not None:
            for cls in SCALE_ANIM_CLASSES:
                self._card_display.remove_css_class(cls)
        return False

    def _on_clicked(self, _gesture, _n_press, _x, _y):
        if self._on_activate is not None:
            self._on_activate()

    @staticmethod
    def _build_card_underlay(
        card: Card,
        slot: int,
        animate: bool,
        colorblind_mode: bool = False,
        size_tier: str = SIZE_TIER_NORMAL,
    ) -> CardCanvas:
        underlay = CardCanvas(
            card,
            size_tier=size_tier,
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

    @classmethod
    def _build_stage_widget(
        cls,
        last_card: Card,
        stack_count: int,
        underlays: list[Card],
        *,
        animate: bool = False,
        colorblind_mode: bool = False,
        face_down: bool = False,
        size_tier: str = SIZE_TIER_NORMAL,
    ) -> tuple[Gtk.Widget, Gtk.Widget, list[CardCanvas]]:
        last_card_display = build_card_box(
            last_card,
            align=Gtk.Align.CENTER,
            colorblind_mode=colorblind_mode,
            size_tier=size_tier,
            face_down=face_down,
        )
        underlay_widgets: list[CardCanvas] = []

        if stack_count > 1:
            stack_stage = Gtk.Overlay()
            stack_stage.set_halign(Gtk.Align.CENTER)
            stack_stage.set_valign(Gtk.Align.CENTER)
            stack_stage.add_css_class("table-stack-stage")

            u1 = cls._build_card_underlay(
                underlays[0],
                slot=1,
                animate=animate,
                colorblind_mode=colorblind_mode,
                size_tier=size_tier,
            )
            underlay_widgets.append(u1)
            stack_stage.set_child(u1)
            if len(underlays) >= 2:
                u2 = cls._build_card_underlay(
                    underlays[1],
                    slot=2,
                    animate=animate,
                    colorblind_mode=colorblind_mode,
                    size_tier=size_tier,
                )
                underlay_widgets.append(u2)
                stack_stage.add_overlay(u2)
            stack_stage.add_overlay(last_card_display)
            stack_stage.set_measure_overlay(last_card_display, True)
            return stack_stage, last_card_display, underlay_widgets

        single_stage = Gtk.Box()
        single_stage.set_halign(Gtk.Align.CENTER)
        single_stage.set_valign(Gtk.Align.CENTER)
        single_stage.add_css_class("table-stack-stage")
        single_stage.append(last_card_display)
        return single_stage, last_card_display, underlay_widgets

    def render(
        self,
        last_card: Card,
        stack_count: int = 1,
        stacked_underlays: Optional[list[Card]] = None,
        animate: bool = False,
        colorblind_mode: bool = False,
        face_down: bool = False,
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
            face_down,
            self._size_tier,
        )
        if not animate and self._last_render_key == render_key and self._card_display is not None:
            return
        self._last_render_key = render_key

        underlays = (
            list(stacked_underlays[-2:])
            if stack_count > 1 and stacked_underlays
            else ([last_card] * min(2, stack_count - 1) if stack_count > 1 else [])
        )
        self._last_render_state = (
            last_card,
            stack_count,
            underlays,
            colorblind_mode,
            face_down,
        )

        self._clear_scale_anim_classes()
        stage, last_card_display, underlay_widgets = self._build_stage_widget(
            last_card,
            stack_count,
            underlays,
            animate=animate,
            colorblind_mode=colorblind_mode,
            face_down=face_down,
            size_tier=self._size_tier,
        )
        self._card_display = last_card_display
        self._underlay_widgets = underlay_widgets
        self.table_card_overlay.set_child(stage)

        if stack_count > 1:
            self.stack_badge.set_label(f"×{stack_count}")
            self.stack_badge.set_visible(True)
            if animate:
                self._pulse_stack_badge()
        else:
            self.stack_badge.set_visible(False)

    def create_cover_widget(self) -> Optional[Gtk.Widget]:
        """Build a non-interactive visual clone of the current table pile for flight masking."""
        if self._last_render_state is None:
            return None
        last_card, stack_count, underlays, colorblind_mode, face_down = self._last_render_state
        stage, last_card_display, _underlays = self._build_stage_widget(
            last_card,
            stack_count,
            underlays,
            animate=False,
            colorblind_mode=colorblind_mode,
            face_down=face_down,
            size_tier=self._size_tier,
        )
        last_card_display.set_can_target(False)
        last_card_display.set_focusable(False)
        stage.set_can_target(False)
        stage.set_focusable(False)

        cover = Gtk.Overlay()
        cover.add_css_class("table-main-pile")
        cover.set_can_target(False)
        cover.set_focusable(False)
        cover.set_halign(Gtk.Align.START)
        cover.set_valign(Gtk.Align.START)
        cover.set_child(stage)

        if stack_count > 1:
            badge_margin = _BADGE_MARGIN_BY_TIER[self._size_tier]
            badge = Gtk.Label(label=f"×{stack_count}")
            badge.set_halign(Gtk.Align.END)
            badge.set_valign(Gtk.Align.START)
            badge.set_margin_top(badge_margin)
            badge.set_margin_end(badge_margin)
            badge.add_css_class("stack-badge")
            badge.set_can_target(False)
            badge.set_focusable(False)
            cover.add_overlay(badge)

        return cover

    def reveal_card(
        self,
        *,
        animate: bool = True,
        duration_ms: int = 240,
        on_complete: Optional[Callable[[], None]] = None,
    ):
        if self._last_render_key is not None and len(self._last_render_key) == 7:
            self._last_render_key = (
                self._last_render_key[:5] + (False,) + (self._last_render_key[6],)
            )
        if self._last_render_state is not None:
            self._last_render_state = self._last_render_state[:4] + (False,)
        if isinstance(self._card_display, CardCanvas):
            if animate:
                self._card_display.animate_flip_to_face_up(
                    duration_ms=duration_ms,
                    on_complete=on_complete,
                )
            else:
                self._card_display.set_face_down(False)
                if on_complete is not None:
                    on_complete()
        elif on_complete is not None:
            on_complete()

    def clear(self):
        self.stop_animations()
        self._last_render_key = None
        self._last_render_state = None
        self._card_display = None
        self._underlay_widgets = []
        self.table_card_overlay.set_opacity(1.0)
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
        self._clear_scale_anim_classes()
        if self._badge_timer_id is not None:
            GLib.source_remove(self._badge_timer_id)
            self._badge_timer_id = None
            self.stack_badge.remove_css_class("stack-badge-pop")
        if isinstance(self._card_display, CardCanvas):
            self._card_display.cancel_flip(face_down=False)

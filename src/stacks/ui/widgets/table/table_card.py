from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')

from gi.repository import GLib, Gtk
from stackslib.game import Card
from ....i18n import _
from ..cards import CardCanvas, build_card_box


class TableCardView(Gtk.Box):
    def __init__(self, *, on_activate: Optional[Callable[[], None]] = None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self._badge_timer_id: Optional[int] = None
        self._card_display: Optional[Gtk.Widget] = None
        self._last_render_key: Optional[tuple] = None
        self._last_render_state: Optional[tuple[Card, int, list[Card], bool, bool]] = None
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
    ) -> tuple[Gtk.Widget, Gtk.Widget]:
        last_card_display = build_card_box(
            last_card,
            align=Gtk.Align.CENTER,
            colorblind_mode=colorblind_mode,
            face_down=face_down,
        )

        if stack_count > 1:
            stack_stage = Gtk.Overlay()
            stack_stage.set_halign(Gtk.Align.CENTER)
            stack_stage.set_valign(Gtk.Align.CENTER)
            stack_stage.add_css_class("table-stack-stage")

            stack_stage.set_child(
                cls._build_card_underlay(
                    underlays[0],
                    slot=1,
                    animate=animate,
                    colorblind_mode=colorblind_mode,
                )
            )
            if len(underlays) >= 2:
                stack_stage.add_overlay(
                    cls._build_card_underlay(
                        underlays[1],
                        slot=2,
                        animate=animate,
                        colorblind_mode=colorblind_mode,
                    )
                )
            stack_stage.add_overlay(last_card_display)
            stack_stage.set_measure_overlay(last_card_display, True)
            return stack_stage, last_card_display

        single_stage = Gtk.Box()
        single_stage.set_halign(Gtk.Align.CENTER)
        single_stage.set_valign(Gtk.Align.CENTER)
        single_stage.add_css_class("table-stack-stage")
        single_stage.append(last_card_display)
        return single_stage, last_card_display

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

        stage, last_card_display = self._build_stage_widget(
            last_card,
            stack_count,
            underlays,
            animate=animate,
            colorblind_mode=colorblind_mode,
            face_down=face_down,
        )
        self._card_display = last_card_display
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
        stage, last_card_display = self._build_stage_widget(
            last_card,
            stack_count,
            underlays,
            animate=False,
            colorblind_mode=colorblind_mode,
            face_down=face_down,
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
            badge = Gtk.Label(label=f"×{stack_count}")
            badge.set_halign(Gtk.Align.END)
            badge.set_valign(Gtk.Align.START)
            badge.set_margin_top(4)
            badge.set_margin_end(4)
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
        if self._last_render_key is not None and len(self._last_render_key) == 6:
            self._last_render_key = self._last_render_key[:5] + (False,)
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
        if self._badge_timer_id is not None:
            GLib.source_remove(self._badge_timer_id)
            self._badge_timer_id = None
            self.stack_badge.remove_css_class("stack-badge-pop")
        if isinstance(self._card_display, CardCanvas):
            self._card_display.cancel_flip(face_down=False)

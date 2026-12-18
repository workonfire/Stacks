from dataclasses import dataclass
import math
from typing import Any, Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gsk', '4.0')
gi.require_version('Graphene', '1.0')

from gi.repository import Gtk, Adw, GLib, Gsk, Graphene
from stackslib.game import Card
from .button import CardButton
from .canvas import (
    NORMAL_CARD_OUTER_HEIGHT,
    NORMAL_CARD_OUTER_WIDTH,
    create_flying_card,
)


@dataclass(slots=True)
class DealFlightStep:
    target_widget: Gtk.Widget
    is_human: bool
    hand_button: Optional[CardButton] = None
    on_landed: Optional[Callable[[], None]] = None


class CardFlightAnimator:
    """Animates played cards flying from hand buttons or opponent cards onto the table."""

    def __init__(
        self,
        overlay: Gtk.Overlay,
        get_target_widget: Callable[[], Gtk.Widget],
        get_colorblind_mode: Callable[[], bool],
        get_reduce_animations: Callable[[], bool] = lambda: False,
    ):
        self.overlay = overlay
        self._get_target_widget = get_target_widget
        self._get_colorblind_mode = get_colorblind_mode
        self._get_reduce_animations = get_reduce_animations

        self.flight_layer = Gtk.Fixed()
        self.flight_layer.set_can_target(False)
        self.flight_layer.set_focusable(False)
        self.flight_layer.set_halign(Gtk.Align.FILL)
        self.flight_layer.set_valign(Gtk.Align.FILL)
        self.overlay.add_overlay(self.flight_layer)
        self.overlay.set_measure_overlay(self.flight_layer, False)

        self._stagger_timer_ids: list[int] = []
        self._restore_timer_id: Optional[int] = None
        self._active_flights: list[tuple[Adw.TimedAnimation, int, Gtk.Widget]] = []
        self._flight_widgets: list[Gtk.Widget] = []
        self._landed_flight_widgets: list[Gtk.Widget] = []
        self._hidden_hand_buttons: list[CardButton] = []
        self._batch_state: Optional[dict[str, Any]] = None
        self.is_animating = False

    @property
    def has_active_flights(self) -> bool:
        return self.is_animating or bool(self._active_flights) or bool(self._flight_widgets)

    def _get_widget_center_box(
        self,
        widget: Gtk.Widget,
        *,
        clamp_to_overlay: bool = False,
    ) -> Optional[tuple[float, float]]:
        if not widget.get_mapped() or not self.overlay.get_mapped():
            return None
        ok, bounds = widget.compute_bounds(self.overlay)
        if not ok or bounds.get_width() <= 0 or bounds.get_height() <= 0:
            return None
        x = bounds.get_x() + (bounds.get_width() - NORMAL_CARD_OUTER_WIDTH) / 2.0
        y = bounds.get_y() + (bounds.get_height() - NORMAL_CARD_OUTER_HEIGHT) / 2.0
        if clamp_to_overlay:
            overlay_w = float(self.overlay.get_width())
            overlay_h = float(self.overlay.get_height())
            if overlay_w > NORMAL_CARD_OUTER_WIDTH:
                x = max(
                    -NORMAL_CARD_OUTER_WIDTH * 0.35,
                    min(x, overlay_w - NORMAL_CARD_OUTER_WIDTH * 0.65),
                )
            if overlay_h > NORMAL_CARD_OUTER_HEIGHT:
                y = max(
                    -NORMAL_CARD_OUTER_HEIGHT * 0.35,
                    min(y, overlay_h - NORMAL_CARD_OUTER_HEIGHT * 0.65),
                )
        return x, y

    _HALF_W = NORMAL_CARD_OUTER_WIDTH / 2.0
    _HALF_H = NORMAL_CARD_OUTER_HEIGHT / 2.0
    _CENTER_PT = Graphene.Point()
    _NEG_HALF_PT = Graphene.Point()
    _NEG_HALF_PT.init(-_HALF_W, -_HALF_H)

    @classmethod
    def build_transform(
        cls,
        x: float,
        y: float,
        scale: float,
        angle_deg: float,
    ) -> Gsk.Transform:
        cls._CENTER_PT.init(x + cls._HALF_W, y + cls._HALF_H)
        transform = Gsk.Transform().translate(cls._CENTER_PT)
        if abs(angle_deg) > 0.01:
            transform = transform.rotate(angle_deg)
        if abs(scale - 1.0) > 0.001:
            transform = transform.scale(scale, scale)
        return transform.translate(cls._NEG_HALF_PT)

    def _clear_landed_flight_widgets(self):
        for widget in self._landed_flight_widgets:
            if widget.get_parent() is self.flight_layer:
                self.flight_layer.remove(widget)
        self._landed_flight_widgets.clear()

    def _clear_flight_widgets(self, *, keep_landed: bool = False):
        for anim, handler_id, _widget in self._active_flights:
            anim.disconnect(handler_id)
            anim.pause()
        self._active_flights.clear()
        if keep_landed:
            self._clear_landed_flight_widgets()
            self._landed_flight_widgets.extend(self._flight_widgets)
            self._flight_widgets.clear()
            return
        for widget in self._flight_widgets:
            if widget.get_parent() is self.flight_layer:
                self.flight_layer.remove(widget)
        self._flight_widgets.clear()
        self._clear_landed_flight_widgets()

    def clear_hidden_hand_buttons(self):
        if self._restore_timer_id is not None:
            GLib.source_remove(self._restore_timer_id)
            self._restore_timer_id = None
        self._clear_landed_flight_widgets()
        self._hidden_hand_buttons.clear()

    def _restore_hidden_hand_buttons(self):
        if self._restore_timer_id is not None:
            GLib.source_remove(self._restore_timer_id)
            self._restore_timer_id = None
        self._clear_landed_flight_widgets()
        for btn in self._hidden_hand_buttons:
            btn.remove_css_class("card-flight-hidden")
            btn.remove_css_class("card-auto-stack-highlight")
            btn.set_can_target(True)
        self._hidden_hand_buttons.clear()

    def _on_restore_timeout(self) -> bool:
        self._restore_timer_id = None
        self._restore_hidden_hand_buttons()
        return False

    def cancel(self):
        if self._batch_state is not None:
            self._batch_state["cancelled"] = True
            self._batch_state = None
        for timer_id in self._stagger_timer_ids:
            GLib.source_remove(timer_id)
        self._stagger_timer_ids.clear()
        self._clear_flight_widgets()
        self._restore_hidden_hand_buttons()
        self.is_animating = False

    def fly_opponent_cards(
        self,
        source_widget: Optional[Gtk.Widget],
        played_cards: list[Card],
        on_complete: Callable[[], None],
        *,
        duration_ms: int = 210,
    ):
        if source_widget is None or not played_cards:
            on_complete()
            return
        visual_cards = (
            [played_cards[0], played_cards[-2], played_cards[-1]]
            if len(played_cards) > 3
            else list(played_cards)
        )
        specs: list[tuple[Card, Gtk.Widget, Optional[CardButton]]] = [
            (card, source_widget, None) for card in visual_cards
        ]
        extra = len(visual_cards) - 1
        stagger_ms = min(45, 100 // extra) if extra > 0 else 0
        self.fly_cards(
            specs,
            on_complete,
            duration_ms=duration_ms,
            stagger_ms=stagger_ms,
            from_opponent=True,
            keep_hand_hidden=False,
        )

    def fly_cards(
        self,
        specs: list[tuple[Card, Gtk.Widget, Optional[CardButton]]],
        on_complete: Callable[[], None],
        *,
        duration_ms: int = 210,
        stagger_ms: int = 45,
        from_opponent: bool = False,
        keep_hand_hidden: bool = False,
    ):
        self.cancel()
        gtk_settings = Gtk.Settings.get_default()
        if self._get_reduce_animations() or (
            gtk_settings is not None
            and not gtk_settings.get_property("gtk-enable-animations")
        ):
            on_complete()
            return

        target_pos = self._get_widget_center_box(
            self._get_target_widget(),
            clamp_to_overlay=False,
        )
        if target_pos is None or not specs:
            on_complete()
            return

        launches: list[tuple[Card, float, float, Optional[CardButton]]] = []
        for card, src_widget, hand_btn in specs:
            src_pos = self._get_widget_center_box(src_widget, clamp_to_overlay=True)
            if src_pos is not None:
                launches.append((card, src_pos[0], src_pos[1], hand_btn))
        if not launches:
            on_complete()
            return

        end_x, end_y = target_pos
        self.is_animating = True
        batch_state: dict[str, Any] = {"remaining": len(launches), "cancelled": False}
        self._batch_state = batch_state
        total_cards = len(launches)

        def _launch_one(
            idx: int,
            card: Card,
            start_x: float,
            start_y: float,
            hand_btn: Optional[CardButton],
        ) -> bool:
            if batch_state["cancelled"]:
                return False

            if hand_btn is not None:
                hand_btn.remove_css_class("card-auto-stack-highlight")
                hand_btn.add_css_class("card-flight-hidden")
                hand_btn.set_can_target(False)
                self._hidden_hand_buttons.append(hand_btn)

            flying_card = create_flying_card(
                card,
                colorblind_mode=self._get_colorblind_mode(),
            )
            self.flight_layer.put(flying_card, 0.0, 0.0)
            self._flight_widgets.append(flying_card)

            dx = end_x - start_x
            dy = end_y - start_y
            arc_lift = min(38.0, max(14.0, math.hypot(dx, dy) * 0.11))
            curve_x = (
                (10.0 if idx % 2 == 0 else -10.0)
                if abs(dx) < 20.0
                else max(-16.0, min(16.0, -dx * 0.05))
            )
            raw_angle = max(-13.0, min(13.0, dx * 0.032))
            peak_angle = (
                (-5.5 if idx % 2 == 0 else 5.5)
                if abs(raw_angle) < 3.5
                else raw_angle
            )
            rest_angle = 0.0 if idx == total_cards - 1 else (-5.0 if idx % 2 == 0 else 5.0)
            if from_opponent:
                start_scale = 0.62
            elif hand_btn is not None and hand_btn.size_tier != "normal":
                start_scale = (hand_btn.outer_width / NORMAL_CARD_OUTER_WIDTH) * 1.02
            else:
                start_scale = 1.02
            mid_boost = 0.06 if from_opponent else 0.07

            def _apply_progress(p: float):
                arc = math.sin(math.pi * p)
                cur_x = start_x + dx * p + curve_x * arc
                cur_y = start_y + dy * p - arc_lift * arc
                cur_scale = start_scale + (1.0 - start_scale) * p + mid_boost * arc
                cur_angle = peak_angle * arc + rest_angle * p
                self.flight_layer.set_child_transform(
                    flying_card,
                    self.build_transform(cur_x, cur_y, cur_scale, cur_angle),
                )
                if from_opponent:
                    flying_card.set_opacity(min(1.0, 0.35 + p * 3.2))

            _apply_progress(0.0)

            target = Adw.CallbackAnimationTarget.new(_apply_progress)
            anim = Adw.TimedAnimation.new(
                self.overlay,
                0.0,
                1.0,
                duration_ms,
                target,
            )
            anim.set_easing(Adw.Easing.EASE_OUT_CUBIC)

            def _on_done(_anim):
                if batch_state["cancelled"]:
                    return
                batch_state["remaining"] -= 1
                if batch_state["remaining"] <= 0:
                    self._finish(on_complete, keep_hand_hidden=keep_hand_hidden)

            handler_id = anim.connect("done", _on_done)
            self._active_flights.append((anim, handler_id, flying_card))
            anim.play()
            return False

        for idx, (card, start_x, start_y, hand_btn) in enumerate(launches):
            if idx == 0 or stagger_ms <= 0:
                _launch_one(idx, card, start_x, start_y, hand_btn)
            else:
                if hand_btn is not None:
                    hand_btn.add_css_class("card-auto-stack-highlight")
                timer_holder: list[int] = []

                def _launch_delayed(
                    _holder=timer_holder,
                    _idx=idx,
                    _card=card,
                    _sx=start_x,
                    _sy=start_y,
                    _btn=hand_btn,
                ) -> bool:
                    if _holder and _holder[0] in self._stagger_timer_ids:
                        self._stagger_timer_ids.remove(_holder[0])
                    return _launch_one(_idx, _card, _sx, _sy, _btn)

                timer_id = GLib.timeout_add(idx * stagger_ms, _launch_delayed)
                timer_holder.append(timer_id)
                self._stagger_timer_ids.append(timer_id)

    def _finish(self, on_complete: Callable[[], None], *, keep_hand_hidden: bool = False):
        for timer_id in self._stagger_timer_ids:
            GLib.source_remove(timer_id)
        self._stagger_timer_ids.clear()
        self._batch_state = None
        hold_visual = bool(keep_hand_hidden and (self._hidden_hand_buttons or self._flight_widgets))
        self._clear_flight_widgets(keep_landed=hold_visual)
        self.is_animating = False

        if hold_visual:
            if self._restore_timer_id is not None:
                GLib.source_remove(self._restore_timer_id)
            self._restore_timer_id = GLib.timeout_add(900, self._on_restore_timeout)
        else:
            self._restore_hidden_hand_buttons()

        on_complete()

    def deal_cards(
        self,
        steps: list[DealFlightStep],
        on_complete: Callable[[], None],
        *,
        duration_ms: int = 230,
        stagger_ms: int = 55,
        easing: Adw.Easing = Adw.Easing.EASE_OUT_CUBIC,
    ):
        self.cancel()
        gtk_settings = Gtk.Settings.get_default()
        if (
            not steps
            or self._get_reduce_animations()
            or (
                gtk_settings is not None
                and not gtk_settings.get_property("gtk-enable-animations")
            )
        ):
            for step in steps:
                if step.on_landed is not None:
                    step.on_landed()
            on_complete()
            return

        origin_pos = self._get_widget_center_box(
            self._get_target_widget(),
            clamp_to_overlay=False,
        )
        if origin_pos is None:
            for step in steps:
                if step.on_landed is not None:
                    step.on_landed()
            on_complete()
            return

        start_x, start_y = origin_pos
        launches: list[tuple[DealFlightStep, float, float]] = []
        for step in steps:
            dest_pos = self._get_widget_center_box(step.target_widget, clamp_to_overlay=True)
            if dest_pos is not None:
                launches.append((step, dest_pos[0], dest_pos[1]))
            elif step.on_landed is not None:
                step.on_landed()

        if not launches:
            on_complete()
            return

        self.is_animating = True
        batch_state: dict[str, Any] = {"remaining": len(launches), "cancelled": False}
        self._batch_state = batch_state

        def _remove_single_flight(anim: Adw.TimedAnimation, widget: Gtk.Widget) -> None:
            for idx_item, (a, handler_id, w) in enumerate(self._active_flights):
                if a is anim and w is widget:
                    a.disconnect(handler_id)
                    self._active_flights.pop(idx_item)
                    break
            if widget in self._flight_widgets:
                self._flight_widgets.remove(widget)
            if widget.get_parent() is self.flight_layer:
                self.flight_layer.remove(widget)

        def _launch_deal_one(
            idx: int,
            step: DealFlightStep,
            fallback_x: float,
            fallback_y: float,
        ) -> bool:
            if batch_state["cancelled"]:
                return False

            live_origin = self._get_widget_center_box(
                self._get_target_widget(),
                clamp_to_overlay=False,
            )
            sx, sy = live_origin if live_origin is not None else (start_x, start_y)
            live_dest = self._get_widget_center_box(step.target_widget, clamp_to_overlay=True)
            ex, ey = live_dest if live_dest is not None else (fallback_x, fallback_y)

            flying_card = create_flying_card(
                None,
                colorblind_mode=self._get_colorblind_mode(),
                face_down=True,
            )
            self.flight_layer.put(flying_card, 0.0, 0.0)
            self._flight_widgets.append(flying_card)

            dx = ex - sx
            dy = ey - sy
            dist = math.hypot(dx, dy)
            arc_lift = min(38.0, max(18.0, dist * 0.14))
            curve_x = (
                (10.0 if idx % 2 == 0 else -10.0)
                if abs(dx) < 20.0
                else max(-16.0, min(16.0, -dx * 0.05))
            )
            raw_angle = max(-14.0, min(14.0, dx * 0.036))
            peak_angle = (
                (-5.5 if idx % 2 == 0 else 5.5)
                if abs(raw_angle) < 3.5
                else raw_angle
            )
            if step.is_human:
                end_scale = (
                    (step.hand_button.outer_width / NORMAL_CARD_OUTER_WIDTH)
                    if step.hand_button is not None
                    else 1.0
                )
                rest_angle = 0.0
            else:
                end_scale = 0.60
                rest_angle = -6.0 if dx < 0 else 6.0

            def _apply_progress(p: float):
                arc = math.sin(math.pi * p)
                cur_x = sx + dx * p + curve_x * arc
                cur_y = sy + dy * p - arc_lift * arc
                cur_scale = 1.0 + (end_scale - 1.0) * p + 0.06 * arc
                cur_angle = peak_angle * arc + rest_angle * p
                self.flight_layer.set_child_transform(
                    flying_card,
                    self.build_transform(cur_x, cur_y, cur_scale, cur_angle),
                )
                if not step.is_human:
                    if p < 0.08:
                        t_in = p / 0.08
                        flying_card.set_opacity(0.65 + 0.35 * t_in)
                    elif p > 0.78:
                        t_out = min(1.0, (p - 0.78) / 0.22)
                        smooth = t_out * t_out * (3.0 - 2.0 * t_out)
                        flying_card.set_opacity(max(0.0, 1.0 - smooth))
                    else:
                        flying_card.set_opacity(1.0)

            _apply_progress(0.0)

            target = Adw.CallbackAnimationTarget.new(_apply_progress)
            anim = Adw.TimedAnimation.new(
                self.overlay,
                0.0,
                1.0,
                duration_ms,
                target,
            )
            anim.set_easing(easing)

            def _on_done(_anim):
                if batch_state["cancelled"]:
                    return
                _remove_single_flight(anim, flying_card)
                if step.on_landed is not None:
                    step.on_landed()
                batch_state["remaining"] -= 1
                if batch_state["remaining"] <= 0:
                    self._finish(on_complete, keep_hand_hidden=False)

            handler_id = anim.connect("done", _on_done)
            self._active_flights.append((anim, handler_id, flying_card))
            anim.play()
            return False

        for idx, (step, end_x, end_y) in enumerate(launches):
            if idx == 0 or stagger_ms <= 0:
                _launch_deal_one(idx, step, end_x, end_y)
            else:
                timer_holder: list[int] = []

                def _launch_delayed(
                    _holder=timer_holder,
                    _idx=idx,
                    _step=step,
                    _ex=end_x,
                    _ey=end_y,
                ) -> bool:
                    if _holder and _holder[0] in self._stagger_timer_ids:
                        self._stagger_timer_ids.remove(_holder[0])
                    return _launch_deal_one(_idx, _step, _ex, _ey)

                timer_id = GLib.timeout_add(idx * stagger_ms, _launch_delayed)
                timer_holder.append(timer_id)
                self._stagger_timer_ids.append(timer_id)

from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Graphene', '1.0')

from gi.repository import Adw, Graphene, Gtk
from stackslib.game import Card
from ....game.cards import format_card
from ....i18n import _
from .canvas import CARD_SIZE_TIERS, snapshot_card_with_flip
from .specs import CARD_SIZE_SPECS


class CardButton(Gtk.Button):
    """Single-widget interactive hand card backed by cached Gdk.Texture rendering."""

    def __init__(
        self,
        card: Card,
        on_clicked: Callable,
        *,
        colorblind_mode: bool = False,
        compact: bool = False,
        size_tier: Optional[str] = None,
        face_down: bool = False,
    ):
        super().__init__()
        self.card = card
        self._colorblind_mode = colorblind_mode
        self._face_down = face_down
        self._flip_progress = 0.0 if face_down else 1.0
        self._flip_anim: Optional[Adw.TimedAnimation] = None
        self._flip_done_handler_id: Optional[int] = None
        self._shift_x = 0.0
        self._shift_y = 0.0
        self._layout_shifting = False
        self._shift_point = Graphene.Point()
        tier = size_tier if size_tier in CARD_SIZE_TIERS else ("compact" if compact else "normal")
        self.size_tier = tier
        self.set_halign(Gtk.Align.CENTER)
        self.set_valign(Gtk.Align.CENTER)
        self.set_hexpand(False)
        self.set_vexpand(False)
        self.set_overflow(Gtk.Overflow.VISIBLE)

        self.add_css_class("card-button")
        if face_down:
            self.add_css_class("card-dealing")
        self._sync_accessibility()
        self._apply_size_tier(tier)
        self.connect("clicked", on_clicked)

    @property
    def compact(self) -> bool:
        return self.size_tier == "compact"

    @property
    def outer_width(self) -> int:
        return CARD_SIZE_TIERS[self.size_tier][2]

    @property
    def face_down(self) -> bool:
        return self._face_down

    @property
    def shift_x(self) -> float:
        return self._shift_x

    @property
    def shift_y(self) -> float:
        return self._shift_y

    def set_shift(self, dx: float, dy: float) -> None:
        if abs(dx) <= 0.05 and abs(dy) <= 0.05:
            self.clear_shift()
            return
        self._shift_x = dx
        self._shift_y = dy
        if not self._layout_shifting:
            self._layout_shifting = True
            self.add_css_class("card-layout-shifting")
        self.queue_draw()

    def clear_shift(self) -> None:
        was_shifted = self._shift_x != 0.0 or self._shift_y != 0.0
        self._shift_x = 0.0
        self._shift_y = 0.0
        if self._layout_shifting:
            self._layout_shifting = False
            self.remove_css_class("card-layout-shifting")
        if was_shifted:
            self.queue_draw()

    def _sync_accessibility(self) -> None:
        if self._face_down:
            self.update_property([Gtk.AccessibleProperty.LABEL], [_("Face-down card")])
            self.set_tooltip_text(None)
        else:
            label = format_card(self.card)
            self.update_property([Gtk.AccessibleProperty.LABEL], [label])
            self.set_tooltip_text(label if self._colorblind_mode else None)

    def cancel_flip(self, *, face_down: Optional[bool] = None) -> None:
        was_animating = self._flip_anim is not None
        if self._flip_anim is not None:
            if self._flip_done_handler_id is not None:
                self._flip_anim.disconnect(self._flip_done_handler_id)
                self._flip_done_handler_id = None
            self._flip_anim.pause()
            self._flip_anim = None
        if face_down is not None:
            target_progress = 0.0 if face_down else 1.0
            if (
                not was_animating
                and self._face_down == face_down
                and abs(self._flip_progress - target_progress) <= 1e-6
            ):
                if face_down:
                    if not self.has_css_class("card-dealing"):
                        self.add_css_class("card-dealing")
                elif self.has_css_class("card-dealing"):
                    self.remove_css_class("card-dealing")
                return
            self._face_down = face_down
            self._flip_progress = target_progress
            if face_down:
                self.add_css_class("card-dealing")
            else:
                self.remove_css_class("card-dealing")
            self._sync_accessibility()
            self.queue_draw()

    def set_face_down(self, face_down: bool) -> None:
        self.cancel_flip(face_down=face_down)

    def animate_flip_to_face_up(
        self,
        *,
        duration_ms: int = 260,
        on_complete: Optional[Callable[[], None]] = None,
    ) -> None:
        self.cancel_flip()
        if not self._face_down and self._flip_progress >= 0.999:
            self.remove_css_class("card-dealing")
            self._sync_accessibility()
            if on_complete is not None:
                on_complete()
            return
        start_val = self._flip_progress
        self.add_css_class("card-dealing")

        def _on_value(val: float) -> None:
            self._flip_progress = val
            self._face_down = val < 0.5
            self.queue_draw()

        def _on_done(_anim) -> None:
            if self._flip_anim is not None and self._flip_done_handler_id is not None:
                self._flip_anim.disconnect(self._flip_done_handler_id)
            self._flip_done_handler_id = None
            self._flip_anim = None
            self._flip_progress = 1.0
            self._face_down = False
            self._sync_accessibility()
            self.queue_draw()
            if on_complete is not None:
                on_complete()

        target = Adw.CallbackAnimationTarget.new(_on_value)
        anim = Adw.TimedAnimation.new(self, start_val, 1.0, duration_ms, target)
        anim.set_easing(Adw.Easing.EASE_IN_OUT_CUBIC)
        self._flip_anim = anim
        self._flip_done_handler_id = anim.connect("done", _on_done)
        anim.play()

    def _apply_size_tier(self, size_tier: str) -> None:
        self.size_tier = size_tier
        spec = CARD_SIZE_SPECS[size_tier]
        css_class = CARD_SIZE_TIERS[size_tier][6]

        for _name, tier_spec in CARD_SIZE_TIERS.items():
            cls = tier_spec[6]
            if cls is not None:
                if cls == css_class:
                    self.add_css_class(cls)
                else:
                    self.remove_css_class(cls)

        self.set_size_request(spec.width, spec.height)
        self.queue_draw()

    def set_size_tier(self, size_tier: str) -> None:
        if size_tier not in CARD_SIZE_TIERS or self.size_tier == size_tier:
            return
        self._apply_size_tier(size_tier)

    def set_compact(self, compact: bool) -> None:
        self.set_size_tier("compact" if compact else "normal")

    def set_colorblind_mode(self, colorblind_mode: bool) -> None:
        if self._colorblind_mode == colorblind_mode:
            return
        self._colorblind_mode = colorblind_mode
        self._sync_accessibility()
        self.queue_draw()

    def do_snapshot(self, snapshot: Gtk.Snapshot) -> None:
        has_shift = abs(self._shift_x) > 0.05 or abs(self._shift_y) > 0.05
        if has_shift:
            snapshot.save()
            self._shift_point.init(self._shift_x, self._shift_y)
            snapshot.translate(self._shift_point)
        snapshot_card_with_flip(
            self,
            snapshot,
            self.card,
            size_tier=self.size_tier,
            shadow_profile="hand",
            colorblind_mode=self._colorblind_mode,
            show_face=True,
            flip_progress=self._flip_progress,
        )
        if has_shift:
            snapshot.restore()

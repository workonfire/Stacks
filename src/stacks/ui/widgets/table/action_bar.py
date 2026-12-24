from typing import Any, Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, GLib, Gtk, Pango
from ....i18n import _, _n
from ...size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)

# (margin_top, buttons_spacing, pill_spacing, avatar_size, max_width_chars)
_ACTION_BAR_METRICS: dict[str, tuple[int, int, int, int, int]] = {
    SIZE_TIER_NORMAL: (4, 12, 8, 20, 36),
    SIZE_TIER_MEDIUM: (2, 10, 7, 18, 30),
    SIZE_TIER_COMPACT: (2, 8, 6, 16, 24),
}


class GameActionBar(Gtk.Box):
    """Renders turn status label or Draw / Pass / Accept skip action buttons."""

    def __init__(
        self,
        *,
        on_draw: Callable[[], None],
        on_pass: Callable[[], None],
    ):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=0)
        self.set_halign(Gtk.Align.CENTER)
        self.set_margin_top(4)
        self.add_css_class("game-action-bar")
        self._on_draw = on_draw
        self._on_pass = on_pass
        self._size_tier = SIZE_TIER_NORMAL
        self.draw_btn: Optional[Gtk.Button] = None
        self.pass_btn: Optional[Gtk.Button] = None

        self._last_status_key: Optional[tuple[bool, str, bool, bool]] = None
        self._last_actions_key: Optional[tuple] = None

        self._stack = Gtk.Stack()
        self._stack.set_vhomogeneous(True)
        self._stack.set_hhomogeneous(False)
        self._stack.set_transition_type(Gtk.StackTransitionType.CROSSFADE)
        self._stack.set_transition_duration(150)
        self._stack.set_halign(Gtk.Align.CENTER)

        self._status_pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self._status_pill.set_valign(Gtk.Align.CENTER)
        self._status_pill.set_halign(Gtk.Align.CENTER)
        self._status_pill.add_css_class("turn-status-pill")

        self._status_avatar = Adw.Avatar.new(20, "", True)
        self._status_avatar.set_valign(Gtk.Align.CENTER)
        self._status_avatar.add_css_class("turn-status-avatar")
        self._status_pill.append(self._status_avatar)

        self._status_label = Gtk.Label(label="")
        self._status_label.add_css_class("turn-status-label")
        self._status_label.set_valign(Gtk.Align.CENTER)
        self._status_label.set_halign(Gtk.Align.CENTER)
        self._status_label.set_ellipsize(Pango.EllipsizeMode.END)
        self._status_label.set_max_width_chars(36)
        self._status_pill.append(self._status_label)

        self._thinking_dots = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self._thinking_dots.set_valign(Gtk.Align.CENTER)
        self._thinking_dots.add_css_class("turn-thinking-dots")
        for idx in range(1, 4):
            dot = Gtk.Box()
            dot.set_valign(Gtk.Align.CENTER)
            dot.add_css_class("turn-thinking-dot")
            dot.add_css_class(f"turn-thinking-dot-{idx}")
            self._thinking_dots.append(dot)
        self._thinking_dots.set_visible(False)
        self._status_pill.append(self._thinking_dots)

        self._uses_adw_spinner = hasattr(Adw, "Spinner")
        self._waiting_spinner: Gtk.Widget = (
            Adw.Spinner() if self._uses_adw_spinner else Gtk.Spinner()
        )
        self._waiting_spinner.set_valign(Gtk.Align.CENTER)
        self._waiting_spinner.set_size_request(14, 14)
        self._waiting_spinner.add_css_class("turn-waiting-spinner")
        self._waiting_spinner.set_visible(False)
        self._status_pill.append(self._waiting_spinner)

        self._waiting_static_dot = Gtk.Box()
        self._waiting_static_dot.set_valign(Gtk.Align.CENTER)
        self._waiting_static_dot.add_css_class("turn-waiting-dot")
        self._waiting_static_dot.set_visible(False)
        self._status_pill.append(self._waiting_static_dot)

        self._status_slot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self._status_slot.set_halign(Gtk.Align.CENTER)
        self._status_slot.set_valign(Gtk.Align.CENTER)
        self._status_pill.set_visible(False)
        self._status_slot.append(self._status_pill)
        self._stack.add_named(self._status_slot, "status")

        self._buttons_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self._buttons_box.set_halign(Gtk.Align.CENTER)
        self._buttons_box.set_valign(Gtk.Align.CENTER)

        # Persistent reusable action buttons (also serve as height baseline for Gtk.Stack)
        self._draw_btn = Gtk.Button(label=_("Draw a card"))
        self._draw_btn.set_sensitive(False)
        self._draw_btn.connect("clicked", self._handle_draw_clicked)
        self._buttons_box.append(self._draw_btn)

        self._pass_btn = Gtk.Button(label=_("Pass"))
        self._pass_btn.set_visible(False)
        self._pass_btn.connect("clicked", self._handle_pass_clicked)
        self._buttons_box.append(self._pass_btn)

        self._stack.add_named(self._buttons_box, "actions")
        self.append(self._stack)

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        margin_top, buttons_spacing, pill_spacing, avatar_size, max_chars = _ACTION_BAR_METRICS[normalized]
        self.set_margin_top(margin_top)
        self._buttons_box.set_spacing(buttons_spacing)
        self._status_pill.set_spacing(pill_spacing)
        self._status_avatar.set_size(avatar_size)
        self._status_label.set_max_width_chars(max_chars)

    def _handle_draw_clicked(self, _btn: Gtk.Button):
        if self.draw_btn is not None:
            self._on_draw()

    def _handle_pass_clicked(self, _btn: Gtk.Button):
        if self.pass_btn is not None:
            self._on_pass()

    def _set_spinner_running(self, running: bool):
        self._waiting_spinner.set_visible(running)
        if not self._uses_adw_spinner and isinstance(self._waiting_spinner, Gtk.Spinner):
            if running:
                self._waiting_spinner.start()
            else:
                self._waiting_spinner.stop()

    def _apply_status_pill(
        self,
        *,
        is_thinking: bool,
        waiting_name: str,
        waiting_is_computer: bool,
        reduce_animations: bool,
    ):
        show_thinking = is_thinking or waiting_is_computer
        key = (show_thinking, waiting_name, waiting_is_computer, reduce_animations)
        if self._last_status_key == key:
            return
        self._last_status_key = key

        self._status_pill.set_visible(True)
        if show_thinking:
            self._status_pill.add_css_class("turn-status-thinking")
            self._status_pill.remove_css_class("turn-status-waiting")
        else:
            self._status_pill.remove_css_class("turn-status-thinking")
            self._status_pill.add_css_class("turn-status-waiting")

        has_avatar = bool(waiting_name) or show_thinking
        if has_avatar:
            self._status_pill.remove_css_class("turn-status-no-avatar")
            self._status_avatar.set_text(waiting_name)
            if show_thinking:
                self._status_avatar.set_show_initials(False)
                self._status_avatar.set_icon_name("computer-symbolic")
            else:
                self._status_avatar.set_icon_name(None)
                self._status_avatar.set_show_initials(True)
            self._status_avatar.set_visible(True)
        else:
            self._status_pill.add_css_class("turn-status-no-avatar")
            self._status_avatar.set_visible(False)

        escaped_name = GLib.markup_escape_text(waiting_name, -1) if waiting_name else ""
        if show_thinking:
            if escaped_name:
                self._status_label.set_markup(
                    _("<b>{name}</b> is thinking").format(name=escaped_name)
                )
            else:
                self._status_label.set_markup(_("Thinking"))
            self._thinking_dots.set_visible(True)
            self._set_spinner_running(False)
            self._waiting_static_dot.set_visible(False)
        else:
            if escaped_name:
                self._status_label.set_markup(
                    _("Waiting for <b>{name}</b>").format(name=escaped_name)
                )
            else:
                self._status_label.set_markup(_("Waiting for move"))
            self._thinking_dots.set_visible(False)
            if reduce_animations:
                self._set_spinner_running(False)
                self._waiting_static_dot.set_visible(True)
            else:
                self._waiting_static_dot.set_visible(False)
                self._set_spinner_running(True)

    def set_actions_sensitive(self, sensitive: bool):
        if not sensitive:
            self._draw_btn.set_sensitive(False)
            self._pass_btn.set_sensitive(False)
            self.draw_btn = None
            self.pass_btn = None
            self._last_actions_key = None

    def clear(self):
        self._last_status_key = None
        self._last_actions_key = None
        self._status_label.set_label("")
        self._status_pill.remove_css_class("turn-status-thinking")
        self._status_pill.remove_css_class("turn-status-waiting")
        self._status_pill.set_visible(False)
        self._thinking_dots.set_visible(False)
        self._set_spinner_running(False)
        self._waiting_static_dot.set_visible(False)
        self._draw_btn.set_label(_("Draw a card"))
        self._draw_btn.set_sensitive(False)
        self._draw_btn.set_tooltip_text(None)
        self._draw_btn.remove_css_class("suggested-action")
        self._draw_btn.remove_css_class("destructive-action")
        self._pass_btn.set_visible(False)
        self._pass_btn.set_sensitive(False)
        self._pass_btn.set_tooltip_text(None)
        self._pass_btn.remove_css_class("destructive-action")
        self.draw_btn = None
        self.pass_btn = None
        self._stack.set_transition_type(Gtk.StackTransitionType.NONE)
        self._stack.set_visible_child_name("status")

    def render(
        self,
        *,
        is_thinking: bool,
        is_your_turn: bool,
        waiting_name: str,
        rules: dict[str, Any],
        pending_draw: int,
        pending_skips: int,
        has_drawn: bool,
        has_playable: bool,
        waiting_is_computer: bool = False,
        reduce_animations: bool = False,
    ):
        self._stack.set_transition_type(
            Gtk.StackTransitionType.NONE
            if reduce_animations
            else Gtk.StackTransitionType.CROSSFADE
        )

        if is_thinking or not is_your_turn:
            self.draw_btn = None
            self.pass_btn = None
            self._last_actions_key = None
            self._apply_status_pill(
                is_thinking=is_thinking,
                waiting_name=waiting_name,
                waiting_is_computer=waiting_is_computer,
                reduce_animations=reduce_animations,
            )
            self._stack.set_visible_child_name("status")
            return

        self._last_status_key = None
        self._set_spinner_running(False)
        self._thinking_dots.set_visible(False)
        self._waiting_static_dot.set_visible(False)

        draw_until_playable = bool(rules.get("draw_until_playable", False))
        allow_pass = bool(rules.get("allow_pass", False))
        draw_card_queuing = bool(rules.get("draw_card_queuing", False))
        skip_multiple_turns = bool(rules.get("skip_multiple_turns", False))

        actions_key = (
            pending_draw,
            pending_skips,
            draw_until_playable,
            allow_pass,
            draw_card_queuing,
            skip_multiple_turns,
            has_drawn,
            has_playable,
        )
        if self._last_actions_key != actions_key:
            self._last_actions_key = actions_key
            self._update_draw_button(
                pending_draw=pending_draw,
                pending_skips=pending_skips,
                draw_until_playable=draw_until_playable,
                has_drawn=has_drawn,
                has_playable=has_playable,
            )
            self._update_pass_button(
                pending_draw=pending_draw,
                pending_skips=pending_skips,
                allow_pass=allow_pass,
                draw_card_queuing=draw_card_queuing,
                skip_multiple_turns=skip_multiple_turns,
            )

        self.draw_btn = self._draw_btn
        self.pass_btn = self._pass_btn if self._pass_btn.get_visible() else None
        self._stack.set_visible_child_name("actions")

    def _update_draw_button(
        self,
        *,
        pending_draw: int,
        pending_skips: int,
        draw_until_playable: bool,
        has_drawn: bool,
        has_playable: bool,
    ):
        self._draw_btn.remove_css_class("suggested-action")
        self._draw_btn.remove_css_class("destructive-action")
        if pending_draw > 0:
            draw_label = _n(
                "Draw {count} card",
                "Draw {count} cards",
                pending_draw,
            ).format(count=pending_draw)
            self._draw_btn.set_label(draw_label)
            self._draw_btn.add_css_class("destructive-action")
            self._draw_btn.set_sensitive(True)
            self._draw_btn.set_tooltip_text(None)
        elif pending_skips > 0:
            self._draw_btn.set_label(_("Draw a card"))
            self._draw_btn.set_sensitive(False)
            self._draw_btn.set_tooltip_text(
                _("You must play a skip card or pass to accept the skip.")
            )
        else:
            self._draw_btn.set_label(_("Draw a card"))
            self._draw_btn.add_css_class("suggested-action")
            if draw_until_playable and has_playable:
                self._draw_btn.set_sensitive(False)
                self._draw_btn.set_tooltip_text(_("You already have a playable card."))
            elif not draw_until_playable and has_drawn:
                self._draw_btn.set_sensitive(False)
                self._draw_btn.set_tooltip_text(_("You can only draw one card per turn."))
            else:
                self._draw_btn.set_sensitive(True)
                self._draw_btn.set_tooltip_text(None)

    def _update_pass_button(
        self,
        *,
        pending_draw: int,
        pending_skips: int,
        allow_pass: bool,
        draw_card_queuing: bool,
        skip_multiple_turns: bool,
    ):
        self._pass_btn.remove_css_class("destructive-action")
        if pending_skips > 0:
            if skip_multiple_turns and pending_skips > 1:
                skip_label = _n(
                    "Accept skip ({count} turn)",
                    "Accept skip ({count} turns)",
                    pending_skips,
                ).format(count=pending_skips)
            else:
                skip_label = _("Accept skip")
            self._pass_btn.set_label(skip_label)
            self._pass_btn.add_css_class("destructive-action")
            self._pass_btn.set_sensitive(True)
            self._pass_btn.set_tooltip_text(None)
            self._pass_btn.set_visible(True)
        elif allow_pass:
            self._pass_btn.set_label(_("Pass"))
            if pending_draw > 0:
                self._pass_btn.set_sensitive(False)
                if draw_card_queuing:
                    self._pass_btn.set_tooltip_text(
                        _n(
                            "You must play a draw card or draw {count} card.",
                            "You must play a draw card or draw {count} cards.",
                            pending_draw,
                        ).format(count=pending_draw)
                    )
                else:
                    self._pass_btn.set_tooltip_text(
                        _n(
                            "You must draw {count} card.",
                            "You must draw {count} cards.",
                            pending_draw,
                        ).format(count=pending_draw)
                    )
            else:
                self._pass_btn.set_sensitive(True)
                self._pass_btn.set_tooltip_text(None)
            self._pass_btn.set_visible(True)
        else:
            self._pass_btn.set_visible(False)

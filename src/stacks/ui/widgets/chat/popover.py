from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, GLib, Gtk, Pango
from ....i18n import _
from ...size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)
from .panel import ChatPanel, create_chat_message_row, create_system_message_row

_CHAT_POPOVER_SIZES: dict[str, tuple[int, int]] = {
    SIZE_TIER_NORMAL: (340, 380),
    SIZE_TIER_MEDIUM: (325, 360),
    SIZE_TIER_COMPACT: (305, 330),
}

__all__ = [
    "ChatPanel",
    "ChatPopover",
    "ChatNotificationCard",
    "create_chat_message_row",
    "create_system_message_row",
]


class ChatPopover(Gtk.Popover):
    def __init__(self):
        super().__init__()
        self.set_has_arrow(True)
        self.set_autohide(True)
        self.add_css_class("chat-popover")

        self.player_name = ""
        self.room_name = ""
        self._size_tier = SIZE_TIER_NORMAL

        self._container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._container.set_size_request(*_CHAT_POPOVER_SIZES[SIZE_TIER_NORMAL])
        container = self._container

        header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        header.add_css_class("chat-popover-header")

        icon = Gtk.Image.new_from_icon_name("chat-message-new-symbolic")
        icon.set_pixel_size(16)
        icon.add_css_class("dim-label")
        header.append(icon)

        title = Gtk.Label(label=_("Chat"))
        title.add_css_class("heading")
        title.set_halign(Gtk.Align.START)
        title.set_hexpand(True)
        header.append(title)

        self.room_pill = Gtk.Label(label="")
        self.room_pill.add_css_class("lobby-count-pill")
        self.room_pill.set_visible(False)
        header.append(self.room_pill)
        container.append(header)

        container.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        self.panel = ChatPanel(max_width_chars=28)
        self.chat_entry = self.panel.chat_entry
        container.append(self.panel)

        self.set_child(container)

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        self._container.set_size_request(*_CHAT_POPOVER_SIZES[normalized])

    def reset(
        self,
        room_name: str,
        player_name: str,
        on_send: Optional[Callable[[str], None]] = None,
    ):
        self.room_name = room_name
        self.player_name = player_name.lower()
        self.room_pill.set_label(f"#{room_name}" if room_name else "")
        self.room_pill.set_visible(bool(room_name))
        self.panel.set_on_send(on_send)
        self.panel.clear()

    def set_connected(self, connected: bool):
        self.panel.set_connected(connected)

    def append_chat_message(self, sender: str, text: str, timestamp: Optional[str] = None):
        is_own = sender.lower() == self.player_name
        self.panel.append_chat_message(
            sender=sender,
            text=text,
            is_own=is_own,
            timestamp=timestamp,
        )

    def append_system_message(self, message: str, is_error: bool = False):
        self.panel.append_system_message(message=message, is_error=is_error)

    def scroll_to_bottom(self) -> bool:
        return self.panel.scroll_to_bottom()


class ChatNotificationCard(Gtk.Revealer):
    def __init__(self, on_activate: Optional[Callable[[], None]] = None):
        super().__init__()
        self._on_activate = on_activate
        self._hide_timer_id: Optional[int] = None

        self.set_transition_type(Gtk.RevealerTransitionType.SLIDE_DOWN)
        self.set_transition_duration(220)
        self.set_reveal_child(False)
        self.set_visible(False)
        self.set_halign(Gtk.Align.END)
        self.set_valign(Gtk.Align.START)
        self.set_margin_top(10)
        self.set_margin_end(14)
        self.connect("notify::child-revealed", self._on_child_revealed_changed)

        self.card_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
        self.card_box.add_css_class("chat-preview-card")

        self.prefix_slot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        self.prefix_slot.set_valign(Gtk.Align.CENTER)
        self.card_box.append(self.prefix_slot)

        text_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        text_box.set_hexpand(True)
        text_box.set_valign(Gtk.Align.CENTER)

        self.title_label = Gtk.Label(label="", xalign=0)
        self.title_label.add_css_class("caption-heading")
        self.title_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.title_label.set_max_width_chars(28)
        text_box.append(self.title_label)

        self.body_label = Gtk.Label(label="", xalign=0)
        self.body_label.add_css_class("caption")
        self.body_label.set_wrap(True)
        self.body_label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
        self.body_label.set_lines(2)
        self.body_label.set_ellipsize(Pango.EllipsizeMode.END)
        self.body_label.set_max_width_chars(32)
        text_box.append(self.body_label)

        self.card_box.append(text_box)

        close_btn = Gtk.Button(icon_name="window-close-symbolic")
        close_btn.add_css_class("flat")
        close_btn.add_css_class("circular")
        close_btn.set_valign(Gtk.Align.START)
        close_btn.set_tooltip_text(_("Dismiss"))
        close_btn.connect("clicked", lambda _b: self.dismiss())
        self.card_box.append(close_btn)

        click_gesture = Gtk.GestureClick.new()
        click_gesture.connect("released", self._on_card_clicked)
        text_box.add_controller(click_gesture)

        prefix_click = Gtk.GestureClick.new()
        prefix_click.connect("released", self._on_card_clicked)
        self.prefix_slot.add_controller(prefix_click)

        self.set_child(self.card_box)

    def show_message(
        self,
        title: str,
        body: str,
        sender: Optional[str] = None,
        is_error: bool = False,
        duration_ms: int = 4500,
    ):
        if self._hide_timer_id is not None:
            GLib.source_remove(self._hide_timer_id)
            self._hide_timer_id = None

        self.card_box.remove_css_class("chat-preview-error")
        if is_error:
            self.card_box.add_css_class("chat-preview-error")

        child = self.prefix_slot.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.prefix_slot.remove(child)
            child = next_child

        if sender:
            self.prefix_slot.append(Adw.Avatar.new(30, sender, True))
        else:
            badge = Gtk.Box()
            badge.set_halign(Gtk.Align.CENTER)
            badge.set_valign(Gtk.Align.CENTER)
            badge.set_hexpand(False)
            badge.set_vexpand(False)
            badge.add_css_class("chat-preview-icon-badge")
            if is_error:
                badge.add_css_class("chat-preview-icon-error")
            icon_name = "dialog-error-symbolic" if is_error else "dialog-information-symbolic"
            icon = Gtk.Image.new_from_icon_name(icon_name)
            icon.set_pixel_size(16)
            icon.set_halign(Gtk.Align.CENTER)
            icon.set_valign(Gtk.Align.CENTER)
            icon.set_hexpand(True)
            icon.set_vexpand(True)
            badge.append(icon)
            self.prefix_slot.append(badge)

        self.title_label.set_label(title)
        self.body_label.set_label(body)

        self.set_visible(True)
        self.set_reveal_child(True)
        self._hide_timer_id = GLib.timeout_add(duration_ms, self._on_timeout)

    def dismiss(self):
        if self._hide_timer_id is not None:
            GLib.source_remove(self._hide_timer_id)
            self._hide_timer_id = None
        self.set_reveal_child(False)
        if not self.get_child_revealed():
            self.set_visible(False)

    def _on_timeout(self) -> bool:
        self._hide_timer_id = None
        self.set_reveal_child(False)
        return False

    def _on_child_revealed_changed(self, _revealer, _param):
        if not self.get_reveal_child() and not self.get_child_revealed():
            self.set_visible(False)

    def _on_card_clicked(self, _gesture, _n_press, _x, _y):
        self.dismiss()
        if self._on_activate is not None:
            self._on_activate()

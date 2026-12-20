from datetime import datetime
from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, GLib, Gtk, Pango
from ....i18n import _
from ....multiplayer.client import MAX_CHAT_MESSAGE_LENGTH

_CHAR_COUNTER_SHOW_THRESHOLD = 200
_MAX_CHAT_MESSAGES = 200


def create_chat_message_row(
    sender: str,
    text: str,
    is_own: bool,
    timestamp: Optional[str] = None,
    max_width_chars: int = 44,
) -> Gtk.Box:
    shown_time = timestamp or datetime.now().strftime("%H:%M")

    row_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
    row_box.set_halign(Gtk.Align.END if is_own else Gtk.Align.START)

    if not is_own:
        avatar = Adw.Avatar.new(26, sender, True)
        avatar.set_valign(Gtk.Align.END)
        row_box.append(avatar)

    bubble = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
    bubble.add_css_class("chat-bubble")
    bubble.add_css_class("chat-bubble-own" if is_own else "chat-bubble-other")

    if not is_own:
        sender_label = Gtk.Label(label=sender, xalign=0)
        sender_label.add_css_class("caption-heading")
        bubble.append(sender_label)

    msg_label = Gtk.Label(label=text, xalign=0)
    msg_label.set_wrap(True)
    msg_label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    msg_label.set_max_width_chars(max_width_chars)
    msg_label.set_selectable(True)
    bubble.append(msg_label)

    time_label = Gtk.Label(label=shown_time, xalign=1)
    time_label.add_css_class("numeric")
    time_label.add_css_class("chat-time-own" if is_own else "chat-time-other")
    bubble.append(time_label)

    row_box.append(bubble)
    return row_box


def create_system_message_row(message: str, is_error: bool = False) -> Gtk.Box:
    pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    pill.set_halign(Gtk.Align.CENTER)
    pill.add_css_class("chat-system-msg")
    if is_error:
        pill.add_css_class("chat-system-error")

    icon_name = "dialog-error-symbolic" if is_error else "dialog-information-symbolic"
    icon = Gtk.Image.new_from_icon_name(icon_name)
    icon.set_pixel_size(14)
    pill.append(icon)

    label = Gtk.Label(label=message)
    label.set_wrap(True)
    label.set_wrap_mode(Pango.WrapMode.WORD_CHAR)
    label.set_justify(Gtk.Justification.CENTER)
    label.set_max_width_chars(34)
    pill.append(label)

    return pill


class ChatPanel(Gtk.Box):
    """Reusable scrollable chat feed + message input bar."""

    def __init__(
        self,
        max_width_chars: int = 44,
        on_send: Optional[Callable[[str], None]] = None,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_hexpand(True)
        self.set_vexpand(True)

        self._max_width_chars = max_width_chars
        self._on_send = on_send
        self._connected = False
        self._pending_scroll_to_bottom = True
        self._programmatic_scroll = False
        self._scroll_idle_id: Optional[int] = None
        self._message_count = 0

        self.chat_scroll = Gtk.ScrolledWindow()
        self.chat_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.chat_scroll.set_hexpand(True)
        self.chat_scroll.set_vexpand(True)

        self._vadjustment = self.chat_scroll.get_vadjustment()
        self._vadjustment.connect("notify::upper", self._on_vadjustment_bounds_changed)
        self._vadjustment.connect("notify::page-size", self._on_vadjustment_bounds_changed)
        self._vadjustment.connect("notify::value", self._on_vadjustment_value_changed)
        self.chat_scroll.connect("map", self._on_chat_scroll_mapped)
        self.chat_scroll.connect("unmap", self._on_chat_scroll_unmapped)

        self.messages_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        self.messages_box.add_css_class("lobby-chat-messages")
        self.messages_box.set_valign(Gtk.Align.END)
        self.chat_scroll.set_child(self.messages_box)
        self.append(self.chat_scroll)

        self.append(Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL))

        input_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        input_box.add_css_class("lobby-chat-input")

        self.chat_entry = Gtk.Entry()
        self.chat_entry.set_placeholder_text(_("Write a message..."))
        self.chat_entry.set_max_length(MAX_CHAT_MESSAGE_LENGTH)
        self.chat_entry.set_hexpand(True)
        self.chat_entry.connect("activate", self._on_send_triggered)
        self.chat_entry.connect("changed", self._on_entry_changed)
        input_box.append(self.chat_entry)

        self.char_counter = Gtk.Label(label="")
        self.char_counter.set_valign(Gtk.Align.CENTER)
        self.char_counter.add_css_class("chat-char-counter")
        self.char_counter.add_css_class("numeric")
        self.char_counter.add_css_class("dim-label")
        self.char_counter.set_visible(False)
        input_box.append(self.char_counter)

        self.send_btn = Gtk.Button(icon_name="mail-send-symbolic")
        self.send_btn.set_tooltip_text(_("Send"))
        self.send_btn.add_css_class("suggested-action")
        self.send_btn.add_css_class("circular")
        self.send_btn.set_sensitive(False)
        self.send_btn.connect("clicked", self._on_send_triggered)
        input_box.append(self.send_btn)
        self.append(input_box)

    def set_on_send(self, on_send: Optional[Callable[[str], None]]):
        self._on_send = on_send

    def set_connected(self, connected: bool):
        self._connected = connected
        self.send_btn.set_sensitive(connected)

    def clear(self):
        if self._scroll_idle_id is not None:
            GLib.source_remove(self._scroll_idle_id)
            self._scroll_idle_id = None
        self._pending_scroll_to_bottom = True
        self._message_count = 0
        self.chat_entry.set_text("")
        child = self.messages_box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.messages_box.remove(child)
            child = next_child

    def _append_row(self, row: Gtk.Widget):
        self.messages_box.append(row)
        self._message_count += 1
        while self._message_count > _MAX_CHAT_MESSAGES:
            first = self.messages_box.get_first_child()
            if first is None:
                self._message_count = 0
                break
            self.messages_box.remove(first)
            self._message_count -= 1
        self._request_scroll_to_bottom()

    def append_chat_message(
        self,
        sender: str,
        text: str,
        is_own: bool,
        timestamp: Optional[str] = None,
    ):
        row = create_chat_message_row(
            sender=sender,
            text=text,
            is_own=is_own,
            timestamp=timestamp,
            max_width_chars=self._max_width_chars,
        )
        self._append_row(row)

    def append_system_message(self, message: str, is_error: bool = False):
        row = create_system_message_row(message=message, is_error=is_error)
        self._append_row(row)

    def _request_scroll_to_bottom(self):
        self._pending_scroll_to_bottom = True
        self._schedule_scroll_to_bottom()

    def _schedule_scroll_to_bottom(self):
        if self._scroll_idle_id is not None:
            return
        self._scroll_idle_id = GLib.idle_add(self._run_deferred_scroll)

    def _run_deferred_scroll(self) -> bool:
        self._scroll_idle_id = None
        if not self._pending_scroll_to_bottom or not self.chat_scroll.get_mapped():
            return False
        self._scroll_to_bottom_now()
        return False

    def _scroll_to_bottom_now(self):
        adj = self._vadjustment
        target = max(adj.get_lower(), adj.get_upper() - adj.get_page_size())
        if abs(adj.get_value() - target) < 0.5:
            return
        self._programmatic_scroll = True
        try:
            adj.set_value(target)
        finally:
            self._programmatic_scroll = False

    def _on_vadjustment_bounds_changed(self, _adj: Gtk.Adjustment, _param):
        if self._pending_scroll_to_bottom:
            self._schedule_scroll_to_bottom()

    def _on_vadjustment_value_changed(self, adj: Gtk.Adjustment, _param):
        if self._programmatic_scroll:
            return
        max_value = max(adj.get_lower(), adj.get_upper() - adj.get_page_size())
        self._pending_scroll_to_bottom = adj.get_value() >= max_value - 2.0

    def _on_chat_scroll_mapped(self, _widget: Gtk.Widget):
        if self._pending_scroll_to_bottom:
            self._schedule_scroll_to_bottom()

    def _on_chat_scroll_unmapped(self, _widget: Gtk.Widget):
        if self._scroll_idle_id is not None:
            GLib.source_remove(self._scroll_idle_id)
            self._scroll_idle_id = None

    def scroll_to_bottom(self) -> bool:
        self._request_scroll_to_bottom()
        return False

    def _on_entry_changed(self, entry: Gtk.Entry):
        length = len(entry.get_text())
        if length >= _CHAR_COUNTER_SHOW_THRESHOLD:
            self.char_counter.set_label(f"{length}/{MAX_CHAT_MESSAGE_LENGTH}")
            self.char_counter.set_visible(True)
            if length >= MAX_CHAT_MESSAGE_LENGTH:
                self.char_counter.add_css_class("chat-char-counter-limit")
                self.char_counter.remove_css_class("dim-label")
            else:
                self.char_counter.remove_css_class("chat-char-counter-limit")
                self.char_counter.add_css_class("dim-label")
        else:
            self.char_counter.set_visible(False)
            self.char_counter.remove_css_class("chat-char-counter-limit")
            self.char_counter.add_css_class("dim-label")

    def _on_send_triggered(self, _widget):
        if not self._connected or self._on_send is None:
            return
        text = self.chat_entry.get_text().strip()
        if not text or len(text) > MAX_CHAT_MESSAGE_LENGTH:
            return
        self.chat_entry.set_text("")
        self._on_send(text)

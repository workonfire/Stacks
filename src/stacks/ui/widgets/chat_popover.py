from datetime import datetime
from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GLib, Pango
from ...i18n import _
from ...multiplayer.client import MAX_CHAT_MESSAGE_LENGTH

_CHAR_COUNTER_SHOW_THRESHOLD = 200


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
        self._pending_scroll_to_bottom = True
        self.chat_entry.set_text("")
        child = self.messages_box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            self.messages_box.remove(child)
            child = next_child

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
        self.messages_box.append(row)
        self._request_scroll_to_bottom()

    def append_system_message(self, message: str, is_error: bool = False):
        row = create_system_message_row(message=message, is_error=is_error)
        self.messages_box.append(row)
        self._request_scroll_to_bottom()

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
            # Defer until after GtkViewport::size_allocate finishes so the
            # viewport actually re-allocates its child at the new scroll offset.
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


class ChatPopover(Gtk.Popover):
    def __init__(self):
        super().__init__()
        self.set_has_arrow(True)
        self.set_autohide(True)
        self.add_css_class("chat-popover")

        self.player_name = ""
        self.room_name = ""

        container = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        container.set_size_request(340, 380)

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
            avatar = Adw.Avatar.new(30, sender, True)
            self.prefix_slot.append(avatar)
        else:
            badge = Gtk.Box()
            badge.set_halign(Gtk.Align.CENTER)
            badge.set_valign(Gtk.Align.CENTER)
            badge.add_css_class("chat-preview-icon-badge")
            if is_error:
                badge.add_css_class("chat-preview-icon-error")
            icon_name = "dialog-error-symbolic" if is_error else "dialog-information-symbolic"
            icon = Gtk.Image.new_from_icon_name(icon_name)
            icon.set_pixel_size(16)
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

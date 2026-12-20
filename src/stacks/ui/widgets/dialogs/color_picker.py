from typing import Callable, Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")

from gi.repository import Adw, Gdk, Gtk
from stackslib.enums import CardColor
from ....game.cards import format_color_symbol
from ....i18n import _

COLOR_CHOICES = (
    (CardColor.BLUE, "blue", lambda: _("Blue")),
    (CardColor.RED, "red", lambda: _("Red")),
    (CardColor.GREEN, "green", lambda: _("Green")),
    (CardColor.YELLOW, "yellow", lambda: _("Yellow")),
)

COLOR_KEY_MAP = {
    Gdk.KEY_1: CardColor.BLUE,
    Gdk.KEY_KP_1: CardColor.BLUE,
    Gdk.KEY_b: CardColor.BLUE,
    Gdk.KEY_B: CardColor.BLUE,
    Gdk.KEY_2: CardColor.RED,
    Gdk.KEY_KP_2: CardColor.RED,
    Gdk.KEY_r: CardColor.RED,
    Gdk.KEY_R: CardColor.RED,
    Gdk.KEY_3: CardColor.GREEN,
    Gdk.KEY_KP_3: CardColor.GREEN,
    Gdk.KEY_g: CardColor.GREEN,
    Gdk.KEY_G: CardColor.GREEN,
    Gdk.KEY_4: CardColor.YELLOW,
    Gdk.KEY_KP_4: CardColor.YELLOW,
    Gdk.KEY_y: CardColor.YELLOW,
    Gdk.KEY_Y: CardColor.YELLOW,
}


def show_color_picker_dialog(
    parent: Optional[Gtk.Window],
    on_color_selected: Callable[[CardColor], None],
    on_cancelled: Optional[Callable[[], None]] = None,
    colorblind_mode: bool = False,
    reduce_animations: bool = False,
) -> Adw.Dialog:
    dialog = Adw.Dialog()
    dialog.set_title(_("Choose color"))
    dialog.set_content_width(400)
    dialog.set_follows_content_size(True)
    if colorblind_mode:
        dialog.add_css_class("colorblind-mode")
    if reduce_animations:
        dialog.add_css_class("reduced-motion")

    header_bar = Adw.HeaderBar()

    content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    content_box.set_margin_top(8)
    content_box.set_margin_bottom(24)
    content_box.set_margin_start(20)
    content_box.set_margin_end(20)

    body_label = Gtk.Label(label=_("You played a wildcard. Which color do you choose?"))
    body_label.add_css_class("dim-label")
    body_label.set_wrap(True)
    body_label.set_justify(Gtk.Justification.CENTER)
    body_label.set_halign(Gtk.Align.CENTER)
    content_box.append(body_label)

    grid = Gtk.Grid()
    grid.set_row_spacing(10)
    grid.set_column_spacing(10)
    grid.set_row_homogeneous(True)
    grid.set_column_homogeneous(True)
    grid.add_css_class("color-picker-grid")

    handled = False
    button_handlers: list[tuple[Gtk.Button, int]] = []
    key_controller = Gtk.EventControllerKey()
    key_handler_id: Optional[int] = None
    closed_handler_id: Optional[int] = None

    def choose_color(color: CardColor, source_widget: Optional[Gtk.Widget]):
        nonlocal handled
        if handled:
            return
        handled = True
        dlg = (
            source_widget
            if isinstance(source_widget, Adw.Dialog)
            else (source_widget.get_ancestor(Adw.Dialog) if source_widget is not None else None)
        )
        if isinstance(dlg, Adw.Dialog):
            dlg.force_close()
        on_color_selected(color)

    def _on_closed(closed_dialog: Adw.Dialog):
        nonlocal handled, key_handler_id, closed_handler_id
        for btn, handler_id in button_handlers:
            btn.disconnect(handler_id)
        button_handlers.clear()
        if key_handler_id is not None:
            key_controller.disconnect(key_handler_id)
            key_handler_id = None
        closed_dialog.remove_controller(key_controller)
        if closed_handler_id is not None:
            closed_dialog.disconnect(closed_handler_id)
            closed_handler_id = None
        closed_dialog.set_child(None)
        if handled:
            return
        handled = True
        if on_cancelled is not None:
            on_cancelled()

    closed_handler_id = dialog.connect("closed", _on_closed)

    for idx, (card_color, css_key, label_fn) in enumerate(COLOR_CHOICES):
        btn = Gtk.Button()
        btn.add_css_class("color-picker-btn")
        btn.add_css_class(f"color-choice-{css_key}")

        content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        content.set_halign(Gtk.Align.CENTER)
        content.set_valign(Gtk.Align.CENTER)

        dot = Gtk.Box()
        dot.set_valign(Gtk.Align.CENTER)
        dot.add_css_class("color-picker-dot")
        dot.add_css_class(f"color-dot-{css_key}")
        content.append(dot)

        text = label_fn()
        if colorblind_mode:
            symbol = format_color_symbol(card_color)
            if symbol:
                text = f"{symbol} {text}"
        label = Gtk.Label(label=text)
        label.set_valign(Gtk.Align.CENTER)
        content.append(label)

        btn.set_child(content)
        button_handlers.append(
            (btn, btn.connect("clicked", lambda b, c=card_color: choose_color(c, b)))
        )
        grid.attach(btn, idx % 2, idx // 2, 1, 1)

    content_box.append(grid)

    toolbar_view = Adw.ToolbarView()
    toolbar_view.add_top_bar(header_bar)
    toolbar_view.set_content(content_box)
    dialog.set_child(toolbar_view)

    def _on_key_pressed(
        _ctrl: Gtk.EventControllerKey,
        keyval: int,
        _keycode: int,
        state: Gdk.ModifierType,
    ) -> bool:
        disallowed = (
            Gdk.ModifierType.CONTROL_MASK
            | Gdk.ModifierType.ALT_MASK
            | Gdk.ModifierType.SUPER_MASK
            | Gdk.ModifierType.META_MASK
        )
        if state & disallowed:
            return False
        chosen = COLOR_KEY_MAP.get(keyval)
        if chosen is None:
            return False
        choose_color(chosen, _ctrl.get_widget())
        return True

    key_controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    key_handler_id = key_controller.connect("key-pressed", _on_key_pressed)
    dialog.add_controller(key_controller)

    dialog.present(parent)
    return dialog

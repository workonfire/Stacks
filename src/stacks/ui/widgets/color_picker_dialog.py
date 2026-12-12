from typing import Callable, Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")

from gi.repository import Adw, Gdk, Gtk
from stackslib.enums import CardColor
from ...game.cards import format_color_symbol
from ...i18n import _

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
    allow_cancel: bool,
    on_color_selected: Callable[[CardColor], None],
    on_cancelled: Optional[Callable[[], None]] = None,
    colorblind_mode: bool = False,
) -> Adw.MessageDialog:
    dialog = Adw.MessageDialog()
    if colorblind_mode:
        dialog.add_css_class("colorblind-mode")
    dialog.set_heading(_("Choose color"))
    dialog.set_body(_("You played a wildcard. Which color do you choose?"))

    grid = Gtk.Grid()
    grid.set_row_spacing(8)
    grid.set_column_spacing(8)
    grid.set_row_homogeneous(True)
    grid.set_column_homogeneous(True)
    grid.add_css_class("color-picker-grid")

    handled = False

    def choose_color(color: CardColor):
        nonlocal handled
        if handled:
            return
        handled = True
        dialog.destroy()
        on_color_selected(color)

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
        btn.connect("clicked", lambda _b, c=card_color: choose_color(c))
        grid.attach(btn, idx % 2, idx // 2, 1, 1)

    dialog.set_extra_child(grid)

    if allow_cancel:
        dialog.add_response("cancel", _("Cancel"))
        dialog.set_close_response("cancel")

        def _on_response(_dlg, _resp: str):
            nonlocal handled
            if handled:
                return
            handled = True
            if on_cancelled is not None:
                on_cancelled()

        dialog.connect("response", _on_response)
    else:
        dialog.connect("close-request", lambda _dlg: True)

    if parent is not None:
        dialog.set_transient_for(parent)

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
        choose_color(chosen)
        return True

    key_controller = Gtk.EventControllerKey()
    key_controller.connect("key-pressed", _on_key_pressed)
    dialog.add_controller(key_controller)

    dialog.present()
    return dialog

from typing import Callable, Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
gi.require_version("Gdk", "4.0")

from gi.repository import Adw, Gdk, Gtk
from ....i18n import _
from ....multiplayer.client import build_server_uri
from ....settings import (
    MultiplayerConnectSettings,
    load_multiplayer_settings,
    save_multiplayer_settings,
)


def _attach_spin_row_enter_submit(
    spin_row: Adw.SpinRow,
    on_submit: Callable[[Gtk.Widget], None],
) -> None:
    def _on_key_pressed(
        ctrl: Gtk.EventControllerKey,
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
        if keyval in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            widget = ctrl.get_widget()
            if isinstance(widget, Adw.SpinRow):
                widget.update()
                on_submit(widget)
            return True
        return False

    key_controller = Gtk.EventControllerKey()
    key_controller.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    key_controller.connect("key-pressed", _on_key_pressed)
    spin_row.add_controller(key_controller)


def show_error_dialog(parent: Optional[Gtk.Window], message: str) -> bool:
    dialog = Adw.AlertDialog()
    dialog.set_heading(_("Error"))
    dialog.set_body(message)
    dialog.add_response("ok", _("OK"))
    dialog.set_default_response("ok")
    dialog.set_close_response("ok")
    dialog.present(parent)
    return False


def show_confirm_dialog(
    parent: Optional[Gtk.Window],
    heading: str,
    body: str,
    confirm_label: str,
    on_confirm: Callable[[], None],
    destructive: bool = True,
):
    dialog = Adw.AlertDialog()
    dialog.set_heading(heading)
    dialog.set_body(body)
    dialog.add_response("cancel", _("Cancel"))
    dialog.add_response("confirm", confirm_label)
    dialog.set_default_response("cancel")
    dialog.set_close_response("cancel")
    if destructive:
        dialog.set_response_appearance("confirm", Adw.ResponseAppearance.DESTRUCTIVE)
    else:
        dialog.set_response_appearance("confirm", Adw.ResponseAppearance.SUGGESTED)

    def _on_response(_dlg, response: str):
        if response == "confirm":
            on_confirm()

    dialog.connect("response", _on_response)
    dialog.present(parent)


def show_multiplayer_connect_dialog(
    parent: Gtk.Window,
    on_connect: Callable[[str, str, str], None],
    on_error: Callable[[str], None],
) -> Adw.AlertDialog:
    saved = load_multiplayer_settings()

    dialog = Adw.AlertDialog()
    dialog.set_heading(_("Connect to Multiplayer"))
    dialog.set_body(_("Enter the multiplayer server and room details."))

    prefs_group = Adw.PreferencesGroup()
    prefs_group.set_margin_top(12)

    server_entry = Adw.EntryRow()
    server_entry.set_title(_("Server address"))
    server_entry.set_text(saved.server_address)
    prefs_group.add(server_entry)

    port_spin = Adw.SpinRow()
    port_spin.set_title(_("Port"))
    port_spin.set_adjustment(
        Gtk.Adjustment(
            value=saved.server_port,
            lower=1,
            upper=65535,
            step_increment=1,
            page_increment=100,
        )
    )
    port_spin.set_digits(0)
    port_spin.set_numeric(True)
    prefs_group.add(port_spin)

    name_entry = Adw.EntryRow()
    name_entry.set_title(_("Player name"))
    if saved.player_name:
        name_entry.set_text(saved.player_name)
    prefs_group.add(name_entry)

    room_entry = Adw.EntryRow()
    room_entry.set_title(_("Room name"))
    room_entry.set_text(saved.room_name)
    prefs_group.add(room_entry)

    dialog.set_extra_child(prefs_group)
    dialog.add_response("cancel", _("Cancel"))
    dialog.add_response("connect", _("Connect"))
    dialog.set_default_response("connect")
    dialog.set_close_response("cancel")
    dialog.set_response_appearance("connect", Adw.ResponseAppearance.SUGGESTED)

    def _submit(widget: Gtk.Widget, *_args):
        dlg = widget.get_ancestor(Adw.AlertDialog)
        if not isinstance(dlg, Adw.AlertDialog):
            return
        default_btn = dlg.get_default_widget()
        if isinstance(default_btn, Gtk.Button):
            default_btn.emit("clicked")
        else:
            dlg.emit("response", "connect")
            dlg.force_close()

    for entry in (server_entry, name_entry, room_entry):
        entry.connect("entry-activated", _submit)
    _attach_spin_row_enter_submit(port_spin, _submit)

    response_handler_id: Optional[int] = None

    def _on_response(dlg: Adw.AlertDialog, response: str):
        nonlocal response_handler_id
        if response_handler_id is not None:
            dlg.disconnect(response_handler_id)
            response_handler_id = None
        try:
            if response != "connect":
                return
            port_spin.update()
            server_address = server_entry.get_text().strip()
            server_port = int(port_spin.get_value())
            raw_player_name = name_entry.get_text().strip()
            player_name = raw_player_name.lower()
            room_name = room_entry.get_text().strip() or "main"

            if not server_address:
                on_error(_("Server address is required."))
                return
            if not player_name:
                on_error(_("Player name is required."))
                return

            save_multiplayer_settings(
                MultiplayerConnectSettings(
                    server_address=server_address,
                    server_port=server_port,
                    player_name=raw_player_name,
                    room_name=room_name,
                )
            )

            server_uri = build_server_uri(server_address, server_port)
            on_connect(server_uri, player_name, room_name)
        finally:
            dlg.set_extra_child(None)

    response_handler_id = dialog.connect("response", _on_response)
    dialog.present(parent)
    return dialog

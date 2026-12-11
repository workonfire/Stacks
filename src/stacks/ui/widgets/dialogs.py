from typing import Callable, Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk
from ...i18n import _
from ...multiplayer.client import build_server_uri


def show_error_dialog(parent: Optional[Gtk.Window], message: str) -> bool:
    dialog = Adw.MessageDialog()
    dialog.set_heading(_("Error"))
    dialog.set_body(message)
    dialog.add_response("ok", _("OK"))
    if parent is not None:
        dialog.set_transient_for(parent)
    dialog.present()
    return False


def show_confirm_dialog(
    parent: Optional[Gtk.Window],
    heading: str,
    body: str,
    confirm_label: str,
    on_confirm: Callable[[], None],
    destructive: bool = True,
):
    dialog = Adw.MessageDialog()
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
    if parent is not None:
        dialog.set_transient_for(parent)

    def _on_response(_dlg, response: str):
        if response == "confirm":
            on_confirm()

    dialog.connect("response", _on_response)
    dialog.present()


def show_multiplayer_connect_dialog(
    parent: Gtk.Window,
    on_connect: Callable[[str, str, str], None],
    on_error: Callable[[str], None],
):
    dialog = Adw.MessageDialog()
    dialog.set_heading(_("Connect to Multiplayer"))
    dialog.set_body(_("Enter the multiplayer server and room details."))

    prefs_group = Adw.PreferencesGroup()
    prefs_group.set_margin_top(12)

    server_entry = Adw.EntryRow()
    server_entry.set_title(_("Server address"))
    server_entry.set_text("127.0.0.1")
    prefs_group.add(server_entry)

    port_spin = Adw.SpinRow()
    port_spin.set_title(_("Port"))
    port_spin.set_adjustment(
        Gtk.Adjustment(value=8765, lower=1, upper=65535, step_increment=1, page_increment=100)
    )
    port_spin.set_digits(0)
    port_spin.set_numeric(True)
    prefs_group.add(port_spin)

    name_entry = Adw.EntryRow()
    name_entry.set_title(_("Player name"))
    prefs_group.add(name_entry)

    room_entry = Adw.EntryRow()
    room_entry.set_title(_("Room name"))
    room_entry.set_text("main")
    prefs_group.add(room_entry)

    dialog.set_extra_child(prefs_group)
    dialog.add_response("cancel", _("Cancel"))
    dialog.add_response("connect", _("Connect"))
    dialog.set_default_response("connect")
    dialog.set_close_response("cancel")
    dialog.set_response_appearance("connect", Adw.ResponseAppearance.SUGGESTED)
    dialog.set_transient_for(parent)

    def _on_response(_dlg, response: str):
        if response != "connect":
            return
        port_spin.update()
        server_address = server_entry.get_text().strip()
        server_port = int(port_spin.get_value())
        player_name = name_entry.get_text().strip().lower()
        room_name = room_entry.get_text().strip() or "main"

        if not server_address:
            on_error(_("Server address is required."))
            return
        if not player_name:
            on_error(_("Player name is required."))
            return

        server_uri = build_server_uri(server_address, server_port)
        on_connect(server_uri, player_name, room_name)

    dialog.connect("response", _on_response)
    dialog.present()

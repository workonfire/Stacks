#     Copyright (C) 2026 workonfire
#
#     This program is free software: you can redistribute it and/or modify
#     it under the terms of the GNU General Public License as published by
#     the Free Software Foundation, either version 3 of the License, or
#     (at your option) any later version.
#
#     This program is distributed in the hope that it will be useful,
#     but WITHOUT ANY WARRANTY; without even the implied warranty of
#     MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#     GNU General Public License for more details.
#
#     You should have received a copy of the GNU General Public License
#     along with this program.  If not, see <http://www.gnu.org/licenses/>

import os
import sys
import gi
from pathlib import Path

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
gi.require_version('Gdk', '4.0')

from gi.repository import Gtk, Adw, Gdk, Gio, GLib
from .i18n import _
from .ui.main_window import MainWindow

APP_ID = "eu.wzium.Stacks"
ASSETS_DIR = Path(__file__).resolve().parent / "assets"


class StacksApplication(Adw.Application):
    def __init__(self, new_instance: bool = False, **kwargs):
        flags = kwargs.pop("flags", Gio.ApplicationFlags.DEFAULT_FLAGS)
        if new_instance:
            flags |= Gio.ApplicationFlags.NON_UNIQUE
        super().__init__(flags=flags, **kwargs)
        self.win = None
        self._resources_loaded = False
        app_id = os.environ.get("STACKS_APP_ID", APP_ID)
        self.set_application_id(app_id)
        GLib.set_application_name("Stacks")
        GLib.set_prgname(app_id)
        self.add_main_option(
            "new-instance",
            0,
            GLib.OptionFlags.NONE,
            GLib.OptionArg.NONE,
            _("Launch a separate application instance"),
            None,
        )
        self.connect('startup', self.on_startup)
        self.connect('activate', self.on_activate)

    def on_startup(self, _app):
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", self.on_quit_action)
        self.add_action(quit_action)

        self.set_accels_for_action("app.quit", ["<Primary>q"])
        self.set_accels_for_action("win.close", ["<Primary>w"])
        self.set_accels_for_action("win.preferences", ["<Primary>comma"])
        self.set_accels_for_action("win.show-shortcuts", ["<Primary>question"])
        self.set_accels_for_action("win.singleplayer", ["<Primary>1"])
        self.set_accels_for_action("win.multiplayer", ["<Primary>2"])
        self.set_accels_for_action(
            "win.confirm-primary",
            ["<Primary>Return", "<Primary>KP_Enter"],
        )
        self.set_accels_for_action("win.go-back", ["<Alt>Left"])
        self.set_accels_for_action("win.leave", ["<Primary>l"])
        self.set_accels_for_action("win.toggle-chat", ["<Primary>t"])
        self.set_accels_for_action("win.room-rules", ["<Primary>r"])

    def on_quit_action(self, _action, _param):
        if self.win is not None:
            self.win.close()
        else:
            self.quit()

    def on_activate(self, app):
        if not self._resources_loaded:
            self.load_css()
            self.load_icons()
            Gtk.Window.set_default_icon_name(APP_ID)
            self._resources_loaded = True

        if not hasattr(self, 'win') or self.win is None:
            self.win = MainWindow(application=app)
        self.win.present()

    @staticmethod
    def load_icons():
        display = Gdk.Display.get_default()
        icon_theme = Gtk.IconTheme.get_for_display(display)
        icons_path = ASSETS_DIR / "icons"
        icon_theme.add_search_path(str(icons_path))

    @staticmethod
    def load_css():
        css_provider = Gtk.CssProvider()
        try:
            css_path = ASSETS_DIR / "style.css"
            css_provider.load_from_path(str(css_path))
            display = Gdk.Display.get_default()
            Gtk.StyleContext.add_provider_for_display(
                display,
                css_provider,
                Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION
            )
        except Exception as e:
            print(_("An error occurred during CSS loading: {error}").format(error=e))


def main(argv: list[str] | None = None):
    args = sys.argv if argv is None else argv
    new_instance = "--new-instance" in args[1:]
    app = StacksApplication(new_instance=new_instance)
    return app.run(args)


if __name__ == '__main__':
    sys.exit(main())

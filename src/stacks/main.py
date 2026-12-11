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
        self.connect('activate', self.on_activate)

    def on_activate(self, app):
        self.load_css()
        self.load_icons()
        Gtk.Window.set_default_icon_name(APP_ID)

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

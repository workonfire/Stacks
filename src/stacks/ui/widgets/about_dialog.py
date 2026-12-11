import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk
from ... import __version__


def show_about(parent):
    about = Adw.AboutWindow(
        application_name="Stacks",
        application_icon="eu.wzium.Stacks",
        version=__version__,
        developer_name="workonfire",
        developers=["workonfire <kolucki62@gmail.com>"],
        copyright="© 2026 workonfire",
        website="https://github.com/workonfire/Stacks",
        issue_url="https://github.com/workonfire/Stacks/issues",
        license_type=Gtk.License.MIT_X11,
    )
    about.add_legal_section(
        "GTKwinInstaller",
        "© 2026 oliwierwk",
        Gtk.License.APACHE_2_0,
        None,
    )
    about.set_transient_for(parent)
    about.set_modal(True)
    about.present()

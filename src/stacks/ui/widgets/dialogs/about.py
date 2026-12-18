import sys
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk
from .... import __version__


def show_about(parent):
    about = Adw.AboutDialog(
        application_name="Stacks",
        application_icon="eu.wzium.Stacks",
        version=__version__,
        developer_name="workonfire",
        developers=["workonfire <kolucki62@gmail.com>"],
        copyright="© 2026 workonfire",
        website="https://github.com/workonfire/Stacks",
        issue_url="https://github.com/workonfire/Stacks/issues",
        license_type=Gtk.License.GPL_3_0,
    )
    if sys.platform == "win32":
        about.add_legal_section(
            "GTKwinInstaller",
            "© 2026 oliwierwk",
            Gtk.License.APACHE_2_0,
            None,
        )
    about.present(parent)

from gi.repository import Adw, Gtk
from ... import __version__


def show_about(parent):
    about = Adw.AboutWindow(
        application_name="Stacks",
        application_icon="eu.wzium.Stacks",
        version=__version__,
        developer_name="workonfire",
        website="https://github.com/workonfire/Stacks",
        license_type=Gtk.License.MIT_X11,
    )
    about.set_transient_for(parent)
    about.set_modal(True)
    about.present()

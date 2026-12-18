import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk
from ....i18n import _


def _get_shortcut_sections() -> list[tuple[str, list[tuple[str, str]]]]:
    return [
        (
            _("General"),
            [
                (_("Preferences"), "<Control>comma"),
                (_("Keyboard shortcuts"), "<Control>question"),
                (_("Open main menu"), "F10"),
                (_("Close window"), "<Control>w"),
                (_("Quit"), "<Control>q"),
            ],
        ),
        (
            _("Navigation"),
            [
                (_("Singleplayer"), "<Control>1"),
                (_("Multiplayer"), "<Control>2"),
                (_("Start game / Confirm"), "<Control>Return"),
                (_("Go back"), "<Alt>Left"),
                (_("Leave game or lobby"), "<Control>l"),
            ],
        ),
        (
            _("Gameplay"),
            [
                (_("Play card 1–9"), "1...9"),
                (_("Draw a card"), "d"),
                (_("Pass turn"), "p"),
                (_("Choose wildcard color"), "1...4"),
                (_("Toggle move history & card pile"), "h"),
            ],
        ),
        (
            _("Multiplayer"),
            [
                (_("Toggle or focus chat"), "<Control>t"),
                (_("Open room rules"), "<Control>r"),
            ],
        ),
    ]


def show_shortcuts(parent: Gtk.Window):
    sections = _get_shortcut_sections()

    if hasattr(Adw, "ShortcutsDialog"):
        dialog = Adw.ShortcutsDialog()
        for section_title, items in sections:
            section = Adw.ShortcutsSection.new(section_title)
            for title, accelerator in items:
                section.add(Adw.ShortcutsItem.new(title, accelerator))
            dialog.add(section)
        dialog.present(parent)
        return

    window = Gtk.ShortcutsWindow(transient_for=parent, modal=True)
    main_section = Gtk.ShortcutsSection(section_name="shortcuts", visible=True)
    for section_title, items in sections:
        group = Gtk.ShortcutsGroup(title=section_title, visible=True)
        for title, accelerator in items:
            shortcut = Gtk.ShortcutsShortcut(
                title=title,
                accelerator=accelerator,
                visible=True,
            )
            group.append(shortcut)
        main_section.append(group)
    window.append(main_section)
    window.present()

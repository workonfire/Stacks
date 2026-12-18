from typing import Callable, Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk
from ....i18n import _
from ....settings import (
    COMPUTER_SPEED_OPTIONS,
    AppPreferences,
    save_app_preferences,
)
from ...update_controller import UpdateController


def _speed_labels() -> list[str]:
    return [
        _("Slow"),
        _("Normal"),
        _("Fast"),
        _("Instant"),
    ]


def show_preferences_dialog(
    parent: Gtk.Window,
    preferences: AppPreferences,
    on_preferences_changed: Callable[[AppPreferences], None],
    updater: Optional[UpdateController] = None,
):
    dialog = Adw.PreferencesDialog()
    dialog.set_title(_("Preferences"))

    page = Adw.PreferencesPage()
    page.set_title(_("General"))
    page.set_icon_name("preferences-system-symbolic")

    # Gameplay group
    gameplay_group = Adw.PreferencesGroup()
    gameplay_group.set_title(_("Gameplay"))

    speed_row = Adw.ComboRow()
    speed_row.set_title(_("Computer turn speed"))
    speed_row.set_subtitle(_("Delay between computer moves in singleplayer"))
    speed_row.set_model(Gtk.StringList.new(_speed_labels()))
    try:
        initial_idx = COMPUTER_SPEED_OPTIONS.index(preferences.computer_speed)
    except ValueError:
        initial_idx = COMPUTER_SPEED_OPTIONS.index("normal")
    speed_row.set_selected(initial_idx)
    gameplay_group.add(speed_row)

    sort_row = Adw.SwitchRow()
    sort_row.set_title(_("Sort cards in hand"))
    sort_row.set_subtitle(
        _("Automatically sort your cards by color and value, with playable cards first")
    )
    sort_row.set_active(bool(preferences.sort_hand))
    gameplay_group.add(sort_row)

    page.add(gameplay_group)

    # Appearance group
    appearance_group = Adw.PreferencesGroup()
    appearance_group.set_title(_("Appearance"))

    tabletop_bg_row = Adw.SwitchRow()
    tabletop_bg_row.set_title(_("Tabletop background"))
    tabletop_bg_row.set_subtitle(
        _("Show the textured card table background and active card halo")
    )
    tabletop_bg_row.set_active(bool(preferences.tabletop_background))
    appearance_group.add(tabletop_bg_row)

    page.add(appearance_group)

    # Accessibility group
    accessibility_group = Adw.PreferencesGroup()
    accessibility_group.set_title(_("Accessibility"))

    colorblind_row = Adw.SwitchRow()
    colorblind_row.set_title(_("Colorblind mode"))
    colorblind_row.set_subtitle(
        _("Use a colorblind-friendly palette and show color symbols and names on cards")
    )
    colorblind_row.set_active(bool(preferences.colorblind_mode))
    accessibility_group.add(colorblind_row)

    reduce_animations_row = Adw.SwitchRow()
    reduce_animations_row.set_title(_("Reduce animations"))
    reduce_animations_row.set_subtitle(
        _("Disable card flight, motion effects, and pulsing animations")
    )
    reduce_animations_row.set_active(bool(preferences.reduce_animations))
    accessibility_group.add(reduce_animations_row)

    page.add(accessibility_group)

    # Windows-only updates group
    if updater is not None and updater.supported:
        updates_group = Adw.PreferencesGroup()
        updates_group.set_title(_("Updates"))

        auto_update_row = Adw.SwitchRow()
        auto_update_row.set_title(_("Automatic Update Checks"))
        auto_update_row.set_subtitle(_("Automatically check for new versions on startup"))
        auto_update_row.set_active(updater.auto_check_enabled)

        def _on_auto_update_toggled(row: Adw.SwitchRow, _param):
            updater.set_auto_check(row.get_active())

        auto_update_row.connect("notify::active", _on_auto_update_toggled)
        updates_group.add(auto_update_row)
        page.add(updates_group)

    def _apply_preferences(*_args):
        selected_idx = int(speed_row.get_selected())
        if 0 <= selected_idx < len(COMPUTER_SPEED_OPTIONS):
            speed = COMPUTER_SPEED_OPTIONS[selected_idx]
        else:
            speed = "normal"

        updated = AppPreferences(
            computer_speed=speed,
            sort_hand=sort_row.get_active(),
            colorblind_mode=colorblind_row.get_active(),
            reduce_animations=reduce_animations_row.get_active(),
            tabletop_background=tabletop_bg_row.get_active(),
        )
        save_app_preferences(updated)
        on_preferences_changed(updated)

    speed_row.connect("notify::selected", _apply_preferences)
    sort_row.connect("notify::active", _apply_preferences)
    tabletop_bg_row.connect("notify::active", _apply_preferences)
    colorblind_row.connect("notify::active", _apply_preferences)
    reduce_animations_row.connect("notify::active", _apply_preferences)

    dialog.add(page)
    dialog.present(parent)
    return dialog

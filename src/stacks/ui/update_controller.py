import threading
from typing import Callable, Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib, Gtk
from .. import __version__
from ..i18n import _
from ..updater import (
    UpdateCheckResult,
    UpdateInfo,
    check_for_updates,
    cleanup_temp_updates,
    is_windows_updater_supported,
    load_update_settings,
    save_update_settings,
)
from .widgets.dialogs.update import UpdateDialog, show_update_status_dialog


class UpdateController:
    """Coordinates background update checks, banner visibility, and the update dialog."""

    def __init__(
        self,
        *,
        parent_window: Gtk.Window,
        get_visible_page_tag: Callable[[], Optional[str]],
        on_install_started: Callable[[], None],
    ):
        self.parent_window = parent_window
        self._get_visible_page_tag = get_visible_page_tag
        self._on_install_started = on_install_started

        self.supported = is_windows_updater_supported()
        self.settings = load_update_settings() if self.supported else None
        self.available_update: Optional[UpdateInfo] = None
        self.active_dialog: Optional[UpdateDialog] = None
        self._check_in_progress = False
        self._startup_timer_id: Optional[int] = None
        self._check_action: Optional[Gio.SimpleAction] = None

        self.banner = Adw.Banner()
        self.banner.set_button_label(_("Update"))
        self.banner.set_revealed(False)
        self.banner.connect("button-clicked", lambda _b: self.open_update_dialog())

    @property
    def auto_check_enabled(self) -> bool:
        return bool(self.settings and self.settings.auto_check_updates)

    def bind_check_action(self, action: Gio.SimpleAction):
        self._check_action = action

    def start(self):
        if not self.supported:
            return
        threading.Thread(target=cleanup_temp_updates, daemon=True).start()
        if self.auto_check_enabled:
            self._startup_timer_id = GLib.timeout_add_seconds(2, self._on_startup_timer)

    def shutdown(self):
        if self._startup_timer_id is not None:
            GLib.source_remove(self._startup_timer_id)
            self._startup_timer_id = None
        if self.active_dialog is not None:
            self.active_dialog.close()
            self.active_dialog = None

    def set_auto_check(self, enabled: bool):
        if not self.supported or self.settings is None:
            return
        self.settings.auto_check_updates = bool(enabled)
        save_update_settings(self.settings)

    def on_visible_page_changed(self, visible_page_tag: Optional[str]):
        self._sync_banner_visibility(visible_page_tag)

    def _sync_banner_visibility(self, visible_page_tag: Optional[str] = None):
        tag = visible_page_tag if visible_page_tag is not None else self._get_visible_page_tag()
        should_reveal = (
            self.supported
            and self.available_update is not None
            and tag == "main"
            and (
                self.settings is None
                or self.settings.skipped_version != self.available_update.version
            )
        )
        self.banner.set_revealed(should_reveal)

    def _on_startup_timer(self) -> bool:
        self._startup_timer_id = None
        self.check_for_updates(manual=False)
        return False

    def check_for_updates(self, *, manual: bool):
        if not self.supported or self._check_in_progress:
            return
        self._check_in_progress = True
        if self._check_action is not None:
            self._check_action.set_enabled(False)

        thread = threading.Thread(
            target=self._check_worker,
            args=(manual,),
            daemon=True,
        )
        thread.start()

    def _check_worker(self, manual: bool):
        result = check_for_updates(__version__)
        GLib.idle_add(self._on_check_finished, result, manual)

    def _on_check_finished(self, result: UpdateCheckResult, manual: bool) -> bool:
        self._check_in_progress = False
        if self._check_action is not None:
            self._check_action.set_enabled(True)

        if result.status == "update_available" and result.update is not None:
            self.available_update = result.update
            self.banner.set_title(
                _("Stacks {version} is available").format(version=result.update.version)
            )
            if manual and self.settings is not None and self.settings.skipped_version == result.update.version:
                self.settings.skipped_version = None
                save_update_settings(self.settings)
            self._sync_banner_visibility()
            if manual:
                self.open_update_dialog()
            return False

        if not manual:
            return False

        if result.status == "up_to_date":
            show_update_status_dialog(
                self.parent_window,
                _("No Updates Available"),
                _("You are already running the latest version of Stacks ({version}).").format(
                    version=result.current_version
                ),
            )
        else:
            show_update_status_dialog(
                self.parent_window,
                _("Update Check Failed"),
                result.error or _("Could not check for updates."),
            )
        return False

    def open_update_dialog(self):
        if self.available_update is None or self.active_dialog is not None:
            return

        def _on_skip(version: str):
            if self.settings is not None:
                self.settings.skipped_version = version
                save_update_settings(self.settings)
            self._sync_banner_visibility()

        def _on_closed():
            self.active_dialog = None

        self.active_dialog = UpdateDialog(
            parent=self.parent_window,
            current_version=__version__,
            update=self.available_update,
            on_skip_version=_on_skip,
            on_install_started=self._on_install_started,
            on_closed=_on_closed,
        )

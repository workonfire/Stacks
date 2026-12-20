import threading
from typing import Callable, Optional
import webbrowser
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, GLib, Gtk
from ....i18n import _
from ....updater import (
    UpdateCancelledError,
    UpdateError,
    UpdateInfo,
    download_installer,
    launch_installer,
)


def _format_size(num_bytes: int) -> str:
    value = float(max(0, num_bytes))
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            if unit == "B":
                return f"{int(value)} {unit}"
            return f"{value:.1f} {unit}"
        value /= 1024.0
    return f"{value:.1f} GB"


def show_update_status_dialog(
    parent: Optional[Gtk.Window],
    heading: str,
    body: str,
) -> Adw.AlertDialog:
    dialog = Adw.AlertDialog()
    dialog.set_heading(heading)
    dialog.set_body(body)
    dialog.add_response("ok", _("OK"))
    dialog.set_default_response("ok")
    dialog.set_close_response("ok")
    dialog.present(parent)
    return dialog


class UpdateDialog:
    """Dialog showing release details, download progress, and install action."""

    def __init__(
        self,
        parent: Gtk.Window,
        current_version: str,
        update: UpdateInfo,
        *,
        on_skip_version: Callable[[str], None],
        on_install_started: Callable[[], None],
        on_closed: Optional[Callable[[], None]] = None,
    ):
        self.parent: Optional[Gtk.Window] = parent
        self.current_version = current_version
        self.update = update
        self._on_skip_version: Optional[Callable[[str], None]] = on_skip_version
        self._on_install_started: Optional[Callable[[], None]] = on_install_started
        self._on_closed = on_closed

        self._downloading = False
        self._closed = False
        self._status_is_error: Optional[bool] = None
        self._cancel_event = threading.Event()
        self._progress_lock = threading.Lock()
        self._pending_progress: Optional[tuple[int, Optional[int]]] = None
        self._progress_idle_scheduled = False

        self.dialog = Adw.Dialog()
        self.dialog.set_title(_("Software Update"))
        self.dialog.set_content_width(480)
        self.dialog.set_follows_content_size(True)
        self._closed_handler_id: Optional[int] = self.dialog.connect("closed", self._handle_closed)

        header_bar = Adw.HeaderBar()
        header_bar.set_show_start_title_buttons(False)
        header_bar.set_show_end_title_buttons(True)

        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        content_box.set_margin_top(16)
        content_box.set_margin_bottom(20)
        content_box.set_margin_start(20)
        content_box.set_margin_end(20)

        hero_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
        hero_box.set_valign(Gtk.Align.CENTER)

        icon = Gtk.Image.new_from_icon_name("software-update-available-symbolic")
        icon.set_pixel_size(48)
        icon.set_valign(Gtk.Align.CENTER)
        hero_box.append(icon)

        title_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        title_box.set_hexpand(True)
        title_box.set_valign(Gtk.Align.CENTER)

        heading = Gtk.Label(label=_("Update Available"))
        heading.add_css_class("title-2")
        heading.set_halign(Gtk.Align.START)
        title_box.append(heading)

        subtitle = Gtk.Label(
            label=_("Stacks {new_version} is available (you have {current_version}).").format(
                new_version=update.version,
                current_version=current_version,
            )
        )
        subtitle.add_css_class("dim-label")
        subtitle.set_halign(Gtk.Align.START)
        subtitle.set_wrap(True)
        title_box.append(subtitle)

        hero_box.append(title_box)
        content_box.append(hero_box)

        if update.release_notes:
            notes_label = Gtk.Label(label=_("What's New"))
            notes_label.add_css_class("heading")
            notes_label.set_halign(Gtk.Align.START)
            content_box.append(notes_label)

            text_view = Gtk.TextView()
            text_view.set_editable(False)
            text_view.set_cursor_visible(False)
            text_view.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
            text_view.set_top_margin(10)
            text_view.set_bottom_margin(10)
            text_view.set_left_margin(12)
            text_view.set_right_margin(12)
            text_view.get_buffer().set_text(update.release_notes)

            notes_scroll = Gtk.ScrolledWindow()
            notes_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
            notes_scroll.set_min_content_height(100)
            notes_scroll.set_max_content_height(220)
            notes_scroll.set_propagate_natural_height(True)
            notes_scroll.add_css_class("card")
            notes_scroll.set_child(text_view)
            content_box.append(notes_scroll)

        if not update.can_auto_install:
            hint_label = Gtk.Label(
                label=_(
                    "Automatic installation is only available for installed Windows builds. "
                    "Open the release page to download the update manually."
                )
            )
            hint_label.add_css_class("dim-label")
            hint_label.set_halign(Gtk.Align.START)
            hint_label.set_wrap(True)
            content_box.append(hint_label)

        self.progress_bar = Gtk.ProgressBar()
        self.progress_bar.set_show_text(True)
        self.progress_bar.set_visible(False)
        content_box.append(self.progress_bar)

        self.status_label = Gtk.Label()
        self.status_label.set_halign(Gtk.Align.START)
        self.status_label.set_wrap(True)
        self.status_label.set_visible(False)
        content_box.append(self.status_label)

        actions_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        actions_row.set_margin_top(4)

        self.skip_btn = Gtk.Button(label=_("Skip This Version"))
        self.skip_btn.add_css_class("flat")
        self._skip_handler_id: Optional[int] = self.skip_btn.connect(
            "clicked", self._on_skip_clicked
        )
        actions_row.append(self.skip_btn)

        spacer = Gtk.Box()
        spacer.set_hexpand(True)
        actions_row.append(spacer)

        self.cancel_btn = Gtk.Button(label=_("Later"))
        self._cancel_handler_id: Optional[int] = self.cancel_btn.connect(
            "clicked", self._on_cancel_clicked
        )
        actions_row.append(self.cancel_btn)

        if update.can_auto_install:
            self.primary_btn = Gtk.Button(label=_("Download and Install"))
            self._primary_handler_id: Optional[int] = self.primary_btn.connect(
                "clicked", self._on_download_clicked
            )
        else:
            self.primary_btn = Gtk.Button(label=_("Open Release Page"))
            self._primary_handler_id = self.primary_btn.connect(
                "clicked", self._on_open_release_clicked
            )
        self.primary_btn.add_css_class("suggested-action")
        actions_row.append(self.primary_btn)

        content_box.append(actions_row)

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(header_bar)
        toolbar_view.set_content(content_box)
        self.dialog.set_child(toolbar_view)

        self.dialog.present(parent)

    def close(self):
        self.dialog.close()

    def _handle_closed(self, _dialog):
        self._closed = True
        if self._downloading:
            self._cancel_event.set()
        on_closed = self._on_closed
        self._on_closed = None
        self._on_skip_version = None
        self._on_install_started = None
        self.parent = None
        if self._closed_handler_id is not None:
            self.dialog.disconnect(self._closed_handler_id)
            self._closed_handler_id = None
        if self._skip_handler_id is not None:
            self.skip_btn.disconnect(self._skip_handler_id)
            self._skip_handler_id = None
        if self._cancel_handler_id is not None:
            self.cancel_btn.disconnect(self._cancel_handler_id)
            self._cancel_handler_id = None
        if self._primary_handler_id is not None:
            self.primary_btn.disconnect(self._primary_handler_id)
            self._primary_handler_id = None
        self.dialog.set_child(None)
        if on_closed is not None:
            on_closed()

    def _on_skip_clicked(self, _btn):
        if self._downloading:
            return
        if self._on_skip_version is not None:
            self._on_skip_version(self.update.version)
        self.dialog.close()

    def _on_cancel_clicked(self, _btn):
        if self._downloading:
            self._cancel_event.set()
            self.cancel_btn.set_sensitive(False)
            self._set_status(_("Cancelling download..."), is_error=False)
            return
        self.dialog.close()

    def _on_open_release_clicked(self, _btn):
        url = self.update.release_url
        try:
            launcher = Gtk.UriLauncher.new(url)
            launcher.launch(self.parent, None, None)
        except Exception:
            webbrowser.open(url)
        self.dialog.close()

    def _set_status(self, message: str, *, is_error: bool):
        if self._status_is_error != is_error:
            self._status_is_error = is_error
            if is_error:
                self.status_label.remove_css_class("dim-label")
                self.status_label.add_css_class("error")
            else:
                self.status_label.remove_css_class("error")
                self.status_label.add_css_class("dim-label")
        self.status_label.set_text(message)
        self.status_label.set_visible(bool(message))

    def _on_download_clicked(self, _btn):
        if self._downloading:
            return
        self._downloading = True
        self._cancel_event.clear()
        with self._progress_lock:
            self._pending_progress = None
            self._progress_idle_scheduled = False
        self.primary_btn.set_sensitive(False)
        self.skip_btn.set_sensitive(False)
        self.cancel_btn.set_label(_("Cancel"))
        self.cancel_btn.set_sensitive(True)
        self.progress_bar.set_fraction(0.0)
        self.progress_bar.set_text("0%")
        self.progress_bar.set_visible(True)
        self._set_status(_("Downloading update..."), is_error=False)

        thread = threading.Thread(target=self._download_worker, daemon=True)
        thread.start()

    def _download_worker(self):
        def _progress(downloaded: int, total: Optional[int]):
            schedule = False
            with self._progress_lock:
                self._pending_progress = (downloaded, total)
                if not self._progress_idle_scheduled:
                    self._progress_idle_scheduled = True
                    schedule = True
            if schedule:
                GLib.idle_add(self._flush_progress)

        try:
            installer_path = download_installer(
                self.update,
                on_progress=_progress,
                cancel_event=self._cancel_event,
            )
        except UpdateCancelledError:
            GLib.idle_add(self._on_download_cancelled)
            return
        except (UpdateError, OSError) as exc:
            GLib.idle_add(self._on_download_failed, str(exc))
            return

        GLib.idle_add(self._on_download_succeeded, installer_path)

    def _flush_progress(self) -> bool:
        with self._progress_lock:
            progress = self._pending_progress
            self._pending_progress = None
            self._progress_idle_scheduled = False
        if progress is not None:
            self._update_progress(progress[0], progress[1])
        return False

    def _update_progress(self, downloaded: int, total: Optional[int]) -> bool:
        if self._closed or not self._downloading:
            return False
        if total and total > 0:
            fraction = min(1.0, downloaded / total)
            self.progress_bar.set_fraction(fraction)
            self.progress_bar.set_text(f"{int(fraction * 100)}%")
            self._set_status(
                _("Downloading update... {downloaded} / {total}").format(
                    downloaded=_format_size(downloaded),
                    total=_format_size(total),
                ),
                is_error=False,
            )
        else:
            self.progress_bar.pulse()
            self.progress_bar.set_text(_format_size(downloaded))
            self._set_status(_("Downloading update..."), is_error=False)
        return False

    def _on_download_cancelled(self) -> bool:
        self._downloading = False
        if self._closed:
            return False
        self.progress_bar.set_visible(False)
        self.primary_btn.set_sensitive(True)
        self.skip_btn.set_sensitive(True)
        self.cancel_btn.set_label(_("Later"))
        self.cancel_btn.set_sensitive(True)
        self._set_status(_("Download cancelled."), is_error=False)
        return False

    def _on_download_failed(self, error_message: str) -> bool:
        self._downloading = False
        if self._closed:
            return False
        self.progress_bar.set_visible(False)
        self.primary_btn.set_sensitive(True)
        self.skip_btn.set_sensitive(True)
        self.cancel_btn.set_label(_("Later"))
        self.cancel_btn.set_sensitive(True)
        self._set_status(error_message, is_error=True)
        return False

    def _on_download_succeeded(self, installer_path) -> bool:
        self._downloading = False
        if self._closed:
            return False
        self.progress_bar.set_fraction(1.0)
        self.progress_bar.set_text("100%")
        self._set_status(_("Starting installer..."), is_error=False)
        try:
            launch_installer(installer_path)
        except UpdateError as exc:
            self._on_download_failed(str(exc))
            return False
        on_install_started = self._on_install_started
        self.dialog.close()
        if on_install_started is not None:
            on_install_started()
        return False

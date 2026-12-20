from typing import Any, Callable, Optional
import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk
from stackslib.exceptions import InvalidRulesError
from ....game.difficulty import ai_difficulty_labels
from ....i18n import _
from ....multiplayer.client import translate_server_error
from ....settings import AI_DIFFICULTY_OPTIONS, DEFAULT_AI_DIFFICULTY, normalize_ai_difficulty
from .common import _attach_spin_row_enter_submit
from ..lobby.rules_group import RulesPreferencesGroup


class RoomRulesDialog:
    def __init__(
        self,
        parent: Gtk.Widget,
        initial_rules: dict[str, Any],
        can_edit: bool,
        on_save: Callable[[dict[str, Any]], None],
        on_reset: Callable[[], None],
        on_error: Callable[[str], None],
        on_closed: Optional[Callable[[], None]] = None,
    ):
        self._can_edit = can_edit
        self._on_closed = on_closed

        self.dialog = Adw.Dialog()
        self.dialog.set_title(_("Room Rules"))
        self.dialog.set_content_width(620)

        header_bar = Adw.HeaderBar()
        header_bar.set_show_start_title_buttons(False)
        header_bar.set_show_end_title_buttons(False)

        cancel_btn = Gtk.Button(label=_("Cancel"))
        self._cancel_btn = cancel_btn
        self._cancel_handler_id: Optional[int] = cancel_btn.connect(
            "clicked", lambda _b: self.dialog.close()
        )
        header_bar.pack_start(cancel_btn)

        self.save_btn = Gtk.Button(label=_("Save"))
        self.save_btn.add_css_class("suggested-action")
        header_bar.pack_end(self.save_btn)

        self.rules_group = RulesPreferencesGroup(
            include_opponents=False,
            rules_expanded=True,
        )
        self.rules_group.set_title(_("Game Settings"))
        self.rules_group.set_description(_("Choose the rules that will apply in this room"))
        self.rules_group.set_rules(initial_rules)

        self.reset_btn = Gtk.Button(label=_("Reset to Defaults"))
        self.reset_btn.set_halign(Gtk.Align.CENTER)

        self.set_editable(can_edit)

        def _handle_save(_btn):
            if not self._can_edit:
                return
            try:
                selected_rules = self.rules_group.get_rules()
            except InvalidRulesError as error:
                on_error(translate_server_error(str(error)))
                return
            on_save(selected_rules)
            self.dialog.close()

        def _handle_reset(_btn):
            if not self._can_edit:
                return
            on_reset()
            self.dialog.close()

        def _handle_closed(_dlg):
            on_closed = self._on_closed
            self._on_closed = None
            if self._cancel_handler_id is not None:
                self._cancel_btn.disconnect(self._cancel_handler_id)
                self._cancel_handler_id = None
            if self._save_handler_id is not None:
                self.save_btn.disconnect(self._save_handler_id)
                self._save_handler_id = None
            if self._reset_handler_id is not None:
                self.reset_btn.disconnect(self._reset_handler_id)
                self._reset_handler_id = None
            if self._closed_handler_id is not None:
                self.dialog.disconnect(self._closed_handler_id)
                self._closed_handler_id = None
            self.dialog.set_child(None)
            if on_closed is not None:
                on_closed()

        self._save_handler_id: Optional[int] = self.save_btn.connect("clicked", _handle_save)
        self._reset_handler_id: Optional[int] = self.reset_btn.connect("clicked", _handle_reset)
        self._closed_handler_id: Optional[int] = self.dialog.connect("closed", _handle_closed)

        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=16)
        content_box.set_margin_top(16)
        content_box.set_margin_bottom(20)
        content_box.set_margin_start(16)
        content_box.set_margin_end(16)
        content_box.append(self.rules_group)
        content_box.append(self.reset_btn)

        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scrolled.set_propagate_natural_height(True)
        scrolled.set_max_content_height(520)
        scrolled.set_child(content_box)

        toolbar_view = Adw.ToolbarView()
        toolbar_view.add_top_bar(header_bar)
        toolbar_view.set_content(scrolled)
        self.dialog.set_child(toolbar_view)

        self.dialog.present(parent)

    def set_editable(self, can_edit: bool):
        self._can_edit = can_edit
        self.rules_group.set_sensitive(can_edit)
        self.save_btn.set_sensitive(can_edit)
        self.reset_btn.set_sensitive(can_edit)

    def sync_rules(self, prev_rules: dict[str, Any], new_rules: dict[str, Any]):
        try:
            if self.rules_group.get_rules() == prev_rules:
                self.rules_group.set_rules(new_rules)
        except InvalidRulesError:
            pass

    def close(self):
        self.dialog.close()


def show_add_custom_computer_dialog(
    parent: Optional[Gtk.Window],
    on_add_by_name: Callable[[str, str], None],
    on_add_by_count: Callable[[int, str], None],
    initial_difficulty: str = DEFAULT_AI_DIFFICULTY,
):
    dialog = Adw.AlertDialog()
    dialog.set_heading(_("Add Computer Players"))
    dialog.set_body(
        _(
            "Enter an optional custom name for one computer, or choose how many computers to add and their AI difficulty."
        )
    )

    prefs_group = Adw.PreferencesGroup()
    prefs_group.set_margin_top(12)

    name_entry = Adw.EntryRow()
    name_entry.set_title(_("Custom name (optional)"))
    prefs_group.add(name_entry)

    count_spin = Adw.SpinRow()
    count_spin.set_title(_("Count"))
    count_spin.set_adjustment(Gtk.Adjustment(value=1, lower=1, upper=10, step_increment=1))
    count_spin.set_digits(0)
    prefs_group.add(count_spin)

    difficulty_row = Adw.ComboRow()
    difficulty_row.set_title(_("AI difficulty"))
    difficulty_row.set_model(Gtk.StringList.new(ai_difficulty_labels()))
    normalized_initial = (
        normalize_ai_difficulty(initial_difficulty, default=DEFAULT_AI_DIFFICULTY)
        or DEFAULT_AI_DIFFICULTY
    )
    difficulty_row.set_selected(AI_DIFFICULTY_OPTIONS.index(normalized_initial))
    prefs_group.add(difficulty_row)

    def _on_name_changed(entry):
        has_name = bool(entry.get_text().strip())
        count_spin.set_sensitive(not has_name)
        if has_name:
            count_spin.set_value(1)

    name_entry.connect("changed", _on_name_changed)

    dialog.set_extra_child(prefs_group)
    dialog.add_response("cancel", _("Cancel"))
    dialog.add_response("add", _("Add"))
    dialog.set_default_response("add")
    dialog.set_close_response("cancel")
    dialog.set_response_appearance("add", Adw.ResponseAppearance.SUGGESTED)

    def _submit(widget: Gtk.Widget, *_args):
        dlg = widget.get_ancestor(Adw.AlertDialog)
        if not isinstance(dlg, Adw.AlertDialog):
            return
        default_btn = dlg.get_default_widget()
        if isinstance(default_btn, Gtk.Button):
            default_btn.emit("clicked")
        else:
            dlg.emit("response", "add")
            dlg.force_close()

    name_entry.connect("entry-activated", _submit)
    _attach_spin_row_enter_submit(count_spin, _submit)

    response_handler_id: Optional[int] = None

    def _on_response(dlg: Adw.AlertDialog, response: str):
        nonlocal response_handler_id
        if response_handler_id is not None:
            dlg.disconnect(response_handler_id)
            response_handler_id = None
        try:
            if response != "add":
                return
            count_spin.update()
            selected_idx = int(difficulty_row.get_selected())
            difficulty = (
                AI_DIFFICULTY_OPTIONS[selected_idx]
                if 0 <= selected_idx < len(AI_DIFFICULTY_OPTIONS)
                else DEFAULT_AI_DIFFICULTY
            )
            custom_name = name_entry.get_text().strip()
            if custom_name:
                on_add_by_name(custom_name, difficulty)
            else:
                on_add_by_count(int(count_spin.get_value()), difficulty)
        finally:
            dlg.set_extra_child(None)

    response_handler_id = dialog.connect("response", _on_response)
    dialog.present(parent)

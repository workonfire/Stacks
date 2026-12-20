from typing import Any, Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, Gio, Gtk
from ....game.difficulty import ai_difficulty_css_class, format_ai_difficulty
from ....i18n import _
from ....settings import AI_DIFFICULTY_OPTIONS, DEFAULT_AI_DIFFICULTY
from ...size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)

_PLAYERS_PANEL_WIDTH_BY_TIER: dict[str, int] = {
    SIZE_TIER_NORMAL: 270,
    SIZE_TIER_MEDIUM: 235,
    SIZE_TIER_COMPACT: 210,
}


class LobbyPlayersPanel(Gtk.Box):
    """Displays connected lobby players, bot difficulty pills, and Add/Remove Computer controls."""

    def __init__(
        self,
        *,
        player_name: str,
        on_add_default_computer: Callable[[str], None],
        on_remove_computer: Callable[[str], None],
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        self._size_tier = SIZE_TIER_NORMAL
        self.set_size_request(_PLAYERS_PANEL_WIDTH_BY_TIER[SIZE_TIER_NORMAL], -1)
        self._player_name = player_name
        self._on_remove_computer: Optional[Callable[[str], None]] = on_remove_computer
        self._remove_computer_buttons: list[Gtk.Button] = []
        self._last_players_snapshot: Optional[list[tuple[str, bool, Optional[str]]]] = None
        self._last_can_manage: Optional[bool] = None
        self._add_btn_handler_id: Optional[int] = None

        players_header = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        players_header.set_margin_start(4)
        players_header.set_margin_end(4)

        players_icon = Gtk.Image.new_from_icon_name("system-users-symbolic")
        players_icon.set_pixel_size(16)
        players_icon.add_css_class("dim-label")
        players_header.append(players_icon)

        players_title = Gtk.Label(label=_("Players"))
        players_title.add_css_class("heading")
        players_title.set_halign(Gtk.Align.START)
        players_title.set_hexpand(True)
        players_header.append(players_title)

        self.players_count_pill = Gtk.Label(label="0")
        self.players_count_pill.add_css_class("lobby-count-pill")
        self.players_count_pill.add_css_class("numeric")
        players_header.append(self.players_count_pill)
        self.append(players_header)

        players_scroll = Gtk.ScrolledWindow()
        players_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        players_scroll.set_vexpand(True)

        self.players_list = Gtk.ListBox()
        self.players_list.set_selection_mode(Gtk.SelectionMode.NONE)
        self.players_list.add_css_class("boxed-list")
        self.players_list.set_valign(Gtk.Align.START)
        players_scroll.set_child(self.players_list)
        self.append(players_scroll)

        computer_menu = Gio.Menu()
        difficulty_section = Gio.Menu()
        for difficulty in AI_DIFFICULTY_OPTIONS:
            label = format_ai_difficulty(difficulty) or difficulty.capitalize()
            difficulty_section.append(label, f"lobby.add-computer-{difficulty}")
        computer_menu.append_section(_("AI difficulty"), difficulty_section)

        custom_section = Gio.Menu()
        custom_section.append(_("Custom…"), "lobby.add-custom-computer")
        computer_menu.append_section(None, custom_section)

        add_bot_content = Adw.ButtonContent()
        add_bot_content.set_icon_name("list-add-symbolic")
        add_bot_content.set_label(_("Add Computer"))

        self.add_computer_btn = Adw.SplitButton()
        self.add_computer_btn.set_child(add_bot_content)
        self.add_computer_btn.set_menu_model(computer_menu)
        self.add_computer_btn.set_hexpand(True)
        self.add_computer_btn.set_sensitive(False)
        self.add_computer_btn.set_tooltip_text(_("Add a computer player to the room"))
        if hasattr(self.add_computer_btn, "set_dropdown_tooltip"):
            self.add_computer_btn.set_dropdown_tooltip(
                _("Choose AI difficulty or custom options")
            )
        self._add_btn_handler_id = self.add_computer_btn.connect(
            "clicked",
            lambda _b: on_add_default_computer(DEFAULT_AI_DIFFICULTY),
        )
        self.append(self.add_computer_btn)

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        self.set_size_request(_PLAYERS_PANEL_WIDTH_BY_TIER[normalized], -1)

    def clear(self):
        for row in list(self.players_list):
            self.players_list.remove(row)
        self._remove_computer_buttons.clear()
        self._last_players_snapshot = None
        self._last_can_manage = None
        self._on_remove_computer = None
        if self._add_btn_handler_id is not None:
            self.add_computer_btn.disconnect(self._add_btn_handler_id)
            self._add_btn_handler_id = None

    def set_can_manage(self, can_manage: bool):
        if self._last_can_manage == can_manage:
            return
        self._last_can_manage = can_manage
        self.add_computer_btn.set_sensitive(can_manage)
        for btn in self._remove_computer_buttons:
            btn.set_sensitive(can_manage)

    def update_players(self, players: list[dict[str, Any]], *, can_manage: bool):
        snapshot = [
            (
                str(player.get("name", "")),
                bool(player.get("is_computer", False)),
                player.get("ai_difficulty") if player.get("is_computer") else None,
            )
            for player in players
        ]
        if snapshot == self._last_players_snapshot:
            self.set_can_manage(can_manage)
            return

        self._last_players_snapshot = snapshot
        self._last_can_manage = None
        for row in list(self.players_list):
            self.players_list.remove(row)
        self._remove_computer_buttons.clear()
        self.players_count_pill.set_label(str(len(players)))

        if not players:
            empty_row = Adw.ActionRow()
            empty_row.set_title(_("No players"))
            empty_row.set_subtitle(_("Waiting for players to join..."))
            empty_row.set_activatable(False)
            self.players_list.append(empty_row)
            self.set_can_manage(can_manage)
            return

        for player in players:
            self.players_list.append(self._build_player_row(player))
        self.set_can_manage(can_manage)

    def _build_player_row(self, player: dict[str, Any]) -> Adw.ActionRow:
        name = str(player.get("name", ""))
        is_computer = bool(player.get("is_computer", False))
        is_self = not is_computer and name.lower() == self._player_name
        ai_difficulty = player.get("ai_difficulty") if is_computer else None
        difficulty_label = format_ai_difficulty(ai_difficulty) if is_computer else None

        action_row = Adw.ActionRow()
        action_row.set_use_markup(False)
        action_row.set_title(name)
        action_row.set_activatable(False)

        avatar = Adw.Avatar.new(32, name, not is_computer)
        if is_computer:
            avatar.set_icon_name("computer-symbolic")
        action_row.add_prefix(avatar)

        if is_self:
            you_pill = Gtk.Label(label=_("You"))
            you_pill.set_valign(Gtk.Align.CENTER)
            you_pill.add_css_class("lobby-you-pill")
            action_row.add_suffix(you_pill)
        elif is_computer:
            suffix_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
            suffix_box.set_valign(Gtk.Align.CENTER)

            bot_pill = Gtk.Label(label=difficulty_label or _("Bot"))
            bot_pill.set_valign(Gtk.Align.CENTER)
            bot_pill.add_css_class("lobby-bot-pill")
            if difficulty_label is not None:
                diff_class = ai_difficulty_css_class(ai_difficulty)
                if diff_class is not None:
                    bot_pill.add_css_class(diff_class)
                bot_pill.set_tooltip_text(
                    _("Computer ({difficulty})").format(difficulty=difficulty_label)
                )
            suffix_box.append(bot_pill)

            remove_btn = Gtk.Button(icon_name="window-close-symbolic")
            remove_btn.set_valign(Gtk.Align.CENTER)
            remove_btn.add_css_class("flat")
            remove_btn.add_css_class("circular")
            remove_btn.set_tooltip_text(_("Remove computer"))
            remove_btn.connect(
                "clicked",
                lambda _b, n=name: self._on_remove_computer(n) if self._on_remove_computer else None,
            )
            self._remove_computer_buttons.append(remove_btn)
            suffix_box.append(remove_btn)
            action_row.add_suffix(suffix_box)

        return action_row

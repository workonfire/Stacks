from typing import Any, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, GLib, Gtk
from stackslib.exceptions import InvalidRulesError
from ...i18n import _
from ...settings import (
    AI_DIFFICULTY_OPTIONS,
    DEFAULT_AI_DIFFICULTY,
    SingleplayerSettings,
    load_singleplayer_settings,
    save_singleplayer_settings,
)
from ..size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)
from ..widgets.lobby import RulesPreferencesGroup

# (icon_px, hero_spacing, margin_top, margin_bottom, margin_h, btn_w, btn_h, btn_spacing, help_margin_bottom)
_MAIN_VIEW_METRICS: dict[str, tuple[int, int, int, int, int, int, int, int, int]] = {
    SIZE_TIER_NORMAL: (128, 24, 48, 24, 32, 160, 52, 12, 20),
    SIZE_TIER_MEDIUM: (104, 18, 28, 16, 24, 152, 46, 10, 14),
    SIZE_TIER_COMPACT: (84, 14, 16, 12, 16, 144, 42, 8, 10),
}
# (content_spacing, margin_top, margin_bottom, margin_h, btn_w, btn_h)
_SETUP_VIEW_METRICS: dict[str, tuple[int, int, int, int, int, int]] = {
    SIZE_TIER_NORMAL: (20, 20, 28, 20, 160, 50),
    SIZE_TIER_MEDIUM: (15, 14, 20, 16, 152, 46),
    SIZE_TIER_COMPACT: (12, 10, 16, 12, 144, 42),
}

__all__ = [
    "MainView",
    "RulesPreferencesGroup",
    "SingleplayerSetupView",
    "MultiplayerRulesSetupView",
]


class MainView(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self._size_tier = SIZE_TIER_NORMAL
        self.set_vexpand(True)
        self.set_hexpand(True)

        self._hero_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        self._hero_box.set_margin_top(48)
        self._hero_box.set_margin_bottom(24)
        self._hero_box.set_margin_start(32)
        self._hero_box.set_margin_end(32)
        self._hero_box.set_valign(Gtk.Align.CENTER)
        self._hero_box.set_halign(Gtk.Align.CENTER)
        self._hero_box.set_vexpand(True)

        self._icon = Gtk.Image.new_from_icon_name("eu.wzium.Stacks")
        self._icon.set_pixel_size(128)
        self._hero_box.append(self._icon)

        title_label = Gtk.Label(label=_("Welcome to Stacks!"))
        title_label.add_css_class("title-1")
        title_label.set_wrap(True)
        title_label.set_justify(Gtk.Justification.CENTER)
        self._hero_box.append(title_label)

        self._buttons_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self._buttons_box.set_halign(Gtk.Align.CENTER)

        self.singleplayer_btn = Gtk.Button(label=_("Singleplayer"))
        self.singleplayer_btn.set_size_request(160, 52)
        self.singleplayer_btn.add_css_class("pill")
        self.singleplayer_btn.add_css_class("suggested-action")
        self._buttons_box.append(self.singleplayer_btn)

        self.multiplayer_btn = Gtk.Button(label=_("Multiplayer"))
        self.multiplayer_btn.set_size_request(160, 52)
        self.multiplayer_btn.add_css_class("pill")
        self._buttons_box.append(self.multiplayer_btn)

        self._hero_box.append(self._buttons_box)
        self.append(self._hero_box)

        how_to_play_content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        how_to_play_content.set_halign(Gtk.Align.CENTER)
        how_to_play_content.set_valign(Gtk.Align.CENTER)

        how_to_play_icon = Gtk.Image.new_from_icon_name("help-about-symbolic")
        how_to_play_icon.set_pixel_size(15)
        how_to_play_content.append(how_to_play_icon)
        how_to_play_content.append(Gtk.Label(label=_("How to play")))

        self.how_to_play_btn = Gtk.Button()
        self.how_to_play_btn.set_child(how_to_play_content)
        self.how_to_play_btn.set_halign(Gtk.Align.CENTER)
        self.how_to_play_btn.set_margin_bottom(20)
        self.how_to_play_btn.add_css_class("flat")
        self.how_to_play_btn.add_css_class("how-to-play-link")
        self.how_to_play_btn.set_cursor_from_name("pointer")
        self.append(self.how_to_play_btn)

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        (
            icon_px,
            hero_spacing,
            margin_top,
            margin_bottom,
            margin_h,
            btn_w,
            btn_h,
            btn_spacing,
            help_margin_bottom,
        ) = _MAIN_VIEW_METRICS[normalized]
        self._icon.set_pixel_size(icon_px)
        self._hero_box.set_spacing(hero_spacing)
        self._hero_box.set_margin_top(margin_top)
        self._hero_box.set_margin_bottom(margin_bottom)
        self._hero_box.set_margin_start(margin_h)
        self._hero_box.set_margin_end(margin_h)
        self._buttons_box.set_spacing(btn_spacing)
        self.singleplayer_btn.set_size_request(btn_w, btn_h)
        self.multiplayer_btn.set_size_request(btn_w, btn_h)
        self.how_to_play_btn.set_margin_bottom(help_margin_bottom)


class SingleplayerSetupView(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._size_tier = SIZE_TIER_NORMAL

        self._content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        self._content_box.set_margin_top(20)
        self._content_box.set_margin_bottom(28)
        self._content_box.set_margin_start(20)
        self._content_box.set_margin_end(20)
        content_box = self._content_box

        title_label = Gtk.Label(label=_("Welcome to Stacks!"))
        title_label.add_css_class("title-1")
        title_label.set_wrap(True)
        title_label.set_justify(Gtk.Justification.CENTER)
        content_box.append(title_label)

        subtitle_label = Gtk.Label(label=_("Configure your game settings"))
        subtitle_label.add_css_class("subtitle")
        subtitle_label.add_css_class("dim-label")
        content_box.append(subtitle_label)

        self.rules_group = RulesPreferencesGroup(include_opponents=True)
        self.rules_group.set_title(_("Game Settings"))
        self.rules_group.set_description(_("Configure how the game starts"))
        content_box.append(self.rules_group)

        self.opponents_spin = self.rules_group.opponents_spin
        self.ai_difficulty_row = self.rules_group.ai_difficulty_row
        self.cards_spin = self.rules_group.cards_spin
        self.card_stacking = self.rules_group.card_stacking
        self.draw_card_stacking = self.rules_group.draw_card_stacking
        self.draw_card_queuing = self.rules_group.draw_card_queuing
        self.keep_turn_after_draw_penalty = self.rules_group.keep_turn_after_draw_penalty
        self.skip_card_queuing = self.rules_group.skip_card_queuing
        self.skip_multiple_turns = self.rules_group.skip_multiple_turns
        self.skip_multiple_players = self.rules_group.skip_multiple_players
        self.draw_until_playable = self.rules_group.draw_until_playable
        self.allow_pass = self.rules_group.allow_pass

        self._loading_settings = False
        self._settings_dirty = False
        self._save_timer_id: Optional[int] = None
        self._load_saved_settings()
        self._connect_settings_signals()

        buttons_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        buttons_box.set_halign(Gtk.Align.CENTER)
        buttons_box.set_margin_top(8)

        self.new_game_btn = Gtk.Button(label=_("Start New Game"))
        self.new_game_btn.set_size_request(160, 50)
        self.new_game_btn.add_css_class("pill")
        self.new_game_btn.add_css_class("suggested-action")
        buttons_box.append(self.new_game_btn)

        content_box.append(buttons_box)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(640)
        clamp.set_tightening_threshold(440)
        clamp.set_child(content_box)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)
        scroll.set_hexpand(True)
        scroll.set_child(clamp)
        self.append(scroll)

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        spacing, margin_top, margin_bottom, margin_h, btn_w, btn_h = _SETUP_VIEW_METRICS[normalized]
        self._content_box.set_spacing(spacing)
        self._content_box.set_margin_top(margin_top)
        self._content_box.set_margin_bottom(margin_bottom)
        self._content_box.set_margin_start(margin_h)
        self._content_box.set_margin_end(margin_h)
        self.new_game_btn.set_size_request(btn_w, btn_h)

    def _load_saved_settings(self):
        saved = load_singleplayer_settings()
        self._loading_settings = True
        try:
            if self.opponents_spin is not None:
                self.opponents_spin.set_value(saved.opponents)
            if self.ai_difficulty_row is not None:
                try:
                    difficulty_idx = AI_DIFFICULTY_OPTIONS.index(saved.ai_difficulty)
                except ValueError:
                    difficulty_idx = AI_DIFFICULTY_OPTIONS.index(DEFAULT_AI_DIFFICULTY)
                self.ai_difficulty_row.set_selected(difficulty_idx)
            self.rules_group.set_rules(saved.rules)
        finally:
            self._loading_settings = False

    def _connect_settings_signals(self):
        if self.opponents_spin is not None:
            self.opponents_spin.connect("notify::value", self._on_setting_changed)
        if self.ai_difficulty_row is not None:
            self.ai_difficulty_row.connect("notify::selected", self._on_setting_changed)
        self.cards_spin.connect("notify::value", self._on_setting_changed)
        self.card_stacking.connect("notify::active", self._on_setting_changed)
        self.draw_card_stacking.connect("notify::active", self._on_setting_changed)
        self.draw_card_queuing.connect("notify::active", self._on_setting_changed)
        self.keep_turn_after_draw_penalty.connect("notify::active", self._on_setting_changed)
        self.skip_card_queuing.connect("notify::active", self._on_setting_changed)
        self.skip_multiple_turns.connect("notify::active", self._on_setting_changed)
        self.skip_multiple_players.connect("notify::active", self._on_setting_changed)
        self.draw_until_playable.connect("notify::active", self._on_setting_changed)
        self.allow_pass.connect("notify::active", self._on_setting_changed)

    def _on_setting_changed(self, *_args):
        if self._loading_settings:
            return
        self._settings_dirty = True
        if self._save_timer_id is not None:
            GLib.source_remove(self._save_timer_id)
        self._save_timer_id = GLib.timeout_add(250, self._on_save_timeout)

    def _on_save_timeout(self) -> bool:
        self._save_timer_id = None
        self.flush_saved_settings()
        return False

    def flush_saved_settings(self):
        if self._save_timer_id is not None:
            GLib.source_remove(self._save_timer_id)
            self._save_timer_id = None
        if not self._settings_dirty:
            return
        self.save_settings()

    def save_settings(self):
        if self._save_timer_id is not None:
            GLib.source_remove(self._save_timer_id)
            self._save_timer_id = None
        self._settings_dirty = False
        try:
            rules = self.get_rules()
        except InvalidRulesError:
            return
        save_singleplayer_settings(
            SingleplayerSettings(
                opponents=self.get_opponents_count(),
                ai_difficulty=self.get_ai_difficulty(),
                rules=rules,
            )
        )

    def get_opponents_count(self) -> int:
        assert self.opponents_spin is not None
        return int(self.opponents_spin.get_value())

    def get_ai_difficulty(self) -> str:
        if self.ai_difficulty_row is None:
            return DEFAULT_AI_DIFFICULTY
        idx = int(self.ai_difficulty_row.get_selected())
        if 0 <= idx < len(AI_DIFFICULTY_OPTIONS):
            return AI_DIFFICULTY_OPTIONS[idx]
        return DEFAULT_AI_DIFFICULTY

    def get_rules(self) -> dict[str, Any]:
        return self.rules_group.get_rules()


class MultiplayerRulesSetupView(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self._size_tier = SIZE_TIER_NORMAL

        self._content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        self._content_box.set_margin_top(20)
        self._content_box.set_margin_bottom(28)
        self._content_box.set_margin_start(20)
        self._content_box.set_margin_end(20)
        content_box = self._content_box

        self.title_label = Gtk.Label(label=_("Create New Room"))
        self.title_label.add_css_class("title-1")
        self.title_label.set_wrap(True)
        self.title_label.set_justify(Gtk.Justification.CENTER)
        content_box.append(self.title_label)

        self.subtitle_label = Gtk.Label(label=_("Configure game rules for the new room"))
        self.subtitle_label.add_css_class("subtitle")
        self.subtitle_label.add_css_class("dim-label")
        content_box.append(self.subtitle_label)

        self.rules_group = RulesPreferencesGroup(include_opponents=False)
        self.rules_group.set_title(_("Room Rules"))
        self.rules_group.set_description(_("Choose the rules that will apply in this room"))
        content_box.append(self.rules_group)

        buttons_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        buttons_box.set_halign(Gtk.Align.CENTER)
        buttons_box.set_margin_top(8)

        self.create_room_btn = Gtk.Button(label=_("Create Room"))
        self.create_room_btn.set_size_request(160, 50)
        self.create_room_btn.add_css_class("pill")
        self.create_room_btn.add_css_class("suggested-action")
        buttons_box.append(self.create_room_btn)

        content_box.append(buttons_box)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(640)
        clamp.set_tightening_threshold(440)
        clamp.set_child(content_box)

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_vexpand(True)
        self.scroll.set_hexpand(True)
        self.scroll.set_child(clamp)
        self.append(self.scroll)

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        spacing, margin_top, margin_bottom, margin_h, btn_w, btn_h = _SETUP_VIEW_METRICS[normalized]
        self._content_box.set_spacing(spacing)
        self._content_box.set_margin_top(margin_top)
        self._content_box.set_margin_bottom(margin_bottom)
        self._content_box.set_margin_start(margin_h)
        self._content_box.set_margin_end(margin_h)
        self.create_room_btn.set_size_request(btn_w, btn_h)

    def configure(self, room_name: str, initial_rules: dict[str, Any]):
        self.subtitle_label.set_label(
            _("Configure game rules for #{room}").format(room=room_name)
        )
        self.rules_group.set_rules(initial_rules)
        self.rules_group.set_expanded(False)
        adj = self.scroll.get_vadjustment()
        adj.set_value(adj.get_lower())

    def get_rules(self) -> dict[str, Any]:
        return self.rules_group.get_rules()

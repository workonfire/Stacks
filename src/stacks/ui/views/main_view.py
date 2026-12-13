from typing import Any
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw
from stackslib.exceptions import InvalidRulesError
from stackslib.rules import DEFAULT_RULES, normalize_rules
from ...game.difficulty import ai_difficulty_labels
from ...i18n import _
from ...settings import (
    AI_DIFFICULTY_OPTIONS,
    DEFAULT_AI_DIFFICULTY,
    SingleplayerSettings,
    load_singleplayer_settings,
    save_singleplayer_settings,
)

__all__ = [
    "MainView",
    "RulesPreferencesGroup",
    "SingleplayerSetupView",
    "MultiplayerRulesSetupView",
]


class MainView(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        self.set_vexpand(True)
        self.set_hexpand(True)

        hero_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        hero_box.set_margin_top(48)
        hero_box.set_margin_bottom(24)
        hero_box.set_margin_start(32)
        hero_box.set_margin_end(32)
        hero_box.set_valign(Gtk.Align.CENTER)
        hero_box.set_halign(Gtk.Align.CENTER)
        hero_box.set_vexpand(True)

        icon = Gtk.Image.new_from_icon_name("eu.wzium.Stacks")
        icon.set_pixel_size(128)
        hero_box.append(icon)

        title_label = Gtk.Label(label=_("Welcome to Stacks!"))
        title_label.add_css_class("title-1")
        title_label.set_justify(Gtk.Justification.CENTER)
        hero_box.append(title_label)

        buttons_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        buttons_box.set_halign(Gtk.Align.CENTER)

        self.singleplayer_btn = Gtk.Button(label=_("Singleplayer"))
        self.singleplayer_btn.set_size_request(160, 52)
        self.singleplayer_btn.add_css_class("pill")
        self.singleplayer_btn.add_css_class("suggested-action")
        buttons_box.append(self.singleplayer_btn)

        self.multiplayer_btn = Gtk.Button(label=_("Multiplayer"))
        self.multiplayer_btn.set_size_request(160, 52)
        self.multiplayer_btn.add_css_class("pill")
        buttons_box.append(self.multiplayer_btn)

        hero_box.append(buttons_box)
        self.append(hero_box)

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


class RulesPreferencesGroup(Adw.PreferencesGroup):
    def __init__(self, include_opponents: bool = False, *, rules_expanded: bool = False):
        super().__init__()
        self.opponents_spin: Adw.SpinRow | None = None
        self.ai_difficulty_row: Adw.ComboRow | None = None

        if include_opponents:
            self.opponents_spin = Adw.SpinRow()
            self.opponents_spin.set_title(_("Computer opponents"))
            self.opponents_spin.set_subtitle(_("Number of computer players to play against"))
            self.opponents_spin.set_adjustment(
                Gtk.Adjustment(value=1, lower=1, upper=5, step_increment=1)
            )
            self.opponents_spin.set_digits(0)
            self.add(self.opponents_spin)

            self.ai_difficulty_row = Adw.ComboRow()
            self.ai_difficulty_row.set_title(_("AI difficulty"))
            self.ai_difficulty_row.set_subtitle(_("How smart the computer opponents play"))
            self.ai_difficulty_row.set_model(Gtk.StringList.new(ai_difficulty_labels()))
            self.ai_difficulty_row.set_selected(
                AI_DIFFICULTY_OPTIONS.index(DEFAULT_AI_DIFFICULTY)
            )
            self.add(self.ai_difficulty_row)

        self.cards_spin = Adw.SpinRow()
        self.cards_spin.set_title(_("Starting cards"))
        self.cards_spin.set_subtitle(_("How many cards to give each player upon game launch"))
        self.cards_spin.set_adjustment(
            Gtk.Adjustment(
                value=DEFAULT_RULES["starting_cards"],
                lower=2,
                upper=50,
                step_increment=1,
            )
        )
        self.cards_spin.set_digits(0)
        self.add(self.cards_spin)

        self.rules_expander = Adw.ExpanderRow()
        self.rules_expander.set_title(_("Game rules"))
        self.rules_expander.set_subtitle(
            _("Customize stacking, penalties, skips, and drawing")
        )
        self.rules_expander.set_expanded(rules_expanded)
        self.add(self.rules_expander)

        self.card_stacking = Adw.SwitchRow()
        self.card_stacking.set_title(_("Card stacking"))
        self.card_stacking.set_subtitle(_("Automatically play matching non-draw cards"))
        self.card_stacking.set_active(bool(DEFAULT_RULES["card_stacking"]))
        self.rules_expander.add_row(self.card_stacking)

        self.draw_card_stacking = Adw.SwitchRow()
        self.draw_card_stacking.set_title(_("Draw card stacking (+2 / +4)"))
        self.draw_card_stacking.set_subtitle(
            _("Automatically play matching +2 and +4 cards together")
        )
        self.draw_card_stacking.set_active(bool(DEFAULT_RULES["draw_card_stacking"]))
        self.rules_expander.add_row(self.draw_card_stacking)

        self.draw_card_queuing = Adw.SwitchRow()
        self.draw_card_queuing.set_title(_("Draw card queuing"))
        self.draw_card_queuing.set_subtitle(
            _("Chain +2 and +4 penalties onto the next player")
        )
        self.draw_card_queuing.set_active(bool(DEFAULT_RULES["draw_card_queuing"]))
        self.rules_expander.add_row(self.draw_card_queuing)

        self.keep_turn_after_draw_penalty = Adw.SwitchRow()
        self.keep_turn_after_draw_penalty.set_title(_("Keep turn after draw penalty"))
        self.keep_turn_after_draw_penalty.set_subtitle(
            _("Allow playing a card right after being forced to draw +2 or +4")
        )
        self.keep_turn_after_draw_penalty.set_active(
            bool(DEFAULT_RULES.get("keep_turn_after_draw_penalty", False))
        )
        self.rules_expander.add_row(self.keep_turn_after_draw_penalty)

        self.skip_card_queuing = Adw.SwitchRow()
        self.skip_card_queuing.set_title(_("Skip card queuing"))
        self.skip_card_queuing.set_subtitle(
            _("Chain Skip cards onto the next player instead of blocking immediately")
        )
        self.skip_card_queuing.set_active(
            bool(DEFAULT_RULES.get("skip_card_queuing", False))
        )
        self.rules_expander.add_row(self.skip_card_queuing)

        self._syncing_exclusive_rules = False

        self.skip_multiple_turns = Adw.SwitchRow()
        self.skip_multiple_turns.set_title(_("Stack skips on one player"))
        self.skip_multiple_turns.set_subtitle(
            _("Block the target player for multiple turns when Skip cards are stacked or queued")
        )
        self.skip_multiple_turns.set_active(
            bool(DEFAULT_RULES.get("skip_multiple_turns", False))
        )
        self.skip_multiple_turns.connect(
            "notify::active", self._on_skip_multiple_turns_toggled
        )
        self.rules_expander.add_row(self.skip_multiple_turns)

        self.skip_multiple_players = Adw.SwitchRow()
        self.skip_multiple_players.set_title(_("Stack skips across players"))
        self.skip_multiple_players.set_subtitle(
            _("Skip multiple consecutive players for one turn each when Skip cards are stacked or queued")
        )
        self.skip_multiple_players.set_active(
            bool(DEFAULT_RULES.get("skip_multiple_players", False))
        )
        self.skip_multiple_players.connect(
            "notify::active", self._on_skip_multiple_players_toggled
        )
        self.rules_expander.add_row(self.skip_multiple_players)

        self.draw_until_playable = Adw.SwitchRow()
        self.draw_until_playable.set_title(_("Draw until playable"))
        self.draw_until_playable.set_subtitle(
            _("Keep drawing until you get a playable card instead of drawing once")
        )
        self.draw_until_playable.set_active(bool(DEFAULT_RULES["draw_until_playable"]))
        self.rules_expander.add_row(self.draw_until_playable)

        self.allow_pass = Adw.SwitchRow()
        self.allow_pass.set_title(_("Allow passing"))
        self.allow_pass.set_subtitle(_("Allow players to pass their turn"))
        self.allow_pass.set_active(bool(DEFAULT_RULES["allow_pass"]))
        self.rules_expander.add_row(self.allow_pass)

    def set_expanded(self, expanded: bool):
        self.rules_expander.set_expanded(expanded)

    def _on_skip_multiple_turns_toggled(self, row: Adw.SwitchRow, _param):
        if self._syncing_exclusive_rules or not row.get_active():
            return
        if self.skip_multiple_players.get_active():
            self._syncing_exclusive_rules = True
            try:
                self.skip_multiple_players.set_active(False)
            finally:
                self._syncing_exclusive_rules = False

    def _on_skip_multiple_players_toggled(self, row: Adw.SwitchRow, _param):
        if self._syncing_exclusive_rules or not row.get_active():
            return
        if self.skip_multiple_turns.get_active():
            self._syncing_exclusive_rules = True
            try:
                self.skip_multiple_turns.set_active(False)
            finally:
                self._syncing_exclusive_rules = False

    def get_rules(self) -> dict[str, Any]:
        return normalize_rules({
            "starting_cards": int(self.cards_spin.get_value()),
            "card_stacking": self.card_stacking.get_active(),
            "draw_card_stacking": self.draw_card_stacking.get_active(),
            "draw_card_queuing": self.draw_card_queuing.get_active(),
            "keep_turn_after_draw_penalty": self.keep_turn_after_draw_penalty.get_active(),
            "skip_card_queuing": self.skip_card_queuing.get_active(),
            "skip_multiple_turns": self.skip_multiple_turns.get_active(),
            "skip_multiple_players": self.skip_multiple_players.get_active(),
            "draw_until_playable": self.draw_until_playable.get_active(),
            "allow_pass": self.allow_pass.get_active(),
        })

    def set_rules(self, rules: dict[str, Any]):
        normalized = normalize_rules(rules)
        starting_cards = int(normalized["starting_cards"])
        adj = self.cards_spin.get_adjustment()
        if adj is not None and starting_cards > adj.get_upper():
            adj.set_upper(starting_cards)
        self._syncing_exclusive_rules = True
        try:
            self.cards_spin.set_value(starting_cards)
            self.card_stacking.set_active(bool(normalized["card_stacking"]))
            self.draw_card_stacking.set_active(bool(normalized["draw_card_stacking"]))
            self.draw_card_queuing.set_active(bool(normalized["draw_card_queuing"]))
            self.keep_turn_after_draw_penalty.set_active(
                bool(normalized.get("keep_turn_after_draw_penalty", False))
            )
            self.skip_card_queuing.set_active(
                bool(normalized.get("skip_card_queuing", False))
            )
            self.skip_multiple_turns.set_active(
                bool(normalized.get("skip_multiple_turns", False))
            )
            self.skip_multiple_players.set_active(
                bool(normalized.get("skip_multiple_players", False))
            )
            self.draw_until_playable.set_active(bool(normalized["draw_until_playable"]))
            self.allow_pass.set_active(bool(normalized["allow_pass"]))
        finally:
            self._syncing_exclusive_rules = False


class SingleplayerSetupView(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)

        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        content_box.set_margin_top(20)
        content_box.set_margin_bottom(28)
        content_box.set_margin_start(20)
        content_box.set_margin_end(20)

        title_label = Gtk.Label(label=_("Welcome to Stacks!"))
        title_label.add_css_class("title-1")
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
        self.save_settings()

    def save_settings(self):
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

        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        content_box.set_margin_top(20)
        content_box.set_margin_bottom(28)
        content_box.set_margin_start(20)
        content_box.set_margin_end(20)

        self.title_label = Gtk.Label(label=_("Create New Room"))
        self.title_label.add_css_class("title-1")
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

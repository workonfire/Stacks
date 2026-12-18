from typing import Any
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Adw, Gtk
from stackslib.rules import DEFAULT_RULES, normalize_rules
from ....game.difficulty import ai_difficulty_labels
from ....i18n import _
from ....settings import AI_DIFFICULTY_OPTIONS, DEFAULT_AI_DIFFICULTY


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

        self._syncing_exclusive_rules = False

        self.card_stacking = self._add_rule_switch(
            _("Card stacking"),
            _("Automatically play matching non-draw cards"),
            bool(DEFAULT_RULES["card_stacking"]),
        )
        self.draw_card_stacking = self._add_rule_switch(
            _("Draw card stacking (+2 / +4)"),
            _("Automatically play matching +2 and +4 cards together"),
            bool(DEFAULT_RULES["draw_card_stacking"]),
        )
        self.draw_card_queuing = self._add_rule_switch(
            _("Draw card queuing"),
            _("Chain +2 and +4 penalties onto the next player"),
            bool(DEFAULT_RULES["draw_card_queuing"]),
        )
        self.keep_turn_after_draw_penalty = self._add_rule_switch(
            _("Keep turn after draw penalty"),
            _("Allow playing a card right after being forced to draw +2 or +4"),
            bool(DEFAULT_RULES.get("keep_turn_after_draw_penalty", False)),
        )
        self.skip_card_queuing = self._add_rule_switch(
            _("Skip card queuing"),
            _("Chain Skip cards onto the next player instead of blocking immediately"),
            bool(DEFAULT_RULES.get("skip_card_queuing", False)),
        )
        self.skip_multiple_turns = self._add_rule_switch(
            _("Stack skips on one player"),
            _("Block the target player for multiple turns when Skip cards are stacked or queued"),
            bool(DEFAULT_RULES.get("skip_multiple_turns", False)),
        )
        self.skip_multiple_turns.connect("notify::active", self._on_skip_multiple_turns_toggled)

        self.skip_multiple_players = self._add_rule_switch(
            _("Stack skips across players"),
            _("Skip multiple consecutive players for one turn each when Skip cards are stacked or queued"),
            bool(DEFAULT_RULES.get("skip_multiple_players", False)),
        )
        self.skip_multiple_players.connect("notify::active", self._on_skip_multiple_players_toggled)

        self.draw_until_playable = self._add_rule_switch(
            _("Draw until playable"),
            _("Keep drawing until you get a playable card instead of drawing once"),
            bool(DEFAULT_RULES["draw_until_playable"]),
        )
        self.allow_pass = self._add_rule_switch(
            _("Allow passing"),
            _("Allow players to pass their turn"),
            bool(DEFAULT_RULES["allow_pass"]),
        )

    def _add_rule_switch(self, title: str, subtitle: str, active: bool) -> Adw.SwitchRow:
        row = Adw.SwitchRow()
        row.set_title(title)
        row.set_subtitle(subtitle)
        row.set_active(active)
        self.rules_expander.add_row(row)
        return row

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

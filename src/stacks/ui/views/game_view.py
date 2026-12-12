from collections import Counter
from typing import Any, Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GLib
from stackslib.enums import CardColor, CardType
from stackslib.game import Card, Game, Player
from ...game.cards import format_card_type, sort_hand_cards
from ...game.feedback import PlayFeedback
from ...game.singleplayer import SingleplayerActionResult, SingleplayerSession
from ...game.stats import GameStats, GameStatsTracker
from ...i18n import _, _n
from ...multiplayer.state import MultiplayerGameState
from ...settings import COMPUTER_SPEED_DELAYS_MS, AppPreferences
from ..widgets.color_picker_dialog import show_color_picker_dialog
from ..widgets.dialogs import show_error_dialog
from ..widgets.game_widgets import CardButton, EventBanner, PlayerCard, TableCardView


class GameView(Gtk.Box):
    def __init__(
        self,
        on_game_finished: Optional[Callable[[GameStats], None]] = None,
        preferences: Optional[AppPreferences] = None,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.set_margin_start(12)
        self.set_margin_end(12)

        self.on_game_finished = on_game_finished
        self.preferences = preferences or AppPreferences()
        self.parent_window: Optional[Gtk.Window] = None
        self.is_multiplayer = False
        self.player_cards: dict[Any, PlayerCard] = {}
        self._computer_timer_id: Optional[int] = None
        self._play_anim_timer_id: Optional[int] = None
        self._stack_stagger_timer_ids: list[int] = []
        self._is_animating_play = False
        self._pending_wild_button: Optional[CardButton] = None
        self._active_color_dialog: Optional[Adw.MessageDialog] = None
        self._draw_btn: Optional[Gtk.Button] = None
        self._pass_btn: Optional[Gtk.Button] = None
        self._last_stack_badge_count = 1
        self._last_stacked_cards: list[Card] = []
        self._animate_table_card = False
        self._scroll_hand_to_end = False
        self._animate_drawn_cards = False
        self._prev_human_hand_len = 0
        self._prev_human_hand_counts: Counter[tuple[Optional[CardType], Optional[CardColor]]] = Counter()

        self.stats = GameStatsTracker()
        self.sp_session = SingleplayerSession(self.stats)
        self.mp_state = MultiplayerGameState()

        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.main_scroll = Gtk.ScrolledWindow()
        self.main_scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.main_scroll.set_child(self.content_box)
        self.main_scroll.set_vexpand(True)
        self.main_scroll.set_hexpand(True)
        self.append(self.main_scroll)

        self._build_layout()

    @property
    def is_multiplayer_active(self) -> bool:
        return self.mp_state.active

    def has_active_color_dialog(self) -> bool:
        return self._active_color_dialog is not None

    def play_card_at_index(self, index: int) -> bool:
        if self._is_animating_play or self._active_color_dialog is not None:
            return False
        buttons = [
            child for child in list(self.hand_box) if isinstance(child, CardButton)
        ]
        if not (0 <= index < len(buttons)):
            return False
        btn = buttons[index]
        if not btn.get_sensitive():
            return False
        self._on_card_clicked(btn.card, btn)
        return True

    def trigger_draw(self) -> bool:
        if (
            self._is_animating_play
            or self._active_color_dialog is not None
            or self._draw_btn is None
            or not self._draw_btn.get_sensitive()
        ):
            return False
        self._on_draw_card()
        return True

    def trigger_pass(self) -> bool:
        if (
            self._is_animating_play
            or self._active_color_dialog is not None
            or self._pass_btn is None
            or not self._pass_btn.get_sensitive()
        ):
            return False
        self._on_pass_turn()
        return True

    def _build_layout(self):
        info_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
        info_box.set_halign(Gtk.Align.CENTER)

        self.cards_left_label = Gtk.Label()
        info_box.append(self.cards_left_label)

        self.pending_draw_pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.pending_draw_pill.set_valign(Gtk.Align.CENTER)
        self.pending_draw_pill.add_css_class("pending-draw-pill")
        self.pending_draw_pill.set_visible(False)

        pending_icon = Gtk.Image.new_from_icon_name("dialog-warning-symbolic")
        pending_icon.set_pixel_size(14)
        self.pending_draw_pill.append(pending_icon)

        self.pending_draw_label = Gtk.Label(label="")
        self.pending_draw_label.add_css_class("numeric")
        self.pending_draw_pill.append(self.pending_draw_label)

        info_box.append(self.pending_draw_pill)

        self.pending_skip_pill = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.pending_skip_pill.set_valign(Gtk.Align.CENTER)
        self.pending_skip_pill.add_css_class("pending-skip-pill")
        self.pending_skip_pill.set_visible(False)

        pending_skip_icon = Gtk.Image.new_from_icon_name("cross-symbolic")
        pending_skip_icon.set_pixel_size(14)
        self.pending_skip_pill.append(pending_skip_icon)

        self.pending_skip_label = Gtk.Label(label="")
        self.pending_skip_label.add_css_class("numeric")
        self.pending_skip_pill.append(self.pending_skip_label)

        info_box.append(self.pending_skip_pill)
        self.content_box.append(info_box)

        self.event_banner = EventBanner()
        self.content_box.append(self.event_banner)

        self.table_card_view = TableCardView()
        self.content_box.append(self.table_card_view)

        self.players_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.players_box.set_halign(Gtk.Align.CENTER)
        self.players_box.set_homogeneous(True)

        self.players_scroll = Gtk.ScrolledWindow()
        self.players_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.players_scroll.set_propagate_natural_height(True)
        self.players_scroll.set_overlay_scrolling(True)
        self.players_scroll.set_kinetic_scrolling(True)
        self.players_scroll.set_hexpand(True)
        self.players_scroll.set_child(self.players_box)
        self.content_box.append(self.players_scroll)

        hand_label = Gtk.Label()
        hand_label.set_markup(_("<b>Your cards:</b>"))
        self.content_box.append(hand_label)

        self.hand_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.hand_box.set_halign(Gtk.Align.CENTER)
        self.hand_box.set_valign(Gtk.Align.CENTER)
        self.hand_box.set_hexpand(True)
        self.hand_box.set_vexpand(False)
        self.hand_box.add_css_class("hand-box")

        self.hand_scroll = Gtk.ScrolledWindow()
        self.hand_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.hand_scroll.set_propagate_natural_height(True)
        self.hand_scroll.set_overlay_scrolling(True)
        self.hand_scroll.set_kinetic_scrolling(True)
        self.hand_scroll.set_hexpand(True)
        self.hand_scroll.set_vexpand(False)
        self.hand_scroll.set_overflow(Gtk.Overflow.HIDDEN)
        self.hand_scroll.add_css_class("card")
        self.hand_scroll.add_css_class("hand-scroll")
        self.hand_scroll.set_child(self.hand_box)

        scroll_controller = Gtk.EventControllerScroll.new(
            Gtk.EventControllerScrollFlags.VERTICAL
        )
        scroll_controller.connect("scroll", self._on_hand_scroll, self.hand_scroll)
        self.hand_scroll.add_controller(scroll_controller)
        self.content_box.append(self.hand_scroll)

        self.action_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self.action_box.set_halign(Gtk.Align.CENTER)
        self.action_box.set_margin_top(12)
        self.content_box.append(self.action_box)

    def _get_parent_window(self) -> Optional[Gtk.Window]:
        root = self.get_root()
        if isinstance(root, Gtk.Window):
            self.parent_window = root
            return root
        return self.parent_window

    def _set_parent_window(self, parent_window: Optional[Gtk.Window]):
        if parent_window is not None:
            self.parent_window = parent_window
            return
        root = self.get_root()
        if isinstance(root, Gtk.Window):
            self.parent_window = root

    def _clear_players_box(self):
        for child in list(self.players_box):
            self.players_box.remove(child)
        self.player_cards.clear()

    def _cancel_play_animations(self):
        if self._play_anim_timer_id is not None:
            GLib.source_remove(self._play_anim_timer_id)
            self._play_anim_timer_id = None
        for timer_id in self._stack_stagger_timer_ids:
            GLib.source_remove(timer_id)
        self._stack_stagger_timer_ids.clear()
        self._is_animating_play = False

    def _get_active_rules(self) -> dict[str, Any]:
        return self.mp_state.rules if self.mp_state.active else self.sp_session.rules

    def _get_pending_draw(self) -> tuple[int, Optional[CardType]]:
        if self.mp_state.active:
            return self.mp_state.pending_draw, self.mp_state.pending_draw_card_type
        return self.sp_session.pending_draw

    def _get_pending_skips(self) -> int:
        if self.mp_state.active:
            return self.mp_state.pending_skips
        return self.sp_session.pending_skips

    def _has_drawn_this_turn(self) -> bool:
        if self.mp_state.active:
            return self.mp_state.has_drawn_this_turn
        return self.sp_session.has_drawn_this_turn

    def _is_card_playable(self, card: Card) -> bool:
        if self.mp_state.active:
            return self.mp_state.is_card_playable(card)
        return self.sp_session.is_card_playable(card)

    def _should_auto_stack_card(self, card: Card) -> bool:
        rules = self._get_active_rules()
        if card.card_type in (CardType.CARD_PLUS_2, CardType.CARD_PLUS_4):
            return bool(rules.get("draw_card_stacking", False))
        if not card.is_wild:
            return bool(rules.get("card_stacking", False))
        return False

    def _update_pending_draw_pill(
        self,
        pending_draw: int,
        pending_card_type: Optional[CardType],
    ):
        if pending_draw > 0:
            if pending_card_type is not None:
                label = _("Queued draw: +{count} ({card})").format(
                    count=pending_draw,
                    card=format_card_type(pending_card_type),
                )
            else:
                label = _("Queued draw: +{count}").format(count=pending_draw)
            self.pending_draw_label.set_label(label)
            self.pending_draw_pill.set_visible(True)
        else:
            self.pending_draw_pill.set_visible(False)

    def _update_pending_skip_pill(self, pending_skips: int):
        if pending_skips > 0:
            rules = self._get_active_rules()
            skip_multiple_turns = bool(rules.get("skip_multiple_turns", False))
            skip_multiple_players = bool(rules.get("skip_multiple_players", False))
            if skip_multiple_turns:
                label = _n(
                    "Queued skip: {count} turn",
                    "Queued skips: {count} turns",
                    pending_skips,
                ).format(count=pending_skips)
            elif skip_multiple_players:
                label = _n(
                    "Queued skip: {count} player",
                    "Queued skips: {count} players",
                    pending_skips,
                ).format(count=pending_skips)
            else:
                label = _n(
                    "Queued skip: {count}",
                    "Queued skips: {count}",
                    pending_skips,
                ).format(count=pending_skips)
            self.pending_skip_label.set_label(label)
            self.pending_skip_pill.set_visible(True)
        else:
            self.pending_skip_pill.set_visible(False)

    def set_preferences(self, preferences: AppPreferences):
        self.preferences = preferences
        if self.mp_state.active or self.sp_session.active:
            self.update_game(animate_counts=False)

    def _get_computer_delays(self) -> tuple[int, int, int]:
        return COMPUTER_SPEED_DELAYS_MS.get(
            self.preferences.computer_speed,
            COMPUTER_SPEED_DELAYS_MS["normal"],
        )

    def _reset_view_state(
        self,
        prev_hand_len: int = 0,
        prev_hand_cards: Optional[list[Card]] = None,
    ):
        self._last_stack_badge_count = 1
        self._last_stacked_cards = []
        self._animate_table_card = False
        self._scroll_hand_to_end = False
        self._animate_drawn_cards = False
        self._prev_human_hand_len = prev_hand_len
        self._prev_human_hand_counts = Counter(
            (card.card_type, card.color) for card in (prev_hand_cards or [])
        )
        self.stats.reset()
        self._clear_players_box()
        self._update_pending_draw_pill(0, None)
        self._update_pending_skip_pill(0)
        self.main_scroll.get_vadjustment().set_value(0.0)
        self.hand_scroll.get_hadjustment().set_value(0.0)

    def setup_game(
        self,
        game: Game,
        human_player: Player,
        is_multiplayer: bool = False,
        parent_window: Optional[Gtk.Window] = None,
    ):
        self.stop_game()
        self.is_multiplayer = is_multiplayer
        self._set_parent_window(parent_window)
        self.sp_session.start(game, human_player, is_multiplayer=is_multiplayer)
        self._reset_view_state(
            prev_hand_len=len(human_player.hand),
            prev_hand_cards=human_player.hand,
        )

        for player in game.players:
            card_widget = PlayerCard(player)
            self.player_cards[player] = card_widget
            self.players_box.append(card_widget)

        self.event_banner.set_event(
            _("Game started! Your turn.")
            if game.turn == human_player
            else _("Game started! Turn: {name}").format(name=game.turn.name),
            icon_name="dialog-information-symbolic",
            style="neutral",
            pulse=False,
        )
        self.update_game(animate_counts=False)
        self._animate_drawn_cards = True

        if self.sp_session.should_schedule_computer:
            self._schedule_computer_turn(initial=True)

    def setup_multiplayer_game(
        self,
        on_play: Callable[[Card, Optional[CardColor]], None],
        on_draw: Callable[[], None],
        on_pass: Callable[[], None],
        parent_window: Optional[Gtk.Window] = None,
    ):
        self.stop_game()
        self.is_multiplayer = True
        self._set_parent_window(parent_window)
        self.mp_state.start(on_play=on_play, on_draw=on_draw, on_pass=on_pass)
        self._reset_view_state(prev_hand_len=0)

    def stop_game(self):
        if self._computer_timer_id is not None:
            GLib.source_remove(self._computer_timer_id)
            self._computer_timer_id = None
        self.event_banner.stop_animations()
        self.table_card_view.stop_animations()
        self._cancel_play_animations()
        self._pending_wild_button = None
        self._draw_btn = None
        self._pass_btn = None
        if self._active_color_dialog is not None:
            dialog = self._active_color_dialog
            self._active_color_dialog = None
            dialog.destroy()
        for player_card in self.player_cards.values():
            player_card.stop_animations()
        self.sp_session.stop()
        self._last_stacked_cards = []
        self.pending_draw_pill.set_visible(False)
        self.pending_skip_pill.set_visible(False)
        self.mp_state.stop()

    # --- Multiplayer protocol handlers ---

    def handle_multiplayer_play(self, player_name: str, card_dict: dict[str, Any]):
        self.mp_state.record_play_message(player_name, card_dict)

    def handle_multiplayer_event(self, event_dict: dict[str, Any]):
        self.mp_state.record_event_message(event_dict)

    def handle_multiplayer_info(self, message: str):
        parsed = self.mp_state.record_info_message(message, self.stats)
        if parsed is None:
            return
        if parsed.kind in ("draw", "pass", "skip"):
            self._last_stack_badge_count = 1
            self._last_stacked_cards = []
        if parsed.kind == "draw" and parsed.is_penalty and parsed.actor:
            player_card = self.player_cards.get(parsed.actor)
            if player_card is not None:
                player_card.flash_effect("penalty", duration_ms=1100)
        elif parsed.kind == "skip" and parsed.actor:
            player_card = self.player_cards.get(parsed.actor)
            if player_card is not None:
                player_card.flash_effect("blocked", duration_ms=1000)
        self.event_banner.set_event(
            parsed.message,
            icon_name=parsed.icon_name,
            style=parsed.style,
        )

    def apply_multiplayer_state(self, state: dict[str, Any]):
        if not self.mp_state.active:
            return

        result = self.mp_state.apply_state(
            state=state,
            stats=self.stats,
            has_existing_cards=bool(self.player_cards),
        )

        if not self.mp_state.your_turn and self._is_animating_play:
            self._cancel_play_animations()

        if result.players_order_changed:
            self._clear_players_box()
            for p_data in result.players_data:
                name = str(p_data.get("name", ""))
                p_obj = Player(name, is_computer=bool(p_data.get("is_computer", False)))
                initial = result.prev_counts.get(name, int(p_data.get("cards", 0)))
                card_widget = PlayerCard(p_obj, initial_count=initial)
                self.player_cards[name] = card_widget
                self.players_box.append(card_widget)

        if result.first_state and self.mp_state.turn_name:
            self.event_banner.set_event(
                _("Game started! Your turn.")
                if self.mp_state.your_turn
                else _("Game started! Turn: {name}").format(name=self.mp_state.turn_name),
                icon_name="dialog-information-symbolic",
                style="neutral",
                pulse=False,
            )

        if result.feedback is not None:
            self._last_stack_badge_count = result.total_played
            self._last_stacked_cards = result.stacked_underlays
            self._animate_table_card = True
            self._show_play_feedback(result.feedback)

        if result.finished:
            if result.winner_name:
                self._render_multiplayer_ui(animate_counts=False)
                game_stats = self.stats.build_multiplayer_stats(
                    players_data=result.players_data,
                    winner_name=result.winner_name,
                    you_name=self.mp_state.you_name,
                    table_cards_count=self.mp_state.table_cards_count,
                )
                self.stop_game()
                if self.on_game_finished is not None:
                    self.on_game_finished(game_stats)
            else:
                self.stop_game()
            return

        if result.first_state:
            self._prev_human_hand_len = len(self.mp_state.hand)
            self._prev_human_hand_counts = Counter(
                (card.card_type, card.color) for card in self.mp_state.hand
            )
        self._render_multiplayer_ui(animate_counts=not result.first_state)
        self._animate_drawn_cards = True

    # --- Shared UI rendering ---

    def _render_table_card(self, last_card: Card):
        should_animate = self._animate_table_card
        self._animate_table_card = False
        self.table_card_view.render(
            last_card,
            stack_count=self._last_stack_badge_count,
            stacked_underlays=self._last_stacked_cards,
            animate=should_animate,
            colorblind_mode=self.preferences.colorblind_mode,
        )

    def _render_multiplayer_ui(self, animate_counts: bool = True):
        self.cards_left_label.set_markup(
            _("<b>Cards on table:</b> {count}").format(count=self.mp_state.table_cards_count)
        )
        self._update_pending_draw_pill(
            self.mp_state.pending_draw,
            self.mp_state.pending_draw_card_type,
        )
        self._update_pending_skip_pill(self.mp_state.pending_skips)

        if self.mp_state.top_card is not None:
            self._render_table_card(self.mp_state.top_card)

        for name, card_widget in self.player_cards.items():
            card_widget.set_active(name == self.mp_state.turn_name)
            card_widget.set_skipped_turns(self.mp_state.skipped_turns.get(name, 0))
            card_widget.update_count(self.mp_state.counts.get(name, 0), animate=animate_counts)

        self._render_hand(
            cards=self.mp_state.hand,
            can_interact=self.mp_state.your_turn,
        )
        self._render_actions(
            is_thinking=False,
            is_your_turn=self.mp_state.your_turn,
            waiting_name=self.mp_state.turn_name,
            hand=self.mp_state.hand,
        )

    def update_game(self, animate_counts: bool = True):
        if self.mp_state.active:
            self._render_multiplayer_ui(animate_counts=animate_counts)
            return
        if not self.sp_session.active:
            return
        game = self.sp_session.game
        human = self.sp_session.human_player
        assert game is not None and human is not None

        self.cards_left_label.set_markup(
            _("<b>Cards on table:</b> {count}").format(count=len(game.stack))
        )
        self._update_pending_draw_pill(game.pending_draw, game.pending_draw_card_type)
        self._update_pending_skip_pill(self.sp_session.pending_skips)
        self._render_table_card(game.last_played_card)

        for player in game.players:
            player_card = self.player_cards.get(player)
            if player_card is not None:
                player_card.set_active(player == game.turn)
                player_card.set_skipped_turns(self.sp_session.get_skipped_turns(player))
                player_card.update_count(len(player.hand), animate=animate_counts)

        self._render_hand(
            cards=human.hand,
            can_interact=(not self.sp_session.computer_thinking and game.turn == human),
        )
        self._render_actions(
            is_thinking=self.sp_session.computer_thinking,
            is_your_turn=(game.turn == human),
            waiting_name=game.turn.name,
            hand=human.hand,
        )

    def _render_hand(self, cards: list[Card], can_interact: bool):
        for child in list(self.hand_box):
            self.hand_box.remove(child)

        newly_added = (
            len(cards) - self._prev_human_hand_len
            if self._animate_drawn_cards and len(cards) > self._prev_human_hand_len
            else 0
        )
        cur_counts = Counter((card.card_type, card.color) for card in cards)
        sort_enabled = self.preferences.sort_hand
        displayed_cards = sort_hand_cards(cards) if sort_enabled else cards
        colorblind = self.preferences.colorblind_mode

        added_counts = (
            cur_counts - self._prev_human_hand_counts
            if sort_enabled and newly_added > 0
            else Counter()
        )
        animate_from_index = len(cards) - newly_added if newly_added > 0 else len(cards)

        for index, card in enumerate(displayed_cards):
            is_playable = self._is_card_playable(card)
            card_btn = CardButton(
                card,
                lambda btn, c=card: self._on_card_clicked(c, btn),
                colorblind_mode=colorblind,
            )
            if not is_playable or not can_interact:
                card_btn.set_sensitive(False)
            if sort_enabled:
                card_key = (card.card_type, card.color)
                if added_counts[card_key] > 0:
                    card_btn.add_css_class("card-drawn")
                    added_counts[card_key] -= 1
            elif index >= animate_from_index:
                card_btn.add_css_class("card-drawn")
            self.hand_box.append(card_btn)

        self._prev_human_hand_len = len(cards)
        self._prev_human_hand_counts = cur_counts

        if self._scroll_hand_to_end:
            self._scroll_hand_to_end = False
            if not sort_enabled:
                GLib.idle_add(self._scroll_hand_right, self.hand_scroll)

    def _render_actions(
        self,
        is_thinking: bool,
        is_your_turn: bool,
        waiting_name: str,
        hand: list[Card],
    ):
        for child in list(self.action_box):
            self.action_box.remove(child)
        self._draw_btn = None
        self._pass_btn = None

        if is_thinking:
            thinking_label = Gtk.Label(label=_("Thinking..."))
            thinking_label.add_css_class("title-3")
            self.action_box.append(thinking_label)
        elif is_your_turn:
            rules = self._get_active_rules()
            pending_draw, _pending_type = self._get_pending_draw()
            pending_skips = self._get_pending_skips()
            has_drawn = self._has_drawn_this_turn()
            draw_until_playable = bool(rules.get("draw_until_playable", True))
            allow_pass = bool(rules.get("allow_pass", True))
            has_playable = any(self._is_card_playable(card) for card in hand)

            if pending_draw > 0:
                draw_label = _n(
                    "Draw {count} card",
                    "Draw {count} cards",
                    pending_draw,
                ).format(count=pending_draw)
                draw_btn = Gtk.Button(label=draw_label)
                draw_btn.add_css_class("destructive-action")
            elif pending_skips > 0:
                draw_btn = Gtk.Button(label=_("Draw a card"))
                draw_btn.set_sensitive(False)
                draw_btn.set_tooltip_text(
                    _("You must play a skip card or pass to accept the skip.")
                )
            else:
                draw_btn = Gtk.Button(label=_("Draw a card"))
                draw_btn.add_css_class("suggested-action")
                if draw_until_playable and has_playable:
                    draw_btn.set_sensitive(False)
                    draw_btn.set_tooltip_text(_("You already have a playable card."))
                elif not draw_until_playable and has_drawn:
                    draw_btn.set_sensitive(False)
                    draw_btn.set_tooltip_text(_("You can only draw one card per turn."))

            draw_btn.connect("clicked", lambda _w: self._on_draw_card())
            self._draw_btn = draw_btn
            self.action_box.append(draw_btn)

            if pending_skips > 0:
                skip_multiple_turns = bool(rules.get("skip_multiple_turns", False))
                if skip_multiple_turns and pending_skips > 1:
                    skip_label = _n(
                        "Accept skip ({count} turn)",
                        "Accept skip ({count} turns)",
                        pending_skips,
                    ).format(count=pending_skips)
                else:
                    skip_label = _("Accept skip")
                pass_btn = Gtk.Button(label=skip_label)
                pass_btn.add_css_class("destructive-action")
                pass_btn.connect("clicked", lambda _w: self._on_pass_turn())
                self._pass_btn = pass_btn
                self.action_box.append(pass_btn)
            elif allow_pass:
                pass_btn = Gtk.Button(label=_("Pass"))
                if pending_draw > 0:
                    pass_btn.set_sensitive(False)
                    pass_btn.set_tooltip_text(
                        _n(
                            "You must play a draw card or draw {count} card.",
                            "You must play a draw card or draw {count} cards.",
                            pending_draw,
                        ).format(count=pending_draw)
                    )
                pass_btn.connect("clicked", lambda _w: self._on_pass_turn())
                self._pass_btn = pass_btn
                self.action_box.append(pass_btn)
        else:
            info_label = Gtk.Label(
                label=_("Waiting for move: {name}").format(name=waiting_name)
            )
            info_label.add_css_class("title-3")
            self.action_box.append(info_label)

    def _show_play_feedback(self, feedback: PlayFeedback):
        for player_key, effect, duration_ms in feedback.effects:
            player_card = self.player_cards.get(player_key)
            if player_card is not None:
                player_card.flash_effect(effect, duration_ms=duration_ms)
        self.event_banner.set_event(
            feedback.message,
            icon_name=feedback.icon_name,
            style=feedback.style,
        )

    @staticmethod
    def _on_hand_scroll(_controller, _dx: float, dy: float, hand_scroll: Gtk.ScrolledWindow) -> bool:
        if dy == 0:
            return False
        adj = hand_scroll.get_hadjustment()
        if adj.get_upper() <= adj.get_page_size():
            return False
        step = adj.get_step_increment() or 40.0
        max_value = max(adj.get_lower(), adj.get_upper() - adj.get_page_size())
        new_value = max(adj.get_lower(), min(adj.get_value() + dy * step, max_value))
        adj.set_value(new_value)
        return True

    @staticmethod
    def _scroll_hand_right(hand_scroll: Gtk.ScrolledWindow) -> bool:
        adj = hand_scroll.get_hadjustment()
        adj.set_value(max(adj.get_lower(), adj.get_upper() - adj.get_page_size()))
        return False

    # --- Hand play & auto-stack animations ---

    def _find_auto_stack_buttons(self, clicked_btn: CardButton) -> list[CardButton]:
        if not self._should_auto_stack_card(clicked_btn.card):
            return []
        target_type = clicked_btn.card.card_type
        return [
            child
            for child in list(self.hand_box)
            if isinstance(child, CardButton)
            and child is not clicked_btn
            and child.card.card_type == target_type
        ]

    def _animate_hand_play(
        self,
        clicked_btn: Optional[CardButton],
        on_complete: Callable[[], None],
    ):
        self._cancel_play_animations()
        if clicked_btn is None or clicked_btn.get_parent() is not self.hand_box:
            on_complete()
            return

        self._is_animating_play = True
        stacked_btns = self._find_auto_stack_buttons(clicked_btn)
        clicked_btn.add_css_class("card-pulling")

        if stacked_btns:
            step_ms = min(55, 150 // len(stacked_btns))
            for idx, btn in enumerate(stacked_btns):
                btn.add_css_class("card-auto-stack-highlight")
                delay_ms = 55 + idx * step_ms
                timer_id = GLib.timeout_add(delay_ms, self._trigger_auto_stack_button, btn)
                self._stack_stagger_timer_ids.append(timer_id)
            total_ms = 55 + (len(stacked_btns) - 1) * step_ms + 215
        else:
            total_ms = 200

        self._play_anim_timer_id = GLib.timeout_add(
            total_ms,
            self._finish_play_animation,
            on_complete,
        )

    def _trigger_auto_stack_button(self, btn: CardButton) -> bool:
        btn.remove_css_class("card-auto-stack-highlight")
        btn.add_css_class("card-auto-stacking")
        return False

    def _finish_play_animation(self, on_complete: Callable[[], None]) -> bool:
        self._play_anim_timer_id = None
        self._stack_stagger_timer_ids.clear()
        self._is_animating_play = False
        on_complete()
        return False

    def _send_multiplayer_play(self, card: Card, color: Optional[CardColor]):
        if self.mp_state.active and self.mp_state.your_turn and self.mp_state.on_play is not None:
            self.mp_state.on_play(card, color)

    # --- Player & AI actions ---

    def _schedule_computer_turn(self, *, initial: bool = False):
        if self._computer_timer_id is not None:
            GLib.source_remove(self._computer_timer_id)
            self._computer_timer_id = None
        initial_ms, between_ms, thinking_ms = self._get_computer_delays()
        delay_ms = initial_ms if initial else between_ms
        if delay_ms <= 0 and thinking_ms <= 0:
            self._computer_timer_id = GLib.idle_add(self._execute_computer_move)
        else:
            self._computer_timer_id = GLib.timeout_add(max(1, delay_ms), self.computer_play_turn)

    def _apply_singleplayer_result(self, result: SingleplayerActionResult):
        if not result.ok:
            if result.error:
                self.show_error(result.error)
            return

        self._last_stack_badge_count = result.stack_count
        self._last_stacked_cards = result.stacked_underlays
        if result.animate_table_card:
            self._animate_table_card = True
        if result.scroll_hand_to_end:
            self._scroll_hand_to_end = True

        if result.play_feedback is not None:
            self._show_play_feedback(result.play_feedback)
        for player_key, effect, duration_ms in result.flash_effects:
            player_card = self.player_cards.get(player_key)
            if player_card is not None:
                player_card.flash_effect(effect, duration_ms=duration_ms)
        if result.banner is not None:
            self.event_banner.set_event(
                result.banner.message,
                icon_name=result.banner.icon_name,
                style=result.banner.style,
                pulse=result.banner.pulse,
            )

        if result.finished_stats is not None:
            self.update_game(animate_counts=False)
            self.stop_game()
            if self.on_game_finished is not None:
                self.on_game_finished(result.finished_stats)
            return

        self.update_game()
        if result.await_color:
            self.show_color_picker()
        elif result.schedule_computer:
            self._schedule_computer_turn(initial=False)

    def _on_card_clicked(self, card: Card, card_btn: Optional[CardButton] = None):
        if self._is_animating_play:
            return

        if self.mp_state.active:
            if not self.mp_state.your_turn:
                return
            if card.is_wild:
                self.mp_state.pending_wild_card = card
                self._pending_wild_button = card_btn
                self.show_color_picker()
            elif self.mp_state.on_play is not None:
                self._animate_hand_play(
                    card_btn,
                    lambda c=card: self._send_multiplayer_play(c, None),
                )
            return

        if not self.sp_session.active or self.sp_session.computer_thinking or not self.sp_session.is_human_turn:
            return

        if self.sp_session.is_card_playable(card):
            self._animate_hand_play(
                card_btn,
                lambda c=card: self._apply_singleplayer_result(
                    self.sp_session.play_human_card(c)
                ),
            )
        else:
            self._apply_singleplayer_result(self.sp_session.play_human_card(card))

    def _on_draw_card(self):
        if self._is_animating_play:
            return

        if self.mp_state.active:
            if not self.mp_state.your_turn:
                return
            self._scroll_hand_to_end = True
            if self.mp_state.on_draw is not None:
                self.mp_state.on_draw()
            return

        self._apply_singleplayer_result(self.sp_session.draw_human_card())

    def _on_pass_turn(self):
        if self._is_animating_play:
            return

        if self.mp_state.active:
            if not self.mp_state.your_turn:
                return
            if self.mp_state.on_pass is not None:
                self.mp_state.on_pass()
            return

        self._apply_singleplayer_result(self.sp_session.pass_human_turn())

    def computer_play_turn(self) -> bool:
        self._computer_timer_id = None
        if not self.sp_session.active:
            return False
        _initial_ms, _between_ms, thinking_ms = self._get_computer_delays()
        if thinking_ms <= 0:
            self._execute_computer_move()
            return False
        self.sp_session.computer_thinking = True
        self.update_game()
        self._computer_timer_id = GLib.timeout_add(thinking_ms, self._execute_computer_move)
        return False

    def _execute_computer_move(self) -> bool:
        self._computer_timer_id = None
        if not self.sp_session.active:
            return False
        self._apply_singleplayer_result(self.sp_session.execute_computer_move())
        return False

    # --- Dialogs ---

    def show_color_picker(self):
        if self._active_color_dialog is not None:
            self._active_color_dialog.destroy()
            self._active_color_dialog = None

        self._active_color_dialog = show_color_picker_dialog(
            parent=self._get_parent_window(),
            allow_cancel=self.mp_state.active,
            on_color_selected=self._on_color_selected,
            on_cancelled=self._on_color_cancelled,
            colorblind_mode=self.preferences.colorblind_mode,
        )

    def _on_color_cancelled(self):
        self._active_color_dialog = None
        self.mp_state.pending_wild_card = None
        self._pending_wild_button = None

    def _on_color_selected(self, color: CardColor):
        self._active_color_dialog = None
        if self.mp_state.active:
            pending_card = self.mp_state.pending_wild_card
            pending_btn = self._pending_wild_button
            self.mp_state.pending_wild_card = None
            self._pending_wild_button = None
            if pending_card is not None and self.mp_state.on_play is not None:
                self._animate_hand_play(
                    pending_btn,
                    lambda c=pending_card, col=color: self._send_multiplayer_play(c, col),
                )
            return

        self._apply_singleplayer_result(self.sp_session.apply_human_color(color))

    def show_error(self, message: str):
        show_error_dialog(self._get_parent_window(), message)

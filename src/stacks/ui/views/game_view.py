import logging
from typing import Any, Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GLib
from stackslib.enums import CardColor, CardType, GameEventType
from stackslib.exceptions import DrawNotAllowedError, TurnPassNotAllowedError
from stackslib.game import Card, Game, Player, Turn
from ...game.cards import format_card_type, format_color
from ...game.feedback import PlayFeedback, build_play_feedback
from ...game.stats import GameStats, GameStatsTracker
from ...i18n import _, _n
from ...multiplayer.client import translate_server_error
from ...multiplayer.state import MultiplayerGameState
from ..widgets.game_widgets import CardButton, PlayerCard, create_card_face


class GameView(Gtk.Box):
    EVENT_CLASSES = (
        "event-neutral",
        "event-stack",
        "event-penalty",
        "event-skip",
        "event-reverse",
        "event-wild",
    )

    COLOR_CHOICES = (
        (CardColor.BLUE, "blue", lambda: _("Blue")),
        (CardColor.RED, "red", lambda: _("Red")),
        (CardColor.GREEN, "green", lambda: _("Green")),
        (CardColor.YELLOW, "yellow", lambda: _("Yellow")),
    )

    def __init__(
        self,
        on_game_finished: Optional[Callable[[GameStats], None]] = None,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=12)
        self.set_margin_top(12)
        self.set_margin_bottom(12)
        self.set_margin_start(12)
        self.set_margin_end(12)

        self.on_game_finished = on_game_finished
        self.game: Optional[Game] = None
        self.human_player: Optional[Player] = None
        self.parent_window: Optional[Gtk.Window] = None
        self.is_multiplayer = False
        self.computer_thinking = False
        self.player_cards: dict[Any, PlayerCard] = {}
        self._computer_timer_id: Optional[int] = None
        self._banner_timer_id: Optional[int] = None
        self._badge_timer_id: Optional[int] = None
        self._play_anim_timer_id: Optional[int] = None
        self._stack_stagger_timer_ids: list[int] = []
        self._is_animating_play = False
        self._pending_wild_button: Optional[CardButton] = None
        self._active_color_dialog: Optional[Adw.MessageDialog] = None
        self._last_stack_badge_count = 1
        self._last_stacked_cards: list[Card] = []
        self._animate_table_card = False
        self._scroll_hand_to_end = False
        self._animate_drawn_cards = False
        self._prev_human_hand_len = 0

        self.stats = GameStatsTracker()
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
        self.content_box.append(info_box)

        self.event_banner = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
        self.event_banner.set_halign(Gtk.Align.CENTER)
        self.event_banner.add_css_class("event-banner")
        self.event_banner.add_css_class("event-neutral")

        self.event_icon = Gtk.Image.new_from_icon_name("dialog-information-symbolic")
        self.event_icon.set_pixel_size(16)
        self.event_banner.append(self.event_icon)

        self.event_label = Gtk.Label(label="")
        self.event_label.add_css_class("heading")
        self.event_banner.append(self.event_label)
        self.content_box.append(self.event_banner)

        last_card_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        last_card_box.set_halign(Gtk.Align.CENTER)
        last_card_box.set_valign(Gtk.Align.CENTER)
        last_card_box.set_vexpand(False)

        last_card_label = Gtk.Label()
        last_card_label.set_markup(_("<b>Last card:</b>"))
        last_card_box.append(last_card_label)

        self.table_card_overlay = Gtk.Overlay()
        self.table_card_overlay.set_halign(Gtk.Align.CENTER)
        self.table_card_overlay.set_valign(Gtk.Align.CENTER)
        self.table_card_overlay.set_vexpand(False)

        self.stack_badge = Gtk.Label(label="")
        self.stack_badge.set_halign(Gtk.Align.END)
        self.stack_badge.set_valign(Gtk.Align.START)
        self.stack_badge.set_margin_top(4)
        self.stack_badge.set_margin_end(4)
        self.stack_badge.add_css_class("stack-badge")
        self.stack_badge.set_visible(False)
        self.table_card_overlay.add_overlay(self.stack_badge)

        last_card_box.append(self.table_card_overlay)
        self.content_box.append(last_card_box)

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
        self.hand_box.set_hexpand(True)
        self.hand_box.add_css_class("hand-box")

        self.hand_scroll = Gtk.ScrolledWindow()
        self.hand_scroll.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        self.hand_scroll.set_propagate_natural_height(True)
        self.hand_scroll.set_overlay_scrolling(True)
        self.hand_scroll.set_kinetic_scrolling(True)
        self.hand_scroll.set_hexpand(True)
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

    def _set_top_card_color(self, color: CardColor):
        if self.game is None or not self.game.stack:
            return
        top_card = self.game.last_played_card
        updated_card = Card(top_card.card_type, color)
        updated_card.color = color
        self.game.stack[0] = updated_card

    def _cancel_play_animations(self):
        if self._play_anim_timer_id is not None:
            GLib.source_remove(self._play_anim_timer_id)
            self._play_anim_timer_id = None
        for timer_id in self._stack_stagger_timer_ids:
            GLib.source_remove(timer_id)
        self._stack_stagger_timer_ids.clear()
        self._is_animating_play = False

    def _get_active_rules(self) -> dict[str, Any]:
        if self.mp_state.active:
            return self.mp_state.rules
        if self.game is not None:
            return self.game.rules
        return {}

    def _get_pending_draw(self) -> tuple[int, Optional[CardType]]:
        if self.mp_state.active:
            return self.mp_state.pending_draw, self.mp_state.pending_draw_card_type
        if self.game is not None:
            return self.game.pending_draw, self.game.pending_draw_card_type
        return 0, None

    def _has_drawn_this_turn(self) -> bool:
        if self.mp_state.active:
            return self.mp_state.has_drawn_this_turn
        if self.game is not None:
            return self.game.has_drawn_this_turn
        return False

    def _is_card_playable(self, card: Card) -> bool:
        if self.mp_state.active:
            return self.mp_state.is_card_playable(card)
        if self.game is not None:
            return self.game.is_card_playable(card)
        return False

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

    def setup_game(
        self,
        game: Game,
        human_player: Player,
        is_multiplayer: bool = False,
        parent_window: Optional[Gtk.Window] = None,
    ):
        self.stop_game()
        self.game = game
        self.human_player = human_player
        self.is_multiplayer = is_multiplayer
        self._set_parent_window(parent_window)
        self.computer_thinking = False
        self._last_stack_badge_count = 1
        self._last_stacked_cards = []
        self._animate_table_card = False
        self._scroll_hand_to_end = False
        self._animate_drawn_cards = False
        self._prev_human_hand_len = len(human_player.hand)
        self.stats.reset()
        self._clear_players_box()
        self._update_pending_draw_pill(0, None)

        for player in self.game.players:
            card_widget = PlayerCard(player)
            self.player_cards[player] = card_widget
            self.players_box.append(card_widget)

        self.main_scroll.get_vadjustment().set_value(0.0)
        self.hand_scroll.get_hadjustment().set_value(0.0)
        self._set_event_banner(
            _("Game started! Turn: {name}").format(name=self.game.turn.name),
            icon_name="dialog-information-symbolic",
            style="neutral",
            pulse=False,
        )
        self.update_game(animate_counts=False)
        self._animate_drawn_cards = True

        if self.game.turn != self.human_player and self.game.turn.is_computer:
            self._schedule_computer_turn(1000)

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
        self._last_stack_badge_count = 1
        self._last_stacked_cards = []
        self._animate_table_card = False
        self._scroll_hand_to_end = False
        self._animate_drawn_cards = False
        self._prev_human_hand_len = 0
        self.stats.reset()
        self._clear_players_box()
        self._update_pending_draw_pill(0, None)
        self.main_scroll.get_vadjustment().set_value(0.0)
        self.hand_scroll.get_hadjustment().set_value(0.0)

    def stop_game(self):
        if self._computer_timer_id is not None:
            GLib.source_remove(self._computer_timer_id)
            self._computer_timer_id = None
        if self._banner_timer_id is not None:
            GLib.source_remove(self._banner_timer_id)
            self._banner_timer_id = None
        if self._badge_timer_id is not None:
            GLib.source_remove(self._badge_timer_id)
            self._badge_timer_id = None
            self.stack_badge.remove_css_class("stack-badge-pop")
        self._cancel_play_animations()
        self._pending_wild_button = None
        if self._active_color_dialog is not None:
            dialog = self._active_color_dialog
            self._active_color_dialog = None
            dialog.destroy()
        for player_card in self.player_cards.values():
            player_card.stop_animations()
        self.game = None
        self.human_player = None
        self.computer_thinking = False
        self._last_stacked_cards = []
        self.pending_draw_pill.set_visible(False)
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
        if parsed.kind in ("draw", "pass"):
            self._last_stack_badge_count = 1
            self._last_stacked_cards = []
        if parsed.kind == "draw" and parsed.is_penalty and parsed.actor:
            player_card = self.player_cards.get(parsed.actor)
            if player_card is not None:
                player_card.flash_effect("penalty", duration_ms=1100)
        self._set_event_banner(parsed.message, icon_name=parsed.icon_name, style=parsed.style)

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

        if result.first_state:
            self._animate_drawn_cards = False
            self._prev_human_hand_len = len(self.mp_state.hand)
            self._set_event_banner(
                _("Game started! Turn: {name}").format(name=self.mp_state.turn_name),
                icon_name="dialog-information-symbolic",
                style="neutral",
                pulse=False,
            )
        elif result.feedback is not None:
            self._last_stack_badge_count = result.total_played
            self._last_stacked_cards = result.stacked_underlays
            self._animate_table_card = True
            self._show_play_feedback(result.feedback)

        self._render_multiplayer_ui(animate_counts=not result.first_state)
        if result.first_state:
            self._animate_drawn_cards = True

        if result.finished:
            game_stats = self.stats.build_multiplayer_stats(
                players_data=result.players_data,
                winner_name=result.winner_name,
                you_name=self.mp_state.you_name,
                table_cards_count=self.mp_state.table_cards_count,
            )
            self.stop_game()
            if self.on_game_finished is not None:
                self.on_game_finished(game_stats)

    # --- UI Rendering ---

    def _render_multiplayer_ui(self, animate_counts: bool = True):
        self.cards_left_label.set_markup(
            _("<b>Cards on table:</b> {count}").format(count=self.mp_state.table_cards_count)
        )
        self._update_pending_draw_pill(
            self.mp_state.pending_draw,
            self.mp_state.pending_draw_card_type,
        )
        if self.mp_state.top_card is not None:
            self._render_table_card(self.mp_state.top_card)

        for name in self.mp_state.players_order:
            player_card = self.player_cards.get(name)
            if player_card is not None:
                player_card.set_active(name == self.mp_state.turn_name)
                player_card.update_count(self.mp_state.counts.get(name, 0), animate=animate_counts)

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
        if self.game is None or self.human_player is None:
            return

        self.cards_left_label.set_markup(
            _("<b>Cards on table:</b> {count}").format(count=len(self.game.stack))
        )
        self._update_pending_draw_pill(
            self.game.pending_draw,
            self.game.pending_draw_card_type,
        )
        self._render_table_card(self.game.last_played_card)

        for player in self.game.players:
            player_card = self.player_cards.get(player)
            if player_card is not None:
                player_card.set_active(player == self.game.turn)
                player_card.update_count(len(player.hand), animate=animate_counts)

        self._render_hand(
            cards=self.human_player.hand,
            can_interact=(not self.computer_thinking and self.game.turn == self.human_player),
        )
        self._render_actions(
            is_thinking=self.computer_thinking,
            is_your_turn=(self.game.turn == self.human_player),
            waiting_name=self.game.turn.name,
            hand=self.human_player.hand,
        )

    def _render_hand(self, cards: list[Card], can_interact: bool):
        for child in list(self.hand_box):
            self.hand_box.remove(child)

        newly_added = (
            len(cards) - self._prev_human_hand_len
            if self._animate_drawn_cards and len(cards) > self._prev_human_hand_len
            else 0
        )
        animate_from_index = len(cards) - newly_added if newly_added > 0 else len(cards)

        for index, card in enumerate(cards):
            is_playable = self._is_card_playable(card)
            card_btn = CardButton(card, lambda btn, c=card: self._on_card_clicked(c, btn))
            if not is_playable or not can_interact:
                card_btn.set_sensitive(False)
            if index >= animate_from_index:
                card_btn.add_css_class("card-drawn")
            self.hand_box.append(card_btn)

        self._prev_human_hand_len = len(cards)

        if self._scroll_hand_to_end:
            self._scroll_hand_to_end = False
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

        if is_thinking:
            thinking_label = Gtk.Label(label=_("Thinking..."))
            thinking_label.add_css_class("title-3")
            self.action_box.append(thinking_label)
        elif is_your_turn:
            rules = self._get_active_rules()
            pending_draw, _pending_type = self._get_pending_draw()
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
            self.action_box.append(draw_btn)

            if allow_pass:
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
                self.action_box.append(pass_btn)
        else:
            info_label = Gtk.Label(
                label=_("Waiting for move: {name}").format(name=waiting_name)
            )
            info_label.add_css_class("title-3")
            self.action_box.append(info_label)

    @staticmethod
    def _build_card_underlay(card: Card, slot: int, animate: bool) -> Gtk.Box:
        underlay = Gtk.Box()
        underlay.set_size_request(80, 120)
        underlay.set_halign(Gtk.Align.CENTER)
        underlay.set_valign(Gtk.Align.CENTER)
        underlay.set_hexpand(False)
        underlay.set_vexpand(False)
        underlay.set_can_target(False)
        underlay.add_css_class("card-table")
        underlay.add_css_class("card-stack-underlay")
        underlay.add_css_class(f"card-stack-underlay-{slot}")
        underlay.add_css_class(
            f"card-{card.color.name.lower() if card.color else 'gray'}"
        )
        if animate:
            underlay.add_css_class(f"card-stack-underlay-{slot}-anim")
        return underlay

    def _render_table_card(self, last_card: Card):
        should_animate = self._animate_table_card
        self._animate_table_card = False

        last_card_display = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        last_card_display.set_size_request(80, 120)
        last_card_display.set_halign(Gtk.Align.CENTER)
        last_card_display.set_valign(Gtk.Align.CENTER)
        last_card_display.set_hexpand(False)
        last_card_display.set_vexpand(False)
        last_card_display.add_css_class("card-table")
        last_card_display.add_css_class(
            f"card-{last_card.color.name.lower() if last_card.color else 'gray'}"
        )
        if should_animate:
            last_card_display.add_css_class(
                "card-stacked-land" if self._last_stack_badge_count > 1 else "card-played"
            )

        face_widget = create_card_face(last_card, icon_size=36)
        face_widget.set_vexpand(True)
        last_card_display.append(face_widget)

        if last_card.color is not None:
            color_label = Gtk.Label(label=format_color(last_card.color).upper())
            color_label.add_css_class("card-color-label")
            last_card_display.append(color_label)

        if self._last_stack_badge_count > 1:
            underlays = (
                self._last_stacked_cards[-2:]
                if self._last_stacked_cards
                else [last_card] * min(2, self._last_stack_badge_count - 1)
            )
            stack_stage = Gtk.Overlay()
            stack_stage.set_halign(Gtk.Align.CENTER)
            stack_stage.set_valign(Gtk.Align.CENTER)
            stack_stage.add_css_class("table-stack-stage")

            stack_stage.set_child(
                self._build_card_underlay(underlays[0], slot=1, animate=should_animate)
            )
            if len(underlays) >= 2:
                stack_stage.add_overlay(
                    self._build_card_underlay(underlays[1], slot=2, animate=should_animate)
                )
            stack_stage.add_overlay(last_card_display)
            stack_stage.set_measure_overlay(last_card_display, True)

            self.table_card_overlay.set_child(stack_stage)
            self.stack_badge.set_label(f"×{self._last_stack_badge_count}")
            self.stack_badge.set_visible(True)
            if should_animate:
                self._pulse_stack_badge()
        else:
            self.table_card_overlay.set_child(last_card_display)
            self.stack_badge.set_visible(False)

    def _pulse_stack_badge(self):
        if self._badge_timer_id is not None:
            GLib.source_remove(self._badge_timer_id)
        self.stack_badge.remove_css_class("stack-badge-pop")
        self.stack_badge.add_css_class("stack-badge-pop")
        self._badge_timer_id = GLib.timeout_add(300, self._clear_badge_pop)

    def _clear_badge_pop(self) -> bool:
        self._badge_timer_id = None
        self.stack_badge.remove_css_class("stack-badge-pop")
        return False

    def _show_play_feedback(self, feedback: PlayFeedback):
        for player_key, effect, duration_ms in feedback.effects:
            player_card = self.player_cards.get(player_key)
            if player_card is not None:
                player_card.flash_effect(effect, duration_ms=duration_ms)
        self._set_event_banner(
            feedback.message,
            icon_name=feedback.icon_name,
            style=feedback.style,
        )

    def _set_event_banner(
        self,
        message: str,
        icon_name: str = "dialog-information-symbolic",
        style: str = "neutral",
        pulse: bool = True,
    ):
        logging.info(f"[EVENT] {message}")
        self.event_icon.set_from_icon_name(icon_name)
        self.event_label.set_label(message)

        for css_class in self.EVENT_CLASSES:
            self.event_banner.remove_css_class(css_class)
        self.event_banner.add_css_class(f"event-{style}")

        if pulse:
            if self._banner_timer_id is not None:
                GLib.source_remove(self._banner_timer_id)
            self.event_banner.remove_css_class("event-banner-pulse")
            self.event_banner.add_css_class("event-banner-pulse")
            self._banner_timer_id = GLib.timeout_add(240, self._clear_banner_pulse)

    def _clear_banner_pulse(self) -> bool:
        self._banner_timer_id = None
        self.event_banner.remove_css_class("event-banner-pulse")
        return False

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

    # --- Singleplayer turn & AI logic ---

    def _handle_singleplayer_play_feedback(
        self,
        actor: Player,
        card: Card,
        event,
        target_player: Player,
        prev_counts: dict[Player, int],
    ):
        stacked_cards = list(event.payload.get("stacked_cards") or [])
        total_played = 1 + len(stacked_cards)
        target_added = len(target_player.hand) - prev_counts.get(target_player, 0)
        self._last_stack_badge_count = total_played
        self._last_stacked_cards = ([card] + stacked_cards)[:-1] if stacked_cards else []
        self._animate_table_card = True

        self.stats.record_play(
            actor_is_human=(actor == self.human_player),
            target_is_human=(target_player == self.human_player),
            card=card,
            total_played=total_played,
            target_added=target_added,
        )

        chosen_color: Optional[CardColor] = None
        if event.type == GameEventType.COLOR_CHANGED:
            chosen_color = event.payload.get("new_color")
            if chosen_color is not None and self.game is not None:
                self._set_top_card_color(chosen_color)

        feedback = build_play_feedback(
            actor_key=actor,
            actor_name=actor.name,
            card=card,
            total_played=total_played,
            target_key=target_player,
            target_name=target_player.name,
            target_added=target_added,
            chosen_color=chosen_color,
            player_count=len(self.game.players) if self.game is not None else 2,
            prompt_color_when_missing=True,
            pending_draw=self.game.pending_draw if self.game is not None else 0,
        )
        self._show_play_feedback(feedback)

    def _schedule_computer_turn(self, delay_ms: int):
        if self._computer_timer_id is not None:
            GLib.source_remove(self._computer_timer_id)
        self._computer_timer_id = GLib.timeout_add(delay_ms, self.computer_play_turn)

    def _check_winner(self) -> bool:
        if self.game is None:
            return True
        winner = self.game.get_winner()
        if winner:
            logging.debug(f"[WIN] {winner.name} won the game!")
            self.game.win(winner)
            game_stats = self.stats.build_singleplayer_stats(
                self.game, self.human_player, winner, self.is_multiplayer
            )
            self.update_game(animate_counts=False)
            self.stop_game()
            if self.on_game_finished is not None:
                self.on_game_finished(game_stats)
            return True
        return False

    def _after_human_move(self):
        if self._check_winner():
            return
        self.update_game()
        if self.game is not None and self.game.turn != self.human_player and self.game.turn.is_computer:
            self._schedule_computer_turn(650)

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

        if self.game is None or self.human_player is None:
            return
        if self.computer_thinking or self.game.turn != self.human_player:
            return

        if self.game.is_card_playable(card):
            self._animate_hand_play(
                card_btn,
                lambda c=card: self._execute_singleplayer_card_play(c),
            )
        else:
            self._execute_singleplayer_card_play(card)

    def _execute_singleplayer_card_play(self, card: Card):
        if self.game is None or self.human_player is None:
            return

        prev_counts = {p: len(p.hand) for p in self.game.players}
        target_player = self.game.next_turn

        try:
            event = self.game.play(card, self.human_player)
        except Exception as e:
            logging.error(_("Error while playing card: {error}").format(error=e))
            self.show_error(translate_server_error(str(e)))
            return

        self._handle_singleplayer_play_feedback(
            self.human_player, card, event, target_player, prev_counts
        )

        if event.type == GameEventType.AWAIT_COLOR_INPUT:
            if self._check_winner():
                return
            self.update_game()
            self.show_color_picker()
        else:
            self._after_human_move()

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

        if self.game is None or self.human_player is None:
            return
        if self.computer_thinking or self.game.turn != self.human_player:
            return

        was_pending = self.game.pending_draw > 0
        try:
            drawn_cards = self.game.draw_card(self.human_player)
        except DrawNotAllowedError as error:
            self.show_error(translate_server_error(str(error)))
            return

        count = len(drawn_cards)
        self._scroll_hand_to_end = True
        self._last_stack_badge_count = 1
        self._last_stacked_cards = []
        self.stats.record_draw(is_human=True, count=count, is_penalty=was_pending)

        if was_pending:
            player_card = self.player_cards.get(self.human_player)
            if player_card is not None:
                player_card.flash_effect("penalty", duration_ms=1100)

        if count == 1:
            banner_msg = _("{actor} drew a card").format(actor=self.human_player.name)
        else:
            banner_msg = _n(
                "{actor} drew {count} card",
                "{actor} drew {count} cards",
                count,
            ).format(
                actor=self.human_player.name,
                count=count,
            )
        self._set_event_banner(
            banner_msg,
            icon_name="list-add-symbolic",
            style="penalty" if was_pending else "neutral",
        )
        self._after_human_move()

    def _on_pass_turn(self):
        if self._is_animating_play:
            return

        if self.mp_state.active:
            if not self.mp_state.your_turn:
                return
            if self.mp_state.on_pass is not None:
                self.mp_state.on_pass()
            return

        if self.game is None or self.human_player is None:
            return
        if self.computer_thinking or self.game.turn != self.human_player:
            return

        try:
            self.game.pass_turn(self.human_player)
        except TurnPassNotAllowedError as error:
            self.show_error(translate_server_error(str(error)))
            return

        self._last_stack_badge_count = 1
        self._last_stacked_cards = []
        self.stats.record_pass()
        self._set_event_banner(
            _("{actor} passed").format(actor=self.human_player.name),
            icon_name="dialog-information-symbolic",
            style="neutral",
        )
        self._after_human_move()

    def computer_play_turn(self) -> bool:
        self._computer_timer_id = None
        if self.game is None:
            return False
        self.computer_thinking = True
        self.update_game()

        self._computer_timer_id = GLib.timeout_add(550, self._execute_computer_move)
        return False

    def _execute_computer_move(self) -> bool:
        self._computer_timer_id = None
        if self.game is None:
            return False
        try:
            actor = self.game.turn
            prev_counts = {p: len(p.hand) for p in self.game.players}
            target_player = self.game.next_turn

            turn = Turn(self.game)
            playable_cards = turn.playable_cards
            logging.debug(
                f"[COMPUTER] {actor.name} has {len(playable_cards)} playable card(s): {[repr(c) for c in playable_cards]}"
            )

            if playable_cards:
                card_to_play = playable_cards[0]
                event = self.game.play(card_to_play, actor)
                self._handle_singleplayer_play_feedback(
                    actor, card_to_play, event, target_player, prev_counts
                )
            else:
                was_pending = self.game.pending_draw > 0
                logging.debug(f"[COMPUTER] {actor.name} has no playable cards, drawing (pending={self.game.pending_draw})")
                drawn_cards = self.game.draw_card(actor)
                count = len(drawn_cards)
                self._last_stack_badge_count = 1
                self._last_stacked_cards = []
                self.stats.record_draw(is_human=False, count=count, is_penalty=was_pending)
                if was_pending:
                    player_card = self.player_cards.get(actor)
                    if player_card is not None:
                        player_card.flash_effect("penalty", duration_ms=1100)
                if count == 1:
                    banner_msg = _("{actor} drew a card").format(actor=actor.name)
                else:
                    banner_msg = _n(
                        "{actor} drew {count} card",
                        "{actor} drew {count} cards",
                        count,
                    ).format(
                        actor=actor.name,
                        count=count,
                    )
                self._set_event_banner(
                    banner_msg,
                    icon_name="list-add-symbolic",
                    style="penalty" if was_pending else "neutral",
                )

        except Exception as e:
            logging.error(_("Error during computer move: {error}").format(error=e))

        self.computer_thinking = False
        if self._check_winner():
            return False
        self.update_game()

        if self.game is not None and self.game.turn != self.human_player and self.game.turn.is_computer:
            self._schedule_computer_turn(650)

        return False

    # --- Dialogs ---

    def show_color_picker(self):
        if self._active_color_dialog is not None:
            self._active_color_dialog.destroy()
            self._active_color_dialog = None

        dialog = Adw.MessageDialog()
        dialog.set_heading(_("Choose color"))
        dialog.set_body(_("You played a wildcard. Which color do you choose?"))

        grid = Gtk.Grid()
        grid.set_row_spacing(8)
        grid.set_column_spacing(8)
        grid.set_row_homogeneous(True)
        grid.set_column_homogeneous(True)
        grid.add_css_class("color-picker-grid")

        for idx, (card_color, css_key, label_fn) in enumerate(self.COLOR_CHOICES):
            btn = Gtk.Button()
            btn.add_css_class("color-picker-btn")
            btn.add_css_class(f"color-choice-{css_key}")

            content = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            content.set_halign(Gtk.Align.CENTER)
            content.set_valign(Gtk.Align.CENTER)

            dot = Gtk.Box()
            dot.set_valign(Gtk.Align.CENTER)
            dot.add_css_class("color-picker-dot")
            dot.add_css_class(f"color-dot-{css_key}")
            content.append(dot)

            label = Gtk.Label(label=label_fn())
            label.set_valign(Gtk.Align.CENTER)
            content.append(label)

            btn.set_child(content)
            btn.connect(
                "clicked",
                lambda _btn, dlg=dialog, c=card_color: self._on_color_choice_clicked(dlg, c),
            )
            grid.attach(btn, idx % 2, idx // 2, 1, 1)

        dialog.set_extra_child(grid)

        if self.mp_state.active:
            dialog.add_response("cancel", _("Cancel"))
            dialog.set_close_response("cancel")
            dialog.connect("response", self._on_color_picker_response)
        else:
            dialog.connect("close-request", self._on_singleplayer_color_close_request)

        parent = self._get_parent_window()
        if parent is not None:
            dialog.set_transient_for(parent)

        self._active_color_dialog = dialog
        dialog.present()

    def _on_singleplayer_color_close_request(self, _dialog) -> bool:
        return True

    def _on_color_picker_response(self, dialog, _response: str):
        if self._active_color_dialog is dialog:
            self._active_color_dialog = None
        self.mp_state.pending_wild_card = None
        self._pending_wild_button = None

    def _on_color_choice_clicked(self, dialog: Adw.MessageDialog, color: CardColor):
        if self._active_color_dialog is dialog:
            self._active_color_dialog = None
        dialog.destroy()
        self._apply_picked_color(color)

    def _apply_picked_color(self, color: CardColor):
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

        if self.game is None or self.human_player is None:
            return
        logging.debug(f"[COLOR] Player chose color: {color.name}")
        self._set_top_card_color(color)
        self._set_event_banner(
            _("{actor} chose {color}").format(
                actor=self.human_player.name,
                color=format_color(color),
            ),
            icon_name="color-select-symbolic",
            style="wild",
        )
        self._after_human_move()

    def show_error(self, message: str):
        dialog = Adw.MessageDialog()
        dialog.set_heading(_("Error"))
        dialog.set_body(message)
        dialog.add_response("ok", _("OK"))
        parent = self._get_parent_window()
        if parent is not None:
            dialog.set_transient_for(parent)
        dialog.present()

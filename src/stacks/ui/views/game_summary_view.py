from typing import Callable, Optional
import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GLib
from ...game.difficulty import ai_difficulty_css_class, format_ai_difficulty
from ...game.stats import GameStats, PlayerStanding
from ...i18n import _, _n
from ..size_tier import (
    SIZE_TIER_COMPACT,
    SIZE_TIER_MEDIUM,
    SIZE_TIER_NORMAL,
    normalize_size_tier,
)
from ..widgets.cards import create_mini_card
from ..widgets.history import show_match_history_dialog

# (content_spacing, content_mv, content_mh, actions_mt, actions_mb, actions_mh, hero_icon_px)
_SUMMARY_VIEW_METRICS: dict[str, tuple[int, int, int, int, int, int, int]] = {
    SIZE_TIER_NORMAL: (20, 24, 16, 12, 14, 16, 36),
    SIZE_TIER_MEDIUM: (15, 16, 14, 10, 12, 14, 30),
    SIZE_TIER_COMPACT: (12, 12, 12, 8, 10, 12, 26),
}


def format_duration(seconds: float) -> str:
    total = max(0, int(round(seconds)))
    minutes, secs = divmod(total, 60)
    hours, minutes = divmod(minutes, 60)
    if hours > 0:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes:02d}:{secs:02d}"


def format_rank(rank: int) -> str:
    if rank == 1:
        return _("1st")
    if rank == 2:
        return _("2nd")
    if rank == 3:
        return _("3rd")
    if 10 <= (rank % 100) <= 20:
        return _("{rank}th").format(rank=rank)
    suffix_templates = {
        1: _("{rank}st"),
        2: _("{rank}nd"),
        3: _("{rank}rd"),
    }
    return suffix_templates.get(rank % 10, _("{rank}th")).format(rank=rank)


class GameSummaryView(Gtk.Box):
    def __init__(
        self,
        on_play_again: Optional[Callable[[], None]] = None,
        on_back_to_menu: Optional[Callable[[], None]] = None,
        on_back_to_lobby: Optional[Callable[[], None]] = None,
        get_colorblind_mode: Optional[Callable[[], bool]] = None,
    ):
        super().__init__(orientation=Gtk.Orientation.VERTICAL)
        self.on_play_again = on_play_again
        self.on_back_to_menu = on_back_to_menu
        self.on_back_to_lobby = on_back_to_lobby
        self.get_colorblind_mode = get_colorblind_mode
        self._stats: Optional[GameStats] = None
        self._scroll_top_idle_id: Optional[int] = None
        self._page_transitioning = False
        self._size_tier = SIZE_TIER_NORMAL
        self._hero_icon: Optional[Gtk.Image] = None

        self.content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=20)
        self.content_box.set_margin_top(24)
        self.content_box.set_margin_bottom(24)
        self.content_box.set_margin_start(16)
        self.content_box.set_margin_end(16)

        clamp = Adw.Clamp()
        clamp.set_maximum_size(520)
        clamp.set_tightening_threshold(400)
        clamp.set_child(self.content_box)

        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.scroll.set_vexpand(True)
        self.scroll.set_hexpand(True)
        self.scroll.set_child(clamp)
        viewport = self.scroll.get_child()
        self._viewport: Optional[Gtk.Viewport] = (
            viewport if isinstance(viewport, Gtk.Viewport) else None
        )

        self._actions_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        self._actions_box.set_halign(Gtk.Align.CENTER)
        self._actions_box.set_margin_top(12)
        self._actions_box.set_margin_bottom(14)
        self._actions_box.set_margin_start(16)
        self._actions_box.set_margin_end(16)

        self._toolbar_view = Adw.ToolbarView()
        self._toolbar_view.set_vexpand(True)
        self._toolbar_view.set_hexpand(True)
        self._toolbar_view.set_bottom_bar_style(Adw.ToolbarStyle.RAISED_BORDER)
        self._toolbar_view.set_content(self.scroll)
        self._toolbar_view.add_bottom_bar(self._actions_box)
        self._toolbar_view.set_reveal_bottom_bars(False)
        self.append(self._toolbar_view)

        self.play_again_btn: Optional[Gtk.Button] = None
        self.back_to_menu_btn: Optional[Gtk.Button] = None
        self.back_to_lobby_btn: Optional[Gtk.Button] = None

    def set_size_tier(self, size_tier: str):
        normalized = normalize_size_tier(size_tier)
        if normalized == self._size_tier:
            return
        self._size_tier = normalized
        content_spacing, content_mv, content_mh, actions_mt, actions_mb, actions_mh, hero_icon_px = (
            _SUMMARY_VIEW_METRICS[normalized]
        )
        self.content_box.set_spacing(content_spacing)
        self.content_box.set_margin_top(content_mv)
        self.content_box.set_margin_bottom(content_mv)
        self.content_box.set_margin_start(content_mh)
        self.content_box.set_margin_end(content_mh)
        self._actions_box.set_margin_top(actions_mt)
        self._actions_box.set_margin_bottom(actions_mb)
        self._actions_box.set_margin_start(actions_mh)
        self._actions_box.set_margin_end(actions_mh)
        if self._hero_icon is not None:
            self._hero_icon.set_pixel_size(hero_icon_px)

    def _set_scroll_to_focus(self, enabled: bool):
        if self._viewport is not None:
            self._viewport.set_scroll_to_focus(enabled)

    def _cancel_scroll_top_idle(self):
        if self._scroll_top_idle_id is not None:
            GLib.source_remove(self._scroll_top_idle_id)
            self._scroll_top_idle_id = None

    def _jump_scroll_to_top(self):
        if self.scroll.get_kinetic_scrolling():
            self.scroll.set_kinetic_scrolling(False)
            self.scroll.set_kinetic_scrolling(True)
        adj = self.scroll.get_vadjustment()
        adj.set_value(adj.get_lower())

    def scroll_to_top(self) -> bool:
        self._scroll_top_idle_id = None
        self._jump_scroll_to_top()
        if not self._page_transitioning:
            self._set_scroll_to_focus(True)
        return False

    def _reset_scroll_position(self):
        self._cancel_scroll_top_idle()
        self._set_scroll_to_focus(False)
        self._jump_scroll_to_top()
        self._scroll_top_idle_id = GLib.idle_add(
            self.scroll_to_top,
            priority=GLib.PRIORITY_LOW,
        )

    def on_page_showing(self):
        self._page_transitioning = True
        self._set_scroll_to_focus(False)
        self._jump_scroll_to_top()

    def on_page_shown(self):
        self._page_transitioning = False
        self._reset_scroll_position()

    def _is_colorblind_mode(self) -> bool:
        return bool(self.get_colorblind_mode()) if self.get_colorblind_mode is not None else False

    @staticmethod
    def _clear_box(box: Gtk.Box):
        child = box.get_first_child()
        while child is not None:
            next_child = child.get_next_sibling()
            box.remove(child)
            child = next_child

    def clear(self):
        self._page_transitioning = False
        self._cancel_scroll_top_idle()
        self._jump_scroll_to_top()
        self._set_scroll_to_focus(True)
        if (
            self._stats is None
            and self.content_box.get_first_child() is None
            and self._actions_box.get_first_child() is None
        ):
            return
        self._stats = None
        self._hero_icon = None
        self.play_again_btn = None
        self.back_to_menu_btn = None
        self.back_to_lobby_btn = None
        self._clear_box(self.content_box)
        self._clear_box(self._actions_box)
        self._toolbar_view.set_reveal_bottom_bars(False)

    def refresh(self):
        if self._stats is not None:
            self.set_stats(self._stats)

    def set_stats(self, stats: GameStats):
        self._set_scroll_to_focus(False)
        self._stats = stats
        self._clear_box(self.content_box)
        self._clear_box(self._actions_box)

        self.play_again_btn = None
        self.back_to_menu_btn = None
        self.back_to_lobby_btn = None

        # Hero header
        hero_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        hero_box.set_halign(Gtk.Align.CENTER)

        icon_badge = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
        icon_badge.set_halign(Gtk.Align.CENTER)
        icon_badge.set_valign(Gtk.Align.CENTER)
        icon_badge.add_css_class("summary-hero-icon")
        icon_badge.add_css_class("summary-win" if stats.human_won else "summary-lose")

        hero_icon = Gtk.Image.new_from_icon_name(
            "starred-symbolic" if stats.human_won else "face-sad-symbolic"
        )
        hero_icon.set_pixel_size(_SUMMARY_VIEW_METRICS[self._size_tier][6])
        self._hero_icon = hero_icon
        hero_icon.set_halign(Gtk.Align.CENTER)
        hero_icon.set_valign(Gtk.Align.CENTER)
        hero_icon.set_hexpand(True)
        hero_icon.set_vexpand(True)
        icon_badge.append(hero_icon)
        hero_box.append(icon_badge)

        title_label = Gtk.Label(label=_("You won!") if stats.human_won else _("You lost"))
        title_label.add_css_class("title-1")
        hero_box.append(title_label)

        subtitle_text = (
            _("Congratulations! You cleared your hand first.")
            if stats.human_won
            else _("{name} won the game.").format(name=stats.winner_name)
        )
        subtitle_label = Gtk.Label(label=subtitle_text)
        subtitle_label.add_css_class("dim-label")
        subtitle_label.set_wrap(True)
        subtitle_label.set_justify(Gtk.Justification.CENTER)
        hero_box.append(subtitle_label)

        self.content_box.append(hero_box)

        # Highlight stat cards
        kpi_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        kpi_box.set_homogeneous(True)
        kpi_box.append(self._create_kpi_card(format_duration(stats.duration_seconds), _("Duration")))
        kpi_box.append(self._create_kpi_card(str(stats.total_turns), _("Turns")))
        kpi_box.append(self._create_kpi_card(str(stats.cards_played_by_human), _("Cards played")))
        self.content_box.append(kpi_box)

        # Standings group
        if stats.standings:
            standings_group = Adw.PreferencesGroup()
            standings_group.set_title(_("Standings"))
            for rank, standing in enumerate(stats.standings, start=1):
                row = Adw.ActionRow()
                row.set_title(standing.name)
                if standing.is_winner:
                    row.set_subtitle(_("Winner"))
                else:
                    row.set_subtitle(_("Cards remaining: {count}").format(count=standing.cards_left))

                avatar = Adw.Avatar.new(32, standing.name, not standing.is_computer)
                if standing.is_computer:
                    avatar.set_icon_name("computer-symbolic")
                row.add_prefix(avatar)

                badge = Gtk.Label(label=format_rank(1 if standing.is_winner else rank))
                badge.set_valign(Gtk.Align.CENTER)
                badge.add_css_class("summary-rank-pill")
                badge.add_css_class("numeric")
                if standing.is_winner or rank == 1:
                    badge.add_css_class("summary-winner-pill")
                elif rank == 2:
                    badge.add_css_class("summary-rank-second")
                elif rank == 3:
                    badge.add_css_class("summary-rank-third")

                difficulty_label = (
                    format_ai_difficulty(standing.ai_difficulty)
                    if standing.is_computer
                    else None
                )
                if difficulty_label is not None:
                    suffix_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
                    suffix_box.set_valign(Gtk.Align.CENTER)

                    difficulty_pill = Gtk.Label(label=difficulty_label)
                    difficulty_pill.set_valign(Gtk.Align.CENTER)
                    difficulty_pill.add_css_class("summary-difficulty-pill")
                    diff_class = ai_difficulty_css_class(standing.ai_difficulty)
                    if diff_class is not None:
                        difficulty_pill.add_css_class(diff_class)
                    difficulty_pill.set_tooltip_text(
                        _("AI difficulty: {difficulty}").format(difficulty=difficulty_label)
                    )
                    suffix_box.append(difficulty_pill)
                    suffix_box.append(badge)
                    row.add_suffix(suffix_box)
                else:
                    row.add_suffix(badge)

                standings_group.add(row)
            self.content_box.append(standings_group)

        # Detailed statistics group
        stats_group = Adw.PreferencesGroup()
        stats_group.set_title(_("Game Statistics"))
        stat_rows = [
            (_("Cards on table"), str(stats.cards_on_table)),
            (_("Cards played by you"), str(stats.cards_played_by_human)),
            (_("Cards drawn by you"), str(stats.cards_drawn_by_human)),
            (_("Card stacks"), str(stats.stacks_count)),
            (_("Special cards played"), str(stats.special_cards_played)),
            (_("Penalty cards dealt (+2/+4)"), str(stats.penalty_cards_dealt)),
        ]
        for label_text, value_text in stat_rows:
            row = Adw.ActionRow()
            row.set_title(label_text)
            value_label = Gtk.Label(label=value_text)
            value_label.set_valign(Gtk.Align.CENTER)
            value_label.add_css_class("heading")
            value_label.add_css_class("numeric")
            row.add_suffix(value_label)
            stats_group.add(row)
        self.content_box.append(stats_group)

        # Match Replay group (Move History + Card Pile)
        if stats.move_history or stats.table_stack:
            replay_group = Adw.PreferencesGroup()
            replay_group.set_title(_("Match Replay"))

            history_row = Adw.ActionRow()
            history_row.set_title(_("Move History"))
            history_row.set_subtitle(
                _n("{count} move", "{count} moves", len(stats.move_history)).format(
                    count=len(stats.move_history)
                )
            )
            history_row.set_activatable(True)
            history_icon = Gtk.Image.new_from_icon_name("document-open-recent-symbolic")
            history_row.add_prefix(history_icon)
            history_chevron = Gtk.Image.new_from_icon_name("go-next-symbolic")
            history_chevron.add_css_class("dim-label")
            history_row.add_suffix(history_chevron)
            history_row.connect("activated", lambda _r: self._open_replay_dialog("history"))
            replay_group.add(history_row)

            pile_row = Adw.ActionRow()
            pile_row.set_title(_("Card Pile"))
            pile_row.set_subtitle(
                _n("{count} card on table", "{count} cards on table", len(stats.table_stack)).format(
                    count=len(stats.table_stack)
                )
            )
            pile_row.set_activatable(True)
            pile_icon = Gtk.Image.new_from_icon_name("view-grid-symbolic")
            pile_row.add_prefix(pile_icon)

            pile_suffix = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=8)
            pile_suffix.set_valign(Gtk.Align.CENTER)
            if stats.table_stack:
                strip = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
                strip.set_valign(Gtk.Align.CENTER)
                strip.add_css_class("summary-pile-strip")
                cb_mode = self._is_colorblind_mode()
                for card in reversed(stats.table_stack[:5]):
                    strip.append(
                        create_mini_card(
                            card,
                            colorblind_mode=cb_mode,
                            width=24,
                            height=34,
                            icon_size=13,
                        )
                    )
                pile_suffix.append(strip)

            pile_chevron = Gtk.Image.new_from_icon_name("go-next-symbolic")
            pile_chevron.add_css_class("dim-label")
            pile_suffix.append(pile_chevron)
            pile_row.add_suffix(pile_suffix)
            pile_row.connect("activated", lambda _r: self._open_replay_dialog("stack"))
            replay_group.add(pile_row)

            self.content_box.append(replay_group)

        # Pinned bottom action buttons
        if stats.is_multiplayer:
            self.back_to_lobby_btn = self._create_action_button(
                _("Back to Lobby"),
                "go-previous-symbolic",
                suggested=True,
                callback=self._on_back_to_lobby_clicked,
            )
            self._actions_box.append(self.back_to_lobby_btn)
        else:
            self.play_again_btn = self._create_action_button(
                _("Play Again"),
                "view-refresh-symbolic",
                suggested=True,
                callback=self._on_play_again_clicked,
            )
            self._actions_box.append(self.play_again_btn)

            self.back_to_menu_btn = self._create_action_button(
                _("Back to Menu"),
                "go-home-symbolic",
                suggested=False,
                callback=self._on_back_to_menu_clicked,
            )
            self._actions_box.append(self.back_to_menu_btn)

        self._toolbar_view.set_reveal_bottom_bars(True)
        self._reset_scroll_position()

    @staticmethod
    def _create_kpi_card(value: str, caption: str) -> Gtk.Box:
        card = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        card.add_css_class("card")
        card.add_css_class("summary-kpi-card")
        card.set_halign(Gtk.Align.FILL)

        value_label = Gtk.Label(label=value)
        value_label.add_css_class("title-2")
        value_label.add_css_class("numeric")
        card.append(value_label)

        caption_label = Gtk.Label(label=caption)
        caption_label.add_css_class("dim-label")
        caption_label.add_css_class("caption")
        card.append(caption_label)

        return card

    @staticmethod
    def _create_action_button(
        label: str,
        icon_name: str,
        suggested: bool,
        callback: Callable,
    ) -> Gtk.Button:
        content = Adw.ButtonContent()
        content.set_label(label)
        content.set_icon_name(icon_name)

        btn = Gtk.Button()
        btn.set_child(content)
        btn.add_css_class("pill")
        if suggested:
            btn.add_css_class("suggested-action")
        btn.connect("clicked", callback)
        return btn

    def _open_replay_dialog(self, initial_tab: str):
        if self._stats is None:
            return
        root = self.get_root()
        parent = root if isinstance(root, Gtk.Window) else None
        show_match_history_dialog(
            parent,
            moves=self._stats.move_history,
            stack=self._stats.table_stack,
            initial_tab=initial_tab,
            colorblind_mode=self._is_colorblind_mode(),
            filter_counts=self._stats.move_filter_counts,
        )

    def _on_play_again_clicked(self, _button):
        if self.on_play_again is not None:
            self.on_play_again()

    def _on_back_to_menu_clicked(self, _button):
        if self.on_back_to_menu is not None:
            self.on_back_to_menu()

    def _on_back_to_lobby_clicked(self, _button):
        if self.on_back_to_lobby is not None:
            self.on_back_to_lobby()

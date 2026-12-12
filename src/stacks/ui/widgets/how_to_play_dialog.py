import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gtk
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ...i18n import _
from .game_widgets import create_card_preview

__all__ = ["show_how_to_play_dialog"]


def _make_section_heading(text: str) -> Gtk.Label:
    label = Gtk.Label(label=text)
    label.add_css_class("title-3")
    label.set_halign(Gtk.Align.START)
    label.set_margin_top(4)
    return label


def _make_body_label(text: str, *, dim: bool = False) -> Gtk.Label:
    label = Gtk.Label(label=text)
    label.set_halign(Gtk.Align.START)
    label.set_xalign(0.0)
    label.set_wrap(True)
    if dim:
        label.add_css_class("dim-label")
    return label


def _make_arrow() -> Gtk.Image:
    arrow = Gtk.Image.new_from_icon_name("go-next-symbolic")
    arrow.set_pixel_size(20)
    arrow.set_valign(Gtk.Align.CENTER)
    arrow.add_css_class("how-to-play-arrow")
    return arrow


def _make_labeled_card(
    card: Card,
    caption: str,
    *,
    colorblind_mode: bool,
    tag_style: str = "success",
) -> Gtk.Box:
    col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    col.set_halign(Gtk.Align.CENTER)
    col.set_valign(Gtk.Align.CENTER)
    col.append(create_card_preview(card, colorblind_mode=colorblind_mode, compact=True))

    tag = Gtk.Label(label=caption)
    tag.add_css_class("how-to-play-tag")
    if tag_style == "accent":
        tag.add_css_class("tag-accent")
    col.append(tag)
    return col


def _make_stacked_pile_preview(
    underlays: list[Card],
    top_card: Card,
    count: int,
    *,
    colorblind_mode: bool,
) -> Gtk.Overlay:
    stage = Gtk.Overlay()
    stage.set_halign(Gtk.Align.CENTER)
    stage.set_valign(Gtk.Align.CENTER)
    stage.add_css_class("table-stack-stage")

    first = create_card_preview(underlays[0], colorblind_mode=colorblind_mode, compact=True)
    first.add_css_class("card-stack-underlay")
    first.add_css_class("how-to-play-stack-underlay-1")
    stage.set_child(first)

    if len(underlays) >= 2:
        second = create_card_preview(underlays[1], colorblind_mode=colorblind_mode, compact=True)
        second.add_css_class("card-stack-underlay")
        second.add_css_class("how-to-play-stack-underlay-2")
        stage.add_overlay(second)

    top_widget = create_card_preview(top_card, colorblind_mode=colorblind_mode, compact=True)
    stage.add_overlay(top_widget)
    stage.set_measure_overlay(top_widget, True)

    badge = Gtk.Label(label=f"×{count}")
    badge.set_halign(Gtk.Align.END)
    badge.set_valign(Gtk.Align.START)
    badge.set_margin_top(2)
    badge.set_margin_end(2)
    badge.add_css_class("stack-badge")
    stage.add_overlay(badge)

    return stage


def _make_fanned_pair(
    back_card: Card,
    front_card: Card,
    *,
    colorblind_mode: bool,
) -> Gtk.Overlay:
    overlay = Gtk.Overlay()
    overlay.set_halign(Gtk.Align.CENTER)
    overlay.set_valign(Gtk.Align.CENTER)
    overlay.add_css_class("how-to-play-fan")

    back = create_card_preview(back_card, colorblind_mode=colorblind_mode, compact=True)
    back.add_css_class("how-to-play-fan-back")
    overlay.set_child(back)

    front = create_card_preview(front_card, colorblind_mode=colorblind_mode, compact=True)
    front.add_css_class("how-to-play-fan-front")
    overlay.add_overlay(front)
    overlay.set_measure_overlay(front, True)

    return overlay


def _make_example_card(title: str, stage: Gtk.Widget, description: str) -> Gtk.Box:
    card_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=12)
    card_box.add_css_class("card")
    card_box.add_css_class("how-to-play-card")

    title_label = Gtk.Label(label=title)
    title_label.add_css_class("heading")
    title_label.set_halign(Gtk.Align.START)
    card_box.append(title_label)

    stage_frame = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
    stage_frame.set_halign(Gtk.Align.FILL)
    stage_frame.add_css_class("how-to-play-stage")
    stage.set_hexpand(True)
    stage.set_halign(Gtk.Align.CENTER)
    stage_frame.append(stage)
    card_box.append(stage_frame)

    card_box.append(_make_body_label(description, dim=True))
    return card_box


def _build_matching_example(colorblind_mode: bool) -> Gtk.Box:
    stage = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=14)
    stage.set_valign(Gtk.Align.CENTER)

    table_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    table_col.set_halign(Gtk.Align.CENTER)
    table_col.set_valign(Gtk.Align.CENTER)
    table_title = Gtk.Label(label=_("On the table"))
    table_title.add_css_class("caption")
    table_title.add_css_class("dim-label")
    table_col.append(table_title)
    table_col.append(
        create_card_preview(
            Card(CardType.CARD_7, CardColor.RED),
            colorblind_mode=colorblind_mode,
            compact=True,
        )
    )
    stage.append(table_col)

    stage.append(_make_arrow())

    choices_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    choices_col.set_halign(Gtk.Align.CENTER)
    choices_col.set_valign(Gtk.Align.CENTER)
    choices_title = Gtk.Label(label=_("Playable cards"))
    choices_title.add_css_class("caption")
    choices_title.add_css_class("dim-label")
    choices_col.append(choices_title)

    cards_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=10)
    cards_row.set_halign(Gtk.Align.CENTER)
    cards_row.append(
        _make_labeled_card(
            Card(CardType.CARD_4, CardColor.RED),
            _("Same color"),
            colorblind_mode=colorblind_mode,
        )
    )
    cards_row.append(
        _make_labeled_card(
            Card(CardType.CARD_7, CardColor.BLUE),
            _("Same number"),
            colorblind_mode=colorblind_mode,
        )
    )
    cards_row.append(
        _make_labeled_card(
            Card(CardType.CARD_WILDCARD, None),
            _("Anytime"),
            colorblind_mode=colorblind_mode,
            tag_style="accent",
        )
    )
    choices_col.append(cards_row)
    stage.append(choices_col)

    return _make_example_card(
        _("Matching Color or Number"),
        stage,
        _(
            "Match the top card's color or value, or play a Wildcard. "
            "If you have no playable card, draw from the deck."
        ),
    )


def _build_stacking_example(colorblind_mode: bool) -> Gtk.Box:
    stage = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    stage.set_valign(Gtk.Align.CENTER)

    hand_cards = [
        Card(CardType.CARD_5, CardColor.BLUE),
        Card(CardType.CARD_5, CardColor.RED),
        Card(CardType.CARD_5, CardColor.GREEN),
    ]

    hand_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    hand_col.set_halign(Gtk.Align.CENTER)
    hand_col.set_valign(Gtk.Align.CENTER)
    hand_title = Gtk.Label(label=_("In your hand"))
    hand_title.add_css_class("caption")
    hand_title.add_css_class("dim-label")
    hand_col.append(hand_title)

    hand_row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
    hand_row.set_halign(Gtk.Align.CENTER)
    for card in hand_cards:
        hand_row.append(
            create_card_preview(card, colorblind_mode=colorblind_mode, compact=True)
        )
    hand_col.append(hand_row)
    stage.append(hand_col)

    stage.append(_make_arrow())

    result_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    result_col.set_halign(Gtk.Align.CENTER)
    result_col.set_valign(Gtk.Align.CENTER)
    result_title = Gtk.Label(label=_("Played together"))
    result_title.add_css_class("caption")
    result_title.add_css_class("dim-label")
    result_col.append(result_title)
    result_col.append(
        _make_stacked_pile_preview(
            hand_cards[:2],
            hand_cards[2],
            count=3,
            colorblind_mode=colorblind_mode,
        )
    )
    stage.append(result_col)

    return _make_example_card(
        _("Stacking Identical Values"),
        stage,
        _(
            "With Card stacking enabled (on by default), playing one card automatically "
            "drops all other cards of the same value from your hand at once."
        ),
    )


def _build_queuing_example(colorblind_mode: bool) -> Gtk.Box:
    stage = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    stage.set_valign(Gtk.Align.CENTER)

    stage.append(
        create_card_preview(
            Card(CardType.CARD_PLUS_2, CardColor.YELLOW),
            colorblind_mode=colorblind_mode,
            compact=True,
        )
    )
    stage.append(_make_arrow())
    stage.append(
        create_card_preview(
            Card(CardType.CARD_PLUS_2, CardColor.RED),
            colorblind_mode=colorblind_mode,
            compact=True,
        )
    )
    stage.append(_make_arrow())

    result_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    result_col.set_halign(Gtk.Align.CENTER)
    result_col.set_valign(Gtk.Align.CENTER)

    badge = Gtk.Label(label="+4")
    badge.add_css_class("how-to-play-penalty-badge")
    badge.set_halign(Gtk.Align.CENTER)
    result_col.append(badge)

    caption = Gtk.Label(label=_("Next player draws 4"))
    caption.add_css_class("caption")
    caption.add_css_class("dim-label")
    result_col.append(caption)
    stage.append(result_col)

    return _make_example_card(
        _("Chaining Draw Penalties"),
        stage,
        _(
            "When Draw card queuing is enabled in Game Settings, you can pass a +2 or +4 "
            "penalty to the next player by playing a matching draw card instead of drawing."
        ),
    )


def _make_card_guide_row(
    preview: Gtk.Widget,
    title: str,
    description: str,
) -> Gtk.Box:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=16)
    row.add_css_class("card")
    row.add_css_class("how-to-play-guide-row")
    row.set_valign(Gtk.Align.CENTER)

    preview_slot = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
    preview_slot.set_size_request(82, -1)
    preview_slot.set_halign(Gtk.Align.CENTER)
    preview_slot.set_valign(Gtk.Align.CENTER)
    preview.set_halign(Gtk.Align.CENTER)
    preview.set_valign(Gtk.Align.CENTER)
    preview_slot.append(preview)
    row.append(preview_slot)

    text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
    text_col.set_hexpand(True)
    text_col.set_valign(Gtk.Align.CENTER)

    title_label = Gtk.Label(label=title)
    title_label.add_css_class("heading")
    title_label.set_halign(Gtk.Align.START)
    title_label.set_xalign(0.0)
    text_col.append(title_label)

    text_col.append(_make_body_label(description, dim=True))
    row.append(text_col)
    return row


def _make_tip_row(icon_name: str, title: str, description: str) -> Gtk.Box:
    row = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
    row.set_valign(Gtk.Align.START)

    icon = Gtk.Image.new_from_icon_name(icon_name)
    icon.set_pixel_size(20)
    icon.set_valign(Gtk.Align.START)
    icon.set_margin_top(2)
    icon.add_css_class("dim-label")
    row.append(icon)

    text_col = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    text_col.set_hexpand(True)

    title_label = Gtk.Label(label=title)
    title_label.add_css_class("heading")
    title_label.set_halign(Gtk.Align.START)
    title_label.set_xalign(0.0)
    text_col.append(title_label)

    text_col.append(_make_body_label(description, dim=True))
    row.append(text_col)
    return row


def show_how_to_play_dialog(
    parent: Gtk.Window,
    *,
    colorblind_mode: bool = False,
) -> Adw.Dialog:
    dialog = Adw.Dialog()
    dialog.set_title(_("How to Play"))
    dialog.set_content_width(660)
    dialog.set_content_height(580)
    if hasattr(Adw, "DialogPresentationMode"):
        dialog.set_presentation_mode(Adw.DialogPresentationMode.BOTTOM_SHEET)

    header_bar = Adw.HeaderBar()

    content = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    content.set_margin_top(12)
    content.set_margin_bottom(28)
    content.set_margin_start(20)
    content.set_margin_end(20)

    # Objective
    intro_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
    intro_box.add_css_class("card")
    intro_box.add_css_class("how-to-play-card")
    intro_title = Gtk.Label(label=_("Objective"))
    intro_title.add_css_class("heading")
    intro_title.set_halign(Gtk.Align.START)
    intro_box.append(intro_title)
    intro_box.append(
        _make_body_label(
            _(
                "Be the first player to play all the cards from your hand. "
                "Each player starts with 7 cards by default. On your turn, play a matching "
                "card onto the pile or draw from the deck."
            ),
            dim=True,
        )
    )
    content.append(intro_box)

    # Gameplay examples
    content.append(_make_section_heading(_("Examples")))
    content.append(_build_matching_example(colorblind_mode))
    content.append(_build_stacking_example(colorblind_mode))
    content.append(_build_queuing_example(colorblind_mode))

    # Cards guide
    content.append(_make_section_heading(_("Cards")))
    card_entries = [
        (
            _make_fanned_pair(
                Card(CardType.CARD_7, CardColor.BLUE),
                Card(CardType.CARD_3, CardColor.RED),
                colorblind_mode=colorblind_mode,
            ),
            _("Number Cards (0–9)"),
            _("Standard cards in four colors. Play one matching the active color or number."),
        ),
        (
            create_card_preview(
                Card(CardType.CARD_SKIP, CardColor.GREEN),
                colorblind_mode=colorblind_mode,
                compact=True,
            ),
            _("Skip"),
            _(
                "Skips the next player's turn. With Skip card queuing enabled, players can "
                "chain Skip cards onto the next player instead of being blocked immediately."
            ),
        ),
        (
            create_card_preview(
                Card(CardType.CARD_REVERSE, CardColor.BLUE),
                colorblind_mode=colorblind_mode,
                compact=True,
            ),
            _("Reverse"),
            _(
                "Reverses the direction of play. In a two-player game, it acts like a Skip "
                "and gives you another turn immediately."
            ),
        ),
        (
            create_card_preview(
                Card(CardType.CARD_PLUS_2, CardColor.YELLOW),
                colorblind_mode=colorblind_mode,
                compact=True,
            ),
            _("Draw Two (+2)"),
            _(
                "Forces the next player to draw 2 cards. Can also be stacked or chained "
                "when enabled in Game Settings."
            ),
        ),
        (
            create_card_preview(
                Card(CardType.CARD_WILDCARD, None),
                colorblind_mode=colorblind_mode,
                compact=True,
            ),
            _("Wildcard"),
            _("Can be played on any card. Lets you choose the next active color."),
        ),
        (
            create_card_preview(
                Card(CardType.CARD_PLUS_4, None),
                colorblind_mode=colorblind_mode,
                compact=True,
            ),
            _("Wild Draw Four (+4)"),
            _(
                "Can be played on any card. Forces the next player to draw 4 cards and lets "
                "you choose the next active color."
            ),
        ),
    ]
    for preview, title, description in card_entries:
        content.append(_make_card_guide_row(preview, title, description))

    # Tips & Controls
    content.append(_make_section_heading(_("Tips & Controls")))
    tips_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
    tips_box.add_css_class("card")
    tips_box.add_css_class("how-to-play-card")
    tips_box.append(
        _make_tip_row(
            "preferences-system-symbolic",
            _("Customizable Rules"),
            _(
                "Before starting a match or creating a room, customize starting cards, "
                "stacking, draw and skip queuing, drawing until playable, and passing."
            ),
        )
    )
    tips_box.append(
        _make_tip_row(
            "input-keyboard-symbolic",
            _("Keyboard Shortcuts"),
            _(
                "Press 1–9 to play a card, D to draw, P to pass, and 1–4 to pick a wildcard "
                "color. Press Ctrl+? anytime to view all shortcuts."
            ),
        )
    )
    content.append(tips_box)

    clamp = Adw.Clamp()
    clamp.set_maximum_size(600)
    clamp.set_tightening_threshold(420)
    clamp.set_child(content)

    scroll = Gtk.ScrolledWindow()
    scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
    scroll.set_vexpand(True)
    scroll.set_hexpand(True)
    scroll.set_child(clamp)

    toolbar_view = Adw.ToolbarView()
    toolbar_view.add_top_bar(header_bar)
    toolbar_view.set_content(scroll)
    dialog.set_child(toolbar_view)

    dialog.present(parent)
    return dialog

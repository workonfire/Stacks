import gi

gi.require_version("Gtk", "4.0")

from gi.repository import Gtk
from stackslib.enums import CardColor, CardType
from stackslib.game import Card
from ...i18n import _
from .card_widgets import create_card_preview

__all__ = [
    "make_section_heading",
    "make_body_label",
    "make_fanned_pair",
    "build_matching_example",
    "build_stacking_example",
    "build_queuing_example",
]


def make_section_heading(text: str) -> Gtk.Label:
    label = Gtk.Label(label=text)
    label.add_css_class("title-3")
    label.set_halign(Gtk.Align.START)
    label.set_margin_top(4)
    return label


def make_body_label(text: str, *, dim: bool = False) -> Gtk.Label:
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


def make_fanned_pair(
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

    card_box.append(make_body_label(description, dim=True))
    return card_box


def build_matching_example(colorblind_mode: bool) -> Gtk.Box:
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


def build_stacking_example(colorblind_mode: bool) -> Gtk.Box:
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


def build_queuing_example(colorblind_mode: bool) -> Gtk.Box:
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

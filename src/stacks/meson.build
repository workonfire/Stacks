py.install_sources(
  [
    '__init__.py',
    '__main__.py',
    'i18n.py',
    'main.py',
    'settings.py',
  ],
  subdir: 'stacks',
)

py.install_sources(
  [
    'updater/__init__.py',
    'updater/updater.py',
    'updater/updater_utils.py',
  ],
  subdir: 'stacks/updater',
)

py.install_sources(
  [
    'game/__init__.py',
    'game/cards.py',
    'game/difficulty.py',
    'game/feedback.py',
    'game/singleplayer.py',
    'game/stats.py',
  ],
  subdir: 'stacks/game',
)

py.install_sources(
  [
    'multiplayer/__init__.py',
    'multiplayer/client.py',
    'multiplayer/info_parser.py',
    'multiplayer/lobby.py',
    'multiplayer/state.py',
  ],
  subdir: 'stacks/multiplayer',
)

py.install_sources(
  [
    'ui/__init__.py',
    'ui/ai_turn_controller.py',
    'ui/deal_controller.py',
    'ui/game_session_controller.py',
    'ui/main_window.py',
    'ui/multiplayer_coordinator.py',
    'ui/size_tier.py',
    'ui/update_controller.py',
    'ui/window_actions.py',
  ],
  subdir: 'stacks/ui',
)

py.install_sources(
  [
    'ui/views/__init__.py',
    'ui/views/game_summary_view.py',
    'ui/views/game_view.py',
    'ui/views/main_view.py',
    'ui/views/multiplayer_room_view.py',
  ],
  subdir: 'stacks/ui/views',
)

py.install_sources(
  [
    'ui/widgets/__init__.py',
  ],
  subdir: 'stacks/ui/widgets',
)

py.install_sources(
  [
    'ui/widgets/cards/__init__.py',
    'ui/widgets/cards/back_painter.py',
    'ui/widgets/cards/backgrounds.py',
    'ui/widgets/cards/button.py',
    'ui/widgets/cards/canvas.py',
    'ui/widgets/cards/face_painter.py',
    'ui/widgets/cards/flight.py',
    'ui/widgets/cards/hand_view.py',
    'ui/widgets/cards/specs.py',
    'ui/widgets/cards/texture_cache.py',
  ],
  subdir: 'stacks/ui/widgets/cards',
)

py.install_sources(
  [
    'ui/widgets/table/__init__.py',
    'ui/widgets/table/action_bar.py',
    'ui/widgets/table/event_banner.py',
    'ui/widgets/table/player_card.py',
    'ui/widgets/table/players_strip.py',
    'ui/widgets/table/status_bar.py',
    'ui/widgets/table/table_card.py',
    'ui/widgets/table/table_halo.py',
    'ui/widgets/table/tabletop_backdrop.py',
  ],
  subdir: 'stacks/ui/widgets/table',
)

py.install_sources(
  [
    'ui/widgets/history/__init__.py',
    'ui/widgets/history/avatar_cache.py',
    'ui/widgets/history/items.py',
    'ui/widgets/history/sidebar.py',
    'ui/widgets/history/view.py',
  ],
  subdir: 'stacks/ui/widgets/history',
)

py.install_sources(
  [
    'ui/widgets/chat/__init__.py',
    'ui/widgets/chat/panel.py',
    'ui/widgets/chat/popover.py',
  ],
  subdir: 'stacks/ui/widgets/chat',
)

py.install_sources(
  [
    'ui/widgets/lobby/__init__.py',
    'ui/widgets/lobby/players_panel.py',
    'ui/widgets/lobby/rules_group.py',
  ],
  subdir: 'stacks/ui/widgets/lobby',
)

py.install_sources(
  [
    'ui/widgets/dialogs/__init__.py',
    'ui/widgets/dialogs/about.py',
    'ui/widgets/dialogs/color_picker.py',
    'ui/widgets/dialogs/common.py',
    'ui/widgets/dialogs/how_to_play.py',
    'ui/widgets/dialogs/how_to_play_examples.py',
    'ui/widgets/dialogs/preferences.py',
    'ui/widgets/dialogs/room.py',
    'ui/widgets/dialogs/shortcuts.py',
    'ui/widgets/dialogs/update.py',
  ],
  subdir: 'stacks/ui/widgets/dialogs',
)

install_subdir(
  'assets',
  install_dir: py.get_install_dir() / 'stacks',
)

py.install_sources(
  [
    '__init__.py',
    '__main__.py',
    'i18n.py',
    'main.py',
    'settings.py',
    'updater.py',
  ],
  subdir: 'stacks',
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
    'multiplayer/lobby.py',
    'multiplayer/state.py',
  ],
  subdir: 'stacks/multiplayer',
)

py.install_sources(
  [
    'ui/__init__.py',
    'ui/main_window.py',
    'ui/multiplayer_coordinator.py',
    'ui/update_controller.py',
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
    'ui/widgets/about_dialog.py',
    'ui/widgets/card_flight.py',
    'ui/widgets/chat_popover.py',
    'ui/widgets/color_picker_dialog.py',
    'ui/widgets/dialogs.py',
    'ui/widgets/game_bars.py',
    'ui/widgets/game_widgets.py',
    'ui/widgets/history_panel.py',
    'ui/widgets/how_to_play_dialog.py',
    'ui/widgets/player_card.py',
    'ui/widgets/preferences_dialog.py',
    'ui/widgets/room_dialogs.py',
    'ui/widgets/shortcuts_dialog.py',
    'ui/widgets/update_dialog.py',
  ],
  subdir: 'stacks/ui/widgets',
)

install_subdir(
  'assets',
  install_dir: py.get_install_dir() / 'stacks',
)

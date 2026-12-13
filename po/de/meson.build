custom_target(
  'stacks-' + lang + '-mo',
  input: 'LC_MESSAGES' / 'stacks.po',
  output: 'stacks.mo',
  command: [msgfmt, '-o', '@OUTPUT@', '@INPUT@'],
  build_by_default: true,
  install: true,
  install_dir: get_option('localedir') / lang / 'LC_MESSAGES',
)

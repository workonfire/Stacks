project(
  'Stacks',
  version: '1.0.0',
  license: 'GPL-3.0-or-later',
  meson_version: '>=1.1.0',
)

py = import('python').find_installation(pure: true)
if not py.language_version().version_compare('>=3.10')
  error('Stacks requires Python >= 3.10, found ' + py.language_version())
endif

gnome = import('gnome')
app_id = 'eu.wzium.Stacks'

subdir('src/stacks')
subdir('po')

conf = configuration_data()
conf.set('PYTHON', py.full_path())

configure_file(
  input: 'src/stacks.in',
  output: 'stacks',
  configuration: conf,
  install: true,
  install_dir: get_option('bindir'),
  install_mode: 'rwxr-xr-x',
)

desktop_file = files('packaging' / (app_id + '.desktop'))
install_data(
  desktop_file,
  install_dir: get_option('datadir') / 'applications',
)

metainfo_file = files('packaging/flatpak' / (app_id + '.metainfo.xml'))
install_data(
  metainfo_file,
  install_dir: get_option('datadir') / 'metainfo',
)

install_data(
  'src/stacks/assets/icons/hicolor/scalable/apps' / (app_id + '.svg'),
  install_dir: get_option('datadir') / 'icons/hicolor/scalable/apps',
)

install_data(
  'src/stacks/assets/icons/hicolor/symbolic/apps' / (app_id + '-symbolic.svg'),
  install_dir: get_option('datadir') / 'icons/hicolor/symbolic/apps',
)

install_data(
  'LICENSE',
  install_dir: get_option('datadir') / 'licenses' / app_id,
)

desktop_utils = find_program('desktop-file-validate', required: false)
if desktop_utils.found()
  test('Validate desktop file', desktop_utils, args: [desktop_file])
endif

appstreamcli = find_program('appstreamcli', required: false)
if appstreamcli.found()
  test(
    'Validate metainfo file',
    appstreamcli,
    args: ['validate', '--no-net', '--explain', metainfo_file],
  )
endif

gnome.post_install(
  gtk_update_icon_cache: true,
  update_desktop_database: true,
)

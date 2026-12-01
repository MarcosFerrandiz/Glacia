gnome = import('gnome')

schema_file = app_id + '.gschema.xml'

gnome.compile_schemas(depend_files: schema_file)
install_data(schema_file, install_dir: join_paths(datadir, 'glib-2.0', 'schemas'))

install_data(
  app_id + '.desktop',
  install_dir: join_paths(datadir, 'applications'),
)

install_data(
  app_id + '.metainfo.xml',
  install_dir: join_paths(datadir, 'metainfo'),
)

install_data(
  app_id + '.autostart.desktop',
  install_dir: join_paths(get_option('sysconfdir'), 'xdg', 'autostart'),
)

install_data(
  join_paths('icons', 'hicolor', 'scalable', 'apps', app_id + '.svg'),
  install_dir: join_paths(datadir, 'icons', 'hicolor', 'scalable', 'apps'),
)

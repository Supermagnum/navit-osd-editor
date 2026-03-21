# Adding menu items via descriptors

## Driver Break example

`navit_osd_editor/plugins/driver_break_descriptor.json` defines a tree of `menu_screens`. Each screen has a `parent_path` such as:

`["Settings", "Plugins", "Driver Break", "Profiles", "Hiking"]`

for a screen that should appear under **Hiking**.

## `merge_menu_screens` behaviour

1. The base `MenuModel` (from XML `<gui>`) is **cloned**; the original is not mutated.
2. For each descriptor screen, every name in `parent_path` is ensured to exist as a `MenuScreen` (placeholders created if missing).
3. Links are added between consecutive names on `parent_path` so navigation works.
4. The new screen is appended to the model and linked from the last parent.
5. If `screen_name` already exists, the insertion is **skipped** and a warning is logged.

## Testing a new descriptor

1. Add or edit a JSON file under `navit_osd_editor/plugins/` or a path listed in Preferences.
2. Restart the app or accept Preferences to reload descriptors.
3. Open a config whose menu already contains the start of your path (for example **Settings → Plugins**), or rely on placeholders for missing parents.
4. Confirm the new screen appears in the menu tree and in the screen preview.

Unit tests can call `validate_descriptor`, `DescriptorLoader.load_all`, and `merge_menu_screens` on a small synthetic `MenuModel`; see `tests/test_plugins.py` and `tests/test_integration.py`.

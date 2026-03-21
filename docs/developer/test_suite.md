# Automated test suite

This document lists every test in `tests/`, what it checks, and the expected outcome. The suite is the regression safety net for coordinates, XML I/O, the OSD model, canvas behaviour, menus, plugins, export, integration flows, and packaging.

## How to run

From the repository root (with dev dependencies installed, see [contributing](contributing.md)):

```bash
pytest tests/ -q
```

Headless Qt (recommended for CI and SSH sessions):

```bash
QT_QPA_PLATFORM=offscreen pytest tests/ -q
```

Coverage (matches `make coverage`):

```bash
pytest --cov=navit_osd_editor --cov-report=term-missing tests/
```

## Latest recorded run (informational)

Results below are a **snapshot** only; re-run the commands above on your machine or in CI for the current state.

| When | Command | Outcome |
|------|---------|---------|
| 2026-03-21 | `pytest tests/ -q` | **91 passed** in ~0.37 s (Python 3.12, Linux) |

If any test fails, treat it as a regression unless the change under review intentionally updates behaviour (in that case, update tests and this document together).

## Tests by file

### `tests/test_coordinates.py` (12)

| Test | What it verifies | Expected result |
|------|------------------|-----------------|
| `test_parse_positive_pixel` | Pixel coordinates parse as positive px. | Pass |
| `test_parse_negative_pixel_anchor` | Leading `-` marks negative edge anchor, value stored positive. | Pass |
| `test_parse_percent` | Percent strings parse as `pct`. | Pass |
| `test_parse_percent_float` | Float percents parse correctly. | Pass |
| `test_negative_percent_rejected` | Negative percent is invalid. | Pass (`ValueError`) |
| `test_negative_wh_rejected` | Negative width/height axis rejects `-` values. | Pass (`ValueError`) |
| `test_round_trip_px` | `format_coordinate(parse_coordinate(...))` for anchored px. | Pass |
| `test_round_trip_pct` | Round-trip for percent. | Pass |
| `test_round_trip_pct_float_normalized` | `10.0%` formats as `10%`. | Pass |
| `test_resolve_px_positive` | Pixel resolves to integer offset on axis. | Pass |
| `test_resolve_px_negative_anchor` | Negative anchor resolves against screen size. | Pass |
| `test_resolve_percent` | Percent resolves against axis size. | Pass |

### `tests/test_xmlio.py` (4)

| Test | What it verifies | Expected result |
|------|------------------|-----------------|
| `test_round_trip_minimal_osd` | Load golden `minimal_navit.xml`, save, OSD attributes unchanged; UTF-8 without BOM. | Pass |
| `test_xinclude_provenance` | Included OSD resolves from fragment file; provenance path matches fragment. | Pass |
| `test_include_cycle_raises` | Circular `xi:include` raises `IncludeCycleError`. | Pass |
| `test_save_splits_fragment` | Edits to OSD in included fragment are written to fragment; root keeps `xi:include`. | Pass |

### `tests/test_osd_collection.py` (3)

| Test | What it verifies | Expected result |
|------|------------------|-----------------|
| `test_remove_middle_preserves_other_ids` | Removing one item keeps stable ids for others. | Pass |
| `test_undo_set_attribute` | `SetAttributeCommand` + undo restores XML attribute. | Pass |
| `test_undo_set_coordinate` | `SetCoordinateCommand` + undo restores coordinate string. | Pass |

### `tests/test_canvas.py` (5)

| Test | What it verifies | Expected result |
|------|------------------|-----------------|
| `test_ghost_opacity` | Disabled OSD item is drawn more transparent than enabled. | Pass |
| `test_move_pushes_undo_and_updates_element` | Scene geometry commit updates `x` and pushes undo; undo restores. | Pass |
| `test_negative_anchor_scene_position` | Negative x/y map to expected pixel positions on scene. | Pass |
| `test_osd_configuration_mask_visibility` | `set_osd_configuration` shows/hides items by bitmask. | Pass |
| `test_properties_enabled_undo_updates_opacity` | Disabling via attribute + refresh lowers opacity; undo restores. | Pass |

### `tests/test_export.py` (11)

| Test | What it verifies | Expected result |
|------|------------------|-----------------|
| `test_scale_value_positive_px` | Layout scale maps px across resolutions. | Pass |
| `test_scale_value_negative_anchor` | Negative-anchor px scales consistently. | Pass |
| `test_scale_value_percent_unchanged` | Percent coords unchanged by scaler. | Pass |
| `test_scale_value_wh_minimum_one` | Width/height scale keeps minimum size. | Pass |
| `test_layout_scaler_collection_negative_and_positive` | Full collection scale: positive and negative anchors. | Pass |
| `test_export_osd_only_xml_utf8_no_bom` | OSD-only export is UTF-8 XML, no BOM, root `navit`. | Pass |
| `test_export_updates_xinclude` | Export with include wiring leaves stable `xi:include` href. | Pass |
| `test_export_backs_up_osd_and_root_on_repeat` | Second export creates timestamped backups for root and OSD file. | Pass |
| `test_export_creates_backups` | Export over existing OSD file creates backup. | Pass |
| `test_scale_export_reload_roundtrip_coords` | Scale, export fragment, reload via include: coords match scaled values. | Pass |
| `test_export_osd_fragment_backward_compat` | `export_osd_fragment` writes `navit` wrapper with OSD content. | Pass |

### `tests/test_plugins.py` (16)

| Test | What it verifies | Expected result |
|------|------------------|-----------------|
| `test_validate_descriptor_ok` | Valid minimal descriptor passes validation. | Pass |
| `test_validate_missing_plugin_id` | Missing `plugin_id` raises `DescriptorValidationError`. | Pass |
| `test_validate_bad_schema_version` | Wrong `schema_version` raises. | Pass |
| `test_validate_osd_missing_type_name` | OSD entry without `type_name` raises. | Pass |
| `test_descriptor_loader_mixed_dir` | Loader accepts good JSON, records error for bad file. | Pass |
| `test_descriptor_loader_nested_json` | Valid descriptor in a nested subdirectory is loaded. | Pass |
| `test_descriptor_loader_skips_build_subdirectory` | JSON under `build/` is ignored; invalid JSON there does not surface as loader error. | Pass |
| `test_merge_osd_types_skips_builtin_name` | Plugin cannot override built-in type name; warns; unique name merges. | Pass |
| `test_merge_menu_screens_existing_path` | New screen under existing parent path gets link from parent. | Pass |
| `test_merge_menu_screens_placeholders` | Missing intermediate screens created as placeholders. | Pass |
| `test_merge_menu_screens_duplicate_warns` | Duplicate screen name logs warning; keeps original title. | Pass |
| `test_driver_break_descriptor_file` | Shipped `driver_break_descriptor.json` validates; schema v2, `dialogs`, OSD types and menu paths. | Pass |
| `test_validate_dialog_missing_trigger_command` | `dialogs` entry without `trigger_command` raises `DescriptorValidationError`. | Pass |
| `test_validate_descriptor_schema_version_1_no_dialogs` | Schema v1 descriptor without `dialogs` loads; `dialogs` defaults empty. | Pass |
| `test_load_result_dialogs_property` | `LoadResult.dialogs` merges dialogs from multiple descriptors. | Pass |
| `test_plugin_types_install` | Loader on package plugins yields types; `install_plugin_types` registers meta. | Pass |

### `tests/test_command_discovery.py` (13)

| Test | What it verifies | Expected result |
|------|------------------|-----------------|
| `test_scan_registered_commands_finds_table_entry` | C scan extracts command from `plugin_register_navit_object_func` (or equivalent). | Pass |
| `test_likely_dialog_heuristic_true_within_50_lines` | `gui_internal_menu` near registration sets `likely_dialog=True`. | Pass |
| `test_likely_dialog_heuristic_false_beyond_50_lines` | Registration and `gui_internal_menu` far apart: `likely_dialog=False`. | Pass |
| `test_scan_navit_shipped_xml_extracts_navit_commands` | XML `onclick` yields `navit.*` names; non-`navit` calls excluded. | Pass |
| `test_scan_navit_shipped_xml_finds_navit_in_gui_cdata` | Same extraction inside ``<gui>`` CDATA (real ``navit_shipped.xml`` shape). | Pass |
| `test_validate_onclick_commands_unknown_and_known` | `validate_onclick_commands` emits `unknown_command` and `known_command`. | Pass |
| `test_merge_runtime_dialogs_links_from_parent_button` | `merge_runtime_dialogs` attaches dialog screen to parent with matching trigger. | Pass |
| `test_merge_runtime_dialogs_fallback_runtime_group` | Unmatched dialog lands under `[Runtime Dialogs]`. | Pass |
| `test_menu_diff_summary_onclick_unknown_count` | `MenuDiff.summary()` counts unknown onclick commands. | Pass |
| `test_navit_path_looks_like_build_marker_file` | ``THIS_IS_THE_NAVIT_WORKING_DIR`` marks CMake runtime dir. | Pass |
| `test_navit_path_looks_like_build_cmake_install` | ``CMakeFiles`` + ``cmake_install.cmake`` heuristic. | Pass |
| `test_navit_path_not_build_plain_sources` | Plain tree with only ``.c`` is not flagged as build output. | Pass |
| `test_html_writer_skips_runtime_dialog_screens` | HTML writer omits runtime-only screens from output. | Pass |

### `tests/test_command_coverage.py` (5)

| Test | What it verifies | Expected result |
|------|------------------|-----------------|
| `test_command_coverage_descriptor_and_xml_overlap` | Per-command flags, XML orphans, summary counts. | Pass |
| `test_descriptor_trigger_missing_from_c_scan` | Descriptor ``trigger_command`` with no C registration listed. | Pass |
| `test_format_command_coverage_includes_sections` | Formatted report contains summary and XML orphan section. | Pass |
| `test_command_coverage_report_to_csv_columns` | CSV header and row fields (booleans as ``true``/``false``, line as string). | Pass |
| `test_driver_break_fork_inventory_vs_shipped_descriptor` | Ten fork-style C names vs shipped ``driver_break_descriptor.json`` and two XML onclick names. | Pass |

### `tests/test_integration.py` (6)

| Test | What it verifies | Expected result |
|------|------------------|-----------------|
| `test_open_save_roundtrip` | Golden minimal config: scene, menu tree, save; OSD snapshot unchanged. | Pass |
| `test_open_xinclude_roundtrip` | XInclude layout save keeps include in root and OSD in fragment. | Pass |
| `test_scale_export_reload` | Scale layout, export OSD, reload via include: expected coords. | Pass |
| `test_menu_parse_write_roundtrip` | GUI menu golden: parse, write, save, re-parse; screens and item counts stable. | Pass |
| `test_unsaved_changes_flag` | Undo stack dirty/clean around coordinate edit. | Pass |
| `test_descriptor_merge_into_open_file` | Driver-break descriptor merges menu screens and OSD types into model shapes. | Pass |

### `tests/test_menu.py` (11)

| Test | What it verifies | Expected result |
|------|------------------|-----------------|
| `test_parse_golden_screens_and_reachability` | Golden CDATA: root screen, reachability vs orphan screen. | Pass |
| `test_roundtrip_preserves_semantics` | Model to CDATA and back preserves screens and button fields. | Pass |
| `test_writer_script_after_img` | Writer emits `<script>` after `<img>` for buttons. | Pass |
| `test_source_scanner_minimal_c_file` | Heuristic scan finds screen embedded in C string. | Pass |
| `test_menu_diff_summary` | `diff_models` summary lists differing screens. | Pass |
| `test_menu_diff_screen_item_diffs` | Per-screen item count differences reported. | Pass |
| `test_scan_source_cdata_adjacent_strings` | CDATA mode merges adjacent string literals; `source_file` set. | Pass |
| `test_scan_source_plugin_dir_tags_file` | Extra plugin dirs scanned; screens tagged with source file. | Pass |
| `test_reorder_items_undo` | `ReorderItemsCommand` and undo restore order. | Pass |
| `test_menu_tree_unreachable_group` | Menu tree shows `[Unreachable]` group for orphan screens. | Pass |
| `test_find_gui_and_write_element` | `find_gui_element` + writer updates XML with menu markup. | Pass |

### `tests/test_packaging.py` (5)

| Test | What it verifies | Expected result |
|------|------------------|-----------------|
| `test_version_importable` | `importlib.metadata.version("navit-osd-editor")` or `pyproject.toml` fallback. | Pass |
| `test_cli_version` | `python -m navit_osd_editor --version` exit 0; stdout contains version. | Pass |
| `test_cli_no_display` | `--version` with minimal env (no `QT_QPA_PLATFORM`) still exit 0. | Pass |
| `test_descriptor_shipped` | Package `driver_break_descriptor.json` exists, valid JSON, `schema_version`. | Pass |
| `test_golden_files_present` | Every fixture listed in `tests/golden/README.md` exists on disk. | Pass |

## Supporting files

- `tests/conftest.py` — shared fixtures (for example session-scoped Qt application where needed).
- `tests/golden/` — XML/HTML fixtures; inventory in `tests/golden/README.md`.

Continuous integration runs the same tests on Python 3.10, 3.11, and 3.12 (see `.github/workflows/ci.yml`).

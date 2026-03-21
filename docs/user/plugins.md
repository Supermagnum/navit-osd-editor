# Plugin descriptors

Plugin integrations (for example Driver Break) can ship **JSON descriptor files** that declare extra OSD palette types and optional internal menu screens. The editor loads descriptors from:

1. The built-in package directory `navit_osd_editor/plugins/` (always scanned).
2. Each directory listed under **Edit → Preferences → Plugin descriptor directories**.

Under each configured root, every matching `*.json` file is discovered **recursively**. Paths that pass through a skipped directory name are ignored (for example `build/`, `.git/`, `.gradle/`, `venv/`, `CMakeFiles/`, `node_modules/`, `.pybuild/`) so normal build trees are not scanned.

Each JSON root must be a single plugin object and is validated against a fixed schema (`schema_version` must be `1`).

## Navit runtime UI vs this JSON

In Navit itself, Driver Break (and similar plugins) can expose **on-screen** behaviour in ways the editor does **not** read from disk:

- **C code** (`gui_internal_menu`, `gui_internal_button_new_with_callback`, etc.) builds full-screen dialogs and flows (fuel config, intervals, overnight, history, and so on). That is compiled plugin logic, not a JSON descriptor.
- **`navit_shipped.xml` / your `navit.xml`** can list internal-GUI menu entries that call script commands such as `navit.driver_break_configure_intervals()`. Those entries live in XML/HTML menu CDATA and may or may not appear in your file; they are **runtime** hooks for Navit’s internal GUI.

The JSON descriptor format used here is **only** for **navit-osd-editor**: palette types, default sizes, optional **declarative** menu screen stubs, and (schema version 2) **`dialogs`** entries that describe runtime-built screens for preview and tree merging. It does **not** execute C or auto-generate XML from `driver_break_osd.c`.

**Tools → Command coverage report** asks for the Navit **source** directory used for command discovery (the tree that contains `navit/plugin/…/*.c`, e.g. `<checkout>/navit` — **not** CMake’s `build/navit`, which has `navit.xml` but usually no plugin sources), then optionally **Navit shipped config (`navit_shipped.xml`)** for the onclick column: that is the default config that ships with Navit (internal GUI menu CDATA), **not** the active user file you edit under **File → Open** (`navit.xml`). Choosing your own `navit.xml` still parses, but it may omit commands that exist only in the shipped default menu. The navit-osd-editor repo includes `navit_shipped.xml` at its root (upstream copy) so you can point the dialog there without checking out Navit. The report lists each registered command vs descriptor `trigger_command` coverage, vs `navit.<name>(` references in that XML, plus “undocumented” (neither) and descriptor triggers missing from the C scan. **Export as CSV** writes the per-command table (`command`, `in_descriptor`, `in_xml`, `likely_dialog`, `source_file`, `line`) for spreadsheets or diffs. **Refresh** reloads JSON descriptors from disk, rescans C and XML using the same paths, updates the text report, and refreshes the palette and menu model when a config is open.

If you point **Preferences → Plugin descriptor directories** at a checkout of the C plugin repository (for example a `navit-driver-break` tree), the editor will only load files that **actually exist** there as `*.json` matching the schema. Many plugin trees contain **no** such file; the reference descriptor for Driver Break in this project lives at `navit_osd_editor/plugins/driver_break_descriptor.json`. To edit from another clone, copy or symlink that JSON into a subdirectory of the tree you add (for example `plugin/driver_break/osd_editor/driver_break_descriptor.json`) or add the folder that already contains it.

## Nothing loads from my path — checklist

1. **Confirm files** — Run `find /your/path -name '*.json' -not -path '*/build/*'` (adjust skips as needed). If there are no plugin descriptors, the editor will not invent them; pointing at the “right” plugin **source** directory is not enough by itself.
2. **Invalid JSON** — Broken or non-schema files are skipped and recorded internally; fix the file or check the console/log if you run from a terminal.
3. **Under a skipped directory** — JSON only under `build/`, `.git/`, `.gradle/`, etc. is ignored. Move or symlink the file to a scanned path.
4. **Driver Break** — Use the built-in `driver_break_descriptor.json` shipped with navit-osd-editor, or copy that file from this repo into the tree you list in Preferences.

See also the [README](https://github.com/Supermagnum/navit-osd-editor/blob/main/README.md) section *If you add a path but no extra plugin types or menus appear*.

## Top-level fields

| Field | Meaning |
|-------|---------|
| `schema_version` | Must be `1` for this release. |
| `plugin_id` | Short stable identifier string. |
| `display_name` | Human-readable plugin name. |
| `osd_types` | List of OSD type descriptors (palette + defaults). |
| `menu_screens` | List of menu screen descriptors to merge into the menu model. |

## OSD type descriptor

Each entry includes `type_name`, `display_name`, `category` (palette toolbox group), `default_w`, `default_h`, `supported_attributes` (list of XML attribute names), `supports_resize`, `fill_color` as `#RRGGBB`, and optional `description`.

Types whose names collide with **built-in** Navit types are skipped with a log warning; built-ins are never overridden.

## Menu screen descriptor

Each entry has `screen_name`, `parent_path` (list of screen names from root to the parent), `title`, and `items` (buttons, links, or form buttons). The loader clones the base menu model, ensures placeholder screens and links exist along `parent_path`, then appends the new screen. If `screen_name` already exists, insertion is skipped with a warning.

## Annotated example (based on Driver Break)

The repository ships `navit_osd_editor/plugins/driver_break_descriptor.json`. Structurally it looks like this (values abbreviated):

```json
{
  "schema_version": 1,
  "plugin_id": "driver_break",
  "display_name": "Driver Break",
  "osd_types": [
    {
      "type_name": "driver_break_status",
      "display_name": "Driver break status",
      "category": "driver_break",
      "default_w": 200,
      "default_h": 60,
      "supported_attributes": ["type", "x", "y", "w", "h", "enabled", "background_color", "text_color", "osd_configuration"],
      "supports_resize": true,
      "fill_color": "#4A6FA5",
      "description": "Main OSD element showing break timer and compliance status."
    },
    {
      "type_name": "ev_battery_soc",
      "display_name": "EV battery SoC",
      "category": "ev",
      "default_w": 150,
      "default_h": 50,
      "supported_attributes": ["type", "x", "y", "w", "h", "enabled", "background_color", "text_color"],
      "supports_resize": true,
      "fill_color": "#2E8B57"
    }
  ],
  "menu_screens": [
    {
      "screen_name": "Profiles",
      "parent_path": ["Settings", "Plugins", "Driver Break"],
      "title": "Profiles",
      "items": [
        {
          "item_type": "button",
          "src": "gui_car",
          "onclick": "menu(\"#Car\")",
          "text": "Car"
        }
      ]
    }
  ]
}
```

- **`osd_types`**: adds palette entries under their `category`; `fill_color` tints canvas rectangles.
- **`menu_screens`**: `parent_path` encodes **Settings → Plugins → Driver Break** so the editor creates or reuses those screens and links **Profiles** beneath **Driver Break**.

Open the full file in the tree for every menu branch (Hiking, EV Settings, History, and so on).

## Validation

Validation is implemented in Python (`plugins.descriptor_schema`); invalid files are recorded in `LoadResult.errors` and do not stop loading of other JSON files.

# Menu editor

## Internal menu vs OSD palette

- **Internal menu** dock (bottom): hierarchy of `<gui type="internal">` menu screens, preview, and breadcrumb. If your `navit.xml` has no internal GUI block, this dock shows a hint and an **Open navit.xml** shortcut; **Edit → Add Screen…** stays disabled until a valid internal GUI exists.
- **OSD types** dock (left): palette for placing `<osd>` widgets on the **canvas** only. It does not create menu screens.

## Menu tree

The **Internal menu** dock shows a tree of named screens (`<a name="…">` in the internal HTML GUI). Screens are ordered as in the parsed model. You can add screens (including under a chosen parent), delete items, reparent screens via drag-and-drop or context menus, and reorder rows where the tree widget supports it; changes go through the same undo stack as OSD edits where commands are wired.

## Screen preview

Selecting a screen in the tree loads its items into the preview pane. Buttons and links render using simplified HTML-like layout so you can sanity-check labels and icons before saving.

## Drag to reorder

Within a screen, menu rows can be reordered by drag-and-drop when implemented in the tree widget; the model stores an ordered list per screen. Undo restores the previous order.

## Source diff

**Tools → Source diff…** asks for a directory of Navit C sources. The editor runs a heuristic or CDATA-oriented scan (see `menu.source_scanner`) and compares the resulting `MenuModel` to the XML-derived menu. The dialog summarizes screens only in source, only in XML, and screens that exist in both but with different item counts. This is an aid for developers syncing `gui_internal.c` with shipped XML, not a formal parser for all of C.

## Plugin source folder (command scan)

**Tools → Scan plugin source folder…** opens a directory picker for a Navit or plugin tree. The editor scans all `.c` files under that path for `plugin_register_navit_object_func` / `navit_add_func` style registrations and `{ "name", command_cast }` table rows, then shows a dialog listing every **registered command name** (path and line in the tooltip). Below that, the same dialog shows an **onclick cross-check** against the menu loaded from your open `navit.xml`; if no file is open or no `navit.*()` buttons exist in the model, that section is empty even when the C scan found many commands. The scan also updates warning markers in the menu tree when a config is open.

**Tools → Command coverage report…** extends that workflow with descriptor comparison and an optional second file pick for **shipped** `navit_shipped.xml` (default internal-GUI menu wiring), not your active `navit.xml`; see the [plugin descriptors](plugins.md) page.

## Unreachable screens

Screens that are not reachable from the root screen via `MenuLink` targets appear under an **`[Unreachable]`** group in the tree. They are still part of the document and are saved back to the `<gui>` CDATA; the label is only a navigation hint.

# Quickstart

This walkthrough assumes you have opened the application and loaded a Navit configuration file that contains at least one `<osd>` element (for example a copy of `tests/golden/minimal_navit.xml`).

1. **Open a configuration**  
   Choose **File → Open…** and select your `navit.xml` (or another root config that includes OSD elements). The canvas shows each OSD item as a coloured rectangle; the title bar shows `navit-osd-editor — <filename>`.

2. **Move an OSD element**  
   Click an item on the canvas and drag it. Release to commit the move. Coordinates update in the backing XML through the undo stack.

3. **Change a property**  
   With one item selected, use the **Properties** dock to edit attributes (type, enabled flag, non-coordinate fields). Coordinate spin boxes reflect parsed `x`, `y`, `w`, `h` values.

4. **Save**  
   Choose **File → Save** to write the merged configuration (root XML and any fragment files the serializer manages). The title bar `*` dirty indicator clears when the undo stack is clean after a successful save.

## Keyboard shortcuts

| Shortcut   | Action        |
|------------|---------------|
| Ctrl+Z     | Undo          |
| Ctrl+Shift+Z / Ctrl+Y | Redo (platform-dependent) |
| Ctrl+S     | Save          |
| Ctrl+W     | Close window (unsaved changes prompt if dirty) |

Exact redo bindings follow the standard Qt shortcuts on your platform.

## Next steps

- Read [OSD editor](osd_editor.md) for canvas behaviour, grid, anchors, and percent coordinates.
- Read [Export](export.md) for OSD-only save and `xi:include` export.

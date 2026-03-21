# User manual

This guide explains how to use **navit-osd-editor** day to day. Deeper topics are linked at the end.

## What this application does

navit-osd-editor edits two related parts of a Navit configuration:

1. **OSD (on-screen display)** — `<osd>` elements: widgets drawn on top of the map (compass, buttons, text, plugin types, and so on).
2. **Internal GUI menu** — the HTML-like menu inside `<gui type="internal">` (named screens, buttons, links, onclick handlers).

It reads and writes real **`navit.xml`** (or another root file you open), expands **`xi:include`** where possible, and can save fragments and backups. It does **not** run Navit itself.

### Two different XML files (common confusion)

| File | Role |
|------|------|
| **Your active config** (`navit.xml`, often under `~/.navit/`) | What you open with **File → Open**. This is what you edit and save. |
| **Shipped default** (`navit_shipped.xml` from Navit upstream) | Used only by **Tools → Command coverage report** (optional second step) to see which `navit.*()` commands appear in Navit’s **default** internal menu. It is **not** the file you normally edit for your device. A copy may ship at the **repository root** of navit-osd-editor for convenience. |

Do not mix these up when using tools: **Open** = your config; **coverage report’s XML picker** = shipped default for accurate “menu onclick” comparison.

---

## First launch

- The **central canvas** is the OSD layout for the logical screen size (toolbar **Width** / **Height**, **Landscape**).
- The **left dock** lists **OSD types** — drag entries **onto the canvas** to create new `<osd>` elements. This list is **not** the internal Settings menu.
- The **bottom dock** is the **Internal menu** editor. Until you open a file that contains `<gui type="internal">`, you may see a short explanation and **Open navit.xml**. Menu editing (add screen, tree, breadcrumb) applies only when that block exists.

---

## Opening and saving files

### Open

**File → Open…** (or the button on the hint page) selects your **root** Navit XML. The editor resolves **`xi:include`** and merges included fragments into one logical tree.

Some upstream configs (for example **`navit_shipped.xml`**) use includes such as `$NAVIT_SHAREDIR/maps/*.xml`. Those depend on Navit’s environment and globs. If a target cannot be resolved to **exactly one** real file, the editor **leaves that `xi:include` in place** and continues so you can still load the rest of the file. See [Export](export.md) for how saves work.

### Save

- **File → Save** — full configuration: root XML, reconstructed fragment files, and `<gui>` CDATA when present. Backups are created before overwriting. Details: [Export](export.md).
- **File → Save OSD only…** — standalone `<navit>` XML with all OSD elements; does not change your main config’s include wiring.
- **File → Export OSD with xi:include…** — writes an OSD fragment and inserts or updates **`xi:include`** in the loaded root config.

---

## OSD canvas

### Selection and layout

- Click an OSD item to select it; drag to move. Resize using handles when shown.
- **Rubber-band** drag on empty canvas to select multiple items.
- **Delete**: with the canvas focused, **Edit → Delete selected OSD**, or **Delete** / **Backspace**. Undo/redo applies. See [OSD editor](osd_editor.md) for anchors, percent coordinates, grid, and bitmask preview.

### Zoom and view

- **Toolbar**: zoom out, zoom in, **Actual size (100%)**, **Fit to window** (after the main OSD controls).
- **View** menu: same actions.
- **Keyboard**: **Ctrl++** / **Ctrl+=** (zoom in), **Ctrl+-** (zoom out), **Ctrl+0** (100%).
- **Ctrl + scroll wheel** on the canvas when the canvas has focus.

Click the canvas once if shortcuts or the wheel seem to do nothing (focus may be in a dock).

### Palette (left dock)

Drag a type from the palette onto the canvas to add an `<osd>`. Types come from built-in Navit definitions and from [plugin descriptors](plugins.md). You must have a configuration open (**File → Open**).

### Properties (right dock)

With **exactly one** OSD selected, edit attributes and coordinates. Changes go through the undo stack and into the live XML model.

---

## Internal menu editor (bottom dock)

When your file contains **`<gui type="internal">`**:

- **Tree** — screens (`<a name="…">`), items, hierarchy. You can **reparent** screens (drag-and-drop or context menu), **add child screens**, rename, reorder rows where supported.
- **Breadcrumb** under the tree — click a segment to jump.
- **Screen properties** — path, parent, title, runtime trigger when applicable.
- **Preview** — simplified rendering of the selected screen.
- **Edit → Add Screen…** — enabled when an internal GUI block exists; choose parent and optional trigger (completers improve after a command scan).
- Double-click **buttons** / **form buttons** to edit **onclick** (screen navigation, `navit.*()` calls, attributes, or custom text).

Unreachable screens appear under **`[Unreachable]`** as a navigation hint; they are still saved.

More detail: [Menu editor](menu_editor.md).

---

## Tools menu (summary)

| Action | Purpose |
|--------|---------|
| **Source diff…** | Compare menu-like structures from C sources vs XML-derived menu (developer-oriented). |
| **Scan plugin source folder…** | Scan `*.c` for registered `navit.*` commands; builds inventory for onclick checks and completers. Use a **source** tree (e.g. `…/navit`), not a CMake **build** output folder. |
| **Command coverage report…** | Compare C-registered commands, descriptor dialogs, and optionally **shipped** `navit_shipped.xml` onclick coverage; CSV export and refresh. |
| **Scale layout…** | Scale pixel coordinates between two resolutions (percent coords unchanged). |
| **Descriptor editor…** | Build/edit/export plugin descriptor JSON; import reapplies to the session. |

---

## Edit and View menus

- **Undo / Redo** — global for OSD and menu edits where wired.
- **Delete selected OSD** — removes selected canvas OSD elements (not menu rows; those use the menu tree context menu).
- **Add Screen…** — internal menu only when `<gui type="internal">` exists.
- **Preferences…** — descriptor directories, icon path, source-diff options, etc.
- **View** — zoom in/out, actual size, fit to window.

---

## Preferences

**Edit → Preferences…** stores settings with Qt (**organisation** `navit-gps`, **application** `navit-osd-editor`), typically under `~/.config/` on Linux.

- Extra directories for plugin **`*.json`** descriptors (recursive scan; some folder names skipped).
- Optional **icon directory** for menu preview.
- **Source diff** scan mode and plugin paths where applicable.

---

## Command line

```text
navit-osd-editor --version
navit-osd-editor --help
```

No GUI is started for `--version` / `--help`.

---

## Where to read next

| Topic | Document |
|-------|----------|
| Install from pip or `.deb` | [Installation](installation.md) |
| Short first-run steps | [Quickstart](quickstart.md) |
| Canvas, grid, anchors, bitmask | [OSD editor](osd_editor.md) |
| Menu tree, scan, coverage | [Menu editor](menu_editor.md) |
| Save, backups, `xi:include` export | [Export](export.md) |
| JSON descriptors, Driver Break | [Plugins](plugins.md) |
| Tests, contributing | [Contributing](../developer/contributing.md) (developer) |

HTML documentation: from the repository root, `make docs` (Sphinx) and open `docs/_build/html/index.html`.

# Architecture

## Module dependency (high level)

```text
                    +-------------+
                    | main_window |
                    +------+------+
           +--------+------+--------+----------------+
           |        |             |                |
           v        v             v                v
     +----------+  +-------+  +-----------+   +-------------+
     |  canvas  |  | xmlio |  |  model    |   | menu/* UI   |
     +----+-----+  +-------+  +-----------+   +-------------+
          |                      ^
          v                      |
     +----------+          +-----------+
     |   core   |          |  plugins  |
     +----------+          +-----------+
```

Lower layers do not import `main_window`. Canvas code depends on `model`, `core`, and the shared undo stack.

## Data flow: load to save

1. **Load** — `LoadedConfig(path)` runs the include resolver, producing a single merged `lxml` tree plus a **provenance** map from each node to the physical file it came from.
2. **OSD** — `OsdCollection.from_loaded_config` walks all `<osd>` elements, wraps each in `OsdElement` (coordinates parsed into `Coordinate` values), and registers stable IDs.
3. **Menu** — `find_gui_element` + `parse_gui_element` build `MenuModel`; `merge_menu_screens` appends plugin-defined screens from JSON descriptors.
4. **UI** — `OsdScene` creates one graphics item per `OsdElement`. Edits push `QUndoCommand` subclasses that mutate the underlying element and call `to_element()` where needed.
5. **Save** — `MenuHtmlWriter` writes CDATA back into the `<gui>` node; `save_loaded_config` splits the merged tree into root XML and fragment files using expanded-include metadata.

## Provenance map

Every significant XML node (elements, and some comments / PIs) maps to an absolute `Path` of the file that owns it after include expansion. That map drives **where new `<osd>` elements are inserted** and **how the serializer rewrites** `xi:include` boundaries.

## Why element keys, not `id(node)`

Earlier designs keyed provenance or side maps with Python `id(lxml proxy)`. Under some runtimes (for example with PyQt loaded), small integer `id()` values can be reused across distinct proxy objects, which corrupts maps keyed only by `id()`. The codebase uses **the lxml element object itself** as the dict key (identity is stable for the lifetime of that proxy).

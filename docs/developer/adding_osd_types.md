# Adding OSD types

## Built-in types (`core/osd_types.py`)

Edit the `_BUILTIN` dictionary in `navit_osd_editor/core/osd_types.py`. Each `OsdTypeMeta` entry sets:

- `label` — palette display name  
- `fill_rgb` — canvas preview colour  
- `default_w`, `default_h` — defaults for new elements  
- `supports_explicit_wh` — whether resize handles are shown  
- `category` — toolbox grouping  
- `supported_attributes` — tuple of XML attribute names documented for that OSD type  

Keep palette colours visually distinct where types appear adjacent in the same category.

After changing built-ins, run tests and update user or API docs if behaviour is user-visible.

## Plugin descriptors instead

Prefer a **JSON descriptor** when the type is optional, third-party, or shipped by a plugin (see `driver_break_descriptor.json`). Descriptors are merged at startup; they must not reuse built-in `type_name` values.

Use built-ins for types that ship with upstream Navit and should always be available without extra configuration.

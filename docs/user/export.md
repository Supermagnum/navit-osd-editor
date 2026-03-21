# Saving and export

## `xi:include` and Navit runtime paths

When opening a root file, the editor expands **`xi:include`** elements whose targets resolve to **exactly one** existing file on disk (after environment-variable expansion). Includes that use **unexpanded** variables (for example `$NAVIT_SHAREDIR/...`) or **globs** that match zero or more than one file are **left as `xi:include` nodes** in the merged tree so the document still loads. Saving writes them back like other root-owned markup. If you rely on those includes at runtime, keep backups before editing; see backup naming below.

## File → Save

Writes the **entire** loaded configuration: the root XML, any `xi:include` fragment files reconstructed by the serializer, and the internal menu HTML inside the `<gui>` element when present. Existing target files are backed up before overwrite.

Use this when you edit both OSD elements and the menu and want one consistent save operation.

## Save OSD only

**File → Save OSD only…** writes a standalone XML file with a `<navit>` root containing all `<osd>` elements from the current collection. It does **not** modify `navit.xml` or `xi:include` references. Use it to publish a fragment for manual inclusion or testing.

## Export with xi:include

**File → Export OSD with xi:include…** confirms that `navit.xml` will be modified, then writes the chosen OSD fragment path and inserts or updates an `xi:include` under the merged `<navit>` (or equivalent) tree in the loaded config. The `href` is relative to the directory of the root config file. After export, the in-memory tree is saved so the root file on disk reflects the new include.

If an include for the same fragment path already exists (including after prior load and expansion), the `href` is updated instead of duplicating the include.

## Scale layout

**Tools → Scale layout…** opens a dialog with source and target width and height. The editor scales pixel coordinates proportionally between resolutions, preserves negative anchoring semantics, leaves percent coordinates unchanged, and clamps widths and heights to at least one pixel. The operation is one undoable command that replaces the collection contents.

## Backup file naming

Before overwriting an existing file, the editor copies it to a timestamped backup in the same directory:

`<original_name>.bak.<YYYYMMDDTHHMMSS>` in UTC, with a numeric suffix if that name already exists.

This applies to OSD export targets, root `navit.xml` when modified by export, and files written by the main serializer during **Save**.

# OSD editor

## Canvas

The central view is a `QGraphicsScene` sized to the logical screen dimensions (width and height spin boxes on the toolbar, plus a landscape toggle). Each `<osd>` element from the loaded configuration becomes a selectable rectangle. Negative `x` or `y` values in Navit mean anchoring from the right or bottom edge; the editor shows a small corner marker on items that use negative anchoring.

## Palette

The left dock lists built-in OSD types grouped by category, plus any types contributed by plugin JSON descriptors. Drag a type onto the canvas to insert a new element at the default insertion point defined by the loaded config.

## Properties panel

When exactly one OSD item is selected, the Properties dock shows its XML attributes. Coordinate attributes are edited through dedicated widgets that understand pixels versus percent. Other attributes map directly to element attributes on the live `lxml` node.

## Grid and snap

Enable **Grid** on the toolbar and set **Grid px** to snap move and resize operations to a pixel grid during drags.

## Anchor modes (positive vs negative coordinates)

For pixel coordinates, a **positive** value is measured from the top-left of the logical screen along that axis. A **negative** value in Navit XML stores the distance from the opposite edge (right for `x`, bottom for `y`). The internal model keeps a magnitude plus a “negative anchor” flag so scaling between resolutions preserves that semantics.

## Percent coordinates

Percent values (for example `50%`) are interpreted relative to the corresponding screen dimension. The layout scaler does **not** rescale percent values when changing resolution, because they are already resolution-independent.

## OSD configuration bitmask preview

The **OSD cfg preview** spin box on the toolbar is a bitmask. OSD elements that declare `osd_configuration` are shown only when the non-zero bits of the element’s mask overlap the preview mask. Elements without the attribute, or with mask zero, are always visible. Disabled (`enabled="no"`) items are drawn semi-transparent (“ghost” look) but remain editable.

## Ghost items

Items with `enabled="no"` appear faded on the canvas so you can still select and edit them. They are included in the enabled-items bounding box used for **View → Fit to window** only when enabled; disabled items are excluded from that fit region.

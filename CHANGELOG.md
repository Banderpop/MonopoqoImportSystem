# Changelog

## 1.0.1 - 2026-12-02

Distribution suite: Edge + Hub + Blender.

- Hub 1.4.0
- Edge 2.5.1
- Blender add-on 0.2.2
- ZBrush plugin 0.1.2 (separate package)

### Added

- Blender model-version selection in Edge, one selector per product.
- "不导入" option for each product.
- Overwrite confirmation before replacing an existing order folder.
- Blender export saves dirty texture images before creating the ZIP.
- Blender 0.2.2 keeps the original OBJ instead of re-exporting it.

### Fixed

- Empty products no longer consume model numbering.
- Multi-product orders keep product index suffixes even when only one model is imported.
- Nested ZIP folders are accepted when importing original models.
- ZBrush import appends multiple SubTools instead of keeping only the last one.

## Unreleased

### Blender add-on 0.2.3 (branch `experimental/blender-0.2.3`)

- Experimental: re-export the current Blender object over the source OBJ before zipping.
- Not included in the distribution suite until verified; it can overwrite the original OBJ.
- Preserved on the experimental branch, not on `main`.

### Planned

- One-click upload to `MODIFIED_MODEL`.
- Token caching for uploads without the order page open.
- Persistent Hub job history and retry.
- Single launcher entry in the distribution suite.

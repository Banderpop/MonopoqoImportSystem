# Changelog

## 1.1.11 - 2026-12-18

Version selector numbering aligned with import filenames.

- Hub 1.6.5
- Edge 2.7.4
- Blender add-on 0.3.7

### Changed

- Product headings now use the same index as the import suffix.
- Single imported product has no `#` number.
- A product named `-2` is shown as `商品 #2`.
- Products without available models still consume their import index, matching Hub naming.

## 1.1.10 - 2026-12-18

Blender/Edge readability fixes.

- Hub 1.6.4
- Edge 2.7.3
- Blender add-on 0.3.7

### Added

- The ZBrush/Blender version selector now prefixes each product with its page item number, e.g. `商品 #1`.
- Blender shows a top-level red alert and a red retry button after a failed upload.

### Changed

- Failed upload state now remains visible in the Blender panel until the next upload attempt.

## 1.1.9 - 2026-12-16

Upload reliability update.

- Hub 1.6.4
- Edge 2.7.2
- Blender add-on 0.3.6

### Fixed

- Hub retries transient TLS/network failures on API requests.
- Upload uses the same request ID during retries.
- After a network error, Hub checks the file list before retrying, so an upload that reached the server is reported as success.
- Upload timeout raised to 600 seconds; Blender client timeout to 660 seconds.
- Prevents duplicate prefix numbering when a response is lost after acceptance.

## 1.1.8 - 2026-12-14

ZBrush white-model query correction.

- Hub 1.6.3
- Edge 2.7.2
- Blender add-on 0.3.5

### Fixed

- Fetch `MODIFIED_MESH` production files with `?fileType=MODIFIED_MESH`.
- No longer merges all production files, which duplicated selected meshes and mislabeled modified meshes.
- Deduplicate files by ID across order and production sources.

## 1.1.7 - 2026-12-14

ZBrush white-model filter correction.

- Hub 1.6.2
- Edge 2.7.2
- Blender add-on 0.3.5

### Fixed

- ZBrush list now accepts `DESIGN` only when the file is an OBJ.
- JPG/PNG/GLB and other design attachments are excluded.
- Supports selected white models stored under `DESIGN` as well as `MODIFIED_MESH`.

## 1.1.6 - 2026-12-13

ZBrush candidate filter fix.

- Hub 1.6.1
- Edge 2.7.1
- Blender add-on 0.3.5

### Fixed

- ZBrush version list now only contains `已选白模` and `修改后的白模`.
- Removed the broad `DESIGN` category, which pulled in JPG/GLB and unrelated files.
- ZBrush import accepts either selected or modified white model.

## 1.1.5 - 2026-12-13

ZBrush version selection.

- Hub 1.6.0
- Edge 2.7.0
- Blender add-on 0.3.5

### Added

- Edge shows the same per-product model-version selector for ZBrush.
- ZBrush candidates are the available `SELECTED_MESH` / `DESIGN` files.
- The selector defaults to the newest version.
- Selected files are forwarded to the Hub ZBrush job.
- The `不导入` option skips a product for ZBrush as well.
- Blender and ZBrush selections are cached separately per destination.

## 1.1.4 - 2026-12-07

One-click upload work.

- Hub 1.5.5
- Edge 2.6.1
- Blender add-on 0.3.5

### Added

- Hub remembers the Edge admin token in memory for background uploads.
- Blender panel adds **一键上传修改后模型**.
- Hub uploads the ZIP to `modified-texture-files` as `MODIFIED_MODEL`.
- Existing modified-model files are checked before upload.
- ZIP name gets the next available `2-`, `3-` prefix.
- Upload is verified by querying the file list after the request.
- Local ZIP is renamed to the final uploaded filename.
- Blender export is non-destructive: current OBJ is written into the ZIP staging area, not over the source OBJ.
- Model selector shows upload date and file size, and each product row can be collapsed.
- Hub persists recent job history to `hub_jobs.json`.
- Distribution suite has one root `start_hub.bat`; the duplicate `hub/start_hub.bat` is removed.
- Fixed Blender 4.5 OBJ export: removed the unsupported `apply_transform` keyword.
- Export writes a temporary ZIP and falls back to a new name when the old ZIP is locked or read-only.
- ZIP MTL keeps a texture reference and uses material names matching the exported OBJ.
- MTL texture paths are normalized to relative image names instead of absolute local paths.
- Upload sends `modelBindings` for the latest original model, fixing uploads when a product has multiple original models.
- Fixed upload prefix parsing for order numbers that begin with digits (e.g. `1021-...`).

### Notes

- Upload without the order page works while the cached token is valid.
- If the token is missing or expired, open the order page once to refresh it.
- Real upload was tested on an order; the latest multi-original `modelBindings` change still needs one confirmation.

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

### ZBrush version selection (Unreleased)

- Edge now shows the same per-product version selector for ZBrush.
- ZBrush candidates are the latest/older `SELECTED_MESH` / `DESIGN` files.
- The selected file and the `不导入` option are forwarded to the ZBrush job.

### Planned

- One-click upload to `MODIFIED_MODEL`.
- Token caching for uploads without the order page open.
- Persistent Hub job history and retry.
- Single launcher entry in the distribution suite.

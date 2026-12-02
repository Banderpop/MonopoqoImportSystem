# ZBrush OBJ Bridge

A Blender add-on that exports selected mesh objects as OBJ and opens them in ZBrush with one click.

## Requirements

- Blender 4.2+ (tested with Blender 5.2.2 LTS)
- **ZBrush 2026.1+** for fully automatic import (ZBrush Python API)
- **ZBrush 2022–2025** is supported in legacy mode: the OBJ is exported and ZBrush is started with the OBJ path
- Windows or macOS

In legacy mode, ZBrush is started as `ZBrush.exe "<OBJ path>"`. Depending on the ZBrush version it may import the OBJ directly; if it does not, drag the OBJ from the export folder into ZBrush.

## Install

1. Open `Edit > Preferences > Add-ons`.
2. Use the top-right menu and choose `Install from Disk...`.
3. Select `zbrush_obj_bridge-1.0.0.zip` and enable **ZBrush OBJ Bridge**.
4. In the 3D Viewport press `N` and open the **ZBrush** tab.

## Use

1. Select one or more mesh objects.
2. Click **Send Selected to ZBrush**.
3. The add-on writes an OBJ to `Documents/BlenderToZBrush/`.
4. On **ZBrush 2026.1+** it also writes a generated Python importer and starts `ZBrush.exe -script <importer>`, which imports the OBJ, draws it on the canvas, enters Edit mode, and frames it.
5. On **ZBrush 2022–2025** it starts `ZBrush.exe "<OBJ>"`. If ZBrush does not import it automatically, drag the OBJ into ZBrush.

Close ZBrush before sending: the bridge launches a new ZBrush process and does not send commands to an already-running session.

## How it works

```text
Selected meshes
  -> bpy.ops.wm.obj_export (Y-up)
  -> <export dir>/<name>_<timestamp>.obj
  -> ZBrush 2026.1+: generated .py, launched with `ZBrush.exe -script <script>`
     -> Tool:Import -> CanvasClick -> Transform:Edit -> Fit Mesh To View
  -> ZBrush 2022-2025: `ZBrush.exe "<OBJ path>"` (legacy best effort)
```

The OBJ is exported Y-up, matching ZBrush's coordinate system.

## Options

- **Launch ZBrush Automatically**: turn off to export only.
- **Apply Modifiers**: export the evaluated mesh.
- **Triangulate**: triangulate before export.
- **Preserve Object Groups**: write one OBJ group per selected object.
- **Export Materials / Textures**: write an MTL file and copy textures.

## Notes

- Multiple selected meshes are combined into one OBJ. They are not automatically split into separate SubTools.
- Meshes without faces and non-mesh objects are skipped.
- Chinese/non-ASCII object names become an ASCII file name; OBJ group names keep the original names.
- Prefer an ASCII export path for maximum ZBrush compatibility.

See [README.zh-CN.md](README.zh-CN.md) for the full Chinese guide.

## Build

```powershell
& "C:\Program Files\Blender Foundation\Blender 5.2\blender.exe" `
  --command extension build `
  --source-dir zbrush_obj_bridge `
  --output-dir dist
```

## License

GPL-3.0-or-later. ZBrush is a trademark of Maxon Computer GmbH; this project is not affiliated with Maxon.

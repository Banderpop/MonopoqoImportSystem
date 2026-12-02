# SPDX-License-Identifier: GPL-3.0-or-later
"""Core helpers for the ZBrush OBJ Bridge add-on.

Nothing in this module registers Blender classes; it only contains the
export/launch logic so it can be tested without the UI.
"""

from __future__ import annotations

import os
import platform
import re
import subprocess
import tempfile
import time
from datetime import datetime
from pathlib import Path

import bpy

ADDON_ID = __package__ or "zbrush_obj_bridge"

# Session-only information about the most recent transfer.  The panel uses it
# for the "last export" section; it deliberately does not get saved in the
# .blend file.
LAST = {
    "obj": "",
    "script": "",
    "folder": "",
    "names": [],
    "time": 0.0,
}


def get_prefs(context=None):
    """Return this add-on's preferences, or None while it is unregistered."""
    context = context or bpy.context
    addon = context.preferences.addons.get(ADDON_ID)
    return addon.preferences if addon else None


def default_export_dir() -> Path:
    """Pick a normal user-writable folder that also works well for ZBrush."""
    documents = Path.home() / "Documents"
    base = documents if documents.is_dir() else Path.home()
    return base / "BlenderToZBrush"


def get_export_dir(prefs) -> Path:
    """Resolve the configured export folder, falling back to the default."""
    raw = (getattr(prefs, "export_dir", "") or "").strip()
    if raw:
        path = Path(bpy.path.abspath(raw)).expanduser()
    else:
        path = default_export_dir()
    return path


def ensure_export_dir(prefs) -> Path:
    folder = get_export_dir(prefs)
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def _mesh_face_count(obj, context, apply_modifiers: bool) -> int:
    """Face count that the exporter will actually see."""
    if not apply_modifiers or not obj.modifiers:
        return len(obj.data.polygons)

    depsgraph = context.evaluated_depsgraph_get()
    obj_eval = obj.evaluated_get(depsgraph)
    mesh = None
    try:
        mesh = obj_eval.to_mesh()
        return len(mesh.polygons)
    except (RuntimeError, ReferenceError):
        return len(obj.data.polygons)
    finally:
        if mesh is not None:
            obj_eval.to_mesh_clear()


def collect_meshes(context, apply_modifiers: bool):
    """Return (exportable meshes, skipped mesh objects without faces)."""
    exportable = []
    skipped = []
    seen = set()

    for obj in context.selected_objects:
        if obj.type != "MESH" or obj.name in seen:
            continue
        seen.add(obj.name)
        if _mesh_face_count(obj, context, apply_modifiers) > 0:
            exportable.append(obj)
        else:
            skipped.append(obj)

    return exportable, skipped


def _ascii_slug(value: str, fallback: str = "Mesh") -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "_", value or "")
    value = re.sub(r"_+", "_", value).strip("._-")
    return value[:48] or fallback


def make_basename(objects, primary=None) -> str:
    primary = primary if primary in objects else objects[0]
    label = _ascii_slug(primary.name)
    if len(objects) > 1:
        label += f"_and_{len(objects) - 1}_more"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    return f"{label}_{stamp}"


def unique_path(path: Path) -> Path:
    """Avoid overwriting a previous export made in the same second."""
    candidate = path
    index = 2
    while candidate.exists():
        candidate = path.with_name(f"{path.stem}_{index}{path.suffix}")
        index += 1
    return candidate


def export_obj(context, objects, obj_path: Path, prefs, axis_y_up: bool = True) -> Path:
    """Export the current selection as a single Wavefront OBJ file."""
    obj_path = Path(obj_path)
    obj_path.parent.mkdir(parents=True, exist_ok=True)

    # The OBJ exporter takes the selection from the current context.  Isolate
    # the valid meshes so empty meshes and non-mesh objects do not end up in
    # the file as empty groups.
    view_layer = context.view_layer
    old_active = view_layer.objects.active
    selected_before = list(context.selected_objects)
    for obj in selected_before:
        obj.select_set(False)
    for obj in objects:
        obj.select_set(True)
    if old_active is None or old_active not in objects:
        view_layer.objects.active = objects[0]

    if axis_y_up:
        forward_axis, up_axis = "NEGATIVE_Z", "Y"
    else:
        forward_axis, up_axis = "Y", "Z"

    path_mode = "COPY" if prefs.export_materials else "AUTO"

    try:
        result = bpy.ops.wm.obj_export(
            filepath=str(obj_path),
            export_selected_objects=True,
            apply_modifiers=bool(prefs.apply_modifiers),
            export_uv=True,
            export_normals=True,
            export_materials=bool(prefs.export_materials),
            export_triangulated_mesh=bool(prefs.triangulate),
            export_object_groups=bool(prefs.export_object_groups),
            export_material_groups=False,
            export_vertex_groups=False,
            export_smooth_groups=False,
            forward_axis=forward_axis,
            up_axis=up_axis,
            global_scale=1.0,
            apply_transform=True,
            path_mode=path_mode,
        )
    finally:
        for obj in list(context.selected_objects):
            obj.select_set(False)
        for obj in selected_before:
            obj.select_set(True)
        if view_layer.objects.active != old_active:
            view_layer.objects.active = old_active

    if "FINISHED" not in result:
        raise RuntimeError(f"OBJ exporter returned {result!r}")
    if not obj_path.is_file() or obj_path.stat().st_size == 0:
        raise RuntimeError("The OBJ exporter did not write any geometry")

    return obj_path


def _python_string(value: str) -> str:
    """Return a safe Python string literal for the generated importer."""
    return repr(str(value))


def make_import_script(obj_path: Path, objects, addon_version: str = "") -> str:
    """Build a ZBrush 2026+ Python script that imports the OBJ and frames it."""
    names = ", ".join(
        _ascii_slug(obj.name, fallback=f"Object_{index}")
        for index, obj in enumerate(objects, start=1)
    )
    created = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    version_line = f"Bridge version: {addon_version}" if addon_version else ""

    return f'''"""Blender -> ZBrush OBJ Bridge importer.

Generated: {created}
Objects:   {names}
{version_line}

This file is executed by ZBrush with:
    ZBrush.exe -script "<this file>"

It uses the ZBrush 2026.1+ Python API. The OBJ path is embedded below so no
command-line arguments are required.
"""

import zbrush.commands as zbc

OBJ_PATH = {_python_string(str(obj_path))}


def main() -> None:
    # Give ZBrush a current tool to replace, then import the OBJ.
    if zbc.exists("Tool:SimpleBrush"):
        zbc.press("Tool:SimpleBrush")
    zbc.set_next_filename(OBJ_PATH)

    import_button = (
        "Tool:Import:Import"
        if zbc.exists("Tool:Import:Import")
        else "Tool:Import"
    )
    # FileNameSetNext preselects the OBJ. Enter confirms the import dialog,
    # matching the workflow used by other ZBrush integrations.
    zbc.press_key("ENTER", lambda: zbc.press(import_button))

    # Draw the imported tool on the canvas, enter Edit mode, and frame it.
    zbc.canvas_click(10, 10)
    zbc.press("Transform:Edit")
    zbc.press("Transform:Fit Mesh To View")
    print("Blender -> ZBrush OBJ Bridge: imported", OBJ_PATH)


if __name__ == "__main__":
    main()
'''


def write_import_script(script_path: Path, obj_path: Path, objects, addon_version: str = "") -> Path:
    script_path = Path(script_path)
    script_path.write_text(
        make_import_script(obj_path, objects, addon_version),
        encoding="utf-8",
        newline="\n",
    )
    return script_path


def _version_key(path_value: str):
    return tuple(int(part) for part in re.findall(r"\d+", str(path_value)))


def _looks_like_zbrush(path_value: str) -> bool:
    name = Path(path_value).name.lower()
    return name == "zbrush.exe" or name.endswith(".app") or name == "zbrush"


def _windows_candidates():
    candidates = []

    env_path = os.environ.get("ZBRUSH_PATH", "").strip().strip('"')
    if env_path:
        candidates.append(Path(env_path))

    try:
        import winreg
    except ImportError:
        winreg = None

    if winreg is not None:
        uninstall_keys = (
            r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall",
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        )
        for hive in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
            for key_path in uninstall_keys:
                try:
                    key = winreg.OpenKey(hive, key_path)
                except OSError:
                    continue
                with key:
                    index = 0
                    while True:
                        try:
                            sub_name = winreg.EnumKey(key, index)
                        except OSError:
                            break
                        index += 1
                        try:
                            sub = winreg.OpenKey(key, sub_name)
                        except OSError:
                            continue
                        with sub:
                            try:
                                display_name = str(winreg.QueryValueEx(sub, "DisplayName")[0])
                            except OSError:
                                continue
                            if "zbrush" not in display_name.lower():
                                continue
                            for value_name in ("DisplayIcon", "InstallLocation"):
                                try:
                                    value = str(winreg.QueryValueEx(sub, value_name)[0])
                                except OSError:
                                    continue
                                value = value.strip().strip('"').split(",")[0].strip()
                                if value:
                                    candidates.append(Path(value))

    roots = []
    for env_name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"):
        root = os.environ.get(env_name)
        if root:
            roots.append(Path(root))

    patterns = (
        "Maxon ZBrush*/ZBrush.exe",
        "Pixologic/ZBrush*/ZBrush.exe",
        "Maxon/ZBrush*/ZBrush.exe",
        "Pixologic/*/ZBrush.exe",
        "Maxon/*/ZBrush.exe",
        "Programs/Maxon ZBrush*/ZBrush.exe",
        "Programs/Pixologic/ZBrush*/ZBrush.exe",
    )
    for root in roots:
        if not root.is_dir():
            continue
        for pattern in patterns:
            try:
                candidates.extend(root.glob(pattern))
            except OSError:
                pass

    expanded = []
    for candidate in candidates:
        candidate = Path(candidate)
        if candidate.is_dir():
            nested = candidate / "ZBrush.exe"
            if nested.is_file():
                expanded.append(nested)
            continue
        expanded.append(candidate)
    return expanded


def _macos_candidates():
    applications = Path("/Applications")
    candidates = []
    if not applications.is_dir():
        return candidates
    for pattern in ("ZBrush*.app", "ZBrush*/ZBrush.app", "Maxon/ZBrush*/ZBrush.app", "Maxon/ZBrush*.app"):
        try:
            candidates.extend(applications.glob(pattern))
        except OSError:
            pass
    return candidates


def detect_zbrush() -> str:
    """Return the newest ZBrush executable found in the usual locations."""
    system = platform.system()
    if system == "Windows":
        candidates = _windows_candidates()
    elif system == "Darwin":
        candidates = _macos_candidates()
    else:
        return ""

    valid = []
    seen = set()
    for candidate in candidates:
        try:
            candidate = candidate.resolve()
        except OSError:
            continue
        key = os.path.normcase(str(candidate))
        if key in seen:
            continue
        seen.add(key)
        if system == "Darwin":
            if candidate.is_dir() and candidate.name.lower().endswith(".app"):
                valid.append(candidate)
        elif candidate.is_file() and _looks_like_zbrush(str(candidate)):
            valid.append(candidate)

    if not valid:
        return ""
    valid.sort(key=lambda item: _version_key(str(item)), reverse=True)
    return str(valid[0])


def zbrush_label(path_value: str) -> str:
    path = Path(path_value)
    if path.name.lower() == "zbrush.exe":
        folder = path.parent.name
        if "zbrush" in folder.lower():
            return folder
        year = zbrush_year(path_value)
        return f"ZBrush {year}" if year else folder or path.name
    return path.stem if path.suffix.lower() == ".app" else path.name


def _year_from_zdata(path_value: str):
    """Read ZBrush's own version marker, e.g. D:/worksoft/ZData/version.txt."""
    path = Path(path_value)
    folder = path if path.is_dir() else path.parent
    for candidate in (folder / "ZData" / "version.txt", folder / "version.txt"):
        try:
            if candidate.is_file():
                match = re.search(r"\b(20\d{2})\b", candidate.read_text(encoding="utf-8", errors="ignore"))
                if match:
                    return int(match.group(1))
        except OSError:
            continue
    return None


def zbrush_year(path_value: str):
    """Best-effort ZBrush release year from the path or its ZData/version.txt."""
    matches = re.findall(r"\b(20\d{2})\b", str(path_value))
    if matches:
        return int(matches[-1])
    return _year_from_zdata(path_value)


def launch_zbrush_obj(zbrush_path: str, obj_path: Path):
    """Legacy best-effort path: let ZBrush open the OBJ passed on the command line.

    ZBrush 2022-2025 have no command-line Python API.  Depending on the
    version, passing an OBJ may import it directly; if not, ZBrush still opens
    and the user can drag the OBJ from the export folder onto the canvas.
    """
    zbrush_path = str(Path(zbrush_path))
    obj_path = str(Path(obj_path))
    system = platform.system()

    if system == "Windows":
        if not Path(zbrush_path).is_file():
            raise FileNotFoundError(zbrush_path)
        return subprocess.Popen(
            [zbrush_path, obj_path],
            cwd=str(Path(zbrush_path).parent),
            close_fds=True,
        )

    if system == "Darwin":
        app = Path(zbrush_path)
        if not app.exists():
            raise FileNotFoundError(zbrush_path)
        executable = app / "Contents" / "MacOS" / "ZBrush"
        if not executable.is_file():
            raise FileNotFoundError(str(executable))
        return subprocess.Popen([str(executable), obj_path])

    raise RuntimeError("Automatic launching is only supported on Windows and macOS")


def launch_zbrush(zbrush_path: str, script_path: Path):
    """Start ZBrush and execute the generated Python import script."""
    zbrush_path = str(Path(zbrush_path))
    script_path = str(Path(script_path))
    system = platform.system()

    year = zbrush_year(zbrush_path)
    if year is not None and year < 2026:
        raise RuntimeError(
            "Automatic OBJ import needs ZBrush 2026.1 or newer "
            f"(found ZBrush {year})"
        )

    if system == "Windows":
        if not Path(zbrush_path).is_file():
            raise FileNotFoundError(zbrush_path)
        return subprocess.Popen(
            [zbrush_path, "-script", script_path],
            cwd=str(Path(zbrush_path).parent),
            close_fds=True,
        )

    if system == "Darwin":
        app = Path(zbrush_path)
        if not app.exists():
            raise FileNotFoundError(zbrush_path)
        # The Python VM is only reachable through the executable inside the
        # .app bundle; `open -a` does not forward script arguments reliably.
        executable = app / "Contents" / "MacOS" / "ZBrush"
        if not executable.is_file():
            raise FileNotFoundError(str(executable))
        return subprocess.Popen([str(executable), "-script", script_path])

    raise RuntimeError("Automatic launching is only supported on Windows and macOS")


def set_last(obj_path: Path, script_path, folder: Path, objects) -> None:
    LAST.update(
        {
            "obj": str(obj_path),
            "script": str(script_path) if script_path else "",
            "folder": str(folder),
            "names": [obj.name for obj in objects],
            "time": time.time(),
        }
    )

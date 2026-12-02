# SPDX-License-Identifier: GPL-3.0-or-later
"""Operators for the ZBrush OBJ Bridge."""

from __future__ import annotations

import os
import platform
from pathlib import Path

import bpy
from bpy.props import StringProperty
from bpy.types import Operator

from . import core

ADDON_VERSION = "1.0.0"


def _resolve_zbrush(prefs) -> str:
    """Validate the configured path, with auto-detection as a fallback."""
    raw = (prefs.zbrush_path or "").strip()
    if raw:
        configured = Path(bpy.path.abspath(raw)).expanduser()
        if configured.is_file():
            return str(configured)
        if configured.is_dir():
            # macOS points at ZBrush.app; Windows users may pick the folder.
            if configured.suffix.lower() == ".app":
                return str(configured)
            executable = configured / "ZBrush.exe"
            if executable.is_file():
                return str(executable)

    detected = core.detect_zbrush()
    if detected:
        prefs.zbrush_path = detected
        return detected
    return ""


class ZBRIDGE_OT_send_selected(Operator):
    bl_idname = "zbrush_bridge.send_selected"
    bl_label = "Send Selected to ZBrush"
    bl_description = "Export selected mesh objects as OBJ and open them in ZBrush"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        if core.get_prefs(context) is None:
            return False
        return any(obj.type == "MESH" for obj in context.selected_objects)

    def execute(self, context):
        prefs = core.get_prefs(context)
        if prefs is None:
            self.report({"ERROR"}, "The ZBrush OBJ Bridge add-on is not enabled")
            return {"CANCELLED"}

        objects, skipped = core.collect_meshes(context, bool(prefs.apply_modifiers))
        if not objects:
            self.report({"ERROR"}, "Select at least one mesh object that contains faces")
            return {"CANCELLED"}

        zbrush_path = ""
        legacy_launch = False
        if prefs.auto_launch:
            zbrush_path = _resolve_zbrush(prefs)
            if not zbrush_path:
                self.report(
                    {"ERROR"},
                    "ZBrush was not found. In the 3D Viewport sidebar > ZBrush, "
                    "click Auto-detect or Browse to select ZBrush.exe",
                )
                return {"CANCELLED"}
            year = core.zbrush_year(zbrush_path)
            legacy_launch = year is not None and year < 2026

        try:
            folder = core.ensure_export_dir(prefs)
            primary = context.view_layer.objects.active
            base = core.make_basename(objects, primary=primary)
            obj_path = core.unique_path(folder / f"{base}.obj")
            script_path = obj_path.with_suffix(".py")

            core.export_obj(context, objects, obj_path, prefs, axis_y_up=True)
            write_script = prefs.auto_launch and not legacy_launch
            if write_script:
                core.write_import_script(script_path, obj_path, objects, ADDON_VERSION)
            core.set_last(obj_path, script_path if write_script else None, folder, objects)

            if prefs.auto_launch:
                if legacy_launch:
                    core.launch_zbrush_obj(zbrush_path, obj_path)
                else:
                    core.launch_zbrush(zbrush_path, script_path)
        except Exception as exc:  # surface a useful message instead of a traceback in the UI
            self.report({"ERROR"}, f"Could not send to ZBrush: {exc}")
            return {"CANCELLED"}

        message = f"Exported {len(objects)} mesh object(s) to {obj_path.name}"
        if prefs.auto_launch:
            if legacy_launch:
                message += " and started ZBrush in legacy OBJ mode"
            else:
                message += " and started ZBrush"
        else:
            message += " (ZBrush launch is disabled)"

        if skipped:
            message += f"; skipped {len(skipped)} object(s) without faces"
            self.report({"WARNING"}, message)
        elif legacy_launch:
            message += "; if ZBrush does not import it, drag the OBJ into ZBrush"
            self.report({"WARNING"}, message)
        else:
            self.report({"INFO"}, message)
        return {"FINISHED"}


class ZBRIDGE_OT_detect_zbrush(Operator):
    bl_idname = "zbrush_bridge.detect_zbrush"
    bl_label = "Auto-detect ZBrush"
    bl_description = "Search the standard installation folders for ZBrush"

    def execute(self, context):
        prefs = core.get_prefs(context)
        if prefs is None:
            return {"CANCELLED"}

        found = core.detect_zbrush()
        if not found:
            self.report(
                {"WARNING"},
                "ZBrush was not found in the usual locations. Use Browse to select ZBrush.exe",
            )
            return {"CANCELLED"}

        prefs.zbrush_path = found
        self.report({"INFO"}, f"Found ZBrush: {found}")
        return {"FINISHED"}


class ZBRIDGE_OT_locate_zbrush(Operator):
    bl_idname = "zbrush_bridge.locate_zbrush"
    bl_label = "Locate ZBrush"
    bl_description = "Choose the ZBrush application or executable"

    filepath: StringProperty(subtype="FILE_PATH")
    filter_glob: StringProperty(default="*.exe", options={"HIDDEN"})

    def invoke(self, context, event):
        self.filter_glob = "*.app" if platform.system() == "Darwin" else "*.exe"
        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        prefs = core.get_prefs(context)
        if prefs is None:
            return {"CANCELLED"}

        path = bpy.path.abspath(self.filepath)
        if not path or not os.path.exists(path):
            self.report({"ERROR"}, "That ZBrush path does not exist")
            return {"CANCELLED"}

        prefs.zbrush_path = path
        self.report({"INFO"}, f"ZBrush set to: {path}")
        return {"FINISHED"}


class ZBRIDGE_OT_open_folder(Operator):
    bl_idname = "zbrush_bridge.open_folder"
    bl_label = "Open Export Folder"
    bl_description = "Open the folder that contains the exported OBJ files"

    def execute(self, context):
        prefs = core.get_prefs(context)
        folder = None
        if core.LAST.get("folder"):
            folder = Path(core.LAST["folder"])
        if (folder is None or not folder.is_dir()) and prefs is not None:
            folder = core.ensure_export_dir(prefs)
        if folder is None or not folder.is_dir():
            self.report({"ERROR"}, "The export folder does not exist")
            return {"CANCELLED"}

        try:
            bpy.ops.wm.path_open(filepath=str(folder))
        except RuntimeError as exc:
            self.report({"ERROR"}, f"Could not open the folder: {exc}")
            return {"CANCELLED"}
        return {"FINISHED"}


class ZBRIDGE_OT_copy_path(Operator):
    bl_idname = "zbrush_bridge.copy_path"
    bl_label = "Copy Last OBJ Path"
    bl_description = "Copy the path of the most recently exported OBJ file"

    def execute(self, context):
        path = core.LAST.get("obj", "")
        if not path:
            self.report({"WARNING"}, "There is no exported OBJ yet")
            return {"CANCELLED"}
        context.window_manager.clipboard = path
        self.report({"INFO"}, "OBJ path copied to the clipboard")
        return {"FINISHED"}


classes = (
    ZBRIDGE_OT_send_selected,
    ZBRIDGE_OT_detect_zbrush,
    ZBRIDGE_OT_locate_zbrush,
    ZBRIDGE_OT_open_folder,
    ZBRIDGE_OT_copy_path,
)
